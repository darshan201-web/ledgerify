LEDGERIFY — B2B Payment Collections Agent
An adaptive Payment Collections Agent for distributors and SMB finance teams that remembers every customer call note, promise, invoice dispute, and channel reaction—powered by Hindsight (retain, recall, reflect), Groq (openai/gpt-oss-120b with openai/gpt-oss-20b fallback), FastAPI, and SQLite.

Why This Matters
Accounts teams lose cash flow when every overdue reminder looks identical:

They forget that Sri Balaji Traders (Ramesh) got upset by a harsh email and went silent for 2 weeks, while a friendly morning call after month-end works.
They keep chasing payment without noticing a disputed GST number on INV-2041 or a missing PO number.
They don't know who to chase first today.
LEDGERIFY separates deterministic money math (SQLite ledger) from behavioral relationship memory (Hindsight).

How Hindsight Is Used
Each customer has an isolated Hindsight memory bank (collections-agent-<customer_id>):

retain — Every call note, promise-to-pay, dispute, or payment recorded in the UI is ingested into Hindsight (memory_agent.retain_customer_memory) with channel, tone, and outcome tags.
recall — Before drafting a follow-up (POST /api/customers/{id}/draft), the agent retrieves the customer's relevant history (memory_agent.recall_customer_memories) so the LLM never repeats a backfired tactic and addresses unresolved disputes first.
reflect — Clicking What Have We Learned? (POST /api/customers/{id}/reflect) calls Hindsight reflect to synthesize communication preferences, payment cadence, active blockers, and a 3-step playbook.
A Memory ON / OFF toggle lets judges compare a generic "amnesia" reminder against a memory-aware strategy side by side.

Quick Start (Mac / Linux / Windows)
cd collections-agent
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Add HINDSIGHT_API_KEY and GROQ_API_KEY (or connect in the UI!)
python seed.py                   # Optional: pre-seeds SQLite + Hindsight banks
uvicorn app:app --reload --port 8000

Open https://directions-nail-thorough-accompanying.trycloudflare.com/ in your browser.

Note: Even before adding API keys, the website works immediately in Local Demo Mode using a built-in behavioral reasoning fallback. Once you add your HINDSIGHT_API_KEY and GROQ_API_KEY (either in .env or via the Connect API Keys button in the top bar), it switches seamlessly to Live: Hindsight + Groq.

3-Minute Hackathon Demo Flow
Chase First Today: Point out the prioritized queue ranked by overdue amount, days overdue, and dispute risk.
Memory OFF vs ON: Select Sri Balaji Traders (₹1,80,000 overdue). Toggle Hindsight Memory OFF to show a generic email, then toggle ON to show why it recommends a friendly morning phone call and warns against firm emails.
Live Learning (retain): Click + Demo GST Note (or type "Ramesh says the GST number on INV-2041 is wrong"), click Save & Retain to Memory, and watch the drafted message immediately prioritize sending the corrected GST invoice first.
Long-Term Insight (reflect): Click What Have We Learned? (Reflect) to show the synthesized customer playbook.
Ledger Update & Export: Click Record Payment on an invoice to log a full or partial settlement, use Open in WhatsApp / Email / Log as Sent, toggle Dark Mode, or click Export CSV to download the prioritized Chase Queue.
Alt text description
Alt text description
