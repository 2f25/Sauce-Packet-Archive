import unittest
from scripts.sync_drive import matches


class DriveTests(unittest.TestCase):
    entries = [{"archiveId": "HOS000007"}, {"archiveId": "HOT000007"}]

    def test_sides_and_padding(self):
        files = [("HOS00007 B.png", "a"), ("hos000007_f.JPG", "b"),
                 ("HOT000007F.webp", "c"), ("KET000007 B.png", "d")]
        self.assertEqual(matches(self.entries, files), {
            ("HOS000007", "back"): "a", ("HOS000007", "front"): "b",
            ("HOT000007", "front"): "c"})

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            matches(self.entries, [("HOS7 F.png", "a"), ("HOS000007 F.png", "b")])
