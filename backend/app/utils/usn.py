import re

USN_PATTERN = re.compile(r"^[A-Z0-9]{5,24}$")


def normalize_usn(usn: str) -> str:
    return re.sub(r"\s+", "", usn).upper()


def is_valid_usn(usn: str) -> bool:
    return bool(USN_PATTERN.match(normalize_usn(usn)))
