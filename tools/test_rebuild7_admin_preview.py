import os
import runpy
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import rebuild7_admin_preview as admin

RUN = '1' * 32
ENV = {'ESTAKADA_ADMIN_PREVIEW_RUN': RUN, 'ESTAKADA_ADMIN_PREVIEW': '1',
       'ESTAKADA_LOCAL_RESTORE': '1', 'ESTAKADA_DB_NAME': 'estakada_r7_' + RUN,
       'ESTAKADA_DB_USER': 'app_migrator', 'ESTAKADA_PUBLIC_ORIGIN': 'http://127.0.0.1:18085',
       'ESTAKADA_ALLOWED_HOSTS': 'localhost,127.0.0.1,testserver'}


class Boundaries(unittest.TestCase):
    def test_exact_runtime(self):
        self.assertEqual(admin.validate_runtime(ENV), RUN)

    def test_database_and_run_must_match(self):
        for db in ('estakada_rb5_home_preview', 'estakada_r7_capture_' + RUN, 'estakada_r7_' + '2' * 32):
            with self.subTest(db=db), self.assertRaises(RuntimeError):
                admin.validate_runtime({**ENV, 'ESTAKADA_DB_NAME': db})

    def test_all_runtime_guards_fail_closed(self):
        for key in ENV:
            for value in ('', 'foreign'):
                with self.subTest(key=key, value=value), self.assertRaises(RuntimeError):
                    admin.validate_runtime({**ENV, key: value})

    def test_bounded_regular_secret(self):
        with tempfile.TemporaryDirectory() as root, patch.object(admin, 'ROOT', Path(root)):
            path = Path(root) / 'django-secret'
            path.write_bytes(b'a' * 96)
            self.assertEqual(admin.private_read('django-secret'), b'a' * 96)
            for bad in (b'a' * 97, b'a' * 95, b'z' * 96, b''):
                path.write_bytes(bad)
                with self.assertRaises(RuntimeError):
                    admin.private_read('django-secret')
            with self.assertRaises(RuntimeError):
                admin.private_read('../django-secret')

    def test_symlink_and_hardlink_rejected(self):
        with tempfile.TemporaryDirectory() as root, patch.object(admin, 'ROOT', Path(root)):
            source = Path(root) / 'source'
            source.write_bytes(b'a' * 96)
            target = Path(root) / 'django-secret'
            target.symlink_to(source)
            with self.assertRaises(OSError):
                admin.private_read('django-secret')
            target.unlink()
            os.link(source, target)
            with self.assertRaises(RuntimeError):
                admin.private_read('django-secret')

    def test_baseline_shape_and_identity(self):
        value = {'schema': admin.SCHEMA, 'run': RUN, 'protected': 'a' * 64, 'audit': 'b' * 64,
                 'audit_ids': ['11111111-1111-4111-8111-111111111111']}
        self.assertIs(admin.baseline_valid(value, RUN), value)
        for key, bad in (('schema', 'other'), ('run', '2' * 32), ('protected', 'a'),
                         ('audit_ids', ['bad']), ('audit_ids', value['audit_ids'] * 2)):
            candidate = {**value, key: bad}
            with self.subTest(key=key), self.assertRaises((RuntimeError, ValueError)):
                admin.baseline_valid(candidate, RUN)
        with self.assertRaises(RuntimeError):
            admin.baseline_valid({**value, 'extra': 1}, RUN)
        with self.assertRaises(RuntimeError):
            admin.baseline_valid({'schema': admin.SCHEMA}, RUN)

    def test_auto_created_permission_rows_are_protected_via_unfiltered_manager(self):
        from django.apps import apps
        class Rows:
            def __init__(self, value): self.rows = [value]; self.keys = list(value)
            def all(self): return self
            def order_by(self, _key): return self
            def values(self, *keys): self.keys = keys; return self
            def iterator(self): return iter([{k: row[k] for k in self.keys} for row in self.rows])
        def model(label, rows):
            fields = [types.SimpleNamespace(attname=k, name=k) for k in rows.rows[0]]
            return types.SimpleNamespace(_meta=types.SimpleNamespace(label_lower=label, managed=True, proxy=False,
                   pk=types.SimpleNamespace(name='id'), concrete_fields=fields), _base_manager=rows)
        rows = Rows({'id': 1, 'user_id': 2, 'group_id': 3})
        users = Rows({'id': 2, 'password': 'unchanged', 'last_login': 'before'})
        ignored = Rows({'id': 3, 'value': 'before'})
        through = model('accounts.user_groups', rows)
        ordinary = [model('accounts.user', users), model('audit.auditevent', ignored), model('sessions.session', ignored)]
        def models(include_auto_created=False): return ordinary + ([through] if include_auto_created else [])
        with patch.object(apps, 'get_models', side_effect=models) as get_models:
            before = admin.protected_digest()
            get_models.assert_called_once_with(include_auto_created=True)
            users.rows[0]['last_login'] = 'after'
            ignored.rows[0]['value'] = 'after'
            self.assertEqual(admin.protected_digest(), before)
            rows.rows[0]['group_id'] = 4
            self.assertNotEqual(admin.protected_digest(), before)

    def test_local_settings_signing_secret_never_exported_to_environment(self):
        mock_settings = types.ModuleType('config.settings.local_restore')
        mock_settings.DATABASES = {'default': {'OPTIONS': {'options': 'read-only'}}}
        with patch.dict(os.environ, ENV, clear=True), patch.dict(sys.modules, {'config.settings.local_restore': mock_settings}), patch.object(admin, 'private_read', return_value=b'a' * 96):
            settings = runpy.run_path(str(Path(__file__).with_name('rebuild7_admin_preview_settings.py')))
            self.assertEqual(settings['SECRET_KEY'], 'a' * 96)
            self.assertNotEqual(os.environ['ESTAKADA_DJANGO_SECRET'], settings['SECRET_KEY'])
            self.assertFalse(settings['CSRF_COOKIE_SECURE'])
            self.assertFalse(settings['SESSION_COOKIE_SECURE'])
            self.assertFalse(settings['SERVICE_REQUESTS_ENABLED'])


if __name__ == '__main__':
    result = unittest.TestResult()
    unittest.defaultTestLoader.loadTestsFromTestCase(Boundaries).run(result)
    if result.testsRun != 8 or not result.wasSuccessful():
        raise SystemExit('R7_ADMIN_PREVIEW_DIAGNOSTICS_UNAVAILABLE')
    print('R7_ADMIN_PREVIEW_DIAGNOSTICS_OK cases=8')
