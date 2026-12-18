import asyncio
import json
import time

import aiohttp


class FluxerError(Exception):
    pass


class FluxerHTTPError(FluxerError):
    def __init__(self, status, code=None, message=None):
        self.status = status
        self.code = code
        self.message = message or "Unknown API error"
        super().__init__(f"HTTP {status}: {self.message}")


class MissingPermissions(FluxerHTTPError):
    pass


class UnknownChannel(FluxerHTTPError):
    pass


class RESTClient:

    def __init__(self, token, discovery):
        self.token = token
        self.discovery = discovery
        self.session = None

        self.global_lock = asyncio.Lock()
        self.global_block_until = 0.0

    async def request(self, method, path, **kwargs):
        base = self.discovery.endpoints["api_public"].rstrip("/")
        url = f"{base}/v1{path}"

        headers = dict(kwargs.pop("headers", {}))
        headers["Authorization"] = f"Bot {self.token}"

        for attempt in range(6):

            async with self.global_lock:
                delay = self.global_block_until - time.monotonic()

            if delay > 0:
                await asyncio.sleep(delay)

            async with self.session.request(
                method,
                url,
                headers=headers,
                **kwargs
            ) as response:

                if response.status == 429:
                    try:
                        body = await response.json()
                    except Exception:  # noqa: BLE001
                        body = {}

                    retry_after = body.get("retry_after")

                    if retry_after is None:
                        retry_after = response.headers.get(
                            "Retry-After", 1
                        )

                    retry_after = max(0.001, float(retry_after))

                    if body.get("global"):
                        async with self.global_lock:
                            self.global_block_until = max(
                                self.global_block_until,
                                time.monotonic() + retry_after
                            )

                    if attempt == 5:
                        raise FluxerHTTPError(
                            429,
                            body.get("code"),
                            body.get("message")
                        )

                    await asyncio.sleep(retry_after)
                    continue

                try:
                    body = await response.json()
                except Exception:  # noqa: BLE001
                    body = None

                if response.status >= 400:
                    code = body.get("code") if isinstance(body, dict) else None
                    message = body.get("message") if isinstance(body, dict) else response.reason

                    if response.status == 403:
                        raise MissingPermissions(
                            response.status, code, message
                        )

                    if response.status == 404:
                        raise UnknownChannel(
                            response.status, code, message
                        )

                    raise FluxerHTTPError(
                        response.status, code, message
                    )

                if response.status == 204:
                    return None

                return body

        raise RuntimeError("Retry limit exceeded")

    async def send_message(self, channel_id, content):
        return await self.request(
            "POST",
            f"/channels/{channel_id}/messages",
            json={"content": content}
        )


    async def trigger_typing(self, channel_id):
        """Show the bot's typing indicator in a channel or thread."""

        return await self.request(
            "POST",
            f"/channels/{channel_id}/typing",
        )

    async def get_channel_messages(
        self,
        channel_id,
        limit=100,
        before=None,
    ):
        """Retrieve messages from a channel or thread."""

        params = {"limit": min(limit, 100)}

        if before:
            params["before"] = before

        return await self.request(
            "GET",
            f"/channels/{channel_id}/messages",
            params=params,
        )

    async def get_message(self, channel_id, message_id):
        """Retrieve an individual message."""

        return await self.request(
            "GET",
            f"/channels/{channel_id}/messages/{message_id}",
        )

    async def create_thread_from_message(
        self,
        channel_id,
        message_id,
        name,
        auto_archive_duration=1440,
    ):
        """Create a public thread attached to an existing message."""

        return await self.request(
            "POST",
            f"/channels/{channel_id}/messages/{message_id}/threads",
            json={
                "name": name[:100],
                "auto_archive_duration": auto_archive_duration,
            },
        )

    async def edit_message(self, channel_id, message_id, content):
        """Edit an existing bot-authored message."""

        return await self.request(
            "PATCH",
            f"/channels/{channel_id}/messages/{message_id}",
            json={
                "content": content,
            },
        )


    async def send_image(
        self,
        channel_id,
        image_bytes,
        filename="generated.png",
        content="Here's your generated image!",
    ):
        form = aiohttp.FormData()

        payload = {
            "content": content,
            "attachments": [
                {
                    "id": 0,
                    "filename": filename,
                }
            ],
        }

        form.add_field(
            "payload_json",
            json.dumps(payload),
            content_type="application/json",
        )

        form.add_field(
            "files[0]",
            image_bytes,
            filename=filename,
            content_type="image/png",
        )

        # Send using your existing authenticated HTTP session
        # and discovered API base URL.
        return await self.multipart_request(
            "POST",
            f"/channels/{channel_id}/messages",
            data=form,
        )
