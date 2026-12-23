"""Index original repository images and linked OneDrive photo downloads."""
import json
import re
from pathlib import Path

if __package__:
    from .sync_onedrive_photos import cached_photo
else:
    from sync_onedrive_photos import cached_photo

ROOT = Path(__file__).resolve().parents[1]
PHOTOS = ROOT / "site" / "photos"
CATALOG = ROOT / "site" / "data" / "catalog.json"
PATTERN = re.compile(r"^([A-Za-z0-9_-]+)-((?:front|back))(-preview)?\.(png|jpe?g|webp|avif|gif)$", re.I)
EXTENSIONS = {"png": 0, "jpg": 1, "jpeg": 2, "webp": 3, "avif": 4, "gif": 5}


def build_manifest(photos=PHOTOS, catalog=CATALOG):
    fallback_path = Path(__file__).with_name("photo_fallbacks.json")
    fallbacks = json.loads(fallback_path.read_text(encoding="utf-8")) if fallback_path.is_file() else {}
    photos.mkdir(parents=True, exist_ok=True)
    result = {}
    for path in sorted(photos.iterdir(), key=lambda p: (EXTENSIONS.get(p.suffix.lower()[1:], 99), p.name.lower())):
        if not path.is_file():
            continue
        match = PATTERN.fullmatch(path.name)
        if not match:
            continue
        archive_id, side, preview, _extension = match.groups()
        key = side.lower() + ("Preview" if preview else "")
        result.setdefault(archive_id.upper(), {}).setdefault(key, f"photos/{path.name}")
    # An imported original takes precedence over any manually uploaded image
    # and any older generated preview for that side.
    if catalog.exists():
        for entry in json.loads(catalog.read_text(encoding="utf-8"))["specimens"]:
            archive_id = entry["archiveId"]
            for side in ("front", "back"):
                path = cached_photo(archive_id, side, entry.get(side + "Link", ""), photos)
                # Recover explicitly selected repository photos only when the
                # spreadsheet has no link. A new nonempty link always wins.
                if not path and not entry.get(side + "Link", ""):
                    name = fallbacks.get(archive_id, {}).get(side, "")
                    if name and Path(name).name == name and (photos / name).is_file():
                        path = photos / name
                if path:
                    record = result.setdefault(archive_id, {})
                    record[side] = f"photos/{path.name}"
                    record.pop(side + "Preview", None)
    return result


if __name__ == "__main__":
    manifest = build_manifest()
    (PHOTOS / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Indexed photographs for {len(manifest)} specimens.")
