import tempfile
from fastapi.testclient import TestClient
from app.main import create_app
from app.settlement import simplify_debts


def _client() -> TestClient:
    f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    f.close()
    return TestClient(create_app(db_path=f.name))


def test_01_record_expense_creates_balanced_double_entry_ledger():
    c = _client()
    r = c.post("/api/v1/expenses", headers={"Idempotency-Key": "k1"}, json={"description": "Dinner", "payer": "Aarav", "participants": ["Aarav", "Meera", "Rohan"], "total_amount": 900})
    assert r.status_code == 200 and r.json()["entries_created"] == 4
    b = c.get("/api/v1/balances").json()
    assert b["zero_sum_check"] == 0.0
    assert b["balances"]["Aarav"] == 600.0


def test_02_idempotency_key_prevents_double_charging():
    c = _client()
    payload = {"description": "Hotel", "payer": "Aarav", "participants": ["Aarav", "Meera"], "total_amount": 400}
    r1 = c.post("/api/v1/expenses", headers={"Idempotency-Key": "dup-1"}, json=payload)
    r2 = c.post("/api/v1/expenses", headers={"Idempotency-Key": "dup-1"}, json=payload)
    assert r1.json()["replayed_from_idempotency_cache"] is False
    assert r2.json()["replayed_from_idempotency_cache"] is True
    assert c.get("/api/v1/balances").json()["balances"]["Aarav"] == 200.0


def test_03_missing_idempotency_header_rejected():
    c = _client()
    r = c.post("/api/v1/expenses", json={"description": "Cab", "payer": "A", "participants": ["A", "B"], "total_amount": 100})
    assert r.status_code == 422


def test_04_negative_amount_rejected():
    c = _client()
    r = c.post("/api/v1/expenses", headers={"Idempotency-Key": "neg"}, json={"description": "Bad", "payer": "A", "participants": ["A", "B"], "total_amount": -50})
    assert r.status_code == 422


def test_05_debt_simplification_minimizes_transfers():
    transfers = simplify_debts({"Aarav": 600.0, "Meera": -300.0, "Rohan": -300.0})
    assert len(transfers) == 2
    assert sum(t["amount"] for t in transfers) == 600.0


def test_06_odd_split_preserves_zero_sum_cent_accuracy():
    c = _client()
    c.post("/api/v1/expenses", headers={"Idempotency-Key": "odd"}, json={"description": "Coffee", "payer": "A", "participants": ["A", "B", "C"], "total_amount": 100})
    assert c.get("/api/v1/balances").json()["zero_sum_check"] == 0.0


def test_07_multi_expense_netting_cancels_circular_debts():
    c = _client()
    c.post("/api/v1/expenses", headers={"Idempotency-Key": "c1"}, json={"description": "T1", "payer": "A", "participants": ["A", "B"], "total_amount": 100})
    c.post("/api/v1/expenses", headers={"Idempotency-Key": "c2"}, json={"description": "T2", "payer": "B", "participants": ["A", "B"], "total_amount": 100})
    assert c.get("/api/v1/settlements").json()["minimum_transfers"] == []


def test_08_ledger_endpoint_returns_immutable_entries():
    c = _client()
    c.post("/api/v1/expenses", headers={"Idempotency-Key": "l1"}, json={"description": "Flight", "payer": "A", "participants": ["A", "B"], "total_amount": 200})
    entries = c.get("/api/v1/ledger").json()["entries"]
    assert len(entries) == 3


def test_09_empty_ledger_returns_zero_transfers():
    c = _client()
    assert c.get("/api/v1/settlements").json()["minimum_transfers"] == []


def test_10_ui_page_serves_cleanly():
    c = _client()
    res = c.get("/")
    assert res.status_code == 200 and "SplitLedger" in res.text
