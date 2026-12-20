"""Órbita Arena — servidor multijugador original y autoritativo."""
import asyncio
import contextlib
import json
import math
import hashlib
import re
import os
import random
import secrets
import time
from pathlib import Path
from aiohttp import web, WSMsgType

ROOT = Path(__file__).resolve().parent
WIDTH, HEIGHT = 2200, 1400
TICK = 1 / 30
BROADCAST_EVERY = 2
MAX_PLAYERS = 32
MAX_ORBS = 140
RADIUS = 19
SPEED = 240
POWER_COOLDOWNS = {"boost": 4.0, "shield": 12.0, "magnet": 10.0, "pulse": 8.0}
POWER_DURATION = {"boost": .55, "shield": 3.0, "magnet": 4.0, "pulse": .55}
COLORS = ["#5eead4", "#8ba8ff", "#f8be73", "#fd86bd", "#c6a1ff", "#b9ec8b"]


def clamp(v, low, high):
    return min(high, max(low, v))


def spawn():
    return random.uniform(80, WIDTH - 80), random.uniform(80, HEIGHT - 80)


class Arena:
    def __init__(self, bots=4):
        self.players = {}
        self.clients = {}
        self.accounts = {}
        self.pending = 0
        self.rules = {"open_registration": True, "admission": "everyone",
                      "unlimited_boost": False, "unlimited_powers": False, "energy_multiplier": 1,
                      "starting_energy": 0, "movement_multiplier": 1.0}
        self.orbs = {}
        self.frame = 0
        self.start = time.monotonic()
        for i in range(bots):
            self.add_player(f"Drón {i+1}", bot=True)
        for _ in range(MAX_ORBS):
            self.add_orb()

    def add_player(self, name, bot=False, account_id=None):
        pid = secrets.token_hex(5)
        x, y = spawn()
        self.players[pid] = {
            "id": pid, "name": name, "x": x, "y": y,
            "dx": 0.0, "dy": 0.0, "score": 0 if bot else self.rules["starting_energy"], "account_id": account_id,
            "color": random.choice(COLORS), "bot": bot,
            "boost": 0.0, "cooldown": 0.0, "last_input": time.monotonic(),
            "powers": {k: 0.0 for k in POWER_COOLDOWNS},
            "effects": {k: 0.0 for k in POWER_COOLDOWNS},
            "radius": RADIUS, "last_power": 0.0, "last_contact": 0.0
        }
        return pid

    def add_orb(self):
        oid = secrets.token_hex(4)
        x, y = spawn()
        self.orbs[oid] = {"id": oid, "x": x, "y": y, "value": random.choice([1, 1, 1, 3])}

    def use_power(self, p, power):
        if not isinstance(power, str) or power not in POWER_COOLDOWNS:
            return False
        now = time.monotonic()
        if now-p["last_power"] < .18 or p["powers"][power] > 0:
            return False
        unlimited = self.rules["unlimited_powers"] or (power == "boost" and self.rules["unlimited_boost"])
        p["last_power"] = now
        p["powers"][power] = 0.0 if unlimited else POWER_COOLDOWNS[power]
        p["effects"][power] = POWER_DURATION[power]
        if power == "boost":
            p["boost"], p["cooldown"] = p["effects"]["boost"], p["powers"]["boost"]
        elif power == "pulse":
            for other in self.players.values():
                if other is p or other["effects"]["shield"] > 0:
                    continue
                dx,dy = other["x"]-p["x"],other["y"]-p["y"]
                distance = math.hypot(dx,dy)
                if .1 < distance < 145:
                    other["x"] = clamp(other["x"] + dx/distance*65, other["radius"], WIDTH-other["radius"])
                    other["y"] = clamp(other["y"] + dy/distance*65, other["radius"], HEIGHT-other["radius"])
        return True

    def update(self, dt):
        now = time.monotonic()
        for p in self.players.values():
            if p["bot"] and self.orbs:
                nearest = min(self.orbs.values(), key=lambda o: (o["x"]-p["x"])**2 + (o["y"]-p["y"])**2)
                dx, dy = nearest["x"]-p["x"], nearest["y"]-p["y"]
                d = math.hypot(dx, dy)
                p["dx"], p["dy"] = (dx/d, dy/d) if d > 0.01 else (0, 0)
            elif now-p["last_input"] > 0.6:
                p["dx"] = p["dy"] = 0.0
            for power in POWER_COOLDOWNS:
                p["powers"][power] = max(0.0, p["powers"][power] - dt)
                p["effects"][power] = max(0.0, p["effects"][power] - dt)
            p["boost"], p["cooldown"] = p["effects"]["boost"], p["powers"]["boost"]
            p["radius"] = min(62, RADIUS + math.sqrt(max(0, p["score"])) * 1.8)
            r = p["radius"]
            speed = (SPEED * self.rules["movement_multiplier"] * (0.72 if p["bot"] else 1)) * (1.8 if p["boost"] > 0 else 1) * max(.58, 1-(r-RADIUS)/100)
            p["x"] = clamp(p["x"] + p["dx"] * speed * dt, r, WIDTH - r)
            p["y"] = clamp(p["y"] + p["dy"] * speed * dt, r, HEIGHT - r)
            reach = r + (75 if p["effects"]["magnet"] > 0 else 9)
            captured = [oid for oid, o in self.orbs.items() if math.hypot(o["x"]-p["x"], o["y"]-p["y"]) < reach]
            for oid in captured:
                p["score"] = min(1_000_000_000, p["score"] + self.orbs.pop(oid)["value"] * self.rules["energy_multiplier"])
        # Arena contact: a much larger explorer can claim a portion of energy.
        # The other explorer respawns; shield blocks this game interaction.
        players = list(self.players.values())
        for i,p in enumerate(players):
            for q in players[i+1:]:
                if now-p["last_contact"] < 2 or now-q["last_contact"] < 2:
                    continue
                bigger, smaller = (p,q) if p["radius"] >= q["radius"] else (q,p)
                if bigger["radius"] < smaller["radius"]*1.25 or smaller["effects"]["shield"] > 0:
                    continue
                if math.hypot(p["x"]-q["x"],p["y"]-q["y"]) < bigger["radius"]*.85:
                    transfer = min(smaller["score"], max(1, smaller["score"]//3))
                    bigger["score"] = min(1_000_000_000, bigger["score"] + transfer)
                    smaller["score"] -= transfer
                    smaller["x"],smaller["y"] = spawn()
                    smaller["effects"]["shield"] = 2.0
                    p["last_contact"] = q["last_contact"] = now
        while len(self.orbs) < MAX_ORBS:
            self.add_orb()

    def snapshot(self):
        visible = [{k: p[k] for k in ("id", "name", "x", "y", "score", "color", "bot", "boost", "cooldown", "radius", "powers", "effects")}
                   for p in self.players.values()]
        return {"type": "state", "players": visible, "orbs": list(self.orbs.values()), "frame": self.frame,
                "humans": len(self.clients), "unlimited_boost": self.rules["unlimited_boost"], "unlimited_powers": self.rules["unlimited_powers"]}

    async def run(self):
        loop = asyncio.get_running_loop()
        next_tick = loop.time()
        while True:
            next_tick += TICK
            self.update(TICK)
            self.frame += 1
            if self.frame % BROADCAST_EVERY == 0 and self.clients:
                packet = json.dumps(self.snapshot(), separators=(",", ":"))
                async def send(ws):
                    try:
                        await asyncio.wait_for(ws.send_str(packet), timeout=0.15)
                    except (TimeoutError, ConnectionError, RuntimeError):
                        await ws.close()
                await asyncio.gather(*(send(ws) for ws in list(self.clients.values())))
            # Do not attempt a huge catch-up after a slow network write.
            if next_tick < loop.time()-TICK:
                next_tick = loop.time()
            await asyncio.sleep(max(0, next_tick-loop.time()))


ARENA = web.AppKey("arena", Arena)
CONFIG = web.AppKey("config", dict)


def create_app(*, bots=4, room_code="", public_origin="", admin_token=""):
    app = web.Application(client_max_size=8192)
    app[ARENA] = Arena(bots)
    app[CONFIG] = {"room_code": room_code, "public_origin": public_origin.rstrip("/"), "admin_token": admin_token}
    app.router.add_get("/", index)
    app.router.add_get("/health", health)
    app.router.add_get("/ws", socket)
    app.router.add_get("/admin", admin_page)
    app.router.add_get("/api/admin/state", admin_state)
    app.router.add_post("/api/admin/rules", admin_rules)
    app.router.add_post("/api/admin/account", admin_account)
    app.router.add_static("/assets/", ROOT / "public", show_index=False)
    app.cleanup_ctx.append(simulation_context)
    return app


async def simulation_context(app):
    task = asyncio.create_task(app[ARENA].run())
    yield
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    for ws in list(app[ARENA].clients.values()):
        await ws.close()


async def index(request):
    return web.FileResponse(ROOT / "public" / "index.html")


async def health(request):
    arena = request.app[ARENA]
    return web.json_response({"status": "ok", "version": "0.3", "game": "orbita", "players": len(arena.clients), "capacity": MAX_PLAYERS, "room_code_required": bool(request.app[CONFIG]["room_code"])}, headers={"Cache-Control":"no-store"})


def check_origin(request):
    allowed = request.app[CONFIG]["public_origin"] or f"{request.scheme}://{request.host}"
    origin = request.headers.get("Origin")
    if origin and origin != allowed:
        raise web.HTTPForbidden(text="Origen no permitido")


def check_admin(request):
    check_origin(request)
    token = request.app[CONFIG]["admin_token"]
    auth = request.headers.get("Authorization", "")
    if not token or not secrets.compare_digest(auth.encode(), ("Bearer " + token).encode()):
        raise web.HTTPUnauthorized(text="Acceso administrativo denegado")


async def admin_page(request):
    return web.FileResponse(ROOT / "public" / "admin.html")


def account_rows(arena):
    sessions = {p["account_id"]: p for p in arena.players.values() if p["account_id"]}
    return [{"id": k, "name": a["name"], "banned": a["banned"], "allowed": a["allowed"],
             "online": k in sessions, "energy": sessions[k]["score"] if k in sessions else None}
            for k, a in arena.accounts.items()]


async def admin_state(request):
    check_admin(request)
    arena = request.app[ARENA]
    return web.json_response({"rules": arena.rules, "accounts": account_rows(arena),
                              "players": len(arena.clients), "capacity": MAX_PLAYERS},
                             headers={"Cache-Control": "no-store"})


async def json_body(request):
    try:
        value = await request.json()
    except (ValueError, TypeError):
        raise web.HTTPBadRequest(text="JSON inválido")
    if not isinstance(value, dict):
        raise web.HTTPBadRequest(text="Datos inválidos")
    return value


async def disconnect_account(arena, account_id, reason):
    targets = [pid for pid,p in arena.players.items() if p["account_id"] == account_id]
    for pid in targets:
        ws = arena.clients.get(pid)
        if ws:
            with contextlib.suppress(ConnectionError, RuntimeError):
                await ws.send_json({"type": "error", "message": reason})
                await ws.close()


async def admin_rules(request):
    check_admin(request)
    arena, data = request.app[ARENA], await json_body(request)
    rules = dict(arena.rules)
    for key, value in data.items():
        if key in ("open_registration", "unlimited_boost", "unlimited_powers") and type(value) is bool:
            rules[key] = value
        elif key == "admission" and value in ("everyone", "allowlist"):
            rules[key] = value
        elif key == "energy_multiplier" and type(value) is int and 1 <= value <= 100:
            rules[key] = value
        elif key == "starting_energy" and type(value) is int and 0 <= value <= 1_000_000:
            rules[key] = value
        elif key == "movement_multiplier" and type(value) in (float, int) and .5 <= value <= 3:
            rules[key] = float(value)
        else:
            raise web.HTTPBadRequest(text=f"Regla inválida: {key}")
    arena.rules = rules
    for p in arena.players.values():
        if rules["unlimited_powers"]:
            for power in POWER_COOLDOWNS:
                p["powers"][power] = 0
        elif rules["unlimited_boost"]:
            p["powers"]["boost"] = 0
        p["cooldown"] = p["powers"]["boost"]
    if rules["admission"] == "allowlist":
        for k, a in list(arena.accounts.items()):
            if not a["allowed"]:
                await disconnect_account(arena, k, "La sala ahora requiere autorización.")
    return web.json_response({"ok":True, "rules":rules})


async def admin_account(request):
    check_admin(request)
    arena, data = request.app[ARENA], await json_body(request)
    key, action = data.get("id"), data.get("action")
    if not isinstance(key, str) or key not in arena.accounts:
        raise web.HTTPNotFound(text="Cuenta no encontrada")
    account = arena.accounts[key]
    if action == "ban":
        account["banned"] = True
        await disconnect_account(arena, key, "Cuenta suspendida por administración.")
    elif action == "unban":
        account["banned"] = False
    elif action == "kick":
        await disconnect_account(arena, key, "Sesión finalizada por administración.")
    elif action == "allow":
        account["allowed"] = True
    elif action == "disallow":
        account["allowed"] = False
        if arena.rules["admission"] == "allowlist":
            await disconnect_account(arena, key, "Acceso retirado.")
    elif action == "grant":
        amount = data.get("amount")
        if type(amount) is not int or not 0 <= amount <= 1_000_000:
            raise web.HTTPBadRequest(text="Cantidad inválida")
        p = next((p for p in arena.players.values() if p["account_id"] == key), None)
        if not p:
            raise web.HTTPConflict(text="El jugador no está conectado")
        p["score"] = min(1_000_000_000, p["score"] + amount)
    else:
        raise web.HTTPBadRequest(text="Acción no reconocida")
    return web.json_response({"ok":True})


async def account_login(arena, name, password):
    if not isinstance(name, str) or not re.fullmatch(r"[\w .-]{3,20}", name, re.UNICODE):
        return None, "Nombre de 3 a 20 caracteres (letras, números, espacio, punto o guion)."
    if not isinstance(password, str) or not 8 <= len(password) <= 128:
        return None, "Usa una contraseña de 8 a 128 caracteres exclusiva para este juego."
    key = name.casefold()
    existing = arena.accounts.get(key)
    if existing is None and (not arena.rules["open_registration"] or len(arena.accounts) >= 250):
        return None, "Registro cerrado."
    salt = existing["salt"] if existing else secrets.token_bytes(16)
    digest = await asyncio.to_thread(hashlib.scrypt, password.encode(), salt=salt, n=16384, r=8, p=1)
    # Re-check because account creation may race another login.
    current = arena.accounts.get(key)
    if current is not existing:
        return None, "Intenta iniciar sesión una vez más."
    if existing and not secrets.compare_digest(digest, existing["digest"]):
        return None, "Credenciales incorrectas."
    if not existing:
        existing = {"name": name, "salt": salt, "digest": digest, "banned":False, "allowed":False}
        arena.accounts[key] = existing
    if existing["banned"]:
        return None, "Cuenta suspendida."
    if arena.rules["admission"] == "allowlist" and not existing["allowed"]:
        return None, "Espera autorización de administración."
    if any(p["account_id"] == key for p in arena.players.values()):
        return None, "La cuenta ya está jugando."
    return key, None


async def socket(request):
    arena, cfg = request.app[ARENA], request.app[CONFIG]
    check_origin(request)
    if arena.pending >= 8:
        raise web.HTTPServiceUnavailable(text="Demasiadas conexiones nuevas")
    if len(arena.clients) >= MAX_PLAYERS:
        raise web.HTTPServiceUnavailable(text="Sala llena")

    ws = web.WebSocketResponse(max_msg_size=4096, heartbeat=20, compress=False)
    await ws.prepare(request)
    arena.pending += 1
    pending = True
    pid = None
    try:
        # A client has five seconds to request entry.
        try:
            first = await asyncio.wait_for(ws.receive(), timeout=5)
            join = json.loads(first.data) if first.type == WSMsgType.TEXT else None
        except (TimeoutError, ValueError, TypeError):
            join = None
        if not isinstance(join, dict) or join.get("type") != "join":
            await ws.send_json({"type": "error", "message": "Envía la solicitud de acceso."})
            return ws
        supplied = join.get("code", "")
        if not isinstance(supplied, str) or not secrets.compare_digest(supplied.encode(), cfg["room_code"].encode()):
            await ws.send_json({"type": "error", "message": "Código de sala incorrecto."})
            return ws
        if len(arena.clients) >= MAX_PLAYERS:
            await ws.send_json({"type": "error", "message": "Sala llena."})
            return ws
        name = join.get("name", "")
        account_id, error = await account_login(arena, name, join.get("password"))
        if error:
            await ws.send_json({"type":"error", "message":error})
            return ws
        if len(arena.clients) >= MAX_PLAYERS:
            await ws.send_json({"type":"error", "message":"Sala llena."})
            return ws
        pid = arena.add_player(name, account_id=account_id)
        arena.pending -= 1
        pending = False
        # Send the welcome message before this client can receive broadcasts.
        await ws.send_json({"type": "welcome", "id": pid, "world": {"width": WIDTH, "height": HEIGHT},
                            "maxPlayers": MAX_PLAYERS, "tickRate": 30})
        arena.clients[pid] = ws
        last_update = 0.0
        last_ping = 0.0
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            try:
                payload = json.loads(msg.data)
            except (ValueError, TypeError):
                continue
            if not isinstance(payload, dict):
                continue
            now = time.monotonic()
            if payload.get("type") == "ping":
                if now-last_ping >= 1:
                    last_ping = now
                    await ws.send_json({"type":"pong"})
                continue
            if payload.get("type") != "input":
                continue
            if now-last_update < 1/55:
                continue
            last_update = now
            dx, dy = payload.get("dx"), payload.get("dy")
            # Inputs represent direction, never trusted positions or scores.
            if type(dx) not in (int, float) or type(dy) not in (int, float):
                continue
            if abs(dx) > 10 or abs(dy) > 10 or not math.isfinite(dx) or not math.isfinite(dy):
                continue
            distance = math.hypot(dx, dy)
            p = arena.players.get(pid)
            if not p:
                continue
            p["dx"], p["dy"] = (dx/max(1, distance), dy/max(1, distance))
            p["last_input"] = now
            power = payload.get("power")
            if power is None and payload.get("boost") is True:
                power = "boost"
            arena.use_power(p, power)
    finally:
        if pending:
            arena.pending -= 1
        if pid is not None:
            arena.clients.pop(pid, None)
            arena.players.pop(pid, None)
        await ws.close()
    return ws


if __name__ == "__main__":
    app = create_app(bots=clamp(int(os.getenv("BOTS", "4")), 0, 12),
                     room_code=os.getenv("ROOM_CODE", ""),
                     public_origin=os.getenv("PUBLIC_ORIGIN") or os.getenv("RENDER_EXTERNAL_URL", ""),
                     admin_token=os.getenv("ADMIN_TOKEN", ""))
    web.run_app(app, host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8080")))
