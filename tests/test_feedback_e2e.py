"""Real loopback HTTP + OpenSSL; optional Chromium drives the shipped form."""
import base64
import http.client
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest
from wsgiref.simple_server import make_server

from feedback.github import GitHubApp
from feedback.server import make_app, QuietHandler

CLIENT = Path(__file__).resolve().parents[1] / 'feedback' / 'client'


class Loopback(unittest.TestCase):
    def serve(self, app):
        server = make_server('127.0.0.1', 0, app, handler_class=QuietHandler)
        worker = threading.Thread(target=server.serve_forever, kwargs={'poll_interval':0.02}, daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        return server.server_port

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.key = Path(tmp.name) / 'key.pem'
        self.pub = Path(tmp.name) / 'pub.pem'
        self.sig = Path(tmp.name) / 'signature.bin'
        subprocess.run(['openssl','genrsa','-out',str(self.key),'2048'], check=True, capture_output=True)
        self.key.chmod(0o600)
        subprocess.run(['openssl','pkey','-in',str(self.key),'-pubout','-out',str(self.pub)], check=True, capture_output=True)
        self.calls, self.items, self.bodies = [], [], []
        self.failure_stage = ''
        gh = self.serve(self.fake_github)
        auth = GitHubApp('sample/product','Iv1.fixture-client','23',self.key,
                         connection=lambda: http.client.HTTPConnection('127.0.0.1', gh, timeout=3))
        # Simulate a separate static site (Pages), published by the app's build.
        static = self.serve(self.static)
        self.website = f'http://127.0.0.1:{static}'
        intake = make_app(auth.create_issue, origins={self.website}, allow_attachment=True)
        def record(env, start):
            if env['REQUEST_METHOD'] == 'POST':
                import io
                raw = env['wsgi.input'].read(int(env['CONTENT_LENGTH']))
                self.bodies.append(raw.decode())
                env['wsgi.input'] = io.BytesIO(raw)
            return intake(env, start)
        self.port = self.serve(record)
        self.endpoint = f'http://127.0.0.1:{self.port}/feedback/beta'

    def fake_github(self, env, start):
        path = env['PATH_INFO']
        method = env['REQUEST_METHOD']
        self.calls.append((method, path))
        auth = env.get('HTTP_AUTHORIZATION', '')
        content = env['wsgi.input'].read(int(env.get('CONTENT_LENGTH') or 0))
        data = json.loads(content) if content else None
        code, result = '401 Unauthorized', {'detail':'DO_NOT_DISCLOSE_FIXTURE'}
        if path == '/app/installations/23/access_tokens' and method == 'POST':
            parts = auth.removeprefix('Bearer ').split('.')
            def decode(part):
                return base64.urlsafe_b64decode(part + '=' * (-len(part) % 4))
            header, claims = [json.loads(decode(s)) for s in parts[:2]]
            self.sig.write_bytes(decode(parts[2]))
            valid = subprocess.run(['openssl','dgst','-sha256','-verify',str(self.pub),'-signature',str(self.sig)],
                                   input='.'.join(parts[:2]).encode(), capture_output=True).returncode == 0
            now = int(time.time())
            if (valid and header['alg'] == 'RS256' and claims['iss'] == 'Iv1.fixture-client'
                    and now-120 < claims['iat'] <= now < claims['exp'] <= now+600
                    and data == {'permissions':{'issues':'write'},'repositories':['product']}
                    and self.failure_stage != 'install'):
                code, result = '201 Created', {'token':'fixture-token-not-a-real-credential'}
        elif auth == 'Bearer fixture-token-not-a-real-credential' and path == '/repos/sample/product/issues' and method == 'POST':
            if self.failure_stage != 'issue':
                self.items.append(data)
                code, result = '201 Created', {'number':len(self.items)}
            else:
                code = '429 Too Many Requests'
        elif auth == 'Bearer fixture-token-not-a-real-credential' and path == f'/repos/sample/product/issues/{len(self.items)}' and method == 'GET':
            saved = self.items[-1]
            code, result = '200 OK', dict(saved, number=len(self.items), labels=[{'name':s} for s in saved['labels']])
            if self.failure_stage == 'readback':
                result['labels'] = []
            elif self.failure_stage == 'admitted':
                result['labels'] = [{'name': s} for s in [*saved['labels'], 'alpha']]
        start(code, [('Content-Type','application/json')])
        return [json.dumps(result).encode()]

    def static(self, env, start):
        path = env['PATH_INFO']
        if path not in {'/', '/client.js', '/style.css'}:
            start('404 Not Found', []); return [b'']
        if path == '/':
            data = (CLIENT / 'index.html').read_text().replace('/feedback/stable', self.endpoint).replace(
                'data-text-attachment="no"', 'data-text-attachment="yes"').replace('data-version="Unknown"', 'data-version="2.1beta"')
            mime = 'text/html'
        else:
            data = (CLIENT / path[1:]).read_text()
            mime = 'application/javascript' if path.endswith('.js') else 'text/css'
        start('200 OK',[('Content-Type',mime+'; charset=utf-8')]); return [data.encode()]

    def submit(self):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
        try:
            conn.request('POST','/feedback/stable','{"text":"literal report"}',{'Content-Type':'application/json'})
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def test_signed_installation_to_readback(self):
        self.assertEqual(self.submit(), (201, {'message':'Feedback received.'}))
        self.assertEqual(self.calls, [('POST','/app/installations/23/access_tokens'),('POST','/repos/sample/product/issues'),
                                      ('GET','/repos/sample/product/issues/1')])
        self.assertEqual(self.items[0]['labels'], ['stable-feedback'])
        self.assertIn('literal report', self.items[0]['body'])

    def test_failure_redaction_and_no_automatic_retry(self):
        expected = (503, {'message':'Report could not be submitted. Please try again later.'})
        for stage, attempts in [('install',1),('issue',2),('readback',3),('admitted',3)]:
            self.calls.clear(); self.failure_stage = stage
            self.assertEqual(self.submit(), expected)
            self.assertEqual(len(self.calls), attempts)
        self.key.unlink(); self.calls.clear()
        self.assertEqual(self.submit(), expected)
        self.assertFalse(self.calls)

    @unittest.skipUnless(os.environ.get('FEEDBACK_PLAYWRIGHT'), 'optional: set FEEDBACK_PLAYWRIGHT for browser QA')
    def test_browser_confirmation_cancel_and_delivery(self):
        script = r'''
        const {chromium} = require(process.env.FEEDBACK_PLAYWRIGHT), assert = require('node:assert/strict');
        (async()=>{const browser=await chromium.launch({executablePath:process.env.FEEDBACK_CHROMIUM || undefined});
        try {const page=await browser.newPage(); const posts=[];
          page.on('request', req=>{if(req.method()==='POST') posts.push(req.postData())});
          await page.goto(process.argv[1]); await page.fill('#report','screen goes blank');
          await page.click('#review'); const plain=JSON.parse(await page.textContent('#preview'));
          assert.deepEqual(plain,{text:'screen goes blank',version:'2.1beta',build:'Unknown'});
          await page.keyboard.press('Escape'); assert.equal(posts.length,0);
          await page.check('#system'); await page.setInputFiles('#attachment',{name:'private-name.txt',mimeType:'text/plain',buffer:Buffer.from('example excerpt')});
          await page.click('#review'); await page.locator('dialog[open]').waitFor(); const snapshot=await page.textContent('#preview');
          assert.equal(JSON.parse(snapshot).system.platform, await page.evaluate(()=>navigator.platform || 'Unknown'));
          assert.equal(JSON.parse(snapshot).attachment,'example excerpt'); assert(!snapshot.includes('private-name'));
          await page.click('#cancel'); assert.equal(posts.length,0);
          await page.click('#review'); await page.evaluate(()=>document.querySelector('#report').value='not approved');
          await page.click('#send'); await page.getByText('Feedback received.',{exact:true}).waitFor();
          assert.deepEqual(posts,[snapshot]);
          await page.fill('#report','test failure'); await page.route('**/feedback/beta',route=>route.abort());
          await page.click('#review');await page.click('#send');await page.getByText('Report could not be submitted. Please try again later.',{exact:true}).waitFor();
          assert.deepEqual(await page.evaluate(()=>[localStorage.length,sessionStorage.length]),[0,0]);
        } finally {await browser.close()}})().catch(e=>{console.error(e);process.exit(1)});
        '''
        subprocess.run(['node','-e',script,self.website],check=True,timeout=55)
        self.assertEqual(len(self.items), 1)
        self.assertEqual(self.items[0]['labels'], ['beta-feedback'])
        for expected in ['screen goes blank','Version: 2.1beta','Build: Unknown','example excerpt']:
            self.assertIn(expected,self.items[0]['body'])
        self.assertNotIn('not approved',self.bodies[0])
