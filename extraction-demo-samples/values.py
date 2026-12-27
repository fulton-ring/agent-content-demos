"""Reading and comparing extracted values. Shared by 2_extract.py (does the second model agree?) and 3_results.py
(does the value match the answer key?), so both use the same rule."""

import re


def number(text: object) -> float | None:
    """A printed or normalized amount as a number: (1,234) and -1,234 are both -1234, 12 EA is 12. None if not one."""
    if isinstance(text, int | float):
        return float(text)
    s = str(text).strip().replace(",", "").replace("$", "")
    if s in ("-", "--"):
        return 0.0
    m = re.fullmatch(r"(\()?(-)?(\d+(?:\.\d+)?)\)?(?:\s*[A-Za-z]{1,3})?", s)
    if not m:
        return None
    return -float(m[3]) if m[1] or m[2] else float(m[3])


def same(a: object, b: object) -> bool:
    """Two values agree: numbers to the cent, anything else ignoring case, spacing and punctuation."""
    na, nb = number(a), number(b)
    if na is not None and nb is not None:
        return abs(na - nb) < 0.005
    return re.sub(r"[^a-z0-9]", "", str(a).lower()) == re.sub(r"[^a-z0-9]", "", str(b).lower())
