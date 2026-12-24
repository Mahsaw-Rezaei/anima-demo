"""Start a persistent local prototype. Use only synthetic data."""
import ast
import json
import os
from pathlib import Path
from cryptography.fernet import Fernet


def main():
    os.umask(0o077)
    root = Path(__file__).resolve().parent / '.anima-chat'
    root.mkdir(exist_ok=True, mode=0o700)
    keyfile = root/'key'
    if (root/'codes').exists() and not (root/'db').exists():
        raise SystemExit('Local database is missing. Restore it or move the entire .anima-chat directory before starting a fresh demo.')
    if not keyfile.exists():
        if (root/'db').exists():
            raise SystemExit('Restore missing encryption key before starting.')
        keyfile.write_bytes(Fernet.generate_key())
    os.environ.update(LOCAL_DEMO='1', ANIMA_KEY=keyfile.read_text().strip(), ANIMA_DB=str(root/'db'), ANIMA_HOST='127.0.0.1')
    os.environ.setdefault('ANIMA_PROVIDER','puter')
    from app import app, issue, init, set_demo_staff
    with app.app_context():
        init()
        codes = root/'codes'
        if not codes.exists():
            cid, patient, doctor = issue()
            codes.write_text(json.dumps(dict(case=cid, patient=patient, doctor=doctor)), encoding='utf-8')
        # Accept the earlier tuple format without executing it.
        raw = codes.read_text(encoding='utf-8')
        try:
            credentials = json.loads(raw)
        except json.JSONDecodeError:
            cid, patient, doctor = ast.literal_eval(raw)
            credentials = dict(case=cid, patient=patient, doctor=doctor)
        credentials.update(set_demo_staff())
        codes.write_text(json.dumps(credentials, indent=2), encoding='utf-8')
    print('\nANIMA - LOCAL DEMO - SYNTHETIC DATA ONLY\nhttp://127.0.0.1:8090\n', flush=True)
    for name in ('case','patient','doctor','clinic','admin'):
        print(f'{name.upper():8} {credentials[name]}', flush=True)
    print('\nClinic/Admin credentials rotate on restart. Use separate browser profiles for roles.\n', flush=True)
    from waitress import serve
    serve(app, host='127.0.0.1', port=8090, max_request_body_size=13*1024**2, inbuf_overflow=14*1024**2)


if __name__ == '__main__':
    main()
