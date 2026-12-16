from typing import Annotated

from fastapi import Header, HTTPException, status

from app.core.config import settings


def require_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    if not settings.api_access_token:
        return
    if x_api_key != settings.api_access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid API key is required.",
        )


def get_request_actor(x_analyst_name: Annotated[str | None, Header()] = None) -> str:
    return x_analyst_name.strip() if x_analyst_name and x_analyst_name.strip() else "system"
