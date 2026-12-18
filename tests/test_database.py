from collections.abc import AsyncIterator
from unittest.mock import MagicMock

import pytest
import pytest_asyncio

from fluxer_bot.services.database import Database


@pytest_asyncio.fixture
async def db(tmp_path) -> AsyncIterator[Database]:
    database = Database(path=tmp_path / "test.sqlite3")
    await database.open()
    try:
        yield database
    finally:
        await database.close()

@pytest.fixture
def mock_discovery():
    discovery = MagicMock()
    discovery.endpoints = {
        "api_public": "https://api.fluxer.app",
        "gateway": "wss://gateway.fluxer.app"
    }
    return discovery

@pytest.mark.asyncio
async def test_db_update_activity(db: Database, monkeypatch: pytest.MonkeyPatch) -> None:
    await db.create_conversation(
        thread_id="thread_1",
        owner_id="user_1",
        parent_channel_id="channel_1",
        root_message_id="msg_1",
        model="test-model",
    )
    before = await db.get_conversation("thread_1")
    assert before is not None

    monkeypatch.setattr("fluxer_bot.services.database.time.time", lambda: before["updated_at"] + 60)
    await db.update_activity("thread_1")

    after = await db.get_conversation("thread_1")
    assert after is not None
    assert after["updated_at"] == before["updated_at"] + 60

@pytest.mark.asyncio
async def test_db_get_nonexistent_conversation(db: Database) -> None:
    assert await db.get_conversation("nonexistent") is None
