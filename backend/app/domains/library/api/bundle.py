from __future__ import annotations

import json
from urllib.parse import quote

from fastapi import APIRouter, Depends, Response
from app.core.database import AsyncSession, get_db
from app.domains.library.api.deps import get_project_library
from app.domains.library.api.errors import http_error
from app.domains.library.exceptions import LibraryError
from app.domains.library.models.library import ProjectLibrary
from app.domains.library.queries.folder_queries import get_folder_in_library
from app.domains.library.schemas.folder_bundle import FolderBundleImportRequest, FolderBundleImportResult
from app.domains.library.services.bundle_service import build_folder_bundle, import_folder_bundle
from app.domains.library.exceptions import FolderNotFound

router = APIRouter()


def _attachment_content_disposition(filename: str) -> str:
    ascii_fallback = (
        "".join(
            c if ord(c) < 128 and (c.isalnum() or c in "._-") else "_"
            for c in filename
        ).strip("._")[:80]
        or "folder.ppb.json"
    )
    if not ascii_fallback.lower().endswith(".json"):
        ascii_fallback = f"{ascii_fallback}.ppb.json"
    encoded = quote(filename, safe="")
    return f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{encoded}"


@router.get("/folders/{folder_id}/export")
async def export_folder_bundle(
    folder_id: int,
    library: ProjectLibrary = Depends(get_project_library),
    db: AsyncSession = Depends(get_db),
) -> Response:
    if await get_folder_in_library(db, folder_id, library.id) is None:
        raise http_error(FolderNotFound())
    try:
        bundle = await build_folder_bundle(db, library.id, folder_id)
    except LibraryError as exc:
        raise http_error(exc) from exc
    filename = f"{bundle.source.root_folder_name}.ppb.json"
    body = json.dumps(bundle.model_dump(mode="json"), ensure_ascii=False, indent=2)
    return Response(
        content=body.encode("utf-8"),
        media_type="application/json",
        headers={"Content-Disposition": _attachment_content_disposition(filename)},
    )


@router.post("/import/folder-bundle", response_model=FolderBundleImportResult)
async def post_import_folder_bundle(
    body: FolderBundleImportRequest,
    library: ProjectLibrary = Depends(get_project_library),
    db: AsyncSession = Depends(get_db),
) -> FolderBundleImportResult:
    try:
        return await import_folder_bundle(
            db,
            library.id,
            body.target_parent_folder_id,
            body.bundle,
            skip_duplicate_github_url=body.skip_duplicate_github_url,
        )
    except LibraryError as exc:
        raise http_error(exc) from exc
