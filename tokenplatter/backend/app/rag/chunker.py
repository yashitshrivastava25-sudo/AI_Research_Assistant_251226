import re
from collections.abc import Callable
from dataclasses import dataclass

from app.rag.extractor import ExtractedSegment


@dataclass(frozen=True)
class TextChunk:
    """Single chunk ready for embedding and storage."""

    ordinal: int
    text: str
    page: int | None


def _default_token_count(text: str) -> int:
    # Conservative approximation when tokenizer is not loaded (~3 chars/token)
    return max(1, (len(text) + 2) // 3)


def _split_paragraphs(text: str) -> list[str]:
    """Split on headings and blank-line paragraphs."""
    blocks = re.split(r"\n\s*\n+", text.strip())
    result: list[str] = []
    for block in blocks:
        lines = [line.rstrip() for line in block.splitlines() if line.strip()]
        if lines:
            result.append("\n".join(lines))
    return result


def chunk_segments(
    segments: list[ExtractedSegment],
    chunk_size: int = 1400,
    chunk_overlap: int = 200,
    max_tokens: int = 512,
    token_counter: Callable[[str], int] | None = None,
) -> list[TextChunk]:
    """Chunk extracted segments (~1400 chars, 200 overlap, never across PDF pages)."""
    count_tokens = token_counter or _default_token_count
    chunks: list[TextChunk] = []
    ordinal = 0

    for seg in segments:
        if seg.is_csv and seg.csv_header:
            header_prefix = f"Columns: {seg.csv_header}\n"
            lines = [line for line in seg.text.splitlines() if line.strip()]
            current = header_prefix
            for line in lines:
                candidate = f"{current}{line}\n"
                if (len(candidate) > chunk_size or count_tokens(candidate) > max_tokens) and len(
                    current
                ) > len(header_prefix):
                    chunks.append(TextChunk(ordinal=ordinal, text=current.strip(), page=seg.page))
                    ordinal += 1
                    current = f"{header_prefix}{line}\n"
                else:
                    current = candidate
            if current.strip():
                chunks.append(TextChunk(ordinal=ordinal, text=current.strip(), page=seg.page))
                ordinal += 1
            continue

        paragraphs = _split_paragraphs(seg.text)
        current_buf = ""
        for para in paragraphs:
            candidate = f"{current_buf}\n\n{para}".strip() if current_buf else para
            if len(candidate) <= chunk_size and count_tokens(candidate) <= max_tokens:
                current_buf = candidate
                continue

            if current_buf:
                chunks.append(TextChunk(ordinal=ordinal, text=current_buf, page=seg.page))
                ordinal += 1
                overlap_tail = current_buf[-chunk_overlap:] if chunk_overlap > 0 else ""
                current_buf = f"{overlap_tail}\n\n{para}".strip() if overlap_tail else para
            else:
                current_buf = para

            # Force-split oversized single paragraphs to honor chunk_size and max_tokens
            while len(current_buf) > chunk_size or count_tokens(current_buf) > max_tokens:
                split_at = min(len(current_buf), chunk_size)
                piece = current_buf[:split_at]
                while count_tokens(piece) > max_tokens and len(piece) > 100:
                    piece = piece[: int(len(piece) * 0.8)]
                chunks.append(TextChunk(ordinal=ordinal, text=piece.strip(), page=seg.page))
                ordinal += 1
                step = max(1, len(piece) - chunk_overlap)
                current_buf = current_buf[step:].strip()

        if current_buf:
            chunks.append(TextChunk(ordinal=ordinal, text=current_buf, page=seg.page))
            ordinal += 1

    return chunks
