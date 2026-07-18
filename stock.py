# -*- coding: utf-8 -*-
"""
Created on Sun Feb 26 21:37:43 2023

@author: wc341
"""

import os
import os.path
import datetime
import   logging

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

stock_app = Blueprint('stock_app', __name__)

logging.basicConfig(
    level=logging.INFO,  # สำคัญ
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__) 

def _allowed_company_ids(role, user_id):
    return allowed_company_ids(MyDBSQL, role, user_id)

def _company_filter_sql(company_ids):
    if company_ids is None:
        return ""
    if not company_ids:
        return "1=0"
    ids = ["'{0}'".format(str(cid).replace("'", "''")) for cid in company_ids]
    return "t.tire_company_id IN ({0})".format(", ".join(ids))

@stock_app.route('/api/stock', methods=['GET'])
@require_jwt
@require_roles('R0001', 'R0002', 'R0003')
def api_stock_list():
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')
    company_ids = _allowed_company_ids(role, user_id)

    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 10))
    start = (page - 1) * per_page
    search = (request.args.get('search') or '').strip()

    where_parts = ["t.tire_status != 'Inactive'"]
    if company_ids is not None:
        if not company_ids:
            where_parts.append("1=0")
        else:
            ids_sql = ", ".join(["'{0}'".format(str(cid).replace("'", "''")) for cid in company_ids])
            where_parts.append("stock.tire_stock_company_id IN ({0})".format(ids_sql))
    if search:
        safe = search.replace("'", "''")
        like = "%{0}%".format(safe)
        where_parts.append("(" + " OR ".join([
            "t.tire_id LIKE '{0}'".format(like),
            "t.tire_identity LIKE '{0}'".format(like),
            "bt.brand_tire_name LIKE '{0}'".format(like),
            "tsz.tire_size LIKE '{0}'".format(like),
            "comp2.company_name LIKE '{0}'".format(like)
        ]) + ")")
    where_sql = "WHERE " + " AND ".join(where_parts)

    total_row = MyDBSQL.DB_SELECT("""
        SELECT COUNT(*) AS cnt
        FROM tire t
        LEFT JOIN brand_tire bt ON bt.brand_tire_id = t.tire_brand
        LEFT JOIN tire_size tsz ON tsz.tire_size_id = t.tire_size
        LEFT JOIN tire_stock stock ON stock.tire_stock_id = t.tire_id
        LEFT JOIN company comp2 ON comp2.company_id = stock.tire_stock_company_id
        {where}
    """.format(where=where_sql))
    total = int(total_row[0]['cnt']) if total_row else 0

    rows = MyDBSQL.DB_SELECT("""
        SELECT t.tire_id, t.tire_identity, t.tire_generation,
               bt.brand_tire_name, tsz.tire_size,
               COALESCE(comp2.company_name, '') AS company_name,
               COALESCE(stock.tire_stock_company_id, '') AS tire_company_id,
               COALESCE(stock.tire_stock_amount, 0) AS tire_stock_amount
        FROM tire t
        LEFT JOIN brand_tire bt ON bt.brand_tire_id = t.tire_brand
        LEFT JOIN tire_size tsz ON tsz.tire_size_id = t.tire_size
        LEFT JOIN tire_stock stock ON stock.tire_stock_id = t.tire_id
        LEFT JOIN company comp2 ON comp2.company_id = stock.tire_stock_company_id
        {where}
        ORDER BY t.tire_id DESC
        LIMIT {limit} OFFSET {offset}
    """.format(where=where_sql, limit=per_page, offset=start))

    items = []
    for r in rows:
        items.append({
            "id": r.get('tire_id'),
            "identity": r.get('tire_identity', ''),
            "generation": r.get('tire_generation', ''),
            "brand": r.get('brand_tire_name', ''),
            "size": r.get('tire_size', ''),
            "company": r.get('company_name', '') or r.get('tire_company_id', ''),
            "amount": r.get('tire_stock_amount', 0)
        })

    return jsonify(items=items, total=total, page=page, per_page=per_page)

@stock_app.route('/api/stock/on-hand', methods=['GET'])
@require_jwt
def api_stock_on_hand():
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')
    company_ids = _allowed_company_ids(role, user_id)

    company_id = (request.args.get('company_id') or '').strip()
    search = (request.args.get('search') or '').strip()

    where_parts = ["t.tire_status != 'Inactive'", "COALESCE(stock.tire_stock_amount, 0) > 0"]
    if company_id:
        if company_ids is not None and company_id not in company_ids:
            return jsonify(message="Forbidden"), 403
        safe = company_id.replace("'", "''")
        where_parts.append("comp.company_id = '{0}'".format(safe))
    else:
        company_filter = _company_filter_sql(company_ids)
        if company_filter:
            where_parts.append(company_filter)

    if search:
        safe = search.replace("'", "''")
        like = "%{0}%".format(safe)
        where_parts.append("(" + " OR ".join([
            "t.tire_id LIKE '{0}'".format(like),
            "t.tire_identity LIKE '{0}'".format(like),
            "bt.brand_tire_name LIKE '{0}'".format(like),
            "tsz.tire_size LIKE '{0}'".format(like),
            "comp.company_name LIKE '{0}'".format(like)
        ]) + ")")

    where_sql = "WHERE " + " AND ".join(where_parts)

    logger.info("where_sql=%s", where_sql) 

    rows = MyDBSQL.DB_SELECT("""
        SELECT t.tire_id, t.tire_identity, t.tire_generation,
               bt.brand_tire_name, tsz.tire_size, comp.company_name, t.tire_company_id,
               COALESCE(stock.tire_stock_amount, 0) AS tire_stock_amount
        FROM tire t
        LEFT JOIN brand_tire bt ON bt.brand_tire_id = t.tire_brand
        LEFT JOIN tire_size tsz ON tsz.tire_size_id = t.tire_size 
        LEFT JOIN tire_stock stock ON stock.tire_stock_id = t.tire_id 
        LEFT JOIN company comp ON stock.tire_stock_company_id =  comp.company_id  
        {where}
        ORDER BY t.tire_id DESC
        LIMIT 50
    """.format(where=where_sql))

    items = []
    for r in rows:
        items.append({
            "id": r.get('tire_id'),
            "identity": r.get('tire_identity', ''),
            "generation": r.get('tire_generation', ''),
            "brand": r.get('brand_tire_name', ''),
            "size": r.get('tire_size', ''),
            "company": r.get('company_name', '') or r.get('tire_company_id', ''),
            "amount": r.get('tire_stock_amount', 0)
        })

    return jsonify(items=items)

@stock_app.route('/api/stock/<tire_id>/adjust', methods=['POST'])
@require_jwt
def api_stock_adjust(tire_id):
    role = g.jwt.get('user_role')
    if role != 'R0001':
        return jsonify(message="Forbidden"), 403

    data = request.get_json(silent=True) or {}
    method = (data.get('method') or '').strip().lower()
    amount_raw = data.get('amount', '')
    try:
        amount = float(amount_raw)
    except Exception:
        return jsonify(message="Invalid amount"), 400
    if amount <= 0:
        return jsonify(message="Amount must be greater than 0"), 400

    tire_rows = MyDBSQL.DB_SELECT("SELECT tire_company_id FROM tire WHERE tire_id='{0}'".format(tire_id))
    tire_company_id = tire_rows[0].get('tire_company_id', '') if tire_rows else ''
    if not tire_company_id:
        return jsonify(message="Tire company not found"), 400

    stock_rows = MyDBSQL.DB_SELECT(
        "SELECT * FROM tire_stock WHERE tire_stock_id='{0}' AND tire_stock_company_id='{1}'".format(
            tire_id, tire_company_id
        )
    )
    if not stock_rows:
        return jsonify(message="Stock not found"), 404
    stock_data = stock_rows[0]
    current = float(stock_data.get('tire_stock_amount', 0))

    if method not in ('add', 'minus'):
        return jsonify(message="Invalid method"), 400

    delta = amount if method == 'add' else -amount
    new_stock = current + delta
    if new_stock < 0:
        return jsonify(message="Stock cannot be negative"), 400

    MyDBSQL.UPDATE_STOCK(tire_id, ("%.2f" % new_stock), tire_company_id)

    log_method = 'เพิ่ม' if method == 'add' else 'ลด'
    timestamp = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
    sql = """INSERT INTO `tire_stock_log`
        (`tire_stock_log_id`, `tire_stock_log_createtimestamp`, `tire_stock_log_method`, `tire_stock_log_amount`)
        VALUES ('{0}', '{1}', '{2}', '{3}');""".format(tire_id, timestamp, log_method, amount)
    MyDBSQL.DB_EXCECUTER(sql)

    return jsonify(status="Success", amount=("%.2f" % new_stock))

###BRANCH###
@stock_app.route('/stock', methods=['GET', 'POST'])
def stock_f():
    if 'user_name' in session:
        if request.method == 'GET':
            company_id = request.args.get('company_id')
            Branch_list = MyDBSQL.GET_BRANCH_BY_CID(company_id)
            
            TIRE_list = MyDBSQL.DB_SELECT("""SELECT tire.*, tire_stock.* FROM tire
                                          JOIN tire_stock ON tire.tire_id=tire_stock.tire_stock_id
                                          AND tire_stock.tire_stock_company_id = tire.tire_company_id
                                          """)
            
            TIRE_LIST_BRAND = MyDBSQL.GET_ALL_BRAND_TIRE()
            TIRE_DICT_BRAND = dict()
            for i in TIRE_LIST_BRAND:
                TIRE_DICT_BRAND[i['brand_tire_id']] = i['brand_tire_name']
            
            
            return render_template('stock.html',page_num=9, Branch_list=Branch_list, company_id=company_id,
                                   TIRE_list=TIRE_list, TIRE_DICT_BRAND=TIRE_DICT_BRAND)
        elif request.method == 'POST':
            pass
    else:
        return redirect('/login')
    
@stock_app.route('/stock_minus', methods=['GET', 'POST'])
def stock_minus():
    if 'user_name' in session:
        if request.method == 'GET':
            tire_id = request.args.get('tire_id')
            TIRE_DATA = MyDBSQL.GET_TIRE_BY_ID(tire_id)[0]
            return render_template('stock_minus.html',page_num=9, tire_id=tire_id, TIRE_DATA=TIRE_DATA)
        
        elif request.method == 'POST':

            if session['user_role'] == 'R0001':
                tire_id = request.form['tire_id']
                amount = request.form['Amount']
                tire_rows = MyDBSQL.DB_SELECT("SELECT tire_company_id FROM tire WHERE tire_id='{0}'".format(tire_id))
                tire_company_id = tire_rows[0].get('tire_company_id', '') if tire_rows else ''
                stock_data = MyDBSQL.DB_SELECT(
                    "SELECT * FROM tire_stock WHERE tire_stock_id='{0}' AND tire_stock_company_id='{1}'".format(
                        tire_id, tire_company_id
                    )
                )[0]
                
                new_stock = float(stock_data['tire_stock_amount']) + float(amount)
                
                MyDBSQL.UPDATE_STOCK(tire_id, ("%.2f" % new_stock), tire_company_id)
                
                logmanagement_method = 'ลด'
                
                timestamp = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
                
                MyDBSQL.INSERT_LOG_STOCK(tire_id, timestamp, logmanagement_method,
                                         amount)
                
                return redirect('/stock')
            else:
                '200'

    else:
        return redirect('/login')
    
@stock_app.route('/stock_add', methods=['GET', 'POST'])
def stock_add():
    if 'user_name' in session:
        if request.method == 'GET':
            tire_id = request.args.get('tire_id')
            sql = """SELECT tire.*, brand_tire.* FROM tire 
                     JOIN brand_tire ON tire.tire_brand = brand_tire.brand_tire_id;
                     WHERE tire.tire_id='{0}'""".format(tire_id)
                     
            TIRE_DATA = MyDBSQL.DB_SELECT(sql)[0]
            
            return render_template('stock_add.html',page_num=9, tire_id=tire_id, TIRE_DATA=TIRE_DATA)
        
        elif request.method == 'POST':

            if session['user_role'] == 'R0001':
                tire_id = request.form['tire_id']
                amount = request.form['Amount']
                tire_rows = MyDBSQL.DB_SELECT("SELECT tire_company_id FROM tire WHERE tire_id='{0}'".format(tire_id))
                tire_company_id = tire_rows[0].get('tire_company_id', '') if tire_rows else ''
                stock_data = MyDBSQL.DB_SELECT(
                    "SELECT * FROM tire_stock WHERE tire_stock_id='{0}' AND tire_stock_company_id='{1}'".format(
                        tire_id, tire_company_id
                    )
                )[0]
                
                new_stock = float(stock_data['tire_stock_amount']) + float(amount)
                
                MyDBSQL.UPDATE_STOCK(tire_id, ("%.2f" % new_stock), tire_company_id)
                
                logmanagement_method = 'เพิ่ม'
                
                timestamp = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
                
                MyDBSQL.INSERT_STOCK_LOG(tire_id, timestamp, logmanagement_method,
                                         amount)
                
                return redirect('/stock')
            else:
                '200'

    else:
        return redirect('/login')
    
    
@stock_app.route('/stock_detail', methods=['GET', 'POST'])
def stock_detail():
    if 'user_name' in session:
        if request.method == 'GET':
            company_id = request.args.get('branch_id', '?', str)
            
            COMPANY_DATA = MyDBSQL.GET_COMPANY_BY_COMPANY_ID(company_id)[0]
            
            Tambon_list = MyDBSQL.GET_ALL_TAMBON()
            District_list = MyDBSQL.GET_ALL_DISTRICT()
            Province_list = MyDBSQL.GET_ALL_PROVINCE()
            Postcode_list = list()
            for i in District_list:
                Postcode_list.append(i['District_postcode'])
                
            return render_template('branch_detail.html',page_num=9,
                                   Province_list=Province_list,
                                   District_list=District_list,
                                   Tambon_list=Tambon_list,
                                   Postcode_list=Postcode_list, COMPANY_DATA=COMPANY_DATA)
        
        elif request.method == 'POST':
            file_m = request.files
            form_data = request.form

            list_keys_variable_company = ['company_name', 'company_brach', 'company_number',
                              'company_total_value', 'company_latitude', 'company_longtitude','customer_address',
                              'company_phone_number',
                              'company_email', 'company_website', 'company_authority', 'company_authority_phone',
                              'company_purchaser', 'company_purchaser_phone', 'company_accounter', 'company_accounter_phone']
            
            
            company_id = form_data['company_id']
            dict_re = dict()
            
            dict_re['company_id'] = company_id

            
            #### COMPANY ####
            MyDBSQL.UPDATE_BRANCH(dict_re['company_id'], dict_re['company_name'],
                                dict_re['company_brach'], dict_re['company_number'],
                                dict_re['company_total_value'], dict_re['company_latitude'],
                                dict_re['company_longtitude'], dict_re['company_pic_profile'],
                                dict_re['company_pic_map'], dict_re['customer_address'],
                                dict_re['company_phone_number'] ,dict_re['company_email'],
                                dict_re['company_website'], dict_re['company_authority'],
                                dict_re['company_purchaser'], dict_re['company_purchaser_phone'],
                                dict_re['company_accounter'], dict_re['company_accounter_phone'])
            
            return redirect('/company_detail?company_id=' + company_id) 

    else:
        return redirect('/login')
