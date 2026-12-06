import asyncio
import logging
import signal

import aiohttp

import config

from database import Database
from llm import LlamaClient
from discovery import InstanceDiscovery
from rest import RESTClient
from gateway import GatewayClient
from commands import COMMANDS, Context


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)

log = logging.getLogger("fluxer")


class FluxerBot:

    def __init__(self, token, instance):
        self.token = token
        self.instance = instance

        self.log = log

        self.database = Database(config.DATABASE_PATH)
        self.discovery = InstanceDiscovery(instance)
        self.rest = RESTClient(token, self.discovery)
        self.gateway = GatewayClient(self, config.SESSION_FILE)
        self.llm = LlamaClient(
            base_url=config.LLAMA_URL,
            model=config.LLAMA_MODEL,
            api_key=config.LLAMA_API_KEY,
            database=self.database,
            max_tokens=config.LLAMA_MAX_TOKENS,
            timeout=config.LLAMA_TIMEOUT,
            history_turns=config.LLAMA_HISTORY_TURNS,
        )
        self.ai_threads = {}

        self.stop_event = asyncio.Event()

    async def answer_in_thread(self, thread_id, question):
        typing_task = None

        async def keep_typing():
            while True:
                try:
                    await self.rest.trigger_typing(thread_id)
                except Exception:
                    self.log.exception(
                        "Could not trigger typing indicator"
                    )

                await asyncio.sleep(7)

        try:
            # Start the typing indicator immediately.
            typing_task = asyncio.create_task(keep_typing())

            # Generate the response.
            answer = await self.llm.ask(
                conversation_id=thread_id,
                question=question,
            )

            # Stop refreshing the typing indicator.
            typing_task.cancel()

            await asyncio.gather(
                typing_task,
                return_exceptions=True,
            )
            typing_task = None

            # Split long responses.
            chunks = []

            while len(answer) > 1800:
                split_at = answer.rfind("\n", 0, 1800)

                if split_at < 900:
                    split_at = 1800

                chunks.append(answer[:split_at])
                answer = answer[split_at:].lstrip()

            if answer:
                chunks.append(answer)

            # Send the response.
            for chunk in chunks:
                await self.rest.send_message(
                    thread_id,
                    chunk,
                )

        except Exception:
            self.log.exception(
                "AI response failed in thread %s",
                thread_id,
            )

            try:
                await self.rest.send_message(
                    thread_id,
                    "Sorry, I couldn't generate a response.",
                )
            except Exception:
                self.log.exception(
                    "Could not send AI error message"
                )

        finally:
            if typing_task is not None:
                typing_task.cancel()

                await asyncio.gather(
                    typing_task,
                    return_exceptions=True,
                )

    async def handle_message(self, message):
        author = message.get("author", {})

        if author.get("bot"):
            return

        author_id = str(author.get("id"))
        channel_id = str(message.get("channel_id"))
        content = message.get("content", "").strip()

        if author_id == str(self.gateway.bot_user_id):
            return

        # Check whether this channel is a registered AI thread.
        conversation = await self.database.get_conversation(
            channel_id
        )

        if conversation is not None:
            # Only the original question author can use it.
            if author_id != conversation["owner_id"]:
                return

            if not content:
                return

            if content.lower() in ("!forget", "!resetai"):
                await self.database.forget(channel_id)

                await self.rest.send_message(
                    channel_id,
                    "Conversation history cleared. "
                    "You can continue with a fresh question."
                )
                return

            await self.answer_in_thread(
                thread_id=channel_id,
                question=content,
            )

            return

        # Normal prefix commands.
        if not content.startswith(config.PREFIX):
            return

        parts = content[len(config.PREFIX):].split()

        if not parts:
            return

        name = parts[0].lower()
        args = parts[1:]

        callback = COMMANDS.get(name)

        if callback is None:
            return

        ctx = Context(self, message, args)

        try:
            await callback(ctx)

        except Exception:
            log.exception("Command failed: %s", name)

    async def start(self):
        loop = asyncio.get_running_loop()

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(
                    sig,
                    self.stop_event.set
                )
            except NotImplementedError:
                pass

        await self.database.open()

        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=30)
        ) as session:

            self.rest.session = session
            self.llm.session = session

            failures = 0

            try:
                while not self.stop_event.is_set():

                    try:
                        old_gateway = self.gateway.gateway_url

                        await self.discovery.fetch(session)

                        new_gateway = (
                            self.discovery.endpoints["gateway"]
                        )

                        if old_gateway and old_gateway != new_gateway:
                            log.warning(
                                "Gateway changed; clearing old session"
                            )
                            self.gateway.clear_session()

                        self.gateway.gateway_url = new_gateway

                        gateway_task = asyncio.create_task(
                            self.gateway.connect()
                        )

                        stop_task = asyncio.create_task(
                            self.stop_event.wait()
                        )

                        done, pending = await asyncio.wait(
                            [gateway_task, stop_task],
                            return_when=asyncio.FIRST_COMPLETED
                        )

                        if stop_task in done:
                            gateway_task.cancel()

                            await asyncio.gather(
                                gateway_task,
                                return_exceptions=True
                            )

                            break

                        stop_task.cancel()

                        await asyncio.gather(
                            stop_task,
                            return_exceptions=True
                        )

                        try:
                            await gateway_task
                            failures = 0
                        except asyncio.CancelledError:
                            raise
                        except Exception as exc:
                            from websockets.exceptions import ConnectionClosed

                            if isinstance(exc, ConnectionClosed):
                                log.info(
                                    "Gateway connection closed: %s",
                                    exc,
                                )
                                failures = 0
                            else:
                                failures += 1
                                log.exception("Gateway connection failed")

                    except asyncio.CancelledError:
                        raise

                    except Exception:
                        failures += 1
                        log.exception("Gateway connection failed")

                    if self.stop_event.is_set():
                        break

                    delay = min(2 ** min(failures, 6), 60)

                    log.info("Reconnecting in %s seconds", delay)

                    try:
                        await asyncio.wait_for(
                            self.stop_event.wait(),
                            timeout=delay
                        )
                    except asyncio.TimeoutError:
                        pass

            finally:
                self.rest.session = None
                await self.database.close()
                log.info("Bot stopped cleanly")


async def main():
    if not config.TOKEN:
        raise RuntimeError("FLUXER_TOKEN is missing")

    bot = FluxerBot(config.TOKEN, config.INSTANCE)
    await bot.start()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
