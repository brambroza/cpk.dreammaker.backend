# -*- coding: utf-8 -*-
"""
Created on Mon Jan 30 01:27:14 2023

@author: BankWC
"""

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
import os
import time
import rsa
import base64
from api_auth import require_jwt
from role_policy import allowed_company_ids, can_assign_user_role, require_roles

MyDBSQL = DBSQL()

user_app = Blueprint('user_app', __name__)

def loadKeys():
    with open('publicKey.pem', 'rb') as p:
        publicKey = rsa.PublicKey.load_pkcs1(p.read())
    with open('privateKey.pem', 'rb') as p:
        privateKey = rsa.PrivateKey.load_pkcs1(p.read())
    return privateKey, publicKey

def _allowed_company_ids(role, user_id):
    return allowed_company_ids(MyDBSQL, role, user_id)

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

#####USER####
@user_app.route('/check_username', methods=['POST'])
def check_username():
    if 'user_name' in session:
        username = request.form['username']
        sql = "SELECT * FROM user WHERE user_username='{0}';".format(username)
        username_check = MyDBSQL.DB_SELECT(sql)

        if username_check == []:
            return jsonify(status='Success')
        else:
            return jsonify(status='Fail')
    else:
        return redirect('/login')

@user_app.route('/user_management_in_comapanys')
def user_management_in_comapanys():
    if 'user_name' in session:
        company_id = request.args.get('company_id')
        sql = "SELECT * FROM user WHERE user_company_id='{0}';".format(company_id)
        ALL_USER_IN_COMPNAY = MyDBSQL.DB_SELECT(sql)

        sql = "SELECT * FROM company WHERE company_id='{0}';".format(company_id)
        DATA = MyDBSQL.DB_SELECT(sql)[0]

        return render_template('user_management_in_company.html',page_num=3, ALL_USER_IN_COMPNAY=ALL_USER_IN_COMPNAY,
                               DATA=DATA, company_id=company_id)
    else:
        return redirect('/login')


@user_app.route('/user_management')
def user_management():
    if 'user_name' in session:
        user_id = session['user_id']
        sql = "SELECT user.*, role.* FROM user JOIN role ON role.role_id = user.user_role WHERE user_id='{0}';".format(user_id)
        DATA_USER = MyDBSQL.DB_SELECT(sql)[0]

        company_id = DATA_USER['user_company_id']
        sql = "SELECT * FROM user WHERE user_company_id='{0}';".format(company_id)
        ALL_USER_IN_COMPNAY = MyDBSQL.DB_SELECT(sql)

        return render_template('user_management.html',page_num=2, ALL_USER_IN_COMPNAY=ALL_USER_IN_COMPNAY)
    else:
        return redirect('/login')

@user_app.route('/api/users', methods=['GET'])
@require_jwt
@require_roles('R0001', 'R0003')
def api_users():
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')

    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 10))
    per_page = 10 if per_page <= 0 else min(per_page, 50)
    start = (page - 1) * per_page

    search_value = (request.args.get('search', '') or '').strip()

    company_ids = _allowed_company_ids(role, user_id)
    if company_ids is None:
        base_where = "WHERE 1=1"
    elif not company_ids:
        return jsonify(items=[], total=0, page=page, per_page=per_page)
    else:
        ids = ", ".join(["'{}'".format(cid) for cid in company_ids])
        base_where = "WHERE user_company_id IN ({0})".format(ids)

    total_row = MyDBSQL.DB_SELECT("SELECT COUNT(*) AS cnt FROM user {0};".format(base_where))
    total = int(total_row[0]['cnt']) if total_row else 0

    where_sql = base_where
    if search_value:
        safe = search_value.replace("'", "''")
        like = "%{0}%".format(safe)
        where_sql += " AND (" + " OR ".join([
            "user_username LIKE '{0}'".format(like),
            "user_firstname LIKE '{0}'".format(like),
            "user_lastname LIKE '{0}'".format(like),
            "user_phone LIKE '{0}'".format(like)
        ]) + ")"

    filtered_row = MyDBSQL.DB_SELECT("SELECT COUNT(*) AS cnt FROM user {0};".format(where_sql))
    total_filtered = int(filtered_row[0]['cnt']) if filtered_row else 0

    sql = """
        SELECT user_id, user_username, user_firstname, user_lastname, user_commission, user_phone
        FROM user
        {where}
        ORDER BY user_username ASC
        LIMIT {limit} OFFSET {offset}
    """.format(where=where_sql, limit=per_page, offset=start)

    rows = MyDBSQL.DB_SELECT(sql)
    items = []
    for r in rows:
        items.append({
            "id": r.get('user_id'),
            "username": r.get('user_username', ''),
            "name": "{0} {1}".format(r.get('user_firstname', ''), r.get('user_lastname', '')).strip(),
            "status": "Inactive" if r.get('user_commission') == 'Inactive' else "Active",
            "phone": r.get('user_phone', '')
        })

    return jsonify(items=items, total=total_filtered, page=page, per_page=per_page)

@user_app.route('/api/users/options', methods=['GET'])
@require_jwt
@require_roles('R0001', 'R0003')
def api_users_options():
    role = g.jwt.get('user_role')
    if role == 'R0001':
        role_rows = MyDBSQL.DB_SELECT(
            "SELECT role_id, role_name FROM role WHERE role_id IN ('R0001','R0002','R0003','R0004')"
        )
    else:
        role_rows = MyDBSQL.DB_SELECT(
            "SELECT role_id, role_name FROM role WHERE role_id='R0004'"
        )
    roles = [{"value": r['role_id'], "label": r['role_name']} for r in role_rows]
    return jsonify(roles=roles)

@user_app.route('/api/users', methods=['POST'])
@require_jwt
@require_roles('R0001', 'R0003')
def api_user_create():
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')
    company_ids = _allowed_company_ids(role, user_id)

    data = request.get_json(silent=True) or {}
    required = ['user_username', 'user_password', 'user_firstname', 'user_lastname', 'user_role', 'user_phone']
    for key in required:
        if not data.get(key):
            return jsonify(message="Missing {0}".format(key)), 400
    if not can_assign_user_role(role, data.get('user_role')):
        return jsonify(message="Forbidden role assignment"), 403

    company_id = (data.get('user_company_id') or '').strip()
    if company_ids is not None:
        if not company_id:
            # fallback to requester's company
            user_row = MyDBSQL.DB_SELECT("SELECT user_company_id FROM user WHERE user_id='{0}'".format(user_id))
            company_id = user_row[0]['user_company_id'] if user_row else ''
        if company_id not in company_ids:
            return jsonify(message="Forbidden"), 403
    if not company_id:
        company_id = 'Admin'

    count_u = MyDBSQL.GET_COUNT_SYS()['user_id']
    new_user_id = "U%.7d" % (int(count_u) + 1)

    user_commission = data.get('user_commission') or 'Active'
    user_email = data.get('user_email') or ''
    user_line_id = (data.get('user_line_id') or '').strip() or None

    MyDBSQL.DB_EXCECUTER(
        """INSERT INTO `user`
            (`user_id`, `user_username`, `user_password`,
            `user_firstname`, `user_lastname`, `user_role`,
            `user_phone`, `user_pic`, `user_commission`,
            `user_company_id`, `user_email`, `user_line_id`)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (
            new_user_id,
            data['user_username'],
            encode_f(data['user_password']),
            data['user_firstname'],
            data['user_lastname'],
            data['user_role'],
            data['user_phone'],
            '',
            user_commission,
            company_id,
            user_email,
            user_line_id,
        ),
    )
    MyDBSQL.UPDATE_COUNT_SYS('user_id', int(count_u) + 1)
    return jsonify(status="Success", id=new_user_id)

@user_app.route('/api/users/<uid>', methods=['GET', 'PUT', 'DELETE'])
@require_jwt
@require_roles('R0001', 'R0003')
def api_user_detail(uid):
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')
    company_ids = _allowed_company_ids(role, user_id)

    u = MyDBSQL.DB_SELECT_ONE("""
        SELECT user_id, user_username, user_firstname, user_lastname, user_phone,
               user_role, user_email, user_commission, user_company_id, user_line_id
        FROM user WHERE user_id=%s
    """, (uid,))
    if not u:
        return jsonify(message="User not found"), 404

    if company_ids is not None and u.get('user_company_id') not in company_ids:
        return jsonify(message="Forbidden"), 403
    if role == 'R0003' and u.get('user_role') != 'R0004':
        return jsonify(message="Forbidden"), 403

    if request.method == 'GET':
        return jsonify({
            "user_id": u.get('user_id'),
            "user_username": u.get('user_username', ''),
            "user_firstname": u.get('user_firstname', ''),
            "user_lastname": u.get('user_lastname', ''),
            "user_phone": u.get('user_phone', ''),
            "user_role": u.get('user_role', ''),
            "user_email": u.get('user_email', ''),
            "user_commission": u.get('user_commission', ''),
            "user_company_id": u.get('user_company_id', ''),
            "user_line_id": u.get('user_line_id') or ''
        })

    if request.method == 'DELETE':
        sql = """UPDATE `user` SET `user_commission`='Inactive' WHERE `user_id`='{0}';""".format(uid)
        MyDBSQL.DB_EXCECUTER(sql)
        return jsonify(status="Success")

    data = request.get_json(silent=True) or {}
    requested_role = data.get("user_role", u.get('user_role', ''))
    if not can_assign_user_role(role, requested_role):
        return jsonify(message="Forbidden role assignment"), 403
    fields = {
        "user_firstname": data.get("user_firstname", u.get('user_firstname', '')),
        "user_lastname": data.get("user_lastname", u.get('user_lastname', '')),
        "user_phone": data.get("user_phone", u.get('user_phone', '')),
        "user_role": requested_role,
        "user_email": data.get("user_email", u.get('user_email', '')),
        "user_commission": data.get("user_commission", u.get('user_commission', '')),
    }
    # user_line_id: อัปเดตเฉพาะเมื่อส่ง key มาด้วย (กันเผลอล้างค่าเดิม); ส่งค่าว่าง = ล้างค่า
    if "user_line_id" in data:
        fields["user_line_id"] = (data.get("user_line_id") or "").strip() or None
    password = data.get("user_password")
    if password:
        fields["user_password"] = encode_f(password)

    # column name มาจาก key ที่ hardcode ในโค้ด (ไม่ใช่ user input) จึง format ได้ปลอดภัย; ค่าไปทาง params
    set_cols = ", ".join("`{0}`=%s".format(col) for col in fields)
    params = list(fields.values()) + [uid]
    MyDBSQL.DB_EXCECUTER(
        "UPDATE `user` SET {0} WHERE `user_id`=%s".format(set_cols),
        tuple(params),
    )
    return jsonify(status="Success")

@user_app.route('/employee_data_list')
def employee_data_list():
    if 'user_name' in session:
        user_id = session['user_id']
        sql = "SELECT user.*, role.* FROM user JOIN role ON role.role_id = user.user_role WHERE user_id='{0}';".format(user_id)
        DATA_USER = MyDBSQL.DB_SELECT(sql)[0]

        company_id = DATA_USER['user_company_id']
        sql = "SELECT * FROM user WHERE user_company_id='{0}';".format(company_id)
        ALL_USER_IN_COMPNAY = MyDBSQL.DB_SELECT(sql)

        return render_template('employee_data_list.html',page_num=29, ALL_USER_IN_COMPNAY=ALL_USER_IN_COMPNAY)
    else:
        return redirect('/login')

@user_app.route('/user_active', methods=['GET', 'POST'])
def user_active():
    if 'user_name' in session:
        if request.method == 'POST':
            form_data = request.form
            user_id = form_data['user_id']
            status = form_data['status']

            sql = """UPDATE `user` SET
                        `user_commission` = '{1}'
                    WHERE
                        `user_id` = '{0}'

            """.format(user_id, status)

            MyDBSQL.DB_EXCECUTER(sql)

            return redirect('/user_management')
    else:
        return redirect('/login')

@user_app.route('/user_inactive', methods=['GET', 'POST'])
def user_inactive():
    if 'user_name' in session:
        if request.method == 'POST':
            form_data = request.form
            user_id = form_data['user_id']
            status = form_data['status']

            sql = """UPDATE `user` SET
                        `user_commission` = '{1}'
                    WHERE
                        `user_id` = '{0}'

            """.format(user_id, status)

            MyDBSQL.DB_EXCECUTER(sql)

            return redirect('/user_management')
    else:
        return redirect('/login')

@user_app.route('/employee_data_check_list')
def employee_data_check_list():
    if 'user_name' in session:
        user_id = request.args.get('uid')
        sql = "SELECT user.*, role.* FROM user JOIN role ON role.role_id = user.user_role WHERE user_id='{0}';".format(user_id)
        DATA_USER = MyDBSQL.DB_SELECT(sql)[0]

        # ใช้ user_id เพื่อลิงก์กับ user_salse_company_log และดึงชื่อบริษัท
        sql = """
        SELECT c.*, comp.*
        FROM car c
        JOIN company comp
        ON comp.company_id = SUBSTRING_INDEX(c.car_company, ' - ', 1)
        WHERE comp.company_user_salse_provider = '{0}' AND c.car_status != 'Inactive' AND comp.company_status != 'Inactive';
        """.format(user_id)

        ALL_CAR_IN_COMPNAY = MyDBSQL.DB_SELECT(sql)

        user_id = request.args.get('uid')
        sql = "SELECT user.*, role.* FROM user JOIN role ON role.role_id = user.user_role WHERE user_id='{0}';".format(user_id)
        DATA_USER = MyDBSQL.DB_SELECT(sql)[0]

        # ใช้ user_id เพื่อลิงก์กับ user_salse_company_log และดึงชื่อบริษัท
        sql = """SELECT c.*, comp.*, ccl.*
            FROM car_check_log ccl
            JOIN car c ON c.car_id = ccl.car_check_log_car_id
            JOIN company comp ON comp.company_id = SUBSTRING_INDEX(c.car_company, ' - ', 1)
            WHERE ccl.car_check_log_user_id = '{0}' AND c.car_status != 'Inactive' AND comp.company_status != 'Inactive';
        """.format(user_id)

        ALL_CAR_CHECK_FROM_USER = MyDBSQL.DB_SELECT(sql)

        return render_template('employee_data_check_list.html', page_num=29, ALL_CAR_IN_COMPNAY=ALL_CAR_IN_COMPNAY, user_id=user_id,
        ALL_CAR_CHECK_FROM_USER=ALL_CAR_CHECK_FROM_USER)
    else:
        return redirect('/login')

@user_app.route('/user_add', methods=['GET', 'POST'])
def user_add():
    if 'user_name' in session:
        if request.method == 'GET':

            if session['user_role'] == 'R0001' or session['user_role'] == 'R0002':
                ALL_ROLE = MyDBSQL.DB_SELECT("SELECT * FROM role WHERE role_id != 'R0003' AND role_id != 'R0004' AND role_id != 'R0005'")
                return render_template('user_add_admin.html',page_num=2, ALL_ROLE=ALL_ROLE)
            else:
                ALL_ROLE = MyDBSQL.DB_SELECT("SELECT * FROM role WHERE role_id != 'R0001' AND role_id != 'R0002'")
                return render_template('user_add_in_company.html',page_num=2, ALL_ROLE=ALL_ROLE)

        elif request.method == 'POST':
            form_data = request.form
            file_m = request.files

            count_u = MyDBSQL.GET_COUNT_SYS()['user_id']

            list_key = ['user_username', 'user_password', 'user_firstname', 'user_lastname',
             'user_role', 'user_phone']

            dict_data = dict()
            dict_data['user_id'] = "U%.7d" % (int(count_u) + 1)

            user_id = dict_data['user_id']

            dict_data['user_commission'] = 0


            try:
                os.mkdir("static/images/users/" + str(user_id))
            except FileExistsError:
                pass

            try:
                os.mkdir("static/images/users/" + str(user_id) + "/signature")
            except FileExistsError:
                pass

            if file_m['my_picture'].filename != '':
                user_pic = str(time.time()).split('.')[0][:7] + '.' + file_m['my_picture'].filename.split('.')[1]
                file_m['my_picture'].save('static/images/users/' + user_id + '/' + user_pic)
            else:
                user_pic = ''

            for i in list_key:
                dict_data[i] = form_data[i]

            dict_data['user_pic'] = user_pic
            dict_data['user_company_id'] = 'Admin'

            sql = """INSERT INTO `user`
                    (`user_id`, `user_username`, `user_password`,
                    `user_firstname`, `user_lastname`, `user_role`,
                    `user_phone`, `user_pic`, `user_commission`,
                    `user_company_id`)
                    VALUES
                    ('{0}', '{1}', '{2}',
                    '{3}', '{4}', '{5}',
                    '{6}', '{7}', '{8}',
                    '{9}');
            """.format(dict_data['user_id'],
            dict_data['user_username'],
            encode_f(dict_data['user_password']),
            dict_data['user_firstname'],
            dict_data['user_lastname'],
            dict_data['user_role'],
            dict_data['user_phone'],
            dict_data['user_pic'],
            dict_data['user_commission'],
            dict_data['user_company_id'])

            MyDBSQL.DB_EXCECUTER(sql)


            MyDBSQL.UPDATE_COUNT_SYS('user_id', int(count_u) + 1)
            return redirect('/user_management')
    else:
        return redirect('/login')

@user_app.route('/user_add_in_company', methods=['GET', 'POST'])
def user_add_in_company():
    if 'user_name' in session:

        if request.method == 'POST':
            form_data = request.form
            file_m = request.files

            user_id = session['user_id']
            sql = "SELECT * FROM user WHERE user_id='{0}';".format(user_id)
            DATA_USER = MyDBSQL.DB_SELECT(sql)[0]

            company_id = DATA_USER['user_company_id']

            count_u = MyDBSQL.GET_COUNT_SYS()['user_id']

            list_key = ['user_username', 'user_password', 'user_firstname', 'user_lastname',
             'user_role', 'user_phone']
            dict_data = dict()
            dict_data['user_id'] = "U%.7d" % (int(count_u) + 1)

            user_id = dict_data['user_id']

            dict_data['user_commission'] = 0

            try:
                os.mkdir("static/images/users/" + str(user_id))
            except FileExistsError:
                pass

            try:
                os.mkdir("static/images/users/" + str(user_id) + "/signature")
            except FileExistsError:
                pass

            if file_m['my_picture'].filename != '':
                user_pic = str(time.time()).split('.')[0][:7] + '.' + file_m['my_picture'].filename.split('.')[1]
                file_m['my_picture'].save('static/images/users/' + user_id + '/' + user_pic)
            else:
                user_pic = ''

            for i in list_key:
                dict_data[i] = form_data[i]

            dict_data['user_pic'] = user_pic
            dict_data['user_company_id'] = company_id

            sql = """INSERT INTO `user`
                    (`user_id`, `user_username`, `user_password`,
                    `user_firstname`, `user_lastname`, `user_role`,
                    `user_phone`, `user_pic`, `user_commission`,
                    `user_company_id`)
                    VALUES
                    ('{0}', '{1}', '{2}',
                    '{3}', '{4}', '{5}',
                    '{6}', '{7}', '{8}',
                    '{9}');
            """.format(dict_data['user_id'],
            dict_data['user_username'],
            encode_f(dict_data['user_password']),
            dict_data['user_firstname'],
            dict_data['user_lastname'],
            dict_data['user_role'],
            dict_data['user_phone'],
            dict_data['user_pic'],
            dict_data['user_commission'],
            dict_data['user_company_id'])

            MyDBSQL.DB_EXCECUTER(sql)

            MyDBSQL.UPDATE_COUNT_SYS('user_id', int(count_u) + 1)
            return redirect('/user_management')
    else:
        return redirect('/login')

@user_app.route('/user_add_to_company', methods=['GET', 'POST'])
def user_add_to_company():
    if 'user_name' in session:

        if request.method == 'GET':
            ALL_ROLE = MyDBSQL.DB_SELECT("SELECT * FROM role WHERE role_id != 'R0002' AND role_id != 'R0001'")
            user_company_id = request.args.get('company_id')
            return render_template('user_add_to_company.html',page_num=3, ALL_ROLE=ALL_ROLE, user_company_id=user_company_id)

        elif request.method == 'POST':
            form_data = request.form
            file_m = request.files

            count_u = MyDBSQL.GET_COUNT_SYS()['user_id']

            list_key = ['user_username', 'user_password', 'user_firstname', 'user_lastname',
             'user_role', 'user_phone', 'user_company_id']
            dict_data = dict()
            dict_data['user_id'] = "U%.7d" % (int(count_u) + 1)

            user_id = dict_data['user_id']


            dict_data['user_commission'] = 0

            try:
                os.mkdir("static/images/users/" + str(user_id))
            except FileExistsError:
                pass

            try:
                os.mkdir("static/images/users/" + str(user_id) + "/signature")
            except FileExistsError:
                pass

            if file_m['my_picture'].filename != '':
                user_pic = str(time.time()).split('.')[0][:7] + '.' + file_m['my_picture'].filename.split('.')[1]
                file_m['my_picture'].save('static/images/users/' + user_id + '/' + user_pic)
            else:
                user_pic = ''

            for i in list_key:
                dict_data[i] = form_data[i]

            dict_data['user_pic'] = user_pic

            sql = """INSERT INTO `user`
                    (`user_id`, `user_username`, `user_password`,
                    `user_firstname`, `user_lastname`, `user_role`,
                    `user_phone`, `user_pic`, `user_commission`,
                    `user_company_id`)
                    VALUES
                    ('{0}', '{1}', '{2}',
                    '{3}', '{4}', '{5}',
                    '{6}', '{7}', '{8}',
                    '{9}');
            """.format(dict_data['user_id'],
            dict_data['user_username'],
            encode_f(dict_data['user_password']),
            dict_data['user_firstname'],
            dict_data['user_lastname'],
            dict_data['user_role'],
            dict_data['user_phone'],
            dict_data['user_pic'],
            dict_data['user_commission'],
            dict_data['user_company_id'])

            MyDBSQL.DB_EXCECUTER(sql)

            MyDBSQL.UPDATE_COUNT_SYS('user_id', int(count_u) + 1)
            return redirect('/user_management_in_comapanys?company_id=' + dict_data['user_company_id'])
    else:
        return redirect('/login')

@user_app.route('/user_detail_in_company', methods=['GET', 'POST'])
def user_detail_in_company():
    if 'user_name' in session:
        if request.method == 'GET':
            userid = request.args.get('uid')
            data_user = MyDBSQL.DB_SELECT("SELECT * FROM user WHERE user_id='{0}'".format(userid))[0]

            role_list = MyDBSQL.DB_SELECT("SELECT * FROM role WHERE role_id != 'R0001' AND role_id != 'R0002'")
            return render_template('user_detail_in_company.html', page_num=2, data_user=data_user, role_list=role_list)

        if request.method == 'POST':
            file_m = request.files
            form_data = request.form
            user_id = form_data['user_id']

            data_user = MyDBSQL.SELECT_USER(user_id)[0]
            dict_data = dict()
            dict_data['user_id'] = user_id
            try:
                os.mkdir("static/images/users/" + str(user_id))
            except FileExistsError:
                pass

            try:
                os.mkdir("static/images/users/" + str(user_id) + "/signature")
            except FileExistsError:
                pass

            if file_m['my_picture'].filename != '':
                try:
                    os.remove('static/images/users/' + user_id + '/' + data_user['user_pic'])
                except :
                    pass
                dict_data['user_pic'] = str(time.time()).split('.')[0][:7] + '.' + file_m['my_picture'].filename.split('.')[1]
                file_m['my_picture'].save('static/images/users/' + user_id + '/' + dict_data['user_pic'])
            else:
                dict_data['user_pic'] = data_user['user_pic']

            list_key = ['user_username', 'user_firstname', 'user_lastname',
             'user_role', 'user_phone']

            dict_data['user_commission'] = ''
            for i in list_key:
                dict_data[i] = form_data[i]

            if form_data['user_password'] == '':
                user_password = data_user['user_password']
            else:
                user_password = encode_f(form_data['user_password'])

            dict_data['user_password'] = user_password

            sql = """UPDATE `user` SET
                        `user_username` = '{1}',
                        `user_password` = '{2}',
                        `user_firstname` = '{3}',
                        `user_lastname` = '{4}',
                        `user_role` = '{5}',
                        `user_phone` = '{6}',
                        `user_pic` = '{7}'
                    WHERE
                        `user_id` = '{0}'

            """.format(dict_data['user_id'],
            dict_data['user_username'],
            dict_data['user_password'],
            dict_data['user_firstname'],
            dict_data['user_lastname'],
            dict_data['user_role'],
            dict_data['user_phone'],
            dict_data['user_pic'])

            MyDBSQL.DB_EXCECUTER(sql)

            return redirect('/user_management')
        else:
            return redirect('/login')

@user_app.route('/user_detail', methods=['GET', 'POST'])
def user_detail():
    if 'user_name' in session:
        if request.method == 'GET':
            userid = request.args.get('uid')
            data_user = MyDBSQL.DB_SELECT("SELECT * FROM user WHERE user_id='{0}'".format(userid))[0]

            if session['user_role'] == 'R0001' or session['user_role'] == 'R0002':
                role_list = MyDBSQL.DB_SELECT("SELECT * FROM role WHERE role_id != 'R0004' AND role_id != 'R0005'")
                return render_template('user_detail.html', page_num=2, data_user=data_user, role_list=role_list)

            else:
                role_list = MyDBSQL.DB_SELECT("SELECT * FROM role WHERE role_id != 'R0001' AND role_id != 'R0002'")
                return render_template('user_detail.html', page_num=2, data_user=data_user, role_list=role_list)

        if request.method == 'POST':
            file_m = request.files
            form_data = request.form
            user_id = form_data['user_id']

            data_user = MyDBSQL.SELECT_USER(user_id)[0]
            dict_data = dict()
            dict_data['user_id'] = user_id
            try:
                os.mkdir("static/images/users/" + str(user_id))
            except FileExistsError:
                pass

            try:
                os.mkdir("static/images/users/" + str(user_id) + "/signature")
            except FileExistsError:
                pass

            if file_m['my_picture'].filename != '':
                try:
                    os.remove('static/images/users/' + user_id + '/' + data_user['user_pic'])
                except :
                    pass
                dict_data['user_pic'] = str(time.time()).split('.')[0][:7] + '.' + file_m['my_picture'].filename.split('.')[1]
                file_m['my_picture'].save('static/images/users/' + user_id + '/' + dict_data['user_pic'])
            else:
                dict_data['user_pic'] = data_user['user_pic']

            list_key = ['user_username', 'user_firstname', 'user_lastname',
             'user_role', 'user_phone']

            dict_data['user_commission'] = ''
            for i in list_key:
                dict_data[i] = form_data[i]

            if form_data['user_password'] == '':
                user_password = data_user['user_password']
            else:
                user_password = encode_f(form_data['user_password'])

            dict_data['user_password'] = user_password

            sql = """UPDATE `user` SET
                        `user_username` = '{1}',
                        `user_password` = '{2}',
                        `user_firstname` = '{3}',
                        `user_lastname` = '{4}',
                        `user_role` = '{5}',
                        `user_phone` = '{6}',
                        `user_pic` = '{7}'
                    WHERE
                        `user_id` = '{0}'

            """.format(dict_data['user_id'],
            dict_data['user_username'],
            dict_data['user_password'],
            dict_data['user_firstname'],
            dict_data['user_lastname'],
            dict_data['user_role'],
            dict_data['user_phone'],
            dict_data['user_pic'])

            MyDBSQL.DB_EXCECUTER(sql)

            return redirect('/user_management')
        else:
            return redirect('/login')
