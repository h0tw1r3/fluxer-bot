from urllib.parse import urlsplit


class InstanceDiscovery:

    REQUIRED_ENDPOINTS = {
        "api_public": {"https"},
        "gateway": {"wss", "ws"},
    }

    OPTIONAL_ENDPOINTS = {
        "media": {"https", "http"},
        "static_cdn": {"https", "http"},
        "upload_relay": {"https", "http"},
    }

    def __init__(self, instance):
        self.instance = instance
        self.data = None
        self.endpoints = {}
        self.api_code_version = None

    @staticmethod
    def validate_url(name, value, schemes):
        if not isinstance(value, str):
            raise ValueError(f"Invalid endpoint: {name}")

        parts = urlsplit(value)

        if (
            parts.scheme not in schemes
            or not parts.hostname
            or parts.username
            or parts.password
            or parts.fragment
        ):
            raise ValueError(f"Invalid URL for {name}: {value}")

        return value.rstrip("/")

    async def fetch(self, session):
        url = f"{self.instance}/.well-known/fluxer"

        async with session.get(url) as response:
            response.raise_for_status()
            data = await response.json()

        if not isinstance(data, dict):
            raise ValueError("Invalid discovery document")

        endpoints = data.get("endpoints")

        if not isinstance(endpoints, dict):
            raise ValueError("Missing endpoints object")

        validated = {}

        for name, schemes in self.REQUIRED_ENDPOINTS.items():
            validated[name] = self.validate_url(
                name,
                endpoints.get(name),
                schemes
            )

        for name, schemes in self.OPTIONAL_ENDPOINTS.items():
            value = endpoints.get(name)

            if value is not None:
                validated[name] = self.validate_url(
                    name,
                    value,
                    schemes
                )

        changed = (
            self.endpoints != validated
            or self.api_code_version != data.get("api_code_version")
        )

        self.data = data
        self.endpoints = validated
        self.api_code_version = data.get("api_code_version")

        return changed
