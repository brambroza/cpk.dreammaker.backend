# -*- coding: utf-8 -*-
"""
@author: BankWC
"""

import hashlib
import os
import datetime
import jwt

from flask import (
                   Blueprint,
                   request,
                   render_template,
                   redirect,
                   session,
                   jsonify
                   )
 
from DBSQL_CONNECT import CONNECTTOR_MYSQL
from role_policy import KNOWN_ROLES
import time, logging

logger = logging.getLogger(__name__)

DBCONNECT = CONNECTTOR_MYSQL()
login_app = Blueprint('login_app', __name__)

import rsa
import base64

JWT_SECRET = os.environ.get("JWT_SECRET", "dev_secret_change_me_please_use_32plus_chars")
JWT_ALG = "HS256"
JWT_EXP_MIN = int(os.environ.get("JWT_EXP_MIN", "720"))

def create_token(user):
    exp = datetime.datetime.utcnow() + datetime.timedelta(minutes=JWT_EXP_MIN)
    payload = {
        "user_id": user["user_id"],
        "user_role": user["user_role"],
        "user_name": user["user_username"],
        "exp": exp
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALG)

def loadKeys():
    with open('publicKey.pem', 'rb') as p:
        publicKey = rsa.PublicKey.load_pkcs1(p.read())
    with open('privateKey.pem', 'rb') as p:
        privateKey = rsa.PrivateKey.load_pkcs1(p.read())
    return privateKey, publicKey

def encode_f(msg):
    Private_key, Public_key = loadKeys()
    message = msg
    encMessage = rsa.encrypt(message.encode(),
                              Public_key)

    base64_bytes = base64.b64encode(encMessage)
    base64_string_encode = base64_bytes.decode("ascii")

    return base64_string_encode

def decode_f(msg):
    Private_key, Public_key = loadKeys()
    base64_bytes = msg.encode("ascii")

    base64_string_decode = base64.b64decode(base64_bytes)
    base64_bytes_decode = base64_string_decode

    decMessage = rsa.decrypt(base64_bytes_decode, Private_key).decode()

    return decMessage

@login_app.route('/login', methods=["GET", "POST"])
def login_func():
    if request.method == "GET":
        if 'user_name' in session:
            return redirect('/dashboard')
        return render_template('login.html', Status="")

    # POST
    username = (request.form.get('Username') or '').strip()
    password = request.form.get('Password') or ''

    if not username or not password:
        return render_template('login.html', Status="กรุณากรอกชื่อผู้ใช้และรหัสผ่าน")

    is_email = '@' in username

    # ดึงเฉพาะฟิลด์ที่ใช้จริง + LIMIT 1
    if is_email:
        sql = """
            SELECT user_password, user_username, user_id, user_pic, user_role
            FROM `user`
            WHERE user_commission != 'Inactive'
              AND user_email = %s
            LIMIT 1
        """
    else:
        sql = """
            SELECT user_password, user_username, user_id, user_pic, user_role
            FROM `user`
            WHERE user_commission != 'Inactive'
              AND user_username = %s
            LIMIT 1
        """
    t0 = time.perf_counter()
    user = DBCONNECT.DB_SELECT_ONE(sql, (username,))
    t1 = time.perf_counter()

    if not user:
        return render_template('login.html', Status="ไม่มีชื่อผู้ใช้ หรือ email ในระบบ")

    try:
        plain_pw = decode_f(user["user_password"])
        t2 = time.perf_counter()
        logger.warning("login timing: db=%.1fms decrypt=%.1fms",
               (t1-t0)*1000, (t2-t1)*1000)
    except Exception:
        return render_template('login.html', Status="ระบบรหัสผ่านมีปัญหา กรุณาติดต่อผู้ดูแล")

    if password != plain_pw:
        return render_template('login.html', Status="รหัสผ่านไม่ถูกต้อง")

    # login success
    session['user_name'] = user['user_username']
    session['user_role'] = user['user_role']
    session['user_id']   = user['user_id']
    session['user_pic']  = user['user_pic']
    session['logged_in'] = True
    session.permanent = True

    return redirect('/dashboard')

@login_app.route('/api/auth/login', methods=["POST"])
def api_login():

    data = request.get_json(silent=True) or {}
    username = (data.get('username') or '').strip()
    password = data.get('password') or ''

    if not username or not password:
        return jsonify(message="กรุณากรอกชื่อผู้ใช้และรหัสผ่าน"), 400

    is_email = '@' in username
    if is_email:
        sql = """
            SELECT user_password, user_username, user_id, user_pic, user_role
            FROM `user`
            WHERE user_commission != 'Inactive'
              AND user_email = %s
            LIMIT 1
        """
    else:
        sql = """
            SELECT user_password, user_username, user_id, user_pic, user_role
            FROM `user`
            WHERE user_commission != 'Inactive'
              AND user_username = %s
            LIMIT 1
        """

    user = DBCONNECT.DB_SELECT_ONE(sql, (username,))
    if not user:
        return jsonify(message="ไม่มีชื่อผู้ใช้ หรือ email ในระบบ"), 401

    try:
        plain_pw = decode_f(user["user_password"])
    except Exception:
        return jsonify(message="ระบบรหัสผ่านมีปัญหา กรุณาติดต่อผู้ดูแล"), 500

    if password != plain_pw:
        return jsonify(message="รหัสผ่านไม่ถูกต้อง"), 401
    if user.get("user_role") not in KNOWN_ROLES:
        return jsonify(message="บัญชีนี้ไม่มีสิทธิ์ใช้งานระบบ กรุณาติดต่อผู้ดูแล"), 403

    token = create_token(user)
    user_payload = {
        "user_id": user["user_id"],
        "user_role": user["user_role"],
        "user_name": user["user_username"],
        "user_pic": user["user_pic"],
    }
    return jsonify(token=token, user=user_payload)


@login_app.route('/logout')
def logout_func():
    session.pop("user_name", None)
    session.pop("user_role", None)
    session.pop("user_id", None)
    session.pop("user_pic", None)
    session.pop("logged_in", None)

    return redirect('/login')


#print(encode_f("@Admin123456"))
