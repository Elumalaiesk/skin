"""Inference endpoints."""
from fastapi import APIRouter, UploadFile, File

router = APIRouter(prefix="/inference")

@router.post("/run")
def run_inference(file: UploadFile = File(...)):
    return {"message": "inference stub"}
