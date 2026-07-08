import os
from dotenv import load_dotenv

load_dotenv()

LIVE_MODEL = os.getenv("LIVE_MODEL","gemini-3.1-flash-live-preview")

RESEARCH_MODEL = os.getenv("RESEARCH_MODEL","google_genai:gemini-2.5-flash")


RESEARCH_SCHEDULING = os.getenv("RESEARCH_SCHEDULING","WHEN_IDLE").upper()

INPUT_SAMPLE_RATE = 16000
OUTPUT_SAMPLE_RATE = 24000


def require_env(name: str) -> str:
    """Return an env var or raise a friendly error if it's missing."""
    value = os.getenv(name)
    if not value:
        raise RuntimeError(
            f"Missing required environment variable: {name} "
            "Copy .env.example to .env and fill it in"
        )
    
    return value