from unittest.mock import AsyncMock, MagicMock

import pytest

from fluxer_bot.services.llm import LlamaClient


@pytest.mark.asyncio
async def test_llama_client_ask_success():
    # Use AsyncMock so it's both awaitable and has __aenter__
    mock_response = AsyncMock()
    mock_response.status = 200
    mock_response.json.return_value = {"choices": [{"message": {"content": "This is a successful response."}}]}
    # Explicitly set raise_for_status as a regular Mock to avoid RuntimeWarning: coroutine never awaited
    mock_response.raise_for_status = MagicMock()
    mock_response.__aenter__.return_value = mock_response
    mock_response.__aexit__ = AsyncMock()
    
    client = LlamaClient(
        base_url="http://localhost:9931/v1",
        model="test-model",
        max_tokens=100,
        timeout=10,
        history_turns=5
    )
    client.session = MagicMock()
    client.session.post.return_value = mock_response
    
    result = await client.ask(
        conversation_id="test_id",
        question="Hello",
        history=[]
    )
    
    assert result == "This is a successful response."
    
    # Verify that raise_for_status was called
    mock_response.raise_for_status.assert_called_once()

@pytest.mark.asyncio
async def test_llama_client_ask_error():
    mock_resp = AsyncMock()
    mock_resp.status = 404
    # For side_effect to work on a method of an AsyncMock, it must be a regular Mock
    mock_resp.raise_for_status = MagicMock(side_effect=Exception("Not Found"))
    mock_resp.__aenter__.return_value = mock_resp
    mock_resp.__aexit__ = AsyncMock()
    
    client = LlamaClient(
        base_url="http://localhost:9931/v1",
        model="test-model",
        max_tokens=100,
        timeout=10,
        history_turns=5
    )
    client.session = MagicMock()
    client.session.post.return_value = mock_resp

    with pytest.raises(Exception):  # noqa: B017
        await client.ask(
            conversation_id="test_id",
            question="Hello",
            history=[]
        )
