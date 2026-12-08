# PDF Straightener
A private, local Windows utility for deskewing scanned PDF documents.

## Quick start
Install Python 3.11 or 3.12 (64-bit) on the development PC. Double-click `run.bat` to install dependencies and launch. Or run `build.bat` to produce `dist/PDF-Straightener.exe`. The executable does not require a separate Python installation. Place an optional `app.ico` beside build.bat before building.

## Usage
1. Drop PDFs onto the window or use Add PDFs.
2. Select a document and use Auto page or Auto detect all.
3. Review each page using the arrows. Adjust the correction angle manually as needed. Reset page removes the correction.
4. Save as creates a corrected copy; Save all exports all loaded documents to a selected folder. Replace original verifies the corrected PDF before replacing it. The **Keep backup** checkbox is off by default and remembers your preference. Enable it to create a `.pdf.bak` beside the original; move any existing backup before replacing with backups enabled. With backups disabled, existing backup files are left untouched. A replacement without a backup cannot be undone by the app.

## Processing notes
- No network calls or uploads are made by the application. Installing dependencies requires internet access.
- Correction uses PDF content transformations instead of rasterizing pages, retaining original image resolution and searchable text. Corrected pages expand slightly to avoid clipping.
- Detection is based on horizontal line evidence; sparse, photographic, or highly skewed pages may require manual correction. Range: ±15 degrees.
- Signed/signature-enabled, encrypted (password-required), interactive form and attachment-containing PDFs are blocked. Corrected pages with annotations or links are blocked. Specialized PDF structures, accessibility tags, and advanced metadata may not survive export. Keep originals and inspect exported pages before relying on them.
- Batch detection is cancellable between pages; completed corrections remain in the preview. Export is synchronous.
- Tested the engine on a synthetic 2.77-degree skewed PDF; corrected residual detected as zero and searchable text retained. Python syntax checked. Windows GUI and executable build have not been tested in this environment.

## Files
`app.py` — interface; `engine.py` — detection and export; `requirements.txt` — dependencies; `run.bat` — development launcher; `build.bat` — standalone executable builder.

## Licensing
PyMuPDF is available under AGPL or commercial licensing; review its licensing terms before distributing the application.
