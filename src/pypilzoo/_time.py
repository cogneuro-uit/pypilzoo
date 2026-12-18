import re

UNITS = {"ms": 1, "s": 1000, "sec": 1000, "min": 60000}


def ms(value):
    """Milliseconds from a number (ms) or a string such as ``"1.5 s"``."""
    if isinstance(value, str):
        match = re.fullmatch(r"\s*([-+0-9.eE]+)\s*(ms|s|sec|min)\s*", value)
        if not match:
            raise ValueError(f"Use a time such as '300 ms' or '1.5 s', not {value!r}")
        return float(match[1]) * UNITS[match[2]]
    return float(value)
