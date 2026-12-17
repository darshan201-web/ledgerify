from __future__ import annotations

from typing import Any, Dict, List

SEED_CUSTOMERS: List[Dict[str, Any]] = [
    {
        "id": "sri-balaji-traders",
        "name": "Sri Balaji Traders",
        "contact_name": "Ramesh Kulkarni",
        "phone": "+91 98490 11234",
        "email": "accounts@sribalajitraders.example",
        "city": "Begum Bazar, Hyderabad",
        "credit_limit": 250000,
        "segment": "Wholesale Kirana & FMCG",
        "invoices": [
            {
                "invoice_no": "INV-2041",
                "amount": 120000,
                "paid_amount": 0,
                "due_date": "2026-11-13",
                "days_overdue": 34,
                "status": "overdue",
                "notes": "Bulk edible oil & pulses shipment",
            },
            {
                "invoice_no": "INV-2088",
                "amount": 60000,
                "paid_amount": 0,
                "due_date": "2026-11-29",
                "days_overdue": 18,
                "status": "overdue",
                "notes": "Festival restock order",
            },
        ],
        "interactions": [
            {
                "date": "2026-10-04",
                "channel": "Phone Call",
                "outcome": "paid",
                "tone": "friendly",
                "summary": "Friendly morning call at 11:00 AM with Ramesh. He cleared September balance of ₹95,000 the next afternoon after his month-end retail cash collections settled.",
            },
            {
                "date": "2026-10-21",
                "channel": "WhatsApp",
                "outcome": "dispute",
                "tone": "neutral",
                "summary": "Ramesh flagged a damaged carton credit note on INV-1982. Once we sent the revised PDF first, he released NEFT within 24 hours.",
            },
            {
                "date": "2026-11-19",
                "channel": "Email",
                "outcome": "no_reply",
                "tone": "firm",
                "summary": "Sent a firm overdue warning email citing penalty clauses. Ramesh got upset about the harsh tone and stopped replying to calls and emails for 2 weeks.",
            },
            {
                "date": "2026-12-05",
                "channel": "Phone Call",
                "outcome": "promise",
                "tone": "friendly",
                "summary": "Polite phone check-in at 10:45 AM worked well. Ramesh apologized for the delay, said his big retail buyers pay after month-end, and asked us to confirm invoice details before NEFT.",
            },
        ],
    },
    {
        "id": "deccan-agro-supplies",
        "name": "Deccan Agro Supplies",
        "contact_name": "Srinivas Rao",
        "phone": "+91 99481 44510",
        "email": "srinivas@deccanagro.example",
        "city": "Guntur Road, Vijayawada",
        "credit_limit": 400000,
        "segment": "Agri-Inputs Distributor",
        "invoices": [
            {
                "invoice_no": "INV-2019",
                "amount": 245000,
                "paid_amount": 0,
                "due_date": "2026-11-05",
                "days_overdue": 42,
                "status": "overdue",
                "notes": "Kharif crop protection batch",
            }
        ],
        "interactions": [
            {
                "date": "2026-11-10",
                "channel": "Phone Call",
                "outcome": "promise",
                "tone": "neutral",
                "summary": "Srinivas promised ₹2,45,000 by Nov 20 once mandi receipts clear, but missed the date without updating.",
            },
            {
                "date": "2026-11-26",
                "channel": "WhatsApp",
                "outcome": "no_reply",
                "tone": "friendly",
                "summary": "Read WhatsApp reminder at 4 PM, no response. Historically ignores afternoon messages and only answers his accountant Priya on email CC.",
            },
            {
                "date": "2026-12-04",
                "channel": "Email",
                "outcome": "promise",
                "tone": "firm",
                "summary": "Copied his accountant priya@deccanagro.example with ledger statement. Accountant replied same day confirming payment batch runs every Tuesday.",
            },
        ],
    },
    {
        "id": "telangana-pharma-dist",
        "name": "Telangana Pharma Distributors",
        "contact_name": "Ananya Reddy",
        "phone": "+91 90001 77822",
        "email": "finance@telanganapharma.example",
        "city": "Kukatpally, Hyderabad",
        "credit_limit": 500000,
        "segment": "Medical & OTC Wholesale",
        "invoices": [
            {
                "invoice_no": "INV-2055",
                "amount": 165000,
                "paid_amount": 40000,
                "due_date": "2026-11-20",
                "days_overdue": 27,
                "status": "overdue",
                "notes": "Cold-chain packaging & generics (₹40k part-paid)",
            }
        ],
        "interactions": [
            {
                "date": "2026-11-24",
                "channel": "Email",
                "outcome": "dispute",
                "tone": "neutral",
                "summary": "Ananya noted 12 units were short-shipped on INV-2055 and withheld balance until POD scan was shared.",
            },
            {
                "date": "2026-12-01",
                "channel": "Email",
                "outcome": "partial_paid",
                "tone": "friendly",
                "summary": "After receiving POD scan, Ananya released ₹40,000 immediately and said balance ₹1,25,000 awaits credit note CN-118 approval.",
            },
        ],
    },
    {
        "id": "hyderabad-hardware-mart",
        "name": "Hyderabad Hardware Mart",
        "contact_name": "Imran Siddiqui",
        "phone": "+91 98662 33019",
        "email": "imran@hhmart.example",
        "city": "Ranigunj, Secunderabad",
        "credit_limit": 200000,
        "segment": "Industrial & Electrical",
        "invoices": [
            {
                "invoice_no": "INV-2074",
                "amount": 92000,
                "paid_amount": 0,
                "due_date": "2026-11-25",
                "days_overdue": 22,
                "status": "overdue",
                "notes": "Switchgear & cabling order",
            }
        ],
        "interactions": [
            {
                "date": "2026-11-28",
                "channel": "WhatsApp",
                "outcome": "promise",
                "tone": "friendly",
                "summary": "Imran prefers quick WhatsApp voice notes or short bullet messages with a UPI/NEFT QR link; dislikes long formal emails.",
            },
            {
                "date": "2026-12-08",
                "channel": "WhatsApp",
                "outcome": "promise",
                "tone": "friendly",
                "summary": "Said contractor payout arrives Dec 18 and asked for a reminder link on Friday morning.",
            },
        ],
    },
    {
        "id": "nizamabad-grain-house",
        "name": "Nizamabad Grain House",
        "contact_name": "Maheshwar Goud",
        "phone": "+91 94401 88210",
        "email": "mahesh@nizamabadgrain.example",
        "city": "Market Yard, Nizamabad",
        "credit_limit": 300000,
        "segment": "Grains & Pulses",
        "invoices": [
            {
                "invoice_no": "INV-2093",
                "amount": 74000,
                "paid_amount": 0,
                "due_date": "2026-12-06",
                "days_overdue": 11,
                "status": "overdue",
                "notes": "Sona Masoori 25kg bags",
            }
        ],
        "interactions": [
            {
                "date": "2026-12-09",
                "channel": "Phone Call",
                "outcome": "promise",
                "tone": "friendly",
                "summary": "Maheshwar always pays reliably in 2 installments within 15 days of due date if reminded politely in Telugu/English over phone before noon.",
            }
        ],
    },
    {
        "id": "kaveri-packaging-co",
        "name": "Kaveri Packaging Co.",
        "contact_name": "Deepak Nair",
        "phone": "+91 97014 66290",
        "email": "deepak@kaveripack.example",
        "city": "Balanagar Industrial Area, Hyderabad",
        "credit_limit": 350000,
        "segment": "Corrugated Boxes & Tape",
        "invoices": [
            {
                "invoice_no": "INV-2104",
                "amount": 138000,
                "paid_amount": 0,
                "due_date": "2026-12-10",
                "days_overdue": 7,
                "status": "overdue",
                "notes": "Q4 carton supply",
            }
        ],
        "interactions": [
            {
                "date": "2026-12-12",
                "channel": "Email",
                "outcome": "dispute",
                "tone": "neutral",
                "summary": "Deepak's AP team requires PO number PO-9941 printed on the invoice header before their ERP unlocks payment.",
            }
        ],
    },
    {
        "id": "charminar-beverages",
        "name": "Charminar Beverages",
        "contact_name": "Farhan Ali",
        "phone": "+91 98480 55432",
        "email": "farhan@charminarbev.example",
        "city": "Madhapur, Hyderabad",
        "credit_limit": 150000,
        "segment": "HoReCa Beverage Supply",
        "invoices": [
            {
                "invoice_no": "INV-2111",
                "amount": 54000,
                "paid_amount": 0,
                "due_date": "2026-12-12",
                "days_overdue": 5,
                "status": "overdue",
                "notes": "Syrups & sparkling stock",
            }
        ],
        "interactions": [
            {
                "date": "2026-12-13",
                "channel": "WhatsApp",
                "outcome": "paid",
                "tone": "friendly",
                "summary": "Cleared previous November invoice promptly via UPI within 2 hours of sending a polite WhatsApp summary.",
            }
        ],
    },
    {
        "id": "warangal-buildmart",
        "name": "Warangal BuildMart",
        "contact_name": "Venkat Reddy",
        "phone": "+91 99890 12007",
        "email": "venkat@warangalbuild.example",
        "city": "Hanamkonda, Warangal",
        "credit_limit": 300000,
        "segment": "Construction Materials",
        "invoices": [
            {
                "invoice_no": "INV-1998",
                "amount": 110000,
                "paid_amount": 110000,
                "due_date": "2026-10-28",
                "days_overdue": 0,
                "status": "paid",
                "notes": "Settled in full on Nov 02",
            }
        ],
        "interactions": [
            {
                "date": "2026-11-02",
                "channel": "Phone Call",
                "outcome": "paid",
                "tone": "friendly",
                "summary": "Venkat cleared ₹1,10,000 in full after receiving an itemized ledger PDF and polite phone follow-up.",
            }
        ],
    },
]
