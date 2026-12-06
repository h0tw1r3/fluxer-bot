import asyncio
import logging
import signal

import aiohttp

import config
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

        self.discovery = InstanceDiscovery(instance)
        self.rest = RESTClient(token, self.discovery)
        self.gateway = GatewayClient(self, config.SESSION_FILE)
        self.llm = LlamaClient(
            base_url=config.LLAMA_URL,
            model=config.LLAMA_MODEL,
            api_key=config.LLAMA_API_KEY,
            max_tokens=config.LLAMA_MAX_TOKENS,
            timeout=config.LLAMA_TIMEOUT,
            history_turns=config.LLAMA_HISTORY_TURNS,
        )
        self.ai_threads = {}

        self.stop_event = asyncio.Event()


    async def answer_in_thread(self, thread_id, question):
        """Generate an AI response and edit the Thinking message."""

        try:
            thinking = await self.rest.send_message(
                thread_id,
                "Thinking..."
            )

            answer = await self.llm.ask(
                conversation_id=thread_id,
                question=question,
            )

            thinking_id = thinking["id"]

            chunks = []

            while len(answer) > 1800:
                split_at = answer.rfind("\n", 0, 1800)

                if split_at < 900:
                    split_at = 1800

                chunks.append(answer[:split_at])
                answer = answer[split_at:].lstrip()

            if answer:
                chunks.append(answer)

            # Replace the Thinking message.
            await self.rest.edit_message(
                thread_id,
                thinking_id,
                chunks[0],
            )

            # Send remaining response chunks.
            for chunk in chunks[1:]:
                await self.rest.send_message(
                    thread_id,
                    chunk
                )

        except Exception:
            log.exception(
                "AI response failed in thread %s",
                thread_id
            )

            # If possible, replace the placeholder with an error.
            if "thinking" in locals():
                try:
                    await self.rest.edit_message(
                        thread_id,
                        thinking["id"],
                        "Sorry, I couldn't generate a response."
                    )
                except Exception:
                    log.exception("Could not update error message")

    async def handle_message(self, message):
        author = message.get("author", {})

        if author.get("bot"):
            return

        author_id = str(author.get("id"))
        channel_id = str(message.get("channel_id"))
        content = message.get("content", "").strip()

        # Ignore messages from the bot itself.
        if author_id == str(self.gateway.bot_user_id):
            return

        # ----------------------------------------------------
        # Existing AI conversation
        # ----------------------------------------------------

        if channel_id in self.ai_threads:

            # Only the original question author can continue.
            owner_id = self.ai_threads[channel_id]

            if author_id != owner_id:
                return

            if not content:
                return

            # Allow the user to clear their conversation.
            if content.lower() in ("!forget", "!resetai"):
                self.llm.forget(channel_id)

                await self.rest.send_message(
                    channel_id,
                    "Conversation history cleared. "
                    "You can start a new conversation here."
                )
                return

            # Send any ordinary message as a follow-up.
            await self.answer_in_thread(
                thread_id=channel_id,
                question=content,
            )

            return

        # ----------------------------------------------------
        # Normal prefix commands
        # ----------------------------------------------------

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

                        await gateway_task

                        failures = 0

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
