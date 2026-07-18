# -*- coding: utf-8 -*-

import os
import sys
import os.path
import bcrypt
import time
import logging
import ast
import json
import datetime
import hashlib

from flask import Flask, Blueprint, send_file, request, abort , jsonify, render_template, url_for, redirect, session, send_from_directory, g

from DBSQL import DBSQL
MyDBSQL = DBSQL()

logger = logging.getLogger(__name__)

dashboard_app = Blueprint('dashboard',__name__)

import re
from flask import request, session, redirect, render_template
from api_auth import require_jwt

def _allowed_company_ids(role, user_id):
    if role == 'R0001':
        return None
    if role == 'R0002':
        rows = MyDBSQL.DB_SELECT(
            "SELECT company_id FROM company WHERE company_user_salse_provider='{0}'".format(user_id)
        )
        return [r['company_id'] for r in rows]
    if role in ('R0003', 'R0004'):
        rows = MyDBSQL.DB_SELECT(
            "SELECT company_id FROM company WHERE company_username_id='{0}'".format(user_id)
        )
        return [r['company_id'] for r in rows]
    user_row = MyDBSQL.DB_SELECT(
        "SELECT user_company_id FROM user WHERE user_id='{0}'".format(user_id)
    )
    return [user_row[0]['user_company_id']] if user_row else []

def _car_company_filter(company_ids, alias="c"):
    if company_ids is None:
        return ""
    if not company_ids:
        return "1=0"
    like_parts = []
    for cid in company_ids:
        cid = str(cid).strip().replace("'", "''")
        like_parts.append("{0}.car_company LIKE '{1} - %'".format(alias, cid))
        like_parts.append("{0}.car_company LIKE '{1}-%'".format(alias, cid))
    return "(" + " OR ".join(like_parts) + ")"


@dashboard_app.route('/dashboard', methods=['GET'])
def dashboard():
    t0 = time.perf_counter()
    t_user = 0.0
    # --- auth แบบเร็ว (ตัดงานทั้งหมดทันที) ---
    if 'user_name' not in session:
        return redirect('/login')

    role = session.get('user_role')
    user_id = session.get('user_id')

    # --- เตรียม company_id เฉพาะ role ที่ต้อง filter ---
    company_id = None
    if role in ('R0002', 'R0003'):
        tu0 = time.perf_counter()
        # แนะนำ: ถ้าเก็บ user_company_id ไว้ใน session ตั้งแต่ login จะตัด query นี้ออกได้
        user_row = MyDBSQL.DB_SELECT(
            f"SELECT user_company_id FROM user WHERE user_id='{user_id}' LIMIT 1"
        )
        tu1 = time.perf_counter()
        t_user = (tu1 - tu0) * 1000
        if user_row:
            company_id = str(user_row[0]['user_company_id']).strip()

        # กันค่าประหลาดนิดนึง (optional แต่ช่วยปลอดภัย)
        if not company_id or not re.fullmatch(r"[A-Za-z0-9_\-]+", company_id):
            company_id = None

    # --- เงื่อนไข filter บริษัท (แทน SUBSTRING_INDEX ให้เร็วกว่า + มีโอกาสใช้ index ได้) ---
    where_sql = ""
    if role in ('R0002', 'R0003') and company_id:
        # สมมติรูปแบบ car_company = "COMPANYID - Company Name"
        where_sql = f"WHERE c.car_company LIKE '{company_id} - %'"

    # --- query เดียว: นับทั้งหมด + นับ serviced (มี log อย่างน้อย 1) ---
    sql = f"""
        SELECT
            COUNT(*) AS car_all,
            COALESCE(SUM(
                EXISTS(
                    SELECT 1
                    FROM car_check_log l
                    WHERE l.car_check_log_car_id = c.car_id
                    LIMIT 1
                )
            ), 0) AS count_serviced
        FROM car c
        {where_sql}
    """
    td0 = time.perf_counter()
    stat = MyDBSQL.DB_SELECT(sql)


    car_all = int(stat[0]['car_all'] or 0) if stat else 0
    count_serviced = int(stat[0]['count_serviced'] or 0) if stat else 0
    count_not_serviced = car_all - count_serviced

    td1 = time.perf_counter()



    tr0 = time.perf_counter()
    resp = render_template('dashboard.html',
                           page_num=1,
                           count_serviced=count_serviced,
                           count_not_serviced=count_not_serviced,
                           car_all=car_all)
    tr1 = time.perf_counter()

    t1 = time.perf_counter()
    logger.warning(
        "dashboard timing: total=%.1fms userQ=%.1fms statQ=%.1fms render=%.1fms",
        (t1 - t0) * 1000, t_user, (td1 - td0) * 1000, (tr1 - tr0) * 1000
    )

    return resp


    #return render_template(
    #    'dashboard.html',
    #    page_num=1,
    #    count_serviced=count_serviced,
    #    count_not_serviced=count_not_serviced,
    #    car_all=car_all
    #)

@dashboard_app.route('/api/dashboard', methods=['GET'])
@require_jwt
def dashboard_api():
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')
    filter_user_id = (request.args.get('user_id') or '').strip()

    start_date = request.args.get('start_date', '').strip()
    end_date = request.args.get('end_date', '').strip()
    range_start = ''
    range_end = ''
    date_filter = ''
    date_col = "DATE(STR_TO_DATE(l.car_check_log_check_date, '%d-%m-%Y %H:%i'))"
    if start_date:
        try:
            range_start = datetime.datetime.strptime(start_date, "%Y-%m-%d").strftime("%Y-%m-%d")
        except Exception:
            return jsonify(message="Invalid start_date"), 400
    if end_date:
        try:
            range_end = datetime.datetime.strptime(end_date, "%Y-%m-%d").strftime("%Y-%m-%d")
        except Exception:
            return jsonify(message="Invalid end_date"), 400
    if range_start and range_end:
        date_filter = "{0} BETWEEN '{1}' AND '{2}'".format(date_col, range_start, range_end)
    elif range_start:
        date_filter = "{0} >= '{1}'".format(date_col, range_start)
    elif range_end:
        date_filter = "{0} <= '{1}'".format(date_col, range_end)

    company_ids = _allowed_company_ids(role, user_id)
    car_filter = _car_company_filter(company_ids, "c")
    where_sql = ("WHERE " + car_filter) if car_filter else ""

    where_sql_condition = where_sql

    if date_filter:
        where_sql_condition = (where_sql_condition + (" AND " if where_sql_condition else "WHERE ") + date_filter)

    if filter_user_id:
        # ensure selected user is within allowed companies
        if company_ids is not None:
            urows = MyDBSQL.DB_SELECT(
                "SELECT user_company_id FROM user WHERE user_id='{0}'".format(filter_user_id.replace("'", "''"))
            )
            if not urows or urows[0].get('user_company_id') not in company_ids:
                return jsonify(message="Forbidden"), 403

    user_check_filter = ""
    if filter_user_id:
        safe_uid = filter_user_id.replace("'", "''")
        user_check_filter = " AND l.car_check_log_user_id = '{0}'".format(safe_uid)

    sql = """
        SELECT
            COUNT(*) AS car_all,
            COALESCE(SUM(
                EXISTS(
                    SELECT 1
                    FROM car_check_log l
                    WHERE l.car_check_log_car_id = c.car_id
                    {user_filter}
                    LIMIT 1
                )
            ), 0) AS count_serviced
        FROM car c
        {where}
    """.format(where=where_sql, user_filter=user_check_filter)

    stat = MyDBSQL.DB_SELECT(sql)
    car_all = int(stat[0]['car_all'] or 0) if stat else 0
    count_serviced = int(stat[0]['count_serviced'] or 0) if stat else 0
    count_not_serviced = car_all - count_serviced

    company_where = ""
    if company_ids is None:
        company_where = "WHERE company_status = 'Active'"
    elif company_ids:
        ids = ", ".join(["'{}'".format(cid) for cid in company_ids])
        company_where = "WHERE company_id IN ({0}) AND company_status = 'Active'".format(ids)
    else:
        company_where = "WHERE 1=0"

    companies_row = MyDBSQL.DB_SELECT("SELECT COUNT(*) AS cnt FROM company {0};".format(company_where))
    companies_active = int(companies_row[0]['cnt']) if companies_row else 0

    user_where = ""
    if company_ids is None:
        user_where = "WHERE user_commission != 'Inactive'"
    elif company_ids:
        ids = ", ".join(["'{}'".format(cid) for cid in company_ids])
        user_where = "WHERE user_company_id IN ({0}) AND user_commission != 'Inactive'".format(ids)
    else:
        user_where = "WHERE 1=0"
    users_row = MyDBSQL.DB_SELECT("SELECT COUNT(*) AS cnt FROM user {0};".format(user_where))
    users_active = int(users_row[0]['cnt']) if users_row else 0

    tire_where = ""
    if company_ids is None:
        tire_where = "WHERE tire_status != 'Inactive'"
    elif company_ids:
        ids = ", ".join(["'{}'".format(cid) for cid in company_ids])
        tire_where = "WHERE tire_company_id IN ({0}) AND tire_status != 'Inactive'".format(ids)
    else:
        tire_where = "WHERE 1=0"
    tires_row = MyDBSQL.DB_SELECT("SELECT COUNT(*) AS cnt FROM tire {0};".format(tire_where))
    tires_active = int(tires_row[0]['cnt']) if tires_row else 0

    check_where = "WHERE 1=1 and l.car_check_log_user_id is not null  "
    if car_filter:
        check_where += " AND " + car_filter
    if date_filter:
        check_where += " AND " + date_filter
    if filter_user_id:
        check_where += " AND l.car_check_log_user_id = '{0}'".format(filter_user_id.replace("'", "''"))

    checks_today = 0
    checks_7d = 0
    checks_range = 0
    if date_filter:
        checks_range_row = MyDBSQL.DB_SELECT("""
            SELECT COUNT(*) AS cnt
            FROM car_check_log l
            JOIN car c ON c.car_id = l.car_check_log_car_id
            {where}
        """.format(where=check_where))
        checks_range = int(checks_range_row[0]['cnt']) if checks_range_row else 0
    else:
        checks_today_row = MyDBSQL.DB_SELECT("""
            SELECT COUNT(*) AS cnt
            FROM car_check_log l
            JOIN car c ON c.car_id = l.car_check_log_car_id
            {where}
            AND DATE(STR_TO_DATE(l.car_check_log_check_date, '%d-%m-%Y %H:%i')) = CURDATE()
        """.format(where=check_where))
        checks_today = int(checks_today_row[0]['cnt']) if checks_today_row else 0

        checks_7d_row = MyDBSQL.DB_SELECT("""
            SELECT COUNT(*) AS cnt
            FROM car_check_log l
            JOIN car c ON c.car_id = l.car_check_log_car_id
            {where}
            AND STR_TO_DATE(l.car_check_log_check_date, '%d-%m-%Y %H:%i') >= DATE_SUB(NOW(), INTERVAL 7 DAY)
        """.format(where=check_where))
        checks_7d = int(checks_7d_row[0]['cnt']) if checks_7d_row else 0

    recent_rows = MyDBSQL.DB_SELECT("""
        SELECT
        l.car_check_log_id,
        l.car_check_log_check_distance,
        c.car_registration_number,
        cmp.company_name,

        (
            SELECT COUNT(*)
            FROM car_check_log l3
            JOIN car c3 ON c3.car_id = l3.car_check_log_car_id
            {where_l3}
            AND l3.car_check_log_car_id = l.car_check_log_car_id
        ) AS count_log,

        DATE_FORMAT(STR_TO_DATE(l.car_check_log_check_date, '%d-%m-%Y %H:%i'), '%d-%m-%Y %H:%i') AS car_check_log_check_date

        FROM car_check_log l
        JOIN car c ON c.car_id = l.car_check_log_car_id
        JOIN company cmp ON c.car_company = CONCAT(cmp.company_id, ' - ', cmp.company_brach)

        {where}

        AND NOT EXISTS (
        SELECT 1
        FROM car_check_log l2
        WHERE l2.car_check_log_car_id = l.car_check_log_car_id
            AND (
            STR_TO_DATE(l2.car_check_log_check_date, '%d-%m-%Y %H:%i')
                > STR_TO_DATE(l.car_check_log_check_date, '%d-%m-%Y %H:%i')
            OR (
                STR_TO_DATE(l2.car_check_log_check_date, '%d-%m-%Y %H:%i')
                = STR_TO_DATE(l.car_check_log_check_date, '%d-%m-%Y %H:%i')
                AND l2.car_check_log_id > l.car_check_log_id
            )
            )
        )

        ORDER BY STR_TO_DATE(l.car_check_log_check_date, '%d-%m-%Y %H:%i') DESC, l.car_check_log_id DESC
        LIMIT 50;
        """.format(
            where=check_where,
            where_l3=check_where.replace(" l.", " l3.").replace(" c.", " c3.")
        ))

    recent_checks = [
        {
            "id": r.get('car_check_log_id'),
            "car_registration": r.get('car_registration_number', ''),
            "check_date": r.get('car_check_log_check_date', ''),
            "distance": r.get('car_check_log_check_distance', ''),
            "company_name": r.get('company_name', ''),
            "count_log" : r.get('count_log')
        }
        for r in recent_rows
    ]

    low_where = "WHERE t.tire_status != 'Inactive'"
    if company_ids is not None:
        if company_ids:
            ids = ", ".join(["'{}'".format(cid) for cid in company_ids])
            low_where += " AND t.tire_company_id IN ({0})".format(ids)
        else:
            low_where += " AND 1=0"
    low_where += " AND ts.tire_stock_amount <= 5"
    low_rows = MyDBSQL.DB_SELECT("""
        SELECT t.tire_id, t.tire_identity, bt.brand_tire_name, ts.tire_stock_amount
        FROM tire_stock ts
        JOIN tire t ON t.tire_id = ts.tire_stock_id
            AND ts.tire_stock_company_id = t.tire_company_id
        LEFT JOIN brand_tire bt ON bt.brand_tire_id = t.tire_brand
        {where}
        ORDER BY ts.tire_stock_amount ASC
        LIMIT 5
    """.format(where=low_where))
    low_stock = [
        {
            "tire_id": r.get('tire_id'),
            "identity": r.get('tire_identity', ''),
            "brand": r.get('brand_tire_name', ''),
            "amount": r.get('tire_stock_amount', 0)
        }
        for r in low_rows
    ]

    user_chart_rows = MyDBSQL.DB_SELECT("""
        SELECT
            l.car_check_log_user_id AS user_id,
            u.user_username,
            u.user_firstname,
            u.user_lastname,
            COUNT(*) AS cnt
        FROM car_check_log l
        JOIN car c ON c.car_id = l.car_check_log_car_id
        LEFT JOIN user u ON u.user_id = l.car_check_log_user_id
        {where}
        GROUP BY l.car_check_log_user_id, u.user_username, u.user_firstname, u.user_lastname
        ORDER BY cnt DESC, u.user_username ASC
        LIMIT 10
    """.format(where=check_where))

    checks_by_user = []
    for r in user_chart_rows:
        first = r.get('user_firstname', '') or ''
        last = r.get('user_lastname', '') or ''
        name = "{0} {1}".format(first, last).strip()
        username = r.get('user_username', '') or r.get('user_id', '')
        label = "{0} - {1}".format(username, name).strip(" -")
        checks_by_user.append({
            "user_id": r.get('user_id', ''),
            "label": label,
            "count": int(r.get('cnt') or 0)
        })

    return jsonify(
        car_all=car_all,
        count_serviced=count_serviced,
        count_not_serviced=count_not_serviced,
        companies_active=companies_active,
        users_active=users_active,
        tires_active=tires_active,
        checks_today=checks_today,
        checks_7d=checks_7d,
        checks_range=checks_range,
        range_start=range_start,
        range_end=range_end,
        recent_checks=recent_checks,
        low_stock=low_stock,
        checks_by_user=checks_by_user
    )


@dashboard_app.route('/api/dashboard/users', methods=['GET'])
@require_jwt
def dashboard_users():
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')
    company_ids = _allowed_company_ids(role, user_id)

    where_parts = ["user_commission != 'Inactive'"]
    if company_ids is None:
        pass
    elif company_ids:
        ids = ", ".join(["'{}'".format(cid) for cid in company_ids])
        where_parts.append("user_company_id IN ({0})".format(ids))
    else:
        where_parts.append("1=0")

    where_sql = "WHERE " + " AND ".join(where_parts)
    rows = MyDBSQL.DB_SELECT("""
        SELECT user_id, user_username, user_firstname, user_lastname
        FROM user
        {where}
        ORDER BY user_username ASC
    """.format(where=where_sql))

    items = []
    for r in rows:
        name = "{0} {1}".format(r.get('user_firstname', ''), r.get('user_lastname', '')).strip()
        label = "{0} - {1}".format(r.get('user_username', ''), name).strip(" -")
        items.append({"id": r.get('user_id'), "label": label})

    return jsonify(items=items)




