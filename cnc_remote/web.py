import asyncio
import json
import logging
import secrets
from pathlib import Path

from aiohttp import WSMsgType, web

from cnc_remote.jog import REALTIME, build_jog, jog_allowed

log = logging.getLogger(__name__)
INDEX = Path(__file__).parent / "static" / "index.html"


def handle(bridge, router, msg: str) -> dict | None:
    """Process one phone message; return an error reply or None."""
    try:
        d = json.loads(msg)
        if not isinstance(d, dict):
            return {"error": "expected object"}
        if "rt" in d:
            if d["rt"] not in REALTIME:
                return {"error": "unknown rt"}
            bridge.send_phone(REALTIME[d["rt"]])  # realtime is always allowed
        elif "jog" in d:
            if not jog_allowed(router):
                return {"error": "jog not allowed in state " + router.state}
            j = d["jog"]
            bridge.send_phone(build_jog(j["x"], j["y"], j["z"], j["step"], j["feed"]))
        else:
            return {"error": "unknown message"}
    except (ValueError, TypeError, KeyError) as e:
        return {"error": f"bad message: {e}"}


MAX_FAILS = 20


def make_app(bridge, router, pin: str) -> web.Application:
    fails = 0

    async def index(_):
        return web.FileResponse(INDEX)

    async def ws_handler(req):
        nonlocal fails
        if fails >= MAX_FAILS:
            raise web.HTTPForbidden()
        if not secrets.compare_digest(req.query.get("pin", "").encode(), pin.encode()):
            fails += 1
            if fails == MAX_FAILS:
                log.warning("troppi PIN errati: /ws bloccato fino al riavvio")
            await asyncio.sleep(1)
            raise web.HTTPForbidden()
        ws = web.WebSocketResponse(heartbeat=2)
        await ws.prepare(req)
        q = asyncio.Queue()
        push = q.put_nowait  # runs on the loop thread, never blocks
        bridge.listeners.append(push)

        async def pump():
            while True:
                line = (await q.get()).decode("latin-1").strip("\r\n")
                try:
                    await ws.send_json({"status" if line.startswith("<") else "line": line})
                except Exception:  # socket closed under us
                    return

        task = asyncio.create_task(pump())
        try:
            async for m in ws:
                if m.type == WSMsgType.TEXT and (err := handle(bridge, router, m.data)):
                    await ws.send_json(err)
        finally:
            task.cancel()
            bridge.listeners.remove(push)
            bridge.send_phone(REALTIME["cancel"])  # GRBL ignores it unless jogging
        return ws

    app = web.Application()
    app.add_routes([web.get("/", index), web.get("/ws", ws_handler)])
    return app
