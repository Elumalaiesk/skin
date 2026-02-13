"""Server-rendered UI (home, history) for the skin cancer detection platform."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.project_model import Project
from app.utils.auth_cookie import get_current_user_or_redirect


router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


@router.get("/home", response_class=HTMLResponse)
def home(request: Request, db: Session = Depends(get_db)):
    user, redirect = get_current_user_or_redirect(request, db)
    if redirect:
        return redirect

    recent_projects = (
        db.query(Project)
        .filter(Project.user_id == user.id)
        .order_by(Project.created_at.desc())
        .limit(10)
        .all()
    )

    last_viewed_ids = []
    raw = request.cookies.get("last_viewed", "")
    if raw:
        for part in raw.split(","):
            part = part.strip()
            if part.isdigit():
                last_viewed_ids.append(int(part))
    last_viewed_ids = list(dict.fromkeys(last_viewed_ids))[:5]

    last_viewed_projects = []
    if last_viewed_ids:
        last_viewed_projects = (
            db.query(Project)
            .filter(Project.user_id == user.id)
            .filter(Project.id.in_(last_viewed_ids))
            .all()
        )
        last_viewed_projects.sort(key=lambda p: last_viewed_ids.index(p.id))

    return templates.TemplateResponse(
        "home.html",
        {
            "request": request,
            "user": user,
            "recent_projects": recent_projects,
            "last_viewed_projects": last_viewed_projects,
        },
    )


@router.get("/history", response_class=HTMLResponse)
def history(request: Request, db: Session = Depends(get_db)):
    user, redirect = get_current_user_or_redirect(request, db)
    if redirect:
        return redirect

    projects = (
        db.query(Project)
        .filter(Project.user_id == user.id)
        .order_by(Project.created_at.desc())
        .all()
    )

    return templates.TemplateResponse(
        "history.html",
        {
            "request": request,
            "user": user,
            "projects": projects,
        },
    )
