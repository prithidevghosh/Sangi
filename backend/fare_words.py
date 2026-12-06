"""Give Live exact, separate rupee and paise words without changing the rider's language."""
from functools import lru_cache
import re

from unicode_rbnf import RbnfEngine


@lru_cache(maxsize=32)
def number_engine(language):
    try:
        return RbnfEngine.for_language(language)
    except ValueError:
        return None


def fare_readback(fare, language):
    match = re.fullmatch(r"(?:₹|INR|Rs\.?)\s*([0-9,]+)(?:\.([0-9]{1,2}))?", fare, re.I)
    if not match:
        return {}
    whole = int(match[1].replace(",", ""))
    fraction = (match[2] or "").ljust(2, "0")
    parts = {"rupees": whole, "paise": int(fraction), "paise_digits": list(fraction)}
    locale = language.split("-")[0].lower()
    engine = number_engine(locale) if locale else None
    if engine:
        parts["rupees_words"] = engine.format_number(whole).text
        parts["paise_words"] = engine.format_number(int(fraction)).text
    return parts
