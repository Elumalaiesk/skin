"""Project controller stubs."""
from fastapi import APIRouter

router = APIRouter(prefix="/projects")

@router.get("/")
def list_projects():
    return []

@router.post("/")
def create_project():
    return {"message": "create project stub"}
