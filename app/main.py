"""FastAPI entry point."""
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from app.controllers.auth_controller import router as auth_router
from app.controllers.ui_controller import router as ui_router
from app.controllers.project_ui_controller import router as project_ui_router
from app.database import init_db

app = FastAPI()

# Static assets for server-rendered UI
app.mount("/static", StaticFiles(directory="app/static"), name="static")

@app.on_event("startup")
def startup_event():
    """Initialize database on startup."""
    try:
        init_db()
    except Exception as e:
        print(f"Database initialization failed: {e}")
        print("API will still run, but database operations will fail.")

# Include routers
app.include_router(auth_router)
app.include_router(ui_router)
app.include_router(project_ui_router)

@app.get("/")
def read_root():
    return RedirectResponse(url="/home")



