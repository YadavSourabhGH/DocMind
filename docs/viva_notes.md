# Viva preparation

1. What is DocMind? It classifies documents, extracts eight fields and automatically releases eligible records; uncertain cases are held for human review.
2. Why OCR? Scans contain pixels; OCR recognizes letters and digits. A text PDF can be read directly.
3. Classification vs NER? Classification gives a whole document one label. NER locates entities such as people, dates and amounts in text. Field extraction maps them to a schema.
4. Why transformers? Attention models contextual relationships. The assignment reports 94% classification and 91% extraction accuracy; these are not our test results.
5. How is confidence calculated? Exact label/value evidence scores 98; source-only match 85; unsupported 35; missing 0. Strong category match scores 98. OCR caps scores; validation failures cap affected fields at 89. These are heuristics, not probabilities.
6. Why minimum instead of average? One weak field could be hidden by seven strong ones. The minimum ensures every field and category must meet the threshold.
7. What if a document gets 98 but invoice totals are wrong? Arithmetic validation blocks auto-release. Duplicate and other flags do too.
8. Why audit samples? A small fraction of otherwise eligible files are held before release to catch systematic errors. The default is 5% by file hash, not a guaranteed exact proportion.
9. Which documents always require review? Contracts, legal notices, identity proofs and Other under the classroom policy. Missing or inconsistent fields also trigger review.
10. What if Groq fails? Local rules extract what they can; the fallback warning forces review. No automatic retry is implemented.
11. Why SQLite? Easy local storage of original files, text, fields and decisions. Production requires secure, scalable storage.
12. Where is RAG? Not required for the given tasks. Retrieval would be useful for question answering across documents.
13. Dataset split? 65% PDF, 35% scanned, 800,000 possible field slots.
14. How is the DMS connected? Released records export as CSV/JSON. A real API connector needs authentication, acknowledgement and idempotency.
15. Is 90 a proven probability? No. It is a configurable routing cutoff. Calibrate against a labelled test set before production, especially for false approvals.
16. What is automation rate? Local auto-approved uploads / all uploaded records. The provided 100,000-document benchmark does not give this rate.

Demo: use a clean invoice, duplicate it, review the flagged duplicate against the original, verify and export. Upload a scan and show OCR. Explain why a contract is always reviewed. Review `confidence.py`, `engine.py` and `app.py` before the viva.
