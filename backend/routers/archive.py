"""Page "Alte Ablage" (archive_check.py): check an old archive against Immich
and delete what Immich holds.

Behind the login like every page. The diagnostics token does not reach these
routes (auth.EXEMPT_PREFIXES): the diagnostics API only reads the summary.
"""

import csv
import io

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse

import archive_check
import user_actions
from template_engine import render

router = APIRouter(prefix="/tools/ablage")

PAGE_URL = "/tools/ablage"
SECTION = "archive"


def _int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@router.get("")
async def archive_page(request: Request):
    return await render(request, "tools_archive.html", {
        "accounts": await archive_check.accounts(),
        "archive_root": archive_check.ARCHIVE_ROOT,
        "mounted": archive_check.mounted(),
        "work": user_actions.status(archive_check.PAGE),
    })


@router.get("/api/status")
async def archive_status():
    return JSONResponse(await archive_check.status())


@router.get("/api/folders")
async def archive_folders(path: str = ""):
    return JSONResponse(await archive_check.folders(path))


@router.get("/api/files")
async def archive_files(folder: str = "", finding: str = "", page: int = 1, sort: str = "path", desc: int = 0):
    return JSONResponse(await archive_check.files_page(folder, finding, page, sort=sort, desc=bool(desc)))


@router.get("/export.csv")
async def archive_export(folder: str = "", finding: str = ""):
    labels = {f: await user_actions.message(SECTION, f"finding_{f}") for f in archive_check.FINDINGS}
    head = [await user_actions.message(SECTION, k) for k in
            ("col_file", "csv_bytes", "col_finding", "csv_asset", "csv_note", "csv_checked", "csv_deleted")]

    async def lines():
        buf = io.StringIO()
        out = csv.writer(buf, delimiter=";")
        buf.write("﻿")  # Excel reads UTF-8 with it
        out.writerow(head)
        async for r in archive_check.csv_rows(folder, finding):
            out.writerow([archive_check.relative(r.path), r.size, labels.get(r.finding, r.finding),
                          r.asset_id or "", r.note or "",
                          r.checked_at.isoformat(sep=" ", timespec="seconds") if r.checked_at else "",
                          r.deleted_at.isoformat(sep=" ", timespec="seconds") if r.deleted_at else ""])
            if buf.tell() > 65536:
                yield buf.getvalue()
                buf.seek(0)
                buf.truncate()
        yield buf.getvalue()

    return StreamingResponse(lines(), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="alte-ablage.csv"'})


async def _start(request: Request, starter):
    form = await request.form()
    try:
        action = await starter(form)
    except archive_check.Refused as exc:
        return await user_actions.answer(request, PAGE_URL, SECTION,
                                         user_actions.note(exc.code, "error", **exc.params))
    return await user_actions.answer(request, PAGE_URL, SECTION, action=action)


@router.post("/check")
async def archive_check_start(request: Request):
    """Read every picture and video below the folder and ask Immich — changes nothing."""
    return await _start(request, lambda form: archive_check.start_check(
        form.get("folder") or "", _int(form.get("account"))))


@router.post("/delete")
async def archive_delete_start(request: Request):
    """Delete the files of the last check that Immich holds — refused when
    their number is no longer the one the page showed."""
    return await _start(request, lambda form: archive_check.start_delete(
        form.get("folder") or "", _int(form.get("account")), _int(form.get("expected"), -1),
        bool(form.get("prune"))))


@router.post("/cancel")
async def archive_cancel():
    return JSONResponse({"ok": archive_check.cancel()})
