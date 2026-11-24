"""Project-specific WSGI dropbox. See docs/feedback.md before exposing it."""
import json
import os
import re
import time
from collections import deque
from http import HTTPStatus
from threading import Lock
from urllib.parse import urlsplit
from wsgiref.simple_server import WSGIRequestHandler, make_server

from .github import GitHubApp, UpstreamError

MAX_BODY = 64 * 1024
UNAVAILABLE = 'Report could not be submitted. Please try again later.'


def text(value, limit, multiline=False):
    if not isinstance(value, str) or not value.strip() or len(value.encode('utf-8')) > limit:
        raise ValueError
    if any((ord(c) < 32 and not (multiline and c in '\n\r\t')) or ord(c) == 127 for c in value):
        raise ValueError
    return value.replace('\r\n', '\n').replace('\r', '\n')


def block(value):
    # Every line is literal Markdown, including fencing, links and @mentions.
    return '\n'.join('    ' + line for line in value.split('\n'))


def issue(data, channel, allow_attachment, beta_context):
    if not isinstance(data, dict) or data.keys() - {'text', 'version', 'build', 'system', 'attachment'}:
        raise ValueError
    report = text(data.get('text'), 12000, True)
    version = text(data.get('version', 'Unknown'), 128)
    build = text(data.get('build', 'Unknown'), 128)
    body = ['One-way feedback; release identity is supplied by the client.',
            block(f'Channel: {channel}\nVersion: {version}\nBuild: {build}')]
    if channel == 'beta' and beta_context and 'Unknown' in (version, build):
        body += ['Current Beta under test (context only, not confirmed report identity):', block(beta_context)]
    body += ['Report:', block(report)]
    if 'system' in data:
        fields = data['system']
        if not isinstance(fields, dict) or fields.keys() != {'approved', 'platform'} or fields['approved'] is not True:
            raise ValueError
        body += ['System information (opt-in):', block('Platform: ' + text(fields['platform'], 128))]
    if 'attachment' in data:
        if not allow_attachment:
            raise ValueError
        body += ['User-selected text attachment:', block(text(data['attachment'], 8192, True))]
    body_text = '\n\n'.join(body)
    if len(body_text.encode()) > 65000:
        raise ValueError
    return {'title': f'{channel.capitalize()} feedback', 'body': body_text,
            'labels': [channel + '-feedback']}


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def valid_origin(origin):
    parsed = urlsplit(origin)
    return (parsed.username is None and parsed.password is None and parsed.hostname and
            origin == f'{parsed.scheme}://{parsed.netloc}' and
            (parsed.scheme == 'https' or (parsed.scheme == 'http' and
             parsed.hostname in {'localhost', '127.0.0.1', '::1'})) and
            not re.search(r'[\s*\\]', origin))


def make_app(create_issue, *, origins, beta=True, allow_attachment=False, beta_context='', quota=20):
    origins = frozenset(origins)
    if not all(valid_origin(x) for x in origins) or quota < 1:
        raise ValueError('Invalid feedback origin or quota')
    if beta_context:
        text(beta_context, 256)
    routes = {'/feedback/stable': 'stable'}
    if beta:
        routes['/feedback/beta'] = 'beta'
    recent, lock = deque(), Lock()

    def application(env, start):
        origin = env.get('HTTP_ORIGIN')
        headers = [('Cache-Control', 'no-store'), ('Vary', 'Origin'),
                   ('Content-Type', 'application/json'), ('X-Content-Type-Options', 'nosniff')]

        def reply(status, message):
            raw = json.dumps({'message': message}).encode() if message else b''
            start(f'{status} {HTTPStatus(status).phrase}', headers + [('Content-Length', str(len(raw)))])
            return [raw]

        if origin is not None:
            if origin not in origins:
                return reply(403, UNAVAILABLE)
            headers.append(('Access-Control-Allow-Origin', origin))
        channel = routes.get(env.get('PATH_INFO'))
        if not channel:
            return reply(404, UNAVAILABLE)
        if env['REQUEST_METHOD'] == 'OPTIONS':
            headers += [('Access-Control-Allow-Methods', 'POST'), ('Access-Control-Allow-Headers', 'Content-Type')]
            return reply(204, '')
        if env['REQUEST_METHOD'] != 'POST':
            headers.append(('Allow', 'POST, OPTIONS'))
            return reply(405, UNAVAILABLE)
        if env.get('CONTENT_TYPE', '').split(';', 1)[0].strip().lower() != 'application/json':
            return reply(415, UNAVAILABLE)
        length = env.get('CONTENT_LENGTH', '')
        if not re.fullmatch('[0-9]{1,9}', length) or env.get('HTTP_TRANSFER_ENCODING'):
            return reply(400, UNAVAILABLE)
        if int(length) > MAX_BODY:
            return reply(413, UNAVAILABLE)
        try:
            raw = env['wsgi.input'].read(int(length))
            if len(raw) != int(length):
                raise ValueError
            data = json.loads(raw.decode('utf-8'), object_pairs_hook=unique)
            payload = issue(data, channel, allow_attachment, beta_context)
        except (ValueError, RecursionError, OSError):
            return reply(400, UNAVAILABLE)
        with lock:
            now = time.monotonic()
            while recent and recent[0] <= now - 60:
                recent.popleft()
            if len(recent) >= quota:
                headers.append(('Retry-After', '60'))
                return reply(429, UNAVAILABLE)
            recent.append(now)
        try:
            create_issue(payload)
        except UpstreamError:
            return reply(503, UNAVAILABLE)
        return reply(201, 'Feedback received.')
    return application


def factory():
    def flag(name, default):
        value = os.environ.get(name, default)
        if value not in {'yes', 'no'}:
            raise ValueError('Expected yes or no for ' + name)
        return value == 'yes'

    app = GitHubApp(os.environ['FEEDBACK_REPOSITORY'], os.environ['FEEDBACK_CLIENT_ID'],
                    os.environ['FEEDBACK_INSTALLATION_ID'], os.environ['FEEDBACK_KEY_FILE'])
    return make_app(app.create_issue, origins=os.environ['FEEDBACK_ORIGINS'].split(),
                    beta=flag('FEEDBACK_BETA', 'yes'), allow_attachment=flag('FEEDBACK_TEXT_ATTACHMENT', 'no'),
                    beta_context=os.environ.get('FEEDBACK_BETA_CONTEXT', ''),
                    quota=int(os.environ.get('FEEDBACK_QUOTA', '20')))


class QuietHandler(WSGIRequestHandler):
    def log_message(self, format, *args):
        pass  # No identifiers, paths, or report contents in access logs.


if __name__ == '__main__':
    with make_server('127.0.0.1', 8765, factory(), handler_class=QuietHandler) as server:
        server.serve_forever()
