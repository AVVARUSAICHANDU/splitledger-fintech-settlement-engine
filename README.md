# SplitLedger — Double-Entry FinTech Settlement Engine

ACID **Double-Entry Accounting Ledger** with **`Idempotency-Key` duplicate-retry protection** and an **O(N log N) Min-Heap Debt-Simplification Algorithm**.

## Quick Start
```bash
pip install -r requirements.txt
pytest -v
uvicorn app.main:app --reload --port 8000
```
Open **`http://127.0.0.1:8000`** in Chrome to test idempotent retries and live debt simplification!
