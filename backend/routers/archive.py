"""Page "Alte Ablage" (archive_check.py): check an old archive against Immich,
delete what Immich holds, take what it does not into an inbox.

Behind the login like every page. The diagnostics token does not reach these
routes (auth.EXEMPT_PREFIXES): the diagnostics API only reads the summary.
"""

import csv
import io

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse

import archive_check
import archive_known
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
        "inboxes": await archive_check.inboxes(),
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
    return JSONResponse(await archive_check.files_page(folder, finding, page, sort=sort, desc=bool(desc),
                                                       texts=await user_actions.texts(SECTION)))


@router.get("/export.csv")
async def archive_export(folder: str = "", finding: str = ""):
    texts = await user_actions.texts(SECTION)
    head = [texts.get(k) or k for k in
            ("col_file", "csv_bytes", "col_finding", "csv_asset", "csv_note", "csv_checked", "csv_deleted")]

    async def lines():
        buf = io.StringIO()
        out = csv.writer(buf, delimiter=";")
        buf.write("﻿")  # Excel reads UTF-8 with it
        out.writerow(head)
        async for r in archive_check.csv_rows(folder, finding):
            note = [archive_known.describe(r.detail, texts), texts.get(f"note_{r.note}") or r.note]
            out.writerow([archive_check.relative(r.path), r.size, texts.get(f"finding_{r.finding}") or r.finding,
                          r.asset_id or "", "; ".join(n for n in note if n),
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


@router.post("/take")
async def archive_take_start(request: Request):
    """Copy files of the last check that Immich does not hold into an inbox:
    those in `ids`, or all of one finding."""
    def starter(form):
        ids = [_int(i, -1) for i in form.getlist("ids")]
        return archive_check.start_take(
            form.get("folder") or "", _int(form.get("account")), form.get("finding") or "", ids or None,
            _int(form.get("expected"), -1), _int(form.get("inbox"), -1))
    return await _start(request, starter)


@router.post("/cancel")
async def archive_cancel():
    return JSONResponse({"ok": archive_check.cancel()})
