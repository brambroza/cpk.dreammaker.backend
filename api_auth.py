# -*- coding: utf-8 -*-
import os
import jwt
from functools import wraps
from flask import request, jsonify, g
from role_policy import KNOWN_ROLES

JWT_SECRET = os.environ.get("JWT_SECRET", "dev_secret_change_me_please_use_32plus_chars")
JWT_ALG = "HS256"

def decode_token(token):
    return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])

def require_jwt(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return jsonify(message="Missing token"), 401
        token = auth.split(" ", 1)[1].strip()
        if not token:
            return jsonify(message="Missing token"), 401
        try:
            payload = decode_token(token)
        except Exception:
            return jsonify(message="Invalid token"), 401
        if payload.get("user_role") not in KNOWN_ROLES:
            return jsonify(message="Forbidden"), 403
        g.jwt = payload
        return fn(*args, **kwargs)
    return wrapper
