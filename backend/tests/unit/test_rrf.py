"""Unit tests: Reciprocal Rank Fusion search result merging (Phase 5 / search layer)."""
from __future__ import annotations

import math

import pytest

from app.search.rrf import ScoredDoc, reciprocal_rank_fusion


class TestRRFBasics:
    def test_empty_no_lists_returns_empty(self):
        assert reciprocal_rank_fusion() == []

    def test_single_empty_list_returns_empty(self):
        assert reciprocal_rank_fusion([]) == []

    def test_multiple_empty_lists_returns_empty(self):
        assert reciprocal_rank_fusion([], [], []) == []

    def test_single_list_order_preserved(self):
        ids = ["a", "b", "c"]
        results = reciprocal_rank_fusion(ids)
        assert [r.doc_id for r in results] == ["a", "b", "c"]

    def test_single_list_scores_decrease(self):
        results = reciprocal_rank_fusion(["a", "b", "c"])
        assert results[0].score > results[1].score > results[2].score

    def test_returns_scored_doc_instances(self):
        results = reciprocal_rank_fusion(["x"])
        assert isinstance(results[0], ScoredDoc)


class TestRRFScoreFormula:
    """Verify exact RRF math: score(d) = Σ 1/(k + rank_i(d))."""

    def test_rank1_score_with_default_k(self):
        results = reciprocal_rank_fusion(["a"])
        expected = 1.0 / (60 + 1)
        assert math.isclose(results[0].score, expected)

    def test_rank2_score_with_default_k(self):
        results = reciprocal_rank_fusion(["a", "b"])
        expected_b = 1.0 / (60 + 2)
        assert math.isclose(results[1].score, expected_b)

    def test_two_list_fusion_score_additive(self):
        # "a" appears rank-1 in list1, rank-1 in list2
        results = reciprocal_rank_fusion(["a", "b"], ["a", "c"])
        a = next(r for r in results if r.doc_id == "a")
        expected = 1.0 / (60 + 1) + 1.0 / (60 + 1)
        assert math.isclose(a.score, expected)

    def test_custom_k_affects_scores(self):
        # lower k → larger score spread between rank 1 and rank 2
        results_k1 = reciprocal_rank_fusion(["a", "b"], k=1)
        results_k60 = reciprocal_rank_fusion(["a", "b"], k=60)
        spread_k1 = results_k1[0].score - results_k1[1].score
        spread_k60 = results_k60[0].score - results_k60[1].score
        assert spread_k1 > spread_k60

    def test_k_equals_zero_rank1_score_is_one(self):
        results = reciprocal_rank_fusion(["a"], k=0)
        assert math.isclose(results[0].score, 1.0)


class TestRRFMultiList:
    def test_doc_in_all_lists_outranks_doc_in_one(self):
        # "shared" appears rank-1 in both; "only_vec" appears rank-1 only in first
        results = reciprocal_rank_fusion(
            ["shared", "only_vec"],
            ["shared", "only_kw"],
        )
        id_order = [r.doc_id for r in results]
        assert id_order[0] == "shared"

    def test_three_lists_cumulative_boost(self):
        # "common" in all three lists should beat "once" in one list
        results = reciprocal_rank_fusion(
            ["common", "once"],
            ["common"],
            ["common"],
        )
        assert results[0].doc_id == "common"

    def test_union_of_all_docs_present(self):
        results = reciprocal_rank_fusion(["a", "b"], ["b", "c"], ["c", "d"])
        ids = {r.doc_id for r in results}
        assert ids == {"a", "b", "c", "d"}

    def test_rank_field_assigned_correctly(self):
        results = reciprocal_rank_fusion(["a", "b", "c"])
        for i, r in enumerate(results, start=1):
            assert r.rank == i

    def test_disjoint_lists_all_docs_returned(self):
        results = reciprocal_rank_fusion(["x"], ["y"], ["z"])
        assert len(results) == 3

    def test_disjoint_lists_all_equal_score_at_rank1(self):
        results = reciprocal_rank_fusion(["x"], ["y"], ["z"])
        # All at rank-1 in exactly one list → same score
        scores = [r.score for r in results]
        assert all(math.isclose(s, scores[0]) for s in scores)


class TestRRFPayloads:
    def test_payload_attached_to_result(self):
        payloads = {"doc1": {"title": "Incident #1", "severity": "high"}}
        results = reciprocal_rank_fusion(["doc1", "doc2"], payloads=payloads)
        doc1 = next(r for r in results if r.doc_id == "doc1")
        assert doc1.payload == {"title": "Incident #1", "severity": "high"}

    def test_missing_payload_defaults_empty_dict(self):
        results = reciprocal_rank_fusion(["doc1"], payloads={})
        assert results[0].payload == {}

    def test_none_payloads_safe(self):
        results = reciprocal_rank_fusion(["a", "b"], payloads=None)
        assert all(r.payload == {} for r in results)

    def test_payload_not_affect_ranking(self):
        payloads = {"b": {"extra": "data"}}
        # "a" is higher ranked; payload on "b" shouldn't change that
        results = reciprocal_rank_fusion(["a", "b"], payloads=payloads)
        assert results[0].doc_id == "a"


class TestRRFEdgeCases:
    def test_single_doc_single_list(self):
        results = reciprocal_rank_fusion(["only"])
        assert len(results) == 1
        assert results[0].doc_id == "only"

    def test_large_list_first_beats_last(self):
        ids = [f"doc_{i}" for i in range(100)]
        results = reciprocal_rank_fusion(ids)
        assert results[0].doc_id == "doc_0"
        assert results[-1].doc_id == "doc_99"

    def test_deterministic_output_same_input(self):
        lists = [["a", "b", "c"], ["b", "c", "a"]]
        r1 = [r.doc_id for r in reciprocal_rank_fusion(*lists)]
        r2 = [r.doc_id for r in reciprocal_rank_fusion(*lists)]
        assert r1 == r2

    def test_result_length_equals_unique_docs(self):
        # "a" appears in both lists — should deduplicate
        results = reciprocal_rank_fusion(["a", "b"], ["a", "c"])
        assert len(results) == 3  # a, b, c

    def test_all_results_sorted_descending(self):
        results = reciprocal_rank_fusion(
            ["a", "b", "c", "d"],
            ["d", "c", "b", "a"],
        )
        scores = [r.score for r in results]
        assert scores == sorted(scores, reverse=True)
