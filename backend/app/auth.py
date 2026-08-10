from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Response

from app.config import cookie_secure, session_ttl_hours
from app.repositories import user_for_session
from app.security import token_fingerprint

SESSION_COOKIE = "expense_session"


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=session_ttl_hours() * 3600,
        httponly=True,
        secure=cookie_secure(),
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


def current_user(
    expense_session: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> dict:
    user = user_for_session(token_fingerprint(expense_session)) if expense_session else None
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue")
    return user


CurrentUser = Annotated[dict, Depends(current_user)]
