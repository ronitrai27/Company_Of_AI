---
name: read-docs-and-sheets
description: Read or write PDF, Word, Excel, PowerPoint and CSV files with the built-in file tools (no browser needed).
tags: documents, pdf, docx, xlsx, pptx, csv, sheets, office
source: firebull
---

# Documents, sheets and slides

Use the built-in file tools first; they do not need the computer or a browser.

- **PDF**: `documents.pdf` to read text/tables, merge, split, rotate, fill forms, encrypt/decrypt, extract images; `documents.ocr` for scanned pages; `documents.compress` to shrink.
- **Word (.docx)**: `documents.read` for the text, `documents.edit` to replace text in a template or add comments, `documents.make` to create one from a markdown body.
- **Excel/CSV**: `sheets.make` builds a workbook with formulas and number formats; `sheets.edit` changes cells; `data.query` runs SQL over CSV/XLSX/JSON and can export results.
- **PowerPoint**: `slides.make` builds a deck (themes, layouts, tables, charts, images, speaker notes); `slides.edit` changes an existing file.
- **Anything to a cloud drive**: `files.export_to_app` uploads to Google Drive/OneDrive/Dropbox (convert to a native Google file when asked).

After making a file, read it back once (`documents.read` or `data.query`) to confirm it has the content you meant to write, then link its path (a path under the home folder) in the final answer.