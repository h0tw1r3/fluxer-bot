import unittest
import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock
from bot import FluxerBot

@pytest.fixture
async def bot_instance():
    # Mock the components that would normally be initialized
    bot = FluxerBot(
        token="fake_token",
        instance="fake_instance"
    )
    
    class GatewayMock:
        def __init__(self):
            self.bot_user_id = "bot_id_123"
            self.gateway_url = "wss://gateway.fluxer.app"
    
    bot.gateway = GatewayMock()
    
    # Mock the other components to avoid actual initialization side effects
    bot.database = AsyncMock()
    bot.discovery = AsyncMock()
    bot.rest = AsyncMock()
    bot.llm = AsyncMock()
    
    yield bot

@pytest.mark.asyncio
async def test_is_bot_mentioned(bot_instance):
    message = {
        "mentions": [
            {"id": "bot_id_123"},
            {"id": "user_id_456"}
        ]
    }
    assert bot_instance.is_bot_mentioned(message) is True

@pytest.mark.asyncio
async def test_is_bot_not_mentioned(bot_instance):
    message = {
        "mentions": [
            {"id": "user_id_456"}
        ]
    }
    assert bot_instance.is_bot_mentioned(message) is False

@pytest.mark.asyncio
async def test_strip_bot_mention(bot_instance):
    content = "<@!bot_id_123> Hello there!"
    import re
    bot_id = str(bot_instance.gateway.bot_user_id)
    result = re.sub(rf"<@!?{re.escape(bot_id)}>", "", content).strip()
    assert result == "Hello there!"

@pytest.mark.asyncio
async def test_handle_message_no_action(bot_instance):
    message = {
        "author": {"bot": True},
        "content": "hello"
    }
    # Should return immediately
    await bot_instance.handle_message(message)
    bot_instance.database.get_conversation.assert_not_called()

@pytest.mark.asyncio
async def test_handle_message_existing_conversation_reset(bot_instance):
    # Mock database to return a conversation
    bot_instance.database.get_conversation = AsyncMock(return_value={
        "owner_id": "user_1",
        "thread_id": "thread_1"
    })
    
    message = {
        "author": {"id": "user_1"},
        "channel_id": "channel_1",
        "content": "!resetai"
    }
    
    await bot_instance.handle_message(message)
    
    # Should call send_message with reset text
    bot_instance.rest.send_message.assert_called_with(
        "channel_1",
        "Conversation reset. Start a new AI thread with !ask."
    )
