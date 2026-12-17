from app.models.student import Student
from app.models.user import User
from app.schemas.auth import UserProfileResponse


def build_user_profile(user: User, student: Student | None = None) -> UserProfileResponse:
    s = student if student is not None else (user.student if user.role == "STUDENT" else None)
    return UserProfileResponse(
        id=user.id,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        usn=s.usn if s else None,
        full_name=s.full_name if s else None,
        department_name=s.department.name if s and s.department else None,
        department_code=s.department.code if s and s.department else None,
        semester=s.semester if s else None,
        section=s.section if s else None,
        enrollment_status=s.enrollment_status if s else None,
    )
