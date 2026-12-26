"""Mirror public Google Drive originals by archive number and side."""
import hashlib
import json
import re
import tempfile
import time
from pathlib import Path

import gdown
from PIL import Image

SITE = Path(__file__).resolve().parents[1] / "site"
FOLDER = "https://drive.google.com/drive/folders/1o3d3_kVTirEson5IowRLt10qo1tHITEv"
FORMATS = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp", "GIF": "gif", "AVIF": "avif"}


def key(value):
    # HOS00007 and HOS000007 identify the same packet.
    match = re.fullmatch(r"([A-Z]+)[ _-]*0*(\d+)", value.upper())
    return (match[1], match[2]) if match else None


def matches(entries, files):
    ids = {}
    for entry in entries:
        code = entry["archiveId"]
        k = key(code)
        if k and k in ids:
            raise ValueError("Ambiguous archive number " + code)
        if k:
            ids[k] = code
    result = {}
    for name, file_id in files:
        m = re.fullmatch(r"([A-Z]+[ _-]*\d+)[ _-]*(F|B|Front|Back)(?:\.(?:png|jpe?g|webp|gif|avif))?", name, re.I)
        if not m or key(m[1]) not in ids:
            continue
        code = ids[key(m[1])]
        side = "front" if m[2].lower().startswith("f") else "back"
        if (code, side) in result:
            raise ValueError(f"Duplicate Drive images for {code} {side}")
        result[code, side] = file_id
    return result


def fetch(file_id, target):
    gdown.download(id=file_id, output=str(target), quiet=True, use_cookies=False,
                   timeout=60, retries=2)
    with Image.open(target) as image:
        ext = FORMATS[image.format]
        image.verify()
    with Image.open(target) as image:
        image.load()
    return ext


def sync(site=SITE):
    photos = site / "photos"
    photos.mkdir(exist_ok=True)
    catalog = json.loads((site / "data/catalog.json").read_text())["specimens"]
    manifest = photos / "manifest.json"
    cache = photos / "drive-cache.json"
    old = json.loads(cache.read_text()) if cache.exists() else {}
    current, index = {}, {}
    now = int(time.time())
    with tempfile.TemporaryDirectory() as temp:
        rows = gdown.download_folder(url=FOLDER, skip_download=True, quiet=True,
                                     output=temp, use_cookies=False, timeout=60, retries=2)
        selected = matches(catalog, ((row.path, row.id) for row in rows))
        if catalog and not selected:
            raise ValueError("No matching Drive images. Keeping last successful snapshot.")
        for (code, side), file_id in sorted(selected.items()):
            stem = f"{code}-{side}"
            token = hashlib.sha256(file_id.encode()).hexdigest()
            previous = old.get(stem, {})
            # Refresh in-place revisions within a day. New IDs download immediately.
            if (previous.get("id") == token and now - previous["checked"] < 86400
                    and (photos / previous["name"]).is_file()):
                current[stem] = previous
            else:
                target = Path(temp) / stem
                ext = fetch(file_id, target)
                digest = hashlib.sha256(target.read_bytes()).hexdigest()[:20]
                name = f"{stem}-drive-{digest}.{ext}"
                (photos / name).write_bytes(target.read_bytes())
                current[stem] = dict(id=token, name=name, checked=now)
            index.setdefault(code, {})[side] = "photos/" + current[stem]["name"]
    for path, data in [(cache, current), (manifest, index)]:
        path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    active = {record["name"] for record in current.values()}
    for path in photos.glob("*-drive-*.*"):
        if path.name not in active and re.fullmatch(r"[A-Za-z]+\d+-(front|back)-drive-[a-f0-9]{20}\.\w+", path.name):
            path.unlink()
    print(f"Google Drive: {len(selected)} images for {len(index)} packets.")


if __name__ == "__main__":
    sync()
