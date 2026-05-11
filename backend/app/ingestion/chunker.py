"""Document chunker: recursive text splitting + optional tree-sitter for code.

Strategy:
- Default: RecursiveCharacterTextSplitter (256 token child, 1024 token parent)
- Code content (GitLab files with .py/.js/.ts extension): tree-sitter AST-aware
- Returns (parent_chunks, child_chunks) — embed child, retrieve parent
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import structlog

log = structlog.get_logger(__name__)

# Approximate token count: 1 token ≈ 4 chars
_CHARS_PER_TOKEN = 4
_CHILD_TOKENS = 256
_PARENT_TOKENS = 1024
_CHILD_CHARS = _CHILD_TOKENS * _CHARS_PER_TOKEN
_PARENT_CHARS = _PARENT_TOKENS * _CHARS_PER_TOKEN
_OVERLAP_CHARS = 50


@dataclass
class Chunk:
    content: str
    chunk_index: int
    is_parent: bool
    parent_index: int | None  # index into parent list this child belongs to
    token_estimate: int


def _split_text(text: str, max_chars: int, overlap: int = _OVERLAP_CHARS) -> list[str]:
    """Recursive character text splitter (no external dep required)."""
    if not text or not text.strip():
        return []
    if len(text) <= max_chars:
        return [text]

    separators = ["\n\n", "\n", ". ", " "]
    for sep in separators:
        if sep in text:
            parts = text.split(sep)
            chunks: list[str] = []
            current = ""
            for part in parts:
                candidate = (current + sep + part).lstrip() if current else part
                if len(candidate) <= max_chars:
                    current = candidate
                else:
                    if current:
                        chunks.append(current)
                    if len(part) > max_chars:
                        chunks.extend(_split_text(part, max_chars, overlap))
                        current = ""
                    else:
                        current = part
            if current:
                chunks.append(current)
            # add overlap between consecutive chunks
            overlapped = [chunks[0]] if chunks else []
            for i in range(1, len(chunks)):
                tail = overlapped[-1][-overlap:] if overlap else ""
                overlapped.append((tail + " " + chunks[i]).strip())
            return [c for c in overlapped if c.strip()]
    # No natural separator found — hard-cut at max_chars
    return [text[i:i + max_chars] for i in range(0, len(text), max_chars) if text[i:i + max_chars].strip()]


def _try_tree_sitter_split(content: str, language: str) -> list[str] | None:
    """Attempt AST-aware splitting. Returns None if tree-sitter unavailable."""
    try:
        import tree_sitter_python as tspython
        from tree_sitter import Language, Parser

        if language != "python":
            return None  # extend for JS/TS in Phase 13

        PY_LANGUAGE = Language(tspython.language())
        parser = Parser(PY_LANGUAGE)
        tree = parser.parse(content.encode())
        root = tree.root_node

        chunks: list[str] = []
        for child in root.children:
            node_text = content[child.start_byte:child.end_byte]
            if len(node_text) > _PARENT_CHARS:
                chunks.extend(_split_text(node_text, _PARENT_CHARS))
            elif node_text.strip():
                chunks.append(node_text)
        return chunks if chunks else None
    except ImportError:
        return None


def chunk_document(
    content: str,
    metadata: dict | None = None,
) -> list[Chunk]:
    """Split content into parent + child chunks.

    Returns flat list with parents first, then children referencing their parent index.
    """
    if not content or not content.strip():
        return []
    metadata = metadata or {}
    source_ext = str(metadata.get("extension", "")).lower()
    is_code = source_ext in (".py", ".js", ".ts", ".tsx", ".go", ".java", ".rs")

    # 1. Split into parent chunks (1024 tok)
    if is_code and source_ext == ".py":
        parents_raw = _try_tree_sitter_split(content, "python") or _split_text(content, _PARENT_CHARS)
    else:
        parents_raw = _split_text(content, _PARENT_CHARS)

    chunks: list[Chunk] = []
    child_global_index = len(parents_raw)  # children come after parents in flat list

    for p_idx, parent_text in enumerate(parents_raw):
        chunks.append(Chunk(
            content=parent_text,
            chunk_index=p_idx,
            is_parent=True,
            parent_index=None,
            token_estimate=len(parent_text) // _CHARS_PER_TOKEN,
        ))

        # 2. Split parent into children (256 tok)
        children_raw = _split_text(parent_text, _CHILD_CHARS)
        for c_idx, child_text in enumerate(children_raw):
            chunks.append(Chunk(
                content=child_text,
                chunk_index=child_global_index + c_idx,
                is_parent=False,
                parent_index=p_idx,
                token_estimate=len(child_text) // _CHARS_PER_TOKEN,
            ))
        child_global_index += len(children_raw)

    log.debug("chunker.done", parents=len(parents_raw), total=len(chunks))
    return chunks
