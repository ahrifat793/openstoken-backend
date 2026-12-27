import hashlib
import hmac
import re

from app.ai.client import AiRefused, get_client, openai_errors
from app.core.config import settings

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Bangladesh numbers in English or Bangla digits, and other numbers that start with +
PHONE = re.compile(
    r"(?<!\d)(?:\+?(?:88|৮৮)[ -]?)?[0০][1১][3-9৩-৯](?:[ -]?\d){8}(?!\d)|\+\d(?:[ -]?\d){7,14}(?!\d)"
)

HARMFUL = {
    "harassment/threatening",
    "hate",
    "hate/threatening",
    "illicit",
    "illicit/violent",
    "sexual/minors",
}
SELF_HARM = {"self-harm/intent", "self-harm/instructions"}


def remove_contacts(text: str) -> str:
    """Emails and phone numbers never go to OpenAI."""
    return PHONE.sub("[phone]", EMAIL.sub("[email]", text))


def get_safety_id(user_id: int) -> str:
    """Lets OpenAI see that requests are from the same person, but not who it is."""
    secret = settings.jwt_secret_key.encode()
    return hmac.new(secret, f"openai:{user_id}".encode(), hashlib.sha256).hexdigest()


def check_text(text: str) -> bool:
    """Refuse harmful text. True means the student may want to hurt themselves and needs help."""
    with openai_errors():
        result = get_client().moderations.create(
            model="omni-moderation-latest", input=remove_contacts(text)
        )
    categories = result.results[0].categories.model_dump(by_alias=True)
    found = {name for name, is_found in categories.items() if is_found}
    if found & SELF_HARM:
        return True
    if found & HARMFUL:
        raise AiRefused
    return False
