import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from scripts.sync_onedrive_photos import onedrive_link, pending_photos, store_image
from scripts.build_photo_manifest import build_manifest

LINK = "https://1drv.ms/i/c/test/example"
ENTRY = {"archiveId": "HON000003", "frontLink": LINK, "backLink": ""}


class PhotoSyncTests(unittest.TestCase):
    def test_only_public_onedrive_photo_links(self):
        self.assertTrue(onedrive_link(LINK))
        self.assertTrue(onedrive_link("https://onedrive.live.com/?view=8"))
        for url in ("http://1drv.ms/i/x", "https://1drv.ms/x/c/workbook",
                    "https://1drv.ms.evil.com/i/x", "https://a@1drv.ms/i/x", ""):
            self.assertFalse(onedrive_link(url))

    def test_empty_photo_folder_is_created(self):
        with tempfile.TemporaryDirectory() as directory:
            photos = Path(directory) / "photos"
            self.assertEqual(build_manifest(photos, photos / "missing.json"), {})
            self.assertTrue(photos.is_dir())

    def test_cache_and_manifest_use_imported_original(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            photos = root / "photos"
            photos.mkdir()
            catalog = root / "catalog.json"
            catalog.write_text(json.dumps({"specimens": [ENTRY]}))
            sample = root / "input.png"
            Image.new("RGB", (30, 20), "orange").save(sample)
            (photos / "HON000003-front-preview.png").write_bytes(sample.read_bytes())
            self.assertEqual(list(pending_photos([ENTRY], photos)), [("HON000003", "front", LINK)])
            target = store_image(sample, "HON000003", "front", LINK, photos)
            self.assertEqual(target.read_bytes(), sample.read_bytes())
            self.assertEqual(list(pending_photos([ENTRY], photos)), [])
            self.assertEqual(build_manifest(photos, catalog)["HON000003"], {"front": f"photos/{target.name}"})
            changed = dict(ENTRY, frontLink=LINK + "2")
            self.assertEqual(len(list(pending_photos([changed], photos))), 1)
            catalog.write_text(json.dumps({"specimens": [changed]}))
            self.assertNotIn("front", build_manifest(photos, catalog)["HON000003"])

    def test_recover_known_cached_photo_with_missing_link(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            photos = root / "photos"
            photos.mkdir()
            catalog = root / "catalog.json"
            fallback = json.loads((Path(__file__).resolve().parents[1] / "scripts" / "photo_fallbacks.json").read_text())["HON000003"]["front"]
            Image.new("RGBA", (20, 30), "orange").save(photos / fallback)
            catalog.write_text(json.dumps({"specimens": [dict(ENTRY, frontLink="")]}))
            self.assertEqual(build_manifest(photos, catalog)["HON000003"]["front"], f"photos/{fallback}")
            catalog.write_text(json.dumps({"specimens": [ENTRY]}))
            self.assertNotIn("HON000003", build_manifest(photos, catalog))
            original = photos / fallback
            original_bytes = original.read_bytes()
            self.assertEqual(original.read_bytes(), original_bytes)

    def test_html_is_not_an_image(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "input"
            source.write_text("<html>Sign in</html>")
            with self.assertRaises(Exception):
                store_image(source, "HON000003", "front", LINK, root / "photos")
            self.assertFalse((root / "photos").exists())


if __name__ == "__main__":
    unittest.main()
