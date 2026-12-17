from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx

from config import settings

try:
    from hindsight_client import Hindsight  # type: ignore
except Exception:  # pragma: no cover - optional on Python < 3.10; REST fallback via httpx is used
    Hindsight = None  # type: ignore

try:
    from groq import Groq  # type: ignore
except Exception:  # pragma: no cover - optional runtime import guard
    Groq = None  # type: ignore


def customer_bank_id(customer_id: str) -> str:
    return f"{settings.bank_prefix}-{customer_id}"


def _format_inr(amount: float) -> str:
    value = int(round(amount))
    s = str(abs(value))
    if len(s) <= 3:
        formatted = s
    else:
        last3 = s[-3:]
        rest = s[:-3]
        parts: List[str] = []
        while len(rest) > 2:
            parts.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.append(rest)
        formatted = ",".join(reversed(parts)) + "," + last3
    return f"-₹{formatted}" if value < 0 else f"₹{formatted}"


def _get_hindsight_client() -> Optional[Any]:
    if not settings.has_hindsight or Hindsight is None:
        return None
    return Hindsight(base_url=settings.hindsight_url, api_key=settings.hindsight_api_key)


def _get_groq_client() -> Optional[Any]:
    if not settings.has_groq or Groq is None:
        return None
    return Groq(api_key=settings.groq_api_key)


def _hindsight_headers() -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.hindsight_api_key}",
        "Content-Type": "application/json",
    }


def _hindsight_rest_post(path: str, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    base = settings.hindsight_url.rstrip("/")
    url = f"{base}{path}"
    with httpx.Client(timeout=20.0) as http:
        resp = http.post(url, headers=_hindsight_headers(), json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, dict) else {"raw": data}


def retain_customer_memory(
    customer_id: str,
    content: str,
    context: str = "collections_interaction",
    tags: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Store an interaction or payment event in Hindsight when configured."""
    bank_id = customer_bank_id(customer_id)
    if not settings.has_hindsight:
        return {
            "ok": True,
            "stored_in_hindsight": False,
            "source": "local_db",
            "bank_id": bank_id,
        }

    client = _get_hindsight_client()
    try:
        if client is not None:
            client.retain(
                bank_id=bank_id,
                content=content,
                context=context,
                tags=tags or ["collections"],
            )
        else:
            _hindsight_rest_post(
                f"/v1/default/banks/{bank_id}/memories",
                {
                    "items": [
                        {
                            "content": content,
                            "context": context,
                            "tags": tags or ["collections"],
                        }
                    ]
                },
            )
        return {
            "ok": True,
            "stored_in_hindsight": True,
            "source": "hindsight",
            "bank_id": bank_id,
        }
    except Exception as exc:
        return {
            "ok": False,
            "stored_in_hindsight": False,
            "source": "local_db_fallback",
            "bank_id": bank_id,
            "error": str(exc),
        }


def _extract_recall_items(raw_response: Any) -> List[Dict[str, Any]]:
    results = getattr(raw_response, "results", None)
    if results is None and isinstance(raw_response, dict):
        results = raw_response.get("results", [])
    if not results:
        return []

    items: List[Dict[str, Any]] = []
    for item in results:
        if isinstance(item, dict):
            text = item.get("text") or item.get("content") or str(item)
            mtype = item.get("type") or item.get("fact_type") or "memory"
            score = item.get("score")
        else:
            text = getattr(item, "text", None) or getattr(item, "content", None) or str(item)
            mtype = getattr(item, "type", None) or getattr(item, "fact_type", None) or "memory"
            score = getattr(item, "score", None)
        items.append({"text": str(text), "type": str(mtype), "score": score})
    return items


def recall_customer_memories(
    customer_id: str,
    query: str,
    local_interactions: List[Dict[str, Any]],
    limit: int = 8,
) -> Tuple[List[Dict[str, Any]], str]:
    """Recall relevant memories from Hindsight, falling back to local scored interactions."""
    bank_id = customer_bank_id(customer_id)

    if settings.has_hindsight:
        client = _get_hindsight_client()
        try:
            if client is not None:
                raw = client.recall(bank_id=bank_id, query=query)
            else:
                raw = _hindsight_rest_post(
                    f"/v1/default/banks/{bank_id}/memories/recall",
                    {"query": query},
                )
            items = _extract_recall_items(raw)
            if items:
                return items[:limit], "hindsight"
        except Exception:
            pass

    # Local intelligent fallback ranking over recorded interactions
    query_tokens = {
        tok for tok in re.findall(r"[a-z0-9]+", query.lower()) if len(tok) > 2
    }
    scored: List[Tuple[float, Dict[str, Any]]] = []
    for idx, inter in enumerate(local_interactions):
        text_blob = f"{inter['date']} {inter['channel']} {inter['outcome']} {inter['tone']} {inter['summary']}"
        lower = text_blob.lower()
        overlap = sum(1 for tok in query_tokens if tok in lower)
        # Boost critical operational signals (disputes, negative reactions, payment habits)
        signal_boost = 0.0
        if inter["outcome"] in ("dispute", "no_reply"):
            signal_boost += 2.5
        if any(k in lower for k in ("gst", "wrong", "upset", "stopped", "credit note", "po number")):
            signal_boost += 2.0
        recency_boost = max(0.0, 1.5 - idx * 0.2)
        score = overlap + signal_boost + recency_boost
        scored.append(
            (
                score,
                {
                    "text": f"[{inter['date']} | {inter['channel']} | outcome={inter['outcome']} | tone={inter['tone']}] {inter['summary']}",
                    "type": inter["outcome"],
                    "score": round(score, 2),
                },
            )
        )
    scored.sort(key=lambda x: -x[0])
    return [item for _, item in scored[:limit]], "local_memory"


def _call_groq_json(system_prompt: str, user_prompt: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    client = _get_groq_client()
    if client is None:
        return None, None

    models_to_try = [settings.groq_primary_model, settings.groq_fallback_model]
    for model_name in models_to_try:
        if not model_name:
            continue
        try:
            resp = client.chat.completions.create(
                model=model_name,
                temperature=0.25,
                max_tokens=900,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            content = resp.choices[0].message.content or ""
            parsed = json.loads(content)
            if isinstance(parsed, dict):
                return parsed, model_name
        except Exception:
            # Retry without strict json_object in case a model rejects it, or fall back to secondary model
            try:
                resp = client.chat.completions.create(
                    model=model_name,
                    temperature=0.25,
                    max_tokens=900,
                    messages=[
                        {"role": "system", "content": system_prompt + "\nReturn ONLY valid JSON."},
                        {"role": "user", "content": user_prompt},
                    ],
                )
                content = resp.choices[0].message.content or ""
                match = re.search(r"\{.*\}", content, re.DOTALL)
                if match:
                    parsed = json.loads(match.group(0))
                    if isinstance(parsed, dict):
                        return parsed, model_name
            except Exception:
                continue
    return None, None


def _local_generic_draft(customer: Dict[str, Any]) -> Dict[str, Any]:
    overdue_invs = [i for i in customer.get("invoices", []) if i["status"] != "paid" and i["outstanding"] > 0]
    inv_list = ", ".join(i["invoice_no"] for i in overdue_invs) or "your pending invoices"
    total_str = _format_inr(customer.get("overdue_amount", 0))
    max_days = customer.get("max_days_overdue", 0)
    contact = customer.get("contact_name", "Team")
    company = customer.get("name", "Customer")

    return {
        "recommended_channel": "Email",
        "recommended_tone": "Standard / Generic",
        "best_time": "Business hours",
        "strategy_headline": "Standard overdue payment reminder (no customer memory used)",
        "reasoning": [
            "Memory is turned OFF, so no past call notes, disputes, or tone preferences were consulted.",
            f"Using a generic overdue template for {total_str} ({max_days} days overdue).",
        ],
        "warnings": [
            "Blind spot: this generic email ignores any past negative reactions, invoice disputes, or preferred contact channels."
        ],
        "subject": f"Payment Reminder: Overdue Balance of {total_str} ({inv_list})",
        "draft_message": (
            f"Dear {contact},\n\n"
            f"This is a reminder that your account ({company}) has an overdue balance of {total_str} "
            f"against {inv_list}, currently {max_days} days past due.\n\n"
            "Kindly arrange for payment at the earliest and share the remittance confirmation.\n\n"
            "Regards,\nAccounts Receivable Team"
        ),
    }


def _local_memory_aware_draft(
    customer: Dict[str, Any],
    memories: List[Dict[str, Any]],
    extra_instruction: str = "",
) -> Dict[str, Any]:
    overdue_invs = [i for i in customer.get("invoices", []) if i["status"] != "paid" and i["outstanding"] > 0]
    inv_list = ", ".join(i["invoice_no"] for i in overdue_invs) or "your account"
    primary_inv = overdue_invs[0]["invoice_no"] if overdue_invs else "the invoice"
    total_str = _format_inr(customer.get("overdue_amount", 0))
    contact = customer.get("contact_name", "Team")
    first_name = contact.split()[0] if contact else "there"
    company = customer.get("name", "Customer")

    mem_blob = " ".join(m["text"] for m in memories).lower()

    # Detect blockers / disputes carefully
    blockers: List[str] = []
    if "gst" in mem_blob:
        blockers.append(f"GST number correction on {primary_inv} must be confirmed/sent FIRST before asking for payment.")
    if "po number" in mem_blob or "po-" in mem_blob:
        blockers.append("Print/attach the required PO number on the invoice header so their ERP unlocks payment.")
    if "credit note" in mem_blob or "damaged" in mem_blob or "short-shipped" in mem_blob:
        blockers.append("Share/confirm the pending credit note or revised invoice PDF before requesting the remaining balance.")

    # Detect channel/tone wins vs backfires
    firm_email_backfired = any(
        k in mem_blob for k in ("upset", "stopped replying", "harsh tone", "dislikes long formal emails")
    )
    prefers_whatsapp = "whatsapp" in mem_blob and (
        "prefers quick whatsapp" in mem_blob or "upi" in mem_blob or "within 2 hours" in mem_blob
    )
    prefers_phone = "phone call" in mem_blob and (
        "worked well" in mem_blob or "friendly morning call" in mem_blob or "telugu" in mem_blob
    )
    needs_accountant_cc = "accountant" in mem_blob or "priya@deccanagro.example" in mem_blob

    if prefers_phone and not prefers_whatsapp:
        channel = "Phone Call + WhatsApp Recap"
        tone = "Friendly & Consultative"
        best_time = "10:30 AM – 11:30 AM"
    elif prefers_whatsapp and not firm_email_backfired:
        channel = "WhatsApp"
        tone = "Short & Friendly"
        best_time = "Friday 10:00 AM" if "friday" in mem_blob else "10:30 AM – 12:00 PM"
    elif needs_accountant_cc:
        channel = "Email (CC Accountant)"
        tone = "Structured & Polite"
        best_time = "Tuesday 10:00 AM (payment batch day)" if "tuesday" in mem_blob else "10:00 AM – 11:30 AM"
    elif firm_email_backfired:
        channel = "Phone Call"
        tone = "Friendly & Collaborative"
        best_time = "10:30 AM – 11:30 AM"
    else:
        channel = "WhatsApp" if "whatsapp" in mem_blob else "Phone Call"
        tone = "Friendly & Polite"
        best_time = "10:30 AM – 12:00 PM"

    warnings: List[str] = []
    if firm_email_backfired:
        warnings.append(
            "Do NOT send a firm/penalty warning email — past firm email upset the customer and caused a 2-week silence."
        )
    if "ignores afternoon" in mem_blob:
        warnings.append("Avoid afternoon WhatsApp pings — past afternoon messages were read with no reply.")
    if not warnings:
        warnings.append("Verify any open invoice discrepancies before escalating tone.")

    reasoning: List[str] = []
    if blockers:
        reasoning.append(f"Blocking issue detected in memory: {blockers[0]}")
    if firm_email_backfired:
        reasoning.append("Past firm email backfired; friendly morning phone check-ins consistently got cooperative replies.")
    if "month-end" in mem_blob:
        reasoning.append("Customer settles balances right after month-end retail collections clear.")
    if needs_accountant_cc:
        reasoning.append("Copying their accountant on email unlocks Tuesday payment batch scheduling.")
    if not reasoning:
        reasoning.append(f"Selected {channel} with {tone} tone based on {len(memories)} recalled customer memories.")

    if blockers:
        headline = f"Resolve invoice blocker first via {channel}, then confirm payment date"
    else:
        headline = f"Use {channel} ({tone}) at {best_time} to secure commitment"

    # Build tailored draft
    if "gst" in mem_blob:
        body = (
            f"Hi {first_name} ji,\n\n"
            f"Hope you're doing well! Quick check-in regarding {company}'s {inv_list} ({total_str}).\n\n"
            f"I noted your feedback that the GST number on {primary_inv} needs correction. "
            "I'm getting the revised tax invoice generated first and will share the updated PDF with you shortly so your filing isn't held up.\n\n"
            "Once you verify the corrected GST copy, could we align on the NEFT schedule after your month-end collections?\n\n"
            "Warm regards,\nAccounts Team"
        )
    elif blockers:
        body = (
            f"Hi {first_name},\n\n"
            f"Hope your week is going well. Regarding {inv_list} ({total_str} balance), "
            f"we want to clear the pending adjustment first ({blockers[0]}).\n\n"
            "I'm attaching the updated document now so your accounts team can verify it smoothly. "
            "Let me know once verified and we can confirm the settlement date.\n\n"
            "Thanks & regards,\nAccounts Team"
        )
    elif channel.startswith("Phone"):
        body = (
            f"[Call Script for {contact} — {company}]\n"
            f"\"Namaste {first_name} ji, hope business is good this week! Calling quickly on {inv_list} ({total_str}). "
            "I know your retail collections usually settle right after month-end — wanted to check if there are any invoice discrepancies "
            "we should clear first, and confirm a comfortable NEFT date for this week. I'll drop the ledger summary on WhatsApp right after our call.\""
        )
    elif "Email" in channel:
        cc_note = " (CC: priya@deccanagro.example)" if needs_accountant_cc else ""
        body = (
            f"Hi {first_name}{cc_note},\n\n"
            f"Sharing the updated ledger statement for {company} covering {inv_list} (total outstanding: {total_str}) "
            "ahead of your Tuesday payment batch.\n\n"
            "Please let us know if any supporting documents are needed before processing.\n\n"
            "Best regards,\nAccounts Team"
        )
    else:
        body = (
            f"Hi {first_name} ji, quick reminder on {inv_list} ({total_str} pending for {company}). "
            "Sharing the invoice summary & payment details below so it's easy to clear in your next cycle. "
            "Let me know if you need any copy re-sent!"
        )

    if extra_instruction:
        body += f"\n\n[Custom note applied: {extra_instruction}]"

    return {
        "recommended_channel": channel,
        "recommended_tone": tone,
        "best_time": best_time,
        "strategy_headline": headline,
        "reasoning": reasoning,
        "warnings": warnings,
        "subject": f"Follow-up on {inv_list} — {company}",
        "draft_message": body,
    }


def draft_followup(
    customer: Dict[str, Any],
    use_memory: bool = True,
    extra_instruction: str = "",
) -> Dict[str, Any]:
    """Generate a collections follow-up with Memory OFF or Memory ON."""
    overdue_invs = [i for i in customer.get("invoices", []) if i["status"] != "paid" and i["outstanding"] > 0]
    inv_summary = ", ".join(
        f"{i['invoice_no']} ({_format_inr(i['outstanding'])}, {i['days_overdue']}d overdue)"
        for i in overdue_invs
    ) or "No overdue invoices"

    if not use_memory:
        system_prompt = (
            "You are a standard accounts receivable assistant WITHOUT access to customer relationship memory. "
            "Generate a generic, polite overdue payment reminder email using ONLY the provided invoice amounts and company name. "
            "Return JSON with keys: recommended_channel, recommended_tone, best_time, strategy_headline, reasoning (array of strings), "
            "warnings (array of strings), subject, draft_message."
        )
        user_prompt = (
            f"Customer: {customer['name']}\n"
            f"Contact: {customer['contact_name']}\n"
            f"Total Overdue: {_format_inr(customer['overdue_amount'])}\n"
            f"Invoices: {inv_summary}\n"
            f"Extra instruction: {extra_instruction or 'None'}"
        )
        llm_res, model_used = _call_groq_json(system_prompt, user_prompt)
        if llm_res and llm_res.get("draft_message"):
            return {
                "use_memory": False,
                "memory_source": "disabled",
                "model_used": model_used,
                "recalled_memories": [],
                **llm_res,
            }
        return {
            "use_memory": False,
            "memory_source": "disabled",
            "model_used": "local_template",
            "recalled_memories": [],
            **_local_generic_draft(customer),
        }

    # Memory ON: Recall from Hindsight (or local memory)
    recall_query = (
        f"Payment history, invoice disputes, GST or PO errors, preferred contact channel, "
        f"tone reactions, and payment timing habits for {customer['name']} ({customer['contact_name']})"
    )
    recalled, memory_source = recall_customer_memories(
        customer_id=customer["id"],
        query=recall_query,
        local_interactions=customer.get("interactions", []),
        limit=8,
    )

    memories_text = "\n".join(f"- ({m['type']}) {m['text']}" for m in recalled) or "- No prior memories recorded yet."

    system_prompt = (
        "You are an expert B2B Payment Collections Strategist powered by Hindsight long-term memory.\n"
        "CRITICAL RULES FOR READING MEMORY:\n"
        "1. Carefully distinguish POSITIVE vs NEGATIVE reactions. If a memory says a firm email upset the customer or caused silence, "
        "NEVER recommend a firm email—warn against it and recommend the channel/tone that actually worked.\n"
        "2. Check for ANY unresolved dispute or invoice error (such as wrong GST number, missing PO number, damaged goods credit note, missing POD). "
        "If one exists, make resolving/acknowledging it Step 1 BEFORE asking for payment.\n"
        "3. Cite the specific recalled memories in your reasoning.\n"
        "4. Return valid JSON with keys:\n"
        "   - recommended_channel (string, e.g. 'Phone Call', 'WhatsApp', 'Email (CC Accountant)')\n"
        "   - recommended_tone (string)\n"
        "   - best_time (string)\n"
        "   - strategy_headline (string)\n"
        "   - reasoning (array of 2-4 concise strings citing customer history)\n"
        "   - warnings (array of 1-3 strings about what to avoid)\n"
        "   - subject (string)\n"
        "   - draft_message (string, ready-to-send message or call script)"
    )
    user_prompt = (
        f"Customer: {customer['name']} ({customer['segment']}, {customer['city']})\n"
        f"Contact: {customer['contact_name']} | Phone: {customer['phone']} | Email: {customer['email']}\n"
        f"Total Overdue: {_format_inr(customer['overdue_amount'])}\n"
        f"Overdue Invoices: {inv_summary}\n"
        f"Recalled Memories:\n{memories_text}\n"
        f"Extra instruction: {extra_instruction or 'None'}"
    )

    llm_res, model_used = _call_groq_json(system_prompt, user_prompt)
    if llm_res and llm_res.get("draft_message"):
        return {
            "use_memory": True,
            "memory_source": memory_source,
            "model_used": model_used,
            "recalled_memories": recalled,
            **llm_res,
        }

    fallback = _local_memory_aware_draft(customer, recalled, extra_instruction=extra_instruction)
    return {
        "use_memory": True,
        "memory_source": memory_source,
        "model_used": "local_reasoning_engine",
        "recalled_memories": recalled,
        **fallback,
    }


def reflect_on_customer(customer: Dict[str, Any]) -> Dict[str, Any]:
    """Synthesize long-term learnings about a customer using Hindsight reflect + fallback."""
    client = _get_hindsight_client()
    bank_id = customer_bank_id(customer["id"])
    query = (
        f"What have we learned about {customer['name']} ({customer['contact_name']})? "
        "Summarize their payment timing pattern, which communication channel and tone work vs backfire, "
        "and any recurring disputes or invoice blockers."
    )

    hindsight_answer: Optional[str] = None
    if settings.has_hindsight:
        try:
            if client is not None:
                ref = client.reflect(bank_id=bank_id, query=query)
            else:
                ref = _hindsight_rest_post(
                    f"/v1/default/banks/{bank_id}/reflect",
                    {"query": query},
                )
            hindsight_answer = (
                getattr(ref, "answer", None)
                or getattr(ref, "text", None)
                or (ref.get("answer") or ref.get("text") if isinstance(ref, dict) else None)
            )
        except Exception:
            hindsight_answer = None

    interactions = customer.get("interactions", [])
    recalled, mem_source = recall_customer_memories(
        customer_id=customer["id"],
        query=query,
        local_interactions=interactions,
        limit=10,
    )
    mem_blob = "\n".join(f"- {m['text']}" for m in recalled)

    system_prompt = (
        "You are analyzing customer payment behavior from Hindsight memory. Return valid JSON with keys:\n"
        "- headline (concise 1-line insight)\n"
        "- summary (2-3 sentence synthesis)\n"
        "- best_channel (string)\n"
        "- avoid_channel (string)\n"
        "- payment_rhythm (string)\n"
        "- blockers (array of strings)\n"
        "- playbook_steps (array of 3 concise actionable bullets)"
    )
    user_prompt = (
        f"Customer: {customer['name']} ({customer['contact_name']})\n"
        f"Hindsight Reflect Answer: {hindsight_answer or 'N/A'}\n"
        f"Customer Memories:\n{mem_blob}"
    )

    llm_res, model_used = _call_groq_json(system_prompt, user_prompt)
    if llm_res and llm_res.get("summary"):
        return {
            "customer_id": customer["id"],
            "source": "hindsight_reflect" if hindsight_answer else mem_source,
            "model_used": model_used,
            "hindsight_raw": hindsight_answer,
            **llm_res,
        }

    # Deterministic structured synthesis from memories + optional Hindsight reflect raw text
    lower = mem_blob.lower()
    best_channel = "Friendly morning Phone Call + WhatsApp recap"
    avoid_channel = "Aggressive / firm penalty emails"
    if "whatsapp" in lower and "within 2 hours" in lower:
        best_channel = "Short WhatsApp message with UPI/NEFT summary"
        avoid_channel = "Long formal emails"
    elif "accountant" in lower or "cc" in lower:
        best_channel = "Structured Email with Accountant on CC before Tuesday batch"
        avoid_channel = "Afternoon WhatsApp follow-ups"
    elif "telugu" in lower:
        best_channel = "Polite morning Phone Call before noon"
        avoid_channel = "Late-day automated reminders"

    payment_rhythm = "Typically settles after month-end retail cash collections" if "month-end" in lower else (
        "Processes vendor runs on weekly Tuesday batches" if "tuesday" in lower else "Responds quickly when blockers and payment links are clear"
    )

    blockers: List[str] = []
    if "gst" in lower:
        blockers.append("GST number correction flagged on invoice — must reissue corrected tax invoice first.")
    if "credit note" in lower or "damaged" in lower or "short-shipped" in lower:
        blockers.append("Requires credit note / POD verification before releasing full balance.")
    if "po number" in lower or "po-" in lower:
        blockers.append("ERP payment blocked unless PO number is printed on invoice header.")
    if not blockers:
        blockers.append("No unresolved billing disputes logged currently.")

    summary_text = hindsight_answer or (
        f"Across {len(interactions)} logged interactions, {customer['name']} ({customer['contact_name']}) "
        f"responds best to {best_channel.lower()} and shows friction with {avoid_channel.lower()}. "
        f"Payment cadence: {payment_rhythm}."
    )

    return {
        "customer_id": customer["id"],
        "source": "hindsight_reflect" if hindsight_answer else "local_reflection",
        "model_used": "local_reflection_engine",
        "hindsight_raw": hindsight_answer,
        "headline": f"Playbook learned from {len(interactions)} interactions",
        "summary": summary_text,
        "best_channel": best_channel,
        "avoid_channel": avoid_channel,
        "payment_rhythm": payment_rhythm,
        "blockers": blockers,
        "playbook_steps": [
            f"Lead with {best_channel}.",
            blockers[0],
            f"Align follow-up timing to their rhythm: {payment_rhythm}.",
        ],
    }
