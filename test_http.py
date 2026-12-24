"""Real loopback HTTP smoke test with disposable database and fresh credentials."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path
from cryptography.fernet import Fernet

ROOT=Path(__file__).resolve().parent

class SmokeTest(unittest.TestCase):
    def test_http_flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            env=dict(os.environ,ANIMA_MODEL='offline',ANIMA_PROVIDER='offline',ANIMA_KEY=Fernet.generate_key().decode(),ANIMA_DB=tmp+'/db',ANIMA_HOST='127.0.0.1',LOCAL_DEMO='1')
            issue='import json; from app import app,init,issue; ctx=app.app_context();ctx.push();init(); print(json.dumps(issue()))'
            cid,patient,doctor=json.loads(subprocess.check_output([sys.executable,'-c',issue],cwd=ROOT,env=env))
            server='from app import app,init; from waitress import serve; ctx=app.app_context();ctx.push();init();ctx.pop();serve(app,host="127.0.0.1",port=18090)'
            with subprocess.Popen([sys.executable,'-c',server],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE) as process:
                try:
                    base='http://127.0.0.1:18090'
                    for attempt in range(40):
                        try:
                            with urllib.request.urlopen(base+'/',timeout=1) as res:
                                self.assertIn(b'view-login',res.read());break
                        except OSError:
                            if process.poll() is not None:raise RuntimeError(process.stderr.read().decode())
                            time.sleep(.1)
                    else: self.fail('Local server did not start')
                    def client(role,code):
                        opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
                        tab='';version=0
                        def post(action,body):
                            nonlocal tab,version
                            request=urllib.request.Request(base+'/api/'+action,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','X-Anima':'1','X-Tab':tab,'X-Version':str(version)},method='POST')
                            with opener.open(request,timeout=5) as response:
                                result=json.load(response)
                            tab=result.get('binding',tab);version=result.get('version',version);return result
                        post('login',dict(role=role,key=code,case=cid));return post
                    p=client('patient',patient);p('consent',dict(adult=True,first_name='نام',last_name='نمونه'));p('message',dict(message='نمونه آزمایشی خواب'))
                    d=client('doctor',doctor);state=d('state',{});self.assertEqual(state['data']['answers'],['نمونه آزمایشی خواب'])
                    p('finish',{});self.assertEqual(p('state',{})['data']['phase'],'done')
                    self.assertEqual(p('new_chat',{})['visit'],2)
                    self.assertEqual(d('state',{})['visits'],[1])
                    self.assertEqual(d('history',{'visit':1})['data']['answers'],['نمونه آزمایشی خواب'])
                    self.assertFalse(d('close',{})['active'])
                finally:
                    process.terminate();process.wait(timeout=10)

if __name__=='__main__':unittest.main()
