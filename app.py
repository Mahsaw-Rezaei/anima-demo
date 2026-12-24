"""Anima web service. Local presentation prototype, not a clinical system."""
import hashlib
import copy
import json
import math
import os
import secrets
import sqlite3
import time


from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from flask import Flask, abort, g, jsonify, request
from werkzeug.exceptions import HTTPException

from interview import danger, initial, reply
from agents import ModelUnavailable, NeedCall, BRIDGE, BROWSER


ROOT = Path(__file__).resolve().parent
MAX_UPLOAD = 12 * 1024**2
SESSION_SECONDS = 1800

local = os.getenv('LOCAL_DEMO') == '1'
if local and os.getenv('ANIMA_HOST', '127.0.0.1') not in ('127.0.0.1','localhost'):
    raise RuntimeError('LOCAL_DEMO requires a loopback host.')
cookie = 'anima_demo' if local else '__Host-anima'
key = Fernet(os.environ['ANIMA_KEY'].encode())
dbpath = os.environ['ANIMA_DB']
app = Flask(__name__)
app.config.update(MAX_CONTENT_LENGTH=MAX_UPLOAD, TRUSTED_HOSTS=[os.getenv('ANIMA_HOST', '127.0.0.1')])


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def db():
    if 'db' not in g:
        g.db = sqlite3.connect(dbpath, timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA secure_delete=ON')
        g.db.execute('PRAGMA foreign_keys=ON')
    return g.db


@app.teardown_appcontext
def close(_error):
    if 'db' in g:
        g.db.close()  # Rolls back uncommitted changes on exceptions.


def init():
    db().executescript('''
        CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY, patient TEXT UNIQUE NOT NULL,
            doctor TEXT UNIQUE NOT NULL, visit INTEGER NOT NULL, until REAL NOT NULL,
            data BLOB, version INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS history(cid TEXT, visit INTEGER, data BLOB, PRIMARY KEY(cid,visit));
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, cid TEXT, role TEXT NOT NULL, expiry REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS attempts(ip TEXT, bucket INTEGER, n INTEGER, PRIMARY KEY(ip,bucket));
        CREATE TABLE IF NOT EXISTS staff(role TEXT PRIMARY KEY, code TEXT UNIQUE NOT NULL);
        CREATE INDEX IF NOT EXISTS sessions_case_role ON sessions(cid,role);
    ''')


def create_case(until=None):
    cid = secrets.token_hex(6)
    patient, doctor = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    db().execute('INSERT INTO cases VALUES(?,?,?,1,?,NULL,0)',
                 (cid, sha(patient), sha(doctor), until if until is not None else time.time() + 7*86400))
    return cid, patient, doctor


def issue():
    init()
    result = create_case()
    db().commit()
    return result


def set_demo_staff():
    """Generate fresh staff credentials; only local demo enables these roles."""
    if not local:
        raise RuntimeError('Demo staff are disabled outside local mode.')
    result = {}
    for role in ('clinic', 'admin'):
        code = secrets.token_urlsafe(32)
        db().execute('INSERT OR REPLACE INTO staff VALUES(?,?)', (role, sha(code)))
        db().execute('DELETE FROM sessions WHERE role=?', (role,))
        result[role] = code
    db().commit()
    return result


def pack(data, cid, visit):
    return key.encrypt(json.dumps(dict(data, _cid=cid, _visit=visit), ensure_ascii=False, allow_nan=False).encode())


def unpack(blob, cid, visit):
    if not blob:
        return None
    try:
        data = json.loads(key.decrypt(blob))
        if data.pop('_cid') != cid or data.pop('_visit') != visit:
            raise ValueError('Case/visit binding mismatch')
        return data
    except (InvalidToken, ValueError, KeyError):
        app.logger.error('Unable to decrypt or validate stored case data')
        abort(500)


def report_data(data):
    if data is None:
        return None
    terms = json.loads((ROOT/'graph.json').read_text(encoding='utf-8'))
    joined = ' '.join(message for sender, message in data['log'] if sender == 'شما')
    visible = dict(data)
    visible.pop('last_snapshot', None)
    return dict(visible, graph=[dict(term=term, node=node) for term, node in terms.items() if term in joined])


@app.after_request
def security(response):
    response.headers.update({
        'Cache-Control': 'no-store',
        'Content-Security-Policy': "default-src 'self'; script-src 'self' https://js.puter.com; connect-src 'self' https://puter.com https://*.puter.com https://*.puter.site; frame-src https://puter.com https://*.puter.com https://*.puter.site; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'",
        'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer',
        'Permissions-Policy': 'microphone=(), camera=(), geolocation=()',
        'X-Frame-Options': 'DENY', 'Cross-Origin-Resource-Policy': 'same-origin',
    })
    if not local:
        response.headers['Strict-Transport-Security'] = 'max-age=31536000'
    return response


@app.errorhandler(HTTPException)
def error(exc):
    messages = {400:'اطلاعات درخواست معتبر نیست.', 401:'ورود معتبر نیست یا دسترسی پایان یافته است.',
                403:'اجازهٔ این عملیات را ندارید.', 404:'مورد درخواستی پیدا نشد.',
                409:'اطلاعات تغییر کرده؛ صفحه به‌روز می‌شود. دوباره تلاش کنید.',
                413:'فایل باید حداکثر ۱۲ مگابایت باشد.', 415:'نوع درخواست پشتیبانی نمی‌شود.',
                422:'فایل سازگار نیست. JSON پست‌ها یا ZIP کوچک و سالم بفرستید.',
                423:'نوبت فعالی ندارید. پس از رزرو بعدی دوباره وارد شوید.',
                429:'تعداد درخواست‌ها زیاد است. کمی صبر کنید.', 503:'سامانه مشغول است؛ دوباره تلاش کنید.'}
    return jsonify(error=messages.get(exc.code, 'درخواست انجام نشد.')), exc.code


@app.errorhandler(sqlite3.OperationalError)
def database_error(exc):
    if 'locked' in str(exc).lower():
        return jsonify(error='سامانه مشغول است؛ دوباره تلاش کنید.'), 503
    app.logger.error('Database operation failed: %s', type(exc).__name__)
    return jsonify(error='خطای داخلی سامانه.'), 500


@app.errorhandler(Exception)
def internal_error(exc):
    app.logger.error('Unexpected error: %s', type(exc).__name__)
    return jsonify(error='خطای داخلی سامانه. دوباره تلاش کنید.'), 500


@app.get('/')
def home():
    return app.send_static_file('index.html')


@app.get('/demo-config')
def config():
    return jsonify(local=local, roles=['patient','doctor','clinic','admin'] if local else ['patient','doctor'])


def payload():
    if not request.content_length or request.content_length > 16000:
        abort(400)
    value = request.get_json()
    if not isinstance(value, dict):
        abort(400)
    return value


def valid_until(value, now):
    if type(value) not in (int, float) or not now < value <= now+366*86400 or not math.isfinite(value):
        abort(400)
    return value


def login(now, token):
    body = payload()
    code = body.get('key')
    requested_role = body.get('role')
    if not isinstance(code, str) or not code or len(code) > 100:
        abort(401)
    if requested_role is not None and requested_role not in ('patient','doctor','clinic','admin'):
        abort(401)
    bucket = int(now//60)
    count = db().execute('INSERT INTO attempts VALUES(?,?,1) ON CONFLICT(ip,bucket) DO UPDATE SET n=n+1 RETURNING n',
                         (sha(request.remote_addr or 'unknown'), bucket)).fetchone()[0]
    db().execute('DELETE FROM attempts WHERE bucket<?', (bucket-2,))
    db().execute('DELETE FROM sessions WHERE expiry<?', (now,))
    db().commit()
    if count > 30:
        abort(429)
    digest = sha(code)
    case = db().execute('SELECT id, patient, doctor, until FROM cases WHERE patient=? OR doctor=?', (digest,digest)).fetchone()
    cid = None
    if case:
        role = 'doctor' if digest == case['doctor'] else 'patient'
        cid = case['id']
        if role == 'doctor' and body.get('case') != cid:
            abort(401)
        if role == 'patient' and case['until'] <= now:
            abort(423)
    elif local:
        staff = db().execute('SELECT role FROM staff WHERE code=?', (digest,)).fetchone()
        if not staff:
            abort(401)
        role = staff['role']
    else:
        abort(401)
    if requested_role is not None and role != requested_role:
        abort(401)
    sid = secrets.token_urlsafe(32)
    db().execute('DELETE FROM sessions WHERE token=?', (token,))
    db().execute('INSERT INTO sessions VALUES(?,?,?,?)', (sha(sid),cid,role,now+SESSION_SECONDS))
    db().commit()
    response = jsonify(binding=sha('tab'+sha(sid)), role=role)
    response.set_cookie(cookie, sid, httponly=True, samesite='Strict', secure=not local, max_age=SESSION_SECONDS, path='/')
    return response


def get_session(token, now):
    session = db().execute('SELECT * FROM sessions WHERE token=? AND expiry>?', (token,now)).fetchone()
    if not session or (session['role'] in ('clinic','admin') and not local):
        abort(401)
    return session


def get_case(cid):
    case = db().execute('SELECT * FROM cases WHERE id=?', (cid,)).fetchone()
    if not case:
        abort(404)
    return case


def case_meta(case, now):
    return dict(id=case['id'], visit=case['visit'], active=case['until']>now,
                until=case['until'], version=case['version'])


def case_state(case, role, now):
    data = unpack(case['data'], case['id'], case['visit'])
    response = dict(case_meta(case, now), role=role, data=report_data(data) if role=='doctor' else data)
    if role=='patient' and data:
        data.pop('audit',None)
    if role == 'doctor':
        response['visits'] = [row[0] for row in db().execute('SELECT visit FROM history WHERE cid=? ORDER BY visit DESC', (case['id'],))]
    return response


def alter_access(case, action, now, body):
    cid, active = case['id'], case['until'] > now
    if action == 'book':
        if active:
            abort(409)
        until = valid_until(body.get('until'), now)
        db().execute('INSERT INTO history VALUES(?,?,?)', (cid,case['visit'],case['data']))
        db().execute('UPDATE cases SET data=NULL, visit=visit+1, until=?, version=version+1 WHERE id=?', (until,cid))
    elif action in ('close','schedule'):
        if not active:
            abort(409)
        until = 0 if action == 'close' else valid_until(body.get('until'), now)
        db().execute('UPDATE cases SET until=?, version=version+1 WHERE id=?', (until,cid))
    else:
        abort(400)
    if action != 'schedule':
        db().execute("DELETE FROM sessions WHERE cid=? AND role='patient'", (cid,))


def check_version(case, expected=None):
    if str(case['version']) != (str(expected) if expected is not None else request.headers.get('X-Version')):
        abort(409)


def staff_api(action, role, now):
    if action == 'state':
        counts = db().execute('SELECT COUNT(*) total, COUNT(CASE WHEN until>? THEN 1 END) active FROM cases', (now,)).fetchone()
        response = dict(role=role, stats=dict(total=counts['total'], active=counts['active'], closed=counts['total']-counts['active']))
        if role == 'clinic':
            response['cases'] = [case_meta(c, now) for c in db().execute('SELECT id,visit,until,version FROM cases ORDER BY rowid DESC')]
        return jsonify(response)
    if role != 'clinic':
        abort(403)
    if action == 'issue':
        until = valid_until(payload().get('until'), now)
        cid, patient, doctor = create_case(until)
        db().commit()
        return jsonify(id=cid, patient=patient, doctor=doctor)
    if action in ('close','schedule','book'):
        body = payload()
        cid = body.get('id')
        if not isinstance(cid, str) or len(cid) != 12:
            abort(400)
        case = get_case(cid)
        if type(body.get('version')) is not int:
            abort(400)
        check_version(case, body['version'])
        alter_access(case, action, now, body)
        db().commit()
        return jsonify(ok=True)
    abort(403)


@app.post('/api/<action>')
def api(action):
    if request.headers.get('X-Anima') != '1' or request.headers.get('Sec-Fetch-Site','same-origin') != 'same-origin':
        abort(403)
    now = time.time()
    token = sha(request.cookies.get(cookie, ''))
    if action == 'login':
        return login(now, token)
    tab = request.headers.get('X-Tab','')
    if len(tab)!=64 or not tab.isascii() or not secrets.compare_digest(tab, sha('tab'+token)):
        abort(401)
    # Authenticate before processing any upload. Analysis is outside the write lock.
    session = get_session(token, now)
    role, cid = session['role'], session['cid']
    if action == 'logout':
        db().execute('DELETE FROM sessions WHERE token=?', (token,))
        db().commit()
        response = jsonify(ok=True)
        response.delete_cookie(cookie, path='/', secure=not local, httponly=True, samesite='Strict')
        return response
    if role in ('patient','doctor'):
        case = get_case(cid)
        if role == 'patient' and case['until'] <= now:
            abort(401)
    if action == 'ping':
        return jsonify(ok=True)
    if action == 'state':
        return staff_api(action,role,now) if cid is None else jsonify(case_state(case,role,now))
    if action == 'history':
        if role != 'doctor':
            abort(403)
        visit = payload().get('visit')
        if type(visit) is not int or not 1 <= visit < case['visit']:
            abort(404)
        archived = db().execute('SELECT data FROM history WHERE cid=? AND visit=?', (cid,visit)).fetchone()
        if not archived:
            abort(404)
        return jsonify(data=report_data(unpack(archived['data'],cid,visit)), visit=visit)
    prepared=None
    if action in ('social','remove'):
        abort(403)
    if action in ('message','skip','edit'):
        if role!='patient':abort(403)
        check_version(case)
        prepared=unpack(case['data'],cid,case['visit'])
        if not prepared:abort(403)
        if prepared['phase']!='active':abort(400)
        msg=payload().get('message','') if action in ('message','edit') else ''
        if not isinstance(msg,str) or len(msg)>1200 or (action in ('message','edit') and not msg.strip()):abort(400)
        if len(prepared['log'])>=100 and not danger(msg):abort(429)
        if BROWSER and not local: abort(403)
        results=payload().get('model_results',[]) if action in ('message','edit') else []
        if not isinstance(results,list) or len(results)>3 or len(json.dumps(results))>24000: abort(400)
        if action == 'edit':
            snapshot = prepared.get('last_snapshot')
            if not isinstance(snapshot, dict):
                abort(400)
            preserved = dict(snapshot)
            preserved.pop('last_snapshot', None)
            prepared = preserved
            prepared['last_snapshot'] = copy.deepcopy(preserved)
        else:
            prepared['last_snapshot'] = {k: copy.deepcopy(v) for k,v in prepared.items() if k != 'last_snapshot'}
        BRIDGE.results=results; BRIDGE.index=0
        try:
            reply(prepared,msg.strip(),action=='skip')
        except NeedCall as step:
            return jsonify(model_prompt=step.prompt)
        except ModelUnavailable:
            return jsonify(error='پاسخ مناسب آماده نشد. پیام شما ثبت نشده است؛ لطفاً دوباره تلاش کنید.'), 503
    # Re-check session, visit, expiry and version after processing / waiting for the lock.
    db().execute('BEGIN IMMEDIATE')
    now = time.time()
    session = get_session(token, now)
    if cid is None:
        return staff_api(action,role,now)
    case = get_case(cid)
    if role == 'patient' and case['until'] <= now:
        abort(401)
    # A wrong version never overwrites another tab's updates.
    check_version(case)
    if action in ('close','book','schedule'):
        if role != 'doctor':
            abort(403)
        alter_access(case,action,now,payload() if action!='close' else {})
    else:
        if role != 'patient':
            abort(403)
        data = unpack(case['data'],cid,case['visit'])
        if action == 'consent' and data is None and payload().get('adult') is True:
            body = payload()
            first_raw = body.get('first_name','')
            last_raw = body.get('last_name','')
            if not isinstance(first_raw,str) or not isinstance(last_raw,str):
                abort(400)
            first = first_raw.strip()
            last = last_raw.strip()
            if not first or not last or len(first)>60 or len(last)>60:
                abort(400)
            if any(ord(ch)<32 for ch in first+last):
                abort(400)
            data = initial(now, first + ' ' + last)
        elif data is None:
            abort(403)
        elif prepared is not None:
            data=prepared
        elif action == 'finish' and data['phase']=='active':
            data['phase'] = 'done'
        elif action == 'new_chat' and data['phase']=='done':
            # Archive the completed interview under its original visit; keep the
            # same access deadline and case identity. The transaction and version
            # check above prevent concurrent requests from creating duplicate visits.
            db().execute('INSERT INTO history VALUES(?,?,?)', (cid,case['visit'],case['data']))
            next_visit = case['visit'] + 1
            fresh = initial(now, data.get('full_name',''))
            db().execute('UPDATE cases SET data=?, visit=?, version=version+1 WHERE id=?',
                         (pack(fresh,cid,next_visit),next_visit,cid))
            db().commit()
            return jsonify(case_state(get_case(cid),role,time.time()))
        else:
            abort(400)
        db().execute('UPDATE cases SET data=?, version=version+1 WHERE id=?', (pack(data,cid,case['visit']),cid))
    db().commit()
    return jsonify(case_state(get_case(cid),role,time.time()))


if __name__ == '__main__':
    import sys
    with app.app_context():
        init()
        if sys.argv[1:] == ['issue']:
            print(issue())
        elif sys.argv[1:]:
            raise SystemExit('Usage: python app.py [issue]')
        else:
            from waitress import serve
            serve(app,host='127.0.0.1',port=8090,max_request_body_size=13*1024**2,inbuf_overflow=14*1024**2)
