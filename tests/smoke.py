#!/usr/bin/env python3
"""End-to-end smoke test for the Docker image. Needs only Docker and Python 3.

    docker build -t expedite-smoke . && python3 tests/smoke.py expedite-smoke

Anything after the image name is passed on to `docker run`.

Starts a throwaway container with its own empty volumes, drives the app over HTTP,
and removes the container afterwards. Exits non-zero if any check fails.
"""
import http.cookiejar
import re
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

PHP_ERROR = re.compile(r'Fatal error|Parse error|Uncaught|<b>(Warning|Notice|Deprecated)</b>|Internal Error')
MODULES = ['users/users', 'offices/offices', 'messages/messages', 'documents/documents', 'surveys/surveys',
           'templates/templates', 'support/support_requests', 'permissions/requested_urls']
failures = []


def docker(*args, check=True):
    r = subprocess.run(['docker', *args], capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(f'docker {args[0]} failed: {r.stderr.strip()}')
    return r


def check(name, ok, detail=''):
    print(('ok    ' if ok else 'FAIL  ') + name + ('' if ok else f'\n        {str(detail)[:300]!r}'))
    if not ok:
        failures.append(name)


class Response:
    def __init__(self, status, url, raw):
        self.status, self.url, self.raw = status, url, raw
        self.text = raw.decode('utf-8', 'replace')

    def __str__(self):
        text = re.sub(r'\s+', ' ', re.sub('<[^>]+>', ' ', self.text)).strip()
        return f'{self.status} {urllib.parse.urlsplit(self.url).path} {text}'

    @property
    def is_login(self):
        return 'data[User][password]' in self.text and '/users/login' in self.url

    @property
    def is_page(self):
        return self.status == 200 and not self.is_login and len(self.text) > 50 and not PHP_ERROR.search(self.text)

    @property
    def succeeded(self):
        return self.status == 200 and '"success":true' in self.text.replace(' ', '')


class Client:
    """One browser session."""

    def __init__(self, base):
        self.base = base
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def request(self, path, data=None, ajax=False, upload=None):
        headers = {'X-Requested-With': 'XMLHttpRequest'} if ajax else {}
        body = None
        if upload:
            field, filename, mimetype, content = upload
            body = (f'--smoke\r\nContent-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
                    f'Content-Type: {mimetype}\r\n\r\n').encode() + content + b'\r\n--smoke--\r\n'
            headers['Content-Type'] = 'multipart/form-data; boundary=smoke'
        elif data is not None:
            body = urllib.parse.urlencode(data).encode()
        try:
            r = self.opener.open(urllib.request.Request(self.base + path, data=body, headers=headers), timeout=30)
            return Response(r.status, r.geturl(), r.read())
        except urllib.error.HTTPError as e:
            return Response(e.code, e.geturl(), e.read())

    def app(self, path, *args, **kwargs):
        return self.request('/index.php/' + path, *args, **kwargs)

    def login(self, username, password):
        return self.app('users/login', {'data[User][username]': username, 'data[User][password]': password})


def fields(model, **values):
    return {f'data[{model}][{k}]': v for k, v in values.items()}


def png():
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(b'\0\xff\0\0')) + chunk(b'IEND', b''))


def run(container, base):
    def sql(query):
        return docker('exec', container, 'sqlite3', '/data/expedite.sqlite', query).stdout.strip()

    def cake(*args):
        return docker('exec', container, 'app/Console/cake', *args, check=False)

    anonymous, admin = Client(base), Client(base)

    # Login
    r = anonymous.request('/')
    check('home page asks for a login', r.is_login, r)
    r = admin.login('expedite', 'wrong')
    check('wrong password is rejected', r.is_login and 'Invalid username or password' in r.text, r)
    home = admin.login('expedite', 'expedite')
    check('seeded user can log in', home.is_page, home)

    assets = sorted(set(re.findall(r'(?:src|href)="(/[^"]+\.(?:js|css|ico))"', home.text)))
    missing = [a for a in assets if admin.request(a).status != 200 or admin.request(a).text.startswith('<!DOCTYPE')]
    check('every script and stylesheet on the page loads', len(assets) > 5 and not missing, missing or assets)

    # Every module
    for m in MODULES:
        r = admin.app(m)
        check(f'{m} list', r.is_page, r)
        r = admin.app(m + '/add', ajax=True)
        check(f'{m} add form', r.is_page, r)
    for m in ['users/users', 'offices/offices', 'surveys/surveys']:
        r = admin.app(m + '/view/1')
        check(f'{m} view', r.is_page, r)

    # Create, validate, search, update, delete
    office = fields('Office', address='1 Smoke St', city='Smokeville', state='CA', zip='90001', phone='5550000')
    r = admin.app('offices/offices/add.json', office, ajax=True)
    check('office is created', r.succeeded, r)
    r = admin.app('offices/offices/add.json', office, ajax=True)
    check('duplicate office is rejected', 'City Already has an Office' in r.text, r)
    r = admin.app('offices/offices/index/1/10/Smoke')
    check('office is found by search', r.is_page and 'Smokeville' in r.text, r)
    r = admin.app('offices/offices/view/2.json', fields('Office', id=2, address='2 Smoke St'), ajax=True)
    check('office is updated', r.succeeded and sql('select address from offices where id=2') == '2 Smoke St', r)
    r = admin.app('offices/offices/delete/2.json', {}, ajax=True)
    check('office is deleted', r.succeeded and sql('select count(*) from offices where id=2') == '0', r)
    r = admin.app('templates/templates/add.json',
                  fields('Template', template_type_id=1, name='SmokeT', body='<p>x</p>'), ajax=True)
    check('template is created', r.succeeded, r)
    r = admin.app('templates/templates/view/1')
    check('template is shown', r.is_page and 'SmokeT' in r.text, r)
    r = admin.app('support/support_requests/add.json', fields(
        'SupportRequest', support_request_type_id=1, support_request_status_id=1, requested_user_id=1,
        type_of_action='x', title='SmokeS', description='d'), ajax=True)
    check('support request is created', r.succeeded, r)
    r = admin.app('support/support_requests/view/1')
    check('support request is shown', r.is_page and 'SmokeS' in r.text, r)

    # Uploads: downloadable through the app, never directly and never executed
    r = admin.app('users/users/upload_image/1', ajax=True, upload=('data[User][image]', 'p.png', 'image/png', png()))
    check('user image is uploaded', r.status == 200 and sql('select image from users where id=1').endswith('.png'), r)
    script = b'<?php echo "ran:", 6*7;'
    r = admin.app('documents/documents/add.json', ajax=True,
                  upload=('data[Document][File]', 'calc.php', 'text/plain', script))
    stored = sql("select filename from documents where description='calc.php'")
    check('document is uploaded', r.succeeded and stored, r)
    r = admin.app('documents/documents/view/' + stored)
    check('document downloads unchanged', r.raw == script, r)
    r = anonymous.app('documents/documents/view/' + stored)
    check('document download needs a login', r.is_login, r)
    for prefix in ['/plugins/Documents/Storage/', '/../../plugins/Documents/Storage/',
                   '/..%2f..%2fplugins/Documents/Storage/']:
        r = anonymous.request(prefix + stored)
        check(f'uploaded script is out of reach at {prefix}', 'ran:42' not in r.text and script not in r.raw, r)
    for path, marker in [('/expedite.sql', 'CREATE TABLE'), ('/composer.lock', 'content-hash'),
                         ('/docker-entrypoint.sh', 'sqlite3'), ('/app/Console/cake', '#!/usr/bin/env')]:
        r = anonymous.request(path)
        check(f'{path} is not served', r.is_login or (r.status == 404 and marker not in r.text), r)

    # Permissions of a user who is not a superuser
    r = admin.app('users/users/add.json', fields(
        'User', username='smoke', password='secret', change_password=1, first_name='Smoke', last_name='User',
        email='smoke@example.com'), ajax=True)
    check('user is created', r.succeeded, r)
    user = Client(base)
    r = user.login('smoke', 'secret')
    check('new user can log in', r.is_page, r)
    r = user.app('offices/offices/add.json', office, ajax=True)
    check('user without permission cannot add an office', '"permission":false' in r.text, r)
    sql("insert into requested_urls (user_group_id, controller, action) values (null, 'offices', 'add')")
    r = user.app('offices/offices/add.json', office, ajax=True)
    check('user with permission can add an office', r.succeeded, r)

    # Console
    r = cake('setup')
    check('console: setup runs', r.returncode == 0, r.stdout + r.stderr)
    r = Client(base).login('admin', 'admin')
    check('console: setup created a working admin', r.is_page, r)
    docker('exec', container, 'sh', '-c', 'echo x > plugins/Documents/Storage/orphan.txt')
    r = cake('documents', 'clean')
    left = docker('exec', container, 'ls', 'plugins/Documents/Storage').stdout
    check('console: documents clean removes only orphans',
          r.returncode == 0 and 'orphan.txt' not in left and stored in left, r.stdout + r.stderr + left)
    r = cake('messages', 'deploy')
    check('console: messages deploy runs', r.returncode == 0, r.stdout + r.stderr)

    # Errors
    r = admin.app('users/users/logout')
    check('logout returns to the login page', r.is_login, r)
    log = docker('exec', container, 'sh', '-c', 'cat app/tmp/logs/error.log app/tmp/logs/debug.log 2>/dev/null',
                 check=False).stdout
    php = [l for l in log.splitlines() + docker('logs', container).stderr.splitlines()
           if re.search(r'(Warning|Notice|Deprecated|Fatal|Parse)\b.*( in |\()', l)]
    check('no PHP errors in the logs', not php, '\n'.join(php))


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    container = docker('run', '-d', '-p', '127.0.0.1::7070', *sys.argv[2:], sys.argv[1]).stdout.strip()
    try:
        base = 'http://' + docker('port', container, '7070/tcp').stdout.split()[0]
        deadline = time.time() + 60
        while True:
            try:
                urllib.request.urlopen(base, timeout=5)
                break
            except (urllib.error.URLError, ConnectionError) as e:
                if time.time() > deadline:
                    sys.exit(f'the app did not start: {e}\n' + docker('logs', container).stderr)
                time.sleep(0.2)
        run(container, base)
    finally:
        docker('rm', '-fv', container, check=False)
    print(f'\n{len(failures)} failed' if failures else '\nall passed')
    sys.exit(bool(failures))


if __name__ == '__main__':
    main()
