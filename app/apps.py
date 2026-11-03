"""توزيع التطبيقات: PWA (manifest + service worker) وصفحة /app وملفات التحميل.
روابط التحميل تُؤخذ من متغيرات البيئة DL_* أو من الملفات الموجودة في static/downloads/."""
import os
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

from .langs import LANGS

STATIC = Path(__file__).resolve().parent.parent / "static"
DL = STATIC / "downloads"
router = APIRouter()
BUILD = {"v": "0"}

FILES = {  # المفتاح → (اسم الملف المحلي، متغير البيئة، نوع MIME)
    "android": ("TransparentTA.apk", "DL_ANDROID_URL", "application/vnd.android.package-archive"),
    "windows": ("TransparentTA-Setup.exe", "DL_WINDOWS_URL", "application/vnd.microsoft.portable-executable"),
    "mac": ("TransparentTA.dmg", "DL_MAC_URL", "application/x-apple-diskimage"),
    "linux": ("TransparentTA.AppImage", "DL_LINUX_URL", "application/octet-stream"),
}
EXTRA = {"TransparentTA.deb": "application/vnd.debian.binary-package"}
MIME = {v[0]: v[2] for v in FILES.values()} | EXTRA


def _link(key):
    name, env, _ = FILES[key]
    ext = (os.getenv(env) or "").strip()
    if ext.startswith("https://"):
        return ext
    return f"/download/{name}" if (DL / name).is_file() else None


@router.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return FileResponse(STATIC / "manifest.webmanifest", media_type="application/manifest+json", headers={"Cache-Control": "public, max-age=3600"})


@router.get("/sw.js", include_in_schema=False)
def sw():
    js = (STATIC / "sw.js").read_text(encoding="utf-8").replace("__V__", BUILD["v"])
    return Response(js, media_type="application/javascript", headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})


@router.get("/api/app/info", include_in_schema=False)
def info():
    files = {k: _link(k) for k in FILES}
    files["linux_deb"] = f"/download/TransparentTA.deb" if (DL / "TransparentTA.deb").is_file() else None
    return JSONResponse({"files": files, "ios": (os.getenv("DL_IOS_URL") or "").strip() or None}, headers={"Cache-Control": "no-cache"})


@router.get("/download/{name}", include_in_schema=False)
def download(name: str):
    if name not in MIME or not (DL / name).is_file():
        raise HTTPException(404)
    return FileResponse(DL / name, media_type=MIME[name], filename=name, headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"})


def page(request: Request):
    from . import site
    html = (STATIC / "app.html").read_text(encoding="utf-8").replace("__V__", BUILD["v"]).replace("__ORIGIN__", site.base(request))
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


def lang_page(request: Request, lang: str):
    if lang not in LANGS:
        raise HTTPException(404)
    return page(request)


router.add_api_route("/app", page, methods=["GET"], include_in_schema=False)
router.add_api_route("/{lang}/app", lang_page, methods=["GET"], include_in_schema=False)
