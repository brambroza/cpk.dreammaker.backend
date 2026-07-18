# -*- coding: utf-8 -*-
"""
Created on Mon Jan 30 01:25:53 2023

@author: BankWC
"""

import os
import os.path
import time

from flask import (
                   Blueprint,
                   request,
                   render_template,
                   redirect,
                   session,
                   jsonify,
                   g
                   )

from DBSQL import DBSQL
MyDBSQL = DBSQL()
from api_auth import require_jwt

myprofile_app = Blueprint('myprofile_app', __name__)

@myprofile_app.route('/forgot_password')
def forgot_password():
    return render_template('forgot_password.html', status='')

@myprofile_app.route('/reset_password')
def reset_password():
    return render_template('reset_password.html', status='')

@myprofile_app.route('/myprofile', methods=['GET', 'POST'])
def myprofile_F():
    if request.method == "GET":
        if 'user_name' in session:
            de_m = MyDBSQL.DB_SELECT("SELECT * FROM user WHERE user_id='{0}'".format(session['user_id']))[0]
            return render_template('myprofile.html',page_num=10, de_m=de_m)
        else:
            return redirect('/login')
    else:
        if 'user_name' in session:
            file_m = request.files
            user_firstname = request.form.get('user_firstname') or request.form.get('user_yourname') or ''
            user_lastname = request.form.get('user_lastname') or ''
            user_email = request.form.get('user_email') or request.form.get('email') or ''
            user_phone = request.form.get('phone') or request.form.get('user_phone') or ''

            user_data = MyDBSQL.DB_SELECT("SELECT * FROM user WHERE user_id='{0}'".format(session['user_id']))[0]
            get_ordere_store = user_data['user_pic']

            try:
                os.mkdir("static/images/users/" + str(session['user_id']))
            except FileExistsError:
                pass

            if file_m['my_picture'].filename != '':
                try:
                    os.remove("static/images/users/" + str(session['user_id']) + '/' + get_ordere_store)
                except :
                    pass

                img_source = str(time.time()).split('.')[0][:7] + '.' + file_m['my_picture'].filename.split('.')[1]
                file_m['my_picture'].save('static/images/users/' + session['user_id'] + '/' + img_source)

            elif file_m['my_picture'].filename == '':
                img_source = get_ordere_store

            sql = """UPDATE `user` SET
                        `user_firstname` = '{1}',
                        `user_lastname` = '{2}',
                        `user_email` = '{3}',
                        `user_phone` = '{4}',
                        `user_pic` = '{5}'
                     WHERE `user_id` = '{0}';""".format(
                        session['user_id'],
                        user_firstname,
                        user_lastname,
                        user_email,
                        user_phone,
                        img_source
                    )
            MyDBSQL.DB_EXCECUTER(sql)

            session['user_pic'] = img_source

            return redirect('/myprofile')

        else:
            return redirect('/login')

@myprofile_app.route('/api/myprofile', methods=['GET', 'PUT'])
@require_jwt
def api_myprofile():
    user_id = g.jwt.get('user_id')
    user_rows = MyDBSQL.DB_SELECT("SELECT * FROM user WHERE user_id='{0}'".format(user_id))
    if not user_rows:
        return jsonify(message="User not found"), 404
    user = user_rows[0]

    if request.method == 'GET':
        return jsonify({
            "user_id": user.get('user_id'),
            "user_username": user.get('user_username', ''),
            "user_firstname": user.get('user_firstname', ''),
            "user_lastname": user.get('user_lastname', ''),
            "user_phone": user.get('user_phone', ''),
            "user_email": user.get('user_email', ''),
            "user_pic": user.get('user_pic', ''),
            "user_role": user.get('user_role', '')
        })

    data = {}
    files = {}
    if request.content_type and request.content_type.startswith("multipart/form-data"):
        data = request.form.to_dict()
        files = request.files
    else:
        data = request.get_json(silent=True) or {}

    user_firstname = (data.get('user_firstname') or user.get('user_firstname', '')).strip()
    user_lastname = (data.get('user_lastname') or user.get('user_lastname', '')).strip()
    user_email = (data.get('user_email') or user.get('user_email', '')).strip()
    user_phone = (data.get('user_phone') or user.get('user_phone', '')).strip()

    img_source = user.get('user_pic', '')
    if files:
        file_obj = files.get('my_picture')
        if file_obj and file_obj.filename:
            os.makedirs("static/images/users/" + str(user_id), exist_ok=True)
            img_source = str(time.time()).split('.')[0][:7] + '.' + file_obj.filename.split('.')[-1]
            file_obj.save('static/images/users/' + str(user_id) + '/' + img_source)

    sql = """UPDATE `user` SET
                `user_firstname` = '{1}',
                `user_lastname` = '{2}',
                `user_email` = '{3}',
                `user_phone` = '{4}',
                `user_pic` = '{5}'
             WHERE `user_id` = '{0}';""".format(
                user_id,
                user_firstname,
                user_lastname,
                user_email,
                user_phone,
                img_source
            )
    MyDBSQL.DB_EXCECUTER(sql)
    return jsonify(status="Success", user_pic=img_source)
