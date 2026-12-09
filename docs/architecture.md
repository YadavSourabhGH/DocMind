# Document automation architecture (v2)

![DocMind system architecture](images/architecture.png)

![DocMind processing flow](images/processing-flow.png)

## Editable flow diagram

```mermaid
flowchart TD
 A[Upload PDF or image] --> B{Selectable text?}
 B -->|Yes| C[PDF text extraction]
 B -->|No| D[OCR and recognition quality]
 C --> E[Text]
 D --> E
 E --> F[Local rules or optional Groq]
 F --> G[Category and eight fields]
 G --> H[Source evidence and validation]
 H --> I{Every score >= threshold and no flags?}
 I -->|No| J[Exception review queue]
 I -->|Yes| K{Sampled for quality audit?}
 K -->|Yes| J
 K -->|No| L[Auto-approved]
 J --> M[Compare original pages and correct fields]
 M --> N[Human verified]
 L --> O[Released records in SQLite]
 N --> O
 O --> P[CSV or JSON export]
 P --> Q[Organisation DMS - proposed]
 H --> R[Audit history]
 M --> R
```

The threshold defaults to 90/100; all scores are uncalibrated heuristics. OCR quality caps scores; missing values, source mismatch, invalid dates, invoice arithmetic, possible duplicate invoices, exact duplicate uploads, processing fallback and sensitive/ambiguous categories prevent automatic release. An approximately 5% deterministic file-hash sample of otherwise eligible documents is held for audit before release. Initial routing and human corrections are recorded. Manual verification is an explicit human decision; it can accept missing values. Low scores are not automatically retried in this version. The original file is stored locally and displayed as a raster page preview.

The prototype ends at export. Production needs authenticated DMS API, acknowledgement, idempotency, error retries, access controls, encryption, retention, review revocation and calibrated thresholds. Scores should be validated on labelled data before any real auto-release.
