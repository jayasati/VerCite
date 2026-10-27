"""The structure every reader returns (schema: docs/REPORT_FORMAT_SUPPORT.md)."""

from dataclasses import asdict, dataclass, field

HEADING = "heading"
PARAGRAPH = "paragraph"


@dataclass(frozen=True)
class Block:
    """One heading or paragraph, in reading order."""

    index: int  # 0-based position in the document
    kind: str  # HEADING or PARAGRAPH
    text: str  # as extracted: citation markers, numbering, DOIs and line breaks untouched
    normalized_text: str  # whitespace collapsed to single spaces; nothing else changed
    heading_level: int | None = None  # 1-6 for headings, else None
    page: int | None = None  # always None: no supported format has pages (PDF excluded, D-049)


@dataclass(frozen=True)
class ExtractedDocument:
    filename: str  # the uploaded file's name only, never a path
    file_type: str  # "txt" | "md" | "docx"
    size_bytes: int
    blocks: tuple[Block, ...]
    warnings: tuple[str, ...] = field(default_factory=tuple)

    @property
    def character_count(self) -> int:
        return sum(len(block.text) for block in self.blocks)

    def to_dict(self) -> dict:
        return {**asdict(self), "blocks": [asdict(b) for b in self.blocks], "character_count": self.character_count}
