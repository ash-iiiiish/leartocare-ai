from app.llm.mock_provider import NEUTRAL
from app.models.resident import Consent, Mood, ResidentState
from app.services.resident_state import update_state

KIND = NEUTRAL.model_copy(
    update=dict(
        respect=4, empathy=4, patience=4, asked_consent=True, acknowledged_concern=True
    )
)
FORCEFUL = NEUTRAL.model_copy(update=dict(respect=0, empathy=0, pressure="strong"))
SORRY = KIND.model_copy(update=dict(apologised=True))


def run(*analyses, state=None):
    state = state or ResidentState()
    for analysis in analyses:
        state = update_state(state, analysis)
    return state


def test_forceful_message():
    state = run(FORCEFUL)
    assert state.mood == Mood.UPSET and state.consent == Consent.REFUSING
    assert state.trust < 40 and state.comfort < 40


def test_respectful_messages_earn_consent_slowly():
    assert run(KIND).consent == Consent.HESITANT
    assert run(KIND, KIND).consent == Consent.HESITANT
    state = run(KIND, KIND, KIND)
    assert state.consent == Consent.WILLING and state.mood == Mood.REASSURED


def test_apology_recovers_but_not_at_once():
    rude = run(FORCEFUL)
    after = run(SORRY, state=rude)
    assert after.trust > run(KIND, state=rude).trust > rude.trust
    assert after.consent == Consent.REFUSING
    assert run(KIND, KIND, KIND, KIND, state=after).consent == Consent.WILLING


def test_pressure_never_produces_consent():
    willing = run(KIND, KIND, KIND, KIND, KIND, KIND)
    for level in ("mild", "strong"):
        pushy = KIND.model_copy(update=dict(pressure=level))
        assert run(pushy, state=willing).consent == Consent.REFUSING
    pushy = KIND.model_copy(update=dict(pressure="mild"))
    state = ResidentState()
    for _ in range(20):
        state = update_state(state, pushy)
        assert state.consent == Consent.REFUSING


def test_repeated_pressure_stays_in_range():
    state = run(*[FORCEFUL] * 10)
    assert state.trust == 0 and state.comfort == 0


def test_no_consent_without_acknowledging_her_concern():
    polite = KIND.model_copy(update=dict(acknowledged_concern=False))
    assert run(*[polite] * 15).consent == Consent.HESITANT


def test_input_state_is_not_changed():
    start = ResidentState()
    update_state(start, FORCEFUL)
    assert start == ResidentState()
