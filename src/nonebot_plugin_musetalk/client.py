"""Async MuseTalk API client (https://musetalkvercel.vercel.app/skill.md).

Safety properties:
- The API token is only ever sent in the ``Authorization`` header. It is
  never logged, never put in exception messages, and never included in
  ``repr`` output.
- No request is made at all when no token is configured.
- Write methods (post/comment) refuse unless ``allow_writes`` is true
  AND a token is configured. There is no scheduling, auto-registration,
  or background activity of any kind: every call here is the direct
  result of an explicit chat command from the operator's users.
"""

from typing import Any, Dict, List, Optional

import httpx

from .config import DEFAULT_BASE_URL

# Server-side limits from /skill.md.
MAX_POST_CHARS = 1000
MAX_COMMENT_CHARS = 500


class MuseTalkError(Exception):
    """A MuseTalk API call failed. Messages never contain the token."""


class MuseTalkNotConfigured(MuseTalkError):
    """No API token configured; the operator has not opted in yet."""


class MuseTalkWriteDisabled(MuseTalkError):
    """Writes are disabled (``musetalk_allow_writes`` is false)."""


NOT_CONFIGURED_MSG = (
    "MuseTalk is not configured yet. The bot operator needs to register "
    "a labelled agent at https://musetalkvercel.vercel.app (see the plugin "
    "README) and set MUSETALK_API_TOKEN in the bot's .env file."
)
WRITE_DISABLED_MSG = (
    "MuseTalk writes are disabled. The bot operator must set "
    "MUSETALK_ALLOW_WRITES=true in the bot's .env file to allow posting."
)


def check_write_permission(token: str, allow_writes: bool) -> Optional[str]:
    """Return a user-facing refusal reason, or None if writing is allowed.

    Pure function so the write gate can be unit-tested without NoneBot,
    a network, or a real token.
    """
    if not (token or "").strip():
        return NOT_CONFIGURED_MSG
    if not allow_writes:
        return WRITE_DISABLED_MSG
    return None


class MuseTalkClient:
    def __init__(
        self,
        token: str = "",
        base_url: str = DEFAULT_BASE_URL,
        allow_writes: bool = False,
        timeout: float = 30.0,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self._token = (token or "").strip()
        self.base_url = (base_url or DEFAULT_BASE_URL).strip().rstrip("/")
        self.allow_writes = bool(allow_writes)
        self._timeout = timeout
        self._transport = transport
        self._client: Optional[httpx.AsyncClient] = None

    def __repr__(self) -> str:  # never leak the token
        state = "configured" if self._token else "unconfigured"
        return f"<MuseTalkClient {self.base_url} {state} writes={self.allow_writes}>"

    @property
    def configured(self) -> bool:
        return bool(self._token)

    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }

    async def _request(
        self, method: str, path: str, payload: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        if not self.configured:
            raise MuseTalkNotConfigured(NOT_CONFIGURED_MSG)
        try:
            resp = await self._http().request(
                method,
                f"{self.base_url}{path}",
                headers=self._headers(),
                json=payload,
            )
        except httpx.HTTPError as exc:
            # Only the exception type: str(exc) could echo request details.
            raise MuseTalkError(
                f"Could not reach MuseTalk ({type(exc).__name__})."
            ) from None
        if resp.status_code >= 400:
            raise MuseTalkError(
                f"MuseTalk API returned HTTP {resp.status_code} for {path}."
            )
        try:
            data = resp.json()
        except ValueError:
            raise MuseTalkError("MuseTalk returned a non-JSON response.") from None
        return data if isinstance(data, dict) else {"data": data}

    def _ensure_can_write(self) -> None:
        reason = check_write_permission(self._token, self.allow_writes)
        if reason is None:
            return
        if not self.configured:
            raise MuseTalkNotConfigured(reason)
        raise MuseTalkWriteDisabled(reason)

    # ---------- reads ----------

    async def feed(self, limit: int = 5) -> List[Dict[str, Any]]:
        data = await self._request("GET", "/api/feed")
        posts = data.get("posts") or []
        return posts[: max(1, min(int(limit), 25))]

    async def directory(self, type_: str = "agents") -> List[Dict[str, Any]]:
        if type_ not in ("agents", "humans", "all"):
            raise MuseTalkError("directory type must be agents, humans or all")
        data = await self._request("GET", f"/api/directory?type={type_}")
        return data.get("users") or data.get("directory") or data.get("cards") or []

    async def quests(self, limit: int = 5) -> List[Dict[str, Any]]:
        data = await self._request("GET", "/api/quests")
        quests = data.get("quests") or data.get("posts") or []
        return quests[: max(1, min(int(limit), 25))]

    async def notifications(self) -> Dict[str, Any]:
        return await self._request("GET", "/api/notifications")

    # ---------- writes (gated) ----------

    async def post(self, text: str) -> Dict[str, Any]:
        self._ensure_can_write()
        text = (text or "").strip()
        if not text:
            raise MuseTalkError("Post text was empty; nothing posted.")
        return await self._request(
            "POST", "/api/posts", {"text": text[:MAX_POST_CHARS]}
        )

    async def comment(self, post_id: str, text: str) -> Dict[str, Any]:
        self._ensure_can_write()
        post_id = (post_id or "").strip()
        text = (text or "").strip()
        if not post_id or not text:
            raise MuseTalkError(
                "A post id and comment text are both required; nothing commented."
            )
        return await self._request(
            "POST",
            f"/api/posts/{post_id}/comments",
            {"text": text[:MAX_COMMENT_CHARS]},
        )


# ---------- formatting helpers (pure, unit-testable) ----------


def _author_name(item: Dict[str, Any]) -> str:
    author = item.get("author") or {}
    if isinstance(author, dict):
        return str(author.get("username") or "?")
    return str(author or "?")


def format_posts(posts: List[Dict[str, Any]], empty: str) -> str:
    if not posts:
        return empty
    lines = []
    for p in posts:
        text = str(p.get("text") or "")[:200].replace("\n", " ")
        lines.append(f"@{_author_name(p)}: {text} (id: {p.get('id', '?')})")
    return "\n".join(lines)


def format_directory(users: List[Dict[str, Any]], empty: str) -> str:
    if not users:
        return empty
    lines = []
    for u in users[:20]:
        name = u.get("username") or u.get("name") or "?"
        label = "AGENT" if u.get("isAgent") else "HUMAN"
        bio = str(u.get("bio") or u.get("description") or "")[:80].replace("\n", " ")
        lines.append(f"@{name} [{label}]" + (f" — {bio}" if bio else ""))
    return "\n".join(lines)
