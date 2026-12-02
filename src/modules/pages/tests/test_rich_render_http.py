from __future__ import annotations

import copy
import re

from django.test import Client, TestCase

from ..content import canonical_payload_hash
from ..models import PageContent, PageKind
from .test_public_http import PublicHttpFixture


class RichServerRenderTests(PublicHttpFixture, TestCase):
    def setUp(self):
        self.client = Client()
        self.make_base()

    def test_public_html_includes_saved_styles_before_any_script_runs(self):
        page = self.make_page(PageKind.LEGACY_UNDER_CONSTRUCTION, target="/rich-server/")
        content = PageContent.objects.get(page=page)
        value = copy.deepcopy(content.current_payload)
        value["fields"]["body"] = (
            '<h1 data-es-align="center" data-es-mb="12" data-es-mt="24">Rich heading</h1>'
            '<p><span data-es-bg="#eeeeee" data-es-fg="#123456" '
            'data-es-font="oswald" data-es-size="24">Saved text</span></p>'
            '<table data-es-cellpad="8"><tbody><tr><td>Cell</td></tr></tbody></table>'
        )
        PageContent.objects.filter(page=page).update(current_payload=value,
                                                    current_hash=canonical_payload_hash(value))
        nonces = []
        for extra in ({}, {"HTTP_IF_NONE_MATCH": '"old"'}):
            response = self.get("/rich-server/", **extra)
            self.assertEqual(response.status_code, 200)
            html = response.content.decode()
            match = re.search(r'<style nonce="([^"]+)">([^<]+)</style>', html)
            self.assertIsNotNone(match)
            nonce, css = match.groups()
            nonces.append(nonce)
            compact = css.replace(" ", "")
            for declaration in ("text-align:center", "margin-top:24px", "margin-bottom:12px",
                                "color:#123456", "background-color:#eeeeee", "font-size:24px",
                                "padding:8px"):
                self.assertIn(declaration, compact)
            self.assertIn("Oswald", css)
            self.assertIn('class="es-rich"', html)
            self.assertIn(value["fields"]["body"], html)
            self.assertEqual(response["Cache-Control"], "no-store")
            self.assertIn("'nonce-" + nonce + "'", response["Content-Security-Policy"])
            self.assertNotIn("unsafe-inline", response["Content-Security-Policy"])
            self.assertNotIn("unsafe-eval", response["Content-Security-Policy"])
            self.assertNotIn("ETag", response)
        self.assertNotEqual(*nonces)
        head = self.client.head("/rich-server/", HTTP_X_ESTAKADA_REQUEST_TARGET="/rich-server/")
        self.assertEqual(head.status_code, 200)
        self.assertEqual(head.content, b"")
        self.assertEqual(head["Cache-Control"], "no-store")

    def test_compiler_failure_never_publishes_partially_styled_page(self):
        from unittest.mock import patch
        from ..rich_format import RichFormatError

        self.make_page(PageKind.LEGACY_UNDER_CONSTRUCTION, target="/rich-fault/")
        with patch("modules.pages.public_http.compile_rich_styles",
                   side_effect=RichFormatError("rich-format-budget")):
            response = self.get("/rich-fault/")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.content, b"UNAVAILABLE")
        self.assertEqual(response["Cache-Control"], "no-store")
