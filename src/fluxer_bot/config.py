import os

from dotenv import load_dotenv

load_dotenv()

DATABASE_PATH = os.getenv("DATABASE_PATH", "fluxerbot.sqlite3")

TOKEN = os.getenv("FLUXER_TOKEN")
INSTANCE = os.getenv("FLUXER_INSTANCE", "https://fluxer.app").rstrip("/")
APPLICATION_ID = os.getenv("FLUXER_APPLICATION_ID")

PREFIX = "!"

SESSION_FILE = "gateway_session.json"

LLAMA_URL = os.getenv("LLAMA_URL", "http://127.0.0.1:9931/v1")
LLAMA_API_KEY = os.getenv("LLAMA_API_KEY") or None
LLAMA_MODEL = os.getenv("LLAMA_MODEL", "local-model")
LLAMA_MAX_TOKENS = int(os.getenv("LLAMA_MAX_TOKENS", "1024"))
LLAMA_TIMEOUT = int(os.getenv("LLAMA_TIMEOUT", "180"))
LLAMA_HISTORY_TURNS = int(os.getenv("LLAMA_HISTORY_TURNS", "10"))
