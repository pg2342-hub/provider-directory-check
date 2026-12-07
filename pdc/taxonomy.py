"""NUCC taxonomy helpers: behavioral health detection and loose specialty families."""

# NUCC taxonomy prefixes for behavioral health clinicians
BH_PREFIXES = (
    "101Y",      # counselors (incl. mental health, addiction)
    "102L",      # psychoanalyst
    "103T",      # psychologists
    "103G",      # clinical neuropsychologist
    "104100000X", "1041C0700X",  # social workers, clinical
    "106",       # marriage & family therapist, behavior analysts
    "2084P", "2084B0040X", "2084N0402X",  # psychiatry, addiction psychiatry etc.
    "2080P0006X",  # developmental-behavioral pediatrics
    "363LP0808X",  # psychiatric/mental health NP
    "364SP0807X", "364SP0808X", "364SP0809X", "364SP0810X", "364SP0811X", "364SP0812X", "364SP0813X",
)

BH_WORDS = ("psych", "behavioral", "mental health", "counsel", "social work", "therap", "addiction",
            "substance")


def is_behavioral(codes, texts=()):
    if any(any(c.startswith(p) for p in BH_PREFIXES) for c in codes or []):
        return True
    t = " ".join(texts or []).lower()
    return any(w in t for w in BH_WORDS)


def family(code):
    """Coarse family: first 4 chars of a NUCC code (e.g. 207R internal medicine, 2084 psychiatry/neuro)."""
    return (code or "")[:4]
