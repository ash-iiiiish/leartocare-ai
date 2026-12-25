"""Loads persona files once at startup. A new persona is a new JSON file."""

from pathlib import Path

from app.core.exceptions import UnknownPersonaError
from app.models.resident import Persona

PERSONA_DIR = Path(__file__).resolve().parents[1] / "personas"


class PersonaRegistry:
    def __init__(self, directory: Path = PERSONA_DIR):
        personas = (
            Persona.model_validate_json(p.read_text(encoding="utf-8"))
            for p in sorted(directory.glob("*.json"))
        )
        self._personas = {p.id: p for p in personas}

    def get(self, persona_id: str) -> Persona:
        try:
            return self._personas[persona_id]
        except KeyError:
            raise UnknownPersonaError() from None
