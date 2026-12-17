import math
from dataclasses import dataclass
from datetime import datetime, timezone


EARTH_RADIUS_METERS = 6_371_000.0


def haversine_distance_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_METERS * c


@dataclass(frozen=True)
class GeofenceValidationResult:
    valid: bool
    distance_meters: float
    code: str
    message: str


def validate_gps_against_campus(
    *,
    latitude: float,
    longitude: float,
    accuracy_meters: float,
    captured_at: datetime,
    campus_latitude: float,
    campus_longitude: float,
    permitted_radius_meters: float,
    max_gps_accuracy_meters: float,
    max_location_age_seconds: int = 120,
    now_utc: datetime | None = None,
) -> GeofenceValidationResult:
    if not (-90.0 <= latitude <= 90.0) or not (-180.0 <= longitude <= 180.0):
        return GeofenceValidationResult(
            valid=False,
            distance_meters=-1.0,
            code="INVALID_COORDINATES",
            message="GPS coordinates are out of valid latitude/longitude bounds.",
        )

    if math.isnan(latitude) or math.isnan(longitude) or math.isnan(accuracy_meters):
        return GeofenceValidationResult(
            valid=False,
            distance_meters=-1.0,
            code="INVALID_COORDINATES",
            message="GPS coordinates contain invalid numbers.",
        )

    if accuracy_meters <= 0:
        return GeofenceValidationResult(
            valid=False,
            distance_meters=-1.0,
            code="INVALID_GPS_ACCURACY",
            message="GPS accuracy must be a positive number.",
        )

    if accuracy_meters > max_gps_accuracy_meters:
        return GeofenceValidationResult(
            valid=False,
            distance_meters=-1.0,
            code="GPS_INACCURATE",
            message=(
                f"GPS accuracy ({accuracy_meters:.1f}m) exceeds maximum allowed "
                f"({max_gps_accuracy_meters:.1f}m). Move to an open area and retry."
            ),
        )

    current = now_utc or datetime.now(timezone.utc)
    captured_utc = captured_at if captured_at.tzinfo else captured_at.replace(tzinfo=timezone.utc)
    age_seconds = (current - captured_utc).total_seconds()
    if age_seconds > max_location_age_seconds or age_seconds < -30:
        return GeofenceValidationResult(
            valid=False,
            distance_meters=-1.0,
            code="STALE_LOCATION",
            message="Location reading is stale or has an invalid timestamp. Please refresh GPS.",
        )

    distance = haversine_distance_meters(latitude, longitude, campus_latitude, campus_longitude)
    if distance > permitted_radius_meters:
        return GeofenceValidationResult(
            valid=False,
            distance_meters=round(distance, 2),
            code="OUTSIDE_GEOFENCE",
            message=(
                f"You are {distance:.1f}m away from campus. Attendance requires being within "
                f"{permitted_radius_meters:.0f}m."
            ),
        )

    return GeofenceValidationResult(
        valid=True,
        distance_meters=round(distance, 2),
        code="INSIDE_GEOFENCE",
        message=f"Campus location verified ({distance:.1f}m from campus center).",
    )
