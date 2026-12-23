from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional, Tuple


class LedgerStore:
    """ACID double-entry accounting ledger with Idempotency-Key deduplication."""

    def __init__(self, db_path: str | Path = "splitledger.db"):
        self.db_path = str(db_path)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    idempotency_key TEXT UNIQUE NOT NULL,
                    description TEXT NOT NULL,
                    payer TEXT NOT NULL,
                    total_amount REAL NOT NULL CHECK (total_amount > 0),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS ledger_entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    transaction_id INTEGER NOT NULL REFERENCES transactions(id),
                    account TEXT NOT NULL,
                    entry_type TEXT NOT NULL CHECK (entry_type IN ('DEBIT', 'CREDIT')),
                    amount REAL NOT NULL CHECK (amount > 0)
                );
                CREATE TABLE IF NOT EXISTS idempotency_cache (
                    idempotency_key TEXT PRIMARY KEY,
                    response_json TEXT NOT NULL
                );
            """)

    def record_expense(
        self,
        idempotency_key: str,
        description: str,
        payer: str,
        participants: List[str],
        total_amount: float,
    ) -> Tuple[Dict[str, object], bool]:
        if total_amount <= 0:
            raise ValueError("total_amount must be > 0")
        unique_participants = list(dict.fromkeys([p.strip() for p in participants if p.strip()]))
        if not unique_participants:
            raise ValueError("At least one participant is required")

        with self._connect() as conn:
            cached = conn.execute(
                "SELECT response_json FROM idempotency_cache WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if cached:
                return json.loads(cached["response_json"]), True

            cur = conn.execute(
                "INSERT INTO transactions (idempotency_key, description, payer, total_amount) VALUES (?, ?, ?, ?)",
                (idempotency_key, description.strip(), payer.strip(), round(total_amount, 2)),
            )
            tx_id = cur.lastrowid

            # Double-entry: Payer gets CREDIT for total_amount; each participant gets DEBIT for equal share
            share = round(total_amount / len(unique_participants), 2)
            entries = [(tx_id, payer.strip(), "CREDIT", round(total_amount, 2))]
            running = 0.0
            for idx, person in enumerate(unique_participants):
                amt = round(total_amount - running, 2) if idx == len(unique_participants) - 1 else share
                running = round(running + amt, 2)
                entries.append((tx_id, person, "DEBIT", amt))

            conn.executemany(
                "INSERT INTO ledger_entries (transaction_id, account, entry_type, amount) VALUES (?, ?, ?, ?)",
                entries,
            )

            result = {
                "transaction_id": tx_id,
                "idempotency_key": idempotency_key,
                "description": description.strip(),
                "payer": payer.strip(),
                "total_amount": round(total_amount, 2),
                "participants": unique_participants,
                "entries_created": len(entries),
            }
            conn.execute(
                "INSERT INTO idempotency_cache (idempotency_key, response_json) VALUES (?, ?)",
                (idempotency_key, json.dumps(result)),
            )
            return result, False

    def get_balances(self) -> Dict[str, float]:
        with self._connect() as conn:
            rows = conn.execute("""
                SELECT
                    account,
                    ROUND(SUM(CASE WHEN entry_type = 'CREDIT' THEN amount ELSE -amount END), 2) AS net_balance
                FROM ledger_entries
                GROUP BY account
                ORDER BY net_balance DESC
            """).fetchall()
            return {r["account"]: float(r["net_balance"]) for r in rows}

    def list_entries(self) -> List[Dict[str, object]]:
        with self._connect() as conn:
            rows = conn.execute("""
                SELECT e.id, e.transaction_id, t.description, e.account, e.entry_type, e.amount
                FROM ledger_entries e
                JOIN transactions t ON t.id = e.transaction_id
                ORDER BY e.id DESC
                LIMIT 100
            """).fetchall()
            return [dict(r) for r in rows]
