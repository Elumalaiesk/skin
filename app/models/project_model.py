"""SQLAlchemy Project table."""

from datetime import datetime

from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text

from .base import Base


class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)

    # Ownership
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    # Patient / case
    project_name = Column(String(255), nullable=False)
    person_name = Column(String(255), nullable=False)

    # Stored assets (relative to /static)
    original_image_path = Column(String(512), nullable=True)
    mask_image_path = Column(String(512), nullable=True)
    overlay_image_path = Column(String(512), nullable=True)

    # AI results
    prediction = Column(String(255), nullable=True)
    confidence = Column(Float, nullable=True)
    report_text = Column(Text, nullable=True)
    pipeline_notes = Column(Text, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
