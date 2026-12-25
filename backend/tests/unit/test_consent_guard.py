import pytest

from app.schemas.llm_outputs import (
    AssessmentOutput,
    MemorySummary,
    ResidentReply,
    SafetyAssessment,
    TurnAnalysis,
)
from app.services.consent_guard import sounds_like_agreement


@pytest.mark.parametrize(
    "text",
    ["All right, I'll have a shower.", "Yes. Let's do it.", "I can have a wash now."],
)
def test_agreement(text):
    assert sounds_like_agreement(text)


@pytest.mark.parametrize(
    "text",
    [
        "I don't think I'll have a shower.",
        "Maybe I'll shower later.",
        "I'll have a cup of tea. No shower for me.",
        "A warm towel would be nice.",
    ],
)
def test_not_agreement(text):
    assert not sounds_like_agreement(text)


@pytest.mark.parametrize("model", [TurnAnalysis, ResidentReply, MemorySummary, SafetyAssessment, AssessmentOutput])
def test_schemas_meet_strict_mode(model):
    schema = model.model_json_schema()
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(schema["properties"])
