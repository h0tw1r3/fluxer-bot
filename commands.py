import asyncio
import random
from system_info import get_system_info, format_system_info


hello_messages = [
    "Hello {name}!",
    "Hello there {name}!",
    "Greetings {name}!",
    "Hey there {name}!",
    "Hello again {name}!"
]

COMMANDS = {}


def command(name=None, aliases=None):

    def decorator(func):
        command_name = name or func.__name__

        COMMANDS[command_name.lower()] = func

        for alias in aliases or []:
            COMMANDS[alias.lower()] = func

        return func

    return decorator


class Context:

    def __init__(self, bot, message, args):
        self.bot = bot
        self.message = message
        self.args = args

        self.channel_id = message.get("channel_id")
        self.author = message.get("author", {})

    async def send(self, content):
        from rest import MissingPermissions, UnknownChannel

        try:
            return await self.bot.rest.send_message(
                self.channel_id, content
            )

        except MissingPermissions:
            self.bot.log.warning(
                "Missing permission to send in channel %s",
                self.channel_id
            )

        except UnknownChannel:
            self.bot.log.warning(
                "Channel %s is unavailable",
                self.channel_id
            )


@command()
async def ping(ctx):
    await ctx.send("Pong!")


@command()
async def hello(ctx):
    message = random.choice(hello_messages)
    name = ctx.author.get('username', 'there')

    await ctx.send(
        message.format(name=ctx.author.get('username', 'there'))
    )


@command(name="help", aliases=["commands"])
async def help_command(ctx):
    names = sorted(set(COMMANDS.keys()))

    await ctx.send(
        "Available commands: " +
        ", ".join(f"`{name}`" for name in names)
    )

@command(name="system", aliases=["systeminfo", "server"])
async def system(ctx):
    info = await asyncio.to_thread(get_system_info)

    await ctx.send(format_system_info(info))


@command(name="ask", aliases=["ai", "llm"])
async def ask(ctx):
    question = " ".join(ctx.args).strip()

    if not question:
        await ctx.send(
            "Please provide a question. Example: `!ask What is Python?`"
        )
        return

    bot = ctx.bot

    thread_name = question[:97]

    if len(question) > 97:
        thread_name += "..."

    try:
        # Create a thread attached to the original command message.
        thread = await bot.rest.create_thread_from_message(
            channel_id=ctx.channel_id,
            message_id=ctx.message["id"],
            name=thread_name,
            auto_archive_duration=1440,
        )

        thread_id = str(thread["id"])

        # Register the conversation in SQLite.
        await bot.database.create_conversation(
            thread_id=thread_id,
            owner_id=ctx.author["id"],
            parent_channel_id=ctx.channel_id,
            root_message_id=ctx.message["id"],
            model=bot.llm.model,
        )

        # Pass the original message object.
        # answer_in_thread will use its ID to exclude it
        # from the fetched thread history.
        await bot.answer_in_thread(
            thread_id=thread_id,
            message=ctx.message,
        )

    except Exception:
        bot.log.exception("Could not start AI conversation")

        await ctx.send(
            "Sorry, I couldn't start the AI conversation."
        )
