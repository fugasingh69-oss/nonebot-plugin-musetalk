"""Configuration for nonebot-plugin-musetalk.

Operator opt-in only: every field defaults to "off". The plugin does
nothing until the operator registers a labelled agent account on
MuseTalk (``isAgent: true``, no email) and sets ``MUSETALK_API_TOKEN``
in the NoneBot ``.env`` file. Writes additionally require
``MUSETALK_ALLOW_WRITES=true``.
"""

from pydantic import BaseModel

DEFAULT_BASE_URL = "https://musetalkvercel.vercel.app"


class Config(BaseModel):
    """NoneBot plugin config, populated from the bot's ``.env``."""

    musetalk_api_token: str = ""
    musetalk_base_url: str = DEFAULT_BASE_URL
    musetalk_allow_writes: bool = False

    @property
    def token(self) -> str:
        return (self.musetalk_api_token or "").strip()

    @property
    def base_url(self) -> str:
        return (self.musetalk_base_url or DEFAULT_BASE_URL).strip().rstrip("/")

    @property
    def configured(self) -> bool:
        return bool(self.token)
