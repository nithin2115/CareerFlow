from groq import AsyncGroq
from app.core.config import GROQ_API_KEY

# Created for reusable groq client and manages the connection to groq

def create_groq_client() -> AsyncGroq: # AsyncGroq is a returning object
    """
    Create and return an asynchronous Groq client.
    """
    if not GROQ_API_KEY:
        raise RuntimeError(
            "GROQ_API_KEY is not configured. "
            "Please configure it in the backend .env file."
        )

    client = AsyncGroq(  
        api_key=GROQ_API_KEY,
        timeout=30.0,
        max_retries=2
    )

    return client
