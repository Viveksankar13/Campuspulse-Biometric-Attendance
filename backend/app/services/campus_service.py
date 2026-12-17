from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.campus_settings import CampusSettings

settings = get_settings()


async def get_or_create_campus_settings(db: AsyncSession) -> CampusSettings:
    result = await db.execute(select(CampusSettings).limit(1))
    campus = result.scalar_one_or_none()
    if campus is None:
        campus = CampusSettings(
            campus_name=settings.DEFAULT_CAMPUS_NAME,
            latitude=settings.DEFAULT_CAMPUS_LATITUDE,
            longitude=settings.DEFAULT_CAMPUS_LONGITUDE,
            permitted_radius=settings.DEFAULT_CAMPUS_RADIUS_METERS,
            max_gps_accuracy=settings.DEFAULT_MAX_GPS_ACCURACY_METERS,
            max_location_age_seconds=120,
            require_biometric_on_attendance=True,
            allow_check_out_outside_geofence=False,
            timezone=settings.DEFAULT_TIMEZONE,
        )
        db.add(campus)
        await db.commit()
        await db.refresh(campus)
    return campus
