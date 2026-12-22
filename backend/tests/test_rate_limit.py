"""Tests for sliding window rate limiting middleware."""

from __future__ import annotations

from typing import TYPE_CHECKING

import httpx
import pytest

from app.config import AppConfig, AuthConfig, DatabaseConfig
from app.database import DatabaseManager
from app.main import create_app
from app.startup import initialize_databases

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path


@pytest.fixture
def app_config(tmp_path: Path) -> AppConfig:
    return AppConfig(
        debug=True,
        cors_origins=["http://localhost:5173"],
        database=DatabaseConfig(data_dir=str(tmp_path / "data")),
        auth=AuthConfig(
            jwt_secret="test-secret-key-that-is-at-least-32-bytes-long-for-hs256",
            argon2_time_cost=1,
            argon2_memory_cost=8192,
            argon2_parallelism=1,
        ),
        rate_limit_login=3,
        rate_limit_refresh=5,
        rate_limit_general=10,
        # ADR-129: anonymous requests without an Authorization header get
        # the `anon` bucket (split out from `general`). Tune it low here so
        # existing /health tests still exercise the rate-limit guard.
        rate_limit_anon=10,
    )


@pytest.fixture
async def client(app_config: AppConfig) -> AsyncIterator[httpx.AsyncClient]:
    application = create_app(app_config)
    db_manager = DatabaseManager(app_config)
    await initialize_databases(db_manager)
    application.state.db_manager = db_manager
    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test"
    ) as c:
        yield c
    await db_manager.close()


class TestRateLimitLogin:
    """Verify login endpoint rate limiting."""

    async def test_allows_requests_under_limit(
        self, client: httpx.AsyncClient
    ) -> None:
        for _ in range(3):
            resp = await client.post(
                "/api/auth/login",
                json={"username": "x", "password": "y"},
            )
            assert resp.status_code != 429

    async def test_blocks_after_limit_exceeded(
        self, client: httpx.AsyncClient
    ) -> None:
        for _ in range(3):
            await client.post(
                "/api/auth/login",
                json={"username": "x", "password": "y"},
            )
        resp = await client.post(
            "/api/auth/login",
            json={"username": "x", "password": "y"},
        )
        assert resp.status_code == 429

    async def test_returns_retry_after_header(
        self, client: httpx.AsyncClient
    ) -> None:
        for _ in range(3):
            await client.post(
                "/api/auth/login",
                json={"username": "x", "password": "y"},
            )
        resp = await client.post(
            "/api/auth/login",
            json={"username": "x", "password": "y"},
        )
        assert "retry-after" in resp.headers


class TestRateLimitRefresh:
    """Verify refresh endpoint rate limiting."""

    async def test_blocks_after_limit_exceeded(
        self, client: httpx.AsyncClient
    ) -> None:
        for _ in range(5):
            await client.post(
                "/api/auth/refresh",
                json={"refresh_token": "fake"},
            )
        resp = await client.post(
            "/api/auth/refresh",
            json={"refresh_token": "fake"},
        )
        assert resp.status_code == 429


class TestRateLimitGeneral:
    """Verify general endpoint rate limiting."""

    async def test_health_endpoint_rate_limited(
        self, client: httpx.AsyncClient
    ) -> None:
        for _ in range(10):
            await client.get("/health")
        resp = await client.get("/health")
        assert resp.status_code == 429


class TestRateLimitIsolation:
    """Verify rate limits are per-endpoint-category."""

    async def test_login_limit_does_not_affect_health(
        self, client: httpx.AsyncClient
    ) -> None:
        # Exhaust login limit
        for _ in range(3):
            await client.post(
                "/api/auth/login",
                json={"username": "x", "password": "y"},
            )
        # Health should still work
        resp = await client.get("/health")
        assert resp.status_code == 200


@pytest.fixture
def anon_ai_app_config(tmp_path: Path) -> AppConfig:
    """Config with a tiny anon_ai bucket so we can exercise it quickly."""
    return AppConfig(
        debug=True,
        cors_origins=["http://localhost:5173"],
        database=DatabaseConfig(data_dir=str(tmp_path / "data")),
        auth=AuthConfig(
            jwt_secret="test-secret-key-that-is-at-least-32-bytes-long-for-hs256",
            argon2_time_cost=1,
            argon2_memory_cost=8192,
            argon2_parallelism=1,
        ),
        rate_limit_login=200,
        rate_limit_refresh=200,
        rate_limit_general=2000,
        anon_ai_rate_limit=3,
    )


@pytest.fixture
async def anon_ai_client(
    anon_ai_app_config: AppConfig,
) -> AsyncIterator[httpx.AsyncClient]:
    application = create_app(anon_ai_app_config)
    db_manager = DatabaseManager(anon_ai_app_config)
    await initialize_databases(db_manager)
    application.state.db_manager = db_manager
    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test"
    ) as c:
        yield c
    await db_manager.close()


class TestAnonAIRateLimit:
    """Anonymous AI calls use a distinct, stricter bucket (ADR-123, SPEC-123-A)."""

    async def test_anonymous_ai_allowed_under_limit(
        self, anon_ai_client: httpx.AsyncClient,
    ) -> None:
        # Three calls at the limit → none should return 429. The endpoint
        # may return other statuses (404 if no provider, 4xx for bad body),
        # but 429 is the signal we care about here.
        for _ in range(3):
            resp = await anon_ai_client.post(
                "/api/ai/ask", json={"question": "hello", "set_ids": []},
            )
            assert resp.status_code != 429

    async def test_anonymous_ai_blocked_over_limit(
        self, anon_ai_client: httpx.AsyncClient,
    ) -> None:
        for _ in range(3):
            await anon_ai_client.post(
                "/api/ai/ask", json={"question": "hello", "set_ids": []},
            )
        resp = await anon_ai_client.post(
            "/api/ai/ask", json={"question": "hello", "set_ids": []},
        )
        assert resp.status_code == 429

    async def test_anonymous_ai_bucket_does_not_affect_general(
        self, anon_ai_client: httpx.AsyncClient,
    ) -> None:
        # Exhaust the anon_ai bucket
        for _ in range(4):
            await anon_ai_client.post(
                "/api/ai/ask", json={"question": "hello", "set_ids": []},
            )
        # General (non-AI) read endpoint should still be fine
        resp = await anon_ai_client.get("/api/collections")
        assert resp.status_code != 429


@pytest.fixture
def anon_media_app_config(tmp_path: Path) -> AppConfig:
    """Tiny anon and anon_media buckets so both can be exhausted quickly."""
    return AppConfig(
        debug=True,
        cors_origins=["http://localhost:5173"],
        database=DatabaseConfig(data_dir=str(tmp_path / "data")),
        auth=AuthConfig(
            jwt_secret="test-secret-key-that-is-at-least-32-bytes-long-for-hs256",
            argon2_time_cost=1,
            argon2_memory_cost=8192,
            argon2_parallelism=1,
        ),
        rate_limit_anon=3,
        rate_limit_anon_media=5,
    )


@pytest.fixture
async def anon_media_client(
    anon_media_app_config: AppConfig,
) -> AsyncIterator[httpx.AsyncClient]:
    application = create_app(anon_media_app_config)
    db_manager = DatabaseManager(anon_media_app_config)
    await initialize_databases(db_manager)
    application.state.db_manager = db_manager
    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test"
    ) as c:
        yield c
    await db_manager.close()


class TestAnonMediaRateLimit:
    """ADR-262: anonymous image reads use their own bucket, so a static
    site build that reads every element's images is not throttled by the
    small ``anon`` bucket, and does not use it up."""

    async def test_image_reads_not_blocked_by_exhausted_anon(
        self, anon_media_client: httpx.AsyncClient,
    ) -> None:
        for _ in range(3):
            await anon_media_client.get("/api/collections")
        assert (await anon_media_client.get("/api/collections")).status_code == 429
        for path in ("/api/images/missing", "/api/element/missing/images"):
            resp = await anon_media_client.get(path)
            assert resp.status_code != 429, path

    async def test_image_reads_do_not_use_up_anon(
        self, anon_media_client: httpx.AsyncClient,
    ) -> None:
        for _ in range(5):
            await anon_media_client.get("/api/images/missing")
        assert (await anon_media_client.get("/api/collections")).status_code != 429

    async def test_anon_media_blocks_over_its_own_limit(
        self, anon_media_client: httpx.AsyncClient,
    ) -> None:
        for _ in range(5):
            resp = await anon_media_client.get("/api/images/missing")
            assert resp.status_code != 429
        resp = await anon_media_client.get("/api/element/missing/images")
        assert resp.status_code == 429
        assert resp.headers["Retry-After"] == "60"


class TestAnonMediaConfig:
    def test_default_is_300(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("IRIS_RATE_LIMIT_ANON_MEDIA", raising=False)
        assert AppConfig().rate_limit_anon_media == 300

    def test_env_override(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("IRIS_RATE_LIMIT_ANON_MEDIA", "42")
        assert AppConfig().rate_limit_anon_media == 42
