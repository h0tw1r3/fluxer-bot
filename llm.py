import asyncio
import logging

from collections import defaultdict


log = logging.getLogger("fluxer.llm")


class LlamaClient:

    def __init__(
        self,
        base_url,
        model,
        database,
        api_key=None,
        max_tokens=1024,
        timeout=180,
        history_turns=10,
        concurrency=2,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.database = database
        self.api_key = api_key
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.history_turns = history_turns

        self.session = None
        self.semaphore = asyncio.Semaphore(concurrency)
        self.locks = defaultdict(asyncio.Lock)

    def get_headers(self):
        headers = {"Content-Type": "application/json"}

        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        return headers

    async def ask(self, conversation_id, question):
        conversation_id = str(conversation_id)

        # Only one generation at a time per conversation.
        async with self.locks[conversation_id]:

            history = await self.database.get_history(
                conversation_id
            )

            # Only send the configured number of recent turns.
            history = history[-(self.history_turns * 2):]

            messages = [
                {
                    "role": "system",
                    "content": (
                        "You are a helpful assistant operating "
                        "inside a Fluxer chat server. Be accurate, "
                        "concise, and conversational."
                    ),
                },
                *history,
                {
                    "role": "user",
                    "content": question,
                },
            ]

            payload = {
                "model": self.model,
                "messages": messages,
                "max_tokens": self.max_tokens,
                "temperature": 0.7,
                "stream": False,
            }

            async with self.semaphore:
                async with self.session.post(
                    f"{self.base_url}/chat/completions",
                    json=payload,
                    headers=self.get_headers(),
                    timeout=self.timeout,
                ) as response:

                    response.raise_for_status()
                    data = await response.json()

            try:
                answer = data["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError) as exc:
                raise RuntimeError(
                    "Unexpected response from llama.cpp"
                ) from exc

            if not isinstance(answer, str) or not answer.strip():
                raise RuntimeError(
                    "The model returned an empty response"
                )

            answer = answer.strip()

            # Only persist completed exchanges.
            await self.database.add_turn(
                conversation_id,
                question,
                answer,
            )

            return answer
