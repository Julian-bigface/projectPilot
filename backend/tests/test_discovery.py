from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.domains.discovery.queries.cache import MOST_POPULAR_FEED_TTL, TRENDING_FEED_TTL
from app.domains.discovery.rules import (
    apply_trending_deltas,
    build_hot_release_query,
    build_most_popular_query,
    build_topic_query,
    compute_trending_deltas,
    is_rss_aggregate_description,
    merge_enriched,
    parse_trending_rss_xml,
    pick_repo_description,
    repo_from_github_json,
    repo_from_rss_stub,
    trending_period_key,
    trending_rss_url,
)
from app.domains.discovery.schemas.snapshot import TrendingSnapshotEntry
from app.domains.discovery.services.history import list_trending_history, record_trending_history
from app.services.translation_cache import store_many

SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Trending</title>
    <item>
      <title>foo/bar</title>
      <link>https://github.com/foo/bar</link>
      <description>⭐ 1,234 | 🍴 56</description>
    </item>
    <item>
      <title>acme/demo</title>
      <link>https://github.com/acme/demo</link>
      <description>⭐ 500 | 🍴 10</description>
    </item>
  </channel>
</rss>
"""

SAMPLE_RSS_V2 = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Trending</title>
    <item>
      <title>new/repo</title>
      <link>https://github.com/new/repo</link>
      <description>⭐ 100 | 🍴 1</description>
    </item>
    <item>
      <title>foo/bar</title>
      <link>https://github.com/foo/bar</link>
      <description>⭐ 1,300 | 🍴 60</description>
    </item>
  </channel>
</rss>
"""


@asynccontextmanager
async def _session():
    """取 client fixture 覆盖后的测试库会话，用于直接读写 SQLite。"""
    from app.core.database import get_db
    from app.main import app

    gen = app.dependency_overrides[get_db]()
    session = await gen.__anext__()
    try:
        yield session
    finally:
        await gen.aclose()


def test_trending_and_most_popular_ttl_one_hour():
    assert TRENDING_FEED_TTL.total_seconds() == 3600
    assert MOST_POPULAR_FEED_TTL.total_seconds() == 3600


def test_compute_trending_deltas():
    current = parse_trending_rss_xml(SAMPLE_RSS_V2)
    previous = [
        TrendingSnapshotEntry(full_name="foo/bar", rank=1, stars=1234, forks=56),
    ]
    deltas = compute_trending_deltas(current, previous)
    assert deltas["foo/bar"].stars == 66
    assert deltas["foo/bar"].forks == 4
    assert deltas["foo/bar"].rank == -1
    assert deltas["new/repo"].is_new is True
    assert deltas["new/repo"].rank is None


def test_apply_trending_deltas():
    items = parse_trending_rss_xml(SAMPLE_RSS_V2)
    previous = [TrendingSnapshotEntry(full_name="foo/bar", rank=1, stars=1234, forks=56)]
    deltas = compute_trending_deltas(items, previous)
    merged = apply_trending_deltas(items, deltas)
    foo = next(item for item in merged if item.full_name == "foo/bar")
    assert foo.delta is not None
    assert foo.delta.stars == 66


@pytest.mark.asyncio
async def test_trending_baseline_after_second_fetch(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    call = 0

    async def fake_fetch(_time_range: str) -> str:
        nonlocal call
        call += 1
        return SAMPLE_RSS if call == 1 else SAMPLE_RSS_V2

    monkeypatch.setattr(
        "app.domains.discovery.services.trending.fetch_trending_rss_xml",
        fake_fetch,
    )

    res1 = await client.get("/discovery/trending?range=daily&fresh=true")
    assert res1.status_code == 200
    assert res1.json()["baseline_at"] is None

    res2 = await client.get("/discovery/trending?range=daily&fresh=true")
    assert res2.status_code == 200
    data2 = res2.json()
    assert data2["baseline_at"] is not None
    foo = next(item for item in data2["items"] if item["full_name"] == "foo/bar")
    assert foo["delta"]["stars"] == 66
    assert foo["delta"]["rank"] == -1
    new_item = next(item for item in data2["items"] if item["full_name"] == "new/repo")
    assert new_item["delta"]["is_new"] is True


    assert trending_rss_url("weekly") == (
        "https://mshibanami.github.io/GitHubTrendingRSS/weekly/all.xml"
    )


def test_parse_trending_rss_xml():
    items = parse_trending_rss_xml(SAMPLE_RSS)
    assert len(items) == 2
    assert items[0].full_name == "foo/bar"
    assert items[0].rank == 1
    assert items[0].stars == 1234
    assert items[0].forks == 56
    assert items[0].language is None
    assert items[0].description is None
    assert items[1].full_name == "acme/demo"
    assert items[1].stars == 500


def test_is_rss_aggregate_description():
    assert is_rss_aggregate_description("Learn it. " + "▒" * 10)
    assert is_rss_aggregate_description("x" * 400)
    assert is_rss_aggregate_description("⭐ 1,234 | 🍴 56")
    assert not is_rss_aggregate_description("Short GitHub tagline")


def test_parse_trending_rss_pagination_slice():
    items = parse_trending_rss_xml(SAMPLE_RSS)
    page_size = 1
    page = 2
    start = (page - 1) * page_size
    page_items = items[start : start + page_size]
    assert len(page_items) == 1
    assert page_items[0].full_name == "acme/demo"
    assert page_items[0].rank == 2


def test_merge_enriched_preserves_rss_stars():
    base = repo_from_rss_stub(
        rank=2,
        full_name="acme/demo",
        html_url="https://github.com/acme/demo",
        description="from rss",
        stars=500,
        forks=10,
    )
    enriched = repo_from_github_json(
        {
            "full_name": "acme/demo",
            "name": "demo",
            "html_url": "https://github.com/acme/demo",
            "stargazers_count": 999,
            "forks_count": 99,
            "language": "Rust",
            "topics": ["cli"],
            "owner": {"login": "acme", "avatar_url": "https://github.com/acme.png"},
        },
        rank=2,
    )
    merged = merge_enriched(base, enriched)
    assert merged.stars == 500
    assert merged.forks == 10
    assert merged.language == "Rust"
    assert merged.description == "from rss"


def test_pick_repo_description_drops_rss_body():
    base = repo_from_rss_stub(
        rank=1,
        full_name="foo/bar",
        html_url="https://github.com/foo/bar",
        description="Long RSS " * 80,
        stars=100,
        forks=5,
    )
    enriched = repo_from_github_json(
        {
            "full_name": "foo/bar",
            "name": "bar",
            "html_url": "https://github.com/foo/bar",
            "description": "GitHub one-liner",
            "stargazers_count": 100,
            "owner": {"login": "foo"},
        },
        rank=1,
    )
    assert pick_repo_description(base, enriched) == "GitHub one-liner"


def test_merge_enriched_prefers_github_description():
    base = repo_from_rss_stub(
        rank=1,
        full_name="foo/bar",
        html_url="https://github.com/foo/bar",
        description="Long RSS body with README excerpt " * 50,
        stars=100,
        forks=5,
    )
    enriched = repo_from_github_json(
        {
            "full_name": "foo/bar",
            "name": "bar",
            "html_url": "https://github.com/foo/bar",
            "description": "Short GitHub tagline",
            "stargazers_count": 100,
            "forks_count": 5,
            "language": "Go",
            "owner": {"login": "foo"},
        },
        rank=1,
    )
    merged = merge_enriched(base, enriched)
    assert merged.description == "Short GitHub tagline"


def test_merge_enriched_fills_stars_when_rss_missing():
    base = repo_from_rss_stub(
        rank=1,
        full_name="foo/bar",
        html_url="https://github.com/foo/bar",
        description="desc",
        stars=0,
        forks=0,
    )
    enriched = repo_from_github_json(
        {
            "full_name": "foo/bar",
            "name": "bar",
            "html_url": "https://github.com/foo/bar",
            "stargazers_count": 1234,
            "forks_count": 56,
            "language": "TypeScript",
            "topics": ["web"],
            "owner": {"login": "foo", "avatar_url": "https://github.com/foo.png"},
        },
        rank=1,
    )
    merged = merge_enriched(base, enriched)
    assert merged.stars == 1234
    assert merged.forks == 56
    assert merged.language == "TypeScript"


def test_needs_github_enrich_ignores_empty_topics():
    from app.domains.discovery.rules import needs_github_enrich

    item = repo_from_github_json(
        {
            "full_name": "foo/bar",
            "name": "bar",
            "html_url": "https://github.com/foo/bar",
            "stargazers_count": 100,
            "forks_count": 1,
            "language": "Go",
            "topics": [],
            "owner": {"login": "foo", "avatar_url": "https://github.com/foo.png"},
        },
        rank=1,
    )
    assert needs_github_enrich(item) is False


def test_build_hot_release_query():
    q = build_hot_release_query()
    assert "stars:>10" in q
    assert "archived:false" in q
    assert "pushed:>=" in q


def test_build_most_popular_query():
    q = build_most_popular_query()
    assert "stars:>1000" in q
    assert "created:<" in q
    assert "pushed:>=" in q


def test_build_topic_query():
    assert build_topic_query("rust") == "topic:rust stars:>10 archived:false"
    assert build_topic_query("topic:python") == "topic:python stars:>10 archived:false"


@pytest.mark.asyncio
async def test_trending_api_returns_rss_without_enrich(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_fetch(_time_range: str) -> str:
        return SAMPLE_RSS

    monkeypatch.setattr(
        "app.domains.discovery.services.trending.fetch_trending_rss_xml",
        fake_fetch,
    )

    res = await client.get("/discovery/trending?range=weekly&page=1&per_page=10")
    assert res.status_code == 200
    data = res.json()
    assert data["source"] == "rss"
    assert len(data["items"]) == 2
    assert data["items"][0]["full_name"] == "foo/bar"
    assert data["items"][0]["language"] is None


@pytest.mark.asyncio
async def test_trending_connect_error_returns_502_without_cache(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_fetch(_time_range: str) -> str:
        raise httpx.ConnectError("proxy tls failed")

    monkeypatch.setattr(
        "app.domains.discovery.services.trending.fetch_trending_rss_xml",
        fake_fetch,
    )

    res = await client.get("/discovery/trending?range=weekly&fresh=true")
    assert res.status_code == 502
    assert "无法连接趋势 RSS" in res.json()["detail"]


@pytest.mark.asyncio
async def test_trending_connect_error_falls_back_to_stale_cache(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def ok_fetch(_time_range: str) -> str:
        return SAMPLE_RSS

    monkeypatch.setattr(
        "app.domains.discovery.services.trending.fetch_trending_rss_xml",
        ok_fetch,
    )
    first = await client.get("/discovery/trending?range=weekly")
    assert first.status_code == 200

    async with _session() as db:
        await db.execute(
            text("UPDATE discovery_feed_cache SET cached_at = :at WHERE cache_key = :key"),
            {
                "at": (datetime.now(UTC) - timedelta(hours=3)).isoformat(),
                "key": "trending:weekly",
            },
        )
        await db.commit()

    async def fail_fetch(_time_range: str) -> str:
        raise httpx.ConnectError("")

    monkeypatch.setattr(
        "app.domains.discovery.services.trending.fetch_trending_rss_xml",
        fail_fetch,
    )
    stale = await client.get("/discovery/trending?range=weekly")
    assert stale.status_code == 200
    assert stale.json()["items"][0]["full_name"] == "foo/bar"

    fresh = await client.get("/discovery/trending?range=weekly&fresh=true")
    assert fresh.status_code == 502
    assert "ConnectError" in fresh.json()["detail"]


@pytest.mark.asyncio
async def test_trending_api_uses_feed_cache(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = 0

    async def fake_fetch(_time_range: str) -> str:
        nonlocal calls
        calls += 1
        return SAMPLE_RSS

    monkeypatch.setattr(
        "app.domains.discovery.services.trending.fetch_trending_rss_xml",
        fake_fetch,
    )

    await client.get("/discovery/trending?range=weekly")
    await client.get("/discovery/trending?range=weekly")
    assert calls == 1


@pytest.mark.asyncio
async def test_repos_enrich_parallel(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "github_token", "test-token")

    async def fake_github_repo(client, base, token):  # noqa: ARG001
        owner, repo = base.full_name.split("/", 1)
        return repo_from_github_json(
            {
                "full_name": f"{owner}/{repo}",
                "name": repo,
                "html_url": f"https://github.com/{owner}/{repo}",
                "description": "demo",
                "stargazers_count": 100,
                "forks_count": 5,
                "language": "Rust",
                "topics": ["cli"],
                "owner": {"login": owner, "avatar_url": f"https://github.com/{owner}.png"},
                "pushed_at": "2026-01-01T00:00:00Z",
            },
            rank=base.rank,
        )

    monkeypatch.setattr(
        "app.domains.discovery.services.enrich._fetch_github_repo",
        fake_github_repo,
    )

    res = await client.post(
        "/discovery/repos/enrich",
        json={
            "items": [
                {
                    "full_name": "foo/bar",
                    "rank": 1,
                    "stars": 1234,
                    "forks": 56,
                    "html_url": "https://github.com/foo/bar",
                },
                {
                    "full_name": "acme/demo",
                    "rank": 2,
                    "stars": 500,
                    "forks": 10,
                    "html_url": "https://github.com/acme/demo",
                },
            ],
        },
    )
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) == 2
    assert items[0]["language"] == "Rust"
    assert items[0]["topics"] == ["cli"]
    assert items[0]["stars"] == 1234
    assert items[1]["stars"] == 500

    res2 = await client.post(
        "/discovery/repos/enrich",
        json={"items": [{"full_name": "foo/bar", "rank": 1}]},
    )
    assert res2.status_code == 200
    assert res2.json()["items"][0]["language"] == "Rust"


@pytest.mark.asyncio
async def test_discovery_repo_readme_requires_token(client: AsyncClient) -> None:
    res = await client.get("/discovery/repos/foo/bar/readme")
    assert res.status_code == 424


@pytest.mark.asyncio
async def test_discovery_repo_readme_ok(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import settings
    from app.services.github_client import ReadmeGithubResult

    monkeypatch.setattr(settings, "github_token", "test-token")

    async def fake_readme(owner: str, repo: str, token: str):  # noqa: ARG001
        return ReadmeGithubResult(content="# Hello", sha="abc", path="README.md")

    monkeypatch.setattr(
        "app.domains.discovery.services.content.fetch_readme_from_github",
        fake_readme,
    )

    res = await client.get("/discovery/repos/foo/bar/readme")
    assert res.status_code == 200
    data = res.json()
    assert data["content"] == "# Hello"
    assert data["source"] == "github"
    assert data["is_default"] is True


@pytest.mark.asyncio
async def test_discovery_repo_readme_cached_and_fresh_bypass(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import settings
    from app.services.github_client import ReadmeGithubResult

    monkeypatch.setattr(settings, "github_token", "test-token")
    calls = 0

    async def fake_readme(owner: str, repo: str, token: str):  # noqa: ARG001
        nonlocal calls
        calls += 1
        return ReadmeGithubResult(content=f"# v{calls}", sha="abc", path="README.md")

    monkeypatch.setattr(
        "app.domains.discovery.services.content.fetch_readme_from_github", fake_readme
    )

    first = (await client.get("/discovery/repos/foo/bar/readme")).json()
    second = (await client.get("/discovery/repos/foo/bar/readme")).json()
    assert calls == 1
    assert first["source"] == "github"
    assert second["source"] == "cache"
    assert second["content"] == "# v1"

    fresh = (await client.get("/discovery/repos/foo/bar/readme?fresh=true")).json()
    assert calls == 2
    assert fresh["content"] == "# v2"

    async with _session() as db:
        await db.execute(
            text("UPDATE discovery_repo_content SET fetched_at = :at"),
            {"at": (datetime.now(UTC) - timedelta(hours=25)).isoformat()},
        )
        await db.commit()
    expired = (await client.get("/discovery/repos/foo/bar/readme")).json()
    assert calls == 3
    assert expired["source"] == "github"


@pytest.mark.asyncio
async def test_discovery_repo_releases_ok(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "github_token", "test-token")

    async def fake_releases(owner: str, repo: str, token: str):  # noqa: ARG001
        return [
            {
                "tag_name": "v1.0.0",
                "name": "First",
                "body": "Notes",
                "published_at": "2026-01-01T00:00:00Z",
                "html_url": "https://github.com/foo/bar/releases/tag/v1.0.0",
                "prerelease": False,
                "draft": False,
                "assets": [],
            }
        ]

    monkeypatch.setattr(
        "app.domains.discovery.services.content.fetch_releases",
        fake_releases,
    )

    res = await client.get("/discovery/repos/foo/bar/releases")
    assert res.status_code == 200
    data = res.json()
    assert len(data["items"]) == 1
    assert data["items"][0]["tag_name"] == "v1.0.0"
    assert data["source"] == "github"

    cached = (await client.get("/discovery/repos/foo/bar/releases")).json()
    assert cached["source"] == "cache"
    assert cached["items"][0]["tag_name"] == "v1.0.0"


def test_trending_period_key():
    at = datetime(2026, 12, 24, 23, 30, tzinfo=UTC)
    assert trending_period_key("daily", at) == "2026-12-24"
    assert trending_period_key("weekly", at) == "2026-W52"
    assert trending_period_key("monthly", at) == "2026-12"
    # ISO 周跨年：2027-01-01 属于 2026 年第 53 周
    assert trending_period_key("weekly", datetime(2027, 1, 1, tzinfo=UTC)) == "2026-W53"


@pytest.mark.asyncio
async def test_trending_history_overwrites_same_period_and_appends_new(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    call = 0

    async def fake_fetch(_time_range: str) -> str:
        nonlocal call
        call += 1
        return SAMPLE_RSS if call == 1 else SAMPLE_RSS_V2

    monkeypatch.setattr(
        "app.domains.discovery.services.trending.fetch_trending_rss_xml", fake_fetch
    )

    await client.get("/discovery/trending?range=daily&fresh=true")
    await client.get("/discovery/trending?range=daily&fresh=true")

    async with _session() as db:
        history = await list_trending_history(db, "daily")
        assert len(history) == 1
        assert [e.full_name for e in history[0][1]] == ["new/repo", "foo/bar"]

        await record_trending_history(
            db,
            "daily",
            parse_trending_rss_xml(SAMPLE_RSS),
            at=datetime(2020, 1, 1, tzinfo=UTC),
        )
        history = await list_trending_history(db, "daily")
        assert [period for period, _ in history][-1] == "2020-01-01"
        assert len(history) == 2


@pytest.mark.asyncio
async def test_search_channel_backfills_cached_translation(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "github_token", "test-token")

    async def fake_search(query, token, *, sort, page, per_page):  # noqa: ARG001
        return {
            "total_count": 2,
            "items": [
                {
                    "full_name": "foo/bar",
                    "name": "bar",
                    "html_url": "https://github.com/foo/bar",
                    "description": "Hello tool",
                    "stargazers_count": 10,
                    "owner": {"login": "foo"},
                },
                {
                    "full_name": "acme/demo",
                    "name": "demo",
                    "html_url": "https://github.com/acme/demo",
                    "description": "Untranslated",
                    "stargazers_count": 5,
                    "owner": {"login": "acme"},
                },
            ],
        }

    monkeypatch.setattr(
        "app.domains.discovery.services.search.search_repositories", fake_search
    )

    async with _session() as db:
        await store_many(db, "text", {"Hello tool": "你好工具"}, "zh-CN", "google")

    res = await client.get("/discovery/most-popular")
    assert res.status_code == 200
    items = res.json()["items"]
    assert items[0]["description_translated"] == "你好工具"
    assert items[1]["description_translated"] is None


@pytest.mark.asyncio
async def test_prune_discovery_search_cache_keeps_recent_and_trending(client: AsyncClient) -> None:
    from app.core.database import _prune_sqlite_discovery_search_cache

    old = (datetime.now(UTC) - timedelta(days=30)).isoformat()
    recent = datetime.now(UTC).isoformat()
    async with _session() as db:
        for key, at in [
            ("search:topic:old:p1:pp20", old),
            ("search:topic:new:p1:pp20", recent),
            ("trending:weekly", old),
        ]:
            await db.execute(
                text(
                    "INSERT INTO discovery_feed_cache (cache_key, payload_json, cached_at) "
                    "VALUES (:k, '[]', :at)"
                ),
                {"k": key, "at": at},
            )
        await db.commit()
        await db.run_sync(lambda s: _prune_sqlite_discovery_search_cache(s.connection()))
        await db.commit()
        keys = {
            row[0]
            for row in (
                await db.execute(text("SELECT cache_key FROM discovery_feed_cache"))
            ).fetchall()
        }
    assert keys == {"search:topic:new:p1:pp20", "trending:weekly"}
