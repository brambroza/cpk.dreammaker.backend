# -*- coding: utf-8 -*-
"""
Created on Mon Aug  1 23:23:27 2022

@author: BankWC
"""

# from BBmain import MyDBSQL, Blueprint, request, render_template, redirect, session, hashlib
import os
import sys
import os.path
import bcrypt
import time
import ast
import json
import datetime
import hashlib
import rsa
import base64

# from BBmain import MyDBSQL, Blueprint, request, render_template, redirect, session, hashlib
from flask import Flask, Blueprint, send_file, request, abort , jsonify, render_template, url_for, redirect, session, send_from_directory, g
from DBSQL import DBSQL
MyDBSQL = DBSQL()
from api_auth import require_jwt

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

change_password_app = Blueprint('change_password',__name__)

@change_password_app.route('/change_password', methods=["GET","POST"])
def change_password():
    if request.method == "GET":
        if 'user_name' in session:
            return render_template('change_password.html', page_num=11, status="")
        else:
            return redirect('/Login')

    if request.method == "POST":
        User_id = session['user_id']
        old_password = request.form['old_password']
        new_password_conf = request.form['Confirm_new_password']
        new_password = request.form['new_password']

        if new_password != new_password_conf:
            return render_template('change_password.html', status="*Wrong Confirm Password")

        r = MyDBSQL.DB_SELECT("SELECT user_password FROM user WHERE user_id='{0}'".format(User_id))

        npassword = encode_f(new_password)
        old_password1 = old_password

        old_password_check = decode_f(r[0]['user_password'])

        if old_password1 != old_password_check:
            return render_template('change_password.html', status="*Wrong Password")
        else:

            sql = """UPDATE `user`
            SET
            `user_password` = '{1}'
            WHERE
            `user_id` = '{0}';""".format(User_id, npassword)

            MyDBSQL.DB_EXCECUTER(sql)

        return render_template('change_password.html', page_num=11, status="Success")

@change_password_app.route('/api/change_password', methods=["POST"])
@require_jwt
def api_change_password():
    user_id = session.get('user_id') or (getattr(g, 'jwt', {}) or {}).get('user_id')
    if not user_id:
        return jsonify(message="Unauthorized"), 401

    data = request.get_json(silent=True) or {}
    old_password = data.get('old_password') or ''
    new_password = data.get('new_password') or ''
    confirm_password = data.get('confirm_password') or ''

    if not old_password or not new_password:
        return jsonify(message="Missing password"), 400
    if new_password != confirm_password:
        return jsonify(message="Wrong Confirm Password"), 400

    r = MyDBSQL.DB_SELECT("SELECT user_password FROM user WHERE user_id='{0}'".format(user_id))
    if not r:
        return jsonify(message="User not found"), 404

    old_password_check = decode_f(r[0]['user_password'])
    if old_password != old_password_check:
        return jsonify(message="Wrong Password"), 400

    npassword = encode_f(new_password)
    sql = """UPDATE `user`
    SET
    `user_password` = '{1}'
    WHERE
    `user_id` = '{0}';""".format(user_id, npassword)
    MyDBSQL.DB_EXCECUTER(sql)
    return jsonify(status="Success")
