"""Identify a complete, independently reviewable opening phrase in a live readback."""
import re
from array import array

SENTENCE = re.compile(r"^\s*(.{2,}?[.?!।。！？])(?=\s|$)", re.S)


def first_phrase(words, audio):
    """Return text and a PCM boundary at a natural pause, or wait for more audio."""
    match = SENTENCE.match(words)
    if not match or len(words) - match.end() > 48 or not 24000 <= len(audio) <= 288000:
        return None
    # Transcription and voice arrive independently. Cut only within a quiet
    # stretch. The speech reviewer still listens for the entire proposed fact.
    tail = array("h")
    tail.frombytes(audio[-3840:])  # 80 ms of mono 24 kHz PCM
    if sum(abs(value) for value in tail) > 300 * len(tail):
        return None
    return match[1].strip(), len(audio)
