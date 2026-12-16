from groq import AsyncGroq, APIError, APIConnectionError
from app.core.config import GROQ_MODEL
async def generate_response(
    client: AsyncGroq,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.2,
    max_tokens: int = 2000,
    response_format: dict | None = None
) -> str:
    """
    Generate an AI response using the configured Groq model.
    Supports optional JSON response formatting.
    """

    if not system_prompt.strip():
        raise ValueError("System prompt cannot be empty.")

    if not user_prompt.strip():
        raise ValueError("User prompt cannot be empty.")

    if not 0 <= temperature <= 2:
        raise ValueError("Temperature must be between 0 and 2.")

    if max_tokens <= 0:
        raise ValueError("max_tokens must be greater than zero.")

    try:
        request_params = {
            "model": GROQ_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": temperature,
            "max_tokens": max_tokens
        }

        if response_format is not None:
            request_params["response_format"] = response_format

        response = await client.chat.completions.create(
            **request_params
        )

        content = response.choices[0].message.content

        if not content:
            raise RuntimeError("Groq returned an empty response.")

        return content.strip()

    except APIConnectionError as exc:
        raise RuntimeError(
            "Unable to connect to the Groq API."
        ) from exc

    except APIError as exc:
        raise RuntimeError(
            f"Groq API request failed: {exc}"
        ) from exc
