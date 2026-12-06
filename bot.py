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
        self.conversation_locks = {}

        self.database = Database(config.DATABASE_PATH)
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

        self.stop_event = asyncio.Event()

    async def answer_in_thread(self, thread_id, message):
        thread_id = str(thread_id)

        # Get or create a lock for this conversation.
        lock = self.conversation_locks.setdefault(
            thread_id,
            asyncio.Lock(),
        )

        # Only one request can process this conversation at a time.
        async with lock:
            typing_task = None

            question = message.get("content", "").strip()
            message_id = message["id"]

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
                typing_task = asyncio.create_task(keep_typing())

                # Fetch history only after acquiring the lock.
                history = await self.get_thread_history(
                    thread_id=thread_id,
                    current_message_id=message_id,
                )

                answer = await self.llm.ask(
                    conversation_id=thread_id,
                    question=question,
                    history=history,
                )

                # Stop the typing indicator.
                typing_task.cancel()

                await asyncio.gather(
                    typing_task,
                    return_exceptions=True,
                )

                typing_task = None

                # Split long answers.
                chunks = []

                while len(answer) > 1800:
                    split_at = answer.rfind("\n", 0, 1800)

                    if split_at < 900:
                        split_at = 1800

                    chunks.append(answer[:split_at])
                    answer = answer[split_at:].lstrip()

                if answer:
                    chunks.append(answer)

                for chunk in chunks:
                    await self.rest.send_message(
                        thread_id,
                        chunk,
                    )

                await self.database.update_activity(thread_id)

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

    async def get_thread_history(
        self,
        thread_id,
        current_message_id,
        limit=100,
    ):
        """
        Retrieve conversation history from a Fluxer thread.

        Excludes the message currently being processed because
        that message is passed separately to the LLM.
        """

        conversation = await self.database.get_conversation(
            thread_id
        )

        if conversation is None:
            raise ValueError(
                f"Unknown AI conversation: {thread_id}"
            )

        owner_id = str(conversation["owner_id"])
        bot_id = str(self.gateway.bot_user_id)

        messages = []
        before = None

        # Fetch messages, handling pagination.
        while len(messages) < limit:
            requested = min(100, limit - len(messages))

            batch = await self.rest.get_channel_messages(
                thread_id,
                limit=requested,
                before=before,
            )

            if not batch:
                break

            messages.extend(batch)

            if len(batch) < requested:
                break

            before = batch[-1]["id"]

        # REST normally returns newest messages first.
        messages.reverse()

        history = []

        for message in messages:

            message_id = str(message.get("id"))

            # Exclude the message currently being processed.
            if message_id == str(current_message_id):
                continue

            author = message.get("author", {})
            author_id = str(author.get("id", ""))

            content = message.get("content", "").strip()

            if not content:
                continue

            # Only include the original user and this bot.
            if author_id == owner_id:
                role = "user"

            elif author_id == bot_id:
                role = "assistant"

            else:
                continue

            history.append({
                "role": role,
                "content": content,
            })

        return history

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
                await self.rest.send_message(
                    channel_id,
                    "There is no stored AI history to clear. "
                    "Start a new thread with !ask to being a fresh conversation."
                )
                return

            await self.answer_in_thread(
                thread_id=channel_id,
                message=message,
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
