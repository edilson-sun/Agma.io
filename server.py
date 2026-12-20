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
from storage import Storage
from engine import (Arena, WIDTH, HEIGHT, TICK, MAX_PLAYERS, POWER_COOLDOWNS,
                    POWER_COST, POWER_NAMES, TEAMS, clamp, new_inventory, migrate_account)

ARENA = web.AppKey("arena", Arena)
CONFIG = web.AppKey("config", dict)


def create_app(*, bots=4, room_code="", public_origin="", admin_token="", data_path=None):
    app = web.Application(client_max_size=8192)
    app[ARENA] = Arena(bots)
    store = Storage(data_path) if data_path else None
    if store: store.load(app[ARENA])
    app[CONFIG] = {"room_code": room_code, "public_origin": public_origin.rstrip("/"), "admin_token": admin_token, "store":store}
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


def save(app):
    store=app[CONFIG]["store"]
    if store: store.save(app[ARENA])

async def periodic_save(app):
    while True:
        await asyncio.sleep(15)
        save(app)

async def simulation_context(app):
    task = asyncio.create_task(app[ARENA].run())
    backup = asyncio.create_task(periodic_save(app))
    yield
    task.cancel()
    backup.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    with contextlib.suppress(asyncio.CancelledError):
        await backup
    save(app)
    for ws in list(app[ARENA].clients.values()):
        await ws.close()


async def index(request):
    return web.FileResponse(ROOT / "public" / "index.html")


async def health(request):
    arena = request.app[ARENA]
    return web.json_response({"status": "ok", "version": "0.6", "game": "orbita", "players": len(arena.clients), "capacity": MAX_PLAYERS, "teams_enabled": arena.rules["teams_enabled"], "room_code_required": bool(request.app[CONFIG]["room_code"])}, headers={"Cache-Control":"no-store"})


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
             "online": k in sessions, "energy": sessions[k]["score"] if k in sessions else None, "coins": a["coins"], "inventory": a["inventory"], "infinite_powers":a.get("infinite_powers",False)}
            for k, a in arena.accounts.items()]


async def admin_state(request):
    check_admin(request)
    arena = request.app[ARENA]
    return web.json_response({"rules": arena.rules, "accounts": account_rows(arena), "power_names":POWER_NAMES,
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
        if key in ("open_registration", "unlimited_boost", "unlimited_powers", "unlimited_coins", "allow_split", "allow_eject", "viruses_enabled", "portals_enabled", "teams_enabled", "chat_enabled") and type(value) is bool:
            rules[key] = value
        elif key == "power_config" and isinstance(value,dict):
            config={k:dict(v) for k,v in arena.rules["power_config"].items()}
            for power,opts in value.items():
                if power not in POWER_COST or not isinstance(opts,dict):
                    raise web.HTTPBadRequest(text="Poder inválido")
                for key2,v in opts.items():
                    if key2=="enabled" and type(v) is bool:pass
                    elif key2 in ("duration","cooldown") and type(v) in (int,float) and math.isfinite(v) and (0.1 if key2=="duration" else 0)<=v<=120:pass
                    elif key2=="price" and type(v) is int and 0<=v<=100000:pass
                    else:raise web.HTTPBadRequest(text="Configuración de poder inválida")
                    config[power][key2]=v
            rules[key]=config
        elif key == "admission" and value in ("everyone", "allowlist"):
            rules[key] = value
        elif key == "max_cells" and type(value) is int and 1 <= value <= 8:
            rules[key] = value
        elif key == "starting_coins" and type(value) is int and 0 <= value <= 1000000:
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
        for power in POWER_COOLDOWNS:
            if arena.infinite(p,power):p["powers"][power]=0
            if not rules["power_config"][power]["enabled"]:p["effects"][power]=0
        if not rules["power_config"]["frost"]["enabled"]:p["slowed"]=0
        if not rules["power_config"]["freeze"]["enabled"]:p["frozen"]=0
        p["cooldown"] = p["powers"]["boost"]
    if rules["admission"] == "allowlist":
        for k, a in list(arena.accounts.items()):
            if not a["allowed"]:
                await disconnect_account(arena, k, "La sala ahora requiere autorización.")
    save(request.app)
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
        arena.grant_mass(p, amount)
    elif action == "grant_coins":
        amount = data.get("amount")
        if type(amount) is not int or not 0 <= amount <= 1_000_000:
            raise web.HTTPBadRequest(text="Cantidad inválida")
        account["coins"] = min(1_000_000_000, account["coins"] + amount)
        for p in arena.players.values():
            if p["account_id"] == key: p["coins"] = account["coins"]
    elif action == "infinite_on" or action == "infinite_off":
        account["infinite_powers"]=action=="infinite_on"
        if account["infinite_powers"]:
            for p in arena.players.values():
                if p["account_id"]==key:
                    for power in POWER_COST:p["powers"][power]=0
    elif action == "grant_powers":
        amount = data.get("amount")
        if type(amount) is not int or not 0 <= amount <= 9999:
            raise web.HTTPBadRequest(text="Cantidad inválida")
        selected=data.get("power")
        if selected is not None and (not isinstance(selected,str) or selected not in POWER_COST):
            raise web.HTTPBadRequest(text="Poder inválido")
        for power in ([selected] if selected else POWER_COST):
            account["inventory"][power] = min(9999, account["inventory"][power] + amount)
    else:
        raise web.HTTPBadRequest(text="Acción no reconocida")
    save(request.app)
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
        existing = {"name": name, "salt": salt, "digest": digest, "banned":False, "allowed":False, "inventory":new_inventory(), "coins":arena.rules["starting_coins"], "infinite_powers":False}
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
        team = join.get("team", "solo")
        if not isinstance(team, str) or team not in TEAMS: team = "solo"
        pid = arena.add_player(name, account_id=account_id, team=team)
        save(request.app)
        arena.pending -= 1
        pending = False
        # Send the welcome message before this client can receive broadcasts.
        await ws.send_json({"type": "welcome", "id": pid, "world": {"width": WIDTH, "height": HEIGHT},
                            "maxPlayers": MAX_PLAYERS, "tickRate": round(1/TICK), "prices": {k:v["price"] for k,v in arena.rules["power_config"].items()}})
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
            p = arena.players.get(pid)
            if not p: continue
            if payload.get("type") == "chat" and arena.rules["chat_enabled"]:
                message = payload.get("message")
                if isinstance(message,str) and now-p["last_chat"]>=1.5:
                    message = "".join(c for c in message.strip() if c.isprintable())[:140]
                    if message:
                        p["last_chat"]=now
                        arena.chat.append({"id": secrets.token_hex(5), "name":p["name"],"team":p["team"],"message":message})
                        arena.chat=arena.chat[-20:]
                continue
            if payload.get("type") == "buy":
                if now-p["last_action"]>=.18:
                    p["last_action"]=now
                    arena.buy(p,payload.get("power"))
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
            arena.action(p, payload.get("action"))
    finally:
        if pending:
            arena.pending -= 1
        if pid is not None:
            arena.clients.pop(pid, None)
            arena.players.pop(pid, None)
            arena.gates.pop(pid,None);arena.barriers.pop(pid,None)
            save(request.app)
        await ws.close()
    return ws


if __name__ == "__main__":
    app = create_app(bots=clamp(int(os.getenv("BOTS", "4")), 0, 12),
                     room_code=os.getenv("ROOM_CODE", ""),
                     public_origin=os.getenv("PUBLIC_ORIGIN") or os.getenv("RENDER_EXTERNAL_URL", ""),
                     admin_token=os.getenv("ADMIN_TOKEN", ""),
                     data_path=os.getenv("DATA_PATH", str(ROOT / "arena.sqlite3")))
    web.run_app(app, host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8080")))
