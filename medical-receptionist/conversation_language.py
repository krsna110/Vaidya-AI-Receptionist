"""Offline booking prompts for Hindi and Romanized Hindi."""

PROMPTS = {
    "May I have your name please?": ("आपका नाम क्या है?", "Aapka naam kya hai?"),
    "Could you share your contact number?": (
        "कृपया अपना 10 अंकों का फ़ोन नंबर बताएं।",
        "Apna 10 digit phone number batayein.",
    ),
    "What date works best for you?": (
        "किस तारीख को आना चाहेंगे? उदाहरण: 16 December या YYYY-MM-DD।",
        "Kis date ko aana chahenge? Jaise 16 December ya YYYY-MM-DD.",
    ),
    "What time would you prefer on": (
        "कृपया अपना पसंदीदा समय बताएं।",
        "Aapko kaunsa time chahiye?",
    ),
    "What is the reason for your visit?": (
        "आप किस सेवा के लिए आएंगे?",
        "Aap kis service ke liye aayenge?",
    ),
    "Great, I have your details:": ("बुकिंग विवरण", "Booking ki details"),
    "Your appointment is confirmed.": (
        "आपकी अपॉइंटमेंट पक्की है।",
        "Aapki appointment confirm hai.",
    ),
    "Welcome!": ("नमस्ते! मैं आपकी कैसे मदद करूं?", "Namaste! Main aapki kaise madad karun?"),
}


def localize(text, language):
    if language not in {"hi", "hinglish"}:
        return text
    for prefix, translations in PROMPTS.items():
        if text.startswith(prefix):
            translated = translations[language == "hinglish"]
            if prefix.startswith("Great"):
                summary = text[len(prefix) :].split(". Should I")[0]
                return (
                    translated
                    + " · "
                    + summary
                    + (
                        "। पुष्टि के लिए हाँ लिखें।"
                        if language == "hi"
                        else ". Confirm karne ke liye haan likhein."
                    )
                )
            if prefix.startswith("Your appointment"):
                return translated + " #" + text.split()[-1].strip(".")
            return translated
    return text
