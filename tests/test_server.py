import asyncio
import math
import unittest
from aiohttp.test_utils import TestClient, TestServer
from server import create_app, ARENA, Arena
from engine import BASE, radius, POWER_COST, MAX_MASS, make_cell, migrate_account


class TestArena(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.app = create_app(bots=0, room_code="prueba", admin_token="test-admin")
        self.client = TestClient(TestServer(self.app))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()

    async def join(self, name):
        ws = await self.client.ws_connect("/ws")
        await ws.send_json({"type":"join", "name":name,"password":"test-pass-123","code":"prueba"})
        result = await ws.receive_json(timeout=2)
        self.assertEqual(result["type"], "welcome")
        return ws, result["id"]

    async def next_state(self, ws):
        for _ in range(5):
            packet = await ws.receive_json(timeout=2)
            if packet["type"] == "state":
                return packet
        self.fail("No llegó estado")

    def test_storage(self):
        from storage import Storage
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as d:
            store=Storage(Path(d)/"arena.sqlite3")
            a=Arena(0);a.rules["unlimited_coins"]=True
            a.accounts["a"]={"name":"A","salt":b"1234","digest":b"5678","banned":True,"allowed":False,"coins":30,"inventory":{"boost":5}}
            store.save(a)
            b=Arena(0);store.load(b)
            self.assertEqual(b.accounts["a"]["inventory"]["boost"],5)
            self.assertEqual(set(b.accounts["a"]["inventory"]),set(POWER_COST))
            self.assertTrue(b.accounts["a"]["banned"])
            self.assertTrue(b.rules["unlimited_coins"])

    async def test_http_and_private_room(self):
        response = await self.client.get("/")
        self.assertIn("ÓRBITA", await response.text())
        response = await self.client.get("/health")
        self.assertEqual((await response.json())["status"], "ok")
        ws = await self.client.ws_connect("/ws")
        await ws.send_json({"type":"join", "name":"test","code":"incorrecto"})
        self.assertEqual((await ws.receive_json(timeout=2))["type"], "error")
        await ws.close()

    async def test_two_players_and_movement(self):
        a, aid = await self.join("Uno")
        b, bid = await self.join("Dos")
        # Keep the movement test away from world boundaries.
        self.app[ARENA].players[aid]["cells"][0]["x"] = 900
        self.app[ARENA].players[aid]["cells"][0]["y"] = 650
        self.app[ARENA].sync(self.app[ARENA].players[aid])
        initial = self.app[ARENA].players[aid]["x"]
        for _ in range(6):
            await a.send_json({"type":"input","dx":1,"dy":0})
            await asyncio.sleep(.052)
        snapshot = await self.next_state(b)
        for _ in range(8):
            if {p["id"] for p in snapshot["players"]} == {aid,bid}:
                break
            snapshot = await self.next_state(b)
        self.assertEqual({p["id"] for p in snapshot["players"]}, {aid,bid})
        self.assertGreater(self.app[ARENA].players[aid]["x"], initial + 15)
        await a.send_json({"type":"input","dx":1e99,"dy":0})
        await asyncio.sleep(.12)
        self.assertTrue(math.isfinite(self.app[ARENA].players[aid]["x"]))
        await a.close(); await b.close()

    async def test_admin_rules_and_ban(self):
        headers={"Authorization":"Bearer test-admin"}
        response=await self.client.get("/api/admin/state")
        self.assertEqual(response.status,401)
        a,aid=await self.join("Jugador")
        response=await self.client.get("/api/admin/state",headers=headers)
        data=await response.json()
        self.assertEqual(data["accounts"][0]["name"],"Jugador")
        response=await self.client.post("/api/admin/rules",headers=headers,json={"unlimited_boost":True,"energy_multiplier":5})
        self.assertEqual(response.status,200)
        await a.send_json({"type":"input","dx":0,"dy":0,"boost":True})
        await asyncio.sleep(.08)
        self.assertEqual(self.app[ARENA].players[aid]["cooldown"],0)
        response=await self.client.post("/api/admin/account",headers=headers,json={"id":"jugador","action":"ban"})
        self.assertEqual(response.status,200)
        ws=await self.client.ws_connect("/ws")
        await ws.send_json({"type":"join","name":"Jugador","password":"test-pass-123","code":"prueba"})
        self.assertEqual((await ws.receive_json(timeout=2))["type"],"error")
        await a.close();await ws.close()

    async def test_new_powers_and_health(self):
        health=await self.client.get("/health")
        data=await health.json()
        self.assertEqual(data["version"],"0.5")
        self.assertTrue(data["room_code_required"])
        a,aid=await self.join("Nave")
        arena=self.app[ARENA]
        p=arena.players[aid]
        await a.send_json({"type":"input","dx":0,"dy":0,"power":"shield"})
        await asyncio.sleep(.08)
        self.assertGreater(p["effects"]["shield"],0)
        self.assertGreater(p["powers"]["shield"],0)
        response=await self.client.post("/api/admin/rules",headers={"Authorization":"Bearer test-admin"},json={"unlimited_powers":True})
        self.assertEqual(response.status,200)
        self.assertEqual(p["powers"]["shield"],0)
        await asyncio.sleep(.2)
        await a.send_json({"type":"input","dx":0,"dy":0,"power":"magnet"})
        await asyncio.sleep(.06)
        self.assertGreater(p["effects"]["magnet"],0)
        self.assertEqual(p["powers"]["magnet"],0)
        await a.send_json({"type":"ping"})
        for _ in range(10):
            message=await a.receive_json(timeout=2)
            if message["type"]=="pong":
                break
        else:self.fail("No respondió al ping")
        await a.close()

    def test_arena_growth_and_pulse(self):
        arena=Arena(0)
        p=arena.players[arena.add_player("Grande")]
        q=arena.players[arena.add_player("Pequeño")]
        p["cells"][0].update(x=1000,y=700,mass=400)
        q["cells"][0].update(x=1140,y=700)
        arena.sync(p);arena.sync(q)
        self.assertGreater(p["radius"],q["radius"])
        self.assertTrue(arena.use_power(p,"pulse"))
        self.assertGreater(q["cells"][0]["vx"],0)

    def test_split_merge_eject(self):
        arena=Arena(0)
        p=arena.players[arena.add_player("Celdas")]
        p["cells"][0].update(x=2000,y=2000,mass=160)
        arena.sync(p)
        self.assertTrue(arena.action(p,"split"))
        self.assertEqual(len(p["cells"]),2)
        self.assertEqual(p["score"],160)
        p["last_action"]=0
        self.assertTrue(arena.action(p,"eject"))
        self.assertEqual(p["score"],140)
        self.assertEqual(len(arena.pellets),2)
        for c in p["cells"]:c.update(x=2000,y=2000,vx=0,vy=0,merge=0)
        arena.orbs.clear();arena.pellets.clear()
        arena.update(.04)
        self.assertEqual(len(p["cells"]),1)
        self.assertEqual(p["score"],140)

    def test_portals_spores_and_team(self):
        arena=Arena(0)
        p=arena.players[arena.add_player("A",team="aurora")]
        q=arena.players[arena.add_player("B",team="aurora")]
        self.assertTrue(arena.friendly(p,q))
        portal=arena.portals[0];p["cells"][0].update(x=portal["x"],y=portal["y"])
        arena.update(.04)
        self.assertAlmostEqual(p["x"],arena.portals[1]["x"])
        virus=arena.viruses[0]
        p["cells"][0].update(x=virus["x"],y=virus["y"],portal=0,mass=160)
        arena.update(.04)
        self.assertEqual(len(p["cells"]),2)

    async def test_inventory_coins_chat_admin(self):
        ws,pid=await self.join("Celula")
        arena=self.app[ARENA];p=arena.players[pid]
        p["cells"][0].update(x=2200,y=2200)
        arena.sync(p)
        for o in arena.orbs.values(): o.update(x=100,y=100)
        old=p["coins"]
        await ws.send_json({"type":"buy","power":"boost"})
        await asyncio.sleep(.12)
        self.assertEqual(p["inventory"]["boost"],6)
        self.assertEqual(p["coins"],old-5)
        await ws.send_json({"type":"input","dx":0,"dy":0,"power":"boost"})
        await asyncio.sleep(.12)
        self.assertEqual(p["inventory"]["boost"],5)
        await ws.send_json({"type":"chat","message":"Hola arena"})
        await asyncio.sleep(.1)
        self.assertEqual(arena.chat[-1]["message"],"Hola arena")
        h={"Authorization":"Bearer test-admin"}
        res=await self.client.post("/api/admin/account",headers=h,json={"id":"celula","action":"grant_coins","amount":100})
        self.assertEqual(res.status,200)
        self.assertGreaterEqual(p["coins"],100)
        res=await self.client.post("/api/admin/account",headers=h,json={"id":"celula","action":"grant_powers","amount":10})
        self.assertEqual(res.status,200);self.assertEqual(p["inventory"]["boost"],15)
        res=await self.client.post("/api/admin/rules",headers=h,json={"unlimited_coins":True,"max_cells":4,"viruses_enabled":False})
        self.assertEqual(res.status,200)
        self.assertFalse(arena.rules["viruses_enabled"])
        await ws.close()

    def test_recombine_and_fusion(self):
        arena=Arena(0);p=arena.players[arena.add_player("Celdas")]
        p["cells"]=[make_cell(100,1600,1700,merge=9),make_cell(140,1960,1700,merge=9)]
        arena.sync(p)
        self.assertTrue(arena.use_power(p,"recombine"))
        self.assertEqual(p["inventory"]["recombine"],4)
        self.assertTrue(all(c["merge"]==0 for c in p["cells"]))
        # Actual fast reunion, without particle collection or obstacles interfering.
        for o in arena.orbs.values():o.update(x=100,y=100)
        for _ in range(30):arena.update(.04)
        self.assertEqual(len(p["cells"]),1)
        self.assertEqual(p["score"],240)
        p["cells"]=[make_cell(100,1700,1700,merge=9),make_cell(140,1900,1700,merge=9)]
        arena.sync(p);p["last_power"]=0
        self.assertTrue(arena.use_power(p,"fusion"))
        self.assertEqual(len(p["cells"]),1);self.assertEqual(p["score"],240)
        p["last_power"]=0;p["powers"]["fusion"]=0
        self.assertFalse(arena.use_power(p,"fusion"))
        self.assertEqual(p["inventory"]["fusion"],4)

    def test_speed_frost_cleanse_growth(self):
        a=Arena(0);p=a.players[a.add_player("Uno")];q=a.players[a.add_player("Dos")]
        ally=a.players[a.add_player("Aliado",team="aurora")];p["team"]="aurora"
        for data,x in ((p,2000),(q,2180),(ally,2150)):
            data["cells"][0].update(x=x,y=2100,mass=100);a.sync(data)
        for orb in a.orbs.values():orb.update(x=100,y=100)
        self.assertTrue(a.use_power(p,"speed"));p["dx"]=1
        before=p["x"];a.update(.04);fast=p["x"]-before
        p["effects"]["speed"]=0.;before=p["x"];a.update(.04)
        self.assertGreater(fast,p["x"]-before)
        p["last_power"]=0;self.assertTrue(a.use_power(p,"frost"))
        self.assertGreater(q["slowed"],0);self.assertEqual(ally["slowed"],0)
        self.assertTrue(a.use_power(q,"cleanse"));self.assertEqual(q["slowed"],0)
        p["last_power"]=0;p["powers"]["frost"]=0
        self.assertTrue(a.use_power(p,"frost"));self.assertEqual(q["slowed"],0)
        p["last_power"]=0;before=p["score"];self.assertTrue(a.use_power(p,"growth"));self.assertGreater(p["score"],before)

    async def test_power_configuration_and_personal_infinite(self):
        ws,pid=await self.join("Poderoso")
        a=self.app[ARENA];p=a.players[pid];h={"Authorization":"Bearer test-admin"}
        res=await self.client.post("/api/admin/rules",headers=h,json={"power_config":{"speed":{"enabled":False,"duration":9,"cooldown":2,"price":3}}})
        self.assertEqual(res.status,200);self.assertFalse(a.use_power(p,"speed"))
        res=await self.client.post("/api/admin/rules",headers=h,json={"power_config":{"speed":{"enabled":True}}})
        self.assertEqual(res.status,200)
        res=await self.client.post("/api/admin/account",headers=h,json={"id":"poderoso","action":"grant_powers","power":"speed","amount":6})
        self.assertEqual(res.status,200);self.assertEqual(p["inventory"]["speed"],11);self.assertEqual(p["inventory"]["shield"],5)
        res=await self.client.post("/api/admin/account",headers=h,json={"id":"poderoso","action":"infinite_on"})
        self.assertEqual(res.status,200)
        await ws.send_json({"type":"input","dx":0,"dy":0,"power":"speed"})
        await asyncio.sleep(.12)
        self.assertEqual(p["inventory"]["speed"],11);self.assertEqual(p["powers"]["speed"],0);self.assertGreater(p["effects"]["speed"],8)
        res=await self.client.post("/api/admin/rules",headers=h,json={"power_config":{"speed":{"duration":-1}}})
        self.assertEqual(res.status,400)
        await ws.close()

    async def test_collection_and_boost(self):
        a, aid = await self.join("Prueba")
        arena = self.app[ARENA]
        p = arena.players[aid]
        arena.orbs["test"]={"id":"test","x":p["x"],"y":p["y"],"value":3}
        await asyncio.sleep(.09)
        self.assertGreaterEqual(p["score"],BASE+3)
        await a.send_json({"type":"input","dx":0,"dy":0,"boost":True})
        await asyncio.sleep(.08)
        self.assertGreater(p["cooldown"],0)
        await a.close()


if __name__ == "__main__":
    unittest.main()
