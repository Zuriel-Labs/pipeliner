"""Exercise the public WSGI boundary; never contact github.com."""
import io
import json
import unittest

from feedback.server import make_app


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.issues = []
        self.app = make_app(self.issues.append, origins={'https://form.example'})

    def request(self, data, **overrides):
        raw = json.dumps(data).encode()
        env = dict(REQUEST_METHOD='POST', PATH_INFO='/feedback/stable',
                   CONTENT_TYPE='application/json', CONTENT_LENGTH=str(len(raw)),
                   HTTP_ORIGIN='https://form.example', **{'wsgi.input': io.BytesIO(raw)})
        env.update(overrides)
        response = []
        body = b''.join(self.app(env, lambda s, h: response.extend((s, dict(h)))))
        return int(response[0].split()[0]), response[1], body

    def test_dropbox_accepts_only_origin_label_and_records_unknown(self):
        status, _, _ = self.request({'text': 'Something unexpected happened'})
        self.assertEqual(status, 201)
        self.assertEqual(self.issues[0]['labels'], ['stable-feedback'])
        self.assertIn('Version: Unknown', self.issues[0]['body'])
        self.assertIn('Build: Unknown', self.issues[0]['body'])

    def test_private_metadata_and_unapproved_inputs_never_reach_github(self):
        for extra in ({'email':'x'}, {'ip':'x'}, {'labels':['alpha']}, {'channel':'beta'},
                      {'system': {'platform':'x'}}, {'system':{'approved':1,'platform':'x'}},
                      {'system':{'approved':True,'platform':'x','cpu':'x'}}, {'attachment':'secret'},
                      {'version':'two\nlines'}, {'build':None}, {'text':'\ud800'}, {'text':'a'*12001}):
            with self.subTest(keys=extra.keys()):
                self.assertEqual(self.request({'text':'ok', **extra})[0], 400)
        self.assertEqual(self.issues, [])

    def test_boundaries_and_browser_origin(self):
        for changes, expected in [({'HTTP_ORIGIN':'null'},403), ({'HTTP_ORIGIN':'https://other.example'},403),
                                  ({'PATH_INFO':'/feedback/alpha'},404), ({'REQUEST_METHOD':'GET'},405),
                                  ({'CONTENT_TYPE':'text/plain'},415), ({'CONTENT_LENGTH':'65537'},413),
                                  ({'HTTP_TRANSFER_ENCODING':'chunked'},400), ({'CONTENT_LENGTH':''},400),
                                  ({'wsgi.input':io.BytesIO(b'{')},400)]:
            self.assertEqual(self.request({'text':'x'}, **changes)[0], expected)
        status, headers, _ = self.request({}, REQUEST_METHOD='OPTIONS')
        self.assertEqual(status, 204)
        self.assertEqual(headers['Access-Control-Allow-Origin'], 'https://form.example')
        self.assertEqual(self.issues, [])

    def test_duplicate_keys_rejected(self):
        raw = b'{"text":"first","text":"second"}'
        self.assertEqual(self.request({}, CONTENT_LENGTH=str(len(raw)), **{'wsgi.input':io.BytesIO(raw)})[0], 400)

    def test_no_beta_and_rolling_quota(self):
        self.app = make_app(self.issues.append, origins={'https://form.example'}, beta=False, quota=1)
        self.assertEqual(self.request({'text':'ok'}, PATH_INFO='/feedback/beta')[0], 404)
        self.assertEqual(self.request({'text':'ok'})[0], 201)
        self.assertEqual(self.request({'text':'ok'})[0], 429)
        self.assertEqual(len(self.issues), 1)

    def test_beta_context_is_not_inferred_identity_and_text_is_literal(self):
        self.app = make_app(self.issues.append, origins={'https://form.example'}, beta_context='2.0b3',
                            allow_attachment=True)
        self.assertEqual(self.request({'text':'one\n```\n@somebody','attachment':'abc',
                                       'system':{'approved':True,'platform':'test-platform'}},
                                      PATH_INFO='/feedback/beta')[0], 201)
        item = self.issues.pop()
        self.assertEqual(item['labels'], ['beta-feedback'])
        for expected in ['Version: Unknown','Build: Unknown','not confirmed report identity','2.0b3',
                         '    @somebody','    abc','Platform: test-platform']:
            self.assertIn(expected, item['body'])
        self.assertEqual(self.request({'text':'ok','version':'v2','build':'abcd'}, PATH_INFO='/feedback/beta')[0], 201)
        self.assertNotIn('2.0b3', self.issues[0]['body'])
