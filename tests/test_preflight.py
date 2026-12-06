"""Offline tests for preflight's model scoring and candidate selection."""
from app.config import Settings
from scripts.preflight_check import choose_candidates, extraction_correct


def test_extraction_correct_accepts_label_variations():
    assert extraction_correct({"counts": {"2 Sharing AC": 2, "3 Sharing Non-AC": 0}})
    assert extraction_correct({"counts": {"2 sharing ac": "2", "3-sharing non ac": 0}})
    assert extraction_correct({"2 Sharing AC": 2, "3 Sharing Non-AC": 0})  # no "counts" wrapper


def test_extraction_correct_rejects_wrong_or_missing_numbers():
    assert not extraction_correct({"counts": {"2 Sharing AC": 2, "3 Sharing Non-AC": 3}})
    assert not extraction_correct({"counts": {"2 Sharing AC": 2}})
    assert not extraction_correct({"counts": {"2 Sharing AC": 2, "3 Sharing Non-AC": None}})
    assert not extraction_correct({"counts": "two"})


def test_choose_candidates_filters_to_listed_models_in_preference_order():
    s = Settings()
    listed = ["meta/llama-3.1-8b-instruct", "meta/llama-3.3-70b-instruct", "some/other"]
    assert choose_candidates("nvidia", listed, s, 3) == ["meta/llama-3.3-70b-instruct", "meta/llama-3.1-8b-instruct"]


def test_choose_candidates_ollama_biggest_first():
    assert choose_candidates("ollama", ["qwen2.5:1.5b", "qwen2.5:7b"], Settings(), 3) == ["qwen2.5:7b", "qwen2.5:1.5b"]
