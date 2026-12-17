import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


class CampusSettings(Base):
    __tablename__ = "campus_settings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    campus_name: Mapped[str] = mapped_column(String(150), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    permitted_radius: Mapped[float] = mapped_column(Float, nullable=False, default=150.0)
    max_gps_accuracy: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    max_location_age_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    require_biometric_on_attendance: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    require_gps_on_attendance: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    allow_check_out_outside_geofence: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Kolkata")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
