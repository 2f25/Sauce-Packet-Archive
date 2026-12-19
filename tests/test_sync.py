import datetime as dt
import io
import json
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook
from scripts.sync_excel import parse_inventory, publish, check_workbook, PreviewPage, with_download_flag

HEADERS = ["Archive #","Brand","Sauce Name","Sauce Type","Subtype","Packaging Type","Country","Printed Code","Date Collected","Notes","Front Photo","Back Photo"]

def workbook(rows, extra_headers=()):
    wb=Workbook()
    ws=wb.active
    ws.title="Inventory"
    ws.append(HEADERS+list(extra_headers))
    for row in rows:ws.append(row)
    # A hyperlink with a display label, as in the live workbook.
    if rows:
        ws["K2"].hyperlink="https://example.com/original-front.jpg"
    buffer=io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()

def row(id="KET000001",code="04050036052700"):
    return [id,"Heinz","Tomato Ketchup","Ketchup","Standard","Packet","United States",code,dt.date(2026,12,16),"","Front","N/A"]

class SyncTests(unittest.TestCase):
    def test_exact_code_hyperlink_date_and_unknown_year(self):
        result=parse_inventory(workbook([row()]))[0]
        self.assertEqual(result["archiveId"],"KET000001")
        self.assertEqual(result["printedCode"],"04050036052700")
        self.assertEqual(result["frontLink"],"https://example.com/original-front.jpg")
        self.assertEqual(result["backLink"],"")
        self.assertEqual(result["collected"],"2026-12-16")
        self.assertEqual(result["productionYear"],"Unknown")
    def test_global_sequential_order(self):
        rows=[row("HON000003"),row("KET000001"),row("SPC000002")]
        self.assertEqual([e["archiveId"] for e in parse_inventory(workbook(rows))],["KET000001","SPC000002","HON000003"])
    def test_empty_formatted_row_ignored(self):
        self.assertEqual(len(parse_inventory(workbook([row(),["HON000002"]]))),1)
    def test_duplicate_fails(self):
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            parse_inventory(workbook([row(),row()]))
    def test_production_year_is_explicit(self):
        result=parse_inventory(workbook([row()+[2024]],["Year of Production"]))[0]
        self.assertEqual(result["productionYear"],"2024")
        result=parse_inventory(workbook([row()+["2023–2024"]],["Year of Production"]))[0]
        self.assertEqual(result["productionYear"],"Unknown")
    def test_html_not_xlsx(self):
        with self.assertRaises(PreviewPage):check_workbook(b"<html>Preview</html>")
    def test_preserve_previous_on_empty_and_unchanged(self):
        result=parse_inventory(workbook([row()]))
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"catalog.json"
            self.assertTrue(publish(result,"Excel Online",path))
            before=path.read_bytes()
            self.assertFalse(publish(result,"Excel Online",path))
            with self.assertRaises(ValueError):publish([],"Excel Online",path)
            self.assertEqual(before,path.read_bytes())
    def test_download_query(self):
        self.assertEqual(with_download_flag("https://1drv.ms/test?e=abc"),"https://1drv.ms/test?e=abc&download=1")

if __name__=="__main__":
    unittest.main()
