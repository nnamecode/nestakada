from __future__ import annotations

import copy
import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from modules.audit.models import Action, AuditEvent
from modules.pages.commands import PageCommandError, save_page_content
from modules.pages.content import canonical_payload_hash
from modules.pages.models import Page, PageContent, PageGrant, PageKind


User = get_user_model()


class RichH1SaveTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_superuser(username="nesadmin", password=None)
        cls.employee = User.objects.create_user(username="richworker", role="EMPLOYEE", password=None)
        cls.page = Page.objects.create(name="Service", kind=PageKind.SERVICE_DETAIL, position=0)
        cls.initial = {
            "schema": "estakada.page-content", "schema_version": 1,
            "kind": "service_detail", "fields": {
                "seo": {"title": "Title", "description": "", "allow_index": True},
                "heading": {"h1": "Typed protected heading"},
                "intro": '<p>Intro</p><h1 data-es-align="center"><strong>Rich heading</strong></h1>',
                "body": '<h1>Body heading</h1><p>Body</p>',
                "price_rows": {"columns": [], "rows": []},
                "media": {"hero": None, "body": [], "works": []},
            },
        }
        PageContent.objects.create(
            page=cls.page, generation=1, current_payload=cls.initial,
            current_hash=canonical_payload_hash(cls.initial), current_author=cls.owner,
            current_created_at=timezone.now(),
        )
        PageGrant.objects.create(staff=cls.employee, page=cls.page, groups=["text"])

    def _save(self, changes, *, actor=None, **basis):
        actor = actor or self.employee
        content = PageContent.objects.get(page=self.page)
        return save_page_content(
            actor_id=actor.pk, session_generation=actor.generation, page_id=self.page.pk,
            operation_id=uuid.uuid4(), base_generation=basis.get("generation", content.generation),
            base_current_hash=basis.get("current_hash", content.current_hash), changes=changes,
        )

    def _text(self):
        fields = self.initial["fields"]
        return {"text": {"intro": fields["intro"], "body": fields["body"]}}

    def test_staff_changes_regular_text_and_moves_unchanged_h1_relative_to_paragraph(self):
        changes = self._text()
        changes["text"]["intro"] = '<h1 data-es-align="center"><strong>Rich heading</strong></h1><p>Changed intro</p>'
        changes["text"]["body"] = '<h1>Body heading</h1><p><span data-es-fg="#abcdef">Changed body</span></p>'
        self._save(changes)
        content = PageContent.objects.get(page=self.page)
        self.assertEqual(content.generation, 2)
        self.assertEqual(content.current_payload["fields"]["intro"], changes["text"]["intro"])
        self.assertEqual(content.current_payload["fields"]["body"], changes["text"]["body"])
        self.assertEqual(content.current_payload["fields"]["heading"], self.initial["fields"]["heading"])
        self.assertEqual(content.previous_payload, self.initial)
        self.assertEqual(AuditEvent.objects.filter(action=Action.PAGE_CONTENT_SAVED).count(), 1)

    def test_staff_forged_h1_changes_refuse_without_content_or_audit_mutation(self):
        cases = []
        for transform in (
            lambda value: value.replace("Rich heading", "Forged"),
            lambda value: value.replace('"center"', '"left"'),
            lambda value: value.replace("strong", "em"),
            lambda value: "<p>Intro only</p>",
            lambda value: value + "<h1>New heading</h1>",
        ):
            changes = self._text()
            changes["text"]["intro"] = transform(changes["text"]["intro"])
            cases.append(changes)
        cross_field = self._text()
        cross_field["text"]["intro"], cross_field["text"]["body"] = cross_field["text"]["body"], cross_field["text"]["intro"]
        cases.append(cross_field)
        initial_hash = canonical_payload_hash(self.initial)
        for changes in cases:
            with self.subTest(changes=changes), self.assertRaises(PageCommandError) as error:
                self._save(changes)
            self.assertEqual(error.exception.code, "FORBIDDEN")
            content = PageContent.objects.get(page=self.page)
            self.assertEqual((content.generation, content.current_hash), (1, initial_hash))
            self.assertEqual(content.current_payload, self.initial)
            self.assertIsNone(content.previous_payload)
            self.assertEqual(AuditEvent.objects.count(), 0)

    def test_owner_can_add_change_and_remove_rich_h1(self):
        candidate = copy.deepcopy(self.initial)
        candidate["fields"]["intro"] = '<h1 data-es-align="left">Owner replacement</h1><h1>Additional</h1>'
        candidate["fields"]["body"] = "<p>Owner removed body heading</p>"
        self._save(candidate, actor=self.owner)
        content = PageContent.objects.get(page=self.page)
        self.assertEqual(content.current_payload, candidate)
        self.assertEqual(content.previous_payload, self.initial)
        self.assertEqual(content.current_payload["fields"]["heading"], self.initial["fields"]["heading"])

    def test_staff_without_text_grant_cannot_mutate_rich_h1_or_regular_text(self):
        PageGrant.objects.filter(staff=self.employee, page=self.page).delete()
        changes = self._text()
        changes["text"]["body"] += "<p>Changed</p>"
        with self.assertRaises(PageCommandError) as error:
            self._save(changes)
        self.assertEqual(error.exception.code, "FORBIDDEN")
        self.assertEqual(PageContent.objects.get(page=self.page).current_payload, self.initial)
        self.assertEqual(AuditEvent.objects.count(), 0)

    def test_existing_cas_still_refuses_stale_valid_rich_changes(self):
        candidate = copy.deepcopy(self.initial)
        candidate["fields"]["body"] += "<p>Owner update</p>"
        self._save(candidate, actor=self.owner)
        with self.assertRaises(PageCommandError) as error:
            self._save(self._text(), generation=1, current_hash=canonical_payload_hash(self.initial))
        self.assertEqual(error.exception.code, "STALE_CONTENT")
        self.assertEqual(PageContent.objects.get(page=self.page).current_payload, candidate)
        self.assertEqual(AuditEvent.objects.filter(action=Action.PAGE_CONTENT_SAVED).count(), 1)
