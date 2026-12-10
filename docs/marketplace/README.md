# DocMind marketplace packages

These are standalone agent editions of the DocMind document-processing workflow. The live website is unchanged.

| Edition | Listing price | Included workflow |
| --- | --- | --- |
| DocMind Core | Free | One document per invocation, local PDF/OCR, eight fields, evidence checks and JSON |
| DocMind Pro | $9 one-time | Batches, SQLite records, duplicate checks, confirmed review/deletion, CSV/Excel/JSON and optional buyer-configured Groq |

ZIP files contain only SKILL.md, a self-contained Python script and requirements.txt. No credentials, databases, original documents, virtual environments or private repository links are included. Scripts stay below Agensi's 20 KB guidance and work without importing other package files. Source is in ../../skills/.

Listing JSON files are publication copy. The Core example is an actual run on a fictional sample; no dataset accuracy claim is made. Agensi reviews submissions before they go live. Paid publication also requires the creator to connect a payout method.

Both skills passed the local format validator and functional checks covering extraction, partial batch success, duplicate holds, review history, export scopes, spreadsheet formula protection, no-overwrite behavior, confirmed atomic deletion and source-file preservation.
