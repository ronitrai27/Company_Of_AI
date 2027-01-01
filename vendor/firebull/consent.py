"""Yes / no reading for owner replies.

The owner's answer to an approval question is read strictly: any "no" word
wins, even when a yes word is in the same sentence ("haan mat karo", "nahi
karo", "don't do it ok?"). Anything unclear counts as no.
"""
import re

NO_WORDS = (
    "no", "nope", "nah", "nahi", "nahin", "nahii", "na", "naa", "mat", "nako", "naka",
    "don't", "dont", "do not", "not", "never", "stop", "cancel", "ruko", "ruk", "skip",
    "abort", "avoid", "refuse", "reject", "decline", "deny", "wait", "thoda ruko",
    "nahi karo", "mat karo", "no thanks", "not now", "baad me", "baad mein",
)
YES_WORDS = (
    "yes", "yeah", "yep", "yup", "haan", "han", "ha", "haa", "ok", "okay", "okey",
    "sure", "approve", "approved", "karo", "kar do", "kardo", "theek", "theek hai",
    "thik", "sahi", "go ahead", "go", "chalo", "chal", "bilkul", "chalega", "accha",
    "acha", "allow", "proceed", "confirm", "hmm ok", "fine",
)


def _has(text, words):
    """Whole-word match, so 'na' does not fire inside 'nahi' or 'banana'."""
    for word in words:
        pattern = r"(?<![\w])" + re.escape(word) + r"(?![\w])"
        if re.search(pattern, text):
            return True
    return False


def parse(text):
    """Return True (yes), False (no) or None (not a clear answer)."""
    answer = " ".join(str(text or "").lower().split())
    if not answer:
        return None
    if _has(answer, NO_WORDS):
        return False
    if _has(answer, YES_WORDS):
        return True
    return None


def is_no(text):
    return parse(text) is False