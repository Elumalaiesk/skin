"""Project UI: create, view, export PDF."""

from __future__ import annotations

import os
from io import BytesIO

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from fpdf import FPDF
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.project_model import Project
from app.services.pipeline_runner import run_pipeline_for_image_path
from app.utils.auth_cookie import get_current_user_or_redirect
from app.utils.storage import save_project_upload


def _parse_pipeline_notes(notes: str | None) -> dict:
    meta: dict[str, object] = {}
    if not notes:
        return meta

    parts = [p.strip() for p in notes.split(";") if p.strip()]
    for part in parts:
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        meta[k.strip()] = v.strip()

    # Parse label_counts into a nicer list
    raw_counts = meta.get("label_counts")
    if isinstance(raw_counts, str) and raw_counts:
        counts = []
        for item in raw_counts.split(","):
            item = item.strip()
            if not item or ":" not in item:
                continue
            label, count = item.split(":", 1)
            label = label.strip()
            try:
                count_i = int(count.strip())
            except Exception:
                continue
            counts.append({"label": label, "count": count_i})
        meta["label_counts_list"] = counts
    return meta


def _safe_remove(path: str | None) -> None:
    if not path:
        return
    try:
        if os.path.exists(path):
            os.remove(path)
    except Exception:
        return


router = APIRouter(prefix="/projects")
templates = Jinja2Templates(directory="app/templates")


@router.get("/new", response_class=HTMLResponse)
def new_project_page(request: Request, db: Session = Depends(get_db)):
    user, redirect = get_current_user_or_redirect(request, db)
    if redirect:
        return redirect
    return templates.TemplateResponse("project_new.html", {"request": request, "user": user})


@router.post("/new")
async def create_project(
    request: Request,
    project_name: str = Form(...),
    person_name: str = Form(...),
    image: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    user, redirect = get_current_user_or_redirect(request, db)
    if redirect:
        return redirect

    project = Project(user_id=user.id, project_name=project_name, person_name=person_name)
    db.add(project)
    db.commit()
    db.refresh(project)

    image_abs, image_rel = await save_project_upload(user.id, project.id, image)
    project.original_image_path = image_rel

    pipeline_out = run_pipeline_for_image_path(image_abs, project.id)
    project.mask_image_path = pipeline_out.mask_rel
    project.overlay_image_path = pipeline_out.overlay_rel
    project.prediction = pipeline_out.prediction
    project.confidence = pipeline_out.confidence
    project.report_text = pipeline_out.report_text
    project.pipeline_notes = pipeline_out.notes

    db.add(project)
    db.commit()
    db.refresh(project)

    return RedirectResponse(url=f"/projects/{project.id}", status_code=302)


@router.get("/{project_id}", response_class=HTMLResponse)
def view_project(project_id: int, request: Request, db: Session = Depends(get_db)):
    user, redirect = get_current_user_or_redirect(request, db)
    if redirect:
        return redirect

    project = db.query(Project).filter(Project.id == project_id).filter(Project.user_id == user.id).first()
    if not project:
        return RedirectResponse(url="/home")

    report_meta = _parse_pipeline_notes(project.pipeline_notes)
    resp = templates.TemplateResponse(
        "project_view.html",
        {"request": request, "user": user, "project": project, "report_meta": report_meta},
    )

    # Update last_viewed cookie
    existing = request.cookies.get("last_viewed", "")
    ids = [p.strip() for p in existing.split(",") if p.strip().isdigit()]
    ids = [str(project_id)] + [i for i in ids if i != str(project_id)]
    ids = ids[:5]
    resp.set_cookie("last_viewed", ",".join(ids), max_age=60 * 60 * 24 * 30, path="/")
    return resp


@router.get("/{project_id}/export-pdf")
def export_pdf(project_id: int, request: Request, db: Session = Depends(get_db)):
    user, redirect = get_current_user_or_redirect(request, db)
    if redirect:
        return redirect

    project = db.query(Project).filter(Project.id == project_id).filter(Project.user_id == user.id).first()
    if not project:
        return RedirectResponse(url="/home")

    report_meta = _parse_pipeline_notes(project.pipeline_notes)

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "Skin AI Platform - Project Report", ln=True)

    pdf.set_font("Helvetica", size=11)
    pdf.ln(2)
    pdf.multi_cell(0, 6, f"Project: {project.project_name}\nPerson: {project.person_name}\nUser: {user.email}")

    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "Prediction", ln=True)
    pdf.set_font("Helvetica", size=11)
    pdf.multi_cell(0, 6, f"{project.prediction or '-'}\nConfidence: {project.confidence if project.confidence is not None else '-'}")

    if report_meta:
        top_label = report_meta.get("top_label")
        instances = report_meta.get("instances")
        counts = report_meta.get("label_counts")
        pdf.ln(2)
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "Model details", ln=True)
        pdf.set_font("Helvetica", size=11)
        lines = []
        if top_label:
            lines.append(f"Top label: {top_label}")
        if instances:
            lines.append(f"Instances: {instances}")
        if counts:
            lines.append(f"Label counts: {counts}")
        if lines:
            pdf.multi_cell(0, 6, "\n".join(lines))

    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "Report", ln=True)
    pdf.set_font("Helvetica", size=11)
    pdf.multi_cell(0, 6, project.report_text or "-")

    out = BytesIO(pdf.output(dest="S").encode("latin-1"))
    filename = f"project_{project.id}_report.pdf"
    return StreamingResponse(out, media_type="application/pdf", headers={"Content-Disposition": f"attachment; filename={filename}"})


@router.post("/{project_id}/run-ai")
def run_ai_again(project_id: int, request: Request, db: Session = Depends(get_db)):
    user, redirect = get_current_user_or_redirect(request, db)
    if redirect:
        return redirect

    project = db.query(Project).filter(Project.id == project_id).filter(Project.user_id == user.id).first()
    if not project or not project.original_image_path:
        return RedirectResponse(url="/home")

    # Convert stored /static-relative to abs filesystem path
    static_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "static"))
    image_abs = os.path.join(static_root, project.original_image_path.replace("/", os.sep))

    pipeline_out = run_pipeline_for_image_path(image_abs, project.id)

    project.mask_image_path = pipeline_out.mask_rel
    project.overlay_image_path = pipeline_out.overlay_rel
    project.prediction = pipeline_out.prediction
    project.confidence = pipeline_out.confidence
    project.report_text = pipeline_out.report_text
    project.pipeline_notes = pipeline_out.notes
    db.add(project)
    db.commit()

    return RedirectResponse(url=f"/projects/{project.id}", status_code=302)


@router.post("/{project_id}/delete")
def delete_project(project_id: int, request: Request, db: Session = Depends(get_db)):
    user, redirect = get_current_user_or_redirect(request, db)
    if redirect:
        return redirect

    project = db.query(Project).filter(Project.id == project_id).filter(Project.user_id == user.id).first()
    if not project:
        return RedirectResponse(url="/home")

    static_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "static"))

    def abs_from_rel(rel: str | None) -> str | None:
        if not rel:
            return None
        return os.path.join(static_root, rel.replace("/", os.sep))

    _safe_remove(abs_from_rel(project.original_image_path))
    _safe_remove(abs_from_rel(project.mask_image_path))
    _safe_remove(abs_from_rel(project.overlay_image_path))

    db.delete(project)
    db.commit()

    return RedirectResponse(url="/home", status_code=302)


@router.get("/{project_id}/delete", response_class=HTMLResponse)
def delete_project_page(project_id: int, request: Request, db: Session = Depends(get_db)):
    user, redirect = get_current_user_or_redirect(request, db)
    if redirect:
        return redirect

    project = db.query(Project).filter(Project.id == project_id).filter(Project.user_id == user.id).first()
    if not project:
        return RedirectResponse(url="/home", status_code=302)

    return templates.TemplateResponse("project_delete.html", {"request": request, "user": user, "project": project})
