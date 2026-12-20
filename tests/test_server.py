import asyncio
import math
import unittest
from aiohttp.test_utils import TestClient, TestServer
from server import create_app, ARENA, Arena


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
        self.app[ARENA].players[aid]["x"] = 900
        self.app[ARENA].players[aid]["y"] = 650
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
        self.assertEqual(data["version"],"0.3")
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
        p["x"],p["y"],p["score"]=1000,700,1000
        q["x"],q["y"]=1080,700
        arena.update(1/30)
        self.assertGreater(p["radius"],q["radius"])
        initial=q["x"]
        self.assertTrue(arena.use_power(p,"pulse"))
        self.assertGreater(q["x"],initial)

    async def test_collection_and_boost(self):
        a, aid = await self.join("Prueba")
        arena = self.app[ARENA]
        p = arena.players[aid]
        arena.orbs["test"]={"id":"test","x":p["x"],"y":p["y"],"value":3}
        await asyncio.sleep(.09)
        self.assertGreaterEqual(p["score"],3)
        await a.send_json({"type":"input","dx":0,"dy":0,"boost":True})
        await asyncio.sleep(.08)
        self.assertGreater(p["cooldown"],0)
        await a.close()


if __name__ == "__main__":
    unittest.main()
