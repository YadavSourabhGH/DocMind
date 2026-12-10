# DocMind

Document classification, field extraction and human review — Case Study 140, CO2.

DocMind is a local college project that reads a PDF or scanned image, identifies its document type, extracts eight fields and decides whether it can be saved automatically or needs human review. Approved records can be exported as CSV, Excel (.xlsx) or JSON.

## Hosted demonstration

**Live site:** [docmind-sourabh.onrender.com](https://docmind-sourabh.onrender.com/)

The Render Free web service runs the complete FastAPI interface and local Tesseract OCR using the root `Dockerfile`. It tracks the `main` branch and uses `/api/config` as its health check. The image copies only app code, dependencies and static assets; local `.env`, virtualenv and database files are excluded by the explicit COPY instructions.

- **Temporary storage:** SQLite is written to `/data/docmind.sqlite3` inside the container. The free plan has no persistent disk; records and uploads can disappear on restart, redeploy or idle shutdown. Export results you want to keep.
- **Cold starts:** the free instance sleeps when idle, so the first visit may take about a minute to load.
- **Groq:** local extraction and OCR work immediately. Add `GROQ_API_KEY` in the Render service’s Environment settings and redeploy to enable the AI checkbox. Keep the key out of GitHub.
- **Shared demo:** this version has no login or separate user storage. All visitors use the same document list. Upload fictional samples only.

Render service: `docmind-sourabh` (Docker, Free, Singapore). Public PDF and PNG uploads were checked after deployment; the PDF was auto-approved and its scanned copy was held for duplicate review.

## Contents

- [Architecture and workflow](#architecture-and-workflow)
- [Technology stack](#technology-stack)
- [How processing works](#how-processing-works)
- [Document categories and fields](#document-categories-and-fields)
- [Run on macOS](#run-on-macos)
- [Run on Windows](#run-on-windows)
- [Run on Linux](#run-on-linux)
- [Configuration and Groq](#configuration-and-groq)
- [Use the application](#use-the-application)
- [Backend API reference](#backend-api-reference)
- [Scoring and review decisions](#scoring-and-review-decisions)
- [Database and project files](#database-and-project-files)
- [Troubleshooting](#troubleshooting)
- [Scope and limitations](#scope-and-limitations)
- [Viva explanation](#viva-explanation)

## Architecture and workflow

![DocMind system architecture](docs/images/architecture.png)

The browser talks to FastAPI. The backend reads documents, extracts fields, applies evidence checks and stores records in SQLite. Groq is optional and receives extracted text only.

![Document processing and review flow](docs/images/processing-flow.png)

Eligible documents are auto-approved; all other records wait for human review. Exports include auto-approved and human-verified records by default; choose **All scans, including needs review** to include pending scans with their status. Diagram images are stored in `docs/images/`.

## Technology stack

The version ranges below come from `requirements.txt`; they are installation constraints, not the exact versions installed on every computer. Use `python -m pip show PACKAGE_NAME` to check an installed version.

| Component | Technology | Purpose in DocMind |
| --- | --- | --- |
| Language | Python; use 3.11 or 3.12 for setup | Backend, parsing, extraction, validation and storage |
| Backend framework | FastAPI `>=0.115,<1` | HTTP routes, uploads, JSON responses and generated API documentation |
| Web server | Uvicorn `>=0.30,<1` | Runs the FastAPI ASGI application locally |
| Upload handling | python-multipart `>=0.0.18,<1` | Reads uploaded files and the `use_ai` form field |
| Request models | Pydantic, installed through FastAPI | Validates the structure of manual-review JSON requests |
| Frontend | HTML5, CSS and vanilla JavaScript | Upload form, document selector, source preview, review form and exports |
| Browser API | Fetch, FormData, Blob and object URLs | Calls backend endpoints, submits uploads and displays preview images |
| PDF library | PyMuPDF `>=1.24,<2`, imported as `fitz` | Extracts selectable PDF text and renders pages |
| Excel export | openpyxl `>=3.1,<4` | Writes `.xlsx` workbooks with headers, filters and text-safe extracted values |
| Image library | Pillow `>=10,<13` | Opens images, corrects EXIF orientation, converts to grayscale and prepares previews |
| OCR wrapper | pytesseract `>=0.3.13,<1` | Calls the separately installed Tesseract executable |
| OCR engine | Tesseract with English language data | Reads text from scanned PDFs, PNG and JPEG images |
| Optional AI service | Groq Chat Completions API | Classifies extracted text and proposes structured fields |
| HTTP client | HTTPX `>=0.27,<1` | Makes the server-side request to Groq |
| Environment loader | python-dotenv `>=1,<2` | Loads configuration from `.env` |
| Database | SQLite through Python's built-in `sqlite3` | Stores documents, original bytes, results and audit events |
| Supporting Python libraries | `re`, `json`, `csv`, `hashlib`, `decimal`, `datetime`, `pathlib` | Label matching, serialization, export, duplicate hashes, monetary checks, dates and paths |

The frontend is served by FastAPI from `static/`. No frontend build step or Node.js installation is required. SQLite needs no separate database server. The project uses direct SQL queries rather than an ORM.

## How processing works

1. **Upload:** the browser queues selected files and sends each file with the AI checkbox value to `POST /api/documents`.
2. **Read:** PyMuPDF reads each PDF page. A page with fewer than 40 characters of selectable text is rendered at 180 DPI and passed to OCR. Image uploads go directly through OCR.
3. **Prepare text:** Pillow handles image orientation and grayscale conversion. Tesseract returns words and recognition scores; the engine groups words into lines.
4. **Classify and extract:** local mode counts category keywords and matches lines such as `Supplier: Northstar Demo Supplies`. Optional AI mode sends the extracted text and the six field schemas to Groq.
5. **Normalize:** Groq results are reduced to the eight allowed fields for the selected category. Missing or unsuitable values become empty strings; accepted values are limited to 1,000 characters per field.
6. **Validate and route:** the app checks source evidence, required fields, dates, invoice arithmetic, duplicates and review policy. It chooses `Auto-approved` or `Pending`.
7. **Save and review:** SQLite stores the original file, extracted text, fields, initial scores and routing event. A reviewer can compare the preview with pending fields and save corrections as `Verified`.
8. **Export:** CSV, Excel and JSON include `Auto-approved` and `Verified` records by default. An explicit all-scans scope also includes pending records.

The `source` value describes reading, such as `PDF text` or `OCR`. The `method` value describes extraction, such as `Local rules` or `Groq / MODEL_NAME`.

## Document categories and fields

Each category has exactly eight field labels, defined in `engine.py`.

| Category | Fields |
| --- | --- |
| Invoice | Supplier, Customer, Invoice number, Invoice date, Due date, Subtotal, Tax, Total amount |
| Contract | Party A, Party B, Contract number, Effective date, End date, Contract value, Jurisdiction, Subject |
| Legal notice | Sender, Recipient, Reference number, Notice date, Response deadline, Subject, Jurisdiction, Requested action |
| Identity proof | Name, Document type, Document number, Date of birth, Issue date, Expiry date, Issuing authority, Address |
| Application | Applicant, Application number, Application date, Purpose, Department, Email, Phone, Status |
| Other | Title, Name, Reference number, Date, Organisation, Subject, Amount, Notes |

Local extraction expects explicit field labels followed by `:` or `=` on separate lines. Arbitrary layouts may need AI extraction or manual correction. `Other` supplies the sixth category because it was not named in the assignment.

## Run on macOS

### First-time setup

Install Python 3.11 or 3.12 from [python.org](https://www.python.org/downloads/) and [Homebrew](https://brew.sh/) if needed. Open Terminal or the VS Code terminal, then run:

```bash
cd /Users/sourabhyadav/Downloads/DocMind
python3 --version
brew install tesseract
tesseract --version
tesseract --list-langs
```

The language list should include `eng`. If your project is in another location, change the `cd` path.

Create a virtual environment and install the Python packages:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

If the supplied `.venv` already works on this Mac, activate it and install requirements; you do not need to recreate it. Virtual environments are machine-specific and should be recreated after transferring the project to another computer.

Create `.env` only if it does not already exist. This preserves an existing API key:

```bash
if [ ! -f .env ]; then cp .env.example .env; fi
```

Start the application:

```bash
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Open [DocMind](http://127.0.0.1:8000). Keep the terminal running. Press **Ctrl+C** to stop.

`app:app` means “load the `app` object from `app.py`.” Uvicorn starts the server; running `python app.py` alone does not start it.

### Start it again later

```bash
cd /Users/sourabhyadav/Downloads/DocMind
source .venv/bin/activate
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

For development, append `--reload` to restart after Python source changes. Restart manually after editing `.env`.

## Run on Windows

Install Python 3.11 and Tesseract using the options linked in the [Tesseract installation guide](https://tesseract-ocr.github.io/tessdoc/Installation.html). Add the directory containing `tesseract.exe` to PATH and open a new terminal. Confirm `tesseract --version` and `tesseract --list-langs` work and include English (`eng`).

Open PowerShell in the extracted DocMind folder:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

If using Python 3.12, replace `py -3.11` with `py -3.12`. These commands use the environment's Python directly, so PowerShell activation is unnecessary. Open [DocMind](http://127.0.0.1:8000).

## Run on Linux

For Ubuntu or Debian, install the system dependencies:

```bash
sudo apt update
sudo apt install python3 python3-venv tesseract-ocr tesseract-ocr-eng
```

Use Python 3.11 or 3.12 for this setup. Open a terminal in the DocMind folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
if [ ! -f .env ]; then cp .env.example .env; fi
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Other distributions use different package managers. Open [DocMind](http://127.0.0.1:8000).

## Configuration and Groq

### Environment variables

Edit `.env` in the project root. The following example contains no real API key:

```dotenv
GROQ_API_KEY=
GROQ_MODEL=openai/gpt-oss-120b
DOCMIND_THRESHOLD=90
DOCMIND_AUDIT_RATE=5
```

| Variable | Default | Meaning |
| --- | --- | --- |
| `GROQ_API_KEY` | Empty | Enables the AI checkbox when a nonempty value is loaded; this check does not verify key validity |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Model name sent to Groq; use a JSON-capable model available to your account |
| `DOCMIND_THRESHOLD` | `90` | Minimum evidence score for automatic approval; values are clamped to 90–100 |
| `DOCMIND_AUDIT_RATE` | `5` | Hash-based audit sampling percentage; values are clamped to 0–100 |
| `DOCMIND_DB` | Project's `docmind.sqlite3` | Optional alternative database file path; its parent directory must already exist |

Invalid integer settings fall back to their defaults. Configuration is loaded when the backend imports `engine.py`; existing shell environment variables take precedence over `.env`. Restart the server after changes, then refresh the browser. New thresholds and audit rates affect new uploads; saved decisions are not recalculated.

### Enable AI extraction

1. Obtain a key from the [Groq console](https://console.groq.com/).
2. Set `GROQ_API_KEY=YOUR_KEY_HERE` in your local `.env`.
3. Check the [Groq model list](https://console.groq.com/docs/models) if the configured model is unavailable.
4. Restart Uvicorn and refresh the page.
5. Tick the AI checkbox before uploading a fictional sample.

Without a key, leave the checkbox off. PDF parsing, OCR, local extraction, review and exports run locally after dependencies have been installed.

### External API request

| Setting | Value used by the code |
| --- | --- |
| Endpoint | `POST https://api.groq.com/openai/v1/chat/completions` |
| Authentication | Server-side `Authorization: Bearer GROQ_API_KEY` |
| Content | System instructions, category schemas and extracted document text |
| Output format | `response_format: {"type":"json_object"}` |
| Temperature | `0` |
| Completion limit | `4096` tokens |
| HTTP timeout | `45` seconds |
| Expected output | JSON object with `category` and `fields` |

The original PDF/image bytes are not sent to Groq. The browser does not receive the API key. If the request fails or the response cannot be normalized, the engine uses local rules, records a warning and routes the result for review. The app makes a direct HTTPX request rather than using a Groq SDK.

## Use the application

1. Open the website and choose one or more PDF, PNG, JPG or JPEG files. Each file has its own 10 MB / 15-page limit.
2. Leave AI off for the local demonstration, or enable it after configuring Groq.
3. Click **Process documents**. Files are processed sequentially, with progress and a result for each file. One failure does not stop the remaining files; successful scans remain saved. The chosen AI setting applies to the entire batch. Retry only failed files to avoid duplicate scans.
4. Compare the original page preview with the extracted fields. For multi-page PDFs, use the preview's page buttons.
5. For **Needs review** records, correct the category or values, optionally add a note, tick the confirmation box and click **Verify and save**. Leave unavailable details blank.
6. Use the document selector to revisit uploads. Open **Processing details** for the method, source, initial scores and review history.
7. Use **Delete this scan** for the currently displayed result. Open **Manage previous scans** to select older results and **Delete selected**; **Select all scans** selects the full list. Confirm the deletion to remove originals, fields and review history. Deletion has no undo and affects the shared demo list. Delete up to 500 scans per action.
8. Download CSV, Excel (.xlsx) or JSON. Choose **Saved scans only** (default) or explicitly include **All scans, including needs review**. Status is included so pending results remain identifiable.

| Demo input | What it demonstrates |
| --- | --- |
| `samples/01_Office_Supplies_Invoice.pdf` | Northquay office invoice: PDF text, eight fields and possible automatic approval |
| The same invoice uploaded again | Duplicate review hold |
| `samples/02_Print_Supplies_Invoice.pdf` | Deliberately inconsistent total demonstrates arithmetic validation |
| `samples/03_Website_Service_Agreement.pdf` | Contract extraction and mandatory review |
| `samples/04_Workspace_Membership_Application.pdf` | Complete application |
| `samples/05_Workspace_Application_Incomplete.pdf` | Missing phone value causes review |
| `samples/06_Service_Payment_Notice.pdf` | Legal notice and mandatory review |
| `samples/07_Staff_Verification_Letter.pdf` | Fictional identity-verification document and mandatory review |
| `samples/08_Operations_Meeting_Minutes.pdf` | Other category and manual review |
| `samples/09_Office_Invoice_Scan.png` or `samples/10_Office_Invoice_Scan.pdf` | OCR versions of invoice 01; uploading after the original also triggers duplicate review |
| `samples/START_HERE.txt` | Suggested viva demonstration sequence |

With `DOCMIND_AUDIT_RATE=0`, a fully eligible new document avoids the sampling hold. With `100`, every otherwise eligible document is held for audit. Already uploaded files still trigger duplicate review.

### Sample images

These PNGs are rendered from the supplied fictional office PDFs and can also be uploaded directly to DocMind to demonstrate OCR. Each image is the first page of its PDF; use the PDF to process every page of a multi-page document.

| Office invoice | Service agreement | Membership application |
| --- | --- | --- |
| ![Northquay office invoice](samples/01_Office_Supplies_Invoice.png) | ![Website service agreement](samples/03_Website_Service_Agreement.png) | ![Workspace membership application](samples/04_Workspace_Membership_Application.png) |

Upload a PNG before its matching PDF when demonstrating OCR on a fresh database; matching invoice details can trigger a duplicate review hold.

## Backend API reference

The frontend and backend share one origin, normally `http://127.0.0.1:8000`.

| Method | Route | Input and behavior |
| --- | --- | --- |
| GET | `/` | Serves the HTML interface |
| GET | `/static/{path}` | Serves JavaScript and CSS files |
| GET | `/api/config` | Returns schemas, whether a key is present, threshold and audit rate; never returns the key |
| POST | `/api/documents` | Multipart upload: required `file`, optional `use_ai` boolean (default `false`); processes and saves a record |
| GET | `/api/documents` | Lists newest records first; optional `q`, `status` and `category` query parameters |
| GET | `/api/documents/{doc_id}/source` | Returns a PNG preview; optional `page` query parameter, starting at `1`; `X-Page-Count` reports page count |
| GET | `/api/documents/{doc_id}/audit` | Returns routing and human-review events in event order |
| PUT | `/api/documents/{doc_id}/verify` | JSON body: `category`, `fields` and optional `note`; changes a pending record to `Verified` |
| DELETE | `/api/documents/{doc_id}` | Deletes the original, extracted fields and audit events for one scan; missing ID returns 404 |
| POST | `/api/documents/delete` | JSON `{ "ids": [1, 2] }`; deletes 1–500 positive IDs in one transaction. Repeated IDs are deduplicated; any missing ID returns 404 without deleting other scans |
| GET | `/api/export/xlsx` | Downloads an Excel workbook, with the same scope and columns as CSV |
| GET | `/api/export/json` | Downloads approved/verified records as JSON |
| GET | `/api/export/csv` | Downloads approved/verified records as CSV |
| GET | `/docs` | Interactive Swagger API documentation |
| GET | `/redoc` | ReDoc API documentation |
| GET | `/openapi.json` | Generated OpenAPI schema |

All export routes accept `scope=approved` (default) or `scope=all`. CSV and Excel flatten the category fields into columns; JSON preserves nested fields and confidence. Bulk upload uses the existing single-file endpoint sequentially, so each result and failure is reported independently.

The list endpoint supports status values `Pending`, `Auto-approved` and `Verified`. Category/status filters are exact matches; `q` is a case-insensitive search across filename, category and serialized fields. Filtering is implemented in Python after loading records.

### Try the API from Terminal

With the server running, open a second terminal in the project folder:

```bash
curl http://127.0.0.1:8000/api/config
curl -X POST http://127.0.0.1:8000/api/documents \
  -F 'file=@samples/01_Office_Supplies_Invoice.pdf' \
  -F 'use_ai=false'
curl 'http://127.0.0.1:8000/api/documents?status=Pending'
curl -o docmind-approved.json http://127.0.0.1:8000/api/export/json
```

The upload command creates a real local demo record. To try review requests, open [Swagger docs](http://127.0.0.1:8000/docs), use an existing pending record ID, and supply its category's eight labels in `fields`. For example, the invoice request shape is:

```json
{
  "category": "Invoice",
  "fields": {
    "Supplier": "Example Supplier",
    "Customer": "Example Customer",
    "Invoice number": "DEMO-001",
    "Invoice date": "09 Dec 2026",
    "Due date": "23 Dec 2026",
    "Subtotal": "INR 1000",
    "Tax": "INR 180",
    "Total amount": "INR 1180"
  },
  "note": "Compared all values with the original fictional document."
}
```

Use values supported by the actual source when reviewing. The browser requires its review confirmation checkbox; the API accepts the review JSON without a separate confirmation flag. Manual verification normalizes fields but does not rerun the initial scoring or validation gates.

Common errors: `400` for invalid upload size/type, category or export format; `404` for missing records/pages; `409` when attempting to verify an already saved record; `422` for unreadable documents or invalid request structure.

## Scoring and review decisions

Scores are evidence heuristics from `confidence.py`, not calibrated probabilities or measured model accuracy.

| Check | Implemented behavior |
| --- | --- |
| Classification | 98 for agreement with a strong keyword match (at least three hits and more than rivals); 78 for weaker agreement with a named category; otherwise 55 |
| Field evidence | 98 for exact normalized agreement with a locally extracted label/value; 85 when only the value occurs in source text; 35 when unsupported; 0 when missing/unavailable |
| OCR cap | Caps all scores at the rounded lowest page-average OCR recognition score among OCR-processed pages |
| Validation issues | Cap affected field scores at 89 |
| Overall score | Minimum of classification and every field score |
| Invoice checks | Valid nonnegative amounts, subtotal + tax = total within 0.01, due-date order, repeated supplier/invoice number |
| Other date checks | Contract end after/on effective date, response deadline after/on notice date, identity expiry after/on issue date |
| Application check | Basic email format validation |
| Exact-file duplicates | SHA-256 digest comparison against earlier uploads, regardless of category |
| Mandatory review | Contract, Legal notice, Identity proof and Other |
| Audit selection | Deterministic hash-based sampling of otherwise eligible records |

Automatic approval requires the category and every field to meet the configured threshold, with no validation problems, fallback warnings, duplicate holds, mandatory-review policy or audit hold. Low-scoring cases are held for review; they are not automatically retried.

Accepted date formats are `09 Dec 2026`, `09 December 2026`, `2026-12-09`, `09/12/2026` and `09-12-2026`. Missing markers include empty text, `Not supplied`, `Not applicable`, `Unknown`, `N/A`, `None`, `Null` and `-`.

`Pending` is shown as **Needs review** in the UI. Human verification changes the status to `Verified`; the original scores remain visible and unchanged. Saved records are read-only through the supplied interface. A reviewer can explicitly accept missing values, so manual verification does not prove every field is complete.

## Database and project files

### SQLite storage

The default file is `docmind.sqlite3` in the project root. Tables are created when a database-backed route first runs.

| Table | Stored content |
| --- | --- |
| `documents` | ID, filename, category, eight fields as JSON text, raw extracted text, reading source, extraction method, warning, status, creation/verification timestamps, initial confidence JSON, original file BLOB and SHA-256 digest |
| `audit` | Event ID, document ID, event name, UTC timestamp and JSON details; manual reviews include before/after values and the review note |

The database preserves uploads between server restarts. JSON exports omit original bytes, raw text, warning and digest; they include document metadata, fields and confidence. CSV and Excel exports contain selected metadata plus the combined category field columns. CSV and Excel values beginning with spreadsheet formula characters receive an apostrophe prefix. Excel cells are explicitly text to preserve leading zeros and prevent formula execution. CSV includes a UTF-8 BOM for Excel compatibility. Excel removes control characters that XML cannot represent.

For a fresh demonstration without changing existing records, stop the server and add an unused path such as `DOCMIND_DB=docmind_fresh_demo.sqlite3` to `.env`, then restart. Remove that override and restart to return to the original database. Keep any database backups private because they contain uploaded documents.

### File responsibilities

| Path | Purpose |
| --- | --- |
| `app.py` | FastAPI routes, SQLite operations, duplicate checks, source previews, review and export |
| `engine.py` | Schemas, PDF/image reading, OCR, keyword/regex baseline, response normalization and Groq request |
| `confidence.py` | Settings, evidence scoring, field validation and automatic/manual routing |
| `static/index.html` | Main interface structure |
| `static/style.css` | Page styling and responsive layout |
| `static/app.js` | API calls, document selection, preview navigation, review forms and history |
| `requirements.txt` | Direct Python package requirements |
| `.env.example` | Configuration template with an empty API key |
| `.env` | Local settings and optional private API key |
| `.gitignore` | Excludes local configuration, environment, SQLite files and caches from Git |
| `samples/` | Ten numbered office documents, three additional PNG examples and demonstration notes |
| `docs/images/` | Architecture and processing-flow diagrams embedded in this README |
| `docs/Case_Study_140.docx` and `.pdf` | Written case study |
| `docs/DocMind_Presentation.pptx` | Presentation |
| `docs/architecture.md` | Architecture notes |
| `docs/dataset_analysis.csv` and `model_evaluation.csv` | Supporting academic tables; these are not read by the application |
| `docs/checklist.md` and `viva_notes.md` | Submission checklist and viva preparation |

The cleaned project does not include an automated test suite. The application uses its Python modules, static assets and runtime configuration; presentation/report files are supporting deliverables. The numbered office-document pack is the sample set used for the viva demonstration.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| `uvicorn` or another module is missing | Activate `.venv`, then run `python -m pip install -r requirements.txt`; start with `python -m uvicorn ...` |
| Tesseract is not found | Install the system executable, confirm it is on PATH, open a new terminal and run `tesseract --version` |
| English OCR data is missing | Check `tesseract --list-langs` for `eng`; install English trained data using your platform's Tesseract installation options |
| AI checkbox is disabled | Put a nonempty `GROQ_API_KEY` in the project `.env`, restart Uvicorn and refresh the browser |
| AI falls back to local rules | Check the key, account model access, quota and internet connection; inspect the saved warning under the result |
| Port 8000 is occupied | Use `--port 8001` and open `http://127.0.0.1:8001` |
| Browser shows connection refused | Keep the Uvicorn terminal running and use the same host/port as its startup command |
| PDF is rejected | Use an unencrypted PDF with at most 15 pages and at most 10 MB; image uploads must also fit the upload limit |
| OCR is slow or inaccurate | Use a clear, upright English scan; inspect extracted text and manually review uncertain fields |
| Fields are blank in local mode | Use explicit schema labels such as `Invoice number: DEMO-001`, or try optional AI extraction |
| A good invoice still needs review | Inspect duplicate, missing-field, OCR, arithmetic, threshold and audit reasons under Processing details |
| Export has no records | The default scope excludes pending documents; verify a record or choose All scans to include pending results |
| Database path fails | Use a writable file path whose parent directory already exists |

## Scope and limitations

- Supported inputs: PDF, PNG, JPG and JPEG; maximum 10 MB per file, 15 PDF pages, 40,000 extracted characters and 25 megapixels per image passed to OCR. OCR uses English, with a 35-second timeout per OCR invocation.
- A PDF page with enough selectable text skips OCR, so embedded image-only content on that page can be missed.
- Local keyword matching and label-based extraction are intentionally simple. Monetary and date checks cover the implemented schemas; they do not validate every possible real-world document format. No GST checksum validation is implemented.
- This implementation uses local rules or optional pretrained LLM inference. It does not train a classifier, implement embedding retrieval/RAG, run an autonomous agent or connect to an external document management system. CSV/Excel/JSON export demonstrates the handoff.
- No real case-study dataset or representative accuracy evaluation is supplied. Scores and sample demonstrations do not establish benchmark accuracy, large-scale throughput or production readiness.
- This is a local demonstration without authentication, roles, encrypted storage or tamper-proof audit logs. Use fictional documents and keep the server bound to `127.0.0.1`. Groq receives extracted text only when AI is selected. Do not share `.env` or a database containing private uploads.

## Viva explanation

> DocMind has a plain JavaScript frontend and a Python FastAPI backend. PyMuPDF reads text PDFs, and Tesseract handles scans through pytesseract. The text is classified and eight fields are extracted using local rules or an optional Groq model. Evidence checks and validation decide whether to save automatically or ask for human review. SQLite stores the document and review history, and approved results can be exported as CSV, Excel (.xlsx) or JSON.

| Likely question | Short answer |
| --- | --- |
| Why FastAPI? | It provides upload endpoints, typed request models and generated API documentation with a small amount of backend code. |
| Why SQLite? | The classroom app runs on one machine and needs persistent storage without configuring a database server. |
| What is OCR? | Optical character recognition converts pixels from a scan into text the program can process. |
| Is Groq doing OCR? | No. Local tools read the file first; Groq receives the extracted text for classification and field extraction. |
| Does the app require an API key? | Only for optional Groq extraction; local processing works without one. |
| How is confidence calculated? | With source-evidence rules, OCR caps and validation checks; the overall score is the lowest component score. |
| Why is a duplicate held? | The app checks both exact file hashes and matching invoice number/supplier pairs to avoid automatic duplicate release. |
| What happens if AI fails? | Local extraction continues, a warning is saved and the document requires human review. |
| Why manual review? | Missing, uncertain, inconsistent, duplicate, sensitive or audit-sampled records need a human decision. |
| Where is the data? | In the local SQLite file, including original upload bytes and audit events. |

## Official references

These references explain the underlying tools; the project behavior described above is based on the current source files.

- [FastAPI first steps and API documentation](https://fastapi.tiangolo.com/tutorial/first-steps/)
- [FastAPI: running an ASGI server manually](https://fastapi.tiangolo.com/deployment/manually/)
- [Tesseract installation](https://tesseract-ocr.github.io/tessdoc/Installation.html)
- [Homebrew Tesseract package](https://formulae.brew.sh/formula/tesseract)
- [PyMuPDF documentation](https://pymupdf.readthedocs.io/)
- [Groq API reference](https://console.groq.com/docs/api-reference)
- [Groq model list](https://console.groq.com/docs/models)

## Agent skill editions

Standalone packages for file-capable AI agents are in [docs/marketplace](docs/marketplace/README.md). [DocMind Core](skills/docmind-core/SKILL.md) is the free local single-document edition. [DocMind Pro](skills/docmind-pro/SKILL.md) adds a persistent batch/review/export workflow and optional buyer-configured Groq. These packages do not include credentials or access to the shared hosted demo.
