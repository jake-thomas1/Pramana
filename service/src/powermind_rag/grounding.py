"""Check AI-written page descriptions against the text in the PDF."""
from __future__ import annotations

import re

MIN_NUMBERS_TO_CHECK = 5
MAX_UNSUPPORTED_SHARE = 0.3
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_PLACEHOLDER = re.compile(r"[$₹]\s?[XY]|\b[XY]+\.[XY]+|\b(?:Airport|Segment|Company|Region) [A-CXYZ]\b")


def stated_numbers(text: str) -> set[str]:
    # Single digits are mostly list numbers and chart labels.
    return {number for raw in _NUMBER.findall(text) if len(number := raw.replace(",", "").rstrip(".")) > 1}


def keep_supported(description: str, page_text: str) -> str:
    """Drop lines whose numbers are not on the page, or everything if the description is unreliable.

    Vision models sometimes invent figures for pages they cannot read. A page with hardly
    any text, such as a scan, has nothing to check against, so only placeholders are caught.
    """
    if _PLACEHOLDER.search(description):
        return ""
    known = stated_numbers(page_text)
    if len(known) < MIN_NUMBERS_TO_CHECK:
        return description
    stated = stated_numbers(description)
    if stated and len(stated - known) / len(stated) > MAX_UNSUPPORTED_SHARE:
        return ""
    return "\n".join(line for line in description.splitlines() if stated_numbers(line) <= known)
