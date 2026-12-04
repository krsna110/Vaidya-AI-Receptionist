"""Show configuration status without disclosing credentials."""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))
if __name__ == "__main__":
    for name in ("ADMIN_PASSWORD", "JWT_SECRET", "SECRET_KEY", "GEMINI_API_KEY", "GROQ_API_KEY"):
        print(f"{name}: {'configured' if os.getenv(name) else 'unset'}")
    print("Gemini and Groq are optional for the local demo.")
