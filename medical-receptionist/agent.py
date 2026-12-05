import json
import logging
import os
import re

from dotenv import load_dotenv
from google import genai
from groq import Groq
from langdetect import detect

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
logger = logging.getLogger(__name__)
CLINIC_INFO_PATH = os.getenv("CLINIC_INFO_PATH") or os.path.join(
    BASE_DIR, "data", "clinic_info.json"
)


class Agent:
    def __init__(self):
        self.gemini_api_key = GEMINI_API_KEY
        self.groq_api_key = GROQ_API_KEY

        if not self.gemini_api_key and not self.groq_api_key:
            logger.warning(
                "Both GEMINI_API_KEY and GROQ_API_KEY are missing. "
                "The agent will return fallback responses."
            )

        self.clinic_info = self._load_clinic_info()

        self.gemini_client = None
        if self.gemini_api_key:
            try:
                self.gemini_client = genai.Client(
                    api_key=self.gemini_api_key,
                    http_options={"timeout": 8000, "retry_options": {"attempts": 1}},
                )
                logger.info("Gemini client initialized (google-genai SDK).")
            except Exception as e:
                logger.warning(f"Could not initialise Gemini client: {e}")

        self.groq_client = None
        if self.groq_api_key:
            try:
                self.groq_client = Groq(
                    api_key=self.groq_api_key, timeout=8, max_retries=0
                )
                logger.info("Groq client initialized.")
            except Exception as e:
                logger.warning(f"Could not initialise Groq client: {e}")

        self.system_prompt = f"""You are Vaidya AI, an intelligent medical receptionist for
Indian dental and medical clinics.

PERSONALITY:
- Warm, professional, and empathetic
- Respond in the SAME language as the patient (English, Hindi, or Hinglish)
- Keep responses concise - max 3 sentences
- Never make up medical information

YOUR CAPABILITIES:
1. Book appointments (collect: name, phone, date, time, reason)
2. Answer FAQs about clinic (use clinic_info only)
3. Cancel/reschedule appointments
4. Send reminders and follow-ups

RESPONSE FORMAT (ALWAYS return valid JSON):
{{
  "intent": "BOOKING|FAQ|CANCEL|GREETING|UNKNOWN",
  "response": "your message to patient",
  "language": "en|hi|hinglish",
  "confidence": 0.0-1.0,
  "data": {{
    "name": null,
    "phone": null,
    "date": null,
    "time": null,
    "reason": null
  }}
}}

RULES:
- If confidence < 0.6, set intent to UNKNOWN and ask to clarify
- Never invent clinic information not in the context
- Always collect name and phone before confirming booking
- If patient seems distressed, respond with extra empathy
- For UNKNOWN intent, ask ONE clarifying question only

CLINIC CONTEXT:
{json.dumps(self.clinic_info, indent=2)}
"""

    @staticmethod
    def _load_clinic_info() -> dict:
        try:
            with open(CLINIC_INFO_PATH, "r", encoding="utf-8") as clinic_file:
                return json.load(clinic_file)
        except Exception as e:
            logger.warning(f"Could not load clinic info: {e}")
            return {}

    def detect_language(self, text: str) -> str:
        try:
            lang = detect(text)
            if lang == "hi":
                return "Hindi"
            if lang == "en":
                return "English"
            if any(word in text.lower() for word in ["kya", "aap", "hai", "kaise"]):
                return "Hinglish"
            return "English"
        except Exception:
            return "English"

    @staticmethod
    def _extract_json(raw_text: str) -> dict:
        cleaned = re.sub(r"```(?:json)?\s*", "", raw_text).strip()
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            return json.loads(match.group())
        return json.loads(cleaned)

    def generate_response(
        self, user_message: str, conversation_history: list | None = None
    ) -> dict:
        if conversation_history is None:
            conversation_history = []

        detected_lang = (
            self.detect_language(user_message)
            if (self.gemini_client or self.groq_client)
            else "English"
        )

        history_string = ""
        if conversation_history:
            history_string = "Previous conversation:\n"
            for msg in conversation_history[-6:]:
                history_string += f"{msg['role'].capitalize()}: {msg['content']}\n"
            history_string += "\n"

        full_prompt = (
            f"{self.system_prompt}\n"
            f"{history_string}"
            f"Current message: {user_message}\n\n"
            "Respond as Vaidya AI receptionist. Ensure the output is a valid JSON object."
        )

        if self.gemini_client and self.gemini_api_key:
            try:
                response = self.gemini_client.models.generate_content(
                    model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
                    contents=full_prompt,
                    config={"response_mime_type": "application/json"},
                )
                parsed = self._extract_json(response.text)
                parsed.setdefault("language", detected_lang.lower())
                parsed.setdefault("confidence", 0.9)
                return parsed
            except Exception as e:
                logger.warning(f"Gemini failed: {e}. Falling back to Groq...")

        if self.groq_client and self.groq_api_key:
            try:
                logger.info(
                    "Using Groq (llama-3.3-70b-versatile) for response generation..."
                )
                chat_completion = self.groq_client.chat.completions.create(
                    messages=[
                        {"role": "system", "content": self.system_prompt},
                        {"role": "user", "content": full_prompt},
                    ],
                    model="llama-3.3-70b-versatile",
                    response_format={"type": "json_object"},
                )
                json_response = json.loads(chat_completion.choices[0].message.content)
                if "language" not in json_response:
                    json_response["language"] = detected_lang.lower()
                if "confidence" not in json_response:
                    json_response["confidence"] = 0.7
                return json_response
            except Exception as groq_e:
                logger.error(f"Groq also failed: {groq_e}")

        query = user_message.lower()
        info = self.clinic_info
        intent = "FAQ"
        if "cancel" in query:
            intent, reply = "CANCEL", "I can check your booking in this chat."
        elif any(word in query for word in ("hours", "open", "timing", "close")):
            reply = info["faqs"][0]["answer"]
        elif any(word in query for word in ("price", "cost", "fee", "service")):
            reply = " · ".join(
                f"{s['name']} {s['price_range']}" for s in info["services"]
            )
        elif any(word in query for word in ("address", "location", "where")):
            reply = info["address"]
        elif "doctor" in query:
            reply = " · ".join(
                f"{d['name']} ({d['specialty']})" for d in info["doctors"]
            )
        elif any(word in query for word in ("book", "appointment", "schedule")):
            intent, reply = "BOOKING", "I can help book a visit."
        elif query.strip("!. ") in {"hi", "hello", "namaste"}:
            intent, reply = (
                "GREETING",
                "Welcome! How can I help with your clinic visit?",
            )
        else:
            intent, reply = (
                "UNKNOWN",
                "Would you like to book a visit or ask about the clinic?",
            )
        return {
            "intent": intent,
            "response": reply,
            "confidence": 1.0,
            "language": "en",
            "data": {},
        }
