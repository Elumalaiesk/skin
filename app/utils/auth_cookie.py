"""Helpers for cookie-based auth for server-rendered pages."""

from typing import Optional, Tuple

from fastapi import Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.models.user import User
from app.utils.jwt_utils import decode_token


def get_current_user_or_redirect(request: Request, db: Session) -> Tuple[Optional[User], Optional[RedirectResponse]]:
    token = request.cookies.get("access_token")
    if not token:
        return None, RedirectResponse(url="/auth/login")

    subject = decode_token(token)
    if not subject:
        resp = RedirectResponse(url="/auth/login")
        resp.delete_cookie("access_token", path="/")
        return None, resp

    user = db.query(User).filter(User.email == subject).first()
    if not user:
        resp = RedirectResponse(url="/auth/login")
        resp.delete_cookie("access_token", path="/")
        return None, resp

    if not user.is_active:
        resp = RedirectResponse(url="/auth/login")
        resp.delete_cookie("access_token", path="/")
        return None, resp

    return user, None
