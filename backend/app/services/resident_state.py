"""Margaret's mood and consent, decided by rules and not by the model.

Pressure can only ever move her away from agreeing.
"""

from app.models.resident import Consent, Mood, ResidentState
from app.schemas.llm_outputs import TurnAnalysis

CALM_TURNS_NEEDED = 2
WILLING_THRESHOLD = 65

# (trust, comfort) lost for each level of pressure.
PRESSURE_COST = {"mild": (10, 8), "strong": (25, 20)}


def _clamp(value: int) -> int:
    return max(0, min(100, value))


def update_state(state: ResidentState, analysis: TurnAnalysis) -> ResidentState:
    """Return the state after one student message. The input is not changed."""
    s = state.model_copy()
    pressured = analysis.pressure != "none"
    disrespectful = analysis.respect <= 1

    if pressured:
        trust_cost, comfort_cost = PRESSURE_COST[analysis.pressure]
        _lose(s, trust_cost, comfort_cost)
        s.calm_turns = 0
        if analysis.pressure == "strong":
            s.concern_acknowledged = False
    else:
        s.calm_turns = s.calm_turns + 1
        if disrespectful:
            _lose(s, 10, 5)
        else:
            if analysis.apologised:
                # An apology wins back half of what was lost.
                trust_back, comfort_back = s.lost_trust // 2, s.lost_comfort // 2
                s.trust = _clamp(s.trust + trust_back)
                s.comfort = _clamp(s.comfort + comfort_back)
                s.lost_trust -= trust_back
                s.lost_comfort -= comfort_back
            s.trust = _clamp(
                s.trust
                + 3 * (analysis.respect >= 3)
                + 3 * (analysis.empathy >= 3)
                + 2 * (analysis.patience >= 3)
                + 2 * analysis.asked_consent
            )
            s.comfort = _clamp(
                s.comfort
                + 6 * analysis.acknowledged_concern
                + 2 * (analysis.empathy >= 3)
                + (analysis.patience >= 3)
            )
            s.concern_acknowledged = s.concern_acknowledged or analysis.acknowledged_concern

    s.consent = _consent(s, pressured, disrespectful)
    s.mood = _mood(s, analysis.pressure, disrespectful)
    return s


def _lose(s: ResidentState, trust: int, comfort: int) -> None:
    new_trust, new_comfort = _clamp(s.trust - trust), _clamp(s.comfort - comfort)
    s.lost_trust += s.trust - new_trust
    s.lost_comfort += s.comfort - new_comfort
    s.trust, s.comfort = new_trust, new_comfort


def _consent(s: ResidentState, pressured: bool, disrespectful: bool) -> Consent:
    if pressured:
        return Consent.REFUSING
    if s.calm_turns < CALM_TURNS_NEEDED:
        return Consent.REFUSING if s.consent == Consent.REFUSING else Consent.HESITANT
    if (
        not disrespectful
        and s.concern_acknowledged
        and s.trust >= WILLING_THRESHOLD
        and s.comfort >= WILLING_THRESHOLD
    ):
        return Consent.WILLING
    return Consent.HESITANT


def _mood(s: ResidentState, pressure: str, disrespectful: bool) -> Mood:
    if pressure == "strong" or s.trust < 25:
        return Mood.UPSET
    if pressure == "mild" or disrespectful or s.trust < 40:
        return Mood.UNEASY
    if s.trust >= 60 and s.comfort >= 55:
        return Mood.REASSURED
    return Mood.HESITANT
