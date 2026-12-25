import pytest

from app.services.reply_guard import clean_reply


@pytest.mark.parametrize(
    "raw,expected",
    [
        ('"Oh, hello dear."', "Oh, hello dear."),
        ("Margaret: I\u2019m rather cold.", "I'm rather cold."),
        ("*pulls cardigan closer* Not just now.", "Not just now."),
        ("(sighs) Well... perhaps later.", "Well... perhaps later."),
    ],
)
def test_cleans_speakable_text(raw, expected):
    assert clean_reply(raw, "Margaret") == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "*sighs*",
        "I\u2019m an AI, so I can't shower.",
        "How can I help you today?",
        "- one\n- two",
        "word " * 100,
    ],
)
def test_rejects_unusable_text(raw):
    assert clean_reply(raw, "Margaret") is None
