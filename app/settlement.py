from __future__ import annotations

import heapq
from typing import Dict, List


def simplify_debts(net_balances: Dict[str, float]) -> List[Dict[str, object]]:
    """
    Greedy Min-Heap debt-simplification algorithm (O(N log N)):
    Positive balance = owed money (creditor); Negative balance = owes money (debtor).
    Returns the minimum set of transfers needed to settle all group balances.
    """
    creditors = []  # max-heap via negative amounts
    debtors = []    # max-heap via negative abs amounts

    for person, bal in net_balances.items():
        rounded = round(bal, 2)
        if rounded > 0.01:
            heapq.heappush(creditors, (-rounded, person))
        elif rounded < -0.01:
            heapq.heappush(debtors, (rounded, person))

    transfers: List[Dict[str, object]] = []
    while creditors and debtors:
        cred_neg, creditor = heapq.heappop(creditors)
        debt_neg, debtor = heapq.heappop(debtors)
        cred_amt = -cred_neg
        debt_amt = -debt_neg

        settled = round(min(cred_amt, debt_amt), 2)
        transfers.append({"from": debtor, "to": creditor, "amount": settled})

        rem_cred = round(cred_amt - settled, 2)
        rem_debt = round(debt_amt - settled, 2)
        if rem_cred > 0.01:
            heapq.heappush(creditors, (-rem_cred, creditor))
        if rem_debt > 0.01:
            heapq.heappush(debtors, (-rem_debt, debtor))

    return transfers
