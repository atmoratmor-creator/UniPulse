import hmac
import os
import secrets
import time
from pathlib import Path
from threading import Lock

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

COOKIE = "unipulse_admin"
SESSION_SECONDS = 8 * 60 * 60
DATA = Path(os.environ.get("UNIPULSE_DATA", Path(__file__).resolve().parents[1] / ".data"))
router = APIRouter(prefix="/api/admin")
password_lock = Lock()
ROLES = {
    "admin": "Администратор",
    "it": "ИТ-служба",
    "social": "Социальная и воспитательная работа",
    "academic": "Учебная часть",
    "dean": "Деканат",
    "operations": "Эксплуатация и обслуживание",
    "finance": "Финансовая служба",
}


def staff_passwords():
    path = DATA / "staff-access.txt"
    with password_lock:
        values = {}
        if path.is_file():
            values.update(line.split("=", 1) for line in path.read_text(encoding="utf-8").splitlines() if "=" in line)
        if any(role not in values for role in ROLES):
            for role in ROLES:
                if role not in values:
                    values[role] = secrets.token_urlsafe(16)
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".tmp")
            temporary.write_text("".join(f"{role}={values[role]}\n" for role in ROLES), encoding="utf-8")
            temporary.replace(path)
    if secret := os.environ.get("UNIPULSE_ADMIN_PASSWORD"):
        values["admin"] = secret
    return values


def signature(payload, password):
    return hmac.new(password.encode("utf-8"), ("unipulse-admin:" + payload).encode("ascii"), "sha256").hexdigest()


def staff_role(request):
    parts = request.cookies.get(COOKIE, "").split(".")
    if len(parts) != 3:
        return None
    role, expires, signed = parts
    if (role not in ROLES or not expires.isascii() or not expires.isdigit() or len(expires) > 12
            or int(expires) <= time.time()):
        return None
    expected = signature(f"{role}.{expires}", staff_passwords()[role])
    return role if hmac.compare_digest(expected.encode("ascii"), signed.encode("utf-8")) else None


def require_staff(request: Request):
    role = staff_role(request)
    if role is None:
        raise HTTPException(401, "Войдите в кабинет сотрудника.")
    return role


def require_admin(request: Request):
    if require_staff(request) != "admin":
        raise HTTPException(403, "Эта операция доступна администратору.")


class Credentials(BaseModel):
    password: str = Field(max_length=256)
    role: str = "admin"


@router.get("/session")
def session(request: Request):
    role = staff_role(request)
    return {"authenticated": bool(role), "role": role, "roles": ROLES}


@router.post("/login")
def login(credentials: Credentials, request: Request, response: Response):
    role = credentials.role
    password = staff_passwords().get(role)
    if password is None or not hmac.compare_digest(credentials.password.encode("utf-8"), password.encode("utf-8")):
        raise HTTPException(401, "Неверный пароль.")
    payload = f"{role}.{int(time.time()) + SESSION_SECONDS}"
    response.set_cookie(COOKIE, f"{payload}.{signature(payload, password)}", max_age=SESSION_SECONDS,
                        httponly=True, secure=request.url.scheme == "https", samesite="strict")
    return {"authenticated": True, "role": role, "roles": ROLES}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE)
    return {"authenticated": False}
