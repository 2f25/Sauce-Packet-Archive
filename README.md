# Sauce Packet Archive

A GitHub Pages website driven by the Inventory sheet in **Sauce Packet Archive v2.xlsx**. The site includes a searchable catalog, category colors, filters, grid/list layouts, individual specimen records, front/back photographs, and automatically calculated collection statistics.

Your Excel Online workbook remains the master database. The initial catalog contains the three records visible in your workbook on December 18, 2026. The five original photos are included (two ketchup, one Chick-fil-A lid, two honey); the optional AI-edited front previews are labeled on collection cards, while the detail views show the original photographs. No manufacturing year is inferred.

## 1. Publish your website

1. On GitHub, create a **public** repository named `Sauce-Packet-Archive`, with default branch `main`.
2. Extract the downloaded ZIP on your computer. Upload this project's **contents** to the root of that repository, not the ZIP itself. Keep the folder structure intact. A GitHub Desktop clone is the easiest method; copy the extracted files into the clone, commit, and push.
3. Confirm that **`.github/workflows/archive.yml`** is present in the repository. Some upload methods omit hidden folders. If needed, create a new file in GitHub with that exact workflow path and paste the included file's contents. Make sure `site/index.html`, `scripts/sync_excel.py`, and `archive-config.json` are present as well.
4. In the repository, open **Settings → Pages → Build and deployment → Source → GitHub Actions**.
5. Open **Actions → Sauce Packet Archive → Run workflow**. Select branch `main`, source `online`, and leave **allow_empty** off. This tests the live Excel connection (the site can also be deployed from the first push using the starter catalog).
6. The Pages URL will normally be `https://YOUR-GITHUB-USERNAME.github.io/Sauce-Packet-Archive/`. GitHub's Pages settings show the exact URL.
7. If the first synchronization fails, see Troubleshooting below. Your website can still publish the starter catalog by making a commit to main once Pages is configured.

The workflow checks for updates four times per hour, at minutes 7, 22, 37, and 52 UTC. GitHub Actions schedules are best-effort: runs may be delayed. Initial setup uses a public repository for no-cost GitHub Pages; public content in the repository is public to anyone.

## 2. Add new specimens

1. Edit the original Excel Online workbook in your browser.
2. Add a new row to the **Inventory** sheet, with a unique sequential Archive #, Brand, Sauce Name, Sauce Type, and Packaging Type. Fill the other columns as applicable.
3. Save your changes (Excel Online usually does this automatically).
4. The next successful synchronization will publish the new record, update filters/statistics, and retain the original archive-number sequence regardless of prefix. You can also run the workflow manually whenever you like.

**Important:** Format the Printed Code column as **Text** before entering codes. Excel can remove initial zeros or change long numeric strings if they are not stored as text. The website cannot reconstruct lost digits. A Date Collected is not a production date.

No changes to HTML, CSS, JavaScript, or the sync script are required for new categories, brands, countries, or records.

### Current Excel columns

| Workbook field | Website field |
|---|---|
| Archive # | Archive number, e.g. `KET000001` |
| Brand | Brand |
| Sauce Name | Specimen/product name |
| Sauce Type | Category |
| Subtype | Variant |
| Packaging Type | Packet, Tub, etc. |
| Country | Country |
| Printed Code | Printed code, preserved as text |
| Date Collected | Collection date |
| Notes | Notes |
| Front Photo | URL or Excel hyperlink |
| Back Photo | URL or Excel hyperlink |

You can add an optional **Year of Production** column and **Date Source** column later. Use only verified exact production years, otherwise `Unknown`. The website never derives production years from collection dates or printed codes. Incomplete rows with a brand or sauce name, duplicate IDs, unexpected headers, failed downloads, and accidentally empty inventories stop synchronization safely instead of replacing your current data.

## 3. Add photos

The easiest and most reliable option is to upload images into **`site/photos/`** in GitHub. Name them using the exact archive ID:

- `KET000004-front.jpg`
- `KET000004-back.jpg`

The index is regenerated automatically when changes are deployed, so newly uploaded photos associate with the right specimen by filename. Supported extensions: JPG, JPEG, PNG, WebP, AVIF, GIF. Use one original photo for each side; for tubs with only a lid, name it `-front`. Back photos are optional. You can use PNG instead of JPG without changing the code.

Optional display image: add `KET000004-front-preview.png` only for an AI-edited preview. It will be labeled as an AI-edited preview while the original remains visible in the detail view. If you have an accurate, non-generative background removal, use that as a normal front photo or retain the original as your authoritative offline copy.

The spreadsheet's Front Photo and Back Photo fields also support direct public image URLs and normal Excel hyperlinks. If an entry has a sharing link instead of a direct image URL, its detail page provides an **Open spreadsheet photo link** link. A OneDrive sharing page may not embed as an image; naming and uploading the original JPEG/PNG to `site/photos/` is recommended. Local file paths on your own computer do not work on public GitHub Pages.

Keep original images available and avoid placing personal data in any published notes or photo metadata.

## 4. Automatic synchronization

The supplied workbook link is already configured in `archive-config.json`. The website only serves the generated catalog, not the XLSX itself. However, the configuration's public viewing link is visible to anyone who can access the public repository. **Your workbook remains view-only.** If you prefer not to publish the sharing URL in GitHub's source code, replace the `source` value with an empty string **before the first upload**, and add a GitHub Actions repository secret called `EXCEL_SHARE_URL` containing your existing share link.

The workflow:

1. Attempts to fetch a downloadable XLSX using the OneDrive share link.
2. If OneDrive returns a viewer rather than XLSX, attempts the normal public Excel web **File → Create a Copy → Download a Copy** menu using Chromium.
3. Validates that the result is an Excel workbook and reads the Inventory sheet only (including hyperlink destinations).
4. Updates and commits `site/data/catalog.json` only when content changes.
5. Rebuilds the photo index and deploys the website with GitHub Pages.

The workbook's anonymous view and Download a Copy menu were verified. **Actual automated retrieval from this particular OneDrive personal share link has not been confirmed yet**: OneDrive's direct-file behavior varies and the original guest-browser download did not produce a confirmed file. The first Actions run is the real integration test. No Microsoft credentials are included, and the script never edits the workbook or bypasses access restrictions.

## 5. Troubleshooting

### The site has not published

- Make sure the repo is public and the Pages source is **GitHub Actions**.
- Confirm `.github/workflows/archive.yml` was uploaded and your default branch is `main`.
- In **Actions**, open the most recent run and inspect the failed step. If the first online sync failed and no site has launched yet, commit a small change to `main` to deploy the starter snapshot without contacting Excel.
- If the workflow cannot commit the catalog, check **Settings → Actions → General → Workflow permissions** and allow read/write permissions if available. Branch protection may also prevent the automation from committing to main.

### OneDrive sync failed

The scheduled workflow must actually receive an XLSX file; a page that merely opens for viewing is not sufficient. Keep the link set to anyone with the link, Can view, and allow downloading.

- Try **Actions → Sauce Packet Archive → Run workflow → browser**. This directly tests the guest Excel download flow.
- If that succeeds, you can set a GitHub Actions repository variable, `EXCEL_SYNC_MODE`, to `browser` if the direct-link route is consistently problematic. Scheduler then uses the browser path directly.
- If you obtain a working permanent direct workbook download URL, add it as a repository secret named `EXCEL_DOWNLOAD_URL`. The workflow uses it instead of the share link's direct-download attempt.
- A failure leaves the last published catalog intact. Re-run manually after addressing the cause.
- If Microsoft blocks anonymous automated downloads entirely, a fully authenticated Microsoft Graph/Power Automate integration will require additional account-side setup. Do not expose your Microsoft login or edit-access link in a public repository.

### Offline fallback

The site works without an active Excel connection using its last saved catalog. If synchronization cannot be used yet:

1. In Excel Online, download your workbook.
2. Upload the file to `imports/inventory.xlsx` (replace the file when you have a newer export).
3. Select **Actions → Sauce Packet Archive → Run workflow → local**. The uploaded workbook is parsed and the Pages catalog is updated.

In a public repository, the uploaded XLSX is public. Remove the import workbook after successful import if you don't want it retained in the repository's working tree (note that Git history may retain it). Only use this option if you are comfortable with its contents being public.

### Scheduled updates

Scheduled GitHub Actions can be delayed and may be disabled after extended inactivity in public repos. GitHub's Actions tab shows the latest run, outcome, and whether the workflow is enabled. The site's timestamp reports the date of the last catalog change rather than claiming every scheduled check succeeded.

## Local development

Run the following from the extracted project folder:

```bash
python3 -m http.server 8000 --directory site
```

Open http://localhost:8000 in a browser. Do not open index.html as a file directly, because browsers restrict local fetch requests.

To test the Excel importer and locally import a workbook:

```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v
python scripts/sync_excel.py --mode local --file /path/to/archive.xlsx
python scripts/build_photo_manifest.py
```

## File structure

```text
.github/workflows/archive.yml   Scheduled sync and Pages deployment
archive-config.json            Workbook link and worksheet name
requirements.txt               Python dependency
scripts/sync_excel.py          Download, validate, and convert workbook to JSON
scripts/build_photo_manifest.py Index front/back photos by archive number
tests/test_sync.py             Importer validation tests
site/index.html                Website
site/styles.css                Responsive visual design
site/app.js                    Search, filters, details, and pagination
site/data/catalog.json         Last good inventory snapshot
site/photos/                   Original images, display previews, photo index
imports/                       Optional local workbook import
```
