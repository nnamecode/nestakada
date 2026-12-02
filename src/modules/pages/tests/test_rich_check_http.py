from __future__ import annotations

import copy
from urllib.parse import urlencode

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from modules.accounts.api import SESSION_GENERATION_KEY, StaffRole
from modules.audit.api import AuditEvent

from ..content import canonical_payload_hash
from ..models import Page, PageContent, PageGrant, PageKind, Route, RouteMode


class RichSourceHttpTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model()
        cls.owner = users.objects.create_superuser(username="nesadmin", password=None)
        cls.employee = users.objects.create_user(username="source-staff", role=StaffRole.EMPLOYEE,
                                               password=None)
        cls.page = Page.objects.create(name="Source service", kind=PageKind.SERVICE_DETAIL,
                                       position=1, is_published=True)
        Route.objects.create(page=cls.page, target="/source-service/", mode=RouteMode.PRIMARY,
                             outcome=PageKind.SERVICE_DETAIL)
        cls.initial = {
            "schema": "estakada.page-content", "schema_version": 1,
            "kind": PageKind.SERVICE_DETAIL,
            "fields": {
                "seo": {"title": "Source", "description": "", "allow_index": True},
                "heading": {"h1": "Heading"}, "intro": "<p>Intro</p>",
                "body": "<h1>Protected rich heading</h1><p>Body</p>",
                "price_rows": {"columns": [], "rows": []},
                "media": {"hero": None, "body": [], "works": []},
            },
        }
        PageContent.objects.create(page=cls.page, generation=1, current_payload=cls.initial,
                                   current_hash=canonical_payload_hash(cls.initial),
                                   current_author=cls.owner, current_created_at=timezone.now())
        PageGrant.objects.create(staff=cls.employee, page=cls.page, groups=["text"])

    def client_for(self, actor):
        client = Client(enforce_csrf_checks=True)
        client.force_login(actor)
        session = client.session
        session[SESSION_GENERATION_KEY] = actor.generation
        session.save()
        client.get(reverse("manage-page-editor", args=(self.page.pk,)))
        return client

    def data(self, client, source, field="rich.body"):
        return {
            "csrfmiddlewaretoken": client.cookies["csrftoken"].value,
            "field": field, "source": source, "base_generation": "1",
            "base_current_hash": canonical_payload_hash(self.initial),
        }

    def post(self, client, data):
        return client.post(reverse("manage-rich-check", args=(self.page.pk,)),
                           data=urlencode(data), content_type="application/x-www-form-urlencoded")

    def test_owner_normalization_is_read_only_and_returns_closed_carrier(self):
        client = self.client_for(self.owner)
        before = copy.deepcopy(PageContent.objects.values().get(page=self.page))
        events = AuditEvent.objects.count()
        response = self.post(client, self.data(client, '<h1>Heading</h1><p style="text-align: center"><b>Text</b></p>'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"canonical": '<h1>Heading</h1><p data-es-align="center"><strong>Text</strong></p>',
                                           "normalized": True})
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(PageContent.objects.values().get(page=self.page), before)
        self.assertEqual(AuditEvent.objects.count(), events)

    def test_already_canonical_source_is_not_silently_rewritten(self):
        client = self.client_for(self.owner)
        source = '<p><span data-es-fg="#aabbcc" data-es-size="16.5">Text</span></p>'
        response = self.post(client, self.data(client, source))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"canonical": source, "normalized": False})

    def test_active_unknown_and_ambiguous_source_is_never_returned(self):
        client = self.client_for(self.owner)
        for source in ('<script>alert(1)</script>', '<p onclick="x()">Text</p>',
                       '<p style="color:var(--x)">Text</p>', '<p class="x">Text</p>',
                       '<p style="color:#aabbcc;color:#ddeeff">Text</p>',
                       '<p><b>Unclosed</p>', '<table><tr><td>Repaired</td></tr></table>'):
            with self.subTest(source=source):
                response = self.post(client, self.data(client, source))
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {"code": "INVALID_RICH_SOURCE"})

    def test_stale_basis_and_unknown_field_cannot_get_candidate(self):
        client = self.client_for(self.owner)
        data = self.data(client, "<p>Text</p>")
        data["base_generation"] = "01"
        self.assertEqual(self.post(client, data).status_code, 409)
        data = self.data(client, "<p>Text</p>", "heading.h1")
        self.assertEqual(self.post(client, data).status_code, 403)

    def test_csrf_required_and_duplicate_wire_rejected(self):
        client = self.client_for(self.owner)
        data = self.data(client, "<p>Text</p>")
        without_csrf = dict(data)
        without_csrf.pop("csrfmiddlewaretoken")
        self.assertEqual(self.post(client, without_csrf).status_code, 403)
        response = client.post(reverse("manage-rich-check", args=(self.page.pk,)),
                               data=urlencode(data) + "&source=second",
                               content_type="application/x-www-form-urlencoded")
        self.assertEqual(response.status_code, 400)

    def test_staff_can_edit_normal_text_but_cannot_modify_h1(self):
        client = self.client_for(self.employee)
        good = "<h1>Protected rich heading</h1><p>Updated</p>"
        self.assertEqual(self.post(client, self.data(client, good)).status_code, 200)
        for source in ("<p>Deleted H1</p>", "<h1>Changed</h1><p>Body</p>",
                       "<h1>Protected rich heading</h1><h1>Extra</h1>"):
            with self.subTest(source=source):
                response = self.post(client, self.data(client, source))
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.json(), {"code": "PROTECTED_H1"})
        self.assertEqual(self.post(client, self.data(client, good, "rich.intro")).status_code, 403)

    def test_revoked_text_grant_refuses_check(self):
        client = self.client_for(self.employee)
        PageGrant.objects.filter(staff=self.employee, page=self.page).update(groups=["prices"])
        response = self.post(client, self.data(client, "<p>Text</p>"))
        self.assertEqual(response.status_code, 403)

    def test_source_and_transport_caps_reject_before_normalization(self):
        client = self.client_for(self.owner)
        response = self.post(client, self.data(client, "x" * (1_048_576 + 1)))
        self.assertEqual(response.status_code, 400)
        response = client.post(reverse("manage-rich-check", args=(self.page.pk,)), data="x",
                               content_type="application/x-www-form-urlencoded",
                               CONTENT_LENGTH="9" * 5000)
        self.assertEqual(response.status_code, 400)
        response = client.post(reverse("manage-rich-check", args=(self.page.pk,)), data="x",
                               content_type="application/x-www-form-urlencoded",
                               CONTENT_LENGTH="4194305")
        self.assertEqual(response.status_code, 400)

    def test_private_saved_styles_are_in_server_html_with_fresh_csp_nonce(self):
        value = copy.deepcopy(self.initial)
        value["fields"]["intro"] = '<p data-es-align="right"><span data-es-fg="#aabbcc">Styled</span></p>'
        PageContent.objects.filter(page=self.page).update(current_payload=value,
                                                         current_hash=canonical_payload_hash(value))
        client = self.client_for(self.owner)
        responses = [client.get(reverse("manage-page-editor", args=(self.page.pk,))) for _ in range(2)]
        nonces = []
        import re
        for response in responses:
            self.assertEqual(response.status_code, 200)
            html = response.content.decode()
            match = re.search(r'<style nonce="([^"]+)">([^<]+)</style>', html)
            self.assertIsNotNone(match)
            nonce, css = match.groups()
            nonces.append(nonce)
            self.assertIn("#aabbcc", css)
            self.assertIn("text-align:right", css.replace(" ", ""))
            self.assertIn("'nonce-" + nonce + "'", response["Content-Security-Policy"])
            self.assertNotIn("unsafe-inline", response["Content-Security-Policy"])
            self.assertNotIn("unsafe-eval", response["Content-Security-Policy"])
            self.assertIn("no-store", response["Cache-Control"])
        self.assertNotEqual(*nonces)
