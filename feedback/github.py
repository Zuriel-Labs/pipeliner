"""A narrow GitHub App client: one installation, repository and operation."""
import base64
import http.client
import json
import os
import re
import stat
import subprocess
import time
from pathlib import Path


class UpstreamError(Exception):
    """Safe to expose only a generic failure. Never include upstream response text."""


def encode(value):
    return base64.urlsafe_b64encode(value).rstrip(b'=')


class GitHubApp:
    def __init__(self, repository, client_id, installation_id, key_path, *, connection=None):
        if (not re.fullmatch(r'[A-Za-z0-9-]+/[A-Za-z0-9_.-]+', repository)
                or repository.split('/')[1] in {'.', '..'}
                or not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}', client_id)
                or not re.fullmatch(r'[1-9][0-9]*', installation_id)):
            raise ValueError('Invalid GitHub App configuration')
        self.key = Path(key_path)
        self.repository = repository
        self.installation = installation_id
        self.client_id = client_id
        self.connect = connection or (lambda: http.client.HTTPSConnection('api.github.com', timeout=10))

    def _jwt(self):
        try:
            mode = self.key.stat().st_mode
            if not stat.S_ISREG(mode) or (os.name == 'posix' and mode & 0o077):
                raise UpstreamError
            now = int(time.time())
            claims = {'iss': self.client_id, 'iat': now - 60, 'exp': now + 480}
            parts = [encode(b'{"alg":"RS256","typ":"JWT"}'), encode(json.dumps(claims).encode())]
            signed = subprocess.run(['openssl', 'dgst', '-sha256', '-sign', str(self.key),
                                     '-passin', 'pass:'], input=b'.'.join(parts),
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    check=True, timeout=5)
            return b'.'.join(parts + [encode(signed.stdout)]).decode('ascii')
        except (OSError, subprocess.SubprocessError):
            raise UpstreamError from None

    def _request(self, method, path, bearer, data=None):
        conn = self.connect()
        try:
            conn.request(method, path, body=json.dumps(data).encode() if data is not None else None, headers={
                'Content-Type': 'application/json', 'Accept': 'application/vnd.github+json',
                'Authorization': 'Bearer ' + bearer, 'User-Agent': 'pipeliner-feedback',
                'X-GitHub-Api-Version': '2026-03-10'})
            response = conn.getresponse()
            if response.status != (201 if method == 'POST' else 200):
                raise UpstreamError
            raw = response.read(131073)
            if len(raw) > 131072:
                raise UpstreamError
            obj = json.loads(raw)
            if not isinstance(obj, dict):
                raise UpstreamError
            return obj
        except (ValueError, OSError, http.client.HTTPException, RecursionError):
            raise UpstreamError from None
        finally:
            conn.close()

    def create_issue(self, payload):
        # Mint for this submission only. No PAT, token store, redirect or automatic retry.
        scoped = {'repositories': [self.repository.split('/')[1]], 'permissions': {'issues': 'write'}}
        token = self._request('POST', f'/app/installations/{self.installation}/access_tokens', self._jwt(), scoped).get('token')
        if not isinstance(token, str) or not re.fullmatch(r'[\x21-\x7e]+', token):
            raise UpstreamError
        path = f'/repos/{self.repository}/issues'
        created = self._request('POST', path, token, payload)
        number = created.get('number')
        if type(number) is not int or number < 1:
            raise UpstreamError
        saved = self._request('GET', f'{path}/{number}', token)
        labels = saved.get('labels')
        if (saved.get('number') != number or saved.get('body') != payload['body']
                or saved.get('title') != payload['title'] or not isinstance(labels, list)
                or len(labels) != 1 or not isinstance(labels[0], dict)
                or [labels[0].get('name')] != payload['labels']):
            raise UpstreamError
