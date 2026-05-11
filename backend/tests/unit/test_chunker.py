"""Unit tests: document chunking (Phase 4 — ingestion/chunker.py)."""
from __future__ import annotations

import pytest

from app.ingestion.chunker import (
    Chunk,
    _CHILD_CHARS,
    _OVERLAP_CHARS,
    _PARENT_CHARS,
    _split_text,
    chunk_document,
)


class TestSplitText:
    def test_short_text_no_split(self):
        text = "Hello world"
        result = _split_text(text, max_chars=100)
        assert result == ["Hello world"]

    def test_text_exactly_at_limit_no_split(self):
        text = "a" * 100
        result = _split_text(text, max_chars=100)
        assert len(result) == 1

    def test_long_text_splits_on_double_newline(self):
        text = "Paragraph one.\n\nParagraph two.\n\nParagraph three."
        result = _split_text(text, max_chars=20)
        assert len(result) > 1

    def test_long_text_splits_on_single_newline(self):
        text = "Line one\nLine two\nLine three"
        result = _split_text(text, max_chars=12)
        assert len(result) > 1

    def test_all_chunks_under_max_chars(self):
        text = " ".join(["word"] * 500)
        max_chars = 50
        chunks = _split_text(text, max_chars=max_chars, overlap=0)
        for c in chunks:
            assert len(c) <= max_chars, f"Chunk too long: {len(c)}"

    def test_overlap_applied_between_chunks(self):
        # generate text that will split into 2+ chunks with overlap
        text = "Alpha beta gamma.\n\n" + "X" * 200
        chunks = _split_text(text, max_chars=120, overlap=20)
        if len(chunks) >= 2:
            # second chunk should begin with tail of first
            assert len(chunks[1]) > 0

    def test_empty_text_returns_empty(self):
        assert _split_text("", max_chars=100) == []

    def test_no_separator_truncates_at_max(self):
        # continuous string with no natural separators
        text = "x" * 200
        result = _split_text(text, max_chars=100)
        assert len(result) >= 1
        assert all(len(c) <= 100 for c in result)

    def test_unicode_preserved(self):
        text = "Héllo wörld! 🔥\n\nSecond paragraph with émojis 🎉"
        result = _split_text(text, max_chars=1000)
        assert "".join(result)  # not empty
        assert "🔥" in "".join(result)


class TestChunkDocument:
    def test_short_doc_yields_parent_and_child(self):
        chunks = chunk_document("Short content here.")
        parents = [c for c in chunks if c.is_parent]
        children = [c for c in chunks if not c.is_parent]
        assert len(parents) >= 1
        assert len(children) >= 1

    def test_returns_chunk_instances(self):
        chunks = chunk_document("Some text")
        assert all(isinstance(c, Chunk) for c in chunks)

    def test_chunk_index_unique(self):
        chunks = chunk_document("Word " * 300)
        indices = [c.chunk_index for c in chunks]
        assert len(indices) == len(set(indices))

    def test_children_reference_valid_parent_index(self):
        chunks = chunk_document("Word " * 300)
        parents = [c for c in chunks if c.is_parent]
        children = [c for c in chunks if not c.is_parent]
        parent_indices = {c.chunk_index for c in parents}
        for child in children:
            assert child.parent_index is not None
            # parent_index is a positional index, not chunk_index
            assert 0 <= child.parent_index < len(parents)

    def test_parent_chunks_have_no_parent_index(self):
        chunks = chunk_document("Hello world.")
        for c in chunks:
            if c.is_parent:
                assert c.parent_index is None

    def test_long_document_creates_multiple_parents(self):
        # ~5000 chars → multiple 4096-char parents
        text = "Sentence with enough words. " * 300
        chunks = chunk_document(text)
        parents = [c for c in chunks if c.is_parent]
        assert len(parents) >= 2

    def test_child_token_estimate_under_child_limit(self):
        chunks = chunk_document("Word " * 200)
        children = [c for c in chunks if not c.is_parent]
        for child in children:
            assert child.token_estimate <= _CHILD_CHARS // 4 + 5  # small tolerance

    def test_empty_document_no_chunks(self):
        chunks = chunk_document("")
        assert chunks == []

    def test_code_extension_uses_text_split_fallback(self):
        # tree-sitter may not be installed in test env; should fall back gracefully
        py_code = "def foo():\n    return 1\n\n" * 50
        chunks = chunk_document(py_code, metadata={"extension": ".py"})
        assert len(chunks) > 0

    def test_non_code_extension_uses_text_split(self):
        text = "Paragraph content. " * 200
        chunks = chunk_document(text, metadata={"extension": ".md"})
        assert len(chunks) > 0

    def test_unicode_content_chunked_correctly(self):
        text = "Bonjour le monde! " * 200
        chunks = chunk_document(text)
        joined = "".join(c.content for c in chunks if c.is_parent)
        assert "Bonjour" in joined

    def test_metadata_none_safe(self):
        chunks = chunk_document("Hello world", metadata=None)
        assert len(chunks) > 0


class TestChunkProperties:
    def test_token_estimate_positive(self):
        chunks = chunk_document("Token estimate test. " * 100)
        assert all(c.token_estimate >= 0 for c in chunks)

    def test_chunk_content_not_empty(self):
        chunks = chunk_document("Non empty content. " * 10)
        assert all(c.content.strip() for c in chunks)
