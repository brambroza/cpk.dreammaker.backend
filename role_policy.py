"""Central role policy for Dreamaker JSON APIs.

R0001: system administrator
R0002: sales provider
R0003: company administrator
R0004: company employee / driver
"""

from functools import wraps

from flask import g, jsonify


SYSTEM_ADMIN = "R0001"
SALES = "R0002"
COMPANY_ADMIN = "R0003"
EMPLOYEE = "R0004"

KNOWN_ROLES = (SYSTEM_ADMIN, SALES, COMPANY_ADMIN, EMPLOYEE)
COMPANY_MANAGERS = (SYSTEM_ADMIN, SALES, COMPANY_ADMIN)


def require_roles(*roles):
    """Require one of ``roles`` after ``@require_jwt`` has populated ``g.jwt``."""
    allowed = frozenset(roles)

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            payload = getattr(g, "jwt", {}) or {}
            if payload.get("user_role") not in allowed:
                return jsonify(message="Forbidden"), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def allowed_company_ids(db, role, user_id):
    """Return None for unrestricted access, otherwise accessible company ids."""
    if role == SYSTEM_ADMIN:
        return None
    if role == SALES:
        rows = db.DB_SELECT(
            "SELECT company_id FROM company WHERE company_user_salse_provider=%s",
            (user_id,),
        )
        return [row["company_id"] for row in rows]
    if role in (COMPANY_ADMIN, EMPLOYEE):
        ids = []
        user = db.DB_SELECT_ONE(
            "SELECT user_company_id FROM user WHERE user_id=%s",
            (user_id,),
        )
        if user and user.get("user_company_id"):
            ids.append(user["user_company_id"])
        if role == COMPANY_ADMIN:
            rows = db.DB_SELECT(
                "SELECT company_id FROM company WHERE company_username_id=%s",
                (user_id,),
            )
            ids.extend(row["company_id"] for row in rows)
        return list(dict.fromkeys(str(value).strip() for value in ids if value))
    return []


def can_assign_user_role(actor_role, target_role):
    if actor_role == SYSTEM_ADMIN:
        return target_role in KNOWN_ROLES
    if actor_role == COMPANY_ADMIN:
        return target_role == EMPLOYEE
    return False
