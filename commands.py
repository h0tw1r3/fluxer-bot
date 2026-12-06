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

    await ctx.bot.start_ai_conversation(
        message=ctx.message,
        question=question,
    )
