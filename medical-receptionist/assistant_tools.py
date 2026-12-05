"""Constrained read-only routing. Booking actions require confirmation in the application."""

import os
import re
from pydantic import BaseModel
from typing import Literal


class ReceptionAction(BaseModel):
    intent: Literal[
        "BOOKING",
        "FAQ",
        "CANCEL",
        "CALLBACK",
        "GREETING",
        "UNKNOWN",
        "AVAILABILITY",
        "RESCHEDULE",
    ]
    language: Literal["en", "hi", "hinglish"] = "en"


def classify(message):
    q = message.lower().strip(" .?!")
    lang = (
        "hi"
        if re.search(r"[\u0900-\u097f]", q)
        else "hinglish"
        if re.search(
            r"\b(kya|hai|chahiye|karna|kitna|kahan|mujhe|mera|khulta|lagega|batao)\b", q
        )
        else "en"
    )
    rules = [
        ("CALLBACK", r"callback|call me back|talk to staff|कॉल करें|वापस फोन"),
        ("CANCEL", r"cancel|रद्द|कैंसिल"),
        (
            "FAQ",
            r"hours|timings?|\bopen\b|fees?|cost|price|address|where|location|doctors?|services|parking|insurance|khulta|pata|kitna|kahan|फीस|समय|खुल|पता|डॉक्टर|बीमा|कीमत",
        ),
        ("BOOKING", r"book|appointment|schedule|अपॉइंटमेंट|अपॉइंटमेन्ट|बुक|मिलना"),
        ("GREETING", r"^(hello|hi|hey|namaste|नमस्ते)$"),
    ]
    for intent, pattern in rules:
        if re.search(pattern, q):
            return ReceptionAction(intent=intent, language=lang)
    return ReceptionAction(intent="UNKNOWN", language=lang)


TOOLS = {
    "check_availability": "AVAILABILITY",
    "request_booking": "BOOKING",
    "request_cancellation": "CANCEL",
    "request_reschedule": "RESCHEDULE",
    "get_clinic_info": "FAQ",
    "escalate_to_human": "CALLBACK",
    "greet_patient": "GREETING",
    "request_clarification": "UNKNOWN",
}


async def plan_with_provider(message):
    """Use the provider to select a tool; booking handlers enforce identity and confirmation."""
    key = os.getenv("GROQ_API_KEY")
    if not key:
        return None
    import asyncio
    from groq import AsyncGroq

    schema = {
        "type": "object",
        "properties": {
            "language": {"type": "string", "enum": ["en", "hi", "hinglish"]}
        },
        "required": ["language"],
    }
    tools = [
        {"type": "function", "function": {"name": name, "parameters": schema}}
        for name in TOOLS
    ]
    try:
        async with AsyncGroq(api_key=key, timeout=6, max_retries=0) as client:
            reply = await asyncio.wait_for(
                client.chat.completions.create(
                    model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
                    messages=[
                        {
                            "role": "system",
                            "content": "Select the reception tool matching the patient's intent. Use request_clarification for ambiguity.",
                        },
                        {"role": "user", "content": message},
                    ],
                    tools=tools,
                    tool_choice="required",
                ),
                8,
            )
            call = reply.choices[0].message.tool_calls[0].function
            import json

            return ReceptionAction(
                intent=TOOLS[call.name], language=json.loads(call.arguments)["language"]
            )
    except Exception:
        return None
