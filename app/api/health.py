"""Health check endpoint."""

from fastapi import APIRouter

router = APIRouter()


@router.get("/health", summary="Health check", tags=["health"])
def health_check() -> dict[str, str]:
    """Return a simple status indicator.

    Kubernetes and other orchestrators can use this endpoint to verify
    the service is alive. It does not perform any expensive checks.
    """
    return {"status": "ok"}