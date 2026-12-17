from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from config import settings
from data import SEED_CUSTOMERS


@contextmanager
def get_conn(db_path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    path = db_path or settings.db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: Optional[Path] = None) -> None:
    with get_conn(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS customers (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                contact_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                email TEXT NOT NULL,
                city TEXT NOT NULL,
                credit_limit REAL NOT NULL DEFAULT 200000,
                segment TEXT NOT NULL DEFAULT 'Wholesale'
            );

            CREATE TABLE IF NOT EXISTS invoices (
                invoice_no TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                amount REAL NOT NULL,
                paid_amount REAL NOT NULL DEFAULT 0,
                due_date TEXT NOT NULL,
                days_overdue INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'overdue',
                notes TEXT NOT NULL DEFAULT '',
                FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS interactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id TEXT NOT NULL,
                date TEXT NOT NULL,
                channel TEXT NOT NULL,
                outcome TEXT NOT NULL,
                tone TEXT NOT NULL DEFAULT 'neutral',
                summary TEXT NOT NULL,
                retained_in_hindsight INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE
            );
            """
        )


def is_db_empty(db_path: Optional[Path] = None) -> bool:
    init_db(db_path)
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM customers").fetchone()
        return int(row["cnt"]) == 0


def reset_and_seed_db(
    customers: Optional[List[Dict[str, Any]]] = None,
    db_path: Optional[Path] = None,
) -> int:
    init_db(db_path)
    dataset = customers if customers is not None else SEED_CUSTOMERS
    now_iso = datetime.now().isoformat(timespec="seconds")

    with get_conn(db_path) as conn:
        conn.execute("DELETE FROM interactions")
        conn.execute("DELETE FROM invoices")
        conn.execute("DELETE FROM customers")

        for cust in dataset:
            conn.execute(
                """
                INSERT INTO customers (id, name, contact_name, phone, email, city, credit_limit, segment)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cust["id"],
                    cust["name"],
                    cust["contact_name"],
                    cust["phone"],
                    cust["email"],
                    cust["city"],
                    cust.get("credit_limit", 200000),
                    cust.get("segment", "Wholesale"),
                ),
            )
            for inv in cust.get("invoices", []):
                conn.execute(
                    """
                    INSERT INTO invoices (invoice_no, customer_id, amount, paid_amount, due_date, days_overdue, status, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        inv["invoice_no"],
                        cust["id"],
                        inv["amount"],
                        inv.get("paid_amount", 0),
                        inv["due_date"],
                        inv.get("days_overdue", 0),
                        inv.get("status", "overdue"),
                        inv.get("notes", ""),
                    ),
                )
            for inter in cust.get("interactions", []):
                conn.execute(
                    """
                    INSERT INTO interactions (customer_id, date, channel, outcome, tone, summary, retained_in_hindsight, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 0, ?)
                    """,
                    (
                        cust["id"],
                        inter["date"],
                        inter["channel"],
                        inter["outcome"],
                        inter.get("tone", "neutral"),
                        inter["summary"],
                        now_iso,
                    ),
                )
    return len(dataset)


def _compute_priority_score(
    overdue_amount: float,
    max_days_overdue: int,
    has_dispute: bool,
    has_no_reply: bool,
) -> float:
    if overdue_amount <= 0:
        return 0.0
    # Weighted urgency: ₹1L overdue = 100 pts, each overdue day = 3.5 pts, risk modifiers
    score = (overdue_amount / 1000.0) + (max_days_overdue * 3.5)
    if has_dispute:
        score += 25.0
    if has_no_reply:
        score += 15.0
    return round(score, 1)


def _priority_badge(score: float, overdue_amount: float) -> str:
    if overdue_amount <= 0:
        return "settled"
    if score >= 260:
        return "critical"
    if score >= 150:
        return "high"
    return "medium"


def list_customers_ranked(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    init_db(db_path)
    with get_conn(db_path) as conn:
        cust_rows = conn.execute("SELECT * FROM customers").fetchall()
        inv_rows = conn.execute("SELECT * FROM invoices ORDER BY days_overdue DESC").fetchall()
        int_rows = conn.execute(
            "SELECT * FROM interactions ORDER BY date DESC, id DESC"
        ).fetchall()

    invoices_by_cust: Dict[str, List[Dict[str, Any]]] = {}
    for row in inv_rows:
        d = dict(row)
        d["outstanding"] = max(0.0, float(d["amount"]) - float(d["paid_amount"]))
        invoices_by_cust.setdefault(d["customer_id"], []).append(d)

    interactions_by_cust: Dict[str, List[Dict[str, Any]]] = {}
    for row in int_rows:
        d = dict(row)
        interactions_by_cust.setdefault(d["customer_id"], []).append(d)

    result: List[Dict[str, Any]] = []
    for crow in cust_rows:
        c = dict(crow)
        invs = invoices_by_cust.get(c["id"], [])
        inters = interactions_by_cust.get(c["id"], [])

        overdue_invs = [i for i in invs if i["status"] != "paid" and i["outstanding"] > 0]
        overdue_amount = sum(i["outstanding"] for i in overdue_invs)
        max_days_overdue = max((int(i["days_overdue"]) for i in overdue_invs), default=0)
        total_paid = sum(float(i["paid_amount"]) for i in invs)

        recent_outcomes = {i["outcome"] for i in inters[:3]}
        has_dispute = "dispute" in recent_outcomes or any(
            "gst" in i["summary"].lower() or "disput" in i["summary"].lower() or "wrong" in i["summary"].lower()
            for i in inters[:3]
        )
        has_no_reply = "no_reply" in recent_outcomes

        score = _compute_priority_score(overdue_amount, max_days_overdue, has_dispute, has_no_reply)
        c["overdue_amount"] = overdue_amount
        c["total_paid"] = total_paid
        c["max_days_overdue"] = max_days_overdue
        c["overdue_invoice_count"] = len(overdue_invs)
        c["interaction_count"] = len(inters)
        c["last_interaction"] = inters[0] if inters else None
        c["has_active_dispute"] = has_dispute
        c["priority_score"] = score
        c["priority_level"] = _priority_badge(score, overdue_amount)
        c["invoices"] = invs
        result.append(c)

    result.sort(key=lambda x: (-x["priority_score"], -x["overdue_amount"], x["name"]))
    for idx, item in enumerate(result, start=1):
        item["chase_rank"] = idx if item["overdue_amount"] > 0 else None
    return result


def get_customer_detail(customer_id: str, db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    ranked = list_customers_ranked(db_path)
    target = next((c for c in ranked if c["id"] == customer_id), None)
    if not target:
        return None
    with get_conn(db_path) as conn:
        inters = conn.execute(
            "SELECT * FROM interactions WHERE customer_id = ? ORDER BY date DESC, id DESC",
            (customer_id,),
        ).fetchall()
    target["interactions"] = [dict(r) for r in inters]
    return target


def get_dashboard_summary(db_path: Optional[Path] = None) -> Dict[str, Any]:
    customers = list_customers_ranked(db_path)
    total_overdue = sum(c["overdue_amount"] for c in customers)
    total_collected = sum(c["total_paid"] for c in customers)
    overdue_accounts = [c for c in customers if c["overdue_amount"] > 0]
    disputed_accounts = [c for c in overdue_accounts if c["has_active_dispute"]]
    total_memories = sum(c["interaction_count"] for c in customers)
    return {
        "total_overdue": total_overdue,
        "total_collected": total_collected,
        "overdue_accounts_count": len(overdue_accounts),
        "total_accounts_count": len(customers),
        "disputed_accounts_count": len(disputed_accounts),
        "total_memories_count": total_memories,
    }


def add_interaction(
    customer_id: str,
    date: str,
    channel: str,
    outcome: str,
    tone: str,
    summary: str,
    retained_in_hindsight: bool = False,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    now_iso = datetime.now().isoformat(timespec="seconds")
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO interactions (customer_id, date, channel, outcome, tone, summary, retained_in_hindsight, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                customer_id,
                date,
                channel,
                outcome,
                tone,
                summary.strip(),
                1 if retained_in_hindsight else 0,
                now_iso,
            ),
        )
        row = conn.execute("SELECT * FROM interactions WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)


def mark_interaction_retained(interaction_id: int, db_path: Optional[Path] = None) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            "UPDATE interactions SET retained_in_hindsight = 1 WHERE id = ?",
            (interaction_id,),
        )


def mark_invoice_paid(
    invoice_no: str,
    payment_amount: Optional[float] = None,
    db_path: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    with get_conn(db_path) as conn:
        inv = conn.execute("SELECT * FROM invoices WHERE invoice_no = ?", (invoice_no,)).fetchone()
        if not inv:
            return None
        inv_dict = dict(inv)
        total = float(inv_dict["amount"])
        already_paid = float(inv_dict["paid_amount"])
        if payment_amount is None:
            new_paid = total
        else:
            new_paid = min(total, max(0.0, already_paid + float(payment_amount)))
        new_status = "paid" if new_paid >= total else "overdue"
        new_days = 0 if new_status == "paid" else int(inv_dict["days_overdue"])
        conn.execute(
            """
            UPDATE invoices
            SET paid_amount = ?, status = ?, days_overdue = ?
            WHERE invoice_no = ?
            """,
            (new_paid, new_status, new_days, invoice_no),
        )
        updated = conn.execute("SELECT * FROM invoices WHERE invoice_no = ?", (invoice_no,)).fetchone()
        res = dict(updated)
        res["outstanding"] = max(0.0, float(res["amount"]) - float(res["paid_amount"]))
        return res


def create_customer_with_invoice(
    name: str,
    contact_name: str,
    phone: str,
    email: str,
    city: str,
    segment: str,
    invoice_no: str,
    amount: float,
    due_date: str,
    days_overdue: int,
    notes: str = "",
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in name).strip("-")
    while "--" in slug:
        slug = slug.replace("--", "-")
    cust_id = slug or f"customer-{int(datetime.now().timestamp())}"

    with get_conn(db_path) as conn:
        existing = conn.execute("SELECT id FROM customers WHERE id = ?", (cust_id,)).fetchone()
        if existing:
            cust_id = f"{cust_id}-{int(datetime.now().timestamp()) % 10000}"

        conn.execute(
            """
            INSERT INTO customers (id, name, contact_name, phone, email, city, credit_limit, segment)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (cust_id, name.strip(), contact_name.strip(), phone.strip(), email.strip(), city.strip(), max(amount * 1.5, 200000), segment.strip() or "Wholesale"),
        )
        conn.execute(
            """
            INSERT INTO invoices (invoice_no, customer_id, amount, paid_amount, due_date, days_overdue, status, notes)
            VALUES (?, ?, ?, 0, ?, ?, ?, ?)
            """,
            (
                invoice_no.strip().upper(),
                cust_id,
                float(amount),
                due_date,
                max(0, int(days_overdue)),
                "overdue" if int(days_overdue) > 0 else "pending",
                notes.strip(),
            ),
        )
    detail = get_customer_detail(cust_id, db_path)
    assert detail is not None
    return detail
