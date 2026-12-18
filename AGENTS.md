# FluxerBot Project Overview

FluxerBot is an AI-powered chatbot designed to facilitate conversational interactions with a Large Language Model (LLM). It features a sophisticated thread-based conversation management system, dynamic infrastructure discovery, and robust connection handling.

## Core Architecture

The project is built with a modular architecture:

- **Bot Orchestrator (`bot.py`)**: The central hub that manages message lifecycle, conversation state, and thread coordination.
- **LLM Client (`llm.py`)**: Handles interactions with the LLM (typically hosted via `llama.cpp`). It manages conversation history, system prompts, and response chunking.
- **Communication Layer**:
    - **Gateway (`gateway.py`)**: Maintains a persistent WebSocket connection for real-time events (messages, heartbeats).
    - **REST Client (`rest.py`)**: Handles standard HTTP requests to the Fluxer platform, including automated retries and rate limit management.
- **Infrastructure Discovery (`discovery.py`)**: Dynamically fetches API and Gateway endpoints from the instance's `.well-known/fluxer` discovery document.
- **Persistence (`database.py`)**: Uses SQLite to store conversation metadata, ownership, and message history.

## Key Features

- **Threaded Conversations**: Automatically creates and manages threads for AI interactions to keep conversation context isolated and organized.
- **History Management**: Contextually retrieves previous message turns to provide the LLM with relevant history.
- **Concurrency Control**: Implements conversation-level locks to ensure consistent processing of AI requests.
- **User Interaction**: Supports both mentions (triggering AI responses) and prefix-based commands (e.g., `!ask`, `!system`).
- **Robust Connectivity**: Handles automatic Gateway reconnections, session resumption, and global rate limiting.

## Technical Stack

- **Language**: Python 3.10+
- **Package Management**: `uv`
- **Database**: `aiosqlite` (SQLite)
- **Networking**: `aiohttp`, `websockets`
- **LLM Backend**: `llama.cpp` (via standard OpenAI-compatible API)

## File Map for Agents

- `bot.py`: Main application entry point and logic for handling messages/threads.
- `llm.py`: Logic for interacting with the LLM and managing history.
- `rest.py`: HTTP client for platform API interaction.
- `gateway.py`: WebSocket client for real-time event streaming.
- `database.py`: SQLite database schema and CRUD operations.
- `discovery.py`: Logic for finding infrastructure URLs.
- `commands.py`: Registry of user-invoked commands and context helpers.
- `config.py`: Environment-based configuration.
- `system_info.py`: Utilities for gathering server hardware/OS stats.
- `gateway_session.json`: Persistent file storing WebSocket session data.
- `fluxerbot.sqlite3`: The local database file.

## Instructions for Agents

- **Adding Commands**: New commands should be registered in `commands.py` using the `@command` decorator.
- **Modifying AI Logic**: Changes to prompt engineering or history handling should be made in `llm.py`.
- **Database Changes**: Any schema updates should be performed in `database.py` and reflected in the `conversations` table.
- **API Integration**: If the Fluxer platform API changes, update `rest.py` or the discovery logic in `discovery.py`.
- **Environment**: Ensure `FLUXER_TOKEN` and `FLUXER_INSTANCE` are set in the `.env` file.
