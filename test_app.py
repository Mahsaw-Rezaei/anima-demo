"""Regression and authorization tests; all data is synthetic and temporary."""
import io
import json
import os
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

from cryptography.fernet import Fernet

TEMP = tempfile.TemporaryDirectory()
os.environ.update(ANIMA_MODEL="offline",ANIMA_PROVIDER="offline",ANIMA_KEY=Fernet.generate_key().decode(), ANIMA_DB=TEMP.name+'/db', LOCAL_DEMO='1', ANIMA_HOST='localhost')
from app import app, issue, db, set_demo_staff


SAMPLE = b'[]'

class Client:
    def __init__(self):
        self.http = app.test_client()
        self.binding = ''
        self.version = 0
    def post(self, action, status=200, raw=None, headers=None, **body):
        h = {'X-Anima':'1','X-Tab':self.binding,'X-Version':str(self.version),'X-Consent':'yes',**(headers or {})}
        resp = self.http.post('/api/'+action,headers=h,**({'data':raw} if raw is not None else {'json':body}))
        if resp.status_code!=status:
            raise AssertionError(f'{action}: expected {status}, got {resp.status_code}: {resp.json}')
        self.binding=resp.json.get('binding',self.binding)
        self.version=resp.json.get('version',self.version)
        return resp.json
    def login(self, role, key, cid=None, status=200):
        return self.post('login',status,role=role,key=key,case=cid)

class Tests(unittest.TestCase):
    def setUp(self):
        import agents
        agents.MODEL="offline"
        with app.app_context():
            self.cid,self.p,self.d=issue()
            self.staff=set_demo_staff()
            db().execute('DELETE FROM attempts');db().commit()
        self.patient=Client();self.patient.login('patient',self.p)
    def doctor(self):
        c=Client();c.login('doctor',self.d,self.cid);c.post('state');return c
    def clinic(self):
        c=Client();c.login('clinic',self.staff['clinic']);return c
    def admin(self):
        c=Client();c.login('admin',self.staff['admin']);return c
    def consent(self):return self.patient.post('consent',adult=True,first_name='نام',last_name='نمونه')
    def test_patient_auth(self):
        for action in ['close','book','schedule','history','issue']:
            self.patient.post(action,403)
    def test_no_consent(self):
        self.patient.post('message',403,message='سلام')
        self.patient.post('consent',403,adult=False)
        self.patient.post('social',403,raw=SAMPLE)
    def test_patient_flow(self):
        self.assertEqual(self.consent()['data']['answers'],[])
        self.patient.post('message',message='مشکل خواب دارم')
        for _ in range(5):r=self.patient.post('skip')
        self.assertEqual(r['data']['phase'],'done')
        self.assertEqual(r['data']['answers'],['مشکل خواب دارم']+[None]*5)
        self.patient.post('message',400,message='سلام')
        self.assertEqual(self.patient.post('new_chat')['data']['phase'],'active')
    def test_new_chat_preserves_archive(self):
        before=self.consent()
        self.patient.post('message',message='مشکل خواب دارم')
        done=self.patient.post('finish')
        self.assertEqual(self.patient.post('state')['data']['phase'],'done')
        self.patient.post('logout')
        self.patient.login('patient',self.p)
        self.assertEqual(self.patient.post('state')['data']['phase'],'done')
        new=self.patient.post('new_chat')
        self.assertEqual(new['visit'],2)
        self.assertEqual(new['until'],before['until'])
        self.assertEqual(new['data']['phase'],'active')
        self.assertEqual(new['data']['full_name'],'نام نمونه')
        self.assertEqual(new['data']['answers'],[])
        self.assertEqual(len(new['data']['log']),1)
        d=self.doctor()
        self.assertEqual(d.post('state')['visits'],[1])
        self.assertEqual(d.post('history',visit=1)['data']['log'],done['data']['log'])
        self.assertEqual(d.post('history',visit=1)['data']['full_name'],'نام نمونه')
        self.patient.post('new_chat',400)
        self.patient.version=done['version']
        self.patient.post('new_chat',409)
        self.patient.post('state')
        self.patient.post('message',message='غمگینم')
        self.patient.post('finish')
        third=self.patient.post('new_chat')
        self.assertEqual(third['visit'],3)
        self.assertEqual(d.post('state')['visits'],[2,1])
    def test_new_chat_restrictions(self):
        self.patient.post('new_chat',403)
        self.consent()
        self.patient.post('new_chat',400)
        d=self.doctor();d.post('new_chat',403)
        self.patient.post('message',message='می‌خوام خودمو بکشم')
        self.patient.post('new_chat',400)
    def test_new_chat_expired(self):
        self.consent();self.patient.post('finish')
        with app.app_context():
            db().execute('UPDATE cases SET until=? WHERE id=?',(time.time()-1,self.cid));db().commit()
        self.patient.post('new_chat',401)
    def test_risk(self):
        self.consent();r=self.patient.post('message',message='می‌خوام خودمو بکشم')
        self.assertEqual(r['data']['phase'],'safety')
        self.assertIn('پایش',r['data']['log'][-1][1]);self.patient.post('social',403,raw=SAMPLE)
        self.patient.post('skip',400)
    def test_outside(self):
        self.consent();self.patient.post('message',message='پایتخت فرانسه کجاست؟')
        self.assertEqual(self.patient.post('state')['data']['answers'],[])
    def test_blank_and_size(self):
        self.consent();self.patient.post('message',400,message=' ');self.patient.post('message',400,message='x'*1201)
    def test_version(self):
        self.consent();self.patient.version=0;self.patient.post('skip',409)
    def test_encryption(self):
        self.consent();self.patient.post('message',message='خوابم مشکل داره uniqueSecret')
        with app.app_context():
            blob=db().execute('SELECT data FROM cases WHERE id=?',(self.cid,)).fetchone()[0];self.assertNotIn(b'uniqueSecret',blob)
    def test_booking(self):
        self.consent();self.patient.post('message',message='غمگینم');doctor=self.doctor()
        r=doctor.post('close');self.assertFalse(r['active']);self.patient.post('state',401);self.patient.login('patient',self.p,status=423)
        r=doctor.post('book',until=time.time()+86400);self.assertEqual(r['visit'],2);self.assertEqual(r['visits'],[1]);self.assertIsNone(r['data'])
        archived=doctor.post('history',visit=1);self.assertEqual(archived['data']['answers'],['غمگینم']);self.assertTrue(archived['data']['graph'])
        self.patient.login('patient',self.p);self.assertIsNone(self.patient.post('state')['data'])
    def test_empty_archived_visit(self):
        c=self.doctor();c.post('close');c.post('book',until=time.time()+86400);self.assertIsNone(c.post('history',visit=1)['data'])
    def test_doctor_wrong_case_and_role(self):
        self.patient.login('doctor',self.d,'wrong',401);self.patient.login('patient',self.d,self.cid,401)
        self.patient.login('doctor',self.p,self.cid,401)
    def test_isolation(self):
        self.consent();self.patient.post('message',message='only first case')
        with app.app_context(): other,_,doctor=issue()
        c=Client();c.login('doctor',doctor,other);self.assertIsNone(c.post('state')['data']);c.post('history',404,visit=1)
    def test_binding(self):
        self.patient.binding='bad';self.patient.post('state',401)
    def test_session_expiry(self):
        with app.app_context():db().execute('UPDATE sessions SET expiry=? WHERE cid=?',(time.time()-1,self.cid));db().commit()
        self.patient.post('ping',401);self.patient.post('state',401)
    def test_case_expiry(self):
        with app.app_context():db().execute('UPDATE cases SET until=? WHERE id=?',(time.time()-1,self.cid));db().commit()
        self.patient.post('ping',401);self.patient.login('patient',self.p,status=423)
    def test_schedule(self):
        c=self.doctor();until=time.time()+3600;r=c.post('schedule',until=until);self.assertAlmostEqual(r['until'],until);self.assertTrue(r['active']);self.patient.post('ping')
        c.post('book',409,until=until);c.post('schedule',400,until=0);c.post('schedule',400,until=10**500)
    def test_doctor_cannot_write_content(self):
        c=self.doctor();c.post('consent',403,adult=True);c.post('message',403,message='test');c.post('social',403,raw=SAMPLE)
    def test_logout(self):
        self.patient.post('logout');self.patient.post('state',401)
    def test_csrf(self):
        self.assertEqual(self.patient.http.post('/api/state').status_code,403)
        self.patient.post('state',403,headers={'Sec-Fetch-Site':'cross-site'})
    def test_clinic_issue_and_close(self):
        clinic=self.clinic();before=clinic.post('state');fresh=clinic.post('issue',until=time.time()+3600)
        self.assertEqual(set(fresh),{'id','patient','doctor'});c=Client();c.login('patient',fresh['patient']);c.post('consent',adult=True,first_name='نام',last_name='نمونه')
        state=clinic.post('state');self.assertEqual(state['stats']['total'],before['stats']['total']+1)
        case=next(x for x in state['cases'] if x['id']==fresh['id']);self.assertNotIn('data',case);self.assertNotIn('patient',case)
        clinic.post('history',403,visit=1);clinic.post('close',id=case['id'],version=case['version']);c.post('state',401)
    def test_clinic_stale_version(self):
        clinic=self.clinic();clinic.post('close',409,id=self.cid,version=-1)
    def test_admin_read_only(self):
        a=self.admin();state=a.post('state');self.assertEqual(set(state),{'role','stats'});self.assertGreater(state['stats']['total'],0)
        a.post('issue',403,until=time.time()+3600);a.post('close',403,id=self.cid);a.post('history',403,visit=1)
    def test_staff_wrong_role(self):
        Client().login('admin',self.staff['clinic'],status=401)
    def test_headers(self):
        with self.patient.http.get('/') as r:
            self.assertEqual(r.status_code,200);self.assertIn('no-store',r.headers['Cache-Control']);self.assertIn("frame-ancestors 'none'",r.headers['Content-Security-Policy'])
    def test_limits(self):
        self.consent();self.patient.post('social',403,raw=b'0'*(12*1024**2+1));self.patient.post('message',400,message='x'*18000)

if __name__=='__main__':unittest.main()
