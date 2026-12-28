import json
import os
from unittest.mock import Mock

import pytest

from app.agents.details import collect, groq
from app.agents import details
from app.schemas import Details
from db.seed import ROOT

EXAMPLES = [json.loads(line) for line in (ROOT / "data/examples.jsonl").read_text(encoding="utf8").splitlines()]


@pytest.mark.parametrize("example", EXAMPLES)
def test_mocked_jsonl(example):
    assert example["prior_choice"] == 1
    details_json = Details.model_validate(example["output"])
    for field in (details_json.issue, details_json.landmark):
        assert field is None or field in example["input"]
    if details_json.preferred_slot:
        assert details.matches_window(example["input"], details_json.preferred_slot)
    model = Mock(return_value=example["output"])
    result = collect({"text": example["input"], "stage": "confirm", "details": {}}, model)
    model.assert_called_once_with(example["input"], "confirm")
    assert result["details"] == example["output"]


@pytest.mark.parametrize("model", [Mock(side_effect=TimeoutError), Mock(return_value={"bad": True})])
def test_bad_model(model):
    assert collect({"text":"example","stage":"confirm"}, model)["action"] == "model_error"


def test_mock_provider_hinglish(monkeypatch):
    model = Mock()
    model.invoke.return_value = dict(EXAMPLES[0]["output"], issue="Fridge बंद है",
                                     landmark="Rose Park", language="mixed")
    monkeypatch.setattr(details, "chain", lambda: model)
    assert groq("Fridge बंद है, Rose Park, 9 से 11", "confirm").preferred_slot == "09:00-11:00"
    # A plausible but invented time or landmark must never trigger scheduling.
    assert groq("Fridge बंद है, Rose Park", "confirm").preferred_slot is None
    with pytest.raises(ValueError):
        groq("Fridge बंद है, 9 to 11", "confirm")


@pytest.mark.skipif(os.getenv("RUN_LIVE_GROQ") != "1" or
                    not all(os.getenv(k) for k in ("GROQ_MODEL","GROQ_API_KEY")),
                    reason="Live Groq requires explicit opt-in, model and key")
@pytest.mark.parametrize("example", [EXAMPLES[0], EXAMPLES[5]])
def test_live_groq(example):
    result = Details.model_validate(groq(example["input"], "confirm"))
    assert result.issue and result.landmark
    assert result.preferred_slot == example["output"]["preferred_slot"]
    assert result.language == example["output"]["language"]
