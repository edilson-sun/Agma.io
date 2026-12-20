import asyncio
import math
import unittest
from aiohttp.test_utils import TestClient, TestServer
from server import create_app, ARENA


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
