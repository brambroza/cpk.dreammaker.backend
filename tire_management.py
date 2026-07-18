# -*- coding: utf-8 -*-
"""
Created on Mon Jan 30 01:31:03 2023

@author: BankWC
"""

import os
import os.path

from flask import (
                   Blueprint,
                   request,
                   jsonify,
                   render_template,
                   redirect,
                   session,
                   g
                   )

from DBSQL import DBSQL
MyDBSQL = DBSQL()
from api_auth import require_jwt
from role_policy import allowed_company_ids, require_roles

tire_app = Blueprint('tire_app', __name__)

def _allowed_company_ids(role, user_id):
    return allowed_company_ids(MyDBSQL, role, user_id)

def _company_filter_sql(company_ids):
    if company_ids is None:
        return ""
    if not company_ids:
        return "1=0"
    ids = ["'{0}'".format(str(cid).replace("'", "''")) for cid in company_ids]
    return "t.tire_company_id IN ({0})".format(", ".join(ids))

def _save_tire_image(file_obj, tire_id):
    if not file_obj or getattr(file_obj, "filename", "") == "":
        return ""
    os.makedirs("static/images/tire/" + tire_id, exist_ok=True)
    filename = file_obj.filename
    file_obj.save('static/images/tire/' + tire_id + '/' + filename)
    return filename

def _image_url(tire_id, filename):
    if not filename:
        return ""
    return "/static/images/tire/{0}/{1}".format(tire_id, filename)

@tire_app.route('/api/brand-tires', methods=['GET', 'POST'])
@require_jwt
def api_brand_tires():
    if request.method == 'GET':
        search = (request.args.get('search') or '').strip()
        sql = "SELECT brand_tire_id, brand_tire_name FROM brand_tire"
        if search:
            safe = search.replace("'", "''")
            sql += " WHERE brand_tire_id LIKE '%{0}%' OR brand_tire_name LIKE '%{0}%'".format(safe)
        sql += " ORDER BY brand_tire_name ASC"
        rows = MyDBSQL.DB_SELECT(sql)
        items = [{"id": r['brand_tire_id'], "name": r['brand_tire_name']} for r in rows]
        return jsonify(items=items)

    if g.jwt.get('user_role') != 'R0001':
        return jsonify(message="Forbidden"), 403

    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    if not name:
        return jsonify(message="Missing name"), 400
    count_e = MyDBSQL.GET_COUNT_SYS()['brand_tire_id']
    brand_tire_id = "BRT%.7d" % (int(count_e) + 1)
    MyDBSQL.INSERT_BRAND_TIRE(brand_tire_id, name)
    MyDBSQL.UPDATE_COUNT_SYS('brand_tire_id', int(count_e) + 1)
    return jsonify(id=brand_tire_id, name=name)

@tire_app.route('/api/brand-tires/<brand_id>', methods=['PUT', 'DELETE'])
@require_jwt
@require_roles('R0001')
def api_brand_tire_detail(brand_id):
    if request.method == 'DELETE':
        sql = "DELETE FROM `brand_tire` WHERE brand_tire_id='{0}';".format(brand_id)
        MyDBSQL.DB_EXCECUTER(sql)
        return jsonify(status="Success")

    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    if not name:
        return jsonify(message="Missing name"), 400
    MyDBSQL.UPDATE_BRAND_TIRE(brand_id, name)
    return jsonify(status="Success")

@tire_app.route('/api/tire-sizes', methods=['GET', 'POST'])
@require_jwt
def api_tire_sizes():
    if request.method == 'GET':
        search = (request.args.get('search') or '').strip()
        sql = "SELECT tire_size_id, tire_size FROM tire_size"
        if search:
            safe = search.replace("'", "''")
            sql += " WHERE tire_size_id LIKE '%{0}%' OR tire_size LIKE '%{0}%'".format(safe)
        sql += " ORDER BY tire_size ASC"
        rows = MyDBSQL.DB_SELECT(sql)
        items = [{"id": r['tire_size_id'], "size": r['tire_size']} for r in rows]
        return jsonify(items=items)

    role = g.jwt.get('user_role')
    if role != 'R0001':
        return jsonify(message="Forbidden"), 403

    data = request.get_json(silent=True) or {}
    size = (data.get('size') or '').strip()
    if not size:
        return jsonify(message="Missing size"), 400
    count_e = MyDBSQL.GET_COUNT_SYS()['brand_tire_id']
    tire_size_id = "SZ%.7d" % (int(count_e) + 1)
    MyDBSQL.DB_EXCECUTER("""INSERT INTO `tire_size`
                            (`tire_size_id`, `tire_size`)
                            VALUES
                            ('{0}', '{1}');""".format(tire_size_id, size))
    MyDBSQL.UPDATE_COUNT_SYS('brand_tire_id', int(count_e) + 1)
    return jsonify(id=tire_size_id, size=size)

@tire_app.route('/api/tire-sizes/<size_id>', methods=['PUT', 'DELETE'])
@require_jwt
def api_tire_size_detail(size_id):
    role = g.jwt.get('user_role')
    if role != 'R0001':
        return jsonify(message="Forbidden"), 403

    if request.method == 'DELETE':
        sql = "DELETE FROM `tire_size` WHERE tire_size_id='{0}';".format(size_id)
        MyDBSQL.DB_EXCECUTER(sql)
        return jsonify(status="Success")

    data = request.get_json(silent=True) or {}
    size = (data.get('size') or '').strip()
    if not size:
        return jsonify(message="Missing size"), 400
    sql = "UPDATE `tire_size` SET `tire_size`='{1}' WHERE `tire_size_id`='{0}';".format(size_id, size)
    MyDBSQL.DB_EXCECUTER(sql)
    return jsonify(status="Success")

@tire_app.route('/api/tires/options', methods=['GET'])
@require_jwt
def api_tire_options():
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')
    company_ids = _allowed_company_ids(role, user_id)

    companies = []
    if company_ids is None:
        rows = MyDBSQL.DB_SELECT("SELECT company_id, company_name FROM company")
    elif company_ids:
        ids = ", ".join(["'{}'".format(cid) for cid in company_ids])
        rows = MyDBSQL.DB_SELECT(
            "SELECT company_id, company_name FROM company WHERE company_id IN ({0})".format(ids)
        )
    else:
        rows = []
    for r in rows:
        companies.append({"value": r['company_id'], "label": r['company_name']})

    brands = [{"value": b['brand_tire_id'], "label": b['brand_tire_name']} for b in MyDBSQL.DB_SELECT(
        "SELECT brand_tire_id, brand_tire_name FROM brand_tire ORDER BY brand_tire_name"
    )]
    sizes = [{"value": s['tire_size_id'], "label": s['tire_size']} for s in MyDBSQL.DB_SELECT(
        "SELECT tire_size_id, tire_size FROM tire_size ORDER BY tire_size"
    )]

    return jsonify(companies=companies, brands=brands, sizes=sizes)

@tire_app.route('/api/tires/simple', methods=['GET'])
@require_jwt
def api_tires_simple():
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')
  #  company_ids = _allowed_company_ids(role, user_id)
    search = (request.args.get('search') or '').strip()

    where_parts = ["t.tire_status != 'Inactive'"]
   # company_filter = _company_filter_sql(company_ids)
   # if company_filter:
    #    where_parts.append(company_filter)
    if search:
        safe = search.replace("'", "''")
        like = "%{0}%".format(safe)
        where_parts.append("(" + " OR ".join([
            "t.tire_id LIKE '{0}'".format(like),
            "t.tire_identity LIKE '{0}'".format(like),
            "t.tire_generation LIKE '{0}'".format(like),
            "bt.brand_tire_name LIKE '{0}'".format(like),
            "tsz.tire_size LIKE '{0}'".format(like)
        ]) + ")")
    where_sql = "WHERE " + " AND ".join(where_parts)

    rows = MyDBSQL.DB_SELECT("""
        SELECT t.tire_id, t.tire_identity, t.tire_generation, t.tire_brand, t.tire_dive,
               bt.brand_tire_name, tsz.tire_size
        FROM tire t
        LEFT JOIN brand_tire bt ON bt.brand_tire_id = t.tire_brand
        LEFT JOIN tire_size tsz ON tsz.tire_size_id = t.tire_size
        {where}
        ORDER BY t.tire_id DESC
         
    """.format(where=where_sql))

    items = []
    for r in rows:
        label = "{0} | {1} | {2}".format(
            r.get('brand_tire_name', ''),
            r.get('tire_identity', ''),
            r.get('tire_size', '')
        ).strip()
        items.append({
            "id": r.get('tire_id'),
            "label": label,
            "brand_id": r.get('tire_brand', ''),
            "brand_name": r.get('brand_tire_name', ''),
            "size": r.get('tire_size', ''),
            "identity": r.get('tire_identity', ''),
            "generation": r.get('tire_generation', ''),
            "tread_depth": r.get('tire_dive', '')
        })

    return jsonify(items=items)

@tire_app.route('/api/tires', methods=['GET', 'POST'])
@require_jwt
def api_tires():
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')
    company_ids = _allowed_company_ids(role, user_id)

    if request.method == 'GET':
        if role not in ('R0001', 'R0002', 'R0003'):
            return jsonify(message="Forbidden"), 403
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 10))
        start = (page - 1) * per_page
        search = (request.args.get('search') or '').strip()

        where_parts = ["t.tire_status != 'Inactive'"]
        company_filter = _company_filter_sql(company_ids)
        if company_filter:
            where_parts.append(company_filter)
        if search:
            safe = search.replace("'", "''")
            like = "%{0}%".format(safe)
            where_parts.append("(" + " OR ".join([
                "t.tire_id LIKE '{0}'".format(like),
                "t.tire_identity LIKE '{0}'".format(like),
                "t.tire_generation LIKE '{0}'".format(like),
                "bt.brand_tire_name LIKE '{0}'".format(like),
                "tsz.tire_size LIKE '{0}'".format(like),
                "comp.company_name LIKE '{0}'".format(like)
            ]) + ")")
        where_sql = "WHERE " + " AND ".join(where_parts)

        total_row = MyDBSQL.DB_SELECT("""
            SELECT COUNT(*) AS cnt
            FROM tire t
            LEFT JOIN brand_tire bt ON bt.brand_tire_id = t.tire_brand
            LEFT JOIN tire_size tsz ON tsz.tire_size_id = t.tire_size
            LEFT JOIN company comp ON comp.company_id = t.tire_company_id
            {where}
        """.format(where=where_sql))
        total = int(total_row[0]['cnt']) if total_row else 0

        rows = MyDBSQL.DB_SELECT("""
            SELECT t.tire_id, t.tire_brand, t.tire_size, t.tire_identity,
                   t.tire_dive, t.tire_price, t.tire_generation, t.tire_status,
                   t.tire_company_id, t.tire_pric1, t.tire_pric2, t.tire_pric3,
                   t.tire_pric_m, bt.brand_tire_name,
                   tsz.tire_size AS tire_size_name, comp.company_name,
                   COALESCE(stock.tire_stock_amount, 0) AS tire_stock_amount
            FROM tire t
            LEFT JOIN brand_tire bt ON bt.brand_tire_id = t.tire_brand
            LEFT JOIN tire_size tsz ON tsz.tire_size_id = t.tire_size
            LEFT JOIN company comp ON comp.company_id = t.tire_company_id
            LEFT JOIN tire_stock stock ON stock.tire_stock_id = t.tire_id
                AND stock.tire_stock_company_id = t.tire_company_id
            {where}
            ORDER BY t.tire_id DESC
            LIMIT {limit} OFFSET {offset}
        """.format(where=where_sql, limit=per_page, offset=start))

        items = []
        for r in rows:
            items.append({
                "id": r.get('tire_id'),
                "brand_id": r.get('tire_brand'),
                "brand_name": r.get('brand_tire_name', r.get('tire_brand')),
                "size_id": r.get('tire_size'),
                "size_name": r.get('tire_size_name', ''),
                "identity": r.get('tire_identity', ''),
                "dive": r.get('tire_dive', ''),
                "price": r.get('tire_price', ''),
                "generation": r.get('tire_generation', ''),
                "status": r.get('tire_status', ''),
                "company_id": r.get('tire_company_id', ''),
                "company_name": r.get('company_name', ''),
                "stock_amount": r.get('tire_stock_amount', 0),
                "image1": _image_url(r.get('tire_id'), r.get('tire_pric1')),
                "image2": _image_url(r.get('tire_id'), r.get('tire_pric2')),
                "image3": _image_url(r.get('tire_id'), r.get('tire_pric3')),
                "image_main": _image_url(r.get('tire_id'), r.get('tire_pric_m'))
            })

        return jsonify(items=items, total=total, page=page, per_page=per_page)

    # POST create
    if role != 'R0001':
        return jsonify(message="Forbidden"), 403
    data = {}
    files = {}
    if request.content_type and request.content_type.startswith("multipart/form-data"):
        data = request.form.to_dict()
        files = request.files
    else:
        data = request.get_json(silent=True) or {}

    required = ['tire_brand', 'tire_size', 'tire_identity', 'tire_dive', 'tire_price', 'tire_generation']
    for key in required:
        if not data.get(key):
            return jsonify(message="Missing {0}".format(key)), 400

    count_e = MyDBSQL.GET_COUNT_SYS()['tire_id']
    tire_id = "TR%.7d" % (int(count_e) + 1)

    tire_company_id = (data.get('tire_company_id') or '').strip()
    if company_ids is not None:
        if not tire_company_id:
            return jsonify(message="Missing tire_company_id"), 400
        if tire_company_id not in company_ids:
            return jsonify(message="Forbidden"), 403

    tire_pric1 = _save_tire_image(files.get('tire_pric1') if files else None, tire_id)
    tire_pric2 = _save_tire_image(files.get('tire_pric2') if files else None, tire_id)
    tire_pric3 = _save_tire_image(files.get('tire_pric3') if files else None, tire_id)
    tire_pric_m = _save_tire_image(files.get('tire_pric_m') if files else None, tire_id)

    sql = """INSERT INTO `tire`
    (`tire_id`, `tire_brand`, `tire_size`,
     `tire_identity`, `tire_dive`, `tire_price`,
     `tire_pric1`, `tire_pric2`, `tire_pric3`,
     `tire_pric_m`, `tire_generation`, `tire_status`,
     `tire_company_id`)
    VALUES
    ('{0}', '{1}', '{2}',
     '{3}', '{4}', '{5}',
     '{6}', '{7}', '{8}',
     '{9}', '{10}', '{11}',
     '{12}');""".format(
        tire_id,
        data['tire_brand'],
        data['tire_size'],
        data['tire_identity'],
        data['tire_dive'],
        data['tire_price'],
        tire_pric1,
        tire_pric2,
        tire_pric3,
        tire_pric_m,
        data['tire_generation'],
        'Active',
        tire_company_id
    )
    MyDBSQL.DB_EXCECUTER(sql)
    MyDBSQL.DB_EXCECUTER("""INSERT INTO `tire_stock`
    (`tire_stock_id`, `tire_stock_company_id`, `tire_stock_amount`)
    VALUES ('{0}', '{1}', '0');""".format(tire_id, tire_company_id))
    MyDBSQL.UPDATE_COUNT_SYS('tire_id', int(count_e) + 1)
    return jsonify(status="Success", id=tire_id)

@tire_app.route('/api/tires/<tire_id>', methods=['GET', 'PUT', 'DELETE'])
@require_jwt
def api_tire_detail(tire_id):
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')
    company_ids = _allowed_company_ids(role, user_id)

    tire_rows = MyDBSQL.DB_SELECT("SELECT * FROM tire WHERE tire_id='{0}'".format(tire_id))
    if not tire_rows:
        return jsonify(message="Tire not found"), 404
    tire = tire_rows[0]

    if company_ids is not None:
        if tire.get('tire_company_id', '') not in company_ids:
            return jsonify(message="Forbidden"), 403

    if request.method == 'GET':
        if role not in ('R0001', 'R0002', 'R0003'):
            return jsonify(message="Forbidden"), 403
        return jsonify({
            "id": tire.get('tire_id'),
            "tire_brand": tire.get('tire_brand'),
            "tire_size": tire.get('tire_size'),
            "tire_identity": tire.get('tire_identity'),
            "tire_dive": tire.get('tire_dive'),
            "tire_price": tire.get('tire_price'),
            "tire_generation": tire.get('tire_generation'),
            "tire_company_id": tire.get('tire_company_id', ''),
            "tire_pric1": _image_url(tire.get('tire_id'), tire.get('tire_pric1')),
            "tire_pric2": _image_url(tire.get('tire_id'), tire.get('tire_pric2')),
            "tire_pric3": _image_url(tire.get('tire_id'), tire.get('tire_pric3')),
            "tire_pric_m": _image_url(tire.get('tire_id'), tire.get('tire_pric_m'))
        })

    if role != 'R0001':
        return jsonify(message="Forbidden"), 403

    if request.method == 'DELETE':
        sql = "UPDATE tire SET tire_status='Inactive' WHERE tire_id='{0}'".format(tire_id)
        MyDBSQL.DB_EXCECUTER(sql)
        return jsonify(status="Success")

    data = {}
    files = {}
    if request.content_type and request.content_type.startswith("multipart/form-data"):
        data = request.form.to_dict()
        files = request.files
    else:
        data = request.get_json(silent=True) or {}

    tire_brand = data.get('tire_brand', tire.get('tire_brand'))
    tire_size = data.get('tire_size', tire.get('tire_size'))
    tire_identity = data.get('tire_identity', tire.get('tire_identity'))
    tire_dive = data.get('tire_dive', tire.get('tire_dive'))
    tire_price = data.get('tire_price', tire.get('tire_price'))
    tire_generation = data.get('tire_generation', tire.get('tire_generation'))
    tire_company_id = data.get('tire_company_id', tire.get('tire_company_id', ''))

    if company_ids is not None and tire_company_id not in company_ids:
        return jsonify(message="Forbidden"), 403

    tire_pric1 = _save_tire_image(files.get('tire_pric1') if files else None, tire_id) or tire.get('tire_pric1', '')
    tire_pric2 = _save_tire_image(files.get('tire_pric2') if files else None, tire_id) or tire.get('tire_pric2', '')
    tire_pric3 = _save_tire_image(files.get('tire_pric3') if files else None, tire_id) or tire.get('tire_pric3', '')
    tire_pric_m = _save_tire_image(files.get('tire_pric_m') if files else None, tire_id) or tire.get('tire_pric_m', '')

    sql = """UPDATE `tire` SET
        `tire_brand` = '{1}',
        `tire_size` = '{2}',
        `tire_identity` = '{3}',
        `tire_dive` = '{4}',
        `tire_price` = '{5}',
        `tire_pric1` = '{6}',
        `tire_pric2` = '{7}',
        `tire_pric3` = '{8}',
        `tire_pric_m` = '{9}',
        `tire_generation` = '{10}',
        `tire_company_id` = '{11}'
        WHERE
        `tire_id` = '{0}'
    """.format(
        tire_id,
        tire_brand,
        tire_size,
        tire_identity,
        tire_dive,
        tire_price,
        tire_pric1,
        tire_pric2,
        tire_pric3,
        tire_pric_m,
        tire_generation,
        tire_company_id
    )
    MyDBSQL.DB_EXCECUTER(sql)
    return jsonify(status="Success")

####TIRE####
@tire_app.route('/tire_stock')
def tire_stock():
    if 'user_name' in session:

        sql = """SELECT * FROM tire JOIN tire_size ON tire_size.tire_size_id = tire.tire_size WHERE tire_status != 'Inactive'"""
        TIRE_list = MyDBSQL.DB_SELECT(sql)

        # if session['user_role'] == 'R0001':
        #     sql = """SELECT * FROM tire WHERE tire_status != 'Inactive'"""
        #     TIRE_list = MyDBSQL.DB_SELECT(sql)

        # elif session['user_role'] == 'R0002':
        #     # TIRE_LIST = MyDBSQL.DB_SELECT("SELECT * FROM user_salse_company_log WHERE user_salse_company_log_user_id='{0}'".format(session['user_id']))

        #     Company_list = MyDBSQL.DB_SELECT("""SELECT * FROM company
        #                                      WHERE company_user_salse_provider='{0}'
        #                                      """.format(session['user_id']))

        #     TIRE_list = list()
        #     for i in Company_list:
        #         TIRE_list_ldb = MyDBSQL.DB_SELECT("""SELECT * FROM tire
        #                                       WHERE tire_company_id LIKE '%{0}%'
        #                                       AND tire_status != 'Inactive';""".format(i['company_id']))
        #         for j in TIRE_list_ldb:
        #             if i['company_id'] == j['tire_company_id']:
        #                 TIRE_list.append(j)

        # else:
        #     USER_DATA = MyDBSQL.DB_SELECT("SELECT * FROM user WHERE user_id='{0}'".format(session['user_id']))[0]
        #     sql = """SELECT * FROM tire WHERE tire_company_id='{0}' AND tire_status != 'Inactive'""".format(USER_DATA['user_company_id'])
        #     TIRE_list = MyDBSQL.DB_SELECT(sql)

        TIRE_LIST_BRAND = MyDBSQL.GET_ALL_BRAND_TIRE()
        TIRE_DICT_BRAND = dict()
        for i in TIRE_LIST_BRAND:
            TIRE_DICT_BRAND[i['brand_tire_id']] = i['brand_tire_name']

        Company_LIST = MyDBSQL.DB_SELECT("SELECT * FROM company")
        Company_dict = dict()
        for i in Company_LIST:
            Company_dict[i['company_id']] = i['company_name']

        return render_template('tire_stock.html',page_num=5, TIRE_list=TIRE_list, all_of_tire = len(TIRE_list),
                               TIRE_DICT_BRAND=TIRE_DICT_BRAND, Company_dict=Company_dict
                               )

    else:
        return redirect('/login')

@tire_app.route('/tire_inactive', methods=['GET', 'POST'])
def company_inactive():
        if request.method == 'POST':
            tire_id = request.form['tire_id']
            sql = """UPDATE tire SET tire_status='Inactive' WHERE tire_id='{0}'""".format(tire_id)
            MyDBSQL.DB_EXCECUTER(sql)
            return jsonify(status='Success')

@tire_app.route('/_brand_tire_add', methods=['POST'])
def _brand_tire_add():
    if 'user_name' in session:
        # Product_list = MyDBSQL.GET_ALL_PRODUCT()
        count_e = MyDBSQL.GET_COUNT_SYS()['brand_tire_id']

        brand_tire_id = "BRT%.7d" % (int(count_e) + 1)
        brand_tire_name = request.form['brand_new_name']

        MyDBSQL.INSERT_BRAND_TIRE(brand_tire_id, brand_tire_name)

        MyDBSQL.UPDATE_COUNT_SYS('brand_tire_id', int(count_e) + 1)

        return jsonify(ID=brand_tire_id, name=brand_tire_name)

    else:
        return redirect('/login')

@tire_app.route('/tire_size_setting', methods=['GET'])
def tire_size_setting():
    if 'user_name' in session:
        if session['user_role'] == 'R0001':
            TIRE_LIST_BRAND = MyDBSQL.DB_SELECT("SELECT * FROM tire_size;")
            return render_template('tire_size_list.html',page_num=53, TIRE_LIST_BRAND=TIRE_LIST_BRAND)
    else:
        return redirect('/login')

@tire_app.route('/_tire_size_add', methods=['POST'])
def _tire_size_add():
    if 'user_name' in session:
        # Product_list = MyDBSQL.GET_ALL_PRODUCT()
        count_e = MyDBSQL.GET_COUNT_SYS()['brand_tire_id']

        tire_size_id = "SZ%.7d" % (int(count_e) + 1)
        assign_size = request.form['assign_size']

        MyDBSQL.DB_EXCECUTER("""INSERT INTO `tire_size`
                                (`tire_size_id`, `tire_size`)
                                VALUES
                                ('{0}', '{1}');""".format(tire_size_id,
                                assign_size))

        MyDBSQL.UPDATE_COUNT_SYS('brand_tire_id', int(count_e) + 1)

        return jsonify(ID=tire_size_id, name=assign_size)

    else:
        return redirect('/login')

@tire_app.route('/brand_confirm_delete_tire_size', methods=['GET', 'POST'])
def brand_confirm_delete_tire_size():
    if 'user_name' in session:
        if request.method == 'GET':
            BRAND_TIRE_list = MyDBSQL.GET_ALL_BRAND_TIRE()
            return render_template('tire_add.html',page_num=5, BRAND_TIRE_list=BRAND_TIRE_list)
        elif request.method == 'POST':
            brand_tire_id = request.form['ids']

            sql_tire_stock = """DELETE FROM `tire_size` WHERE tire_size_id = '{0}';""".format(brand_tire_id)

            MyDBSQL.DB_EXCECUTER(sql_tire_stock)

            return jsonify(status='Success')

    else:
        return redirect('/login')

@tire_app.route('/check_tire', methods=['POST'])
def check_tire():
    if 'user_name' in session:
        if request.method == 'POST':
            tire_size = request.form['tire_size']
            tire_brand = request.form['tire_brand']
            tire_identity = request.form['tire_identity']

            check_tire_data = MyDBSQL.DB_SELECT("""SELECT * FROM tire
                                                    WHERE
                                                        tire_size='{0}'
                                                    AND tire_brand='{1}'
                                                    AND tire_identity='{2}'
                                                """.format(tire_size, tire_brand, tire_identity))
            if check_tire_data != []:
                return jsonify(status='ข้อมูลยางซ้ำ')
            else:
                return jsonify(status='Success')

@tire_app.route('/tire_add', methods=['GET', 'POST'])
def tire_add():
    if 'user_name' in session:
        if request.method == 'GET':

            if session['user_role'] == 'R0001':
                sql = """SELECT * FROM company"""
                COMPANY_LIST = MyDBSQL.DB_SELECT(sql)

            elif session['user_role'] == 'R0002':
                COMPANY_LIST = MyDBSQL.DB_SELECT("""SELECT * FROM company
                                                 WHERE company_user_salse_provider='{0}'
                                                 """.format(session['user_id']))
            else:
                Company_id = MyDBSQL.DB_SELECT("SELECT * FROM user WHERE user_id='{0}'".format(session['user_id']))[0]['user_company_id']
                COMPANY_LIST = MyDBSQL.DB_SELECT("""SELECT * FROM company
                                                  WHERE company_id='{0}'
                                                  """.format(Company_id))

            BRAND_TIRE_list = MyDBSQL.GET_ALL_BRAND_TIRE()
            BRAND_TIRE = list()
            BRAND_TIRE_C = list()

            for i in BRAND_TIRE_list:
                if i['brand_tire_name'] not in BRAND_TIRE_C:
                    BRAND_TIRE_C.append(i['brand_tire_name'])
                    BRAND_TIRE.append(i)

            tire_size_list = MyDBSQL.DB_SELECT("SELECT * FROM tire_size")

            return render_template('tire_add.html',page_num=5,
                                   BRAND_TIRE_list=BRAND_TIRE,
                                   COMPANY_LIST=COMPANY_LIST,
                                   tire_size_list=tire_size_list)

        elif request.method == 'POST':
            file_m = request.files

            if session['user_role'] == 'R0003':
                count_e = MyDBSQL.GET_COUNT_SYS()['tire_id']
                tire_id = "TR%.7d" % (int(count_e) + 1)

                tire_brand = request.form['tire_brand']
                tire_size = request.form['tire_size']
                tire_identity = request.form['tire_identity']
                tire_dive = request.form['tire_dive']
                tire_price = request.form['tire_price']
                tire_generation = request.form['tire_generation']

                try:
                    os.mkdir("static/images/tire/" + tire_id)
                except FileExistsError:
                    pass

                #### CREATE IMAGE 1 ####

                if file_m['tire_pric1'].filename != '':
                    tire_pric1 = file_m['tire_pric1'].filename
                    file_m['tire_pric1'].save('static/images/tire/' + tire_id + '/' + tire_pric1)
                else:
                    tire_pric1 = ''

                #### CREATE IMAGE 2 ####

                if file_m['tire_pric2'].filename != '':
                    tire_pric2 = file_m['tire_pric2'].filename
                    file_m['tire_pric2'].save('static/images/tire/' + tire_id + '/' + tire_pric2)
                else:
                    tire_pric2 = ''

                #### CREATE IMAGE 3 ####

                if file_m['tire_pric3'].filename != '':
                    tire_pric3 = file_m['tire_pric3'].filename
                    file_m['tire_pric3'].save('static/images/tire/' + tire_id + '/' + tire_pric3)
                else:
                    tire_pric3 = ''

                #### CREATE IMAGE MAG ####

                if file_m['tire_pric_m'].filename != '':
                    tire_pric_m = file_m['tire_pric_m'].filename
                    file_m['tire_pric_m'].save('static/images/tire/' + tire_id + '/' + tire_pric_m)
                else:
                    tire_pric_m = ''

                USER_DATA = MyDBSQL.DB_SELECT("SELECT * FROM user WHERE user_id='{0}';".format(session['user_id']))[0]

                tire_status = 'Active'
                tire_company_id = USER_DATA['user_company_id']

                sql = """INSERT INTO `tire`
                (`tire_id`, `tire_brand`, `tire_size`,
                 `tire_identity`, `tire_dive`, `tire_price`,
                 `tire_pric1`, `tire_pric2`, `tire_pric3`,
                 `tire_pric_m`, `tire_generation`, `tire_status`,
                 `tire_company_id`)
                VALUES
                ('{0}', '{1}', '{2}',
                 '{3}', '{4}', '{5}',
                 '{6}', '{7}', '{8}',
                 '{9}', '{10}', '{11}',
                 '{12}');
                """.format(tire_id, tire_brand, tire_size,
                tire_identity, tire_dive, tire_price,
                tire_pric1, tire_pric2, tire_pric3,
                tire_pric_m, tire_generation, tire_status,
                tire_company_id)

                MyDBSQL.DB_EXCECUTER(sql)

                sql_tire_stock = """INSERT INTO `tire_stock`
                (`tire_stock_id`,
                `tire_stock_company_id`,
                `tire_stock_amount`)
                VALUES
                ('{0}',
                '{1}',
                '0');""".format(tire_id, tire_company_id)

                MyDBSQL.DB_EXCECUTER(sql_tire_stock)

                MyDBSQL.UPDATE_COUNT_SYS('tire_id', int(count_e) + 1)

            elif session['user_role'] == 'R0001' or session['user_role'] == 'R0002':

                # company_list = list()
                # for i in request.form:
                #     if 'company_set_' in i:
                #         company_list.append(request.form[i])

                # for company in company_list:
                count_e = MyDBSQL.GET_COUNT_SYS()['tire_id']
                tire_id = "TR%.7d" % (int(count_e) + 1)

                tire_brand = request.form['tire_brand']
                tire_size = request.form['tire_size']
                tire_identity = request.form['tire_identity']
                tire_dive = request.form['tire_dive']
                tire_price = request.form['tire_price']
                tire_generation = request.form['tire_generation']

                try:
                    os.mkdir("static/images/tire/" + tire_id)
                except FileExistsError:
                    pass

                #### CREATE IMAGE 1 ####

                if file_m['tire_pric1'].filename != '':
                    tire_pric1 = file_m['tire_pric1'].filename
                    file_m['tire_pric1'].save('static/images/tire/' + tire_id + '/' + tire_pric1)
                else:
                    tire_pric1 = ''

                #### CREATE IMAGE 2 ####

                if file_m['tire_pric2'].filename != '':
                    tire_pric2 = file_m['tire_pric2'].filename
                    file_m['tire_pric2'].save('static/images/tire/' + tire_id + '/' + tire_pric2)
                else:
                    tire_pric2 = ''

                #### CREATE IMAGE 3 ####

                if file_m['tire_pric3'].filename != '':
                    tire_pric3 = file_m['tire_pric3'].filename
                    file_m['tire_pric3'].save('static/images/tire/' + tire_id + '/' + tire_pric3)
                else:
                    tire_pric3 = ''

                #### CREATE IMAGE MAG ####

                if file_m['tire_pric_m'].filename != '':
                    tire_pric_m = file_m['tire_pric_m'].filename
                    file_m['tire_pric_m'].save('static/images/tire/' + tire_id + '/' + tire_pric_m)
                else:
                    tire_pric_m = ''

                USER_DATA = MyDBSQL.DB_SELECT("SELECT * FROM user WHERE user_id='{0}';".format(session['user_id']))[0]

                tire_status = 'Active'
                tire_company_id = ''

                sql = """INSERT INTO `tire`
                (`tire_id`, `tire_brand`, `tire_size`,
                 `tire_identity`, `tire_dive`, `tire_price`,
                 `tire_pric1`, `tire_pric2`, `tire_pric3`,
                 `tire_pric_m`, `tire_generation`, `tire_status`,
                 `tire_company_id`)
                VALUES
                ('{0}', '{1}', '{2}',
                 '{3}', '{4}', '{5}',
                 '{6}', '{7}', '{8}',
                 '{9}', '{10}', '{11}',
                 '{12}');
                """.format(tire_id, tire_brand, tire_size,
                tire_identity, tire_dive, tire_price,
                tire_pric1, tire_pric2, tire_pric3,
                tire_pric_m, tire_generation, tire_status,
                tire_company_id)

                MyDBSQL.DB_EXCECUTER(sql)

                sql_tire_stock = """INSERT INTO `tire_stock`
                (`tire_stock_id`,
                `tire_stock_company_id`,
                `tire_stock_amount`)
                VALUES
                ('{0}',
                '{1}',
                '0');""".format(tire_id, tire_company_id)

                MyDBSQL.DB_EXCECUTER(sql_tire_stock)

                MyDBSQL.UPDATE_COUNT_SYS('tire_id', int(count_e) + 1)
            return redirect('/tire_stock')

    else:
        return redirect('/login')

@tire_app.route('/tire_detail', methods=['GET', 'POST'])
def tire_detail():
    if 'user_name' in session:
        if request.method == 'GET':
            tire_id = request.args.get('tire_id', '?', str)

            BRAND_TIRE_list = MyDBSQL.GET_ALL_BRAND_TIRE()
            TIRE_DATA = MyDBSQL.GET_TIRE_BY_ID(tire_id)[0]

            tire_size_list = MyDBSQL.DB_SELECT("SELECT * FROM tire_size")

            BRAND_TIRE = list()
            BRAND_TIRE_C = list()

            for i in BRAND_TIRE_list:
                if i['brand_tire_name'] not in BRAND_TIRE_C:
                    BRAND_TIRE_C.append(i['brand_tire_name'])
                    BRAND_TIRE.append(i)

            return render_template('tire_detail.html',page_num=5, BRAND_TIRE_list=BRAND_TIRE,
                                   TIRE_DATA=TIRE_DATA, tire_size_list=tire_size_list)
        elif request.method == 'POST':
            file_m = request.files
            tire_id = request.form['tire_id']

            TIRE_DATA = MyDBSQL.GET_TIRE_BY_ID(tire_id)[0]

            tire_brand = request.form['tire_brand']
            tire_size = request.form['tire_size']
            tire_identity = request.form['tire_identity']
            tire_dive = request.form['tire_dive']
            tire_price = request.form['tire_price']
            tire_generation = request.form['tire_generation']

            try:
                os.mkdir("static/images/tire/" + tire_id)
            except FileExistsError:
                pass

            #### CREATE IMAGE 1 ####

            if file_m['tire_pric1'].filename != '':
                tire_pric1 = file_m['tire_pric1'].filename
                file_m['tire_pric1'].save('static/images/tire/' + tire_id + '/' + tire_pric1)
            else:
                tire_pric1 = TIRE_DATA['tire_pric1']

            #### CREATE IMAGE 2 ####

            if file_m['tire_pric2'].filename != '':
                tire_pric2 = file_m['tire_pric2'].filename
                file_m['tire_pric2'].save('static/images/tire/' + tire_id + '/' + tire_pric2)
            else:
                tire_pric2 = TIRE_DATA['tire_pric2']

            #### CREATE IMAGE 3 ####

            if file_m['tire_pric3'].filename != '':
                tire_pric3 = file_m['tire_pric3'].filename
                file_m['tire_pric3'].save('static/images/tire/' + tire_id + '/' + tire_pric3)
            else:
                tire_pric3 = TIRE_DATA['tire_pric3']

            #### CREATE IMAGE MAG ####

            if file_m['tire_pric_m'].filename != '':
                tire_pric_m = file_m['tire_pric_m'].filename
                file_m['tire_pric_m'].save('static/images/tire/' + tire_id + '/' + tire_pric_m)
            else:
                tire_pric_m = TIRE_DATA['tire_pric_m']

            MyDBSQL.UPDATE_TIRE(tire_id, tire_brand, tire_size, tire_identity,
                tire_dive, tire_price, tire_pric1,
                tire_pric2, tire_pric3, tire_pric_m, tire_generation)

            return redirect('/tire_detail?tire_id=' + tire_id)

    else:
        return redirect('/login')
