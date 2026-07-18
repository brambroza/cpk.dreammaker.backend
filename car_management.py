# -*- coding: utf-8 -*-
"""
Created on Mon Jan 30 01:21:40 2023

@author: BankWC
"""
import os
import os.path
import datetime
from datetime import timezone, timedelta
import ast
import json
import base64
import io
from PIL import Image
import urllib.parse
import urllib.request

tz = timezone(timedelta(hours = 7))

from docxtpl import DocxTemplate, InlineImage
from docx.shared import Mm, Inches, Pt
from docx2pdf import convert
# import pythoncom
import subprocess
import   logging

from flask import (
                   Blueprint,
                   request,
                   jsonify,
                   render_template,
                   redirect,
                   session,
                   send_file,
                   g
                   )

from DBSQL import DBSQL
MyDBSQL = DBSQL()
from api_auth import require_jwt
from role_policy import allowed_company_ids, require_roles

logging.basicConfig(
    level=logging.INFO,  # สำคัญ
    format="%(asctime)s [%(levelname)s] %(message)s"
)

logger = logging.getLogger(__name__) 

def _get_user_display(user_id: str) -> str:
    if not user_id:
        return ""
    try:
        rows = MyDBSQL.DB_SELECT(
            "SELECT user_username, user_firstname, user_lastname FROM user WHERE user_id='{0}'".format(
                str(user_id).replace("'", "''")
            )
        )
        if rows:
            r = rows[0]
            name = "{0} {1}".format(r.get('user_firstname', ''), r.get('user_lastname', '')).strip()
            username = r.get('user_username', '')
            if username and name:
                return "{0} - {1}".format(username, name)
            return username or name
    except Exception:
        pass
    return str(user_id)

def _send_line_notify(message: str, token: str | None = None) -> bool:
    token = token or os.getenv("LINE_NOTIFY_TOKEN", "").strip()
    if not token:
        return False
    try:
        payload = urllib.parse.urlencode({"message": message}).encode("utf-8")
        req = urllib.request.Request(
            "https://notify-api.line.me/api/notify",
            data=payload,
            method="POST"
        )
        req.add_header("Authorization", "Bearer {0}".format(token))
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
        with urllib.request.urlopen(req, timeout=8) as resp:
            logger.info("LINE notify status=%s", getattr(resp, "status", "unknown"))
        return True
    except Exception as exc:
        logger.warning("LINE notify failed: %s", exc)
        return False

def _send_line_push(user_id: str, flex_msg: dict) -> tuple[bool, str]:
    token = os.getenv("LINE_OA_CHANNEL_ACCESS_TOKEN", "").strip()
    if not token:
        return False, "Missing LINE_OA_CHANNEL_ACCESS_TOKEN"
    if not user_id:
        return False, "Missing userId"
    try:
        payload = json.dumps(
            {"to": user_id, "messages": [flex_msg]},
            ensure_ascii=False
        ).encode("utf-8")
        req = urllib.request.Request(
            "https://api.line.me/v2/bot/message/push",
            data=payload,
            method="POST"
        )
        req.add_header("Authorization", "Bearer {0}".format(token))
        req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=8) as resp:
            status = getattr(resp, "status", 200)
            if status < 200 or status >= 300:
                return False, "LINE API status {0}".format(status)
        return True, "ok"
    except Exception as exc:
        return False, str(exc)

def _qbool(name: str, default=False) -> bool:
    v = request.args.get(name, None)
    if v is None:
        return default
    return str(v).strip().lower() in ("1", "true", "yes", "y", "on")

def _qstr(name: str, default="") -> str:
    v = request.args.get(name, None)
    return default if v is None else str(v)

def _parse_embed_list() -> set:
    """
    embed=check_1,check_3  -> {"check_1","check_3"}
    embed=all              -> {"check_1","check_2","check_3"}
    (missing)              -> empty set
    """
    raw = _qstr("embed", "").strip().lower()
    if not raw:
        return set()
    if raw in ("all", "*"):
        return {"check_1", "check_2", "check_3"}
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    allowed = {"check_1", "check_2", "check_3"}
    return set([p for p in parts if p in allowed])

def _image_url_car_size(car_id: str, filename: str | None, size: str):
    """
    size: 'thumb' or 'full'
    - ถ้าคุณมีระบบ thumbnail จริง ให้ชี้ไปไฟล์ thumb ได้
    - ตอนนี้ทำแบบ fallback: ถ้าไม่มี thumb ก็ใช้ full
    """
    if not filename:
        return None

    # ถ้ามี thumbnail naming เช่น thumb_<filename>:
    if size == "thumb":
        thumb_name = f"thumb_{filename}"
        thumb_path = os.path.join("static", "images", "car", car_id, thumb_name)
        if os.path.exists(thumb_path):
            return _image_url_car(car_id, thumb_name)

    return _image_url_car(car_id, filename)


def _allowed_company_ids(role, user_id):
    return allowed_company_ids(MyDBSQL, role, user_id)

car_app = Blueprint('car_app', __name__)

def _safe_int(value, default, min_value=None, max_value=None):
    try:
        out = int(value)
    except Exception:
        out = default
    if min_value is not None and out < min_value:
        out = min_value
    if max_value is not None and out > max_value:
        out = max_value
    return out

def _save_car_check_image(car_id, file_obj):
    if not file_obj or getattr(file_obj, "filename", "") == "":
        return ''
    os.makedirs("static/images/car/" + car_id, exist_ok=True)
    filename = file_obj.filename
    file_obj.save('static/images/car/' + car_id + '/' + filename)
    return filename

def _image_url_car(car_id, filename):
    if not filename:
        return ""
    file_path = os.path.join("static", "images", "car", car_id, filename)
    if not os.path.exists(file_path):
        return ""
    return "/static/images/car/{0}/{1}".format(car_id, filename)

def _image_data_url_car(car_id, filename, max_width=480, max_height=360, quality=60):
    if not filename:
        return ""
    file_path = os.path.join("static", "images", "car", car_id, filename)
    if not os.path.exists(file_path):
        return ""
    try:
        with Image.open(file_path) as img:
            img = img.convert("RGB")
            width, height = img.size
            scale = min(max_width / width, max_height / height, 1.0)
            if scale < 1.0:
                img = img.resize((int(width * scale), int(height * scale)), Image.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=quality, optimize=True)
            encoded = base64.b64encode(buf.getvalue()).decode("utf-8")
        return "data:image/jpeg;base64," + encoded
    except Exception:
        return ""

def _adjust_stock(tire_id, delta, method, company_id=None):
    if not tire_id or delta == 0:
        return
    tire_company_id = ""
    try:
        tire_rows = MyDBSQL.DB_SELECT("SELECT tire_company_id FROM tire WHERE tire_id='{0}'".format(tire_id))
        if tire_rows:
            tire_company_id = tire_rows[0].get('tire_company_id', '') or ''
    except Exception:
        tire_company_id = ""
    if tire_company_id:
        company_id = tire_company_id
    if not company_id:
        return
    stock_rows = MyDBSQL.DB_SELECT(
        "SELECT * FROM tire_stock WHERE tire_stock_id='{0}' AND tire_stock_company_id='{1}'".format(
            tire_id, company_id
        )
    )
    current = 0.0
    logger.info("stock_rows=%s", stock_rows)
    if stock_rows:
        current = float(stock_rows[0].get('tire_stock_amount', 0) or 0)
    else:
        # create stock row if missing
        logger.info("tire_id=%s", tire_id)
        MyDBSQL.DB_EXCECUTER(
            "INSERT INTO tire_stock (tire_stock_id, tire_stock_company_id, tire_stock_amount) "
            "VALUES ('{0}', '{1}', '0')".format(tire_id, company_id)
        )
    new_stock = current + float(delta)
    if new_stock < 0:
        return
    MyDBSQL.UPDATE_STOCK(tire_id, ("%.2f" % new_stock), company_id)
    # stock log
    log_id = MyDBSQL.GET_COUNT_SYS().get('tire_stock_log_id')
    if log_id is not None:
        log_id = "STKLOG%.10d" % (int(log_id) + 1)
        MyDBSQL.INSERT_STOCK_LOG(
            log_id,
            datetime.datetime.now(tz).strftime("%Y-%m-%d %H:%M:%S"),
            method,
            "%.2f" % float(delta)
        )
        MyDBSQL.UPDATE_COUNT_SYS('tire_stock_log_id', int(log_id.replace("STKLOG", "")))

def _apply_tire_actions(actions, car_company_id):
    if not actions:
        return
    for act in actions:
        try:
            action = act.get("action")
            old_gen = act.get("old_gen")
            new_gen = act.get("new_gen")
            disposition = act.get("disposition", "")
            source = act.get("source", "")
        except Exception:
            continue

        # fallback: when only one of old/new is provided
        if not old_gen and new_gen:
            old_gen = new_gen
        if not new_gen and old_gen:
            new_gen = old_gen

        # ensure same company
        def _company_of_tire(tire_id):
            if not tire_id:
                return ""
            rows = MyDBSQL.DB_SELECT("SELECT tire_company_id FROM tire WHERE tire_id='{0}'".format(tire_id))
            return rows[0].get('tire_company_id', '') if rows else ""

        if old_gen:
            if _company_of_tire(old_gen) and car_company_id and _company_of_tire(old_gen) != car_company_id:
                old_gen = None
        if new_gen:
            if _company_of_tire(new_gen) and car_company_id and _company_of_tire(new_gen) != car_company_id:
                new_gen = None

        logger.info("disposition=%s", disposition)
        logger.info("old_gen=%s", old_gen)
        # store old tire to stock
        if disposition in ("เก็บในคลังเพื่อสลับยาง", "เก็บไว้ใช้ภายหลัง") and old_gen:
            _adjust_stock(old_gen, 1, "IN (car_check)", car_company_id)

        # use tire from stock when replacing
        if action == "เปลี่ยนยาง" and source == "stock" and new_gen:
            _adjust_stock(new_gen, -1, "OUT (car_check)", car_company_id)

def _to_html_date(value):
    if value in (None, ''):
        return ''
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d-%m-%Y", "%d-%m-%Y %H:%M"):
        try:
            return datetime.datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except Exception:
            continue
    return text[:10]


CAR_DOCUMENT_DATE_FIELDS = (
    'car_tax_expiry',
    'car_act_expiry',
    'car_insurance_expiry',
)


def _car_document_dates(data, fallback=None):
    """อ่านและตรวจวันหมดอายุเอกสารจาก payload ของรถ; ค่าว่างบันทึกเป็น NULL."""
    values = {}
    for field in CAR_DOCUMENT_DATE_FIELDS:
        source = data.get(field) if field in data else (fallback or {}).get(field)
        value = str(source or '').strip()
        if value:
            try:
                datetime.datetime.strptime(value, '%Y-%m-%d')
            except ValueError:
                raise ValueError('Invalid {0}'.format(field))
        values[field] = value or None
    return values


def _update_car_document_dates(car_id, values):
    MyDBSQL.DB_EXCECUTER("""
        UPDATE car
        SET car_tax_expiry=%s,
            car_act_expiry=%s,
            car_insurance_expiry=%s
        WHERE car_id=%s
    """, (
        values['car_tax_expiry'],
        values['car_act_expiry'],
        values['car_insurance_expiry'],
        car_id,
    ))

###CAR###

def doc2pdf_linux(doc):
    """
    convert a doc/docx document to pdf format (linux only, requires libreoffice)
    :param doc: path to document
    """
    cmd = 'libreoffice --convert-to pdf:writer_pdf_Export'.split() + ['--outdir'] + ['static/files/report'] + [doc]
    p = subprocess.Popen(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE)
    p.wait(timeout=10)
    stdout, stderr = p.communicate()
    if stderr:
        raise subprocess.SubprocessError(stderr)

def are_all_characters_numbers(input_string):
    # Check if the string is an integer
    if input_string.isdigit():
        return True

    # Check if the string is a floating-point number
    elif input_string.replace('.', '', 1).isdigit():
        return True

    # Not a numeric value
    else:
        return False

def print_report(cid, rid):
    doc = DocxTemplate("static/files/templates_print/templates_print.docx")

    DATA_CAR = MyDBSQL.GET_CAR_BY_ID(cid)[0]

    branch = MyDBSQL.GET_BRANCH_BY_BID(DATA_CAR['car_company'].split(' - ')[1])
    if branch != []:
        branch = branch[0]['branch_name']
    else:
        branch = ''

    BRAND_TIRE_list = MyDBSQL.GET_ALL_BRAND_TIRE()
    TIRE_list = MyDBSQL.GET_ALL_TIRE()
    BRAND = MyDBSQL.GET_BRAND_CAR_BY_ID(DATA_CAR['car_brand'])[0]['brand_car_name']
    CAR_LOG = MyDBSQL.GET_CAR_LOG_BY_CAR_ID(cid)

    COMPANY_NAME = MyDBSQL.GET_COMPANY_BY_COMPANY_ID(DATA_CAR['car_company'].split(' - ')[0])[0]['company_name']

    ALL_CAR_LOG = MyDBSQL.GET_CHECK_LOG_BY_CID(cid)

    for i in ALL_CAR_LOG:
        i['car_check_log_check_tire'] = ast.literal_eval(i['car_check_log_check_tire'])

    BRAND_TIRE = dict()
    for i in BRAND_TIRE_list:
        BRAND_TIRE[i['brand_tire_id']] = i['brand_tire_name']

    TIRE_DICT = dict()
    for i in TIRE_list:
        TIRE_DICT[i['tire_brand']] = i

    sql = """SELECT * FROM tire_size;"""
    tire_size_list = MyDBSQL.DB_SELECT(sql)
    tire_size_dict = dict()
    for i in tire_size_list:
        tire_size_dict[i['tire_size_id']] = i['tire_size']

    if len(ALL_CAR_LOG) > 1:
        last_date = ALL_CAR_LOG[rid - 1]['car_check_log_check_date']
        last_mile = ALL_CAR_LOG[rid - 1]['car_check_log_check_distance']
        mile_s = float(ALL_CAR_LOG[rid - 1]['car_check_log_check_distance']) - float(ALL_CAR_LOG[0]['car_check_log_check_distance'])
    else:
        last_date = ALL_CAR_LOG[0]['car_check_log_check_date']
        last_mile = ALL_CAR_LOG[0]['car_check_log_check_distance']
        mile_s = 0

    log_check = dict()
    for i in ALL_CAR_LOG[rid-1]['car_check_log_check_tire']:
        tire_gen = ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['gen']
        TIRE_DATA = MyDBSQL.GET_TIRE_BY_ID(tire_gen)[0]
        ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['tire_gen'] = TIRE_DATA['tire_generation']
        ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['tire_size'] = tire_size_dict[TIRE_DATA['tire_size']]
        ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['tire_identity'] = TIRE_DATA['tire_identity']

        if ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['tread'] == '' or are_all_characters_numbers(ALL_CAR_LOG[0]['car_check_log_check_tire'][i]['tread']) != True:
            ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['tread'] = 0

        if ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['depth'] == '' or are_all_characters_numbers(ALL_CAR_LOG[0]['car_check_log_check_tire'][i]['depth']) != True:
            ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['depth'] = 0

        if ALL_CAR_LOG[0]['car_check_log_check_tire'][i]['depth'] == '0' or are_all_characters_numbers(ALL_CAR_LOG[0]['car_check_log_check_tire'][i]['depth']) != True or are_all_characters_numbers(ALL_CAR_LOG[0]['car_check_log_check_tire'][i]['tread']) != True:
            ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['tread_use'] = '0'
        else:
            ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['tread_use'] = "%.3f" % (float(ALL_CAR_LOG[0]['car_check_log_check_tire'][i]['depth']) - float(ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['depth']))

        dept_uses = float(ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['tread_use'])

        if rid == 1:
            ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['tread_before'] = "0"
        else:
            ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['tread_before'] = ALL_CAR_LOG[0]['car_check_log_check_tire'][i]['depth']

        if dept_uses == 0:
            dept_use_per_mile = 0
        else:
            dept_use_per_mile = mile_s / dept_uses

        ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['predict'] = "{:,.0f}".format((float(ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['tread'])) * dept_use_per_mile)

        price_tire = float(ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['price'].replace(',', ''))
        ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['dept_use_per_mile'] = "{:,.0f}".format(dept_use_per_mile)

        if float(ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['predict'].replace(',', '')) == 0:
            ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['price_km'] = "0"
        else:
            ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['price_km'] = "%.3f" % (price_tire / float(ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]['predict'].replace(',', "")))

        log_check[i] = ALL_CAR_LOG[rid-1]['car_check_log_check_tire'][i]


    def get_proportional_width_for_fixed_height(image_path, fixed_height):
        with Image.open(image_path) as img:
            original_width, original_height = img.size
            ratio = original_width / original_height
            new_width = fixed_height * ratio
        return Pt(new_width)

    if ALL_CAR_LOG[rid-1]['car_check_log_check_image_1'] != '' or str(ALL_CAR_LOG[rid-1]['car_check_log_check_image_1']) != 'None':

        if ALL_CAR_LOG[rid-1]['car_check_log_check_image_1'] not in ['', 'None', None]:
            image_path_1 = 'static/images/car/' + cid + '/' + ALL_CAR_LOG[rid-1]['car_check_log_check_image_1']
            image_1 = InlineImage(doc, image_path_1, height=Pt(100))  # Set height to 100 points, and omit width
        else:
            image_1 = ''
    else:
        image_1 = ''

    if ALL_CAR_LOG[rid-1]['car_check_log_check_image_2'] != '' or str(ALL_CAR_LOG[rid-1]['car_check_log_check_image_2']) != 'None':
        if ALL_CAR_LOG[rid-1]['car_check_log_check_image_2'] not in ['', 'None', None]:
            image_path_2 = 'static/images/car/' + cid + '/' + ALL_CAR_LOG[rid-1]['car_check_log_check_image_2']
            image_2 = InlineImage(doc, image_path_2, height=Pt(100))  # Set height to 100 points, and omit width
        else:
            image_2 = ''
    else:
        image_2 = ''

    if ALL_CAR_LOG[rid-1]['car_check_log_check_image_3'] != '' or str(ALL_CAR_LOG[rid-1]['car_check_log_check_image_3']) != 'None':
        if ALL_CAR_LOG[rid-1]['car_check_log_check_image_3'] not in ['', 'None', None]:
            image_path_3 = 'static/images/car/' + cid + '/' + ALL_CAR_LOG[rid-1]['car_check_log_check_image_3']
            image_3 = InlineImage(doc, image_path_3, height=Pt(100))  # Set height to 100 points, and omit width
        else:
            image_3 = ''
    else:
        image_3 = ''

    context = {'company' : COMPANY_NAME,
               'customer_name' : COMPANY_NAME,
               'branch' : branch,
               'car_type' : DATA_CAR['car_type'],
               'car_regisnum' : DATA_CAR['car_registration_number'],
               # 'start_date' : DATA_CAR['car_registration_date'].split('-')[2] + '-' + DATA_CAR['car_registration_date'].split('-')[1] + '-' + DATA_CAR['car_registration_date'].split('-')[0],
               'start_date' : ALL_CAR_LOG[0]['car_check_log_check_date'],
               'start_mile' : ALL_CAR_LOG[0]['car_check_log_check_distance'],
               'last_date' : last_date,
               'last_mile' : last_mile,
               'check_date' : ALL_CAR_LOG[rid-1]['car_check_log_check_date'],
               'round' : str(rid),
               'car_driver' : DATA_CAR['car_driver'],
               'log_check' : log_check,
               'distance_c' : "%.0f" % (float(ALL_CAR_LOG[rid-1]['car_check_log_check_distance']) - float(ALL_CAR_LOG[0]['car_check_log_check_distance'])),
               'image_1' : image_1,
               'image_2' : image_2,
               'image_3' : image_3
               }

    doc.render(context)

    doc.save("static/files/report/{0}.docx".format(cid))
    doc2pdf_linux("static/files/report/{0}.docx".format(cid))

    # import pythoncom
    # convert("static/files/report/{0}.docx".format(cid), "static/files/report/{0}.pdf".format(cid), pythoncom.CoInitialize())

@car_app.route('/car_inactive', methods=['GET', 'POST'])
def car_inactive():
        if request.method == 'POST':
            car_id = request.form['car_id']
            sql = """UPDATE car SET car_status='Inactive' WHERE car_id='{0}'""".format(car_id)
            MyDBSQL.DB_EXCECUTER(sql)
            return jsonify(status='Success')

@car_app.route('/car_report_print', methods=['GET'])
def car_report_print():
    if request.method == "GET":
        cid = request.args.get('car_id', '?', str)
        rid = int(request.args.get('rid', '?', str))

        print_report(cid, rid)

        return send_file('static/files/report/{0}.pdf'.format(cid))

@car_app.route('/car_report_date', methods=['GET'])
def car_report_date():
    if request.method == "GET":
        cid = request.args.get('car_id', '?', str)
        DATA_CAR = MyDBSQL.GET_CAR_BY_ID(cid)[0]

        BRAND_TIRE_list = MyDBSQL.GET_ALL_BRAND_TIRE()
        TIRE_list = MyDBSQL.GET_ALL_TIRE()
        BRAND = MyDBSQL.GET_BRAND_CAR_BY_ID(DATA_CAR['car_brand'])[0]['brand_car_name']
        CAR_LOG = MyDBSQL.GET_CAR_LOG_BY_CAR_ID(cid)

        COMPANY_NAME = MyDBSQL.GET_COMPANY_BY_COMPANY_ID(DATA_CAR['car_company'].split(' - ')[0])[0]['company_name']

        ALL_CAR_LOG = MyDBSQL.GET_CHECK_LOG_BY_CID(cid)

        for i in ALL_CAR_LOG:
            i['car_check_log_check_tire'] = ast.literal_eval(i['car_check_log_check_tire'])

        BRAND_TIRE = dict()
        for i in BRAND_TIRE_list:
            BRAND_TIRE[i['brand_tire_id']] = i['brand_tire_name']

        TIRE_DICT = dict()
        for i in TIRE_list:
            TIRE_DICT[i['tire_brand']] = i

        return render_template('report_date.html',page_num=4, DATA_CAR=DATA_CAR, BRAND=BRAND,
                               CAR_LOG=CAR_LOG, BRAND_TIRE_list=BRAND_TIRE_list, TIRE_list=TIRE_list,
                               ALL_CAR_LOG=ALL_CAR_LOG, COMPANY_NAME=COMPANY_NAME, TIRE_DICT=TIRE_DICT,
                               BRAND_TIRE=BRAND_TIRE, cid=cid)

@car_app.route('/car_report', methods=['GET'])
def car_report():
    if request.method == "GET":
        cid = request.args.get('car_id', '?', str)
        rid = int(request.args.get('rid', '?', str))
        cidlog = request.args.get('cidlog', '?', str)

        DATA_CAR = MyDBSQL.GET_CAR_BY_ID(cid)[0]

        BRAND_TIRE_list = MyDBSQL.GET_ALL_BRAND_TIRE()
        TIRE_list = MyDBSQL.GET_ALL_TIRE()
        BRAND = MyDBSQL.GET_BRAND_CAR_BY_ID(DATA_CAR['car_brand'])[0]['brand_car_name']
        CAR_LOG = MyDBSQL.GET_CAR_LOG_BY_CAR_ID(cid)

        COMPANY_NAME = MyDBSQL.GET_COMPANY_BY_COMPANY_ID(DATA_CAR['car_company'].split(' - ')[0])[0]['company_name']

        ALL_CAR_LOG = MyDBSQL.GET_CHECK_LOG_BY_CID(cid)

        for i in ALL_CAR_LOG:
            i['car_check_log_check_tire'] = ast.literal_eval(i['car_check_log_check_tire'])

        BRAND_TIRE = dict()
        for i in BRAND_TIRE_list:
            BRAND_TIRE[i['brand_tire_id']] = i['brand_tire_name']

        TIRE_DICT = dict()
        for i in TIRE_list:
            TIRE_DICT[i['tire_id']] = i

        rid -= 1

        sql = """SELECT * FROM tire_size;"""
        tire_size_list = MyDBSQL.DB_SELECT(sql)
        tire_size_dict = dict()
        for i in tire_size_list:
            tire_size_dict[i['tire_size_id']] = i['tire_size']

        return render_template('report.html',page_num=4, DATA_CAR=DATA_CAR, BRAND=BRAND,
                               CAR_LOG=CAR_LOG, BRAND_TIRE_list=BRAND_TIRE_list, TIRE_list=TIRE_list,
                               ALL_CAR_LOG=ALL_CAR_LOG, COMPANY_NAME=COMPANY_NAME, TIRE_DICT=TIRE_DICT,
                               BRAND_TIRE=BRAND_TIRE, rid=rid, cidlog=cidlog, cid=cid,
                               tire_size_dict=tire_size_dict)


@car_app.route('/get_deep_tire', methods=['POST'])
def get_deep_tire():
    if request.method == "POST":
        idt = request.form['idt']

        TIRE_DATA = MyDBSQL.DB_SELECT("SELECT * FROM tire WHERE tire_id='{0}';".format(idt))[0]

        return jsonify(deep=TIRE_DATA['tire_dive'])

@car_app.route('/car_check', methods=['GET', 'POST'])
def car_check():
    if 'user_name' in session:
        if request.method == "GET":
            cid = request.args.get('cid', '?', str)
            DATA_CAR = MyDBSQL.GET_CAR_BY_ID(cid)[0]

            BRAND_TIRE_list = MyDBSQL.GET_ALL_BRAND_TIRE()
            BRAND = MyDBSQL.GET_BRAND_CAR_BY_ID(DATA_CAR['car_brand'])[0]['brand_car_name']
            CAR_LOG = MyDBSQL.GET_CAR_LOG_BY_CAR_ID(cid)

            CAR_CHECK_LOG = MyDBSQL.DB_SELECT("""SELECT * FROM car_check_log WHERE car_check_log_car_id='{0}';""".format(cid))

            TIRE_list = MyDBSQL.DB_SELECT("""SELECT * FROM tire JOIN tire_size ON tire_size.tire_size_id = tire.tire_size WHERE tire_status != 'Inactive'""")

            # if session['user_role'] == 'R0001':
            #     sql = """SELECT * FROM tire WHERE tire_status != 'Inactive'"""
            #     TIRE_list = MyDBSQL.DB_SELECT(sql)
            # elif session['user_role'] == 'R0002':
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

            BRAND_TIRE_dict = dict()
            for i in BRAND_TIRE_list:
               BRAND_TIRE_dict[i['brand_tire_id']] = i['brand_tire_name']

            if CAR_CHECK_LOG == []:
                CAR_LOG_LAST_MILE = 'ไม่มีรายการล่าสุด'
                CAR_LOG_LAST_DATE = 'ไม่มีรายการล่าสุด'
            else:
                CAR_LOG_LAST_MILE = CAR_CHECK_LOG[len(CAR_CHECK_LOG)-1]['car_check_log_check_distance']
                CAR_LOG_LAST_DATE = CAR_CHECK_LOG[len(CAR_CHECK_LOG)-1]['car_check_log_check_date']


            return render_template('car_check.html',page_num=4, DATA_CAR=DATA_CAR, BRAND=BRAND,
                                   CAR_LOG_LAST_DATE=CAR_LOG_LAST_DATE, CAR_LOG_LAST_MILE=CAR_LOG_LAST_MILE,
                                   CAR_LOG=CAR_LOG, BRAND_TIRE_list=BRAND_TIRE_list, TIRE_list=TIRE_list, BRAND_TIRE_dict=BRAND_TIRE_dict,
                                   CAR_CHECK_LOG=CAR_CHECK_LOG)
        else:

            file_m = request.files
            car_id = request.form['car_id']
            distance = request.form['distance']
            car_type = request.form['car_type']
            car_log_car_tire_check = {}

            try:
                os.mkdir("static/images/car/" + car_id)
            except FileExistsError:
                pass

            #### CREATE IMAGE 1 ####

            if file_m['test_pric1'].filename != '':
                test_pric1 = file_m['test_pric1'].filename
                file_m['test_pric1'].save('static/images/car/' + car_id + '/' + test_pric1)
            else:
                test_pric1 = ''

            #### CREATE IMAGE 2 ####

            if file_m['test_pric2'].filename != '':
                test_pric2 = file_m['test_pric2'].filename
                file_m['test_pric2'].save('static/images/car/' + car_id + '/' + test_pric2)
            else:
                test_pric2 = ''

            #### CREATE IMAGE 3 ####

            if file_m['test_pric3'].filename != '':
                test_pric3 = file_m['test_pric3'].filename
                file_m['test_pric3'].save('static/images/car/' + car_id + '/' + test_pric3)
            else:
                test_pric3 = ''

            for i in range(int(car_type.split(' ')[2])):

                tire_gen = request.form['tire_gen' + str(i + 1)]
                TIRE_DATA = MyDBSQL.GET_TIRE_BY_ID(tire_gen)[0]
                price = TIRE_DATA['tire_price']

                tire_brand = MyDBSQL.DB_SELECT("""SELECT tire.*, brand_tire.* FROM tire
                                               JOIN brand_tire ON tire.tire_brand = brand_tire.brand_tire_id
                                               WHERE tire.tire_id='{0}';""".format(tire_gen))[0]

                car_log_car_tire_check[str(i + 1)] = {"brand" : tire_brand['brand_tire_id'],
                                                      "brand_name" : tire_brand['brand_tire_name'],
                                                      "tread" : request.form['tire_d' + str(i + 1)],
                                                      "size" : request.form['tire_size' + str(i + 1)],
                                                      "depth" : request.form['tire_deep' + str(i + 1)],
                                                      "gen" : request.form['tire_gen' + str(i + 1)],
                                                      "code" : request.form['tire_number' + str(i + 1)],
                                                      "pressure" : request.form['tire_p' + str(i + 1)],
                                                      "position" : request.form['position' + str(i + 1)],
                                                      "price" : request.form['tire_price' + str(i + 1)],
                                                      "temperature" : request.form['temperature' + str(i + 1)]
                                                      }

            car_check_log_check_date = datetime.datetime.now(tz).strftime("%d-%m-%Y %H:%M")
            car_check_log_id_e = MyDBSQL.GET_COUNT_SYS()['car_check_log_id']
            car_check_log_id = "CARLOG%.10d" % (int(car_check_log_id_e) + 1)

            sql = """INSERT INTO `car_check_log`
            (`car_check_log_car_id`, `car_check_log_check_tire`, `car_check_log_check_date`,
             `car_check_log_check_distance`, `car_check_log_check_image_1`, `car_check_log_check_image_2`,
             `car_check_log_check_image_3`, `car_check_log_id`, `car_check_log_user_id`)
            VALUES
            ('{0}', "{1}", '{2}',
             '{3}', '{4}', '{5}',
             '{6}', '{7}', '{8}');""".format(car_id, car_log_car_tire_check,
            car_check_log_check_date, distance, test_pric1, test_pric2, test_pric3,
            car_check_log_id, session['user_id'])

            MyDBSQL.DB_EXCECUTER(sql)
            MyDBSQL.UPDATE_COUNT_SYS('car_check_log_id', int(car_check_log_id_e) + 1)

            return redirect('/carslist')
    else:
        return redirect('/login')

@car_app.route('/car_check_edit', methods=['GET', 'POST'])
def car_check_edit():
    if 'user_name' in session:
        if request.method == "GET":
            cid = request.args.get('car_id', '?', str)
            cidlog = request.args.get('cidlog', '?', str)
            rid = request.args.get('rid', '?', str)

            DATA_CAR_LOG = MyDBSQL.DB_SELECT("""SELECT * FROM car_check_log WHERE car_check_log_id='{0}'""".format(cidlog))
            DATA_CAR = MyDBSQL.DB_SELECT("""select * from car WHERE car_id='{0}'""".format(cid))[0]

            BRAND_TIRE_list = MyDBSQL.GET_ALL_BRAND_TIRE()

            TIRE_list = MyDBSQL.DB_SELECT("""SELECT * FROM tire JOIN tire_size ON tire_size.tire_size_id = tire.tire_size WHERE tire_status != 'Inactive'""")

            # if session['user_role'] == 'R0001':
            #     sql = """SELECT * FROM tire WHERE tire_status != 'Inactive'"""
            #     TIRE_list = MyDBSQL.DB_SELECT(sql)
            # elif session['user_role'] == 'R0002':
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

            BRAND = MyDBSQL.GET_BRAND_CAR_BY_ID(DATA_CAR['car_brand'])[0]['brand_car_name']
            CAR_LOG = MyDBSQL.GET_CAR_LOG_BY_CAR_ID(cid)

            CAR_CHECK_LOG = MyDBSQL.DB_SELECT("""SELECT * FROM car_check_log WHERE car_check_log_car_id='{0}';""".format(cid))

            BRAND_TIRE_dict = dict()
            for i in BRAND_TIRE_list:
               BRAND_TIRE_dict[i['brand_tire_id']] = i['brand_tire_name']

            if CAR_CHECK_LOG == []:
                CAR_LOG_LAST_MILE = 'ไม่มีรายการล่าสุด'
                CAR_LOG_LAST_DATE = 'ไม่มีรายการล่าสุด'
            else:
                CAR_LOG_LAST_MILE = CAR_CHECK_LOG[len(CAR_CHECK_LOG)-1]['car_check_log_check_distance']
                CAR_LOG_LAST_DATE = CAR_CHECK_LOG[len(CAR_CHECK_LOG)-1]['car_check_log_check_date']

            check_log_list = ast.literal_eval(DATA_CAR_LOG[0]['car_check_log_check_tire'])
            # return check_log_list
            return render_template('car_check_edit.html',page_num=4, DATA_CAR=DATA_CAR, BRAND=BRAND,
                                   CAR_LOG_LAST_DATE=CAR_LOG_LAST_DATE, CAR_LOG_LAST_MILE=CAR_LOG_LAST_MILE,
                                   CAR_LOG=CAR_LOG, BRAND_TIRE_list=BRAND_TIRE_list, TIRE_list=TIRE_list, BRAND_TIRE_dict=BRAND_TIRE_dict,
                                   CAR_CHECK_LOG=CAR_CHECK_LOG, DATA_CAR_LOG=DATA_CAR_LOG, check_log_list=check_log_list, cidlog=cidlog,
                                   rid=rid)
        else:

            file_m = request.files
            car_id = request.form['car_id']
            distance = request.form['distance']
            car_type = request.form['car_type']
            rid = request.form['rid']
            car_log_car_tire_check = {}
            car_check_log_id = request.form['car_check_log_id']

            try:
                os.mkdir("static/images/tire/" + car_id)
            except FileExistsError:
                pass

            CAR_LOG_DATA = MyDBSQL.DB_SELECT("SELECT * FROM car_check_log WHERE car_check_log_id = '{0}'".format(car_check_log_id))[0]

            #### CREATE IMAGE 1 ####
            if file_m['test_pric1'].filename != '':
                test_pric1 = file_m['test_pric1'].filename
                file_m['test_pric1'].save('static/images/car/' + car_id + '/' + test_pric1)
            else:
                test_pric1 = CAR_LOG_DATA['car_check_log_check_image_1']

            #### CREATE IMAGE 2 ####

            if file_m['test_pric2'].filename != '':
                test_pric2 = file_m['test_pric2'].filename
                file_m['test_pric2'].save('static/images/car/' + car_id + '/' + test_pric2)
            else:
                test_pric2 = CAR_LOG_DATA['car_check_log_check_image_2']

            #### CREATE IMAGE 3 ####

            if file_m['test_pric3'].filename != '':
                test_pric3 = file_m['test_pric3'].filename
                file_m['test_pric3'].save('static/images/car/' + car_id + '/' + test_pric3)
            else:
                test_pric3 = CAR_LOG_DATA['car_check_log_check_image_3']

            for i in range(int(car_type.split(' ')[2])):

                tire_gen = request.form['tire_gen' + str(i + 1)]
                TIRE_DATA = MyDBSQL.GET_TIRE_BY_ID(tire_gen)[0]
                price = TIRE_DATA['tire_price']

                tire_brand = MyDBSQL.DB_SELECT("""SELECT tire.*, brand_tire.* FROM tire
                                               JOIN brand_tire ON tire.tire_brand = brand_tire.brand_tire_id
                                               WHERE tire.tire_id='{0}';""".format(tire_gen))[0]

                car_log_car_tire_check[str(i + 1)] = {"brand" : tire_brand['brand_tire_id'],
                                                      "brand_name" : tire_brand['brand_tire_name'],
                                                      "tread" : request.form['tire_d' + str(i + 1)],
                                                      "size" : request.form['tire_size' + str(i + 1)],
                                                      "depth" : request.form['tire_deep' + str(i + 1)],
                                                      "gen" : request.form['tire_gen' + str(i + 1)],
                                                      "code" : request.form['tire_number' + str(i + 1)],
                                                      "pressure" : request.form['tire_p' + str(i + 1)],
                                                      "position" : request.form['position' + str(i + 1)],
                                                      "price" : request.form['tire_price' + str(i + 1)],
                                                      "temperature" : request.form['temperature' + str(i + 1)]
                                                      }

            car_check_log_check_date = CAR_LOG_DATA['car_check_log_check_date']

            sql = """UPDATE `car_check_log` SET
                        `car_check_log_check_tire` = "{1}",
                        `car_check_log_check_date` = '{2}',
                        `car_check_log_check_distance` = '{3}',
                        `car_check_log_check_image_1` = '{4}',
                        `car_check_log_check_image_2` = '{5}',
                        `car_check_log_check_image_3` = '{6}'
                     WHERE
                         `car_check_log_id` = '{0}'
                 """.format(car_check_log_id, car_log_car_tire_check,
                car_check_log_check_date, distance, test_pric1, test_pric2, test_pric3,
                )

            MyDBSQL.DB_EXCECUTER(sql)

            return redirect('/car_report?car_id=' + CAR_LOG_DATA['car_check_log_car_id'] + '&rid=' + rid + '&cidlog=' + car_check_log_id)
    else:
        return redirect('/login')

@car_app.route('/carslist')
def carslist():
    if 'user_name' in session:
        role = session.get('user_role')
        user_id = session.get('user_id')

        def _company_filter_sql():
            if role == 'R0001':
                return ""
            if role == 'R0002':
                company_rows = MyDBSQL.DB_SELECT(
                    "SELECT company_id FROM company WHERE company_user_salse_provider='{0}'".format(user_id)
                )
                company_ids = [c['company_id'] for c in company_rows]
            else:
                user_row = MyDBSQL.DB_SELECT(
                    "SELECT user_company_id FROM user WHERE user_id='{0}'".format(user_id)
                )
                company_ids = [user_row[0]['user_company_id']] if user_row else []

            if not company_ids:
                return "1=0"

            like_parts = []
            for cid in company_ids:
                cid = str(cid).strip().replace("'", "''")
                like_parts.append("car_company LIKE '{0} - %'".format(cid))
                like_parts.append("car_company LIKE '{0}-%'".format(cid))
            return "(" + " OR ".join(like_parts) + ")"

        where_parts = ["car_status != 'Inactive'"]
        company_filter = _company_filter_sql()
        if company_filter:
            where_parts.append(company_filter)
        where_sql = "WHERE " + " AND ".join(where_parts)

        count_row = MyDBSQL.DB_SELECT("SELECT COUNT(*) AS cnt FROM car {0};".format(where_sql))
        car_count = int(count_row[0]['cnt']) if count_row else 0

        return render_template('cars_list.html', page_num=4, car_count=car_count)
    else:
        return redirect('/login')

@car_app.route('/carslist_data')
def carslist_data():
    if 'user_name' not in session:
        return jsonify(draw=0, recordsTotal=0, recordsFiltered=0, data=[])

    role = session.get('user_role')
    user_id = session.get('user_id')

    draw = int(request.args.get('draw', 1))
    start = int(request.args.get('start', 0))
    length = int(request.args.get('length', 10))
    search_value = (request.args.get('search[value]', '') or '').strip()

    def _company_filter_sql():
        if role == 'R0001':
            return ""
        if role == 'R0002':
            company_rows = MyDBSQL.DB_SELECT(
                "SELECT company_id FROM company WHERE company_user_salse_provider='{0}'".format(user_id)
            )
            company_ids = [c['company_id'] for c in company_rows]
        else:
            user_row = MyDBSQL.DB_SELECT(
                "SELECT user_company_id FROM user WHERE user_id='{0}'".format(user_id)
            )
            company_ids = [user_row[0]['user_company_id']] if user_row else []

        if not company_ids:
            return "1=0"

        like_parts = []
        for cid in company_ids:
            cid = str(cid).strip().replace("'", "''")
            like_parts.append("car_company LIKE '{0} - %'".format(cid))
            like_parts.append("car_company LIKE '{0}-%'".format(cid))
        return "(" + " OR ".join(like_parts) + ")"

    def _search_filter_sql():
        if not search_value:
            return ""
        safe = search_value.replace("'", "''")
        like = "%{0}%".format(safe)
        return "(" + " OR ".join([
            "car_registration_number LIKE '{0}'".format(like),
            "car_driver LIKE '{0}'".format(like),
            "car_company LIKE '{0}'".format(like),
            "car_number LIKE '{0}'".format(like),
            "car_brand LIKE '{0}'".format(like)
        ]) + ")"

    base_where_parts = ["car_status != 'Inactive'"]
    company_filter = _company_filter_sql()
    if company_filter:
        base_where_parts.append(company_filter)
    base_where_sql = "WHERE " + " AND ".join(base_where_parts)

    total_row = MyDBSQL.DB_SELECT("SELECT COUNT(*) AS cnt FROM car {0};".format(base_where_sql))
    records_total = int(total_row[0]['cnt']) if total_row else 0

    where_parts = list(base_where_parts)
    search_filter = _search_filter_sql()
    if search_filter:
        where_parts.append(search_filter)
    where_sql = "WHERE " + " AND ".join(where_parts)

    filtered_row = MyDBSQL.DB_SELECT("SELECT COUNT(*) AS cnt FROM car {0};".format(where_sql))
    records_filtered = int(filtered_row[0]['cnt']) if filtered_row else 0

    order_col = request.args.get('order[0][column]', '0')
    order_dir = request.args.get('order[0][dir]', 'asc')
    col_map = {
        '1': 'car_company',
        '2': 'car_registration_number',
        '3': 'car_brand',
        '4': 'car_driver'
    }
    order_by = col_map.get(order_col, 'car_registration_number')
    order_dir = 'desc' if order_dir == 'desc' else 'asc'

    sql = """
        SELECT car_id, car_company, car_registration_number, car_brand, car_driver
        FROM car
        {where}
        ORDER BY {order_by} {order_dir}
        LIMIT {length} OFFSET {start}
    """.format(where=where_sql, order_by=order_by, order_dir=order_dir, length=length, start=start)

    rows = MyDBSQL.DB_SELECT(sql)

    brand_rows = MyDBSQL.GET_ALL_BRAND_CAR()
    brand_dict = {b['brand_car_id']: b['brand_car_name'] for b in brand_rows}
    company_rows = MyDBSQL.GET_ALL_COMPANY()
    company_dict = {c['company_id']: c['company_name'] for c in company_rows}

    data = []
    for idx, r in enumerate(rows):
        company_key = ''
        if r.get('car_company'):
            company_key = r['car_company'].split(' - ')[0]
        company_name = company_dict.get(company_key, r.get('car_company', ''))
        brand_name = brand_dict.get(r.get('car_brand'), r.get('car_brand'))
        actions = []
        actions.append(
            "<a onclick=\"window.open('/car_check?cid={0}')\" class=\"btn-action\"><i class=\"fas fa-calendar-week\" style=\"color: #4799ff;\"><span class=\"tooltiptext\">เชคสภาพรถ</span></i></a>".format(r['car_id'])
        )
        actions.append(
            "<a onclick=\"window.open('/car_report_date?car_id={0}')\" class=\"btn-action\"><i class=\"fas fa-clipboard-list\" style=\"color: #4799ff;\"><span class=\"tooltiptext\">รายงาน</span></i></a>".format(r['car_id'])
        )
        actions.append(
            "<a onclick=\"window.open('/car_detail?car_id={0}')\" class=\"btn-action\"><i class=\"fa fa-eye\" style=\"color: #4799ff;\"><span class=\"tooltiptext\">ดู/แก้ไข</span></i></a>".format(r['car_id'])
        )
        if role in ('R0001', 'R0003'):
            actions.append(
                "<a onclick=\"document_delete('{0}')\" class=\"btn-action\"><i class=\"fas fa-trash\" style=\"color: #ff4f4f;\"><span class=\"tooltiptext\">ลบ</span></i></a>".format(r['car_id'])
            )

        data.append([
            start + idx + 1,
            "<div style=\"word-wrap: break-word; overflow-wrap: break-word; max-width: 180px; display: inline-block; white-space: normal;\">{0}</div>".format(company_name),
            r.get('car_registration_number', ''),
            brand_name,
            r.get('car_driver', ''),
            "".join(actions)
        ])

    return jsonify(
        draw=draw,
        recordsTotal=records_total,
        recordsFiltered=records_filtered,
        data=data
    )

def _company_filter_for_role(role, user_id):
    if role == 'R0001':
        return ""
    if role == 'R0002':
        company_rows = MyDBSQL.DB_SELECT(
            "SELECT company_id FROM company WHERE company_user_salse_provider='{0}'".format(user_id)
        )
        company_ids = [c['company_id'] for c in company_rows]
    elif role in ('R0003', 'R0004'):
        company_rows = MyDBSQL.DB_SELECT(
            "SELECT company_id FROM company WHERE company_username_id='{0}'".format(user_id)
        )
        company_ids = [c['company_id'] for c in company_rows]
    else:
        user_row = MyDBSQL.DB_SELECT(
            "SELECT user_company_id FROM user WHERE user_id='{0}'".format(user_id)
        )
        company_ids = [user_row[0]['user_company_id']] if user_row else []

    if not company_ids:
        return "1=0"

    like_parts = []
    for cid in company_ids:
        cid = str(cid).strip().replace("'", "''")
        like_parts.append("car_company LIKE '{0} - %'".format(cid))
        like_parts.append("car_company LIKE '{0}-%'".format(cid))
    return "(" + " OR ".join(like_parts) + ")"

@car_app.route('/api/cars', methods=['GET'])
@require_jwt
def api_cars():
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')

    page = _safe_int(request.args.get('page', 1), 1, 1, None)
    per_page = _safe_int(request.args.get('per_page', 10), 10, 1, 50)
    start = (page - 1) * per_page

    search_value = (request.args.get('search', '') or '').strip()

    base_where_parts = ["c.car_status != 'Inactive'"]
    company_filter = _company_filter_for_role(role, user_id)
    if company_filter:
        base_where_parts.append(company_filter.replace("car_company", "c.car_company"))
    base_where_sql = "WHERE " + " AND ".join(base_where_parts)

    total_row = MyDBSQL.DB_SELECT("SELECT COUNT(*) AS cnt FROM car c {0};".format(base_where_sql))
    records_total = int(total_row[0]['cnt']) if total_row else 0

    where_parts = list(base_where_parts)
    if search_value:
        safe = search_value.replace("'", "''")
        like = "%{0}%".format(safe)
        normalized_company_expr = "REPLACE(c.car_company, ' - ', '-')"
        where_parts.append("(" + " OR ".join([
            "c.car_registration_number LIKE '{0}'".format(like),
            "c.car_driver LIKE '{0}'".format(like),
            "c.car_company LIKE '{0}'".format(like),
            "c.car_number LIKE '{0}'".format(like),
            "c.car_brand LIKE '{0}'".format(like),
            "{0} LIKE '{1}'".format(normalized_company_expr, like),
            "COALESCE(comp.company_name, '') LIKE '{0}'".format(like),
            "COALESCE(br.branch_name, '') LIKE '{0}'".format(like),
            "COALESCE(bc.brand_car_name, '') LIKE '{0}'".format(like)
        ]) + ")")
    where_sql = "WHERE " + " AND ".join(where_parts)

    filtered_row = MyDBSQL.DB_SELECT("""
        SELECT COUNT(*) AS cnt
        FROM car c
        LEFT JOIN company comp ON comp.company_id = TRIM(SUBSTRING_INDEX(REPLACE(c.car_company, ' - ', '-'), '-', 1))
        LEFT JOIN branch br ON br.branch_id = TRIM(SUBSTRING_INDEX(REPLACE(c.car_company, ' - ', '-'), '-', -1))
        LEFT JOIN brand_car bc ON bc.brand_car_id = c.car_brand
        {where}
    """.format(where=where_sql))
    records_filtered = int(filtered_row[0]['cnt']) if filtered_row else 0

    sql = """
        SELECT c.car_id, c.car_company, c.car_registration_number, c.car_brand, c.car_driver,
               COALESCE(comp.company_name, '') AS company_name,
               COALESCE(br.branch_name, '') AS branch_name,
               COALESCE(bc.brand_car_name, c.car_brand) AS brand_name,
               COALESCE(last_log.car_check_log_check_date, '') AS last_check_date,
               COALESCE(last_log.car_check_log_check_distance, '') AS last_check_distance,
               COALESCE(last_log.car_check_log_round, 0) AS last_check_round
        FROM car c
        LEFT JOIN company comp ON comp.company_id = TRIM(SUBSTRING_INDEX(REPLACE(c.car_company, ' - ', '-'), '-', 1))
        LEFT JOIN branch br ON br.branch_id = TRIM(SUBSTRING_INDEX(REPLACE(c.car_company, ' - ', '-'), '-', -1))
        LEFT JOIN brand_car bc ON bc.brand_car_id = c.car_brand
        LEFT JOIN (
            SELECT l1.car_check_log_car_id,
                   l1.car_check_log_check_date,
                   l1.car_check_log_check_distance,
                   l2.cnt AS car_check_log_round
            FROM car_check_log l1
            JOIN (
                SELECT car_check_log_car_id,
                       MAX(CAST(SUBSTRING(car_check_log_id, 7) AS UNSIGNED)) AS max_seq,
                       COUNT(*) AS cnt
                FROM car_check_log
                GROUP BY car_check_log_car_id
            ) l2
              ON l2.car_check_log_car_id = l1.car_check_log_car_id
             AND CAST(SUBSTRING(l1.car_check_log_id, 7) AS UNSIGNED) = l2.max_seq
        ) last_log ON last_log.car_check_log_car_id = c.car_id
        {where}
        ORDER BY c.car_registration_number ASC
        LIMIT {limit} OFFSET {offset}
    """.format(where=where_sql, limit=per_page, offset=start)

    rows = MyDBSQL.DB_SELECT(sql)

    items = []
    for r in rows:
        company_name = r.get('company_name', '').strip()
        branch_name = r.get('branch_name', '').strip()
        if company_name and branch_name:
            company_label = "{0} - {1}".format(company_name, branch_name)
        elif company_name:
            company_label = company_name
        else:
            company_label = r.get('car_company', '')

        items.append({
            "id": r.get('car_id'),
            "company": company_label,
            "registration": r.get('car_registration_number', ''),
            "brand": r.get('brand_name', r.get('car_brand')),
            "driver": r.get('car_driver', ''),
            "last_check_date": r.get('last_check_date', ''),
            "last_check_distance": r.get('last_check_distance', ''),
            "last_check_round": r.get('last_check_round', 0)
        })

    return jsonify(
        items=items,
        total=records_filtered,
        page=page,
        per_page=per_page
    )

 



@car_app.route('/api/car-check-tracking', methods=['GET'])
@require_jwt
def api_car_check_tracking():
    """Return accessible cars with inspection dates constrained by the selected range."""
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')
    page = _safe_int(request.args.get('page', 1), 1, 1, None)
    per_page = _safe_int(request.args.get('per_page', 20), 20, 1, 100)
    company_value = (request.args.get('company', '') or '').strip()
    start_date = (request.args.get('start_date', '') or '').strip()
    end_date = (request.args.get('end_date', '') or '').strip()

    try:
        range_start = datetime.datetime.strptime(start_date, "%Y-%m-%d").date() if start_date else None
        range_end = datetime.datetime.strptime(end_date, "%Y-%m-%d").date() if end_date else None
    except ValueError:
        return jsonify(message="Invalid date filter"), 400
    if range_start and range_end and range_start > range_end:
        return jsonify(message="start_date must be before end_date"), 400

    where_parts = ["c.car_status != 'Inactive'"]
    company_scope = _company_filter_for_role(role, user_id)
    if company_scope:
        where_parts.append(company_scope.replace("car_company", "c.car_company"))
    if company_value:
        safe_company = company_value.replace("'", "''")
        if safe_company.endswith(" -"):
            where_parts.append("c.car_company LIKE '{0} - %'".format(safe_company[:-2].strip()))
        else:
            where_parts.append("c.car_company = '{0}'".format(safe_company))

    check_date_sql = "DATE(STR_TO_DATE(l.car_check_log_check_date, '%d-%m-%Y %H:%i'))"
    check_date_filters = []
    if range_start:
        check_date_filters.append("{0} >= '{1}'".format(check_date_sql, range_start.isoformat()))
    if range_end:
        check_date_filters.append("{0} <= '{1}'".format(check_date_sql, range_end.isoformat()))
    check_date_join = " AND " + " AND ".join(check_date_filters) if check_date_filters else ""

    rows = MyDBSQL.DB_SELECT("""
        SELECT c.car_id, c.car_company, c.car_registration_number,
               COALESCE(comp.company_name, '') AS company_name,
               COALESCE(br.branch_name, '') AS branch_name,
               l.car_check_log_id, l.car_check_log_check_date
        FROM car c
        LEFT JOIN company comp ON comp.company_id = TRIM(SUBSTRING_INDEX(REPLACE(c.car_company, ' - ', '-'), '-', 1))
        LEFT JOIN branch br ON br.branch_id = TRIM(SUBSTRING_INDEX(REPLACE(c.car_company, ' - ', '-'), '-', -1))
        LEFT JOIN car_check_log l ON l.car_check_log_car_id = c.car_id{check_date_join}
        WHERE {where}
        ORDER BY c.car_registration_number ASC,
                 STR_TO_DATE(l.car_check_log_check_date, '%d-%m-%Y %H:%i') ASC,
                 l.car_check_log_id ASC
    """.format(where=" AND ".join(where_parts), check_date_join=check_date_join))

    cars = {}
    for row in rows:
        car_id = row.get('car_id')
        if car_id not in cars:
            company_name = (row.get('company_name') or '').strip()
            branch_name = (row.get('branch_name') or '').strip()
            company_label = "{0} - {1}".format(company_name, branch_name) if company_name and branch_name else company_name or row.get('car_company', '')
            cars[car_id] = {"id": car_id, "company": company_label, "registration": row.get('car_registration_number', ''), "checks": []}
        if row.get('car_check_log_check_date'):
            cars[car_id]["checks"].append(row['car_check_log_check_date'])

    items = []
    for car in cars.values():
        checks = car.pop("checks")
        latest = checks[-1] if checks else ""
        try:
            latest_date = datetime.datetime.strptime(latest, "%d-%m-%Y %H:%M").date() if latest else None
        except (TypeError, ValueError):
            latest_date = None
        if range_start and (not latest_date or latest_date < range_start):
            continue
        if range_end and (not latest_date or latest_date > range_end):
            continue
        check_count = len(checks)
        car.update({
            "check_count": check_count,
            "check_dates": checks[:4],
            "last_check_date": latest,
            "status": "complete" if check_count >= 3 else "follow_up",
        })
        items.append(car)

    total = len(items)
    start = (page - 1) * per_page
    return jsonify(items=items[start:start + per_page], total=total, page=page, per_page=per_page)


@car_app.route('/api/cars/<car_id>/checks', methods=['GET', 'POST'])
@require_jwt
def api_car_checks(car_id):
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')

    car_row = MyDBSQL.GET_CAR_BY_ID(car_id)
    if not car_row:
        return jsonify(message="Car not found"), 404
    car = car_row[0]

    company_ids = _allowed_company_ids(role, user_id)
    if company_ids is not None:
        car_company_id = car.get('car_company', '').split(' - ')[0]
        if car_company_id not in company_ids:
            return jsonify(message="Forbidden"), 403

    if request.method == 'GET':
        page = _safe_int(request.args.get('page', 1), 1, 1, None)
        per_page = _safe_int(request.args.get('per_page', 10), 10, 1, 50)
        offset = (page - 1) * per_page

        total_row = MyDBSQL.DB_SELECT(
            "SELECT COUNT(*) AS cnt FROM car_check_log WHERE car_check_log_car_id='{0}'".format(car_id)
        )
        total = int(total_row[0]['cnt']) if total_row else 0

        rows = MyDBSQL.DB_SELECT("""
            SELECT car_check_log_id, car_check_log_check_date, car_check_log_check_distance, car_check_log_user_id
            FROM car_check_log
            WHERE car_check_log_car_id='{0}'
            ORDER BY STR_TO_DATE(car_check_log_check_date, '%d-%m-%Y %H:%i') DESC, car_check_log_id DESC
            LIMIT {1} OFFSET {2}
        """.format(car_id, per_page, offset))

        items = []
        for r in rows:
            items.append({
                "id": r.get('car_check_log_id'),
                "check_date": r.get('car_check_log_check_date', ''),
                "distance": r.get('car_check_log_check_distance', ''),
                "user_id": r.get('car_check_log_user_id', '')
            })

        include_latest = str(request.args.get('include_latest', '')).lower() in ('1', 'true', 'yes')
        latest_payload = None
        if include_latest:
            latest_rows = MyDBSQL.DB_SELECT("""
                SELECT * FROM car_check_log
                WHERE car_check_log_car_id='{0}'
                ORDER BY STR_TO_DATE(car_check_log_check_date, '%d-%m-%Y %H:%i') DESC, car_check_log_id DESC
                LIMIT 1
            """.format(car_id))
            if latest_rows:
                latest_row = latest_rows[0]
                try:
                    tires_dict = ast.literal_eval(latest_row.get('car_check_log_check_tire', '{}'))
                except Exception:
                    tires_dict = {}
                tire_list = []
                for idx in sorted(tires_dict.keys(), key=lambda x: int(x) if str(x).isdigit() else 9999):
                    t = tires_dict.get(idx) or {}
                    tire_list.append({
                        "position": t.get("position", ""),
                        "brand": t.get("brand", ""),
                        "brand_name": t.get("brand_name", ""),
                        "tread": t.get("tread", ""),
                        "size": t.get("size", ""),
                        "depth": t.get("depth", ""),
                        "gen": t.get("gen", ""),
                        "code": t.get("code", ""),
                        "pressure": t.get("pressure", ""),
                        "price": t.get("price", ""),
                        "temperature": t.get("temperature", ""),
                        "remark": t.get("remark", "")
                    })
                try:
                    swap_rows = MyDBSQL.DB_SELECT(
                        "SELECT swap_text FROM tire_swap_log WHERE car_check_log_id='{0}' ORDER BY created_at ASC".format(
                            latest_row.get('car_check_log_id')
                        )
                    )
                    swap_logs = [s.get('swap_text', '') for s in swap_rows]
                except Exception:
                    swap_logs = []
                latest_payload = {
                    "id": latest_row.get('car_check_log_id'),
                    "check_date": latest_row.get('car_check_log_check_date', ''),
                    "distance": latest_row.get('car_check_log_check_distance', ''),
                    "user_id": latest_row.get('car_check_log_user_id', ''),
                    "tires": tire_list,
                    "swap_log": swap_logs,
                    "images": {
                        "check_1": _image_url_car(car_id, latest_row.get('car_check_log_check_image_1')),
                        "check_2": _image_url_car(car_id, latest_row.get('car_check_log_check_image_2')),
                        "check_3": _image_url_car(car_id, latest_row.get('car_check_log_check_image_3'))
                    }
                }

        return jsonify(items=items, total=total, page=page, per_page=per_page, latest=latest_payload)

    data = {}
    files = {}
    if request.content_type and request.content_type.startswith("multipart/form-data"):
        data = request.form.to_dict()
        files = request.files
    else:
        data = request.get_json(silent=True) or {}

    distance = str(data.get('distance', '')).strip()
    if distance == '':
        return jsonify(message="Missing distance"), 400
    try:
        float(distance)
    except Exception:
        return jsonify(message="Invalid distance"), 400

    tires_payload = data.get('tires')
    actions_payload = data.get('tire_actions')
    apply_stock = str(data.get('apply_stock', '')).lower() in ('1', 'true', 'yes')
    actions_payload = data.get('tire_actions')
    apply_stock = str(data.get('apply_stock', '')).lower() in ('1', 'true', 'yes')
    actions_payload = data.get('tire_actions')
    apply_stock = str(data.get('apply_stock', '')).lower() in ('1', 'true', 'yes')
    if role == 'R0004':
        actions_payload = None
        apply_stock = False
    swap_payload = data.get('swap_log')
    car_log_car_tire_check = {}
    if tires_payload:
        try:
            tires_list = json.loads(tires_payload) if isinstance(tires_payload, str) else tires_payload
        except Exception:
            tires_list = []
        for idx, tire in enumerate(tires_list, start=1):
            car_log_car_tire_check[str(idx)] = {
                "brand": tire.get("brand", ""),
                "brand_name": tire.get("brand_name", ""),
                "tread": tire.get("tread", ""),
                "size": tire.get("size", ""),
                "depth": tire.get("depth", ""),
                "gen": tire.get("gen", ""),
                "code": tire.get("code", ""),
                "pressure": tire.get("pressure", ""),
                "position": tire.get("position", ""),
                "price": tire.get("price", ""),
                "temperature": tire.get("temperature", "")
            }
    else:
        tire_count = 0
        try:
            tire_count = int(str(car.get('car_type', '')).split(' ')[2])
        except Exception:
            tire_count = 0
        for i in range(tire_count):
            car_log_car_tire_check[str(i + 1)] = {
                "brand": "",
                "brand_name": "",
                "tread": "",
                "size": "",
                "depth": "",
                "gen": "",
                "code": "",
                "pressure": "",
                "position": "",
                "price": "",
                "temperature": ""
            }

    car_check_log_check_date = datetime.datetime.now(tz).strftime("%d-%m-%Y %H:%M")
    car_check_log_id_e = MyDBSQL.GET_COUNT_SYS()['car_check_log_id']
    car_check_log_id = "CARLOG%.10d" % (int(car_check_log_id_e) + 1)



    img1 = ''
    img2 = ''
    img3 = ''
    if files:
        img1 = _save_car_check_image(car_id, files.get('test_pric1') or files.get('image1'))
        img2 = _save_car_check_image(car_id, files.get('test_pric2') or files.get('image2'))
        img3 = _save_car_check_image(car_id, files.get('test_pric3') or files.get('image3'))

    sql = """INSERT INTO `car_check_log`
    (`car_check_log_car_id`, `car_check_log_check_tire`, `car_check_log_check_date`,
     `car_check_log_check_distance`, `car_check_log_check_image_1`, `car_check_log_check_image_2`,
     `car_check_log_check_image_3`, `car_check_log_id`, `car_check_log_user_id`)
    VALUES
    ('{0}', "{1}", '{2}',
     '{3}', '{4}', '{5}',
     '{6}', '{7}', '{8}');""".format(
        car_id,
        car_log_car_tire_check,
        car_check_log_check_date,
        distance,
        img1,
        img2,
        img3,
        car_check_log_id,
        user_id
    )
    MyDBSQL.DB_EXCECUTER(sql)
    MyDBSQL.UPDATE_COUNT_SYS('car_check_log_id', int(car_check_log_id_e) + 1)
    if swap_payload:
        try:
            swap_list = json.loads(swap_payload) if isinstance(swap_payload, str) else swap_payload
        except Exception:
            swap_list = []
        if isinstance(swap_list, list):
            for item in swap_list:
                text = str(item)
                MyDBSQL.DB_EXCECUTER(
                    """INSERT INTO tire_swap_log
                    (car_id, car_check_log_id, swap_text)
                    VALUES ('{0}', '{1}', '{2}');""".format(car_id, car_check_log_id, text.replace("'", "''"))
                )
    if actions_payload and (request.method == 'POST' or apply_stock):
        try:
            actions_list = json.loads(actions_payload) if isinstance(actions_payload, str) else actions_payload
        except Exception:
            actions_list = []
        if isinstance(actions_list, list):
            car_company_id = car.get('car_company', '').split(' - ')[0]
            _apply_tire_actions(actions_list, car_company_id)
    return jsonify(status="Success", check_id=car_check_log_id)

@car_app.route('/api/line/push', methods=['POST'])
@require_jwt
@require_roles('R0001', 'R0002', 'R0003')
def api_line_push():
    data = request.get_json(silent=True) or {}
    user_id = data.get('userId') or data.get('user_id') or ''
    flex_msg = data.get('flexMsg') or data.get('flex_msg')
    if not user_id or not flex_msg:
        return jsonify(message="Missing userId or flexMsg"), 400
    ok, detail = _send_line_push(str(user_id), flex_msg)
    if not ok:
        return jsonify(message="LINE push failed", detail=detail), 500
    return jsonify(status="Success")

@car_app.route('/api/cars/<car_id>/checks/<check_id>', methods=['GET', 'PUT'])
@require_jwt
def api_car_check_update(car_id, check_id):
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')

    car_row = MyDBSQL.GET_CAR_BY_ID(car_id)
    if not car_row:
        return jsonify(message="Car not found"), 404
    car = car_row[0]

    company_ids = _allowed_company_ids(role, user_id)
    if company_ids is not None:
        car_company_id = car.get('car_company', '').split(' - ')[0]
        if car_company_id not in company_ids:
            return jsonify(message="Forbidden"), 403

    check_rows = MyDBSQL.DB_SELECT(
        "SELECT * FROM car_check_log WHERE car_check_log_id='{0}' AND car_check_log_car_id='{1}'".format(
            check_id, car_id
        )
    )
    if not check_rows:
        return jsonify(message="Check not found"), 404
    check_row = check_rows[0]

    if request.method == 'GET':
        try:
            tires_dict = ast.literal_eval(check_row.get('car_check_log_check_tire', '{}'))
        except Exception:
            tires_dict = {}
        tire_list = []
        for idx in sorted(tires_dict.keys(), key=lambda x: int(x) if str(x).isdigit() else 9999):
            t = tires_dict.get(idx) or {}
            tire_list.append({
                "position": t.get("position", ""),
                "brand": t.get("brand", ""),
                "brand_name": t.get("brand_name", ""),
                "tread": t.get("tread", ""),
                "size": t.get("size", ""),
                "depth": t.get("depth", ""),
                "gen": t.get("gen", ""),
                "code": t.get("code", ""),
                "pressure": t.get("pressure", ""),
                "price": t.get("price", ""),
                "temperature": t.get("temperature", ""),
                "remark": t.get("remark", "")
            })
        try:
            swap_rows = MyDBSQL.DB_SELECT(
                "SELECT swap_text FROM tire_swap_log WHERE car_check_log_id='{0}' ORDER BY created_at ASC".format(
                    check_id
                )
            )
            swap_logs = [s.get('swap_text', '') for s in swap_rows]
        except Exception:
            swap_logs = []
        return jsonify(
            id=check_row.get('car_check_log_id'),
            distance=check_row.get('car_check_log_check_distance', ''),
            check_date=check_row.get('car_check_log_check_date', ''),
            tires=tire_list,
            swap_log=swap_logs,
            images={
                "check_1": _image_url_car(car_id, check_row.get('car_check_log_check_image_1')),
                "check_2": _image_url_car(car_id, check_row.get('car_check_log_check_image_2')),
                "check_3": _image_url_car(car_id, check_row.get('car_check_log_check_image_3'))
            }
        )

    data = {}
    files = {}
    if request.content_type and request.content_type.startswith("multipart/form-data"):
        data = request.form.to_dict()
        files = request.files
    else:
        data = request.get_json(silent=True) or {}
    apply_stock = str(data.get('apply_stock', '')).lower() in ('1', 'true', 'yes')
    actions_payload = data.get('tire_actions')
    if role == 'R0004':
        apply_stock = False
        actions_payload = None
   
    distance = str(data.get('distance', check_row.get('car_check_log_check_distance', ''))).strip()
    if distance == '':
        return jsonify(message="Missing distance"), 400
    try:
        float(distance)
    except Exception:
        return jsonify(message="Invalid distance"), 400

    tires_payload = data.get('tires')
    car_log_car_tire_check = None
    if tires_payload:
        try:
            tires_list = json.loads(tires_payload) if isinstance(tires_payload, str) else tires_payload
        except Exception:
            tires_list = []
        car_log_car_tire_check = {}
        for idx, tire in enumerate(tires_list, start=1):
            car_log_car_tire_check[str(idx)] = {
                "brand": tire.get("brand", ""),
                "brand_name": tire.get("brand_name", ""),
                "tread": tire.get("tread", ""),
                "size": tire.get("size", ""),
                "depth": tire.get("depth", ""),
                "gen": tire.get("gen", ""),
                "code": tire.get("code", ""),
                "pressure": tire.get("pressure", ""),
                "position": tire.get("position", ""),
                "price": tire.get("price", ""),
                "remark": tire.get("remark", ""),
                "temperature": tire.get("temperature", "")
            }

    img1 = check_row.get('car_check_log_check_image_1', '')
    img2 = check_row.get('car_check_log_check_image_2', '')
    img3 = check_row.get('car_check_log_check_image_3', '')
    if files:
        new1 = _save_car_check_image(car_id, files.get('test_pric1') or files.get('image1'))
        new2 = _save_car_check_image(car_id, files.get('test_pric2') or files.get('image2'))
        new3 = _save_car_check_image(car_id, files.get('test_pric3') or files.get('image3'))
        if new1:
            img1 = new1
        if new2:
            img2 = new2
        if new3:
            img3 = new3

    set_parts = [
        "`car_check_log_check_distance` = '{0}'".format(distance),
        "`car_check_log_check_image_1` = '{0}'".format(img1),
        "`car_check_log_check_image_2` = '{0}'".format(img2),
        "`car_check_log_check_image_3` = '{0}'".format(img3),
        "`car_check_log_user_id` = '{0}'".format(user_id)
    ]
    if car_log_car_tire_check is not None:
        set_parts.append("`car_check_log_check_tire` = \"{0}\"".format(car_log_car_tire_check))
    sql = """UPDATE `car_check_log` SET
                {1}
             WHERE `car_check_log_id` = '{0}'""".format(check_id, ", ".join(set_parts))
    MyDBSQL.DB_EXCECUTER(sql)

    swap_payload = data.get('swap_log')
    if swap_payload is not None:
        MyDBSQL.DB_EXCECUTER("DELETE FROM tire_swap_log WHERE car_check_log_id='{0}'".format(check_id))
        try:
            swap_list = json.loads(swap_payload) if isinstance(swap_payload, str) else swap_payload
        except Exception:
            swap_list = []
        if isinstance(swap_list, list):
            for item in swap_list:
                text = str(item)
                MyDBSQL.DB_EXCECUTER(
                    """INSERT INTO tire_swap_log
                    (car_id, car_check_log_id, swap_text)
                    VALUES ('{0}', '{1}', '{2}');""".format(car_id, check_id, text.replace("'", "''"))
                )
    if actions_payload and apply_stock:
        try:
        
            actions_list = json.loads(actions_payload) if isinstance(actions_payload, str) else actions_payload
          
       
        except Exception:
            actions_list = []
        if isinstance(actions_list, list):
            car_company_id = car.get('car_company', '').split(' - ')[0]
            logger.info("car_company_id=%s", car_company_id)
            logger.info("actions_list=%s", actions_list)
            _apply_tire_actions(actions_list, car_company_id)
    return jsonify(status="Success")

@car_app.route('/api/cars/<car_id>/checks/history', methods=['GET'])
@require_jwt
def api_car_checks_history(car_id):
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')

    car_row = MyDBSQL.GET_CAR_BY_ID(car_id)
    if not car_row:
        return jsonify(message="Car not found"), 404
    car = car_row[0]

    company_ids = _allowed_company_ids(role, user_id)
    if company_ids is not None:
        car_company_id = car.get('car_company', '').split(' - ')[0]
        if car_company_id not in company_ids:
            return jsonify(message="Forbidden"), 403

    all_rows = MyDBSQL.DB_SELECT("""
        SELECT car_check_log_id, car_check_log_check_date
        FROM car_check_log
        WHERE car_check_log_car_id=%s
        ORDER BY STR_TO_DATE(car_check_log_check_date, '%d-%m-%Y %H:%i') ASC, car_check_log_id ASC
    """, (car_id,))
    rid_map = {}
    for idx, row in enumerate(all_rows):
        rid_map[row['car_check_log_id']] = idx + 1

    rows = MyDBSQL.DB_SELECT("""
        SELECT car_check_log_id, car_check_log_check_date, car_check_log_check_distance,
               car_check_log_user_id, check_no
         
        FROM car_check_log
        WHERE car_check_log_car_id=%s
        ORDER BY STR_TO_DATE(car_check_log_check_date, '%d-%m-%Y %H:%i') DESC, car_check_log_id DESC
    """, (car_id,))

    swaps_by_log = {}
    log_ids = [r.get('car_check_log_id') for r in rows if r.get('car_check_log_id')]
    if log_ids:
        placeholders = ", ".join(["%s"] * len(log_ids))
        try:
            swap_rows = MyDBSQL.DB_SELECT(
                "SELECT car_check_log_id, swap_text FROM tire_swap_log "
                "WHERE car_check_log_id IN ({0}) ORDER BY created_at ASC".format(placeholders),
                tuple(log_ids),
            )
            for swap in swap_rows:
                swaps_by_log.setdefault(swap.get('car_check_log_id'), []).append(
                    swap.get('swap_text', '')
                )
        except Exception:
            swaps_by_log = {}

    items = []
    for r in rows:
        cidlog = r.get('car_check_log_id')
        rid = rid_map.get(cidlog, 1)
        items.append({
            "id": cidlog,
            "rid": rid,
            "check_date": r.get('car_check_log_check_date', ''),
            "distance": r.get('car_check_log_check_distance', ''),
            "user_id": r.get('car_check_log_user_id', ''),
            "report_url": "/car_report_print?car_id={0}&rid={1}&cidlog={2}".format(car_id, rid, cidlog),
            "swap_logs": swaps_by_log.get(cidlog, []),
             "check_no": r.get('check_no', ''),
        })

    return jsonify(items=items)

@car_app.route('/api/cars/<car_id>/checks/<check_id>/report', methods=['GET'])
@require_jwt
def api_car_check_report(car_id, check_id):
    debug_enabled = _qbool("debug", False)

    try:
        role = g.jwt.get('user_role')
        user_id = g.jwt.get('user_id')

        # ====== car ======
        car_row = MyDBSQL.GET_CAR_BY_ID(car_id)
        if not car_row:
            return jsonify(message="Car not found"), 404
        car = car_row[0]

        company_ids = _allowed_company_ids(role, user_id)
        if company_ids is not None:
            car_company_id = car.get('car_company', '').split(' - ')[0]
            if car_company_id not in company_ids:
                return jsonify(message="Forbidden"), 403

        # ====== check row ======
        check_rows = MyDBSQL.DB_SELECT(
            "SELECT * FROM car_check_log WHERE car_check_log_id='{0}' AND car_check_log_car_id='{1}'".format(
                check_id, car_id
            )
        )
        if not check_rows:
            return jsonify(message="Check not found"), 404
        check_row = check_rows[0]

        # ====== all logs / rid ======
        all_logs = MyDBSQL.GET_CHECK_LOG_BY_CID(car_id)
        if not all_logs:
            return jsonify(message="Report data not found"), 404

        rid_map = {}
        for idx, row in enumerate(all_logs):
            rid_map[row['car_check_log_id']] = idx + 1
            try:
                row['car_check_log_check_tire'] = ast.literal_eval(row['car_check_log_check_tire'])
            except Exception:
                row['car_check_log_check_tire'] = {}

        rid = rid_map.get(check_id, 1)
        rid_idx = max(rid - 1, 0)

        # ====== tire dicts ======
        tire_size_rows = MyDBSQL.DB_SELECT("SELECT * FROM tire_size;")
        tire_size_dict = {t['tire_size_id']: t['tire_size'] for t in tire_size_rows}

        tire_rows = MyDBSQL.GET_ALL_TIRE()
        tire_dict = {t['tire_id']: t for t in tire_rows}

        # ====== summary calc ======
        if len(all_logs) > 1:
            last_date = all_logs[rid_idx]['car_check_log_check_date']
            last_mile = all_logs[rid_idx]['car_check_log_check_distance']
            mile_s = float(all_logs[rid_idx]['car_check_log_check_distance']) - float(all_logs[0]['car_check_log_check_distance'])
        else:
            last_date = all_logs[0]['car_check_log_check_date']
            last_mile = all_logs[0]['car_check_log_check_distance']
            mile_s = 0

        log_tires = all_logs[rid_idx].get('car_check_log_check_tire') or {}

        def _key_sort(val):
            try:
                return int(val)
            except Exception:
                return 9999

        tires = []
        for key in sorted(log_tires.keys(), key=_key_sort):
            entry = log_tires.get(key) or {}
            gen = entry.get('gen')
            tire_row = tire_dict.get(gen)

            tire_size = None
            tire_identity = None
            tire_gen = ""
            tire_code = entry.get('code', '')

            if tire_row:
                tire_size = tire_size_dict.get(tire_row.get('tire_size'))
                tire_identity = tire_row.get('tire_identity')
                tire_gen = tire_row.get('tire_generation', '')
                if not tire_code:
                    tire_code = tire_row.get('tire_serial', '') or tire_row.get('tire_code', '') or tire_code

            tread_new = entry.get('tread', '')
            depth_now = entry.get('depth', '')

            if tread_new == '' or are_all_characters_numbers(str(tread_new)) != True:
                tread_new = 0
            if depth_now == '' or are_all_characters_numbers(str(depth_now)) != True:
                depth_now = 0

            if are_all_characters_numbers(str(all_logs[0]['car_check_log_check_tire'].get(key, {}).get('depth', 0))) != True:
                tread_first = 0
            else:
                tread_first = all_logs[0]['car_check_log_check_tire'].get(key, {}).get('depth', 0)

            if tread_first == 0 or are_all_characters_numbers(str(tread_first)) != True:
                tread_use = 0
            else:
                tread_use = float(tread_first) - float(depth_now)

            dept_use_per_mile = 0
            if tread_use != 0:
                dept_use_per_mile = mile_s / float(tread_use)

            predict = 0
            if dept_use_per_mile != 0:
                try:
                    predict = float(tread_new) * dept_use_per_mile
                except Exception:
                    predict = 0

            price_value = 0
            try:
                price_value = float(str(entry.get('price', '0')).replace(',', ''))
            except Exception:
                price_value = 0

            price_km = 0
            if predict != 0:
                price_km = price_value / float(predict)

            tires.append({
                "index": key,
                "position": entry.get('position', ''),
                "brand_name": entry.get('brand_name', ''),
                "serial": tire_code,
                "tire_size": tire_size or "ไม่มีข้อมูล",
                "tire_identity": tire_identity or "ไม่มีข้อมูล",
                "tire_gen": tire_gen,
                "price": entry.get('price', ''),
                "tread_new": str(tread_new),
                "tread_first": str(tread_first),
                "depth": str(depth_now),
                "tread_used": "%.3f" % float(tread_use) if tread_use != 0 else "0",
                "avg_km_per_mm": "{:,.0f}".format(dept_use_per_mile) if dept_use_per_mile != 0 else "0",
                "cpk": "%.3f" % price_km if price_km != 0 else "0",
                "predict": "{:,.0f}".format(predict) if predict != 0 else "0",
                "condition": entry.get('pressure', '') ,
                "remark": entry.get('remark', '')
            })

        # ====== brand/company/branch ======
        brand_name = ''
        brand_rows = MyDBSQL.GET_BRAND_CAR_BY_ID(car.get('car_brand', ''))
        if brand_rows:
            brand_name = brand_rows[0].get('brand_car_name', '')

        company_name = ''
        company_id = car.get('car_company', '').split(' - ')[0]
        if company_id:
            company_rows = MyDBSQL.GET_COMPANY_BY_COMPANY_ID(company_id)
            if company_rows:
                company_name = company_rows[0].get('company_name', '')

        branch_name = ''
        branch_id = ''
        try:
            branch_id = car.get('car_company', '').split(' - ')[1]
        except Exception:
            branch_id = ''
        if branch_id:
            branch_rows = MyDBSQL.GET_BRANCH_BY_BID(branch_id)
            if branch_rows:
                branch_name = branch_rows[0].get('branch_name', '')

        # ====== swap logs ======
        try:
            swap_rows = MyDBSQL.DB_SELECT(
                "SELECT swap_text FROM tire_swap_log WHERE car_check_log_id='{0}' ORDER BY created_at ASC".format(
                    check_id
                )
            )
            swap_logs = [s.get('swap_text', '') for s in swap_rows]
        except Exception:
            swap_logs = []

        # ====== images: url + optional embed ======
        embed_images = _qbool("embed_images", False)
        embed_set = _parse_embed_list()  # empty if not provided
        image_size = _qstr("image_size", "full").strip().lower()
        if image_size not in ("full", "thumb"):
            image_size = "full"

        img_files = {
            "check_1": check_row.get('car_check_log_check_image_1'),
            "check_2": check_row.get('car_check_log_check_image_2'),
            "check_3": check_row.get('car_check_log_check_image_3'),
        }

        images = {
            k: _image_url_car_size(car_id, v, image_size)
            for k, v in img_files.items()
        }

        data = {
            "car": {
                "id": car.get('car_id', ''),
                "registration_number": car.get('car_registration_number', ''),
                "type": car.get('car_type', ''),
                "brand_name": brand_name,
                "company_name": company_name,
                "branch_name": branch_name,
                "driver": car.get('car_driver', '')
            },
            "check": {
                "id": check_row.get('car_check_log_id', ''),
                "rid": rid,
                "date": check_row.get('car_check_log_check_date', ''),
                "distance": check_row.get('car_check_log_check_distance', ''),
                "user_id": check_row.get('car_check_log_user_id', '')
            },
            "summary": {
                "start_date": all_logs[0].get('car_check_log_check_date', ''),
                "start_mile": all_logs[0].get('car_check_log_check_distance', ''),
                "last_date": last_date,
                "last_mile": last_mile,
                "distance_used": "%.0f" % (
                    float(all_logs[rid_idx].get('car_check_log_check_distance', 0))
                    - float(all_logs[0].get('car_check_log_check_distance', 0))
                ),
                "round": str(rid)
            },
            "tires": tires,
            "swap_logs": swap_logs,
            "images": images,
        }

        # ✅ ส่ง images_data เฉพาะเมื่อขอจริง
        if embed_images:
            # ถ้าไม่ได้ระบุ embed=... ให้ embed ทั้งหมดที่มีไฟล์
            want = embed_set if embed_set else {"check_1", "check_2", "check_3"}
            images_data = {}
            for k in ("check_1", "check_2", "check_3"):
                if k in want and img_files.get(k):
                    images_data[k] = _image_data_url_car(car_id, img_files[k])
                else:
                    images_data[k] = None
            data["images_data"] = images_data

        if debug_enabled:
            image_paths = {
                k: (os.path.join("static", "images", "car", car_id, v) if v else None)
                for k, v in img_files.items()
            }
            image_exists = {k: (os.path.exists(p) if p else False) for k, p in image_paths.items()}
            data["debug"] = {
                "car_id": car_id,
                "check_id": check_id,
                "rid": rid,
                "all_logs_count": len(all_logs),
                "log_tires_count": len(log_tires),
                "embed_images": embed_images,
                "embed": sorted(list(embed_set)) if embed_set else [],
                "image_size": image_size,
                "image_files": img_files,
                "image_paths": image_paths,
                "image_exists": image_exists,
            }

        resp = jsonify(data=data)
         
        # แนะนำ: ไม่ cache report เพราะข้อมูลอาจเปลี่ยน/มีสิทธิ์
        resp.headers["Cache-Control"] = "no-store"

        return resp

    except Exception as e:
        car_app.logger.exception("api_car_check_report failed car_id=%s check_id=%s", car_id, check_id)
        if debug_enabled:
            return jsonify(message="Internal error", error=str(e), traceback=traceback.format_exc()), 500
        return jsonify(message="Internal error"), 500
 

@car_app.route('/api/cars/<car_id>/check-summary', methods=['GET'])
@require_jwt
def api_car_check_summary(car_id):
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')

    car_row = MyDBSQL.GET_CAR_BY_ID(car_id)
    if not car_row:
        return jsonify(message="Car not found"), 404
    car = car_row[0]

    company_ids = _allowed_company_ids(role, user_id)
    if company_ids is not None:
        car_company_id = car.get('car_company', '').split(' - ')[0]
        if car_company_id not in company_ids:
            return jsonify(message="Forbidden"), 403

    latest = MyDBSQL.DB_SELECT("""
        SELECT car_check_log_check_date, car_check_log_check_distance
        FROM car_check_log
        WHERE car_check_log_car_id='{0}'
        ORDER BY STR_TO_DATE(car_check_log_check_date, '%d-%m-%Y %H:%i') DESC, car_check_log_id DESC
        LIMIT 1
    """.format(car_id))
    first = MyDBSQL.DB_SELECT("""
        SELECT car_check_log_check_date, car_check_log_check_distance
        FROM car_check_log
        WHERE car_check_log_car_id='{0}'
        ORDER BY STR_TO_DATE(car_check_log_check_date, '%d-%m-%Y %H:%i') ASC, car_check_log_id ASC
        LIMIT 1
    """.format(car_id))

    return jsonify(
        latest_date=latest[0]['car_check_log_check_date'] if latest else "",
        latest_distance=latest[0]['car_check_log_check_distance'] if latest else "",
        first_date=first[0]['car_check_log_check_date'] if first else "",
        first_distance=first[0]['car_check_log_check_distance'] if first else ""
    )

@car_app.route('/api/car/options', methods=['GET'])
@require_jwt
def api_car_options():
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')

    company_ids = _allowed_company_ids(role, user_id)
    companies = []

    if company_ids is None:
        query = """
            SELECT company.company_id, company.company_name, branch.branch_id, branch.branch_name
            FROM company
            LEFT JOIN branch ON company.company_id = branch.branch_company_id
        """
        rows = MyDBSQL.DB_SELECT(query)
    elif company_ids:
        ids_string = ', '.join(["'{}'".format(cid) for cid in company_ids])
        query = """
            SELECT company.company_id, company.company_name, branch.branch_id, branch.branch_name
            FROM company
            LEFT JOIN branch ON company.company_id = branch.branch_company_id
            WHERE company.company_id IN ({0})
        """.format(ids_string)
        rows = MyDBSQL.DB_SELECT(query)
    else:
        rows = []

    for r in rows:
        branch_id = r.get('branch_id')
        branch_name = r.get('branch_name')
        if branch_id and branch_name:
            value = "{0} - {1}".format(r['company_id'], branch_id)
            label = "{0} - {1}".format(r['company_name'], branch_name)
        else:
            value = "{0} -".format(r['company_id'])
            label = "{0} (ไม่มีสาขา)".format(r['company_name'])
        companies.append({"value": value, "label": label})

    brands = []
    for b in MyDBSQL.GET_ALL_BRAND_CAR():
        brands.append({"value": b['brand_car_id'], "label": b['brand_car_name']})

    return jsonify(companies=companies, brands=brands)

@car_app.route('/api/brand-cars', methods=['GET', 'POST'])
@require_jwt
def api_brand_cars():
    if request.method == 'GET':
        search = (request.args.get('search') or '').strip()
        sql = "SELECT brand_car_id, brand_car_name FROM brand_car"
        if search:
            safe = search.replace("'", "''")
            sql += " WHERE brand_car_id LIKE '%{0}%' OR brand_car_name LIKE '%{0}%'".format(safe)
        sql += " ORDER BY brand_car_name ASC"
        rows = MyDBSQL.DB_SELECT(sql)
        items = [{"id": r['brand_car_id'], "name": r['brand_car_name']} for r in rows]
        return jsonify(items=items)

    if g.jwt.get('user_role') != 'R0001':
        return jsonify(message="Forbidden"), 403

    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    if not name:
        return jsonify(message="Missing name"), 400
    count_e = MyDBSQL.GET_COUNT_SYS()['brand_car_id']
    brand_car_id = "BRC%.7d" % (int(count_e) + 1)
    MyDBSQL.INSERT_BRAND_CAR(brand_car_id, name)
    MyDBSQL.UPDATE_COUNT_SYS('brand_car_id', int(count_e) + 1)
    return jsonify(id=brand_car_id, name=name)

@car_app.route('/api/brand-cars/<brand_id>', methods=['PUT', 'DELETE'])
@require_jwt
@require_roles('R0001')
def api_brand_car_detail(brand_id):
    if request.method == 'DELETE':
        sql = "DELETE FROM `brand_car` WHERE brand_car_id = '{0}';".format(brand_id)
        MyDBSQL.DB_EXCECUTER(sql)
        return jsonify(status="Success")

    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    if not name:
        return jsonify(message="Missing name"), 400
    sql = "UPDATE `brand_car` SET `brand_car_name` = '{1}' WHERE `brand_car_id` = '{0}';".format(brand_id, name)
    MyDBSQL.DB_EXCECUTER(sql)
    return jsonify(status="Success")

@car_app.route('/api/cars/<car_id>', methods=['GET', 'PUT'])
@require_jwt
def api_car_detail(car_id):
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')
    company_ids = _allowed_company_ids(role, user_id)

    car_row = MyDBSQL.GET_CAR_BY_ID(car_id)
    if not car_row:
        return jsonify(message="Car not found"), 404
    car = car_row[0]

    if company_ids is not None:
        car_company_id = car.get('car_company', '').split(' - ')[0]
        if car_company_id not in company_ids:
            return jsonify(message="Forbidden"), 403

    if request.method == 'GET':
        brand_name = ""
        try:
            brand_name = MyDBSQL.GET_BRAND_CAR_BY_ID(car.get('car_brand', ''))[0]['brand_car_name']
        except Exception:
            brand_name = car.get('car_brand', '')

        company_label = car.get('car_company', '')
        try:
            parts = company_label.split(' - ')
            company_name = MyDBSQL.GET_COMPANY_BY_COMPANY_ID(parts[0])[0]['company_name'] if parts[0] else ''
            branch_name = ''
            if len(parts) > 1 and parts[1]:
                branch_rows = MyDBSQL.GET_BRANCH_BY_BID(parts[1])
                branch_name = branch_rows[0]['branch_name'] if branch_rows else ''
            if company_name and branch_name:
                company_label = "{0} - {1}".format(company_name, branch_name)
            elif company_name:
                company_label = company_name
        except Exception:
            pass

        return jsonify({
            "car_company": car.get('car_company', ''),
            "car_company_label": company_label,
            "car_brand": car.get('car_brand', ''),
            "car_brand_name": brand_name,
            "car_registration_number": car.get('car_registration_number', ''),
            "car_number": car.get('car_number', ''),
            "car_driver": car.get('car_driver', ''),
            "car_phone": car.get('car_phone', ''),
            "car_type": car.get('car_type', ''),
            "car_mile": car.get('car_mile', ''),
            "car_registration_date": _to_html_date(car.get('car_registration_date', '')),
            "car_tax_expiry": _to_html_date(car.get('car_tax_expiry', '')),
            "car_act_expiry": _to_html_date(car.get('car_act_expiry', '')),
            "car_insurance_expiry": _to_html_date(car.get('car_insurance_expiry', '')),
            "car_pic_profile1": _image_url_car(car_id, car.get('car_pic_profile1', '')),
            "car_pic_profile2": _image_url_car(car_id, car.get('car_pic_profile2', '')),
            "car_pic_profile3": _image_url_car(car_id, car.get('car_pic_profile3', ''))
        })

    if role not in ('R0001', 'R0002', 'R0003'):
        return jsonify(message="Forbidden"), 403

   # data = request.get_json(silent=True) or {}
    if request.is_json:
        data = request.get_json(silent=True) or {}
    else:
        data = request.form.to_dict() or {}

    required = ['car_company', 'car_brand', 'car_registration_number', 'car_number',
                'car_driver', 'car_phone', 'car_type', 'car_mile', 'car_registration_date']
    for key in required:
        if not data.get(key):
            return jsonify(message="Missing {0}".format(key)), 400
    try:
        document_dates = _car_document_dates(data, fallback=car)
    except ValueError as exc:
        return jsonify(message=str(exc)), 400

    # files จาก Flask เป็น MultiDict (มี .get ได้)
    files = request.files

    pic1 = _save_car_check_image(car_id, files.get('car_pic_profile1')) or (car or {}).get('car_pic_profile1', '')
    pic2 = _save_car_check_image(car_id, files.get('car_pic_profile2')) or (car or {}).get('car_pic_profile2', '')
    pic3 = _save_car_check_image(car_id, files.get('car_pic_profile3')) or (car or {}).get('car_pic_profile3', '')

    # pic1 = _save_car_check_image(car_id, files.get('car_pic_profile1') if files else None) or car.get('car_pic_profile1', '')
    # pic2 = _save_car_check_image(car_id, files.get('car_pic_profile2') if files else None) or car.get('car_pic_profile2', '')
    # pic3 = _save_car_check_image(car_id, files.get('car_pic_profile3') if files else None) or car.get('car_pic_profile3', '')

    MyDBSQL.UPDATE_CAR(
        car_id,
        data['car_company'],
        data['car_brand'],
        data['car_registration_number'],
        data['car_number'],
        data['car_driver'],
        data['car_phone'],
        data['car_type'],
        data['car_mile'],
        data['car_registration_date'],
        pic1,
        pic2,
        pic3
    )
    _update_car_document_dates(car_id, document_dates)

    return jsonify(status="Success")

@car_app.route('/api/cars', methods=['POST'])
@require_jwt
@require_roles('R0001', 'R0002', 'R0003')
def api_car_create():
    role = g.jwt.get('user_role')
    user_id = g.jwt.get('user_id')
    company_ids = _allowed_company_ids(role, user_id)

    data = {}
    files = {}
    if request.content_type and request.content_type.startswith("multipart/form-data"):
        data = request.form.to_dict()
        files = request.files
    else:
        data = request.get_json(silent=True) or {}
    required = ['car_company', 'car_brand', 'car_registration_number', 'car_number',
                'car_driver', 'car_phone', 'car_type', 'car_mile', 'car_registration_date']
    for key in required:
        if not data.get(key):
            return jsonify(message="Missing {0}".format(key)), 400
    try:
        document_dates = _car_document_dates(data)
    except ValueError as exc:
        return jsonify(message=str(exc)), 400

    if company_ids is not None:
        car_company_id = data.get('car_company', '').split(' - ')[0]
        if car_company_id not in company_ids:
            return jsonify(message="Forbidden"), 403

    count_u = MyDBSQL.GET_COUNT_SYS()['car_id']
    car_id = "CAR%.7d" % (int(count_u) + 1)

    os.makedirs("static/images/car/" + car_id, exist_ok=True)

    pic1 = _save_car_check_image(car_id, files.get('car_pic_profile1') if files else None)
    pic2 = _save_car_check_image(car_id, files.get('car_pic_profile2') if files else None)
    pic3 = _save_car_check_image(car_id, files.get('car_pic_profile3') if files else None)

    car_type = data['car_type']
    try:
        tire_count = int(car_type.split(' ')[2])
    except Exception:
        tire_count = 0

    car_log_car_tire_check = {}
    for i in range(tire_count):
        car_log_car_tire_check[str(i + 1)] = {
            "brand": "",
            "brand_name": "",
            "tread": "",
            "size": "",
            "depth": "",
            "gen": "",
            "code": "",
            "pressure": "",
            "position": "",
            "price": "",
            "temperature": ""
        }

    count_car_id_log = MyDBSQL.GET_COUNT_SYS()['car_log_id']
    car_id_log = "CARL%.7d" % (int(count_car_id_log) + 1)
    MyDBSQL.INSERT_CAR_LOG(
        car_id_log,
        car_id,
        data['car_mile'],
        data['car_registration_date'],
        car_log_car_tire_check
    )

    MyDBSQL.INSERT_CAR(
        car_id,
        data['car_company'],
        data['car_brand'],
        data['car_registration_number'],
        data['car_number'],
        data['car_driver'],
        data['car_phone'],
        data['car_type'],
        data['car_mile'],
        data['car_registration_date'],
        pic1,
        pic2,
        pic3
    )
    _update_car_document_dates(car_id, document_dates)

    MyDBSQL.UPDATE_COUNT_SYS('car_log_id', int(count_car_id_log) + 1)
    MyDBSQL.UPDATE_COUNT_SYS('car_id', int(count_u) + 1)

    return jsonify(status="Success", car_id=car_id)

@car_app.route('/brand_car', methods=['GET'])
def brand_car():
    if 'user_name' in session:
        if session['user_role'] == 'R0001':
            TIRE_LIST_BRAND = MyDBSQL.DB_SELECT("SELECT * FROM brand_car;")
            return render_template('brand_car.html',page_num=52, TIRE_LIST_BRAND=TIRE_LIST_BRAND)
    else:
        return redirect('/login')

@car_app.route('/_brand_car_add', methods=['POST'])
def _brand_car_add():
    if 'user_name' in session:
        # Product_list = MyDBSQL.GET_ALL_PRODUCT()
        count_e = MyDBSQL.GET_COUNT_SYS()['brand_car_id']

        brand_car_id = "BRC%.7d" % (int(count_e) + 1)
        brand_car_name = request.form['brand_new_name']

        MyDBSQL.INSERT_BRAND_CAR(brand_car_id, brand_car_name)

        MyDBSQL.UPDATE_COUNT_SYS('brand_car_id', int(count_e) + 1)

        return jsonify(ID=brand_car_id, name=brand_car_name)

    else:
        return redirect('/login')

@car_app.route('/brand_confirm_delete_car', methods=['GET', 'POST'])
def brand_confirm_delete_car():
    if 'user_name' in session:
        if request.method == 'POST':
            brand_car_id = request.form['ids']

            sql_tire_stock = """DELETE FROM `brand_car` WHERE brand_car_id = '{0}';""".format(brand_car_id)

            MyDBSQL.DB_EXCECUTER(sql_tire_stock)

            return jsonify(status='Success')
    else:
        return redirect('/login')

@car_app.route('/car_add', methods=['GET', 'POST'])
def car_add():
    if 'user_name' in session:
        if request.method == "GET":
            if session['user_role'] == 'R0003' or session['user_role'] == 'R0004':
                # COMPANY_LIST = MyDBSQL.GET_COMPANY_BY_USER_ID(session['user_id'])
                query = """SELECT company.company_id, company.company_name, company.company_username_id as company_username_id,
                branch.branch_id, branch.branch_name
                FROM company
                JOIN branch ON company.company_id = branch.branch_company_id

                WHERE company.company_username_id = '{0}';
                """.format(session['user_id'])

                COMPANY_LIST = MyDBSQL.DB_SELECT(query)

            elif session['user_role'] == 'R0001':
                query = """SELECT company.company_id, company.company_name, company.company_username_id as company_username_id,
                branch.branch_id, branch.branch_name
                FROM company
                JOIN branch ON company.company_id = branch.branch_company_id
                """

                COMPANY_LIST = MyDBSQL.DB_SELECT(query)

            elif session['user_role'] == 'R0002':
                COMPANY_LIST = MyDBSQL.DB_SELECT("SELECT * FROM company WHERE company_user_salse_provider='{0}'".format(session['user_id']))

                company_ids = list()
                for i in COMPANY_LIST:
                    company_ids.append(i['company_id'])

                ids_string = ', '.join(["'{}'".format(ids) for ids in company_ids])

                if ids_string != '':
                    query = """
                        SELECT company.company_id,
                               company.company_name,
                               company.company_username_id as company_username_id,
                               branch.branch_id,
                               branch.branch_name
                        FROM company
                        JOIN branch ON company.company_id = branch.branch_company_id
                        WHERE company.company_id IN ({0})
                    """.format(ids_string)
                    COMPANY_LIST = MyDBSQL.DB_SELECT(query)
                else:
                    COMPANY_LIST = []



            ALL_BRAND_CAR_list = MyDBSQL.GET_ALL_BRAND_CAR()
            brcar_check = list()
            ALL_BRAND_CAR = list()

            for i in ALL_BRAND_CAR_list:
                if i['brand_car_name'] not in brcar_check:
                    ALL_BRAND_CAR.append(i)
                    brcar_check.append(i['brand_car_name'])

            BRAND_TIRE_list = MyDBSQL.GET_ALL_BRAND_TIRE()

            return render_template('car_add.html',page_num=4, COMPANY_LIST=COMPANY_LIST,
                                   ALL_BRAND_CAR=ALL_BRAND_CAR, BRAND_TIRE_list=BRAND_TIRE_list)

        else:

            file_m = request.files
            list_keys = ['car_id', 'car_company', 'car_brand', 'car_registration_number', 'car_number',
             'car_driver', 'car_phone', 'car_type', 'car_mile', 'car_registration_date', 'car_pic_profile1',
             'car_pic_profile2', 'car_pic_profile3']

            count_u = MyDBSQL.GET_COUNT_SYS()['car_id']

            car_id = "CAR%.7d" % (int(count_u) + 1)

            car_company = request.form['car_company']
            car_brand = request.form['car_brand']
            car_registration_number = request.form['car_registration_number']
            car_number = request.form['car_number']
            car_driver = request.form['car_driver']
            car_phone = request.form['car_phone']
            car_type = request.form['car_type']
            car_mile = request.form['car_mile']
            car_registration_date = request.form['car_registration_date']

            #### CREATE CAR IMAGE 1 ####
            try:
                os.mkdir("static/images/car/" + car_id)
            except FileExistsError:
                pass

            if file_m['car_pic_profile1'].filename != '':
                car_pic_profile1 = file_m['car_pic_profile1'].filename
                file_m['car_pic_profile1'].save('static/images/car/' + car_id + '/' + car_pic_profile1)
            else:
                car_pic_profile1 = ''

            #### CREATE CAR IMAGE 2 ####

            if file_m['car_pic_profile2'].filename != '':
                car_pic_profile2 = file_m['car_pic_profile2'].filename
                file_m['car_pic_profile2'].save('static/images/car/' + car_id + '/' + car_pic_profile2)
            else:
                car_pic_profile2 = ''

            #### CREATE CAR IMAGE 3 ####

            if file_m['car_pic_profile3'].filename != '':
                car_pic_profile3 = file_m['car_pic_profile3'].filename
                file_m['car_pic_profile3'].save('static/images/car/' + car_id + '/' + car_pic_profile3)
            else:
                car_pic_profile3 = ''

            ########

            car_log_car_tire_check = {}
            for i in range(int(car_type.split(' ')[2])):
                car_log_car_tire_check[str(i + 1)] = {
                                                      "brand" : '',
                                                        "brand_name" : '',
                                                        "tread" : '',
                                                        "size" : '',
                                                        "depth" : '',
                                                        "gen" : '',
                                                        "code" : '',
                                                        "pressure" : '',
                                                        "position" : '',
                                                        "price" : '',
                                                        "temperature" : ''}

            count_car_id_log = MyDBSQL.GET_COUNT_SYS()['car_log_id']
            car_id_log = "CARL%.7d" % (int(count_car_id_log) + 1)

            MyDBSQL.INSERT_CAR_LOG(car_id_log, car_id,
                car_mile, car_registration_date,
                car_log_car_tire_check)

            MyDBSQL.INSERT_CAR(car_id, car_company, car_brand, car_registration_number, car_number,
            car_driver, car_phone, car_type, car_mile, car_registration_date, car_pic_profile1,
            car_pic_profile2, car_pic_profile3)

            MyDBSQL.UPDATE_COUNT_SYS('car_log_id', int(count_car_id_log) + 1)

            MyDBSQL.UPDATE_COUNT_SYS('car_id', int(count_u) + 1)


            return redirect('/carslist')

    else:
        return redirect('/login')

@car_app.route('/car_detail', methods=['GET', 'POST'])
def car_detail():
    if 'user_name' in session:
        if request.method == "GET":
            car_id = request.args.get('car_id', '?', str)

            if session['user_role'] == 'R0003' or session['user_role'] == 'R0004':
                # COMPANY_LIST = MyDBSQL.GET_COMPANY_BY_USER_ID(session['user_id'])
                query = """SELECT company.company_id, company.company_name, company.company_username_id as company_username_id,
                branch.branch_id, branch.branch_name
                FROM company
                JOIN branch ON company.company_id = branch.branch_company_id

                WHERE company.company_username_id = '{0}';
                """.format(session['user_id'])

                COMPANY_LIST = MyDBSQL.DB_SELECT(query)

            elif session['user_role'] == 'R0001':
                query = """SELECT company.company_id, company.company_name, company.company_username_id as company_username_id,
                branch.branch_id, branch.branch_name
                FROM company
                JOIN branch ON company.company_id = branch.branch_company_id
                """

                COMPANY_LIST = MyDBSQL.DB_SELECT(query)

            elif session['user_role'] == 'R0002':
                COMPANY_LIST = MyDBSQL.DB_SELECT("SELECT * FROM company WHERE company_user_salse_provider='{0}'".format(session['user_id']))

                company_ids = list()
                for i in COMPANY_LIST:
                    company_ids.append(i['company_id'])

                ids_string = ', '.join(["'{}'".format(ids) for ids in company_ids])

                if ids_string != '':
                    query = """
                        SELECT company.company_id,
                               company.company_name,
                               company.company_username_id as company_username_id,
                               branch.branch_id,
                               branch.branch_name
                        FROM company
                        JOIN branch ON company.company_id = branch.branch_company_id
                        WHERE company.company_id IN ({0})
                    """.format(ids_string)
                    COMPANY_LIST = MyDBSQL.DB_SELECT(query)
                else:
                    COMPANY_LIST = []

            ALL_BRAND_CAR = MyDBSQL.GET_ALL_BRAND_CAR()
            BRAND_TIRE_list = MyDBSQL.GET_ALL_BRAND_TIRE()

            CAR_DATA = MyDBSQL.GET_CAR_BY_ID(car_id)[0]

            return render_template('car_detail.html',page_num=4, COMPANY_LIST=COMPANY_LIST,
                                   ALL_BRAND_CAR=ALL_BRAND_CAR, BRAND_TIRE_list=BRAND_TIRE_list,
                                   CAR_DATA=CAR_DATA)

        else:

            file_m = request.files
            car_id = request.form['car_id']
            car_company = request.form['car_company']
            car_brand = request.form['car_brand']
            car_registration_number = request.form['car_registration_number']
            car_number = request.form['car_number']
            car_driver = request.form['car_driver']
            car_phone = request.form['car_phone']
            car_type = request.form['car_type']
            car_mile = request.form['car_mile']
            car_registration_date = request.form['car_registration_date']

            CAR_DATA = MyDBSQL.GET_CAR_BY_ID(car_id)[0]

            #### CREATE CAR IMAGE 1 ####
            try:
                os.mkdir("static/images/car/" + car_id)
            except FileExistsError:
                pass

            if file_m['car_pic_profile1'].filename != '':
                car_pic_profile1 = file_m['car_pic_profile1'].filename
                file_m['car_pic_profile1'].save('static/images/car/' + car_id + '/' + car_pic_profile1)
            else:
                car_pic_profile1 = CAR_DATA['car_pic_profile1']

            #### CREATE CAR IMAGE 2 ####

            if file_m['car_pic_profile2'].filename != '':
                car_pic_profile2 = file_m['car_pic_profile2'].filename
                file_m['car_pic_profile2'].save('static/images/car/' + car_id + '/' + car_pic_profile2)
            else:
                car_pic_profile2 = CAR_DATA['car_pic_profile2']

            #### CREATE CAR IMAGE 3 ####

            if file_m['car_pic_profile3'].filename != '':
                car_pic_profile3 = file_m['car_pic_profile3'].filename
                file_m['car_pic_profile3'].save('static/images/car/' + car_id + '/' + car_pic_profile3)
            else:
                car_pic_profile3 = CAR_DATA['car_pic_profile3']


            MyDBSQL.UPDATE_CAR(car_id, car_company, car_brand, car_registration_number, car_number,
            car_driver, car_phone, car_type, car_mile, car_registration_date, car_pic_profile1,
            car_pic_profile2, car_pic_profile3)


            return redirect('/car_detail?car_id=' + car_id)

    else:
        return redirect('/login')
