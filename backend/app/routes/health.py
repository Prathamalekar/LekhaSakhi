from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    """Docker health check and the CI start-up test."""
    return {"status": "ok"}
