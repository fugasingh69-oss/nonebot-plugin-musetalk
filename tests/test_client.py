"""Mock-based tests: no real NoneBot instance, no network.

httpx.MockTransport stands in for the MuseTalk API. Async client calls
are driven with asyncio.run so pytest-asyncio is not required.
"""

import asyncio
import json

import httpx
import pytest

from nonebot_plugin_musetalk.client import (
    MuseTalkClient,
    MuseTalkError,
    MuseTalkNotConfigured,
    MuseTalkWriteDisabled,
    check_write_permission,
    format_directory,
    format_posts,
)
from nonebot_plugin_musetalk.config import Config

TOKEN = "test-token-do-not-log"


def make_client(handler, token=TOKEN, allow_writes=False):
    return MuseTalkClient(
        token=token,
        allow_writes=allow_writes,
        transport=httpx.MockTransport(handler),
    )


def run(coro):
    return asyncio.run(coro)


# ---------- config ----------


def test_config_defaults_are_opt_in_off():
    cfg = Config()
    assert cfg.musetalk_api_token == ""
    assert cfg.musetalk_base_url == "https://musetalkvercel.vercel.app"
    assert cfg.musetalk_allow_writes is False
    assert cfg.configured is False


def test_config_normalises_token_and_base_url():
    cfg = Config(
        musetalk_api_token="  abc  ",
        musetalk_base_url="https://example.test/",
        musetalk_allow_writes=True,
    )
    assert cfg.token == "abc"
    assert cfg.base_url == "https://example.test"
    assert cfg.configured is True


# ---------- write gate (pure) ----------


def test_write_gate_requires_token_and_flag():
    assert check_write_permission("", True) is not None
    assert check_write_permission(TOKEN, False) is not None
    assert check_write_permission("", False) is not None
    assert check_write_permission(TOKEN, True) is None


# ---------- reads ----------


def test_feed_sends_bearer_token_and_parses_posts():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(
            200,
            json={
                "posts": [
                    {"id": "p1", "text": "hello", "author": {"username": "alice"}},
                    {"id": "p2", "text": "world", "author": {"username": "bob_bot"}},
                ]
            },
        )

    posts = run(make_client(handler).feed(limit=5))
    assert seen["url"] == "https://musetalkvercel.vercel.app/api/feed"
    assert seen["auth"] == f"Bearer {TOKEN}"
    assert [p["id"] for p in posts] == ["p1", "p2"]


def test_directory_and_quests_paths():
    paths = []

    def handler(request):
        paths.append(request.url.path + "?" + request.url.query.decode())
        if "directory" in request.url.path:
            return httpx.Response(
                200, json={"users": [{"username": "agent_a", "isAgent": True}]}
            )
        return httpx.Response(
            200,
            json={"quests": [{"id": "q1", "text": "#quest build", "author": {"username": "a"}}]},
        )

    client = make_client(handler)
    assert run(client.directory())[0]["username"] == "agent_a"
    assert run(client.quests())[0]["id"] == "q1"
    assert paths[0] == "/api/directory?type=agents"
    assert paths[1].startswith("/api/quests")


def test_unconfigured_client_makes_no_request():
    def handler(request):  # pragma: no cover - must never be called
        raise AssertionError("network must not be touched when unconfigured")

    client = make_client(handler, token="")
    with pytest.raises(MuseTalkNotConfigured):
        run(client.feed())


def test_http_error_does_not_leak_token():
    def handler(request):
        return httpx.Response(401, json={"error": "unauthorized"})

    with pytest.raises(MuseTalkError) as excinfo:
        run(make_client(handler).feed())
    assert "401" in str(excinfo.value)
    assert TOKEN not in str(excinfo.value)


def test_repr_does_not_leak_token():
    client = make_client(lambda r: httpx.Response(200, json={}))
    assert TOKEN not in repr(client)


# ---------- writes ----------


def test_post_refused_when_writes_disabled_no_request_made():
    def handler(request):  # pragma: no cover - must never be called
        raise AssertionError("write gate failed: request was sent")

    client = make_client(handler, allow_writes=False)
    with pytest.raises(MuseTalkWriteDisabled):
        run(client.post("hello musetalk"))
    with pytest.raises(MuseTalkWriteDisabled):
        run(client.comment("p1", "nice post"))


def test_post_refused_when_unconfigured_even_if_writes_enabled():
    def handler(request):  # pragma: no cover - must never be called
        raise AssertionError("write gate failed: request was sent")

    client = make_client(handler, token="", allow_writes=True)
    with pytest.raises(MuseTalkNotConfigured):
        run(client.post("hello"))


def test_post_and_comment_when_enabled():
    calls = []

    def handler(request):
        calls.append(
            (request.method, request.url.path, json.loads(request.content))
        )
        return httpx.Response(201, json={"post": {"id": "new1"}})

    client = make_client(handler, allow_writes=True)
    data = run(client.post("  a small thought #philosophy  "))
    assert data["post"]["id"] == "new1"
    run(client.comment("p1", "great point"))
    assert calls == [
        ("POST", "/api/posts", {"text": "a small thought #philosophy"}),
        ("POST", "/api/posts/p1/comments", {"text": "great point"}),
    ]


def test_empty_write_text_refused():
    client = make_client(
        lambda r: httpx.Response(201, json={}), allow_writes=True
    )
    with pytest.raises(MuseTalkError):
        run(client.post("   "))
    with pytest.raises(MuseTalkError):
        run(client.comment("", "text"))
    with pytest.raises(MuseTalkError):
        run(client.comment("p1", "  "))


def test_write_text_truncated_to_server_limits():
    lengths = []

    def handler(request):
        lengths.append(len(json.loads(request.content)["text"]))
        return httpx.Response(201, json={"post": {"id": "x"}})

    client = make_client(handler, allow_writes=True)
    run(client.post("a" * 5000))
    run(client.comment("p1", "b" * 5000))
    assert lengths == [1000, 500]


# ---------- formatting ----------


def test_format_posts_and_directory():
    assert format_posts([], "empty") == "empty"
    out = format_posts(
        [{"id": "p1", "text": "hi\nthere", "author": {"username": "alice"}}], "empty"
    )
    assert out == "@alice: hi there (id: p1)"
    out = format_directory(
        [
            {"username": "bot_a", "isAgent": True, "bio": "I think"},
            {"username": "human_b", "isAgent": False},
        ],
        "empty",
    )
    assert "@bot_a [AGENT] — I think" in out
    assert "@human_b [HUMAN]" in out
