from __future__ import annotations

from pathlib import Path
from typing import List
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from app.ledger import LedgerStore
from app.settlement import simplify_debts


class ExpenseRequest(BaseModel):
    description: str = Field(min_length=2, max_length=120)
    payer: str = Field(min_length=1, max_length=60)
    participants: List[str] = Field(min_length=1)
    total_amount: float = Field(gt=0)


def create_app(db_path: str | Path = "splitledger.db") -> FastAPI:
    app = FastAPI(title="SplitLedger — Double-Entry FinTech Settlement Engine", version="1.0.0")
    store = LedgerStore(db_path=db_path)

    @app.get("/", response_class=HTMLResponse)
    def ui() -> str:
        return UI_HTML

    @app.post("/api/v1/expenses")
    def add_expense(req: ExpenseRequest, idempotency_key: str = Header(..., alias="Idempotency-Key")):
        try:
            result, replayed = store.record_expense(
                idempotency_key=idempotency_key,
                description=req.description,
                payer=req.payer,
                participants=req.participants,
                total_amount=req.total_amount,
            )
            return {"replayed_from_idempotency_cache": replayed, **result}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/v1/balances")
    def get_balances():
        balances = store.get_balances()
        return {"balances": balances, "zero_sum_check": round(sum(balances.values()), 2)}

    @app.get("/api/v1/settlements")
    def get_settlements():
        balances = store.get_balances()
        return {"balances": balances, "minimum_transfers": simplify_debts(balances)}

    @app.get("/api/v1/ledger")
    def get_ledger():
        return {"entries": store.list_entries()}

    return app


UI_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>SplitLedger — Double-Entry FinTech Settlement Engine</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 0; background: #f8fafc; color: #0f172a; padding: 28px; }
    .wrap { max-width: 1020px; margin: 0 auto; }
    .card { background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 18px; margin-bottom: 18px; }
    input { padding: 8px; border: 1px solid #cbd5e1; border-radius: 6px; margin-right: 8px; }
    button { background: #0f766e; color: #fff; border: none; padding: 9px 14px; border-radius: 6px; cursor: pointer; font-weight: 600; }
    .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
    table { width: 100%; border-collapse: collapse; font-size: 13px; }
    th, td { padding: 8px 10px; border-bottom: 1px solid #f1f5f9; text-align: left; }
    th { background: #f1f5f9; }
  </style>
</head>
<body>
  <div class="wrap">
    <h1>SplitLedger — Double-Entry FinTech Settlement Engine</h1>
    <p style="color:#475569;">ACID double-entry accounting • Idempotency-Key retry protection • Min-Heap debt simplification</p>
    <div class="card">
      <h3>Record Expense (Try submitting twice with the same Idempotency Key!)</h3>
      <input id="desc" value="Team Dinner" placeholder="Description" />
      <input id="payer" value="Aarav" placeholder="Payer" style="width:90px;" />
      <input id="parts" value="Aarav,Meera,Rohan" placeholder="Participants (comma)" />
      <input id="amt" type="number" value="900" style="width:90px;" />
      <input id="idem" value="tx-key-001" placeholder="Idempotency-Key" style="width:120px;" />
      <button onclick="submitExpense()">Submit Expense</button>
      <div id="msg" style="margin-top:10px;font-size:13px;color:#0f766e;"></div>
    </div>
    <div class="grid">
      <div class="card"><h3>Minimum Settlement Transfers (DSA Min-Heap)</h3><div id="settlements"></div></div>
      <div class="card"><h3>Immutable Double-Entry Ledger</h3><table><thead><tr><th>Tx</th><th>Account</th><th>Type</th><th>Amount</th></tr></thead><tbody id="ledger"></tbody></table></div>
    </div>
  </div>
  <script>
    async function refresh() {
      const s = await fetch('/api/v1/settlements').then(r => r.json());
      document.getElementById('settlements').innerHTML = s.minimum_transfers.length
        ? s.minimum_transfers.map(t => `<p><strong>${t.from}</strong> pays <strong>${t.to}</strong>: <strong>$${t.amount}</strong></p>`).join('')
        : '<p style="color:#64748b;">All settled ($0 balance).</p>';
      const l = await fetch('/api/v1/ledger').then(r => r.json());
      document.getElementById('ledger').innerHTML = l.entries.map(e => `<tr><td>#${e.transaction_id}</td><td>${e.account}</td><td>${e.entry_type}</td><td>$${e.amount}</td></tr>`).join('');
    }
    async function submitExpense() {
      const res = await fetch('/api/v1/expenses', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Idempotency-Key': document.getElementById('idem').value },
        body: JSON.stringify({
          description: document.getElementById('desc').value,
          payer: document.getElementById('payer').value,
          participants: document.getElementById('parts').value.split(','),
          total_amount: Number(document.getElementById('amt').value)
        })
      }).then(r => r.json());
      document.getElementById('msg').textContent = res.replayed_from_idempotency_cache
        ? 'Duplicate retry blocked! Replayed original receipt from Idempotency Cache (no double-charge).'
        : `Recorded Tx #${res.transaction_id} with ${res.entries_created} double-entry ledger rows.`;
      refresh();
    }
    refresh();
  </script>
</body>
</html>"""

app = create_app()
