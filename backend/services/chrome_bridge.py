"""Link between Chotuu and the "Chotuu Bridge" extension in YOUR Chrome (folder F:\\local_ai_system\\chrome_bridge).

The extension connects to ws://127.0.0.1:3000/ws/bridge. Before any command, both sides prove they know the pairing
secret (HMAC challenge in both directions), which Chotuu writes into chrome_bridge/pairing.json, so a stranger
program can't pose as either side. Only connections from this PC are accepted."""

import asyncio
import hashlib
import hmac
import json
import logging
import secrets
import uuid
from pathlib import Path

logger = logging.getLogger(__name__)

ROOT = Path(__file__).parent.parent.parent
EXT_DIR = ROOT / "chrome_bridge"
PAIRING_FILE = EXT_DIR / "pairing.json"


def secret() -> str:
    try:
        return json.loads(PAIRING_FILE.read_text(encoding="utf-8"))["secret"]
    except (OSError, ValueError, KeyError):
        s = secrets.token_hex(32)
        EXT_DIR.mkdir(parents=True, exist_ok=True)
        PAIRING_FILE.write_text(json.dumps({"secret": s}), encoding="utf-8")
        return s


def _mac(message: str) -> str:
    return hmac.new(secret().encode(), message.encode(), hashlib.sha256).hexdigest()


class Bridge:
    def __init__(self):
        self.ws = None
        self.pending = {}

    @property
    def connected(self) -> bool:
        return self.ws is not None

    async def serve(self, websocket):
        """Handle one extension connection for as long as it stays open"""
        await websocket.accept()
        nonce = secrets.token_hex(16)
        await websocket.send_text(json.dumps({"type": "challenge", "nonce": nonce}))
        try:
            hello = json.loads(await asyncio.wait_for(websocket.receive_text(), 10))
        except Exception:
            await websocket.close(code=1008)
            return
        if hello.get("type") != "hello" or not hmac.compare_digest(str(hello.get("proof", "")), _mac("client:" + nonce)):
            logger.warning("🔌 Chrome bridge: pairing proof wrong, refused")
            await websocket.close(code=1008)
            return
        await websocket.send_text(json.dumps({"type": "welcome", "proof": _mac("server:" + str(hello.get("nonce", "")))}))
        old, self.ws = self.ws, websocket
        if old:
            try:
                await old.close()
            except Exception:
                pass
        logger.info("🔌 Your Chrome is connected (Chotuu Bridge)")
        try:
            while True:
                msg = json.loads(await websocket.receive_text())
                if msg.get("type") == "result":
                    fut = self.pending.pop(msg.get("id"), None)
                    if fut and not fut.done():
                        fut.set_result(msg)
        except Exception:
            pass
        finally:
            if self.ws is websocket:
                self.ws = None
                logger.info("🔌 Your Chrome disconnected")
            for fut in self.pending.values():
                if not fut.done():
                    fut.set_exception(ConnectionError("your Chrome disconnected"))
            self.pending.clear()

    async def call(self, cmd: str, args: dict = None, timeout: float = 60):
        if not self.ws:
            raise ConnectionError("your Chrome isn't connected")
        cid = uuid.uuid4().hex[:10]
        fut = asyncio.get_running_loop().create_future()
        self.pending[cid] = fut
        await self.ws.send_text(json.dumps({"type": "cmd", "id": cid, "cmd": cmd, "args": args or {}}))
        try:
            msg = await asyncio.wait_for(fut, timeout)
        finally:
            self.pending.pop(cid, None)
        if not msg.get("ok"):
            raise RuntimeError(msg.get("error") or "Chrome command failed")
        return msg.get("result")


bridge = Bridge()
