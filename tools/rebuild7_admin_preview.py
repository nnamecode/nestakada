"""Bounded local, view-only admin preview helper; never a production bootstrap."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import sys
import uuid
from pathlib import Path

ROOT = Path('/admin-private')
SCHEMA = 'estakada.r7-admin-preview-baseline-v1'


def require(value):
    if not value:
        raise RuntimeError('R7_ADMIN_PREVIEW_UNAVAILABLE')


def validate_runtime(env):
    run = env.get('ESTAKADA_ADMIN_PREVIEW_RUN', '')
    require(re.fullmatch('[0-9a-f]{32}', run) is not None)
    require(env.get('ESTAKADA_ADMIN_PREVIEW') == '1')
    require(env.get('ESTAKADA_LOCAL_RESTORE') == '1')
    require(env.get('ESTAKADA_DB_NAME') == 'estakada_r7_' + run)
    require(env.get('ESTAKADA_DB_USER') == 'app_migrator')
    require(env.get('ESTAKADA_PUBLIC_ORIGIN') == 'http://127.0.0.1:18085')
    require(env.get('ESTAKADA_ALLOWED_HOSTS') == 'localhost,127.0.0.1,testserver')
    return run


def private_read(name):
    require(name in {'django-secret', 'owner-password.txt', 'baseline.json'})
    directory = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=directory)
        try:
            before = os.fstat(fd)
            require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1)
            cap = 2_097_152 if name == 'baseline.json' else 96
            require(0 < before.st_size <= cap)
            raw = os.read(fd, cap + 1)
            after = os.fstat(fd)
            require(len(raw) == before.st_size and all(getattr(before, k) == getattr(after, k)
                    for k in ('st_dev', 'st_ino', 'st_mode', 'st_nlink', 'st_size', 'st_mtime_ns')))
        finally:
            os.close(fd)
    finally:
        os.close(directory)
    if name != 'baseline.json':
        require(re.fullmatch(b'[0-9a-f]{96}', raw) is not None)
    return raw


def baseline_valid(value, run):
    require(type(value) is dict and set(value) == {'schema', 'run', 'protected', 'audit_ids', 'audit'})
    require(value['schema'] == SCHEMA and value['run'] == run)
    require(all(type(value[k]) is str and re.fullmatch('[0-9a-f]{64}', value[k]) for k in ('protected', 'audit')))
    ids = value['audit_ids']
    require(type(ids) is list and len(ids) <= 10000 and len(set(ids)) == len(ids))
    require(all(type(x) is str and str(uuid.UUID(x)) == x for x in ids))
    return value


def digest_rows(model, fields=None, ids=None):
    from django.core.serializers.json import DjangoJSONEncoder
    fields = fields or [f.attname for f in model._meta.concrete_fields]
    rows = model._base_manager.all()
    if ids is not None:
        rows = rows.filter(pk__in=ids)
    digest = hashlib.sha256()
    for row in rows.order_by(model._meta.pk.name).values(*fields).iterator():
        digest.update(json.dumps(row, cls=DjangoJSONEncoder, sort_keys=True, separators=(',', ':')).encode())
        digest.update(b'\n')
    return digest.hexdigest()


def protected_digest():
    from django.apps import apps
    digest = hashlib.sha256()
    for model in sorted(apps.get_models(include_auto_created=True), key=lambda m: m._meta.label_lower):
        label = model._meta.label_lower
        if not model._meta.managed or model._meta.proxy or label in {'sessions.session', 'audit.auditevent'}:
            continue
        fields = [f.attname for f in model._meta.concrete_fields
                  if not (label == 'accounts.user' and f.name == 'last_login')]
        digest.update((label + ':' + digest_rows(model, fields) + '\n').encode())
    return digest.hexdigest()


def database_guard(run):
    from django.db import connection
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_database(), pg_get_userbyid(datdba), shobj_description(oid, 'pg_database') FROM pg_database WHERE datname=current_database()")
        require(cursor.fetchone() == ('estakada_r7_' + run, 'app_migrator', 'estakada.r7-local-restore:' + run))


def auth_smoke():
    from django.test import Client
    from urllib.parse import urlencode
    for headers in ({}, {'HTTP_X_ESTAKADA_CLIENT_IP': '127.0.0.1', 'HTTP_FORWARDED': 'for=127.0.0.1'}):
        invalid = Client(enforce_csrf_checks=True, HTTP_HOST='127.0.0.1', **headers)
        require(invalid.post('/manage/login/', '', content_type='application/x-www-form-urlencoded').status_code == 400)
    client = Client(enforce_csrf_checks=True, HTTP_HOST='127.0.0.1:18085', HTTP_ORIGIN='http://127.0.0.1:18085', HTTP_X_ESTAKADA_CLIENT_IP='127.0.0.1')
    require(client.get('/manage/pages/').status_code == 302)
    require(client.get('/manage/login/').status_code == 200)
    token = client.cookies['csrftoken'].value
    response = client.post('/manage/login/', urlencode({'username': 'nesadmin', 'password': private_read('owner-password.txt').decode(), 'csrfmiddlewaretoken': token}), content_type='application/x-www-form-urlencoded')
    require(response.status_code == 302 and response['Location'] == '/manage/pages/')
    require(client.get('/manage/pages/').status_code == 200)
    require(client.get('/manage/settings/').status_code == 200)
    response = client.post('/manage/logout/', urlencode({'csrfmiddlewaretoken': client.cookies['csrftoken'].value}), content_type='application/x-www-form-urlencoded')
    require(response.status_code == 302 and client.get('/manage/pages/').status_code == 302)


def ingress_auth_smoke(run):
    from http.client import HTTPConnection
    from http.cookies import SimpleCookie
    from html.parser import HTMLParser
    from urllib.parse import urlencode

    class CsrfForm(HTMLParser):
        token = None
        def handle_starttag(self, tag, attrs):
            fields = dict(attrs)
            if tag == 'input' and fields.get('name') == 'csrfmiddlewaretoken' and self.token is None:
                self.token = fields.get('value')

    cookies = {}
    origin = 'http://127.0.0.1:18085'
    def request(method, path, body=None, request_origin=origin):
        require(method in {'GET', 'POST'} and path in {'/manage/login/', '/manage/pages/', '/manage/settings/', '/manage/logout/'})
        headers = {'Host': '127.0.0.1:18085', 'Origin': request_origin, 'Referer': origin + '/manage/login/'}
        if cookies:
            headers['Cookie'] = '; '.join(k + '=' + v for k, v in cookies.items())
        if body is not None:
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
        connection = HTTPConnection('nestakada-r7-ingress-' + run, 8080, timeout=5)
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            raw = response.read(1_048_577)
            require(len(raw) <= 1_048_576)
            for key, value in response.getheaders():
                if key.lower() == 'set-cookie':
                    parsed = SimpleCookie(); parsed.load(value)
                    for name, morsel in parsed.items():
                        require(name in {'csrftoken', 'sessionid', 'messages'})
                        cookies[name] = morsel.value
            return response.status, response.getheader('Location'), raw.decode('utf-8')
        finally:
            connection.close()

    def csrf_form(body):
        parser = CsrfForm(); parser.feed(body)
        require(type(parser.token) is str and re.fullmatch('[A-Za-z0-9]{64}', parser.token) is not None)
        return parser.token

    status, _, page = request('GET', '/manage/login/')
    require(status == 200 and cookies.get('csrftoken'))
    form = urlencode({'username': 'nesadmin', 'password': private_read('owner-password.txt').decode(), 'csrfmiddlewaretoken': csrf_form(page)})
    require(request('POST', '/manage/login/', form, 'http://invalid.example')[0] == 403)
    status, location, _ = request('POST', '/manage/login/', form)
    require(status == 302 and location == '/manage/pages/' and cookies.get('sessionid'))
    status, _, page = request('GET', '/manage/pages/')
    require(status == 200)
    token = csrf_form(page)
    require(request('GET', '/manage/settings/')[0] == 200)
    status, location, _ = request('POST', '/manage/logout/', urlencode({'csrfmiddlewaretoken': token}))
    require(status == 302 and location == '/manage/login/')
    status, location, _ = request('GET', '/manage/pages/')
    require(status == 302 and location == '/manage/login/')


def execute(mode):
    import django
    from django.db import transaction
    run = validate_runtime(os.environ)
    django.setup()
    database_guard(run)
    from modules.accounts.models import User, StaffRole
    from modules.audit.models import AuditEvent, Action
    if mode == 'prepare':
        with transaction.atomic():
            require(User.objects.filter(role=StaffRole.OWNER, is_active=True).count() == 1)
            owner = User.objects.select_for_update().get(username='nesadmin', role=StaffRole.OWNER, is_active=True, is_staff=True, is_superuser=True)
            owner.set_password(private_read('owner-password.txt').decode())
            owner.save(update_fields=('password',))
            ids = [str(x) for x in AuditEvent.objects.order_by('pk').values_list('pk', flat=True)]
            value = baseline_valid({'schema': SCHEMA, 'run': run, 'protected': protected_digest(), 'audit_ids': ids, 'audit': digest_rows(AuditEvent)}, run)
            raw = (json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n').encode()
            require(len(raw) <= 2_097_152)
            directory = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                fd = os.open('baseline.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
                try:
                    with os.fdopen(fd, 'wb') as stream:
                        stream.write(raw); stream.flush(); os.fsync(stream.fileno())
                    os.fsync(directory)
                except Exception:
                    raise RuntimeError('R7_ADMIN_PREVIEW_UNAVAILABLE') from None
            finally:
                os.close(directory)
        auth_smoke()
    if mode == 'http-smoke':
        ingress_auth_smoke(run)
    value = baseline_valid(json.loads(private_read('baseline.json')), run)
    require(protected_digest() == value['protected'])
    require(AuditEvent.objects.filter(pk__in=value['audit_ids']).count() == len(value['audit_ids']))
    require(digest_rows(AuditEvent, ids=value['audit_ids']) == value['audit'])
    for event in AuditEvent.objects.exclude(pk__in=value['audit_ids']).iterator():
        require(event.action in {Action.AUTH_LOGIN_SUCCEEDED, Action.AUTH_LOGIN_FAILED, Action.AUTH_LOGOUT})
        event.full_clean()
    print('R7_ADMIN_PREVIEW_' + mode.upper().replace('-', '_') + '_OK')


if __name__ == '__main__':
    try:
        require(len(sys.argv) == 2 and sys.argv[1] in {'prepare', 'verify', 'http-smoke'})
        execute(sys.argv[1])
    except Exception:
        raise SystemExit('R7_ADMIN_PREVIEW_UNAVAILABLE') from None
