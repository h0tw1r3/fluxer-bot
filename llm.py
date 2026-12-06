
import asyncio
import logging

import aiohttp


log = logging.getLogger("fluxer.llm")


class LlamaClient:

    def __init__(
        self,
        base_url,
        model,
        api_key=None,
        max_tokens=1024,
        timeout=180,
        history_turns=10,
        concurrency=2,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.max_tokens = max_tokens
        self.timeout = aiohttp.ClientTimeout(total=timeout)

        self.history_turns = history_turns
        self.histories = {}

        self.semaphore = asyncio.Semaphore(concurrency)

    def get_headers(self):
        headers = {
            "Content-Type": "application/json"
        }

        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        return headers


    async def ask(self, conversation_id, question):
        """Ask a question within a persistent conversation."""

        conversation_id = str(conversation_id)

        history = self.histories.get(conversation_id, [])

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a helpful assistant operating inside "
                    "a Fluxer chat server. Be accurate, concise, "
                    "and conversational."
                )
            },
            *history,
            {
                "role": "user",
                "content": question
            }
        ]

        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": self.max_tokens,
            "temperature": 0.7,
            "stream": False,
        }

        async with self.semaphore:
            async with self._request(payload) as response:
                data = await response.json()

        try:
            answer = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(
                "Unexpected response from llama.cpp"
            ) from exc

        if not isinstance(answer, str) or not answer.strip():
            raise RuntimeError("The model returned an empty response")

        history.extend([
            {"role": "user", "content": question},
            {"role": "assistant", "content": answer},
        ])

        self.histories[conversation_id] = history[
            -(self.history_turns * 2):
        ]

        return answer.strip()

    def _request(self, payload):
        """Create the HTTP request context."""

        return self._session().post(
            f"{self.base_url}/chat/completions",
            json=payload,
            headers=self.get_headers(),
            timeout=self.timeout,
        )

    def _session(self):
        session = getattr(self, "session", None)

        if session is None or session.closed:
            raise RuntimeError("LLM HTTP session is not configured")

        return session

    def forget(self, conversation_id):
        """Clear a conversation's history."""

        self.histories.pop(str(conversation_id), None)

    def clear(self):
        """Clear all conversation histories."""

        self.histories.clear()
