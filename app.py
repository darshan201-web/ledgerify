from __future__ import annotations

import csv
import io
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import AsyncIterator, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import db
import memory_agent
import seed
from config import ENV_PATH, settings

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    if db.is_db_empty():
        db.reset_and_seed_db()
    yield


app = FastAPI(
    title="LEDGERIFY — Payment Collections Agent",
    description="B2B Payment Collections Agent powered by Hindsight Memory & Groq",
    version="1.0.0",
    lifespan=lifespan,
)


class DraftRequest(BaseModel):
    use_memory: bool = True
    extra_instruction: str = ""


class InteractionCreate(BaseModel):
    date: str = Field(default_factory=lambda: date.today().isoformat())
    channel: str = "Phone Call"
    outcome: str = "dispute"
    tone: str = "neutral"
    summary: str = Field(..., min_length=3)


class PaymentRequest(BaseModel):
    payment_amount: Optional[float] = None
    note: str = ""


class CustomerCreate(BaseModel):
    name: str = Field(..., min_length=2)
    contact_name: str = Field(..., min_length=2)
    phone: str = "+91 98000 00000"
    email: str = "accounts@customer.example"
    city: str = "Hyderabad"
    segment: str = "Wholesale Distributor"
    invoice_no: str = Field(..., min_length=2)
    amount: float = Field(..., gt=0)
    due_date: str = Field(default_factory=lambda: date.today().isoformat())
    days_overdue: int = Field(default=15, ge=0)
    notes: str = ""


class KeysUpdate(BaseModel):
    hindsight_api_key: Optional[str] = None
    hindsight_url: Optional[str] = None
    groq_api_key: Optional[str] = None


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/health")
def get_health() -> dict:
    return {
        "status": "ok",
        "hindsight_connected": settings.has_hindsight,
        "groq_connected": settings.has_groq,
        "mode": "live" if (settings.has_hindsight and settings.has_groq) else "hybrid_demo",
        "hindsight_url": settings.hindsight_url,
        "groq_primary_model": settings.groq_primary_model,
        "groq_fallback_model": settings.groq_fallback_model,
    }


@app.get("/api/dashboard")
def get_dashboard() -> dict:
    return {
        "summary": db.get_dashboard_summary(),
        "customers": db.list_customers_ranked(),
    }


@app.get("/api/customers/{customer_id}")
def get_customer(customer_id: str) -> dict:
    customer = db.get_customer_detail(customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer


@app.post("/api/customers")
def create_customer(payload: CustomerCreate) -> dict:
    customer = db.create_customer_with_invoice(
        name=payload.name,
        contact_name=payload.contact_name,
        phone=payload.phone,
        email=payload.email,
        city=payload.city,
        segment=payload.segment,
        invoice_no=payload.invoice_no,
        amount=payload.amount,
        due_date=payload.due_date,
        days_overdue=payload.days_overdue,
        notes=payload.notes,
    )
    return {
        "customer": customer,
        "summary": db.get_dashboard_summary(),
        "customers": db.list_customers_ranked(),
    }


@app.post("/api/customers/{customer_id}/draft")
def generate_draft(customer_id: str, payload: DraftRequest) -> dict:
    customer = db.get_customer_detail(customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    result = memory_agent.draft_followup(
        customer=customer,
        use_memory=payload.use_memory,
        extra_instruction=payload.extra_instruction,
    )
    return result


@app.post("/api/customers/{customer_id}/interactions")
def log_interaction(customer_id: str, payload: InteractionCreate) -> dict:
    customer = db.get_customer_detail(customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    interaction = db.add_interaction(
        customer_id=customer_id,
        date=payload.date,
        channel=payload.channel,
        outcome=payload.outcome,
        tone=payload.tone,
        summary=payload.summary,
        retained_in_hindsight=False,
    )

    memory_text = (
        f"[{payload.date}] Customer: {customer['name']} ({customer['contact_name']}). "
        f"Channel: {payload.channel}. Tone: {payload.tone}. Outcome: {payload.outcome}. "
        f"Note: {payload.summary}"
    )
    retain_res = memory_agent.retain_customer_memory(
        customer_id=customer_id,
        content=memory_text,
        context="collections_interaction",
        tags=[payload.outcome, payload.channel.lower().replace(" ", "_")],
    )
    if retain_res.get("stored_in_hindsight"):
        db.mark_interaction_retained(interaction["id"])
        interaction["retained_in_hindsight"] = 1

    return {
        "interaction": interaction,
        "retain": retain_res,
        "customer": db.get_customer_detail(customer_id),
        "summary": db.get_dashboard_summary(),
        "customers": db.list_customers_ranked(),
    }


@app.post("/api/customers/{customer_id}/reflect")
def reflect_customer(customer_id: str) -> dict:
    customer = db.get_customer_detail(customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    return memory_agent.reflect_on_customer(customer)


@app.post("/api/invoices/{invoice_no}/pay")
def pay_invoice(invoice_no: str, payload: PaymentRequest) -> dict:
    updated = db.mark_invoice_paid(invoice_no, payment_amount=payload.payment_amount)
    if not updated:
        raise HTTPException(status_code=404, detail="Invoice not found")

    customer_id = updated["customer_id"]
    customer = db.get_customer_detail(customer_id)
    is_full = updated["status"] == "paid"
    paid_amt = payload.payment_amount if payload.payment_amount is not None else updated["amount"]
    note_text = payload.note.strip() or (
        f"Recorded full settlement for {invoice_no} (₹{int(updated['amount']):,})."
        if is_full
        else f"Recorded partial payment of ₹{int(paid_amt):,} towards {invoice_no}."
    )
    interaction = db.add_interaction(
        customer_id=customer_id,
        date=date.today().isoformat(),
        channel="Payment Ledger",
        outcome="paid" if is_full else "partial_paid",
        tone="friendly",
        summary=note_text,
        retained_in_hindsight=False,
    )

    if customer:
        retain_res = memory_agent.retain_customer_memory(
            customer_id=customer_id,
            content=f"[{date.today().isoformat()}] {customer['name']}: {note_text}",
            context="payment_recorded",
            tags=["payment", "paid" if is_full else "partial_paid"],
        )
        if retain_res.get("stored_in_hindsight"):
            db.mark_interaction_retained(interaction["id"])

    return {
        "invoice": updated,
        "customer": db.get_customer_detail(customer_id),
        "summary": db.get_dashboard_summary(),
        "customers": db.list_customers_ranked(),
    }


@app.get("/api/export/csv")
def export_ledger_csv() -> StreamingResponse:
    customers = db.list_customers_ranked()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Chase Rank",
            "Customer",
            "Contact",
            "Phone",
            "Email",
            "City",
            "Invoice No",
            "Invoice Amount (INR)",
            "Paid Amount (INR)",
            "Outstanding (INR)",
            "Due Date",
            "Days Overdue",
            "Status",
            "Priority Level",
            "Active Dispute",
        ]
    )
    for cust in customers:
        for inv in cust.get("invoices", []):
            writer.writerow(
                [
                    cust["chase_rank"] or "Settled",
                    cust["name"],
                    cust["contact_name"],
                    cust["phone"],
                    cust["email"],
                    cust["city"],
                    inv["invoice_no"],
                    int(round(inv["amount"])),
                    int(round(inv["paid_amount"])),
                    int(round(inv["outstanding"])),
                    inv["due_date"],
                    inv["days_overdue"],
                    inv["status"],
                    cust["priority_level"],
                    "Yes" if cust["has_active_dispute"] else "No",
                ]
            )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="collections_chase_ledger.csv"'},
    )


@app.post("/api/demo/reset")
def reset_demo() -> dict:
    res = seed.seed_all(sync_hindsight=True)
    return {
        "reset": res,
        "summary": db.get_dashboard_summary(),
        "customers": db.list_customers_ranked(),
    }


@app.post("/api/settings/keys")
def update_keys(payload: KeysUpdate) -> dict:
    existing_lines: dict = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            k, v = stripped.split("=", 1)
            existing_lines[k.strip()] = v.strip()

    if payload.hindsight_api_key is not None and payload.hindsight_api_key.strip():
        existing_lines["HINDSIGHT_API_KEY"] = payload.hindsight_api_key.strip()
    if payload.hindsight_url is not None and payload.hindsight_url.strip():
        existing_lines["HINDSIGHT_URL"] = payload.hindsight_url.strip()
    if payload.groq_api_key is not None and payload.groq_api_key.strip():
        existing_lines["GROQ_API_KEY"] = payload.groq_api_key.strip()

    existing_lines.setdefault("HINDSIGHT_URL", settings.hindsight_url)
    existing_lines.setdefault("GROQ_PRIMARY_MODEL", settings.groq_primary_model)
    existing_lines.setdefault("GROQ_FALLBACK_MODEL", settings.groq_fallback_model)
    existing_lines.setdefault("HINDSIGHT_BANK_PREFIX", settings.bank_prefix)

    content = "\n".join(f"{k}={v}" for k, v in existing_lines.items()) + "\n"
    ENV_PATH.write_text(content, encoding="utf-8")
    settings.refresh()
    return get_health()
