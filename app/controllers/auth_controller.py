"""Auth controller for user authentication."""

import secrets

from fastapi import APIRouter, Depends, HTTPException, status, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.user import User
from app.models.schemas import (
    AuthCodeRequest,
    AuthCodeVerify,
    UserLogin,
    UserCreate,
    User as UserSchema,
    TokenResponse,
    ForgotPassword,
)
from app.services.auth_code_service import create_auth_code, verify_latest_code
from app.services.auth_code_service import can_issue_new_code, create_auth_code_record
from app.services.email_service import email_is_configured, send_otp_email
from app.utils.jwt_utils import hash_password, verify_password, create_access_token, decode_token
from app.config import ACCESS_TOKEN_EXPIRE_MINUTES
from app.config import DEV_SHOW_OTP

router = APIRouter(prefix="/auth")

templates = Jinja2Templates(directory="app/templates")


@router.post("/request-code")
def request_code(payload: AuthCodeRequest, db: Session = Depends(get_db)):
    """Request an auth code for email-based login (OTP).

    For now the code is generated and stored; email sending will be added later.
    """
    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not user.is_active:
        # Avoid user enumeration
        return {"detail": "If the account exists, a code was sent"}

    if not can_issue_new_code(db, payload.email):
        return {"detail": "If the account exists, a code was sent"}

    code, record = create_auth_code_record(db, payload.email)
    try:
        if email_is_configured():
            send_otp_email(payload.email, code, purpose="Sign-in")
        elif DEV_SHOW_OTP:
            return {"detail": "Code generated", "dev_code": code}
        else:
            raise RuntimeError("Email service not configured")
    except Exception:
        # Invalidate the OTP if we couldn't deliver it
        record.used = True
        db.add(record)
        db.commit()
        if DEV_SHOW_OTP:
            return {"detail": "Code generated", "dev_code": code}
        return {"detail": "If the account exists, a code was sent"}

    return {"detail": "If the account exists, a code was sent"}


@router.post("/verify-code", response_model=TokenResponse)
def verify_code(payload: AuthCodeVerify, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid code")

    ok = verify_latest_code(db, payload.email, payload.code)
    if not ok:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid code")

    access_token = create_access_token(user.email)
    return TokenResponse(access_token=access_token, token_type="bearer", user=UserSchema.from_orm(user))

@router.post("/login", response_model=TokenResponse)
def login(login_data: UserLogin, db: Session = Depends(get_db)):
    """Login endpoint - returns JWT token."""
    # Find user by email
    user = db.query(User).filter(User.email == login_data.email).first()

    if not user or not verify_password(login_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive"
        )
    
    # Create JWT token (subject is user's email)
    access_token = create_access_token(user.email)
    
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserSchema.from_orm(user)
    )

@router.post("/register", response_model=UserSchema)
def register(user_data: UserCreate, db: Session = Depends(get_db)):
    """Register a new user."""
    # Check if user already exists
    existing_user = db.query(User).filter(
        (User.username == user_data.username) | (User.email == user_data.email)
    ).first()
    
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username or email already registered"
        )
    
    # Create new user
    hashed_password = hash_password(user_data.password)
    new_user = User(
        username=user_data.username,
        email=user_data.email,
        hashed_password=hashed_password
    )
    
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    return UserSchema.from_orm(new_user)


@router.post("/forgot-password")
def forgot_password(data: ForgotPassword, db: Session = Depends(get_db)):
    """Update a user's password identified by email."""
    user = db.query(User).filter(User.email == data.email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )

    user.hashed_password = hash_password(data.new_password)
    db.add(user)
    db.commit()
    db.refresh(user)

    return {"detail": "Password updated successfully"}


# Server-rendered UI endpoints
@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse("login_code.html", {"request": request})


@router.get("/login-password", response_class=HTMLResponse)
def login_password_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})


@router.post("/login-form", response_class=HTMLResponse)
def login_form(request: Request, email: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(password, user.hashed_password) or not user.is_active:
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "Invalid email or password"},
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    token = create_access_token(user.email)
    resp = RedirectResponse(url="/home", status_code=status.HTTP_302_FOUND)
    max_age = ACCESS_TOKEN_EXPIRE_MINUTES * 60 if ACCESS_TOKEN_EXPIRE_MINUTES else None
    resp.set_cookie("access_token", token, httponly=True, max_age=max_age, path="/")
    return resp


@router.post("/request-code-form", response_class=HTMLResponse)
def request_code_form(request: Request, email: str = Form(...), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user or not user.is_active:
        return templates.TemplateResponse(
            "login_code.html",
            {"request": request, "message": "If the account exists, a code was sent", "email": email},
        )

    if not can_issue_new_code(db, email):
        return templates.TemplateResponse(
            "login_code.html",
            {"request": request, "message": "If the account exists, a code was sent", "email": email},
        )

    code, record = create_auth_code_record(db, email)
    try:
        if email_is_configured():
            send_otp_email(email, code, purpose="Sign-in")
            return templates.TemplateResponse(
                "login_code.html",
                {"request": request, "message": "Code sent to your email.", "email": email},
            )
        if DEV_SHOW_OTP:
            return templates.TemplateResponse(
                "login_code.html",
                {"request": request, "message": "Auth code generated (dev mode).", "email": email, "dev_code": code},
            )
        raise RuntimeError("Email service not configured")
    except Exception:
        record.used = True
        db.add(record)
        db.commit()
        return templates.TemplateResponse(
            "login_code.html",
            {"request": request, "error": "Could not send email. Please try again later.", "email": email},
            status_code=status.HTTP_200_OK,
        )


@router.post("/verify-code-form")
def verify_code_form(request: Request, email: str = Form(...), code: str = Form(...), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user or not user.is_active:
        return templates.TemplateResponse("login_code.html", {"request": request, "error": "Invalid code", "email": email})

    ok = verify_latest_code(db, email, code)
    if not ok:
        return templates.TemplateResponse("login_code.html", {"request": request, "error": "Invalid code", "email": email})

    token = create_access_token(user.email)
    resp = RedirectResponse(url="/home", status_code=status.HTTP_302_FOUND)
    max_age = ACCESS_TOKEN_EXPIRE_MINUTES * 60 if ACCESS_TOKEN_EXPIRE_MINUTES else None
    resp.set_cookie("access_token", token, httponly=True, max_age=max_age, path="/")
    return resp


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    return templates.TemplateResponse("register.html", {"request": request})


@router.post("/register-form", response_class=HTMLResponse)
def register_form(request: Request, username: str = Form(...), email: str = Form(...), db: Session = Depends(get_db)):
    """Backward-compatible alias for the signup OTP request step."""
    return register_request_code_form(request=request, username=username, email=email, db=db)


@router.post("/register-request-code-form", response_class=HTMLResponse)
def register_request_code_form(request: Request, username: str = Form(...), email: str = Form(...), db: Session = Depends(get_db)):
    existing_user = db.query(User).filter((User.username == username) | (User.email == email)).first()
    if existing_user:
        return templates.TemplateResponse(
            "register.html",
            {"request": request, "error": "Username or email already registered", "username": username, "email": email},
        )

    if not can_issue_new_code(db, email):
        return templates.TemplateResponse(
            "register.html",
            {"request": request, "message": "If the email is valid, a code was sent", "username": username, "email": email},
        )

    code, record = create_auth_code_record(db, email)
    try:
        if email_is_configured():
            send_otp_email(email, code, purpose="Sign-up")
        elif not DEV_SHOW_OTP:
            raise RuntimeError("Email service not configured")
    except Exception:
        record.used = True
        db.add(record)
        db.commit()
        return templates.TemplateResponse(
            "register.html",
            {"request": request, "error": "Could not send email. Please try again later.", "username": username, "email": email},
            status_code=status.HTTP_200_OK,
        )

    resp = RedirectResponse(url="/auth/register-verify", status_code=status.HTTP_303_SEE_OTHER)
    # Store pending values server-side in cookies so fields can't be edited in the verify step.
    resp.set_cookie("pending_signup_username", username, httponly=True, max_age=60 * 15, path="/")
    resp.set_cookie("pending_signup_email", email, httponly=True, max_age=60 * 15, path="/")
    if DEV_SHOW_OTP and not email_is_configured():
        # DEV ONLY fallback when SMTP isn't configured.
        resp.set_cookie("signup_dev_code", code, httponly=True, max_age=60 * 15, path="/")
    return resp


@router.get("/register-verify", response_class=HTMLResponse)
def register_verify_page(request: Request):
    username = request.cookies.get("pending_signup_username")
    email = request.cookies.get("pending_signup_email")
    dev_code = request.cookies.get("signup_dev_code") if DEV_SHOW_OTP else None

    if not username or not email:
        return RedirectResponse(url="/auth/register", status_code=status.HTTP_302_FOUND)

    return templates.TemplateResponse(
        "verify.html",
        {"request": request, "username": username, "email": email, "dev_code": dev_code, "message": "Enter the code sent to your email."},
    )


@router.post("/register-verify-form")
def register_verify_form(
    request: Request,
    # Values are displayed in the form, but we take source-of-truth from cookies.
    username: str = Form(None),
    email: str = Form(None),
    code: str = Form(...),
    db: Session = Depends(get_db),
):
    pending_username = request.cookies.get("pending_signup_username")
    pending_email = request.cookies.get("pending_signup_email")
    if not pending_username or not pending_email:
        return RedirectResponse(url="/auth/register", status_code=status.HTTP_302_FOUND)

    existing_user = db.query(User).filter((User.username == pending_username) | (User.email == pending_email)).first()
    if existing_user:
        return templates.TemplateResponse(
            "verify.html",
            {"request": request, "error": "Username or email already registered", "username": pending_username, "email": pending_email},
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    ok = verify_latest_code(db, pending_email, code)
    if not ok:
        return templates.TemplateResponse(
            "verify.html",
            {"request": request, "error": "Invalid or expired code", "username": pending_username, "email": pending_email},
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    # Passwordless accounts still need a stored hash because the DB column is non-null.
    # Generate a strong random secret and hash it; login is expected to be OTP-based.
    random_secret = secrets.token_urlsafe(48)
    new_user = User(username=pending_username, email=pending_email, hashed_password=hash_password(random_secret))
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    token = create_access_token(new_user.email)
    resp = RedirectResponse(url="/home", status_code=status.HTTP_302_FOUND)
    max_age = ACCESS_TOKEN_EXPIRE_MINUTES * 60 if ACCESS_TOKEN_EXPIRE_MINUTES else None
    resp.set_cookie("access_token", token, httponly=True, max_age=max_age, path="/")
    resp.delete_cookie("pending_signup_username", path="/")
    resp.delete_cookie("pending_signup_email", path="/")
    resp.delete_cookie("signup_dev_code", path="/")
    return resp


@router.get("/forgot-password", response_class=HTMLResponse)
def forgot_password_page(request: Request):
    return templates.TemplateResponse("forgot_password.html", {"request": request})


@router.post("/forgot-password-form", response_class=HTMLResponse)
def forgot_password_form(request: Request, email: str = Form(...), new_password: str = Form(...), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        return templates.TemplateResponse("forgot_password.html", {"request": request, "error": "User not found"})

    user.hashed_password = hash_password(new_password)
    db.add(user)
    db.commit()
    db.refresh(user)

    return templates.TemplateResponse("login.html", {"request": request, "message": "Password updated successfully. Please login."})


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    """Simple dashboard that requires a valid access token cookie."""
    token = request.cookies.get("access_token")
    if not token:
        return RedirectResponse(url="/auth/login")

    subject = decode_token(token)
    if not subject:
        # invalid token
        resp = RedirectResponse(url="/auth/login")
        resp.delete_cookie("access_token", path="/")
        return resp

    user = db.query(User).filter(User.email == subject).first()
    if not user:
        resp = RedirectResponse(url="/auth/login")
        resp.delete_cookie("access_token", path="/")
        return resp

    return RedirectResponse(url="/home")


@router.get("/logout")
def logout():
    resp = RedirectResponse(url="/auth/login")
    resp.delete_cookie("access_token", path="/")
    return resp

