import base64
import datetime
import hashlib
import hmac
import json
import logging
import os
import secrets
import uuid
import urllib.error
import urllib.parse
import urllib.request

from flask import Blueprint, g, jsonify, request
from werkzeug.utils import secure_filename

from DBSQL import DBSQL
from api_auth import require_jwt
from role_policy import allowed_company_ids, require_roles

maintenance_app = Blueprint('maintenance_app', __name__)
db = DBSQL()
logger = logging.getLogger(__name__)
ALLOWED_EXTENSIONS = {"pdf", "jpg", "jpeg", "png", "webp", "doc", "docx"}
DOCUMENT_ATTACHMENT_MAX_BYTES = 10 * 1024 * 1024

# ประเภทการซ่อม (authoritative list — frontend ดึงจาก API endpoint เพื่อไม่ให้หลุด sync)
REPAIR_TYPES = ["เปลี่ยนน้ำมันเครื่อง", "ซ่อมช่วงล่าง", "เปลี่ยนยาง", "ซ่อมแอร์", "อื่นๆ"]
DOCUMENT_LABELS = {'tax': 'ภาษี', 'act': 'พ.ร.บ.', 'insurance': 'ประกัน'}
DOCUMENT_COLUMNS = {
    'tax': 'car_tax_expiry',
    'act': 'car_act_expiry',
    'insurance': 'car_insurance_expiry',
}
TWILIO_ENV_KEYS = ('TWILIO_ACCOUNT_SID', 'TWILIO_AUTH_TOKEN', 'TWILIO_SERVICE_SID')


def _document_attachment_json(row):
    if not row:
        return None
    uploaded_at = row.get('uploaded_at')
    return {
        'url': row.get('attachment_path') or '',
        'original_name': row.get('original_name') or '',
        'mime_type': row.get('mime_type') or '',
        'file_size': int(row.get('file_size') or 0),
        'uploaded_at': uploaded_at.strftime('%Y-%m-%d %H:%M:%S') if uploaded_at else None,
    }


def _uploaded_file_size(file_obj):
    """Return upload size without consuming the stream used by FileStorage.save()."""
    try:
        stream = file_obj.stream
        current = stream.tell()
        stream.seek(0, os.SEEK_END)
        size = stream.tell()
        stream.seek(current)
        return size
    except Exception:
        return int(file_obj.content_length or 0)


def _store_document_attachment(file_obj, car_id, document_type):
    original_name = (file_obj.filename or '').replace('\\', '/').rsplit('/', 1)[-1].strip()
    ext = original_name.rsplit('.', 1)[-1].lower() if '.' in original_name else ''
    if not original_name or ext not in ALLOWED_EXTENSIONS:
        raise ValueError('Unsupported attachment type')

    file_size = _uploaded_file_size(file_obj)
    if file_size > DOCUMENT_ATTACHMENT_MAX_BYTES:
        raise ValueError('Attachment exceeds 10 MB')

    safe_car_id = secure_filename(car_id)
    if not safe_car_id:
        raise ValueError('Invalid car id')

    directory = os.path.join('static', 'uploads', 'vehicle-documents', safe_car_id, document_type)
    os.makedirs(directory, exist_ok=True)
    stored_name = '{0}.{1}'.format(uuid.uuid4().hex, ext)
    disk_path = os.path.join(directory, stored_name)
    file_obj.save(disk_path)

    return {
        'attachment_path': '/static/uploads/vehicle-documents/{0}/{1}/{2}'.format(
            safe_car_id, document_type, stored_name
        ),
        'original_name': original_name[:255],
        'mime_type': (file_obj.mimetype or '')[:100],
        'file_size': file_size,
        'disk_path': disk_path,
    }


def _save_car_document(car_id, document_type, expiry_date, user_id, attachment=None):
    """Update the expiry and optional current attachment in one DB transaction."""
    column = DOCUMENT_COLUMNS[document_type]
    conn = db.connect(db.default_db)
    cur = conn.cursor()
    try:
        cur.execute(
            'UPDATE car SET {0}=%s WHERE car_id=%s'.format(column),
            (expiry_date, car_id),
        )
        if attachment:
            cur.execute(
                """
                INSERT INTO vehicle_car_document_attachment
                  (car_id, document_type, attachment_path, original_name,
                   mime_type, file_size, uploaded_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                  attachment_path=VALUES(attachment_path),
                  original_name=VALUES(original_name),
                  mime_type=VALUES(mime_type),
                  file_size=VALUES(file_size),
                  uploaded_by=VALUES(uploaded_by),
                  uploaded_at=CURRENT_TIMESTAMP
                """,
                (
                    car_id,
                    document_type,
                    attachment['attachment_path'],
                    attachment['original_name'],
                    attachment['mime_type'],
                    attachment['file_size'],
                    user_id,
                ),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def _valid_repair_link(token):
    """คืน row ของ repair_link ถ้า token ใช้ได้ (ไม่ถูกเพิกถอน/ยังไม่หมดอายุ) ไม่งั้นคืน None"""
    if not token:
        return None
    row = db.DB_SELECT_ONE("SELECT link_id, car_id, expires_at, revoked FROM repair_link WHERE token=%s", (token,))
    if not row or row.get('revoked'):
        return None
    expires_at = row.get('expires_at')
    if expires_at and expires_at < datetime.datetime.now():
        return None
    return row


def _normalize_phone(phone):
    """แปลงเบอร์ไทยเป็น E.164 (Twilio ต้องการ +66...)"""
    phone = (phone or '').strip().replace('-', '').replace(' ', '')
    if not phone:
        return None
    if phone.startswith('+'):
        return phone
    if phone.startswith('0'):
        return '+66' + phone[1:]
    if phone.startswith('66'):
        return '+' + phone
    return phone


def _masked_phone(phone):
    """ปกปิดเบอร์โทรใน log แต่เก็บส่วนท้ายไว้สำหรับตรวจสอบปลายทาง."""
    phone = (phone or '').strip()
    if len(phone) <= 4:
        return '*' * len(phone)
    return '{0}***{1}'.format(phone[:3], phone[-4:])


def _valid_twilio_signature(callback_url):
    """ตรวจว่า delivery callback ถูกลงลายเซ็นด้วย Twilio Auth Token จริง."""
    auth_token = os.getenv('TWILIO_AUTH_TOKEN', '').strip()
    signature = request.headers.get('X-Twilio-Signature', '').strip()
    if not auth_token or not callback_url or not signature:
        return False

    signed_value = callback_url
    for key in sorted(request.form.keys()):
        for value in sorted(request.form.getlist(key)):
            signed_value += key + value
    expected = base64.b64encode(
        hmac.new(auth_token.encode('utf-8'), signed_value.encode('utf-8'), hashlib.sha1).digest()
    ).decode('ascii')
    return hmac.compare_digest(expected, signature)


def _twilio_missing_settings():
    """Return config key names only; never expose credential values to the client."""
    missing = [key for key in TWILIO_ENV_KEYS if not os.getenv(key, '').strip()]
    service_sid = os.getenv('TWILIO_SERVICE_SID', '').strip()
    if service_sid and not service_sid.startswith('MG'):
        missing.append('TWILIO_SERVICE_SID (must start with MG)')
    return missing


def _reminder_log_table_ready():
    try:
        row = db.DB_SELECT_ONE(
            """SELECT 1 AS ready
               FROM information_schema.TABLES
               WHERE TABLE_SCHEMA=%s
                 AND TABLE_NAME='vehicle_car_document_reminder_log'
               LIMIT 1""",
            (db.default_db,),
        )
        return bool(row)
    except Exception:
        return False


def _reminder_already_sent(car_id, document_type, target, day):
    """กันส่งซ้ำ 1 ครั้ง/วัน/เอกสาร/ปลายทาง (target = เบอร์ SMS หรือ 'line:<group>')"""
    return bool(db.DB_SELECT(
        '''SELECT reminder_id FROM vehicle_car_document_reminder_log
           WHERE car_id=%s AND document_type=%s AND line_target=%s AND reminder_date=%s''',
        (car_id, document_type, target, day),
    ))


def _log_reminder(car_id, document_type, target, day):
    db.DB_EXCECUTER(
        '''INSERT INTO vehicle_car_document_reminder_log
             (car_id, document_type, line_target, reminder_date)
           VALUES (%s, %s, %s, %s)''',
        (car_id, document_type, target, day),
    )


def _save_document_expiry(car_id, document_type, expiry_date):
    """บันทึกวันหมดอายุลงใน car โดยเลือกชื่อคอลัมน์จาก allowlist เท่านั้น."""
    column = DOCUMENT_COLUMNS[document_type]
    db.DB_EXCECUTER(
        'UPDATE car SET {0}=%s WHERE car_id=%s'.format(column),
        (expiry_date, car_id),
    )


def _allowed_company_ids(role, user_id):
    return allowed_company_ids(db, role, user_id)


def _car_for_user(car_id, role, user_id):
    rows = db.DB_SELECT("SELECT car_id, car_company, car_registration_number FROM car WHERE car_id=%s AND car_status != 'Inactive'", (car_id,))
    if not rows:
        return None
    car = rows[0]
    allowed = _allowed_company_ids(role, user_id)
    company_id = (car.get('car_company') or '').split(' - ')[0].strip()
    return car if allowed is None or company_id in allowed else None


def _send_line(target, text):
    token = os.getenv('LINE_OA_CHANNEL_ACCESS_TOKEN', '').strip()
    if not token or not target:
        return False, 'Missing LINE_OA_CHANNEL_ACCESS_TOKEN or recipient'
    payload = json.dumps({'to': target, 'messages': [{'type': 'text', 'text': text}]}, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request('https://api.line.me/v2/bot/message/push', data=payload, method='POST')
    req.add_header('Authorization', 'Bearer {0}'.format(token))
    req.add_header('Content-Type', 'application/json')
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            return 200 <= getattr(response, 'status', 200) < 300, 'ok'
    except Exception as exc:
        return False, str(exc)


def _send_line_admin(text):
    """แจ้งเตือนฝั่ง admin — ส่งเข้า LINE group เดียว (env LINE_ADMIN_GROUP_ID)"""
    group = os.getenv('LINE_ADMIN_GROUP_ID', '').strip()
    if not group:
        return False, 'Missing LINE_ADMIN_GROUP_ID'
    return _send_line(group, text)


def _send_sms(to_phone, text):
    """แจ้งเตือนลูกค้าผ่าน Twilio Messaging Service (REST API + basic auth)."""
    sid = os.getenv('TWILIO_ACCOUNT_SID', '').strip()
    token = os.getenv('TWILIO_AUTH_TOKEN', '').strip()
    service_sid = os.getenv('TWILIO_SERVICE_SID', '').strip()
    status_callback_url = os.getenv('TWILIO_STATUS_CALLBACK_URL', '').strip()
    masked_phone = _masked_phone(to_phone)
    if not sid or not token or not service_sid or not to_phone:
        error = 'Missing Twilio config or recipient'
        logger.error('Twilio SMS not sent: recipient=%s reason=%s', masked_phone, error)
        return False, error
    if not service_sid.startswith('MG'):
        error = 'Invalid TWILIO_SERVICE_SID'
        logger.error('Twilio SMS not sent: recipient=%s reason=%s', masked_phone, error)
        return False, error
    url = 'https://api.twilio.com/2010-04-01/Accounts/{0}/Messages.json'.format(sid)
    message_data = {
        'To': to_phone,
        'MessagingServiceSid': service_sid,
        'Body': text,
    }
    if status_callback_url:
        message_data['StatusCallback'] = status_callback_url
    else:
        logger.warning(
            'Twilio delivery tracking is disabled: recipient=%s missing=TWILIO_STATUS_CALLBACK_URL',
            masked_phone,
        )
    data = urllib.parse.urlencode(message_data).encode('utf-8')
    req = urllib.request.Request(url, data=data, method='POST')
    req.add_header('Authorization', 'Basic ' + base64.b64encode('{0}:{1}'.format(sid, token).encode()).decode())
    req.add_header('Content-Type', 'application/x-www-form-urlencoded')
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            status = getattr(response, 'status', 200)
            if 200 <= status < 300:
                response_data = {}
                try:
                    response_data = json.loads(response.read().decode('utf-8', errors='replace'))
                except (ValueError, OSError):
                    pass
                message_sid = response_data.get('sid') or '-'
                message_status = response_data.get('status') or 'accepted'
                error_code = response_data.get('error_code')
                error_message = response_data.get('error_message')
                if message_status in ('failed', 'undelivered') or error_code:
                    error = 'Twilio status {0}, code {1}: {2}'.format(
                        message_status,
                        error_code if error_code is not None else '-',
                        error_message or 'Unknown delivery error',
                    )
                    logger.error(
                        'Twilio SMS failed: message_sid=%s recipient=%s reason=%s',
                        message_sid,
                        masked_phone,
                        error,
                    )
                    return False, error
                logger.info(
                    'Twilio SMS accepted: message_sid=%s recipient=%s status=%s',
                    message_sid,
                    masked_phone,
                    message_status,
                )
                return True, 'Twilio {0}, message_sid={1}'.format(message_status, message_sid)
            error = 'Twilio HTTP {0}'.format(status)
            logger.error('Twilio SMS failed: recipient=%s reason=%s', masked_phone, error)
            return False, error
    except urllib.error.HTTPError as exc:
        twilio_code = None
        twilio_message = str(exc.reason or exc)
        try:
            response_data = json.loads(exc.read().decode('utf-8', errors='replace'))
            twilio_code = response_data.get('code')
            twilio_message = response_data.get('message') or twilio_message
        except (ValueError, OSError):
            pass
        error = 'Twilio HTTP {0}, code {1}: {2}'.format(
            exc.code,
            twilio_code if twilio_code is not None else '-',
            twilio_message,
        )
        logger.error('Twilio SMS failed: recipient=%s reason=%s', masked_phone, error)
        return False, error
    except urllib.error.URLError as exc:
        error = 'Twilio connection error: {0}'.format(exc.reason)
        logger.error('Twilio SMS failed: recipient=%s reason=%s', masked_phone, error)
        return False, error
    except Exception as exc:
        logger.exception('Unexpected Twilio SMS error: recipient=%s', masked_phone)
        return False, str(exc)


@maintenance_app.route('/api/vehicle-maintenance/reminders/twilio-status', methods=['POST'])
def twilio_delivery_status():
    """รับสถานะ asynchronous จาก Twilio และ log เมื่อ SMS ส่งไม่สำเร็จจริง."""
    callback_url = os.getenv('TWILIO_STATUS_CALLBACK_URL', '').strip()
    if not _valid_twilio_signature(callback_url):
        logger.warning('Rejected Twilio delivery callback: invalid signature')
        return jsonify(message='Invalid Twilio signature'), 403

    message_sid = (request.form.get('MessageSid') or '-').strip()
    message_status = (request.form.get('MessageStatus') or 'unknown').strip().lower()
    error_code = (request.form.get('ErrorCode') or '').strip() or '-'
    error_message = (request.form.get('ChannelStatusMessage') or '').strip() or '-'
    recipient = _masked_phone(request.form.get('To'))

    if message_status in ('failed', 'undelivered'):
        logger.error(
            'Twilio SMS delivery failed: message_sid=%s recipient=%s status=%s error_code=%s error=%s',
            message_sid,
            recipient,
            message_status,
            error_code,
            error_message,
        )
    else:
        logger.info(
            'Twilio SMS delivery update: message_sid=%s recipient=%s status=%s',
            message_sid,
            recipient,
            message_status,
        )
    return '', 204


@maintenance_app.route('/api/vehicle-maintenance/options', methods=['GET'])
@require_jwt
@require_roles('R0001', 'R0002', 'R0003')
def maintenance_options():
    role, user_id = g.jwt.get('user_role'), g.jwt.get('user_id')
    allowed = _allowed_company_ids(role, user_id)
    where = ["c.car_status != 'Inactive'"]
    params = []
    if allowed is not None:
        if not allowed:
            return jsonify(cars=[])
        where.append("(" + " OR ".join(["c.car_company LIKE %s"] * len(allowed)) + ")")
        params.extend("{0} - %".format(cid) for cid in allowed)
    rows = db.DB_SELECT("""
        SELECT c.car_id, c.car_registration_number, c.car_company, COALESCE(comp.company_name, '') AS company_name
        FROM car c LEFT JOIN company comp ON comp.company_id = TRIM(SUBSTRING_INDEX(REPLACE(c.car_company, ' - ', '-'), '-', 1))
        WHERE {where} ORDER BY comp.company_name, c.car_registration_number
    """.format(where=" AND ".join(where)), tuple(params))
    return jsonify(cars=[{"id": row['car_id'], "label": "{0} · {1}".format(row.get('company_name') or row.get('car_company'), row.get('car_registration_number', ''))} for row in rows])


@maintenance_app.route('/api/vehicle-maintenance', methods=['GET'])
@require_jwt
@require_roles('R0001', 'R0002', 'R0003')
def maintenance_list():
    role, user_id = g.jwt.get('user_role'), g.jwt.get('user_id')
    allowed = _allowed_company_ids(role, user_id)
    where = ["c.car_status != 'Inactive'"]
    params = []
    if allowed is not None:
        if not allowed:
            return jsonify(items=[], summary={
                'total_cars': 0,
                'tax_due_soon': 0,
                'tax_missing': 0,
                'act_due_soon': 0,
                'act_missing': 0,
                'insurance_due_soon': 0,
                'insurance_missing': 0,
                'cars_missing_any': 0,
            })
        where.append("(" + " OR ".join(["c.car_company LIKE %s"] * len(allowed)) + ")")
        params.extend("{0} - %".format(cid) for cid in allowed)

    scope_where = list(where)
    scope_params = list(params)
    summary_rows = db.DB_SELECT("""
        SELECT COUNT(*) AS total_cars,
          COALESCE(SUM(CASE WHEN c.car_tax_expiry BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL 60 DAY) THEN 1 ELSE 0 END), 0) AS tax_due_soon,
          COALESCE(SUM(CASE WHEN c.car_tax_expiry IS NULL THEN 1 ELSE 0 END), 0) AS tax_missing,
          COALESCE(SUM(CASE WHEN c.car_act_expiry BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL 60 DAY) THEN 1 ELSE 0 END), 0) AS act_due_soon,
          COALESCE(SUM(CASE WHEN c.car_act_expiry IS NULL THEN 1 ELSE 0 END), 0) AS act_missing,
          COALESCE(SUM(CASE WHEN c.car_insurance_expiry BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL 60 DAY) THEN 1 ELSE 0 END), 0) AS insurance_due_soon,
          COALESCE(SUM(CASE WHEN c.car_insurance_expiry IS NULL THEN 1 ELSE 0 END), 0) AS insurance_missing,
          COALESCE(SUM(CASE WHEN c.car_tax_expiry IS NULL OR c.car_act_expiry IS NULL OR c.car_insurance_expiry IS NULL THEN 1 ELSE 0 END), 0) AS cars_missing_any
        FROM car c
        WHERE {where}
    """.format(where=" AND ".join(scope_where)), tuple(scope_params))
    summary_row = summary_rows[0] if summary_rows else {}
    summary = {
        'total_cars': int(summary_row.get('total_cars') or 0),
        'tax_due_soon': int(summary_row.get('tax_due_soon') or 0),
        'tax_missing': int(summary_row.get('tax_missing') or 0),
        'act_due_soon': int(summary_row.get('act_due_soon') or 0),
        'act_missing': int(summary_row.get('act_missing') or 0),
        'insurance_due_soon': int(summary_row.get('insurance_due_soon') or 0),
        'insurance_missing': int(summary_row.get('insurance_missing') or 0),
        'cars_missing_any': int(summary_row.get('cars_missing_any') or 0),
    }

    search = (request.args.get('search') or '').strip()
    if search:
        like = "%{0}%".format(search)
        where.append("""(
            c.car_registration_number LIKE %s
            OR c.car_id LIKE %s
            OR c.car_number LIKE %s
            OR c.car_company LIKE %s
            OR COALESCE(comp.company_name, '') LIKE %s
            OR COALESCE(br.branch_name, '') LIKE %s
        )""")
        params.extend([like] * 6)

    rows = db.DB_SELECT("""
        SELECT c.car_id, c.car_registration_number, COALESCE(comp.company_name, c.car_company) AS company,
          MAX(r.created_at) AS last_repair_at,
          MAX(c.car_tax_expiry) AS tax_expiry,
          MAX(c.car_act_expiry) AS act_expiry,
          MAX(c.car_insurance_expiry) AS insurance_expiry
        FROM car c
        LEFT JOIN company comp ON comp.company_id = TRIM(SUBSTRING_INDEX(REPLACE(c.car_company, ' - ', '-'), '-', 1))
        LEFT JOIN branch br ON br.branch_id = TRIM(SUBSTRING_INDEX(REPLACE(c.car_company, ' - ', '-'), '-', -1))
        LEFT JOIN vehicle_repair r ON r.car_id=c.car_id
        WHERE {where}
        GROUP BY c.car_id, c.car_registration_number, company
        ORDER BY company, c.car_registration_number
    """.format(where=" AND ".join(where)), tuple(params))
    # Flask's jsonify renders datetime/date เป็นรูปแบบ RFC (เช่น "Sat, 01 Feb 2025 00:00:00 GMT")
    # แต่ frontend คาดหวัง ISO "YYYY-MM-DD" (dueStyle ใช้ new Date(`${value}T00:00:00`) และ slice(0,10))
    # จึง normalize เป็นสตริง ISO ฝั่ง Python เพื่อเลี่ยงปัญหา % escaping ของ DATE_FORMAT ใน parameterized query
    for row in rows:
        repaired = row.get('last_repair_at')
        row['last_repair_at'] = repaired.strftime('%Y-%m-%d %H:%M:%S') if repaired else None
        for key in ('tax_expiry', 'act_expiry', 'insurance_expiry'):
            value = row.get(key)
            row[key] = value.strftime('%Y-%m-%d') if value else None
    return jsonify(items=rows, summary=summary)


@maintenance_app.route('/api/vehicle-maintenance/repairs', methods=['POST'])
@require_jwt
@require_roles('R0001', 'R0002', 'R0003')
def create_repair():
    role, user_id = g.jwt.get('user_role'), g.jwt.get('user_id')
    car_id = (request.form.get('car_id') or '').strip()
    description = (request.form.get('description') or '').strip()
    mileage = (request.form.get('mileage') or '').strip()
    repair_type = (request.form.get('repair_type') or '').strip() or None
    if not car_id or not description:
        return jsonify(message='Missing car_id or description'), 400
    if not _car_for_user(car_id, role, user_id):
        return jsonify(message='Forbidden'), 403
    attachment_path = ''
    file_obj = request.files.get('attachment')
    if file_obj and file_obj.filename:
        filename = secure_filename(file_obj.filename)
        ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
        if ext not in ALLOWED_EXTENSIONS:
            return jsonify(message='Unsupported attachment type'), 400
        directory = os.path.join('static', 'uploads', 'vehicle-repairs', car_id)
        os.makedirs(directory, exist_ok=True)
        stored = '{0}_{1}'.format(uuid.uuid4().hex, filename)
        file_obj.save(os.path.join(directory, stored))
        attachment_path = '/static/uploads/vehicle-repairs/{0}/{1}'.format(car_id, stored)
    db.DB_EXCECUTER("INSERT INTO vehicle_repair (car_id, mileage, description, repair_type, status, attachment_path, created_by) VALUES (%s, %s, %s, %s, 'approved', %s, %s)", (car_id, mileage or None, description, repair_type, attachment_path or None, user_id))
    return jsonify(status='Success'), 201


@maintenance_app.route('/api/vehicle-maintenance/documents', methods=['POST'])
@require_jwt
@require_roles('R0001', 'R0002', 'R0003')
def save_document():
    role, user_id = g.jwt.get('user_role'), g.jwt.get('user_id')
    data = request.get_json(silent=True) or {}
    car_id, document_type, expiry_date = (data.get('car_id') or '').strip(), (data.get('document_type') or '').strip(), (data.get('expiry_date') or '').strip()
    if document_type not in ('tax', 'act', 'insurance') or not car_id or not expiry_date:
        return jsonify(message='Missing or invalid document data'), 400
    try:
        datetime.datetime.strptime(expiry_date, '%Y-%m-%d')
    except ValueError:
        return jsonify(message='Invalid expiry_date'), 400
    if not _car_for_user(car_id, role, user_id):
        return jsonify(message='Forbidden'), 403
    _save_document_expiry(car_id, document_type, expiry_date)
    return jsonify(status='Success')


@maintenance_app.route('/api/cars/<car_id>/documents', methods=['GET'])
@require_jwt
@require_roles('R0001', 'R0002', 'R0003')
def car_documents(car_id):
    role, user_id = g.jwt.get('user_role'), g.jwt.get('user_id')
    car_id = (car_id or '').strip()
    if not _car_for_user(car_id, role, user_id):
        return jsonify(message='Forbidden'), 403
    row = db.DB_SELECT_ONE("""
        SELECT car_tax_expiry, car_act_expiry, car_insurance_expiry
        FROM car WHERE car_id=%s
    """, (car_id,)) or {}
    documents = {}
    for document_type, column in DOCUMENT_COLUMNS.items():
        value = row.get(column)
        documents[document_type] = value.strftime('%Y-%m-%d') if value else None
    attachment_rows = db.DB_SELECT("""
        SELECT document_type, attachment_path, original_name, mime_type,
               file_size, uploaded_at
        FROM vehicle_car_document_attachment
        WHERE car_id=%s
    """, (car_id,))
    attachment_by_type = {
        item.get('document_type'): _document_attachment_json(item)
        for item in attachment_rows
    }
    attachments = {
        document_type: attachment_by_type.get(document_type)
        for document_type in DOCUMENT_COLUMNS
    }
    return jsonify(documents=documents, attachments=attachments)


@maintenance_app.route('/api/cars/<car_id>/documents', methods=['POST'])
@require_jwt
@require_roles('R0001', 'R0002', 'R0003')
def save_car_document(car_id):
    role, user_id = g.jwt.get('user_role'), g.jwt.get('user_id')
    car_id = (car_id or '').strip()
    if request.content_type and request.content_type.startswith('multipart/form-data'):
        data = request.form
    else:
        data = request.get_json(silent=True) or {}
    document_type, expiry_date = (data.get('document_type') or '').strip(), (data.get('expiry_date') or '').strip()
    if document_type not in ('tax', 'act', 'insurance') or not car_id or not expiry_date:
        return jsonify(message='Missing or invalid document data'), 400
    try:
        datetime.datetime.strptime(expiry_date, '%Y-%m-%d')
    except ValueError:
        return jsonify(message='Invalid expiry_date'), 400
    if not _car_for_user(car_id, role, user_id):
        return jsonify(message='Forbidden'), 403

    attachment = None
    file_obj = request.files.get('attachment')
    if file_obj and file_obj.filename:
        try:
            attachment = _store_document_attachment(file_obj, car_id, document_type)
        except ValueError as exc:
            return jsonify(message=str(exc)), 400

    try:
        _save_car_document(car_id, document_type, expiry_date, user_id, attachment)
    except Exception:
        if attachment and attachment.get('disk_path'):
            try:
                os.remove(attachment['disk_path'])
            except OSError:
                pass
        raise

    saved_attachment = db.DB_SELECT_ONE("""
        SELECT attachment_path, original_name, mime_type, file_size, uploaded_at
        FROM vehicle_car_document_attachment
        WHERE car_id=%s AND document_type=%s
    """, (car_id, document_type))
    return jsonify(
        status='Success',
        document_type=document_type,
        expiry_date=expiry_date,
        attachment=_document_attachment_json(saved_attachment),
    )


@maintenance_app.route('/api/vehicle-maintenance/reminders/status', methods=['GET'])
@require_jwt
@require_roles('R0001')
def expiry_reminder_status():
    """Report local Twilio/schema readiness without making a billable Twilio request."""
    missing_settings = _twilio_missing_settings()
    reminder_log_ready = _reminder_log_table_ready()
    return jsonify(
        ready=not missing_settings and reminder_log_ready,
        configured=not missing_settings,
        reminder_log_ready=reminder_log_ready,
        missing_settings=missing_settings,
    )


@maintenance_app.route('/api/vehicle-maintenance/reminders/send', methods=['POST'])
@require_jwt
@require_roles('R0001')
def send_expiry_reminders():
    if g.jwt.get('user_role') != 'R0001':
        return jsonify(message='Forbidden'), 403
    data = request.get_json(silent=True) or {}
    raw_car_ids = data.get('car_ids')
    raw_document_types = data.get('document_types')
    manual_mode = raw_car_ids is not None

    car_ids = []
    document_types = list(DOCUMENT_COLUMNS)
    if manual_mode:
        if not isinstance(raw_car_ids, list):
            return jsonify(message='car_ids must be an array'), 400
        for value in raw_car_ids:
            if not isinstance(value, str):
                return jsonify(message='Invalid car_id'), 400
            car_id = value.strip()
            if not car_id or len(car_id) > 64:
                return jsonify(message='Invalid car_id'), 400
            if car_id not in car_ids:
                car_ids.append(car_id)
        if not car_ids:
            return jsonify(message='Select at least one car'), 400
        if len(car_ids) > 100:
            return jsonify(message='A maximum of 100 cars can be sent at once'), 400
        if raw_document_types is not None:
            if not isinstance(raw_document_types, list):
                return jsonify(message='document_types must be an array'), 400
            document_types = []
            for value in raw_document_types:
                if not isinstance(value, str):
                    return jsonify(message='Invalid document_type'), 400
                document_type = value.strip()
                if document_type not in DOCUMENT_COLUMNS:
                    return jsonify(message='Invalid document_type'), 400
                if document_type not in document_types:
                    document_types.append(document_type)
            if not document_types:
                return jsonify(message='Select at least one document type'), 400
        missing_settings = _twilio_missing_settings()
        if missing_settings:
            return jsonify(
                message='Twilio is not configured',
                missing_settings=missing_settings,
            ), 503
        if not _reminder_log_table_ready():
            return jsonify(message='Reminder log table is not ready'), 503
    elif raw_document_types is not None:
        return jsonify(message='document_types is supported only in manual mode'), 400

    try:
        days = int(data.get('days', 30))
    except (TypeError, ValueError):
        return jsonify(message='Invalid days'), 400
    days = max(0, min(days, 365))
    today, due_date = datetime.date.today(), datetime.date.today() + datetime.timedelta(days=days)
    selected_filters = []
    query_params = [today, due_date]
    if manual_mode:
        selected_filters.append('AND c.car_id IN ({0})'.format(','.join(['%s'] * len(car_ids))))
        query_params.extend(car_ids)
        selected_filters.append('AND d.document_type IN ({0})'.format(','.join(['%s'] * len(document_types))))
        query_params.extend(document_types)
    selected_filter = '\n          '.join(selected_filters)
    documents = db.DB_SELECT("""
        SELECT c.car_id, d.document_type, d.expiry_date, c.car_registration_number,
          TRIM(SUBSTRING_INDEX(REPLACE(c.car_company, ' - ', '-'), '-', 1)) AS company_id,
          COALESCE(comp.company_name, c.car_company) AS company_name,
          comp.company_phone_number
        FROM (
          SELECT car_id, 'tax' AS document_type, car_tax_expiry AS expiry_date FROM car
          UNION ALL
          SELECT car_id, 'act', car_act_expiry FROM car
          UNION ALL
          SELECT car_id, 'insurance', car_insurance_expiry FROM car
        ) d JOIN car c ON c.car_id=d.car_id
        LEFT JOIN company comp
          ON comp.company_id=TRIM(SUBSTRING_INDEX(REPLACE(c.car_company, ' - ', '-'), '-', 1))
        WHERE d.expiry_date BETWEEN %s AND %s
          AND c.car_status != 'Inactive'
          {selected_filter}
    """.format(selected_filter=selected_filter), tuple(query_params))
    admin_group = os.getenv('LINE_ADMIN_GROUP_ID', '').strip()
    sent = failed = skipped = missing_recipient = 0
    for doc in documents:
        message = 'แจ้งเตือน Dreamaker: {0} รถทะเบียน {1} ของ {2} จะหมดอายุวันที่ {3}'.format(DOCUMENT_LABELS[doc['document_type']], doc['car_registration_number'], doc['company_name'], doc['expiry_date'].strftime('%d/%m/%Y'))

        # ลูกค้า → Twilio SMS (เบอร์บริษัท)
        phone = _normalize_phone(doc.get('company_phone_number'))
        if phone:
            if _reminder_already_sent(doc['car_id'], doc['document_type'], phone, today):
                skipped += 1
            else:
                ok, _ = _send_sms(phone, message)
                if ok:
                    _log_reminder(doc['car_id'], doc['document_type'], phone, today)
                    sent += 1
                else:
                    failed += 1
        else:
            missing_recipient += 1

        # Manual mode is explicitly Twilio-only. Batch mode retains the existing LINE copy.
        if not manual_mode and admin_group:
            admin_target = 'line:{0}'.format(admin_group)
            if _reminder_already_sent(doc['car_id'], doc['document_type'], admin_target, today):
                skipped += 1
            else:
                ok, _ = _send_line_admin(message)
                if ok:
                    _log_reminder(doc['car_id'], doc['document_type'], admin_target, today)
                    sent += 1
                else:
                    failed += 1
    return jsonify(
        status='Success',
        mode='manual' if manual_mode else 'batch',
        channel='twilio' if manual_mode else 'twilio_line',
        selected_cars=len(car_ids) if manual_mode else None,
        selected_document_types=document_types if manual_mode else None,
        matched_cars=len(set(doc['car_id'] for doc in documents)),
        due_documents=len(documents),
        sent=sent,
        failed=failed,
        skipped=skipped,
        missing_recipient=missing_recipient,
    )


# ============================================================
# คนขับแจ้งซ่อมผ่านลิงก์ (ไม่ต้อง login)
# ============================================================

@maintenance_app.route('/api/vehicle-maintenance/repair-links', methods=['POST'])
@require_jwt
@require_roles('R0001', 'R0002', 'R0003')
def create_repair_link():
    """ผู้ดูแลสร้างลิงก์แจ้งซ่อมสำหรับรถ 1 คัน → คืน token ให้ frontend ประกอบเป็น URL"""
    role, user_id = g.jwt.get('user_role'), g.jwt.get('user_id')
    data = request.get_json(silent=True) or {}
    car_id = (data.get('car_id') or '').strip()
    if not car_id:
        return jsonify(message='Missing car_id'), 400
    if not _car_for_user(car_id, role, user_id):
        return jsonify(message='Forbidden'), 403
    try:
        days = int(data.get('expires_in_days', 7))
    except (TypeError, ValueError):
        days = 7
    days = max(1, min(days, 365))
    expires_at = datetime.datetime.now() + datetime.timedelta(days=days)
    token = secrets.token_urlsafe(24)
    db.DB_EXCECUTER(
        "INSERT INTO repair_link (token, car_id, created_by, expires_at) VALUES (%s, %s, %s, %s)",
        (token, car_id, user_id, expires_at),
    )
    return jsonify(token=token, expires_at=expires_at.strftime('%Y-%m-%d %H:%M:%S')), 201


@maintenance_app.route('/api/public/repair/<token>', methods=['GET'])
def public_repair_info(token):
    """(public) ข้อมูลสำหรับหน้าฟอร์มคนขับ — ทะเบียน/บริษัท (prefill) + รายการซ่อมที่เลือกได้"""
    link = _valid_repair_link((token or '').strip())
    if not link:
        return jsonify(message='ลิงก์ไม่ถูกต้องหรือหมดอายุ'), 404
    car = db.DB_SELECT_ONE("""
        SELECT c.car_registration_number,
               COALESCE(comp.company_name, c.car_company) AS company
        FROM car c
        LEFT JOIN company comp ON comp.company_id = TRIM(SUBSTRING_INDEX(REPLACE(c.car_company, ' - ', '-'), '-', 1))
        WHERE c.car_id=%s
    """, (link['car_id'],))
    if not car:
        return jsonify(message='ไม่พบข้อมูลรถ'), 404
    return jsonify(
        registration=car['car_registration_number'],
        company=car['company'],
        repair_types=REPAIR_TYPES,
    )


@maintenance_app.route('/api/public/repair/<token>', methods=['POST'])
def public_repair_submit(token):
    """(public) คนขับส่งแจ้งซ่อม — ยึด car_id จาก token เท่านั้น (ไม่เชื่อค่าที่ client ส่ง) → status=pending"""
    link = _valid_repair_link((token or '').strip())
    if not link:
        return jsonify(message='ลิงก์ไม่ถูกต้องหรือหมดอายุ'), 404
    car_id = link['car_id']
    mileage = (request.form.get('mileage') or '').strip()
    estimated_cost_raw = (request.form.get('estimated_cost') or '').strip().replace(',', '')
    repair_type = (request.form.get('repair_type') or '').strip()
    description = (request.form.get('description') or '').strip()
    if repair_type not in REPAIR_TYPES:
        return jsonify(message='กรุณาเลือกรายการซ่อมให้ถูกต้อง'), 400
    if not description:
        return jsonify(message='กรุณากรอกรายละเอียดการซ่อม'), 400
    estimated_cost = None
    if estimated_cost_raw:
        try:
            estimated_cost = float(estimated_cost_raw)
            if estimated_cost < 0:
                raise ValueError()
        except (TypeError, ValueError):
            return jsonify(message='กรุณากรอกค่าซ่อมเป็นตัวเลขที่ไม่ติดลบ'), 400

    attachment_path = ''
    file_obj = request.files.get('attachment')
    if file_obj and file_obj.filename:
        filename = secure_filename(file_obj.filename)
        ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
        if ext not in ALLOWED_EXTENSIONS:
            return jsonify(message='ไฟล์แนบไม่รองรับ'), 400
        directory = os.path.join('static', 'uploads', 'vehicle-repairs', car_id)
        os.makedirs(directory, exist_ok=True)
        stored = '{0}_{1}'.format(uuid.uuid4().hex, filename)
        file_obj.save(os.path.join(directory, stored))
        attachment_path = '/static/uploads/vehicle-repairs/{0}/{1}'.format(car_id, stored)

    repair_id = db.DB_INSERT_GET_ID(
        """INSERT INTO vehicle_repair (car_id, mileage, description, repair_type, cost, status, attachment_path, created_by)
           VALUES (%s, %s, %s, %s, %s, 'pending', %s, %s)""",
        (car_id, mileage or None, description, repair_type, estimated_cost, attachment_path or None, 'link:{0}'.format(link['link_id'])),
    )

    # สร้างการแจ้งเตือนในระบบก่อน แล้วจึงแจ้ง LINE (ทั้งสองอย่างเป็น best-effort)
    try:
        car = db.DB_SELECT_ONE("SELECT car_registration_number, car_company FROM car WHERE car_id=%s", (car_id,))
        registration = car['car_registration_number'] if car else car_id
        company_id = (car.get('car_company') or '').split(' - ')[0].strip() if car else ''
        db.DB_EXCECUTER(
            "INSERT INTO vehicle_repair_notification (repair_id, company_id) VALUES (%s, %s)",
            (repair_id, company_id),
        )
        text = 'แจ้งซ่อมใหม่ Dreamaker: ทะเบียน {0} · {1} · {2}'.format(registration, repair_type, description[:100])
        _send_line_admin(text)
    except Exception:
        pass

    return jsonify(status='Success'), 201


@maintenance_app.route('/api/vehicle-maintenance/repair-notifications', methods=['GET'])
@require_jwt
@require_roles('R0001', 'R0002', 'R0003')
def list_repair_notifications():
    """การแจ้งเตือนแจ้งซ่อมของผู้ใช้คนปัจจุบัน โดยคงขอบเขตบริษัทตามสิทธิ์เดิม."""
    role, user_id = g.jwt.get('user_role'), g.jwt.get('user_id')
    allowed = _allowed_company_ids(role, user_id)
    where = ['1=1']
    params = [user_id]
    if allowed is not None:
        if not allowed:
            return jsonify(items=[], unread_count=0)
        where.append('(' + ' OR '.join(['n.company_id=%s'] * len(allowed)) + ')')
        params.extend(allowed)

    try:
        limit = min(max(int(request.args.get('limit', 8)), 1), 30)
    except (TypeError, ValueError):
        limit = 8

    unread_row = db.DB_SELECT_ONE("""
        SELECT COUNT(*) AS total
        FROM vehicle_repair_notification n
        LEFT JOIN vehicle_repair_notification_read nr
          ON nr.notification_id=n.notification_id AND nr.user_id=%s
        WHERE {where} AND nr.notification_id IS NULL
    """.format(where=' AND '.join(where)), tuple(params))

    rows = db.DB_SELECT("""
        SELECT n.notification_id, n.repair_id, n.created_at,
               c.car_registration_number AS registration,
               COALESCE(comp.company_name, c.car_company) AS company,
               r.repair_type, r.description,
               CASE WHEN nr.notification_id IS NULL THEN 1 ELSE 0 END AS unread
        FROM vehicle_repair_notification n
        JOIN vehicle_repair r ON r.repair_id=n.repair_id
        JOIN car c ON c.car_id=r.car_id
        LEFT JOIN company comp ON comp.company_id=n.company_id
        LEFT JOIN vehicle_repair_notification_read nr
          ON nr.notification_id=n.notification_id AND nr.user_id=%s
        WHERE {where}
        ORDER BY n.created_at DESC, n.notification_id DESC
        LIMIT {limit}
    """.format(where=' AND '.join(where), limit=limit), tuple(params))

    unread_count = int(unread_row.get('total') or 0) if unread_row else 0
    items = []
    for row in rows:
        created = row.get('created_at')
        items.append({
            'id': row['notification_id'],
            'repair_id': row['repair_id'],
            'registration': row.get('registration') or '',
            'company': row.get('company') or '',
            'repair_type': row.get('repair_type') or 'แจ้งซ่อม',
            'description': row.get('description') or '',
            'created_at': created.strftime('%Y-%m-%d %H:%M:%S') if created else None,
            'unread': bool(row.get('unread')),
        })
    return jsonify(items=items, unread_count=unread_count)


@maintenance_app.route('/api/vehicle-maintenance/repair-notifications/<int:notification_id>/read', methods=['POST'])
@require_jwt
@require_roles('R0001', 'R0002', 'R0003')
def mark_repair_notification_read(notification_id):
    role, user_id = g.jwt.get('user_role'), g.jwt.get('user_id')
    notification = db.DB_SELECT_ONE("""
        SELECT n.notification_id, r.car_id
        FROM vehicle_repair_notification n
        JOIN vehicle_repair r ON r.repair_id=n.repair_id
        WHERE n.notification_id=%s
    """, (notification_id,))
    if not notification:
        return jsonify(message='Notification not found'), 404
    if not _car_for_user(notification['car_id'], role, user_id):
        return jsonify(message='Forbidden'), 403
    db.DB_EXCECUTER("""
        INSERT INTO vehicle_repair_notification_read (notification_id, user_id)
        VALUES (%s, %s)
        ON DUPLICATE KEY UPDATE read_at=CURRENT_TIMESTAMP
    """, (notification_id, user_id))
    return jsonify(status='Success')


@maintenance_app.route('/api/vehicle-maintenance/document-notifications', methods=['GET'])
@require_jwt
@require_roles('R0001', 'R0002', 'R0003')
def list_document_notifications():
    """เอกสารรถที่หมดอายุหรือกำลังจะหมดอายุ ภายใต้ขอบเขตบริษัทของผู้ใช้."""
    role, user_id = g.jwt.get('user_role'), g.jwt.get('user_id')
    allowed = _allowed_company_ids(role, user_id)

    try:
        days = min(max(int(request.args.get('days', 30)), 0), 365)
        limit = min(max(int(request.args.get('limit', 8)), 1), 30)
    except (TypeError, ValueError):
        return jsonify(message='Invalid days or limit'), 400

    today = datetime.date.today()
    due_date = today + datetime.timedelta(days=days)
    company_id_sql = "TRIM(SUBSTRING_INDEX(REPLACE(c.car_company, ' - ', '-'), '-', 1))"
    document_rows_sql = """
        SELECT car_id, 'tax' AS document_type, car_tax_expiry AS expiry_date FROM car
        UNION ALL
        SELECT car_id, 'act', car_act_expiry FROM car
        UNION ALL
        SELECT car_id, 'insurance', car_insurance_expiry FROM car
    """
    where = ["c.car_status != 'Inactive'", 'd.expiry_date <= %s']
    where_params = [due_date]

    if allowed is not None:
        if not allowed:
            return jsonify(items=[], unread_count=0)
        where.append('(' + ' OR '.join([company_id_sql + '=%s'] * len(allowed)) + ')')
        where_params.extend(allowed)

    params = [user_id] + where_params
    where_sql = ' AND '.join(where)
    unread_row = db.DB_SELECT_ONE("""
        SELECT COUNT(*) AS total
        FROM ({document_rows}) d
        JOIN car c ON c.car_id=d.car_id
        LEFT JOIN vehicle_car_document_notification_read nr
          ON nr.car_id=d.car_id
         AND nr.document_type=d.document_type
         AND nr.user_id=%s
         AND nr.expiry_date=d.expiry_date
        WHERE {where} AND nr.car_id IS NULL
    """.format(document_rows=document_rows_sql, where=where_sql), tuple(params))

    rows = db.DB_SELECT("""
        SELECT d.document_type, d.expiry_date,
               c.car_id, c.car_registration_number AS registration,
               COALESCE(comp.company_name, c.car_company) AS company,
               CASE WHEN nr.car_id IS NULL THEN 1 ELSE 0 END AS unread
        FROM ({document_rows}) d
        JOIN car c ON c.car_id=d.car_id
        LEFT JOIN company comp ON comp.company_id={company_id}
        LEFT JOIN vehicle_car_document_notification_read nr
          ON nr.car_id=d.car_id
         AND nr.document_type=d.document_type
         AND nr.user_id=%s
         AND nr.expiry_date=d.expiry_date
        WHERE {where}
        ORDER BY CASE WHEN d.expiry_date < CURRENT_DATE THEN 0 ELSE 1 END,
                 d.expiry_date ASC, c.car_id, d.document_type
        LIMIT {limit}
    """.format(
        document_rows=document_rows_sql,
        company_id=company_id_sql,
        where=where_sql,
        limit=limit,
    ), tuple(params))

    items = []
    for row in rows:
        expiry_date = row.get('expiry_date')
        if not expiry_date:
            continue
        items.append({
            'id': '{0}:{1}'.format(row.get('car_id') or '', row.get('document_type') or ''),
            'car_id': row.get('car_id') or '',
            'document_type': row.get('document_type') or '',
            'document_label': DOCUMENT_LABELS.get(row.get('document_type'), 'เอกสารรถ'),
            'registration': row.get('registration') or '',
            'company': row.get('company') or '',
            'expiry_date': expiry_date.strftime('%Y-%m-%d'),
            'days_remaining': (expiry_date - today).days,
            'unread': bool(row.get('unread')),
        })

    unread_count = int(unread_row.get('total') or 0) if unread_row else 0
    return jsonify(items=items, unread_count=unread_count)


@maintenance_app.route('/api/vehicle-maintenance/document-notifications/<car_id>/<document_type>/read', methods=['POST'])
@require_jwt
@require_roles('R0001', 'R0002', 'R0003')
def mark_document_notification_read(car_id, document_type):
    """บันทึกการอ่านผูกกับวันหมดอายุปัจจุบัน เพื่อให้แจ้งใหม่เมื่อมีการต่ออายุ."""
    role, user_id = g.jwt.get('user_role'), g.jwt.get('user_id')
    document_type = (document_type or '').strip()
    if document_type not in DOCUMENT_COLUMNS:
        return jsonify(message='Notification not found'), 404
    car = _car_for_user((car_id or '').strip(), role, user_id)
    if not car:
        return jsonify(message='Forbidden'), 403

    expiry_row = db.DB_SELECT_ONE(
        'SELECT {0} AS expiry_date FROM car WHERE car_id=%s'.format(DOCUMENT_COLUMNS[document_type]),
        (car_id,),
    )
    expiry_date = expiry_row.get('expiry_date') if expiry_row else None
    if not expiry_date:
        return jsonify(message='Notification not found'), 404

    db.DB_EXCECUTER("""
        INSERT INTO vehicle_car_document_notification_read
          (car_id, document_type, user_id, expiry_date)
        VALUES (%s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE read_at=CURRENT_TIMESTAMP
    """, (car_id, document_type, user_id, expiry_date))
    return jsonify(status='Success')


# ============================================================
# ผู้ดูแล: รายการแจ้งซ่อม / อนุมัติ / ใส่ค่าซ่อม (เฟส 2)
# ============================================================


def _repair_list_response(rows):
    total_cost = 0.0
    items = []
    for row in rows:
        cost = float(row['cost']) if row.get('cost') is not None else None
        if row.get('status') == 'approved' and cost:
            total_cost += cost
        created = row.get('created_at')
        items.append({
            "repair_id": row['repair_id'],
            "car_id": row['car_id'],
            "registration": row.get('registration') or '',
            "company": row.get('company') or '',
            "mileage": float(row['mileage']) if row.get('mileage') is not None else None,
            "repair_type": row.get('repair_type') or '',
            "description": row.get('description') or '',
            "cost": cost,
            "status": row.get('status') or 'pending',
            "created_at": created.strftime('%Y-%m-%d %H:%M:%S') if created else None,
            "source": 'driver' if str(row.get('created_by') or '').startswith('link:') else 'staff',
            "attachment_path": row.get('attachment_path') or '',
        })
    return jsonify(items=items, total=len(items), total_cost=round(total_cost, 2))


@maintenance_app.route('/api/vehicle-maintenance/cars/<car_id>/repairs', methods=['GET'])
@require_jwt
@require_roles('R0001', 'R0002', 'R0003')
def car_repair_history(car_id):
    """ประวัติการซ่อมของรถหนึ่งคัน โดยยืนยันทั้งรหัสรถและทะเบียนรถ."""
    role, user_id = g.jwt.get('user_role'), g.jwt.get('user_id')
    car_id = (car_id or '').strip()
    car = _car_for_user(car_id, role, user_id)
    if not car:
        return jsonify(message='Forbidden'), 403

    rows = db.DB_SELECT("""
        SELECT r.repair_id, r.car_id, c.car_registration_number AS registration,
               COALESCE(comp.company_name, c.car_company) AS company,
               r.mileage, r.repair_type, r.description, r.cost, r.status,
               r.created_at, r.created_by, r.attachment_path
        FROM vehicle_repair r
        JOIN car c ON c.car_id = r.car_id
        LEFT JOIN company comp ON comp.company_id = TRIM(SUBSTRING_INDEX(REPLACE(c.car_company, ' - ', '-'), '-', 1))
        WHERE r.car_id=%s AND c.car_registration_number=%s
        ORDER BY r.created_at DESC
        LIMIT 1000
    """, (car_id, car.get('car_registration_number') or ''))
    return _repair_list_response(rows)


@maintenance_app.route('/api/vehicle-maintenance/repairs', methods=['GET'])
@require_jwt
@require_roles('R0001', 'R0002', 'R0003')
def list_repairs():
    """รายการแจ้งซ่อม พร้อมตัวกรอง (รถ/สถานะ/ช่วงวันที่/ค้นหา) + สรุปยอดค่าซ่อมที่อนุมัติแล้ว"""
    role, user_id = g.jwt.get('user_role'), g.jwt.get('user_id')
    allowed = _allowed_company_ids(role, user_id)
    where = ["1=1"]
    params = []
    if allowed is not None:
        if not allowed:
            return jsonify(items=[], total=0, total_cost=0)
        where.append("(" + " OR ".join(["c.car_company LIKE %s"] * len(allowed)) + ")")
        params.extend("{0} - %".format(cid) for cid in allowed)

    car_id = (request.args.get('car_id') or '').strip()
    if car_id:
        where.append("r.car_id=%s")
        params.append(car_id)

    status = (request.args.get('status') or '').strip()
    if status in ('pending', 'approved', 'rejected'):
        where.append("r.status=%s")
        params.append(status)
    start_date = (request.args.get('start_date') or '').strip()
    if start_date:
        where.append("DATE(r.created_at) >= %s")
        params.append(start_date)
    end_date = (request.args.get('end_date') or '').strip()
    if end_date:
        where.append("DATE(r.created_at) <= %s")
        params.append(end_date)
    search = (request.args.get('search') or '').strip()
    if search:
        like = "%{0}%".format(search)
        where.append("(c.car_registration_number LIKE %s OR comp.company_name LIKE %s OR r.repair_type LIKE %s)")
        params.extend([like, like, like])

    rows = db.DB_SELECT("""
        SELECT r.repair_id, r.car_id, c.car_registration_number AS registration,
               COALESCE(comp.company_name, c.car_company) AS company,
               r.mileage, r.repair_type, r.description, r.cost, r.status,
               r.created_at, r.created_by, r.attachment_path
        FROM vehicle_repair r
        JOIN car c ON c.car_id = r.car_id
        LEFT JOIN company comp ON comp.company_id = TRIM(SUBSTRING_INDEX(REPLACE(c.car_company, ' - ', '-'), '-', 1))
        WHERE {where}
        ORDER BY r.created_at DESC
        LIMIT 1000
    """.format(where=" AND ".join(where)), tuple(params))

    return _repair_list_response(rows)


@maintenance_app.route('/api/vehicle-maintenance/repairs/<int:repair_id>', methods=['PUT'])
@require_jwt
@require_roles('R0001', 'R0002', 'R0003')
def update_repair(repair_id):
    """ผู้ดูแลอนุมัติ/ปฏิเสธ + ใส่ค่าซ่อม"""
    role, user_id = g.jwt.get('user_role'), g.jwt.get('user_id')
    data = request.get_json(silent=True) or {}
    status = (data.get('status') or '').strip()
    if status not in ('approved', 'rejected', 'pending'):
        return jsonify(message='Invalid status'), 400

    r = db.DB_SELECT_ONE("SELECT repair_id, car_id FROM vehicle_repair WHERE repair_id=%s", (repair_id,))
    if not r:
        return jsonify(message='Repair not found'), 404
    if not _car_for_user(r['car_id'], role, user_id):
        return jsonify(message='Forbidden'), 403

    cost_val = None
    if data.get('cost') not in (None, ''):
        try:
            cost_val = float(data.get('cost'))
            if cost_val < 0:
                raise ValueError()
        except (TypeError, ValueError):
            return jsonify(message='Invalid cost'), 400

    approved_at = datetime.datetime.now() if status in ('approved', 'rejected') else None
    db.DB_EXCECUTER(
        "UPDATE vehicle_repair SET status=%s, cost=%s, approved_by=%s, approved_at=%s WHERE repair_id=%s",
        (status, cost_val, user_id, approved_at, repair_id),
    )
    return jsonify(status='Success')
