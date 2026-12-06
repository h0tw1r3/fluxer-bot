import asyncio
import json
import logging

import websockets

from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
from websockets.exceptions import ConnectionClosed


log = logging.getLogger("fluxer.gateway")

class GatewayClient:

    def __init__(self, bot, session_file):
        self.bot = bot
        self.session_file = Path(session_file)

        self.session_id = None
        self.sequence = None
        self.gateway_url = None

        self.ws = None
        self.heartbeat_interval = None
        self.heartbeat_task = None
        self.heartbeat_ack = asyncio.Event()

        self.ready = False
        self.bot_user_id = None

        self.load_session()

    @property
    def close_code(self):
        if self.ws is None:
            return None

        if self.ws.close_code is not None:
            return self.ws.close_code

        return none

    def load_session(self):
        if not self.session_file.exists():
            return

        try:
            data = json.loads(self.session_file.read_text())

            self.session_id = data.get("session_id")
            self.sequence = data.get("sequence")
            self.gateway_url = data.get("gateway_url")

            log.info("Loaded previous Gateway session")

        except Exception:
            log.exception("Could not load Gateway session")

    def save_session(self):
        data = {
            "session_id": self.session_id,
            "sequence": self.sequence,
            "gateway_url": self.gateway_url,
        }

        temp = self.session_file.with_suffix(".tmp")
        temp.write_text(json.dumps(data))
        temp.replace(self.session_file)

    def clear_session(self):
        self.session_id = None
        self.sequence = None
        self.session_file.unlink(missing_ok=True)

    async def send(self, op, data=None):
        payload = {"op": op}

        if data is not None:
            payload["d"] = data

        await self.ws.send(json.dumps(payload))

    async def identify(self):
        self.ready = False

        await self.send(2, {
            "token": self.bot.token,
            "properties": {
                "os": "linux",
                "browser": "fluxer-python-bot",
                "device": "fluxer-python-bot",
            }
        })

    async def resume(self):
        if not self.session_id or self.sequence is None:
            await self.identify()
            return

        await self.send(6, {
            "token": self.bot.token,
            "session_id": self.session_id,
            "seq": self.sequence,
        })

        log.info("Attempting Gateway Resume")

    async def heartbeat(self):
        interval = self.heartbeat_interval / 1000

        while True:
            await asyncio.sleep(interval)

            if not self.heartbeat_ack.is_set():
                log.warning(
                    "Gateway heartbeat was not acknoledged; reconnecting"
                )
                await self.ws.close(
                    code=4000,
                    reason="Heartbeat timeout"
                )
                return

            self.heartbeat_ack.clear()
            await self.send(1, self.sequence)

    async def handle_event(self, event_type, data):
        if event_type == "READY":
            self.session_id = data.get("session_id")
            self.bot_user_id = data.get("user", {}).get("id")
            self.ready = True

            self.save_session()

            log.info("Bot connected: %s", self.bot_user_id)

        elif event_type == "RESUMED":
            self.ready = True
            log.info("Gateway session resumed")

        elif event_type == "MESSAGE_CREATE":
            await self.bot.handle_message(data)

    async def dispatch(self, payload):
        event_type = payload.get("t")
        sequence = payload.get("s")

        await self.handle_event(
            event_type,
            payload.get("d", {})
        )

        if isinstance(sequence, int):
            self.sequence = sequence
            self.save_session()

    def build_url(self):
        parts = urlsplit(self.gateway_url)
        params = dict(parse_qsl(parts.query))

        params["v"] = "1"
        params["encoding"] = "json"

        return urlunsplit((
            parts.scheme,
            parts.netloc,
            parts.path,
            urlencode(params),
            parts.fragment
        ))

    async def connect(self):
        self.ready = False

        async with websockets.connect(
            self.build_url(),
            ping_interval=20,
            ping_timeout=20,
            close_timeout=5,
        ) as self.ws:

            try:
                async for raw in self.ws:
                    payload = json.loads(raw)
                    op = payload.get("op")

                    if op == 10:
                        self.heartbeat_interval = (
                            payload["d"]["heartbeat_interval"]
                        )

                        self.heartbeat_ack.set()

                        self.heartbeat_task = asyncio.create_task(
                            self.heartbeat()
                        )

                        if self.session_id and self.sequence is not None:
                            await self.resume()
                        else:
                            await self.identify()

                    elif op == 0:
                        await self.dispatch(payload)

                    elif op == 1:
                        self.heartbeat_ack.clear()
                        await self.send(1, self.sequence)

                    elif op == 11:
                        self.heartbeat_ack.set()

                    elif op == 7:
                        log.warning("Gateway requested reconnect")
                        await self.ws.close(code=4000)
                        break

                    elif op == 9:
                        log.warning("Gateway invalidated session")

                        can_resume = payload.get("d") is True

                        if not can_resume:
                            self.clear_session()

                        await self.ws.close(code=4000)
                        break

            except ConnectionClosed as exc:
                log.info(
                    "Gateway disconnected: code=%s reason=%s",
                    exc.code,
                    exc.reason or "No reason provided",
                )

            finally:
                if self.heartbeat_task:
                    self.heartbeat_task.cancel()

                    await asyncio.gather(
                        self.heartbeat_task,
                        return_exceptions=True
                    )

                    self.heartbeat_task = None
