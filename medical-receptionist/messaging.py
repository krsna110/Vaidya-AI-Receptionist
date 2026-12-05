"""Explicit opt-in WhatsApp templates, with a local preview default."""

import os
import json
import re
import httpx


async def deliver(visit, kind):
    if not visit.notifications_consent:
        return "no_consent"
    if os.getenv("WHATSAPP_MODE", "preview") != "live":
        return "preview"
    account = os.getenv("TWILIO_ACCOUNT_SID")
    token = os.getenv("TWILIO_AUTH_TOKEN")
    sender = os.getenv("TWILIO_WHATSAPP_FROM")
    template = os.getenv("TWILIO_" + kind.upper() + "_TEMPLATE")
    if not all((account, token, sender, template)):
        return "configuration_required"
    phone = visit.patient.phone_number if visit.patient else ""
    if re.fullmatch(r"[6-9]\d{9}", phone or ""):
        phone = "+91" + phone
    if not re.fullmatch(r"\+[1-9]\d{7,14}", phone or ""):
        return "invalid_destination"
    async with httpx.AsyncClient(timeout=8) as client:
        result = await client.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{account}/Messages.json",
            auth=(account, token),
            data={
                "From": sender,
                "To": "whatsapp:" + phone,
                "ContentSid": template,
                "ContentVariables": json.dumps({"1": visit.date, "2": visit.time}),
            },
        )
    return "submitted" if result.is_success else "failed"
