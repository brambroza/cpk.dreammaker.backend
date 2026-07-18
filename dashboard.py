# -*- coding: utf-8 -*-
 
import os
import sys
import os.path
import bcrypt
import time
import ast
import json
import datetime
import hashlib

from flask import Flask, Blueprint, send_file, request, abort , jsonify, render_template, url_for, redirect, session, send_from_directory, g
from DBSQL import DBSQL
MyDBSQL = DBSQL()

dashboard_app = Blueprint('dashboard',__name__)

import re
from flask import request, session, redirect, render_template
from api_auth import require_jwt
from role_policy import allowed_company_ids

def _allowed_company_ids(role, user_id):
    return allowed_company_ids(MyDBSQL, role, user_id)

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


def _sales_tracking_dates():
    start_date = (request.args.get('start_date') or '').strip()
    end_date = (request.args.get('end_date') or '').strip()
    today = datetime.date.today()
    if not start_date:
        start_date = today.replace(month=1, day=1).isoformat()
    if not end_date:
        end_date = today.isoformat()
    try:
        start = datetime.datetime.strptime(start_date, "%Y-%m-%d").date()
        end = datetime.datetime.strptime(end_date, "%Y-%m-%d").date()
    except ValueError:
        return None, None, (jsonify(message="Invalid date filter"), 400)
    if start > end:
        return None, None, (jsonify(message="start_date must be before end_date"), 400)
    return start, end, None


def _sales_tracking_scope(role, current_user_id, selected_user_id):
    if role == 'R0001':
        return selected_user_id, None
    if role == 'R0002':
        if selected_user_id and selected_user_id != current_user_id:
            return None, (jsonify(message="Forbidden"), 403)
        return current_user_id, None
    return None, (jsonify(message="Forbidden"), 403)


@dashboard_app.route('/api/sales-tracking', methods=['GET'])
@require_jwt
def sales_tracking():
    """Summarise completed car inspections for the sales provider assigned to each company."""
    role = g.jwt.get('user_role')
    current_user_id = g.jwt.get('user_id')
    requested_user_id = (request.args.get('user_id') or '').strip()
    start, end, date_error = _sales_tracking_dates()
    if date_error:
        return date_error
    selected_user_id, scope_error = _sales_tracking_scope(role, current_user_id, requested_user_id)
    if scope_error:
        return scope_error

    month_keys = []
    cursor = start.replace(day=1)
    while cursor <= end:
        month_keys.append(cursor.strftime("%Y-%m"))
        cursor = (cursor.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)

    user_where = ["u.user_role = 'R0002'", "u.user_commission = 'Active'"]
    if selected_user_id:
        user_where.append("u.user_id = '{0}'".format(selected_user_id.replace("'", "''")))
    date_column = "DATE(STR_TO_DATE(l.car_check_log_check_date, '%d-%m-%Y %H:%i'))"
    rows = MyDBSQL.DB_SELECT("""
        SELECT u.user_id, u.user_username, u.user_firstname, u.user_lastname,
               DATE_FORMAT(STR_TO_DATE(l.car_check_log_check_date, '%d-%m-%Y %H:%i'), '%Y-%m') AS month_key,
               COUNT(l.car_check_log_id) AS total
        FROM user u
        LEFT JOIN company comp ON comp.company_user_salse_provider = u.user_id AND comp.company_status != 'Inactive'
        LEFT JOIN car c ON TRIM(SUBSTRING_INDEX(REPLACE(c.car_company, ' - ', '-'), '-', 1)) = comp.company_id AND c.car_status != 'Inactive'
        LEFT JOIN car_check_log l ON l.car_check_log_car_id = c.car_id
            AND {date_column} BETWEEN '{start}' AND '{end}'
        WHERE {where}
        GROUP BY u.user_id, u.user_username, u.user_firstname, u.user_lastname, month_key
        ORDER BY u.user_username ASC, month_key ASC
    """.format(date_column=date_column, start=start.isoformat(), end=end.isoformat(), where=" AND ".join(user_where)))

    summary = {}
    for row in rows:
        user_id = row.get('user_id')
        if user_id not in summary:
            name = "{0} {1}".format(row.get('user_firstname', ''), row.get('user_lastname', '')).strip()
            summary[user_id] = {
                "id": user_id,
                "label": "{0} - {1}".format(row.get('user_username', ''), name).strip(" -"),
                "months": {key: 0 for key in month_keys},
            }
        key = row.get('month_key')
        if key in summary[user_id]["months"]:
            summary[user_id]["months"][key] = int(row.get('total') or 0)

    items = []
    for item in summary.values():
        total = sum(item["months"].values())
        items.append({**item, "total": total, "average": round(total / max(1, len(month_keys)), 1)})
    staff = [{"id": item["id"], "label": item["label"]} for item in items]
    return jsonify(months=month_keys, items=items, staff=staff, start_date=start.isoformat(), end_date=end.isoformat())


@dashboard_app.route('/api/sales-tracking/<sales_id>/jobs', methods=['GET'])
@require_jwt
def sales_tracking_jobs(sales_id):
    role = g.jwt.get('user_role')
    current_user_id = g.jwt.get('user_id')
    start, end, date_error = _sales_tracking_dates()
    if date_error:
        return date_error
    selected_user_id, scope_error = _sales_tracking_scope(role, current_user_id, sales_id)
    if scope_error or not selected_user_id:
        return scope_error or (jsonify(message="Forbidden"), 403)

    safe_sales_id = sales_id.replace("'", "''")
    rows = MyDBSQL.DB_SELECT("""
        SELECT comp.company_name, br.branch_name, c.car_registration_number,
               l.car_check_log_id, l.car_check_log_check_date
        FROM company comp
        JOIN car c ON TRIM(SUBSTRING_INDEX(REPLACE(c.car_company, ' - ', '-'), '-', 1)) = comp.company_id
        JOIN car_check_log l ON l.car_check_log_car_id = c.car_id
        LEFT JOIN branch br ON br.branch_id = TRIM(SUBSTRING_INDEX(REPLACE(c.car_company, ' - ', '-'), '-', -1))
        WHERE comp.company_user_salse_provider = '{sales_id}'
          AND comp.company_status != 'Inactive' AND c.car_status != 'Inactive'
          AND DATE(STR_TO_DATE(l.car_check_log_check_date, '%d-%m-%Y %H:%i')) BETWEEN '{start}' AND '{end}'
        ORDER BY STR_TO_DATE(l.car_check_log_check_date, '%d-%m-%Y %H:%i') DESC, l.car_check_log_id DESC
    """.format(sales_id=safe_sales_id, start=start.isoformat(), end=end.isoformat()))
    items = []
    for row in rows:
        company = row.get('company_name', '')
        if row.get('branch_name'):
            company = "{0} - {1}".format(company, row['branch_name'])
        items.append({"id": row.get('car_check_log_id'), "company": company, "registration": row.get('car_registration_number', ''), "check_date": row.get('car_check_log_check_date', '')})
    return jsonify(items=items, total=len(items), start_date=start.isoformat(), end_date=end.isoformat())

@dashboard_app.route('/dashboard', methods=['GET'])
def dashboard():
    # --- auth แบบเร็ว (ตัดงานทั้งหมดทันที) ---
    if 'user_name' not in session:
        return redirect('/login')

    role = session.get('user_role')
    user_id = session.get('user_id')

    # --- เตรียม company_id เฉพาะ role ที่ต้อง filter ---
    company_id = None
    if role in ('R0002', 'R0003'):
        # แนะนำ: ถ้าเก็บ user_company_id ไว้ใน session ตั้งแต่ login จะตัด query นี้ออกได้
        user_row = MyDBSQL.DB_SELECT(
            f"SELECT user_company_id FROM user WHERE user_id='{user_id}' LIMIT 1"
        )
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

    stat = MyDBSQL.DB_SELECT(sql)
    car_all = int(stat[0]['car_all'] or 0) if stat else 0
    count_serviced = int(stat[0]['count_serviced'] or 0) if stat else 0
    count_not_serviced = car_all - count_serviced

    return render_template(
        'dashboard.html',
        page_num=1,
        count_serviced=count_serviced,
        count_not_serviced=count_not_serviced,
        car_all=car_all
    )

@dashboard_app.route('/api/dashboard', methods=['GET'])
@require_jwt
def dashboard_api():
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')
    filter_user_id = (request.args.get('user_id') or '').strip()

    start_date = request.args.get('start_date', '').strip()
    end_date = request.args.get('end_date', '').strip()
    range_start = range_end = date_filter = ''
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

    date_col = "DATE(STR_TO_DATE(l.car_check_log_check_date, '%d-%m-%Y %H:%i'))"
    date_col_l3 = "DATE(STR_TO_DATE(l3.car_check_log_check_date, '%d-%m-%Y %H:%i'))"
    if range_start and range_end:
        date_filter    = "{0} BETWEEN '{1}' AND '{2}'".format(date_col, range_start, range_end)
        date_filter_l3 = "{0} BETWEEN '{1}' AND '{2}'".format(date_col_l3, range_start, range_end)
    elif range_start:
        date_filter    = "{0} >= '{1}'".format(date_col, range_start)
        date_filter_l3 = "{0} >= '{1}'".format(date_col_l3, range_start)
    elif range_end:
        date_filter    = "{0} <= '{1}'".format(date_col, range_end)
        date_filter_l3 = "{0} <= '{1}'".format(date_col_l3, range_end)
    else:
        date_filter_l3 = ''

    # Access control — compute company_ids once
    company_ids = _allowed_company_ids(role, user_id)
    car_filter   = _car_company_filter(company_ids, "c")
    car_filter_c3 = _car_company_filter(company_ids, "c3")
    where_sql    = ("WHERE " + car_filter) if car_filter else ""

    # Validate filter_user_id and build user filter once
    user_check_filter = ""
    if filter_user_id:
        if company_ids is not None:
            urow = MyDBSQL.DB_SELECT_ONE(
                "SELECT user_company_id FROM user WHERE user_id=%s", (filter_user_id,)
            )
            if not urow or urow.get('user_company_id') not in company_ids:
                return jsonify(message="Forbidden"), 403
        safe_uid = filter_user_id.replace("'", "''")
        user_check_filter = " AND l.car_check_log_user_id = '{0}'".format(safe_uid)

    # Pre-compute ids_str once for all IN() clauses
    ids_str = ", ".join(["'{}'".format(cid) for cid in company_ids]) if company_ids else ""

    if company_ids is None:
        company_where = "WHERE company_status = 'Active'"
        user_where    = "WHERE user_commission != 'Inactive'"
        tire_where    = "WHERE tire_status != 'Inactive'"
    elif ids_str:
        company_where = "WHERE company_id IN ({0}) AND company_status = 'Active'".format(ids_str)
        user_where    = "WHERE user_company_id IN ({0}) AND user_commission != 'Inactive'".format(ids_str)
        tire_where    = "WHERE tire_company_id IN ({0}) AND tire_status != 'Inactive'".format(ids_str)
    else:
        company_where = user_where = tire_where = "WHERE 1=0"

    # --- Query 1: car stats + company/user/tire counts in one round-trip ---
    stats_row = MyDBSQL.DB_SELECT("""
        SELECT
            car_stats.car_all,
            car_stats.count_serviced,
            (SELECT COUNT(*) FROM company {company_where}) AS companies_active,
            (SELECT COUNT(*) FROM user {user_where})    AS users_active,
            (SELECT COUNT(*) FROM tire {tire_where})    AS tires_active
        FROM (
            SELECT
                COUNT(*) AS car_all,
                COALESCE(SUM(EXISTS(
                    SELECT 1 FROM car_check_log l
                    WHERE l.car_check_log_car_id = c.car_id
                    {user_filter}
                    LIMIT 1
                )), 0) AS count_serviced
            FROM car c
            {where}
        ) AS car_stats
    """.format(
        company_where=company_where, user_where=user_where, tire_where=tire_where,
        where=where_sql, user_filter=user_check_filter
    ))

    car_all          = int(stats_row[0]['car_all']          or 0) if stats_row else 0
    count_serviced   = int(stats_row[0]['count_serviced']   or 0) if stats_row else 0
    count_not_serviced = car_all - count_serviced
    companies_active = int(stats_row[0]['companies_active'] or 0) if stats_row else 0
    users_active     = int(stats_row[0]['users_active']     or 0) if stats_row else 0
    tires_active     = int(stats_row[0]['tires_active']     or 0) if stats_row else 0

    # base_check_where has no date_filter — used for conditional aggregation in Query 2
    base_check_where = "WHERE 1=1 AND l.car_check_log_user_id IS NOT NULL"
    if car_filter:
        base_check_where += " AND " + car_filter
    if filter_user_id:
        base_check_where += " AND l.car_check_log_user_id = '{0}'".format(
            filter_user_id.replace("'", "''"))

    # check_where adds date_filter — used for recent_rows and user_chart
    check_where = base_check_where + (" AND " + date_filter if date_filter else "")

    # --- Query 2: all check counts in one pass via conditional SUM ---
    range_cond = date_filter if date_filter else "TRUE"
    counts_row = MyDBSQL.DB_SELECT("""
        SELECT
            SUM(DATE(STR_TO_DATE(l.car_check_log_check_date, '%d-%m-%Y %H:%i')) = CURDATE())           AS checks_today,
            SUM(STR_TO_DATE(l.car_check_log_check_date, '%d-%m-%Y %H:%i') >= DATE_SUB(NOW(), INTERVAL 7 DAY)) AS checks_7d,
            SUM(CASE WHEN {range_cond} THEN 1 ELSE 0 END)                                               AS checks_range
        FROM car_check_log l
        JOIN car c ON c.car_id = l.car_check_log_car_id
        {where}
    """.format(where=base_check_where, range_cond=range_cond))

    checks_today = checks_7d = checks_range = 0
    if counts_row:
        if date_filter:
            checks_range = int(counts_row[0]['checks_range'] or 0)
        else:
            checks_today = int(counts_row[0]['checks_today'] or 0)
            checks_7d    = int(counts_row[0]['checks_7d']    or 0)

    # Build where_l3 with correct c3/l3 aliases (avoids fragile string replacement)
    where_l3 = "WHERE 1=1 AND l3.car_check_log_user_id IS NOT NULL"
    if car_filter_c3:
        where_l3 += " AND " + car_filter_c3
    if date_filter_l3:
        where_l3 += " AND " + date_filter_l3
    if filter_user_id:
        where_l3 += " AND l3.car_check_log_user_id = '{0}'".format(
            filter_user_id.replace("'", "''"))

    # --- Query 3: recent checks
    #   - NOT EXISTS (O(N) per row)   → JOIN to MAX(id) subquery
    #   - correlated COUNT subquery   → LEFT JOIN pre-aggregated derived table
    recent_rows = MyDBSQL.DB_SELECT("""
        SELECT
            l.car_check_log_id,
            l.car_check_log_check_distance,
            c.car_registration_number,
            cmp.company_name,
            COALESCE(log_cnt.cnt, 0) AS count_log,
            DATE_FORMAT(STR_TO_DATE(l.car_check_log_check_date, '%d-%m-%Y %H:%i'),
                        '%d-%m-%Y %H:%i') AS car_check_log_check_date
        FROM car_check_log l
        JOIN car c   ON c.car_id = l.car_check_log_car_id
        JOIN company cmp ON c.car_company = CONCAT(cmp.company_id, ' - ', cmp.company_brach)
        JOIN (
            SELECT car_check_log_car_id, MAX(car_check_log_id) AS max_id
            FROM car_check_log
            GROUP BY car_check_log_car_id
        ) latest ON latest.car_check_log_car_id = l.car_check_log_car_id
                 AND latest.max_id = l.car_check_log_id
        LEFT JOIN (
            SELECT l3.car_check_log_car_id, COUNT(*) AS cnt
            FROM car_check_log l3
            JOIN car c3 ON c3.car_id = l3.car_check_log_car_id
            {where_l3}
            GROUP BY l3.car_check_log_car_id
        ) log_cnt ON log_cnt.car_check_log_car_id = l.car_check_log_car_id
        {check_where}
        ORDER BY STR_TO_DATE(l.car_check_log_check_date, '%d-%m-%Y %H:%i') DESC,
                 l.car_check_log_id DESC
        LIMIT 50
    """.format(check_where=check_where, where_l3=where_l3))

    recent_checks = [
        {
            "id": r.get('car_check_log_id'),
            "car_registration": r.get('car_registration_number', ''),
            "check_date": r.get('car_check_log_check_date', ''),
            "distance": r.get('car_check_log_check_distance', ''),
            "company_name": r.get('company_name', ''),
            "count_log": r.get('count_log'),
        }
        for r in recent_rows
    ]

    # --- Query 4: low stock ---
    low_where = "WHERE t.tire_status != 'Inactive' AND ts.tire_stock_amount <= 5"
    if company_ids is not None:
        low_where += (" AND t.tire_company_id IN ({0})".format(ids_str) if ids_str else " AND 1=0")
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
            "amount": r.get('tire_stock_amount', 0),
        }
        for r in low_rows
    ]

    # --- Query 5: user chart ---
    user_chart_rows = MyDBSQL.DB_SELECT("""
        SELECT
            l.car_check_log_user_id AS user_id,
            u.user_username, u.user_firstname, u.user_lastname,
            COUNT(*) AS cnt
        FROM car_check_log l
        JOIN car c ON c.car_id = l.car_check_log_car_id
        LEFT JOIN user u ON u.user_id = l.car_check_log_user_id
        {where}
        GROUP BY l.car_check_log_user_id, u.user_username, u.user_firstname, u.user_lastname
        ORDER BY cnt DESC, u.user_username ASC
        LIMIT 10
    """.format(where=check_where))

    checks_by_user = [
        {
            "user_id": r.get('user_id', ''),
            "label": "{0} - {1}".format(
                r.get('user_username', '') or r.get('user_id', ''),
                "{0} {1}".format(r.get('user_firstname', '') or '',
                                 r.get('user_lastname', '') or '').strip()
            ).strip(" -"),
            "count": int(r.get('cnt') or 0),
        }
        for r in user_chart_rows
    ]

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
        checks_by_user=checks_by_user,
    )
