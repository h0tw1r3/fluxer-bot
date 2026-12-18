import unittest
import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock
from rest import RESTClient, FluxerHTTPError

@pytest.fixture
def mock_discovery():
    discovery = MagicMock()
    discovery.endpoints = {
        "api_public": "https://api.fluxer.app",
        "gateway": "wss://gateway.fluxer.app"
    }
    return discovery

@pytest.mark.asyncio
async def test_rest_client_send_message(mock_discovery):
    client = RESTClient(token="fake_token", discovery=mock_discovery)
    
    # Use MagicMock for request because it's a sync call returning an async context manager
    mock_response = MagicMock()
    mock_response.status = 200
    mock_response.json = AsyncMock(return_value={"status": "ok"})
    # Mock the async context manager protocol methods required by 'async with'
    mock_response.__aenter__.return_value = mock_response
    mock_response.__aexit__.return_value = None
    
    client.session = MagicMock()
    client.session.request.return_value = mock_response
    
    await client.send_message("channel_123", "Hello world")
    
    # Verify the request was made
    args, kwargs = client.session.request.call_args
    assert args[0] == "POST"
    assert "/v1/channels/channel_123/messages" in args[1]
    assert kwargs["json"] == {"content": "Hello world"}

@pytest.mark.asyncio
async def test_rest_client_retry_on_429(mock_discovery):
    client = RESTClient(token="fake_token", discovery=mock_discovery)
    
    # Create mocks that have status and json data, and implement async context manager behavior
    mock_res_429 = MagicMock()
    mock_res_429.status = 429
    mock_res_429.json = AsyncMock(return_value={"retry_after": "0.001"})
    mock_res_429.__aenter__.return_value = mock_res_429
    mock_res_429.__aexit__.return_value = None

    mock_res_200 = MagicMock()
    mock_res_200.status = 200
    mock_res_200.json = AsyncMock(return_value={"status": "ok"})
    mock_res_200.__aenter__.return_value = mock_res_200
    mock_res_200.__aexit__.return_value = None
    
    client.session = MagicMock()
    # side_effect takes a list of return values for successive calls.
    client.session.request.side_effect = [mock_res_429, mock_res_200]
    
    await client.send_message("channel_123", "Hello world")
    
    assert client.session.request.call_count == 2
