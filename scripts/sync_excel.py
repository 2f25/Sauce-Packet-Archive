"""Read the public Excel workbook, validate its Inventory sheet, and publish JSON atomically.

No workbook mutations. No guessed production years. The last good catalog is kept
when download, workbook validation, or extraction fails.
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "archive-config.json"
CATALOG = ROOT / "site" / "data" / "catalog.json"
LIMIT = 100 * 1024 * 1024

ALIASES = {
    "archiveId": ["Archive #", "Archive Number", "Archive ID", "Archive No", "ID"],
    "brand": ["Brand", "Brand Name"],
    "name": ["Sauce Name", "Product Name", "Name"],
    "type": ["Sauce Type", "Type", "Category"],
    "subtype": ["Subtype", "Sub Type", "Subcategory", "Sub Category"],
    "packaging": ["Packaging Type", "Packaging", "Type of Packet", "Packet Type", "Form Factor"],
    "country": ["Country", "Country of Origin", "Location"],
    "printedCode": ["Printed Code", "Lot Code", "Package Code"],
    "collected": ["Date Collected", "Collection Date", "Date Acquired", "Acquired"],
    "productionYear": ["Year of Production", "Production Year", "Year Manufactured", "Manufacturing Year"],
    "dateSource": ["Date Source", "Production Year Source", "Year Source"],
    "notes": ["Notes", "Note"],
    "frontLink": ["Front Photo", "Front Image", "Front Photo Link", "Front"],
    "backLink": ["Back Photo", "Back Image", "Back Photo Link", "Back"],
}
REQUIRED = ("archiveId", "brand", "name", "type", "packaging")
EMPTY_VALUES = {"", "n/a", "na", "none", "unknown", "-", "—"}
class PreviewPage(Exception):
    """The shared link returned HTML instead of a spreadsheet."""

def normalized(text):
    return re.sub(r"[^a-z0-9]", "", str(text or "").casefold())

def remove_zeros_loss(cell):
    """Respect Excel text and simple zero-padding formats; lost zeros cannot be recovered."""
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if isinstance(value, float) and not value.is_integer():
            return str(value)
        integer = int(value)
        fmt = str(cell.number_format or "").split(";")[0]
        if re.fullmatch(r"0+", fmt):
            return str(integer).zfill(len(fmt))
        return str(integer)
    return str(value).strip()

def clean(value):
    return "" if value is None else str(value).strip()

def https_link(value):
    text = clean(value)
    if not text:
        return ""
    try:
        url = urllib.parse.urlsplit(text)
        return text if url.scheme in ("https", "http") and url.netloc and not url.username and not url.password else ""
    except ValueError:
        return ""

def photo_link(raw_cell, cached_cell):
    link = getattr(raw_cell, "hyperlink", None)
    if link and link.target:
        return https_link(link.target)
    val = raw_cell.value
    if isinstance(val, str) and val.lstrip().upper().startswith("=HYPERLINK("):
        match = re.match(r'\s*=HYPERLINK\(\s*"((?:[^"]|"")*)"', val, flags=re.I)
        if match:
            return https_link(match.group(1).replace('""', '"'))
    return https_link(cached_cell.value) or https_link(val)

def as_date(value):
    if isinstance(value, (dt.datetime, dt.date)):
        return value.date().isoformat() if isinstance(value, dt.datetime) else value.isoformat()
    text = clean(value)
    if not text or text.casefold() in EMPTY_VALUES:
        return ""
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d", "%b %d, %Y"):
        try:
            return dt.datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            pass
    # Preserve unexpected input rather than silently inventing a date.
    return text

def year(value):
    if isinstance(value, (dt.datetime, dt.date)):
        return str(value.year)
    text = clean(value)
    if not text or text.casefold() in EMPTY_VALUES:
        return "Unknown"
    if re.fullmatch(r"\d{4}(?:\.0)?", text):
        return text[:4]
    # Keep non-exact years out of the verified year field.
    return "Unknown"

def check_workbook(payload):
    if len(payload) > LIMIT:
        raise ValueError("Workbook exceeds 100 MB.")
    if not payload.startswith(b"PK"):
        raise PreviewPage("OneDrive returned a preview or another non-XLSX response.")
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        if "[Content_Types].xml" not in archive.namelist() or "xl/workbook.xml" not in archive.namelist():
            raise ValueError("Downloaded ZIP is not an Excel workbook.")
        # Bound total inflated size to avoid excessive processing.
        if sum(info.file_size for info in archive.infolist()) > 500 * 1024 * 1024:
            raise ValueError("Workbook is too large to process.")
    return payload

def with_download_flag(url):
    parts = urllib.parse.urlsplit(url)
    params = [(k,v) for k,v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True) if k != "download"]
    params.append(("download","1"))
    return urllib.parse.urlunsplit((parts.scheme,parts.netloc,parts.path,urllib.parse.urlencode(params),parts.fragment))

def fetch_direct(source):
    override = os.environ.get("EXCEL_DOWNLOAD_URL", "").strip()
    url = override or with_download_flag(source)
    if not https_link(url) or urllib.parse.urlsplit(url).scheme != "https":
        raise ValueError("Expected an HTTPS workbook download URL.")
    req = urllib.request.Request(url, headers={"Accept":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet, application/octet-stream, */*", "User-Agent":"Sauce-Packet-Archive/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            payload = resp.read(LIMIT + 1)
    except urllib.error.HTTPError as exc:
        # Do not try to work around a denied or rate-limited direct endpoint.
        if exc.code in (401,403,429):
            raise ValueError(f"Download endpoint denied access (HTTP {exc.code}). Verify public download permission before retrying.") from None
        raise ValueError(f"Direct download returned HTTP {exc.code}.") from None
    except urllib.error.URLError:
        raise ValueError("Network error reaching OneDrive. Keep the existing catalog and retry later.") from None
    return check_workbook(payload)

def fetch_browser(source):
    """Anonymous guest browser uses the actual public Excel Download a Copy menu.

    This is an optional fallback for OneDrive personal links that render a viewer.
    It does not sign in, solve verification prompts, or use hidden endpoints.
    """
    from playwright.sync_api import sync_playwright
    with tempfile.TemporaryDirectory() as directory, sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(accept_downloads=True, locale="en-US")
        page = context.new_page()
        downloads = []
        def listen(tab):
            tab.on("download", lambda download: downloads.append(download))
        listen(page)
        context.on("page", lambda tab: listen(tab) if tab != page else None)
        try:
            page.goto(source, wait_until="domcontentloaded", timeout=90000)
            frame = None
            deadline = time.monotonic() + 75
            while time.monotonic() < deadline:
                for candidate in page.frames:
                    try:
                        launcher = candidate.locator("#FileMenuFlyoutLauncher")
                        if launcher.count() and launcher.first.is_visible():
                            frame = candidate
                            break
                    except Exception:
                        continue
                if frame:
                    break
                page.wait_for_timeout(1000)
            if frame is None:
                raise ValueError("Public Excel viewer did not expose the File menu; sign-in or verification may be required.")
            frame.locator("#FileMenuFlyoutLauncher").first.click(timeout=15000)
            frame.get_by_text("Create a Copy", exact=True).first.click(timeout=15000)
            frame.get_by_text("Download a Copy", exact=True).first.click(timeout=15000)
            deadline = time.monotonic() + 90
            while not downloads and time.monotonic() < deadline:
                page.wait_for_timeout(500)
            if not downloads:
                raise ValueError("Excel did not start a download. Verify download permission or supply a working direct URL.")
            path = Path(directory) / "workbook.xlsx"
            downloads[0].save_as(path)
            return check_workbook(path.read_bytes())
        finally:
            browser.close()

def header_mapping(sheet):
    lookup = {normalized(alias):key for key, aliases in ALIASES.items() for alias in aliases}
    for row in sheet.iter_rows(min_row=1, max_row=min(20,sheet.max_row), max_col=min(120,sheet.max_column)):
        mapping = {}
        for cell in row:
            key = lookup.get(normalized(cell.value))
            if key and key not in mapping:
                mapping[key] = cell.column
        if all(key in mapping for key in REQUIRED):
            return row[0].row, mapping
    raise ValueError("Cannot find Inventory headers (Archive #, Brand, Sauce Name, Sauce Type, Packaging Type).")

def parse_inventory(payload, sheet_name="Inventory"):
    check_workbook(payload)
    raw = load_workbook(io.BytesIO(payload), data_only=False, keep_links=False)
    cached = load_workbook(io.BytesIO(payload), data_only=True, keep_links=False)
    try:
        title = next((name for name in raw.sheetnames if normalized(name)==normalized(sheet_name)),None)
        if title is None:
            raise ValueError(f"Worksheet {sheet_name!r} not found.")
        sheet, values = raw[title], cached[title]
        header, columns = header_mapping(sheet)
        if sheet.max_row > 200000:
            raise ValueError("Inventory sheet is unusually large. Remove excessive empty formatted rows.")
        entries, seen = [], set()
        for row in range(header + 1, sheet.max_row + 1):
            def rawcell(key):
                return sheet.cell(row, columns[key]) if key in columns else None
            def cachedcell(key):
                return values.cell(row, columns[key]) if key in columns else None
            def get(key):
                cell = cachedcell(key)
                return cell.value if cell is not None else None
            def value(key):
                return clean(get(key))
            brand, name = value("brand"), value("name")
            # Preformatted empty table rows and preallocated IDs do not count.
            if not brand and not name:
                continue
            idcell = cachedcell("archiveId")
            archive_id = remove_zeros_loss(idcell).upper()
            if not archive_id or not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]*",archive_id):
                raise ValueError(f"Invalid or missing archive number in row {row}.")
            if archive_id in seen:
                raise ValueError(f"Duplicate archive number {archive_id} in row {row}.")
            if not all((brand,name,value("type"),value("packaging"))):
                raise ValueError(f"Row {row} is incomplete. Fill the required columns before syncing.")
            seen.add(archive_id)
            codecell = cachedcell("printedCode")
            entry = {
                "archiveId":archive_id, "brand":brand, "name":name,
                "type":value("type"), "subtype":value("subtype"),
                "packaging":value("packaging"), "country":value("country"),
                "printedCode":remove_zeros_loss(codecell) if codecell is not None else "",
                "collected":as_date(get("collected")), "productionYear":year(get("productionYear")),
                "notes":value("notes"), "frontLink":"", "backLink":""
            }
            if value("dateSource"):
                entry["dateSource"]=value("dateSource")
            for side in ("frontLink","backLink"):
                if side in columns:
                    entry[side]=photo_link(rawcell(side),cachedcell(side))
            entries.append(entry)
        def ordering(e):
            match = re.search(r"\d+$",e["archiveId"])
            return (0,int(match.group()),e["archiveId"]) if match else (1,0,e["archiveId"])
        return sorted(entries,key=ordering)
    finally:
        raw.close()
        cached.close()

def publish(entries, source, output=CATALOG, allow_empty=False):
    output=Path(output)
    previous={}
    if output.exists():
        previous=json.loads(output.read_text(encoding="utf-8"))
    if not entries and not allow_empty:
        raise ValueError("No complete specimens found. Refusing to replace the last good inventory with an empty catalog.")
    if previous.get("specimens")==entries and previous.get("source")==source:
        print(f"No data changes ({len(entries)} specimens).")
        return False
    doc={"schemaVersion":1,"source":source,"updatedAt":dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),"specimens":entries}
    tmp=output.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    tmp.replace(output)
    print(f"Catalog updated: {len(entries)} specimens.")
    return True

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode",choices=("direct","browser","local"),default="direct")
    parser.add_argument("--file",type=Path,help="Path to a manually exported XLSX for local mode")
    parser.add_argument("--allow-empty",action="store_true")
    parser.add_argument("--output",type=Path,default=CATALOG)
    args=parser.parse_args()
    config=json.loads(CONFIG.read_text(encoding="utf-8"))
    source=os.environ.get("EXCEL_SHARE_URL", "").strip() or config["source"]
    try:
        if args.mode=="local":
            if not args.file:raise ValueError("--file is required for local mode.")
            payload=args.file.read_bytes()
        elif args.mode=="direct":
            payload=fetch_direct(source)
        else:
            payload=fetch_browser(source)
        entries=parse_inventory(payload,config.get("worksheet","Inventory"))
        publish(entries,"Local Excel import" if args.mode=="local" else "Excel Online",args.output,args.allow_empty)
        return 0
    except PreviewPage as exc:
        print(f"Direct file not available: {exc}",file=sys.stderr)
        return 3 if args.mode=="direct" else 1
    except Exception as exc:
        print(f"Sync stopped; the existing catalog was not overwritten. {exc}",file=sys.stderr)
        return 1
if __name__=="__main__":
    raise SystemExit(main())
