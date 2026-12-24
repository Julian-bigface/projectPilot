"""发现领域纯函数规则（无数据库、无 HTTP）。"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from app.domains.discovery.schemas.discovery import (
    DiscoveryRepoDeltaRead,
    DiscoveryRepoRead,
    TrendingRange,
)
from app.domains.discovery.schemas.snapshot import TrendingSnapshotEntry

TRENDING_RSS_BASE = "https://mshibanami.github.io/GitHubTrendingRSS"
DISCOVERY_CATEGORY_TAG_LIMIT = 8
GITHUB_SEARCH_MAX_QUERY_LEN = 256
UNCATEGORIZED_LABEL = "未分类"
_GITHUB_DESCRIPTION_MAX_LEN = 350

_GITHUB_LINK_RE = re.compile(r"github\.com/([^/]+)/([^/?#]+)")
_STARS_RE = re.compile(r"⭐\s*([\d,]+)")
_FORKS_RE = re.compile(r"🍴\s*([\d,]+)")
_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff]")
_SLUG_INVALID_RE = re.compile(r"[^a-z0-9\-]+")

TopicSearchMode = Literal["category", "bilingual", "plain"]


@dataclass(frozen=True)
class TopicSearchMeta:
    mode: TopicSearchMode
    terms: list[str]
    category_name: str | None = None
    translated: str | None = None
    translation_failed: bool = False


def clamp_per_page(per_page: int) -> int:
    return max(1, min(per_page, 50))


def trending_rss_url(time_range: TrendingRange) -> str:
    return f"{TRENDING_RSS_BASE}/{time_range}/all.xml"


def strip_html(text: str) -> str:
    cleaned = re.sub(r"<[^>]+>", " ", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def repo_from_rss_stub(
    *,
    rank: int,
    full_name: str,
    html_url: str,
    description: str | None,
    stars: int,
    forks: int,
) -> DiscoveryRepoRead:
    owner, _, repo_name = full_name.partition("/")
    return DiscoveryRepoRead(
        rank=rank,
        full_name=full_name,
        name=repo_name or full_name,
        github_url=html_url,
        html_url=html_url,
        description=description,
        stars=stars,
        forks=forks,
        owner_login=owner or None,
        owner_avatar_url=f"https://github.com/{owner}.png" if owner else None,
    )


def parse_trending_rss_xml(xml_text: str) -> list[DiscoveryRepoRead]:
    root = ET.fromstring(xml_text)
    channel = root.find("channel")
    if channel is None:
        return []

    items: list[DiscoveryRepoRead] = []
    for index, item_el in enumerate(channel.findall("item")):
        title = (item_el.findtext("title") or "").strip()
        link = (item_el.findtext("link") or "").strip()
        description_raw = item_el.findtext("description") or ""
        description = strip_html(description_raw)

        match = _GITHUB_LINK_RE.search(link)
        owner = match.group(1) if match else ""
        repo_name = match.group(2) if match else title
        full_name = f"{owner}/{repo_name}" if owner and repo_name else title

        stars_match = _STARS_RE.search(description)
        forks_match = _FORKS_RE.search(description)
        stars = int(stars_match.group(1).replace(",", "")) if stars_match else 0
        forks = int(forks_match.group(1).replace(",", "")) if forks_match else 0

        html_url = link or (f"https://github.com/{full_name}" if "/" in full_name else link)
        items.append(
            repo_from_rss_stub(
                rank=index + 1,
                full_name=full_name,
                html_url=html_url,
                description=None,
                stars=stars,
                forks=forks,
            )
        )
    return items


def _date_days_ago(days: int) -> str:
    return (datetime.now(UTC) - timedelta(days=days)).date().isoformat()


def build_hot_release_query() -> str:
    fourteen_days = _date_days_ago(14)
    return f"stars:>10 archived:false pushed:>={fourteen_days}"


def build_most_popular_query() -> str:
    six_months = _date_days_ago(6 * 30)
    one_year = _date_days_ago(365)
    return f"stars:>1000 archived:false created:<{six_months} pushed:>={one_year}"


def build_topic_query(topic: str) -> str:
    cleaned = topic.strip()
    if cleaned.startswith("topic:"):
        return f"{cleaned} stars:>10 archived:false"
    return f"topic:{cleaned} stars:>10 archived:false"


def normalize_topic_input(raw: str) -> str:
    return " ".join(raw.strip().split())


def contains_cjk(text: str) -> bool:
    return _CJK_RE.search(text) is not None


def slugify_for_github_topic(text: str) -> str:
    cleaned = text.strip().lower().replace("_", "-")
    cleaned = re.sub(r"\s+", "-", cleaned)
    cleaned = _SLUG_INVALID_RE.sub("", cleaned)
    cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-")
    return cleaned


def github_search_suffix() -> str:
    return "stars:>10 archived:false"


def quote_github_term(term: str) -> str:
    if not term:
        return '""'
    if any(ch.isspace() for ch in term) or ":" in term:
        escaped = term.replace('"', '\\"')
        return f'"{escaped}"'
    return term


def build_multi_topic_or_query(topics: list[str]) -> str | None:
    slugs: list[str] = []
    seen: set[str] = set()
    for name in topics:
        slug = slugify_for_github_topic(name)
        if not slug or slug in seen:
            continue
        seen.add(slug)
        slugs.append(slug)

    if not slugs:
        return None

    suffix = github_search_suffix()
    budget = GITHUB_SEARCH_MAX_QUERY_LEN - len(suffix) - 3
    selected: list[str] = []
    for slug in slugs:
        part = f"topic:{slug}"
        extra = len(" OR ") if selected else 0
        if sum(len(f"topic:{s}") for s in selected) + extra + len(part) > budget:
            break
        selected.append(slug)

    if not selected:
        selected = [slugs[0]]

    topic_clause = " OR ".join(f"topic:{slug}" for slug in selected)
    return f"({topic_clause}) {suffix}"


def build_bilingual_query(original: str, translated: str) -> tuple[str, TopicSearchMeta]:
    en_slug = slugify_for_github_topic(translated)
    en_text = translated.strip()
    parts: list[str] = []
    if en_slug:
        parts.append(f"topic:{en_slug}")
    parts.append(f"{quote_github_term(original)} in:name,description,topics")
    if en_text and en_text != original:
        parts.append(f"{quote_github_term(en_text)} in:name,description,topics")

    clause = " OR ".join(parts)
    query = f"({clause}) {github_search_suffix()}"
    terms = [original]
    if en_slug:
        terms.append(en_slug)
    elif en_text:
        terms.append(en_text)
    return query, TopicSearchMeta(
        mode="bilingual",
        terms=terms,
        translated=en_text or None,
    )


def bilingual_fallback_query(original: str) -> tuple[str, TopicSearchMeta]:
    query = (
        f"{quote_github_term(original)} in:name,description,topics {github_search_suffix()}"
    )
    return query, TopicSearchMeta(
        mode="bilingual",
        terms=[original],
        translation_failed=True,
    )


def trending_period_key(time_range: TrendingRange, at: datetime) -> str:
    moment = at.astimezone(UTC) if at.tzinfo else at.replace(tzinfo=UTC)
    if time_range == "daily":
        return moment.strftime("%Y-%m-%d")
    if time_range == "weekly":
        iso_year, iso_week, _ = moment.isocalendar()
        return f"{iso_year}-W{iso_week:02d}"
    return moment.strftime("%Y-%m")


def compute_trending_deltas(
    current: list[DiscoveryRepoRead],
    previous: list[TrendingSnapshotEntry],
) -> dict[str, DiscoveryRepoDeltaRead]:
    prev_by_name = {entry.full_name: entry for entry in previous}
    deltas: dict[str, DiscoveryRepoDeltaRead] = {}

    for item in current:
        prev = prev_by_name.get(item.full_name)
        if prev is None:
            deltas[item.full_name] = DiscoveryRepoDeltaRead(is_new=True)
            continue

        stars_delta = item.stars - prev.stars
        forks_delta = item.forks - prev.forks
        rank_delta = prev.rank - item.rank

        if stars_delta == 0 and forks_delta == 0 and rank_delta == 0:
            continue

        deltas[item.full_name] = DiscoveryRepoDeltaRead(
            stars=stars_delta if stars_delta != 0 else None,
            forks=forks_delta if forks_delta != 0 else None,
            rank=rank_delta if rank_delta != 0 else None,
            is_new=False,
        )

    return deltas


def apply_trending_deltas(
    items: list[DiscoveryRepoRead],
    deltas: dict[str, DiscoveryRepoDeltaRead],
) -> list[DiscoveryRepoRead]:
    if not deltas:
        return items
    return [
        item.model_copy(update={"delta": deltas.get(item.full_name)})
        if item.full_name in deltas
        else item
        for item in items
    ]


def is_rss_aggregate_description(desc: str | None) -> bool:
    """趋势 RSS 的 description 常含 README 摘录，非 GitHub 短简介。"""
    if not desc or not desc.strip():
        return False
    text = desc.strip()
    if len(text) > _GITHUB_DESCRIPTION_MAX_LEN:
        return True
    if "▒" in text or "░" in text:
        return True
    if text.startswith("⭐") and "|" in text and len(text) < 80:
        return True
    return False


def pick_repo_description(
    base: DiscoveryRepoRead,
    enriched: DiscoveryRepoRead,
) -> str | None:
    gh = (enriched.description or "").strip() or None
    if gh:
        return gh
    base_desc = (base.description or "").strip() or None
    if base_desc and not is_rss_aggregate_description(base_desc):
        return base_desc
    return None


def parse_github_datetime(iso: str | None) -> datetime | None:
    if not iso or not isinstance(iso, str):
        return None
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None


def repo_from_github_json(data: dict[str, Any], *, rank: int) -> DiscoveryRepoRead:
    owner_obj = data.get("owner") if isinstance(data.get("owner"), dict) else {}
    login = owner_obj.get("login") if isinstance(owner_obj.get("login"), str) else None
    avatar = owner_obj.get("avatar_url") if isinstance(owner_obj.get("avatar_url"), str) else None
    fn = data.get("full_name") if isinstance(data.get("full_name"), str) else ""
    name = data.get("name") if isinstance(data.get("name"), str) else fn.split("/")[-1]
    html_url = (
        data.get("html_url") if isinstance(data.get("html_url"), str) else f"https://github.com/{fn}"
    )
    topics_raw = data.get("topics")
    topics = [t for t in topics_raw if isinstance(t, str)] if isinstance(topics_raw, list) else []
    desc = data.get("description")
    lang = data.get("language")
    pushed = data.get("pushed_at")
    return DiscoveryRepoRead(
        rank=rank,
        full_name=fn,
        name=name,
        github_url=html_url,
        html_url=html_url,
        description=desc if isinstance(desc, str) else None,
        stars=int(data.get("stargazers_count") or 0),
        forks=int(data.get("forks_count") or data.get("forks") or 0),
        language=lang if isinstance(lang, str) else None,
        topics=topics,
        owner_login=login,
        owner_avatar_url=avatar,
        pushed_at=parse_github_datetime(pushed) if isinstance(pushed, str) else None,
    )


def needs_github_enrich(item: DiscoveryRepoRead) -> bool:
    """RSS 常无 star/language；含 RSS 聚合简介时需补 GitHub 短 description。"""
    return not item.language or item.stars == 0 or is_rss_aggregate_description(item.description)


def merge_enriched(base: DiscoveryRepoRead, enriched: DiscoveryRepoRead) -> DiscoveryRepoRead:
    """RSS 优先保留已有 star/fork；缺失时用 GitHub 补全。"""
    return base.model_copy(
        update={
            "language": enriched.language or base.language,
            "topics": enriched.topics if enriched.topics else base.topics,
            "stars": base.stars if base.stars > 0 else enriched.stars,
            "forks": base.forks if base.forks > 0 else enriched.forks,
            "owner_login": enriched.owner_login or base.owner_login,
            "owner_avatar_url": enriched.owner_avatar_url or base.owner_avatar_url,
            "pushed_at": enriched.pushed_at or base.pushed_at,
            "description": pick_repo_description(base, enriched),
            "name": base.name or enriched.name,
        }
    )


def snapshot_entries_from_repo_items(
    items: list[DiscoveryRepoRead],
) -> list[TrendingSnapshotEntry]:
    return [
        TrendingSnapshotEntry(
            full_name=item.full_name,
            rank=item.rank,
            stars=item.stars,
            forks=item.forks,
        )
        for item in items
    ]
