"""Cache original photos from public OneDrive links in the catalog.

Uses OneDrive's ordinary guest Download button, not an authenticated API.
Only recognized OneDrive sharing links are visited. Errors leave existing
photos and catalog intact, and unmatched links can be retried next run.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "site" / "data" / "catalog.json"
PHOTOS = ROOT / "site" / "photos"
MAX_BYTES = 30 * 1024 * 1024
FORMATS = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp", "GIF": "gif", "AVIF": "avif"}
MAX_PER_RUN = 12


def onedrive_link(url):
    try:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.username or parts.password or parts.port not in (None, 443):
            return False
        return (parts.hostname == "1drv.ms" and parts.path.startswith("/i/")) or (
            parts.hostname == "onedrive.live.com" and bool(parts.query))
    except (TypeError, ValueError, AttributeError):
        return False


def photo_stem(archive_id, side, url):
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]*", archive_id) or side not in ("front", "back"):
        raise ValueError("Invalid archive identifier or photo side.")
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
    return f"{archive_id}-{side}-od-{digest}"


def cached_photo(archive_id, side, url, photos=PHOTOS):
    if not onedrive_link(url):
        return None
    stem = photo_stem(archive_id, side, url)
    for ext in FORMATS.values():
        path = photos / f"{stem}.{ext}"
        if path.is_file() and path.stat().st_size:
            return path
    return None


def pending_photos(entries, photos=PHOTOS, refresh=False):
    for entry in entries:
        archive_id = entry["archiveId"]
        for side in ("front", "back"):
            url = entry.get(side + "Link", "")
            if onedrive_link(url) and (refresh or cached_photo(archive_id, side, url, photos) is None):
                yield archive_id, side, url


def store_image(source, archive_id, side, url, photos=PHOTOS):
    from PIL import Image
    source = Path(source)
    if not 0 < source.stat().st_size <= MAX_BYTES:
        raise ValueError("Photo is empty or exceeds 30 MB.")
    with Image.open(source) as image:
        ext = FORMATS.get(image.format)
        if not ext:
            raise ValueError("Unsupported photo format.")
        if image.width * image.height > 60_000_000:
            raise ValueError("Photo exceeds 60 megapixels.")
        image.verify()
    photos.mkdir(parents=True, exist_ok=True)
    target = photos / f"{photo_stem(archive_id, side, url)}.{ext}"
    # Write only verified original image bytes; never save an HTML login page.
    data = source.read_bytes()
    if not target.exists() or target.read_bytes() != data:
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(target)
    for other_ext in FORMATS.values():
        other = target.with_suffix("." + other_ext)
        if other != target and other.exists():
            other.unlink()
    return target


def download_photo(context, url, target):
    page = context.new_page()
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=35000)
        # The anonymous OneDrive photo viewer exposes a normal Download menu.
        # Do not proceed through a sign-in or challenge.
        button = page.get_by_role("menuitem", name="Download", exact=True).first
        button.wait_for(state="visible", timeout=45000)
        if urlsplit(page.url).hostname != "onedrive.live.com":
            raise ValueError("Unexpected OneDrive viewer destination.")
        with page.expect_download(timeout=60000) as event:
            button.click(timeout=10000)
        event.value.save_as(target)
    finally:
        page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--needs-download", action="store_true",
                        help="Exit 0 when a photo needs importing; 1 otherwise.")
    parser.add_argument("--refresh", action="store_true",
                        help="Also re-download previously cached links.")
    args = parser.parse_args()
    entries = json.loads(CATALOG.read_text(encoding="utf-8"))["specimens"]
    pending = list(pending_photos(entries, refresh=args.refresh))
    if args.needs_download:
        return 0 if pending else 1
    if not pending:
        print("No new OneDrive photographs to import.")
        return 0
    from playwright.sync_api import sync_playwright
    imported = failed = 0
    with tempfile.TemporaryDirectory() as directory, sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(accept_downloads=True, locale="en-US")
        try:
            for archive_id, side, url in pending[:MAX_PER_RUN]:
                try:
                    path = Path(directory) / "download"
                    if path.exists():
                        path.unlink()
                    download_photo(context, url, path)
                    store_image(path, archive_id, side, url)
                    print(f"Imported {archive_id} {side}.")
                    imported += 1
                except Exception as exc:
                    # Never log the share URL or temporary access credentials.
                    print(f"::warning::Could not import {archive_id} {side} ({type(exc).__name__}). Check public viewing and download permission.")
                    failed += 1
        finally:
            browser.close()
    print(f"Imported {imported}; failed {failed}; deferred {max(0, len(pending)-MAX_PER_RUN)}.")
    # A photo failure must not discard a valid inventory or existing photos.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
