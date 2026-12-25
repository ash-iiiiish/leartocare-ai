from fastapi import APIRouter

from app.api.deps import SettingsDep
from app.schemas.responses import HealthOut

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthOut)
async def health(settings: SettingsDep) -> HealthOut:
    return HealthOut(
        status="ok",
        llm_provider=settings.llm_provider,
        llm_configured=settings.llm_configured,
    )
