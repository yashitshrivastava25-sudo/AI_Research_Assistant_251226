import re
from typing import Any

_MARKER_RE = re.compile(r"\[(\d+)\]")


def validate_and_strip_citations(
    text: str,
    valid_citations: list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]], list[int]]:
    """Remove unknown [N] markers and return (cleaned_text, used_citations, unknown_markers)."""
    max_idx = len(valid_citations)
    unknown: list[int] = []
    used_indices: set[int] = set()

    def _replace(match: re.Match[str]) -> str:
        num = int(match.group(1))
        if 1 <= num <= max_idx:
            used_indices.add(num)
            return match.group(0)
        if num not in unknown:
            unknown.append(num)
        return ""

    cleaned = _MARKER_RE.sub(_replace, text)
    # Collapse any double spaces left by stripped markers
    cleaned = re.sub(r"  +", " ", cleaned).strip()
    used_citations = [valid_citations[i - 1] for i in sorted(used_indices)]
    return cleaned, used_citations, unknown
