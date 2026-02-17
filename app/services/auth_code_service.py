"""Auth-code (OTP) generation and verification.

Email sending is not implemented yet; this service only stores codes.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta

import bcrypt
from sqlalchemy.orm import Session

from app.models.auth_code import AuthCode


def can_issue_new_code(db: Session, email: str, min_seconds_between: int = 30) -> bool:
    """Basic throttle: avoid issuing OTPs too frequently for the same email."""
    now = datetime.utcnow()
    recent = (
        db.query(AuthCode)
        .filter(AuthCode.email == email)
        .order_by(AuthCode.created_at.desc())
        .first()
    )
    if not recent:
        return True
    delta = (now - recent.created_at).total_seconds()
    return delta >= float(min_seconds_between)


def _hash_code(code: str) -> str:
    return bcrypt.hashpw(code.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _verify_code(code: str, code_hash: str) -> bool:
    try:
        return bcrypt.checkpw(code.encode("utf-8"), code_hash.encode("utf-8"))
    except Exception:
        return False


def generate_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def create_auth_code(db: Session, email: str, ttl_minutes: int = 10) -> str:
    code = generate_code()
    now = datetime.utcnow()
    expires_at = now + timedelta(minutes=ttl_minutes)

    record = AuthCode(
        email=email,
        code_hash=_hash_code(code),
        expires_at=expires_at,
        used=False,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return code


def create_auth_code_record(db: Session, email: str, ttl_minutes: int = 10) -> tuple[str, AuthCode]:
    """Create a code and return (plain_code, record)."""
    code = generate_code()
    now = datetime.utcnow()
    expires_at = now + timedelta(minutes=ttl_minutes)

    record = AuthCode(
        email=email,
        code_hash=_hash_code(code),
        expires_at=expires_at,
        used=False,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return code, record


def verify_latest_code(db: Session, email: str, code: str) -> bool:
    now = datetime.utcnow()
    record = (
        db.query(AuthCode)
        .filter(AuthCode.email == email)
        .filter(AuthCode.used.is_(False))
        .filter(AuthCode.expires_at > now)
        .order_by(AuthCode.created_at.desc())
        .first()
    )
    if not record:
        return False

    ok = _verify_code(code, record.code_hash)
    if not ok:
        return False

    record.used = True
    db.add(record)
    db.commit()
    return True
