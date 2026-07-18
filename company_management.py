# -*- coding: utf-8 -*-
"""
Created on Mon Jan 30 01:19:52 2023

@author: BankWC
"""

import os
import os.path
import hashlib
import rsa
import base64

from flask import (
                   Blueprint,
                   request,
                   render_template,
                   redirect,
                   session,
                   jsonify,
                   current_app,
                   g
                   )

from DBSQL import DBSQL
MyDBSQL = DBSQL()
from api_auth import require_jwt
from role_policy import allowed_company_ids, require_roles

company_app = Blueprint('company_app', __name__)

def _column_exists(table_name, column_name):
    try:
        rows = MyDBSQL.DB_SELECT(
            "SHOW COLUMNS FROM `{0}` LIKE '{1}'".format(table_name, column_name)
        )
        return bool(rows)
    except Exception:
        return False

def _allowed_company_ids(role, user_id):
    return allowed_company_ids(MyDBSQL, role, user_id)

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


@company_app.route('/user_company_list', methods=['GET', 'POST'])
def user_company_list():
    pass

###COMPANY###
@company_app.route('/company', methods=['GET', 'POST'])
def company():
    if 'user_name' in session:
        if request.method == 'GET':

            if session['user_role'] == 'R0001':
                Company_list = MyDBSQL.DB_SELECT("""
                    SELECT company.*,
                           COALESCE(user.user_username, 'ยังไม่ระบุผู้ดูแล') as user_username,
                           COALESCE(user.user_firstname, '') as user_firstname,
                           COALESCE(user.user_lastname, '') as user_lastname
                    FROM company
                    LEFT JOIN user ON company.company_user_salse_provider = user.user_id
                    WHERE company_status = 'Active';
                """)
            elif session['user_role'] == 'R0002':
                Company_list = MyDBSQL.DB_SELECT("""
                    SELECT company.*,
                           COALESCE(user.user_username, 'ยังไม่ระบุผู้ดูแล') as user_username,
                           COALESCE(user.user_firstname, '') as user_firstname,
                           COALESCE(user.user_lastname, '') as user_lastname
                    FROM company
                    LEFT JOIN user ON company.company_user_salse_provider = user.user_id
                    WHERE company.company_user_salse_provider='{0}';
                """.format(session['user_id']))
                # company_ids = list()
                # for i in COMPANY_LIST:
                #     company_ids.append(i['user_salse_company_log_company_id'])

                # ids_string = ', '.join(["'{}'".format(ids) for ids in company_ids])

                # if ids_string != '':
                #     query = """
                #         SELECT company.*
                #         FROM company
                #         WHERE company_id IN ({0})
                #     """.format(ids_string)
                #     Company_list = MyDBSQL.DB_SELECT(query)
                # else:
                #     Company_list = []


            return render_template('company.html',page_num=3, Company_list=Company_list)
        elif request.method == 'POST':
            pass
    else:
        return redirect('/login')

@company_app.route('/api/companies', methods=['GET'])
@require_jwt
@require_roles('R0001', 'R0002')
def api_companies():
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')

    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 10))
    per_page = 10 if per_page <= 0 else min(per_page, 50)
    start = (page - 1) * per_page

    search_value = (request.args.get('search', '') or '').strip()

    where_parts = []
    if role == 'R0001':
        where_parts.append("company_status = 'Active'")
    elif role == 'R0002':
        where_parts.append("company.company_user_salse_provider = '{0}'".format(user_id))
    else:
        return jsonify(items=[], total=0, page=page, per_page=per_page)

    if search_value:
        safe = search_value.replace("'", "''")
        like = "%{0}%".format(safe)
        where_parts.append("(" + " OR ".join([
            "company.company_id LIKE '{0}'".format(like),
            "company.company_name LIKE '{0}'".format(like),
            "company.company_email LIKE '{0}'".format(like),
            "user.user_username LIKE '{0}'".format(like)
        ]) + ")")

    where_sql = ""
    if where_parts:
        where_sql = "WHERE " + " AND ".join(where_parts)

    count_sql = """
        SELECT COUNT(*) AS cnt
        FROM company
        LEFT JOIN user ON company.company_user_salse_provider = user.user_id
        {where}
    """.format(where=where_sql)
    total_row = MyDBSQL.DB_SELECT(count_sql)
    total = int(total_row[0]['cnt']) if total_row else 0

    sql = """
        SELECT company.company_id, company.company_name, company.company_email,
               COALESCE(user.user_username, 'ยังไม่ระบุผู้ดูแล') as user_username,
               COALESCE(user.user_firstname, '') as user_firstname,
               COALESCE(user.user_lastname, '') as user_lastname
        FROM company
        LEFT JOIN user ON company.company_user_salse_provider = user.user_id
        {where}
        ORDER BY company.company_name ASC
        LIMIT {limit} OFFSET {offset}
    """.format(where=where_sql, limit=per_page, offset=start)

    rows = MyDBSQL.DB_SELECT(sql)
    items = []
    for r in rows:
        owner = "{0} {1}".format(r.get('user_firstname', ''), r.get('user_lastname', '')).strip()
        if r.get('user_username') and r.get('user_username') != 'ยังไม่ระบุผู้ดูแล':
            owner = "{0} - {1}".format(r.get('user_username'), owner).strip()
        elif r.get('user_username') == 'ยังไม่ระบุผู้ดูแล':
            owner = r.get('user_username')

        items.append({
            "id": r.get('company_id'),
            "name": r.get('company_name', ''),
            "owner": owner or "ยังไม่ระบุผู้ดูแล",
            "email": r.get('company_email', 'N/A') or 'N/A'
        })

    return jsonify(items=items, total=total, page=page, per_page=per_page)

@company_app.route('/api/companies/options', methods=['GET'])
@require_jwt
@require_roles('R0001', 'R0002')
def api_company_options():
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')
    if role == 'R0001':
        users = MyDBSQL.DB_SELECT("SELECT user_id, user_username, user_firstname, user_lastname FROM user WHERE user_role='R0002'")
    elif role == 'R0002':
        users = MyDBSQL.DB_SELECT(
            "SELECT user_id, user_username, user_firstname, user_lastname FROM user WHERE user_id='{0}'".format(user_id)
        )
    else:
        users = []
    providers = []
    for u in users:
        label = "{0} - {1} {2}".format(u.get('user_username', ''), u.get('user_firstname', ''), u.get('user_lastname', '')).strip()
        providers.append({"value": u['user_id'], "label": label})
    return jsonify(providers=providers)

@company_app.route('/api/companies/<company_id>', methods=['GET', 'PUT', 'DELETE'])
@require_jwt
@require_roles('R0001', 'R0002', 'R0003')
def api_company_detail(company_id):
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')
    allowed_ids = _allowed_company_ids(role, user_id)
    if allowed_ids is not None and company_id not in allowed_ids:
        return jsonify(message="Forbidden"), 403

    authority_phone_column = (
        "company_authority_phone"
        if _column_exists("company", "company_authority_phone")
        else "'' AS company_authority_phone"
    )
    company = MyDBSQL.DB_SELECT_ONE("""
        SELECT company_id, company_name, company_brach, company_number,
               company_total_value, company_latitude, company_longtitude,
               company_pic_profile, company_pic_map, customer_address,
               company_phone_number, company_email, company_website,
               company_authority, {authority_phone_column}, company_purchaser,
               company_purchaser_phone, company_accounter, company_accounter_phone,
               company_username_id, company_user_salse_provider
        FROM company WHERE company_id=%s
    """.format(authority_phone_column=authority_phone_column), (company_id,))
    if not company:
        return jsonify(message="Company not found"), 404

    if request.method == 'GET':
        admin_user = None
        if company.get('company_username_id'):
            admin_user = MyDBSQL.DB_SELECT_ONE(
                "SELECT user_username FROM user WHERE user_id=%s",
                (company['company_username_id'],),
            )
        return jsonify({
            "company_id": company.get('company_id'),
            "company_name": company.get('company_name', ''),
            "company_number": company.get('company_number', ''),
            "company_phone_number": company.get('company_phone_number', ''),
            "company_email": company.get('company_email', ''),
            "company_website": company.get('company_website', ''),
            "customer_address": company.get('customer_address', ''),
            "company_user_salse_provider": company.get('company_user_salse_provider', ''),
            "company_username": admin_user.get('user_username', '') if admin_user else '',
            "company_password": "",
            "company_brach": company.get('company_brach', ''),
            "company_latitude": company.get('company_latitude', ''),
            "company_longtitude": company.get('company_longtitude', ''),
            "company_total_value": company.get('company_total_value', ''),
            "company_authority": company.get('company_authority', ''),
            "company_authority_phone": company.get('company_authority_phone', ''),
            "company_purchaser": company.get('company_purchaser', ''),
            "company_purchaser_phone": company.get('company_purchaser_phone', ''),
            "company_accounter": company.get('company_accounter', ''),
            "company_accounter_phone": company.get('company_accounter_phone', '')
        })

    if role not in ('R0001', 'R0002'):
        return jsonify(message="Forbidden"), 403

    if request.method == 'DELETE':
        sql = "UPDATE company SET company_status='Inactive' WHERE company_id='{0}'".format(company_id)
        MyDBSQL.DB_EXCECUTER(sql)
        return jsonify(status="Success")

    data = request.get_json(silent=True) or {}
    company_name = data.get('company_name', company.get('company_name', ''))
    company_number = data.get('company_number', company.get('company_number', ''))
    company_phone_number = data.get('company_phone_number', company.get('company_phone_number', ''))
    company_email = data.get('company_email', company.get('company_email', ''))
    company_website = data.get('company_website', company.get('company_website', ''))
    customer_address = data.get('customer_address', company.get('customer_address', ''))
    company_user_salse_provider = data.get('company_user_salse_provider', company.get('company_user_salse_provider', ''))

    MyDBSQL.UPDATE_COMPANY(
        company_id,
        company_name,
        company.get('company_brach', ''),
        company_number,
        company.get('company_total_value', ''),
        company.get('company_latitude', ''),
        company.get('company_longtitude', ''),
        company.get('company_pic_profile', ''),
        company.get('company_pic_map', ''),
        customer_address,
        company_phone_number,
        company_email,
        company_website,
        company.get('company_authority', ''),
        company.get('company_purchaser', ''),
        company.get('company_purchaser_phone', ''),
        company.get('company_accounter', ''),
        company.get('company_accounter_phone', ''),
        company_user_salse_provider
    )

    new_password = data.get('company_password')
    if new_password and company.get('company_username_id'):
        sql = """UPDATE `user` SET `user_password`='{1}' WHERE `user_id`='{0}';""".format(
            company['company_username_id'], encode_f(new_password)
        )
        MyDBSQL.DB_EXCECUTER(sql)

    return jsonify(status="Success")

@company_app.route('/api/companies', methods=['POST'])
@require_jwt
@require_roles('R0001', 'R0002')
def api_company_create():
    try:
        current_app.logger.info("api_company_create start")
        print("[api_company_create] start")
        role = g.jwt.get('user_role')
        user_id = g.jwt.get('user_id')
        current_app.logger.info("role=%s user_id=%s", role, user_id)
        print(f"[api_company_create] role={role} user_id={user_id}")
        if role not in ('R0001', 'R0002'):
            return jsonify(message="Forbidden"), 403

        data = request.get_json(silent=True) or {}
        current_app.logger.info("payload_keys=%s", list(data.keys()))
        print(f"[api_company_create] payload_keys={list(data.keys())}")
        required = ['company_name', 'company_number', 'company_phone_number', 'company_username', 'company_password']
        for key in required:
            if not data.get(key):
                current_app.logger.warning("missing_field=%s", key)
                print(f"[api_company_create] missing_field={key}")
                return jsonify(message="Missing {0}".format(key)), 400

        username = str(data.get('company_username', '')).strip()
        company_number = str(data.get('company_number', '')).strip()
        current_app.logger.info("company_username=%s company_number=%s", username, company_number)
        print(f"[api_company_create] company_username={username} company_number={company_number}")
        if username:
            exists = MyDBSQL.DB_SELECT("SELECT user_id FROM user WHERE user_username='{0}'".format(username.replace("'", "''")))
            if exists:
                current_app.logger.warning("username_exists=%s", username)
                print(f"[api_company_create] username_exists={username}")
                return jsonify(message="Username already exists"), 409
        if company_number:
            exists = MyDBSQL.DB_SELECT(
                "SELECT company_id FROM company WHERE company_number='{0}'".format(company_number.replace("'", "''"))
            )
            if exists:
                current_app.logger.warning("company_number_exists=%s", company_number)
                print(f"[api_company_create] company_number_exists={company_number}")
                return jsonify(message="Company number already exists"), 409

        count_c = MyDBSQL.GET_COUNT_SYS()['company_id']
        company_id = "CP%.7d" % (int(count_c) + 1)
        current_app.logger.info("new_company_id=%s", company_id)
        print(f"[api_company_create] new_company_id={company_id}")

        provider_id = data.get('company_user_salse_provider') or user_id
        if role == 'R0002':
            provider_id = user_id
        current_app.logger.info("provider_id=%s", provider_id)
        print(f"[api_company_create] provider_id={provider_id}")

        count_u = MyDBSQL.GET_COUNT_SYS()['user_id']
        admin_user_id = "U%.7d" % (int(count_u) + 1)
        current_app.logger.info("admin_user_id=%s", admin_user_id)
        print(f"[api_company_create] admin_user_id={admin_user_id}")

        user_cols = [
            "user_id",
            "user_username",
            "user_password",
            "user_firstname",
            "user_lastname",
            "user_role",
            "user_phone",
            "user_pic",
            "user_commission",
            "user_company_id"
        ]
        user_vals = [
            admin_user_id,
            data['company_username'],
            encode_f(data['company_password']),
            data['company_name'],
            data['company_name'],
            'R0003',
            data['company_phone_number'],
            '',
            '0',
            company_id
        ]
        has_email_col = False
        try:
            has_email_col = _column_exists("user", "user_email")
        except Exception:
            has_email_col = False
        if has_email_col:
            user_cols.append("user_email")
            user_vals.append(data.get('company_email', ''))
        sql_user = """INSERT INTO `user`
            ({0})
            VALUES
            ({1});
        """.format(
            ", ".join(["`{0}`".format(c) for c in user_cols]),
            ", ".join(["'{0}'".format(str(v).replace("'", "''")) for v in user_vals])
        )
        current_app.logger.info("insert_user_cols=%s", user_cols)
        print(f"[api_company_create] insert_user_cols={user_cols}")
        MyDBSQL.DB_EXCECUTER(sql_user)
        MyDBSQL.UPDATE_COUNT_SYS('user_id', int(count_u) + 1)

        branch_id = "BRCH%.7d" % (int(count_c) + 1)
        current_app.logger.info("branch_id=%s", branch_id)
        print(f"[api_company_create] branch_id={branch_id}")

        MyDBSQL.INSERT_COMPANY(
            company_id,
            data['company_name'],
            branch_id,
            data['company_number'],
            data.get('company_total_value', ''),
            data.get('company_latitude', ''),
            data.get('company_longtitude', ''),
            '',
            '',
            data.get('customer_address', ''),
            data['company_phone_number'],
            data.get('company_email', ''),
            data.get('company_website', ''),
            data.get('company_authority', ''),
            data.get('company_purchaser', ''),
            data.get('company_purchaser_phone', ''),
            data.get('company_accounter', ''),
            data.get('company_accounter_phone', ''),
            admin_user_id,
            provider_id
        )

        MyDBSQL.INSERT_BRANCH(branch_id, 'สำนักงานใหญ่', data.get('customer_address', ''), company_id, '')
        current_app.logger.info("company_create_success company_id=%s", company_id)
        print(f"[api_company_create] success company_id={company_id}")
        MyDBSQL.UPDATE_COUNT_SYS('branch_id', int(MyDBSQL.GET_COUNT_SYS()['branch_id']) + 1)
        MyDBSQL.UPDATE_COUNT_SYS('company_id', int(count_c) + 1)

        return jsonify(status="Success", id=company_id)
    except Exception as exc:
        current_app.logger.exception("api_company_create failed")
        print(f"[api_company_create] failed: {exc}")
        return jsonify(message="Create company failed", detail=str(exc)), 500


@company_app.route('/company_get_provice', methods=['GET', 'POST'])
def company_get_provice():
        if request.method == 'POST':
            PostCode = request.form['PostCode']
            District_id = request.form['District_id']
            Province_id = request.form['Province_id']
            Tambon_id = request.form['Tambon_id']

            condition_where = ""
            if PostCode != '':
                if condition_where != "":
                    condition_where += " AND"
                else:
                    condition_where += " WHERE "
                condition_where += " District_postcode='{0}'".format(PostCode)

            if Tambon_id != '':
                if condition_where != "":
                    condition_where += " AND"
                else:
                    condition_where += " WHERE "
                condition_where += " Tambon_id='{0}'".format(Tambon_id)

            if District_id != '':
                if condition_where != "":
                    condition_where += " AND"
                else:
                    condition_where += " WHERE "
                condition_where += " District_id='{0}'".format(District_id)

            if Province_id != '':
                if condition_where != "":
                    condition_where += " AND"
                else:
                    condition_where += " WHERE "
                condition_where += " Province_id='{0}'".format(Province_id)


            result = MyDBSQL.DB_SELECT("""SELECT tambon.*, district.*, province.* FROM tambon
                                 JOIN district ON tambon.Tambon_districtid = district.District_id
                                 JOIN province ON district.District_provinceid = province.Province_id

                                 {0}

                                  """.format(condition_where))

            # print(result)
            postcode_list = list()
            seen_ids = list()
            for i in result:
                if i['District_postcode'] not in seen_ids:
                    postcode_list.append({"value" : i['District_postcode'], 'text' : i['District_postcode']})
                    seen_ids.append(i['District_postcode'])

            tambon_list = list()
            seen_ids = list()
            for i in result:
                if i['Tambon_id'] not in seen_ids:
                    tambon_list.append({"value" : i['Tambon_id'], 'text' : i['Tambon_name']})
                    seen_ids.append(i['Tambon_id'])

            district_list = list()
            seen_ids = list()
            for i in result:
                if i['District_id'] not in seen_ids:
                    district_list.append({"value" : i['District_id'], 'text' : i['District_name']})
                    seen_ids.append(i['District_id'])

            province_list = list()
            seen_ids = list()
            for i in result:
                if i['Province_id'] not in seen_ids:
                    province_list.append({"value" : i['Province_id'], 'text' : i['Province_name']})
                    seen_ids.append(i['Province_id'])

            return jsonify(postcode_list=postcode_list, district_list=district_list, tambon_list=tambon_list, province_list=province_list)

@company_app.route('/company_inactive', methods=['GET', 'POST'])
def company_inactive():
        if request.method == 'POST':
            company_id = request.form['company_id']
            sql = """UPDATE company SET company_status='Inactive' WHERE company_id='{0}'""".format(company_id)
            MyDBSQL.DB_EXCECUTER(sql)
            return jsonify(status='Success')

@company_app.route('/check_user_name', methods=['GET', 'POST'])
def check_user_name():
    if 'user_name' in session:
        if request.method == 'POST':
            user_username = request.form['user_username']

            check__data = MyDBSQL.DB_SELECT("""SELECT * FROM user
                                                    WHERE
                                                        user_username='{0}'
                                                """.format(user_username))
            if check__data != []:
                return jsonify(status='ข้อมูลการเข้าใช้งานซ้ำ')
            else:
                return jsonify(status='Success')

@company_app.route('/company_add', methods=['GET', 'POST'])
def company_add():
    if 'user_name' in session:
        if request.method == 'GET':

            Tambon_list = MyDBSQL.GET_ALL_TAMBON()
            District_list = MyDBSQL.GET_ALL_DISTRICT()
            Province_list = MyDBSQL.GET_ALL_PROVINCE()
            Postcode_list = list()
            for i in District_list:
                Postcode_list.append(i['District_postcode'])

            user_proivder_list = MyDBSQL.DB_SELECT("SELECT * FROM user WHERE user_role='R0002'")
            return render_template('company_add.html',page_num=3,
                                   Province_list=Province_list,
                                   District_list=District_list,
                                   Tambon_list=Tambon_list,
                                   Postcode_list=Postcode_list,
                                   user_proivder_list=user_proivder_list)

        elif request.method == 'POST':
            file_m = request.files
            form_data = request.form

            count_c = MyDBSQL.GET_COUNT_SYS()['company_id']

            list_keys_variable_company = ['company_name', 'company_brach', 'company_number',
                              'company_total_value', 'company_latitude', 'company_longtitude','customer_address',
                              'company_phone_number',
                              'company_email', 'company_website', 'company_authority', 'company_authority_phone',
                              'company_purchaser', 'company_purchaser_phone', 'company_accounter',
                              'company_accounter_phone', 'company_user_salse_provider']


            company_id = "CP%.7d" % (int(count_c) + 1)
            dict_re = dict()

            dict_re['company_id'] = company_id

            ## Add to user ##
            if session['user_role'] == 'R0002':

                user_salse_company_log_user_id = session['user_id']

                sql = """INSERT INTO `user_salse_company_log`
                (`user_salse_company_log_user_id`, `user_salse_company_log_company_id`)
                VALUES
                ('{0}', '{1}');""".format(user_salse_company_log_user_id,
                company_id)

                MyDBSQL.DB_EXCECUTER(sql)

            # 'company_pic_profile'
            # 'company_pic_map'
            #### COMPANY ####
            for i in list_keys_variable_company:
                dict_re[i] = form_data[i]

            #### USER ####
            dict_user = dict()
            count_u = MyDBSQL.GET_COUNT_SYS()['user_id']

            dict_user['user_id'] = "U%.7d" % (int(count_u) + 1)

            #### CREATE USER IMAGE ####
            try:
                os.mkdir("static/images/users/" + dict_user['user_id'])
            except FileExistsError:
                pass

            if file_m['company_pic_profile'].filename != '':
                dict_re['company_pic_profile'] = file_m['company_pic_profile'].filename
                file_m['company_pic_profile'].save('static/images/users/' + dict_user['user_id'] + '/' + dict_re['company_pic_profile'])
            else:
                dict_re['company_pic_profile'] = ''
                dict_re['branch_company_map'] = ''

            #### CREATE MAP IMAGE ####
            try:
                os.mkdir("static/images/users/" +  dict_user['user_id'] + "/map" )
            except FileExistsError:
                pass

            if file_m['company_pic_map'].filename != '':
                dict_re['company_pic_map'] = file_m['company_pic_map'].filename
                dict_re['branch_company_map'] = file_m['company_pic_map'].filename
                file_m['company_pic_map'].save('static/images/users/' + dict_user['user_id'] + '/map/' + dict_re['company_pic_map'])
            else:
                dict_re['company_pic_map'] = ''

            dict_user['user_username'] = form_data['company_username']
            dict_user['user_password'] = encode_f(form_data['company_password'])
            dict_user['user_firstname'] = dict_re['company_name']
            dict_user['user_lastname'] = dict_re['company_name']
            dict_user['user_role'] = 'R0003'
            dict_user['user_phone'] = dict_re['company_phone_number']
            dict_user['user_pic'] = dict_re['company_pic_profile']
            dict_user['user_commission'] = '0'
            dict_user['user_company_id'] = company_id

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
            """.format(dict_user['user_id'],
            dict_user['user_username'],
            dict_user['user_password'],
            dict_user['user_firstname'],
            dict_user['user_lastname'],
            dict_user['user_role'],
            dict_user['user_phone'],
            dict_user['user_pic'],
            dict_user['user_commission'],
            dict_user['user_company_id'])

            MyDBSQL.DB_EXCECUTER(sql)

            #### USER ####

            MyDBSQL.UPDATE_COUNT_SYS('user_id', int(count_u) + 1)


            branch_id = "BRCH%.7d" % (int(count_c) + 1)
            dict_re['company_brach'] = branch_id
            #### COMPANY ####
            MyDBSQL.INSERT_COMPANY(dict_re['company_id'], dict_re['company_name'],
                                dict_re['company_brach'], dict_re['company_number'],
                                dict_re['company_total_value'], dict_re['company_latitude'],
                                dict_re['company_longtitude'], dict_re['company_pic_profile'],
                                dict_re['company_pic_map'], dict_re['customer_address'],
                                dict_re['company_phone_number'] , dict_re['company_email'],
                                dict_re['company_website'], dict_re['company_authority'], dict_re['company_purchaser'],
                                dict_re['company_purchaser_phone'], dict_re['company_accounter'],
                                dict_re['company_accounter_phone'], dict_user['user_id'],
                                dict_re['company_user_salse_provider'])

            count_b = MyDBSQL.GET_COUNT_SYS()['branch_id']

            list_keys_variable_company = ['branch_name', 'branch_address', 'branch_company_id']




            dict_re['branch_id'] = branch_id

            #### COMPANY ####
            dict_re['branch_name'] = 'สำนักงานใหญ่'
            dict_re['branch_address'] = dict_re['customer_address']
            dict_re['branch_company_id'] = company_id

            #### CREATE MAP IMAGE ####
            try:
                os.mkdir("static/images/company/" +  dict_re['branch_company_id'])
            except FileExistsError:
                pass

            try:
                os.mkdir("static/images/company/" +  dict_re['branch_company_id'] + "/map" )
            except FileExistsError:
                pass

            try:
                os.mkdir("static/images/company/" +  dict_re['branch_company_id'] + "/map/" + dict_re['branch_id'])
            except FileExistsError:
                pass

            MyDBSQL.INSERT_BRANCH(dict_re['branch_id'], dict_re['branch_name'],
                                  dict_re['branch_address'], dict_re['branch_company_id'],
                                  dict_re['branch_company_map'])

            MyDBSQL.UPDATE_COUNT_SYS('branch_id', int(count_b) + 1)

            MyDBSQL.UPDATE_COUNT_SYS('company_id', int(count_c) + 1)

            return redirect('/company')

    else:
        return redirect('/login')


@company_app.route('/company_detail', methods=['GET', 'POST'])
def company_detail():
    if 'user_name' in session:
        if request.method == 'GET':
            company_id = request.args.get('company_id', '?', str)

            COMPANY_DATA = MyDBSQL.DB_SELECT(""" SELECT * FROM company
                                                 JOIN user ON company.company_username_id = user.user_id
                                                 WHERE company_id='{0}'""".format(company_id))[0]

            Tambon_list = MyDBSQL.GET_ALL_TAMBON()
            District_list = MyDBSQL.GET_ALL_DISTRICT()
            Province_list = MyDBSQL.GET_ALL_PROVINCE()
            Postcode_list = list()
            for i in District_list:
                Postcode_list.append(i['District_postcode'])

            user_password = decode_f(COMPANY_DATA['user_password'])
            user_cf_password = decode_f(COMPANY_DATA['user_password'])

            user_proivder_list = MyDBSQL.DB_SELECT("SELECT * FROM user WHERE user_role='R0002'")
            return render_template('company_detail.html',page_num=3,
                                   Province_list=Province_list,
                                   District_list=District_list,
                                   Tambon_list=Tambon_list,
                                   Postcode_list=Postcode_list, COMPANY_DATA=COMPANY_DATA,
                                   user_password=user_password,
                                   user_cf_password=user_cf_password,
                                   user_proivder_list=user_proivder_list)

        elif request.method == 'POST':
            file_m = request.files
            form_data = request.form

            list_keys_variable_company = ['company_name', 'company_brach', 'company_number',
                              'company_total_value', 'company_latitude', 'company_longtitude','customer_address',
                              'company_phone_number',
                              'company_email', 'company_website', 'company_authority', 'company_authority_phone',
                              'company_purchaser', 'company_purchaser_phone', 'company_accounter', 'company_user_salse_provider',
                              'company_accounter_phone', 'company_user_salse_provider']


            company_id = form_data['company_id']
            dict_re = dict()

            dict_re['company_id'] = company_id

            COMPANY_DATA = MyDBSQL.GET_COMPANY_BY_COMPANY_ID(company_id)[0]

            # 'company_pic_profile'
            # 'company_pic_map'
            #### COMPANY ####
            for i in list_keys_variable_company:
                dict_re[i] = form_data[i]

            #### USER ####
            dict_user = dict()
            dict_user['user_id'] = form_data['user_id']
            # count_u = MyDBSQL.GET_COUNT_SYS()['user_id']

            # dict_user['user_id'] = "U%.7d" % (int(count_c) + 1)

            #### CREATE USER IMAGE ####
            try:
                os.mkdir("static/images/users/" + dict_user['user_id'])
            except FileExistsError:
                pass

            if file_m['company_pic_profile'].filename != '':
                dict_re['company_pic_profile'] = file_m['company_pic_profile'].filename
                file_m['company_pic_profile'].save('static/images/users/' + dict_user['user_id'] + '/' + dict_re['company_pic_profile'])
            else:
                dict_re['company_pic_profile'] = COMPANY_DATA['company_pic_profile']

            #### CREATE MAP IMAGE ####
            try:
                os.mkdir("static/images/users/" +  dict_user['user_id'] + "/map" )
            except FileExistsError:
                pass

            if file_m['company_pic_map'].filename != '':
                dict_re['company_pic_map'] = file_m['company_pic_map'].filename
                file_m['company_pic_map'].save('static/images/users/' + dict_user['user_id'] + '/map/' + dict_re['company_pic_map'])
            else:
                dict_re['company_pic_map'] = COMPANY_DATA['company_pic_map']

            # dict_user['user_username'] = form_data['company_username']

            # SS = bytes(form_data['company_password'], 'utf-8')
            # sha256Hash = hashlib.sha256(SS)
            # dict_user['user_password'] = sha256Hash.hexdigest()

            # dict_user['user_firstname'] = dict_re['company_name']
            # dict_user['user_lastname'] = dict_re['company_name']
            # dict_user['user_role'] = 'R0003'
            # dict_user['user_phone'] = dict_re['company_phone_number']
            # dict_user['user_pic'] = dict_re['company_pic_profile']
            # dict_user['user_commission'] = '0'

            company_password = encode_f(form_data['company_password'])


            #### USER ####
            MyDBSQL.DB_EXCECUTER("""UPDATE `user`
                                SET
                                `user_username` = '{1}',
                                `user_password` = '{2}'
                                WHERE `user_id` = '{0}';""".format(form_data['user_id'],
                                form_data['company_username'], company_password
                                ))


            # MyDBSQL.INSERT_USER(dict_user['user_id'], dict_user['user_username'],
            #                     dict_user['user_password'], dict_user['user_firstname'],
            #                     dict_user['user_lastname'],dict_user['user_role'], dict_user['user_phone'],
            #       dict_user['user_pic'], dict_user['user_commission'])

            # MyDBSQL.UPDATE_COUNT_SYS('user_id', int(count_u) + 1)

            #### COMPANY ####
            MyDBSQL.UPDATE_COMPANY(dict_re['company_id'], dict_re['company_name'],
                                dict_re['company_brach'], dict_re['company_number'],
                                dict_re['company_total_value'], dict_re['company_latitude'],
                                dict_re['company_longtitude'], dict_re['company_pic_profile'],
                                dict_re['company_pic_map'], dict_re['customer_address'],
                                dict_re['company_phone_number'] ,dict_re['company_email'],
                                dict_re['company_website'], dict_re['company_authority'],
                                dict_re['company_purchaser'], dict_re['company_purchaser_phone'],
                                dict_re['company_accounter'], dict_re['company_accounter_phone'],
                                dict_re['company_user_salse_provider'])

            return redirect('/company_detail?company_id=' + company_id)

    else:
        return redirect('/login')
