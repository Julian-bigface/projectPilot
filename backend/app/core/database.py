"""Async SQLAlchemy engine, session, and table creation."""

from collections.abc import AsyncGenerator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.models import (  # noqa: F401
    AppSetting,
    Base,
    ContentFactoryCoverStyle,
    ContentFactoryDraft,
    ContentFactoryStyleHidden,
    Folder,
    FolderTag,
    Project,
    ProjectLibrary,
    ProjectTag,
    Tag,
    TagCategory,
)

engine = create_async_engine(
    settings.database_url,
    echo=False,
)


@event.listens_for(engine.sync_engine, "connect")
def _sqlite_enable_foreign_keys(dbapi_connection, connection_record) -> None:
    """SQLite 默认不启用外键；Tag.category_id 的 ON DELETE SET NULL 需要此 pragma。"""
    if engine.url.get_backend_name() != "sqlite":
        return
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()

async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


def _migrate_sqlite_add_folder_sort_order(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if not insp.has_table("folders"):
        return
    cols = {c["name"] for c in insp.get_columns("folders")}
    if "sort_order" not in cols:
        sync_conn.execute(
            text("ALTER TABLE folders ADD COLUMN sort_order INTEGER NOT NULL DEFAULT 0")
        )


def _migrate_sqlite_add_project_folder_id(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if not insp.has_table("projects"):
        return
    cols = {c["name"] for c in insp.get_columns("projects")}
    if "folder_id" not in cols:
        sync_conn.execute(text("ALTER TABLE projects ADD COLUMN folder_id INTEGER"))


def _migrate_sqlite_add_project_github_card_columns(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if not insp.has_table("projects"):
        return
    cols = {c["name"] for c in insp.get_columns("projects")}
    if "topics" not in cols:
        sync_conn.execute(text("ALTER TABLE projects ADD COLUMN topics TEXT"))
    if "forks" not in cols:
        sync_conn.execute(text("ALTER TABLE projects ADD COLUMN forks INTEGER NOT NULL DEFAULT 0"))
    if "github_pushed_at" not in cols:
        sync_conn.execute(text("ALTER TABLE projects ADD COLUMN github_pushed_at TEXT"))
    if "github_release_tag" not in cols:
        sync_conn.execute(text("ALTER TABLE projects ADD COLUMN github_release_tag TEXT"))


def _migrate_sqlite_add_project_deleted_at(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if not insp.has_table("projects"):
        return
    cols = {c["name"] for c in insp.get_columns("projects")}
    if "deleted_at" not in cols:
        sync_conn.execute(text("ALTER TABLE projects ADD COLUMN deleted_at TEXT"))


def _migrate_sqlite_tags_category_and_drop_tag_type(sync_conn) -> None:
    """旧库：tags.tag_type → category_id；新列可为空表示未分类。"""
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if not insp.has_table("tags"):
        return
    cols = {c["name"] for c in insp.get_columns("tags")}
    if "category_id" not in cols:
        sync_conn.execute(
            text(
                "ALTER TABLE tags ADD COLUMN category_id INTEGER "
                "REFERENCES tag_categories(id) ON DELETE SET NULL"
            )
        )
    if "tag_type" in cols:
        sync_conn.execute(text("DROP INDEX IF EXISTS ix_tags_tag_type"))
        sync_conn.execute(text("ALTER TABLE tags DROP COLUMN tag_type"))


def _migrate_sqlite_projects_github_url_allow_duplicates(sync_conn) -> None:
    """去掉 github_url 唯一约束，允许同一仓库多次入库（旧库可能为 UNIQUE 索引或 sqlite_autoindex_*）。"""
    from sqlalchemy import inspect, text

    if sync_conn.dialect.name != "sqlite":
        return

    insp = inspect(sync_conn)
    if not insp.has_table("projects"):
        return

    for ix in insp.get_indexes("projects"):
        if not ix.get("unique"):
            continue
        cols = tuple(ix.get("column_names") or ())
        if cols == ("github_url",):
            sync_conn.execute(text(f'DROP INDEX IF EXISTS "{ix["name"]}"'))

    rows = sync_conn.execute(text("PRAGMA index_list('projects')")).fetchall()
    for row in rows:
        # seq, name, unique, origin, partial
        idx_name, unique_flag = row[1], row[2]
        if not unique_flag:
            continue
        info = sync_conn.execute(text(f'PRAGMA index_info("{idx_name}")')).fetchall()
        col_names = [r[2] for r in info] if info else []
        if col_names == ["github_url"]:
            sync_conn.execute(text(f'DROP INDEX IF EXISTS "{idx_name}"'))

    sync_conn.execute(text("CREATE INDEX IF NOT EXISTS ix_projects_github_url ON projects (github_url)"))


def _migrate_sqlite_add_project_notes(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if not insp.has_table("projects"):
        return
    cols = {c["name"] for c in insp.get_columns("projects")}
    if "notes" not in cols:
        sync_conn.execute(text("ALTER TABLE projects ADD COLUMN notes TEXT"))


def _migrate_sqlite_folder_description_and_tags(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if insp.has_table("folders"):
        cols = {c["name"] for c in insp.get_columns("folders")}
        if "description" not in cols:
            sync_conn.execute(text("ALTER TABLE folders ADD COLUMN description TEXT"))
    if not insp.has_table("folder_tags"):
        sync_conn.execute(
            text(
                "CREATE TABLE folder_tags ("
                "folder_id INTEGER NOT NULL, "
                "tag_id INTEGER NOT NULL, "
                "PRIMARY KEY (folder_id, tag_id), "
                "FOREIGN KEY(folder_id) REFERENCES folders (id) ON DELETE CASCADE, "
                "FOREIGN KEY(tag_id) REFERENCES tags (id) ON DELETE CASCADE, "
                "CONSTRAINT uq_folder_tag UNIQUE (folder_id, tag_id)"
                ")"
            )
        )


def _migrate_sqlite_add_project_translation_columns(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if not insp.has_table("projects"):
        return
    cols = {c["name"] for c in insp.get_columns("projects")}
    if "description_translated" not in cols:
        sync_conn.execute(text("ALTER TABLE projects ADD COLUMN description_translated TEXT"))
    if "readme_translated" not in cols:
        sync_conn.execute(text("ALTER TABLE projects ADD COLUMN readme_translated TEXT"))
    if "translation_target_lang" not in cols:
        sync_conn.execute(text("ALTER TABLE projects ADD COLUMN translation_target_lang TEXT"))


def _migrate_sqlite_add_project_readme_cache_columns(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if not insp.has_table("projects"):
        return
    cols = {c["name"] for c in insp.get_columns("projects")}
    if "readme_cached" not in cols:
        sync_conn.execute(text("ALTER TABLE projects ADD COLUMN readme_cached TEXT"))
    if "readme_cached_at" not in cols:
        sync_conn.execute(text("ALTER TABLE projects ADD COLUMN readme_cached_at TEXT"))
    if "readme_github_sha" not in cols:
        sync_conn.execute(text("ALTER TABLE projects ADD COLUMN readme_github_sha VARCHAR(64)"))
    if "readme_cached_path" not in cols:
        sync_conn.execute(text("ALTER TABLE projects ADD COLUMN readme_cached_path VARCHAR(512)"))


def _migrate_sqlite_add_project_releases_cache_columns(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if not insp.has_table("projects"):
        return
    cols = {c["name"] for c in insp.get_columns("projects")}
    if "releases_cached" not in cols:
        sync_conn.execute(text("ALTER TABLE projects ADD COLUMN releases_cached JSON"))
    if "releases_cached_at" not in cols:
        sync_conn.execute(text("ALTER TABLE projects ADD COLUMN releases_cached_at TEXT"))
    if "releases_cache_fingerprint" not in cols:
        sync_conn.execute(
            text("ALTER TABLE projects ADD COLUMN releases_cache_fingerprint VARCHAR(512)")
        )


def _migrate_sqlite_project_libraries(sync_conn) -> None:
    """新增 project_libraries 表，并为 folders/projects/tags/tag_categories 回填默认库。"""
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)

    if not insp.has_table("project_libraries"):
        sync_conn.execute(
            text(
                "CREATE TABLE project_libraries ("
                "id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, "
                "name VARCHAR(256) NOT NULL, "
                "description TEXT, "
                "is_pinned BOOLEAN NOT NULL DEFAULT 0, "
                "sort_order INTEGER NOT NULL DEFAULT 0, "
                "created_at DATETIME DEFAULT CURRENT_TIMESTAMP, "
                "updated_at DATETIME DEFAULT CURRENT_TIMESTAMP"
                ")"
            )
        )

    default_id: int | None = None
    row = sync_conn.execute(
        text("SELECT id FROM project_libraries ORDER BY id ASC LIMIT 1")
    ).fetchone()
    if row is None:
        sync_conn.execute(
            text(
                "INSERT INTO project_libraries (name, description, is_pinned, sort_order) "
                "VALUES ('默认项目库', NULL, 1, 0)"
            )
        )
        default_id = int(
            sync_conn.execute(text("SELECT id FROM project_libraries LIMIT 1")).fetchone()[0]
        )
    else:
        default_id = int(row[0])

    for table in ("folders", "projects", "tags", "tag_categories"):
        if not insp.has_table(table):
            continue
        cols = {c["name"] for c in insp.get_columns(table)}
        if "project_library_id" not in cols:
            sync_conn.execute(
                text(f"ALTER TABLE {table} ADD COLUMN project_library_id INTEGER")
            )
        sync_conn.execute(
            text(
                f"UPDATE {table} SET project_library_id = :lid "
                "WHERE project_library_id IS NULL"
            ),
            {"lid": default_id},
        )

    if insp.has_table("tags"):
        for ix in insp.get_indexes("tags"):
            cols = tuple(ix.get("column_names") or ())
            if ix.get("unique") and cols == ("name",):
                sync_conn.execute(text(f'DROP INDEX IF EXISTS "{ix["name"]}"'))
        sync_conn.execute(text("DROP INDEX IF EXISTS ix_tags_name"))
        sync_conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_tag_library_name "
                "ON tags (project_library_id, name)"
            )
        )

    if insp.has_table("tag_categories"):
        for ix in insp.get_indexes("tag_categories"):
            cols = tuple(ix.get("column_names") or ())
            if ix.get("unique") and cols == ("name",):
                sync_conn.execute(text(f'DROP INDEX IF EXISTS "{ix["name"]}"'))
        sync_conn.execute(text("DROP INDEX IF EXISTS ix_tag_categories_name"))
        sync_conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_tag_category_library_name "
                "ON tag_categories (project_library_id, name)"
            )
        )


def _migrate_sqlite_repair_orphan_tag_categories(sync_conn) -> None:
    """删除分类后若外键未生效，tags.category_id 会指向不存在的分类；归并为未分类。"""
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if not insp.has_table("tags") or not insp.has_table("tag_categories"):
        return
    sync_conn.execute(
        text(
            "UPDATE tags SET category_id = NULL "
            "WHERE category_id IS NOT NULL "
            "AND category_id NOT IN (SELECT id FROM tag_categories)"
        )
    )


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_migrate_sqlite_project_libraries)
        await conn.run_sync(_migrate_sqlite_folder_description_and_tags)
        await conn.run_sync(_migrate_sqlite_add_folder_sort_order)
        await conn.run_sync(_migrate_sqlite_add_project_folder_id)
        await conn.run_sync(_migrate_sqlite_add_project_github_card_columns)
        await conn.run_sync(_migrate_sqlite_add_project_deleted_at)
        await conn.run_sync(_migrate_sqlite_tags_category_and_drop_tag_type)
        await conn.run_sync(_migrate_sqlite_repair_orphan_tag_categories)
        await conn.run_sync(_migrate_sqlite_projects_github_url_allow_duplicates)
        await conn.run_sync(_migrate_sqlite_add_project_notes)
        await conn.run_sync(_migrate_sqlite_add_project_translation_columns)
        await conn.run_sync(_migrate_sqlite_add_project_readme_cache_columns)
        await conn.run_sync(_migrate_sqlite_add_project_releases_cache_columns)
        await conn.run_sync(_migrate_sqlite_discovery_cache_tables)
        await conn.run_sync(_migrate_sqlite_translation_usage_table)
        await conn.run_sync(_prune_sqlite_discovery_search_cache)
        await conn.run_sync(_migrate_sqlite_content_factory_drafts)
        await conn.run_sync(_migrate_sqlite_content_factory_cover_styles)
        await conn.run_sync(_migrate_sqlite_cover_styles_global_scope)
        await conn.run_sync(_migrate_sqlite_cover_styles_reference_image_path)
        await conn.run_sync(_migrate_sqlite_cover_styles_design_analysis)
        await conn.run_sync(_migrate_sqlite_cover_style_revisions)
        await conn.run_sync(_migrate_sqlite_cover_style_revisions_agent_fields)
        await conn.run_sync(_migrate_sqlite_cover_style_revisions_unique_index)
        await conn.run_sync(_migrate_sqlite_cover_style_conversations)
        await conn.run_sync(_migrate_sqlite_cover_style_conversations_unique_style)
        await conn.run_sync(_migrate_sqlite_cover_style_conversations_summary_failure_streak)
        await conn.run_sync(_migrate_sqlite_cover_style_conversation_messages)


def _migrate_sqlite_discovery_cache_tables(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if not insp.has_table("discovery_feed_cache"):
        sync_conn.execute(
            text(
                "CREATE TABLE discovery_feed_cache ("
                "cache_key TEXT NOT NULL PRIMARY KEY, "
                "payload_json TEXT NOT NULL, "
                "cached_at TEXT NOT NULL"
                ")"
            )
        )
    if not insp.has_table("discovery_repo_cache"):
        sync_conn.execute(
            text(
                "CREATE TABLE discovery_repo_cache ("
                "full_name TEXT NOT NULL PRIMARY KEY, "
                "payload_json TEXT NOT NULL, "
                "cached_at TEXT NOT NULL"
                ")"
            )
        )
    if not insp.has_table("discovery_feed_snapshot"):
        sync_conn.execute(
            text(
                "CREATE TABLE discovery_feed_snapshot ("
                "cache_key TEXT NOT NULL PRIMARY KEY, "
                "payload_json TEXT NOT NULL, "
                "snapshot_at TEXT NOT NULL"
                ")"
            )
        )
    if not insp.has_table("discovery_trending_history"):
        sync_conn.execute(
            text(
                "CREATE TABLE discovery_trending_history ("
                "range TEXT NOT NULL, "
                "period_key TEXT NOT NULL, "
                "payload_json TEXT NOT NULL, "
                "fetched_at TEXT NOT NULL, "
                "PRIMARY KEY (range, period_key)"
                ")"
            )
        )
    if not insp.has_table("discovery_repo_content"):
        sync_conn.execute(
            text(
                "CREATE TABLE discovery_repo_content ("
                "full_name TEXT NOT NULL, "
                "kind TEXT NOT NULL, "
                "payload_json TEXT NOT NULL, "
                "fetched_at TEXT NOT NULL, "
                "PRIMARY KEY (full_name, kind)"
                ")"
            )
        )
    if not insp.has_table("translation_cache"):
        sync_conn.execute(
            text(
                "CREATE TABLE translation_cache ("
                "source_hash TEXT NOT NULL, "
                "kind TEXT NOT NULL, "
                "target_lang TEXT NOT NULL, "
                "provider TEXT NOT NULL, "
                "source_text TEXT NOT NULL, "
                "translated_text TEXT NOT NULL, "
                "created_at TEXT NOT NULL, "
                "PRIMARY KEY (source_hash, kind, target_lang, provider)"
                ")"
            )
        )


def _migrate_sqlite_translation_usage_table(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if insp.has_table("translation_usage"):
        return
    sync_conn.execute(
        text(
            "CREATE TABLE translation_usage ("
            "provider TEXT NOT NULL, "
            "period_key TEXT NOT NULL, "
            "chars_used INTEGER NOT NULL, "
            "updated_at TEXT NOT NULL, "
            "PRIMARY KEY (provider, period_key)"
            ")"
        )
    )


DISCOVERY_SEARCH_CACHE_RETENTION_DAYS = 7


def _prune_sqlite_discovery_search_cache(sync_conn) -> None:
    """搜索类频道按 query/页码各占一行，只增不减；启动时删掉超过保留期的行。"""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import inspect, text

    if not inspect(sync_conn).has_table("discovery_feed_cache"):
        return
    cutoff = datetime.now(UTC) - timedelta(days=DISCOVERY_SEARCH_CACHE_RETENTION_DAYS)
    sync_conn.execute(
        text(
            "DELETE FROM discovery_feed_cache "
            "WHERE cache_key LIKE 'search:%' AND cached_at < :cutoff"
        ),
        {"cutoff": cutoff.isoformat()},
    )


def _migrate_sqlite_content_factory_drafts(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if insp.has_table("content_factory_drafts"):
        return
    sync_conn.execute(
        text(
            "CREATE TABLE content_factory_drafts ("
            "id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, "
            "project_library_id INTEGER NOT NULL REFERENCES project_libraries(id) ON DELETE CASCADE, "
            "project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE, "
            "kind VARCHAR(32) NOT NULL DEFAULT 'single', "
            "platform VARCHAR(32) NOT NULL DEFAULT 'xiaohongshu', "
            "step INTEGER NOT NULL DEFAULT 1, "
            "status VARCHAR(32) NOT NULL DEFAULT 'draft', "
            "title VARCHAR(512), "
            "body TEXT, "
            "body_json JSON, "
            "created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, "
            "updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL"
            ")"
        )
    )
    sync_conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_content_factory_drafts_project_library_id "
            "ON content_factory_drafts (project_library_id)"
        )
    )
    sync_conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_content_factory_drafts_project_id "
            "ON content_factory_drafts (project_id)"
        )
    )


def _migrate_sqlite_content_factory_cover_styles(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if not insp.has_table("content_factory_cover_styles"):
        sync_conn.execute(
            text(
                "CREATE TABLE content_factory_cover_styles ("
                "id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, "
                "style_id VARCHAR(64) NOT NULL, "
                "project_library_id INTEGER NOT NULL REFERENCES project_libraries(id) ON DELETE CASCADE, "
                "label VARCHAR(128) NOT NULL, "
                "source VARCHAR(32) NOT NULL DEFAULT 'manual', "
                "prompt_prefix TEXT NOT NULL DEFAULT '', "
                "prompt_template TEXT NOT NULL DEFAULT '', "
                "negative_prompt TEXT NOT NULL DEFAULT '', "
                "color_tokens JSON, "
                "font_tokens JSON, "
                "style_report TEXT, "
                "fork_from_style_id VARCHAR(64), "
                "example_image_path VARCHAR(512), "
                "hidden BOOLEAN NOT NULL DEFAULT 0, "
                "created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, "
                "updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL"
                ")"
            )
        )
        sync_conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_cover_style_library_id "
                "ON content_factory_cover_styles (project_library_id, style_id)"
            )
        )
        sync_conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_cover_styles_library "
                "ON content_factory_cover_styles (project_library_id)"
            )
        )
    if not insp.has_table("content_factory_style_hidden"):
        sync_conn.execute(
            text(
                "CREATE TABLE content_factory_style_hidden ("
                "project_library_id INTEGER NOT NULL REFERENCES project_libraries(id) ON DELETE CASCADE, "
                "style_id VARCHAR(64) NOT NULL, "
                "PRIMARY KEY (project_library_id, style_id)"
                ")"
            )
        )


def _migrate_sqlite_cover_styles_reference_image_path(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if not insp.has_table("content_factory_cover_styles"):
        return
    columns = {col["name"] for col in insp.get_columns("content_factory_cover_styles")}
    if "reference_image_path" in columns:
        return
    sync_conn.execute(
        text(
            "ALTER TABLE content_factory_cover_styles "
            "ADD COLUMN reference_image_path VARCHAR(512)"
        )
    )


def _migrate_sqlite_cover_styles_global_scope(sync_conn) -> None:
    """风格库改为全局：style_id 全库唯一，合并各资料库重复项。"""
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if not insp.has_table("content_factory_cover_styles"):
        return

    index_names = {idx["name"] for idx in insp.get_indexes("content_factory_cover_styles")}
    if "uq_cover_style_id" in index_names:
        return

    sync_conn.execute(
        text(
            "DELETE FROM content_factory_cover_styles "
            "WHERE id NOT IN ("
            "SELECT MIN(id) FROM content_factory_cover_styles GROUP BY style_id"
            ")"
        )
    )
    sync_conn.execute(text("DROP INDEX IF EXISTS uq_cover_style_library_id"))
    sync_conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_cover_style_id "
            "ON content_factory_cover_styles (style_id)"
        )
    )

    if insp.has_table("content_factory_style_hidden"):
        sync_conn.execute(
            text(
                "DELETE FROM content_factory_style_hidden "
                "WHERE rowid NOT IN ("
                "SELECT MIN(rowid) FROM content_factory_style_hidden GROUP BY style_id"
                ")"
            )
        )


def _migrate_sqlite_cover_styles_design_analysis(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if not insp.has_table("content_factory_cover_styles"):
        return
    columns = {col["name"] for col in insp.get_columns("content_factory_cover_styles")}
    if "design_analysis" in columns:
        return
    sync_conn.execute(
        text(
            "ALTER TABLE content_factory_cover_styles "
            "ADD COLUMN design_analysis JSON"
        )
    )


def _migrate_sqlite_cover_style_revisions(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if insp.has_table("content_factory_cover_style_revisions"):
        return
    sync_conn.execute(
        text(
            "CREATE TABLE content_factory_cover_style_revisions ("
            "id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, "
            "style_id VARCHAR(64) NOT NULL, "
            "revision_index INTEGER NOT NULL, "
            "source VARCHAR(32) NOT NULL DEFAULT 'ai_refine', "
            "instruction VARCHAR(500), "
            "snapshot_json JSON NOT NULL, "
            "example_image_path VARCHAR(512), "
            "created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL"
            ")"
        )
    )
    sync_conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_cover_style_revisions_style_id "
            "ON content_factory_cover_style_revisions (style_id)"
        )
    )
    sync_conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_cover_style_revisions_style_index "
            "ON content_factory_cover_style_revisions (style_id, revision_index)"
        )
    )


def _migrate_sqlite_cover_style_revisions_agent_fields(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if not insp.has_table("content_factory_cover_style_revisions"):
        return
    columns = {col["name"] for col in insp.get_columns("content_factory_cover_style_revisions")}
    additions = [
        ("event_type", "VARCHAR(64)"),
        ("event_version", "INTEGER NOT NULL DEFAULT 1"),
        ("aggregate_version", "INTEGER NOT NULL DEFAULT 0"),
        ("correlation_id", "VARCHAR(64)"),
        ("conversation_id", "VARCHAR(64)"),
        ("before_snapshot_json", "JSON"),
        ("after_snapshot_json", "JSON"),
        ("reason", "VARCHAR(500)"),
        ("actor", "VARCHAR(32)"),
    ]
    for name, col_type in additions:
        if name in columns:
            continue
        sync_conn.execute(
            text(
                f"ALTER TABLE content_factory_cover_style_revisions "
                f"ADD COLUMN {name} {col_type}"
            )
        )
    sync_conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_revisions_style_aggregate_version "
            "ON content_factory_cover_style_revisions (style_id, aggregate_version)"
        )
    )
    sync_conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_revisions_correlation_id "
            "ON content_factory_cover_style_revisions (correlation_id)"
        )
    )


def _migrate_sqlite_cover_style_revisions_unique_index(sync_conn) -> None:
    """Deduplicate (style_id, revision_index) then enforce UNIQUE."""
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if not insp.has_table("content_factory_cover_style_revisions"):
        return

    existing = {idx["name"] for idx in insp.get_indexes("content_factory_cover_style_revisions")}
    if "uq_cover_style_revisions_style_index" in existing:
        return

    # Renumber per style by id so any duplicate (style_id, revision_index) is removed.
    style_ids = [
        row[0]
        for row in sync_conn.execute(
            text(
                "SELECT DISTINCT style_id FROM content_factory_cover_style_revisions "
                "ORDER BY style_id"
            )
        ).fetchall()
    ]
    for style_id in style_ids:
        rows = sync_conn.execute(
            text(
                "SELECT id FROM content_factory_cover_style_revisions "
                "WHERE style_id = :style_id ORDER BY id ASC"
            ),
            {"style_id": style_id},
        ).fetchall()
        for new_index, (row_id,) in enumerate(rows, start=1):
            sync_conn.execute(
                text(
                    "UPDATE content_factory_cover_style_revisions "
                    "SET revision_index = :revision_index WHERE id = :id"
                ),
                {"revision_index": new_index, "id": row_id},
            )

    if "ix_cover_style_revisions_style_index" in existing:
        sync_conn.execute(text("DROP INDEX IF EXISTS ix_cover_style_revisions_style_index"))

    sync_conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_cover_style_revisions_style_index "
            "ON content_factory_cover_style_revisions (style_id, revision_index)"
        )
    )


def _migrate_sqlite_cover_style_conversations(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if insp.has_table("content_factory_cover_style_conversations"):
        return
    sync_conn.execute(
        text(
            "CREATE TABLE content_factory_cover_style_conversations ("
            "id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, "
            "conversation_id VARCHAR(64) NOT NULL UNIQUE, "
            "style_id VARCHAR(64) NOT NULL, "
            "project_library_id INTEGER NOT NULL, "
            "title VARCHAR(256), "
            "summary TEXT, "
            "summary_updated_at DATETIME, "
            "summary_through_version INTEGER NOT NULL DEFAULT 0, "
            "summary_failure_streak INTEGER NOT NULL DEFAULT 0, "
            "created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, "
            "updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL"
            ")"
        )
    )
    sync_conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_conversations_style_updated "
            "ON content_factory_cover_style_conversations (style_id, updated_at DESC)"
        )
    )


def _migrate_sqlite_cover_style_conversations_unique_style(sync_conn) -> None:
    """Keep one conversation per style_id (latest updated_at) and add UNIQUE(style_id)."""
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if not insp.has_table("content_factory_cover_style_conversations"):
        return

    sync_conn.execute(
        text(
            "DELETE FROM content_factory_cover_style_conversations AS t1 "
            "WHERE EXISTS ("
            "  SELECT 1 FROM content_factory_cover_style_conversations AS t2 "
            "  WHERE t2.style_id = t1.style_id "
            "    AND ("
            "      t2.updated_at > t1.updated_at "
            "      OR (t2.updated_at = t1.updated_at AND t2.id > t1.id)"
            "    )"
            ")"
        )
    )
    sync_conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_cover_style_conversations_style_id "
            "ON content_factory_cover_style_conversations (style_id)"
        )
    )


def _migrate_sqlite_cover_style_conversations_summary_failure_streak(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if not insp.has_table("content_factory_cover_style_conversations"):
        return
    columns = {
        col["name"] for col in insp.get_columns("content_factory_cover_style_conversations")
    }
    if "summary_failure_streak" in columns:
        return
    sync_conn.execute(
        text(
            "ALTER TABLE content_factory_cover_style_conversations "
            "ADD COLUMN summary_failure_streak INTEGER NOT NULL DEFAULT 0"
        )
    )


def _migrate_sqlite_cover_style_conversation_messages(sync_conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if insp.has_table("content_factory_cover_style_conversation_messages"):
        return
    sync_conn.execute(
        text(
            "CREATE TABLE content_factory_cover_style_conversation_messages ("
            "id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, "
            "conversation_id VARCHAR(64) NOT NULL, "
            "role VARCHAR(16) NOT NULL, "
            "content TEXT NOT NULL, "
            "created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL"
            ")"
        )
    )
    sync_conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_cover_style_conv_messages_conversation_id "
            "ON content_factory_cover_style_conversation_messages (conversation_id)"
        )
    )
    sync_conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_cover_style_conv_messages_conv_created "
            "ON content_factory_cover_style_conversation_messages (conversation_id, created_at)"
        )
    )


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_factory() as session:
        yield session
