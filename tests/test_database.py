import unittest
import asyncio
import pytest
import os
import time
from unittest.mock import patch
from database import Database

@pytest.fixture
async def db_instance(tmp_path):
    # Create a temporary database file
    db_path = str(tmp_path / "test_bot.sqlite3")
    db = Database(db_path)
    await db.open()
    yield db
    await db.close()

@pytest.mark.asyncio
async def test_db_create_conversation(db_instance):
    await db_instance.create_conversation(
        thread_id="thread_1",
        owner_id="user_1",
        parent_channel_id="channel_1",
        root_message_id="msg_1",
        model="test-model"
    )

    conv = await db_instance.get_conversation("thread_1")
    assert conv is not None
    assert conv["thread_id"] == "thread_1"
    assert conv["owner_id"] == "user_1"
    assert conv["model"] == "test-model"

@pytest.mark.asyncio
async def test_db_get_nonexistent_conversation(db_instance):
    conv = await db_instance.get_conversation("nonexistent")
    assert conv is None

@pytest.mark.asyncio
async def test_db_update_activity(db_instance):
    # Use mock to control time.time
    with patch('time.time') as mock_time:
        mock_time.return_value = 1000
        await db_instance.create_conversation(
            thread_id="thread_2",
            owner_id="user_2",
            parent_channel_id="channel_2",
            root_message_id="msg_2",
            model="test-model"
        )

        conv_initial = await db_instance.get_conversation("thread_2")
        initial_time = conv_initial["updated_at"]

        # Advance the mocked time
        mock_time.return_value = 2000
        await db_instance.update_activity("thread_2")

        conv_updated = await db_instance.get_conversation("thread_2")
        assert conv_updated["updated_at"] > initial_time
