"""Disposable PostgreSQL/browser fixture; never a production entry point.

Run only in the reviewed FULL runtime package on its unpublished internal network.
It uses normal login, CSRF, Save and public projection; no authentication bypass.
"""
from __future__ import annotations

import json
import os
import signal
import sys
from pathlib import Path
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server


def main() -> None:
    expected = {
        "ESTAKADA_FULL_EDITOR_FIXTURE": "1",
        "DJANGO_SETTINGS_MODULE": "config.settings.core18_runtime",
        "ESTAKADA_CORE18_SYNTHETIC_RUNTIME": "1",
        "ESTAKADA_TEST_RUNTIME": "1",
        "ESTAKADA_TEST_DB_HOST": "core18-db",
        "ESTAKADA_TEST_DB_NAME": "estakada_core18_test",
        "ESTAKADA_DB_NAME": "postgres",
    }
    if any(os.environ.get(key) != value for key, value in expected.items()):
        raise RuntimeError("FULL_EDITOR_FIXTURE_CONTEXT")

    sys.path.insert(0, "/project/src")

    import django
    django.setup()
    from django.conf import settings
    from django.contrib.staticfiles.handlers import StaticFilesHandler
    from django.core.wsgi import get_wsgi_application
    from django.test.runner import DiscoverRunner
    from modules.accounts.api import StaffRole
    from modules.accounts.models import User
    from modules.pages.content import canonical_payload_hash, validate_payload
    from modules.pages.rich_format import normalize_rich_source
    from modules.pages.models import Page, PageContent, PageGrant, PageKind
    from modules.pages.tests.test_public_http import PublicHttpFixture, _payload
    from django.utils import timezone

    # These settings are process-local to this synthetic, unpublished listener.
    settings.ALLOWED_HOSTS = ["full-rich-app", "localhost"]
    settings.CSRF_TRUSTED_ORIGINS = ["http://full-rich-app:8000"]
    settings.SESSION_COOKIE_SECURE = False
    settings.CSRF_COOKIE_SECURE = False
    runner = DiscoverRunner(verbosity=0, interactive=False)
    databases = runner.setup_databases()
    server = None
    try:
        fixture = PublicHttpFixture()
        fixture.make_base()
        fixture.owner.set_password("full-rich-synthetic-only")
        fixture.owner.save(update_fields=["password"])
        employee = User.objects.create_user(username="full-rich-staff", role=StaffRole.EMPLOYEE,
                                           password="full-rich-synthetic-only")
        catalog = Page.objects.get(kind=PageKind.ARTICLES_CATALOG)
        catalog_payload = _payload(PageKind.ARTICLES_CATALOG)
        PageContent.objects.create(page=catalog, current_payload=catalog_payload,
                                   current_hash=canonical_payload_hash(catalog_payload),
                                   current_author=fixture.owner, current_created_at=timezone.now())
        page = fixture.make_page(PageKind.ARTICLE, target="/articles/full-rich-fixture/")
        page.parent = catalog
        page.save(update_fields=["parent"])
        content = PageContent.objects.get(page=page)
        value = content.current_payload
        value["fields"]["intro"] = '<p><span data-es-fg="#123456" data-es-size="24">Initial styled text</span></p>'
        value["fields"]["body"] = (
            '<p>CANARY selected text.</p><p>Second paragraph.</p><h1>Protected heading</h1>'
            '<table><caption>Complex caption</caption><tbody><tr><th scope="row" rowspan="2">Merged</th>'
            '<td>A &amp; B</td></tr><tr><td>Other cell</td></tr></tbody></table>'
        )
        validate_payload(value, page.kind)
        content.current_payload = value
        content.current_hash = canonical_payload_hash(value)
        content.save(update_fields=["current_payload", "current_hash"])
        PageGrant.objects.create(staff=employee, page=page, groups=["text"])

        action_page = fixture.make_page(PageKind.ACTIONS, target="/full-rich-actions/")
        action_content = PageContent.objects.get(page=action_page)
        action_value = action_content.current_payload
        action_value["fields"]["actions"] = [{
            "title": "Fixture action", "body": "<p>Action body canary</p>",
            "internal_url": "/articles/full-rich-fixture/",
        }]
        validate_payload(action_value, action_page.kind)
        action_content.current_payload = action_value
        action_content.current_hash = canonical_payload_hash(action_value)
        action_content.save(update_fields=["current_payload", "current_hash"])
        from django.test import Client
        preflight = Client().get("/articles/full-rich-fixture/", HTTP_HOST="full-rich-app",
                                 HTTP_X_ESTAKADA_REQUEST_TARGET="/articles/full-rich-fixture/")
        if preflight.status_code != 200:
            raise RuntimeError("FULL_EDITOR_FIXTURE_PUBLIC_PROJECTION")
        data = json.dumps({
            "editor": f"/manage/pages/{page.pk}/", "public": "/articles/full-rich-fixture/",
            "actionsEditor": f"/manage/pages/{action_page.pk}/",
            "owner": "nesadmin", "employee": "full-rich-staff",
            "attributeProbe": normalize_rich_source('<p><a href="/articles/" title="&lt;Title&gt; &amp; &quot;quote&quot;">Probe&nbsp;</a></p>'),
        }).encode()
        checks_path = Path('/full-rich-checks/full_editor.tests.bundle.js')
        if not checks_path.is_file() or checks_path.is_symlink() or not 1 <= checks_path.stat().st_size <= 4_194_304:
            raise RuntimeError("FULL_EDITOR_FIXTURE_CHECKS")
        checks_source = checks_path.read_bytes()
        application = StaticFilesHandler(get_wsgi_application())

        def ingress(environ, start_response):
            if environ.get("PATH_INFO") == "/__full-rich-checks.mjs":
                if environ.get("REQUEST_METHOD") != "GET":
                    start_response("405 Method Not Allowed", [("Content-Length", "0")])
                    return [b""]
                start_response("200 OK", [("Content-Type", "application/javascript; charset=utf-8"),
                                           ("X-Content-Type-Options", "nosniff"),
                                           ("Cache-Control", "no-store"),
                                           ("Content-Length", str(len(checks_source)))])
                return [checks_source]
            if environ.get("PATH_INFO") == "/__full-rich-fixture/":
                if environ.get("REQUEST_METHOD") != "GET":
                    start_response("405 Method Not Allowed", [("Content-Length", "0")])
                    return [b""]
                start_response("200 OK", [("Content-Type", "application/json"),
                                           ("Cache-Control", "no-store"),
                                           ("Content-Length", str(len(data)))])
                return [data]
            # Stand-in for the trusted proxy, restricted to this isolated fixture.
            environ["HTTP_X_ESTAKADA_CLIENT_IP"] = "127.0.0.1"
            target = environ.get("PATH_INFO", "/")
            if environ.get("QUERY_STRING"):
                target += "?" + environ["QUERY_STRING"]
            environ["HTTP_X_ESTAKADA_REQUEST_TARGET"] = target
            return application(environ, start_response)

        class QuietHandler(WSGIRequestHandler):
            def log_message(self, format, *args):
                pass  # No credentials, source bodies or request data in output.

        class ThreadedServer(ThreadingMixIn, WSGIServer):
            daemon_threads = True

        def stop(signum, frame):
            raise KeyboardInterrupt()

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        server = make_server("0.0.0.0", 8000, ingress, server_class=ThreadedServer,
                             handler_class=QuietHandler)
        print("FULL_EDITOR_FIXTURE_READY", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    finally:
        if server is not None:
            server.server_close()
        runner.teardown_databases(databases)
        print("FULL_EDITOR_FIXTURE_DATABASE_REMOVED", flush=True)


if __name__ == "__main__":
    main()
