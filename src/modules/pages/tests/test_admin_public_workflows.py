from __future__ import annotations

import copy
import re
import uuid
from html import escape
from urllib.parse import urlencode
from unittest.mock import patch

from django.test import Client, TestCase
from django.utils import timezone

from modules.accounts.models import StaffRole, User
from modules.audit.models import AuditEvent
from modules.media.models import Asset, AssetFile, AssetUsage, UsageScope

from ..commands import PageCommandError, initial_page_payload, save_page_content
from ..content import canonical_payload_hash
from ..models import Page, PageContent, PageGrant, PageKind, Route, SiteSettings
from . import test_public_home as home_fixtures
from .test_public_http import PublicHttpFixture


PASSWORD = "Workflow-owner-294!"


class AdminPublicWorkflowTests(PublicHttpFixture, TestCase):
    # Reuse only data builders, not the other TestCase's inherited test methods.
    _asset = home_fixtures.PublicHomeTests._asset
    _make_home = home_fixtures.PublicHomeTests._make_home
    _make_reviews = home_fixtures.PublicHomeTests._make_reviews

    def setUp(self) -> None:
        self.make_base()
        self.owner.set_password(PASSWORD)
        self.owner.save(update_fields=("password",))
        self.client = Client(enforce_csrf_checks=True)
        self._login(self.client, self.owner.username)
        self.catalog = Page.objects.get(kind=PageKind.ARTICLES_CATALOG)
        self._content(self.catalog)

    def _content(self, page: Page) -> None:
        payload = initial_page_payload(page.kind, page.name)

        PageContent.objects.create(
            page=page, current_payload=payload,
            current_hash=canonical_payload_hash(payload), current_author=self.owner,
            current_created_at=timezone.now(),
        )

    def _login(self, client: Client, username: str) -> None:
        self.assertEqual(client.get("/manage/login/").status_code, 200)
        response = client.post(
            "/manage/login/",
            urlencode({"username": username, "password": PASSWORD,
                       "csrfmiddlewaretoken": client.cookies["csrftoken"].value}),
            content_type="application/x-www-form-urlencoded",
            HTTP_X_ESTAKADA_CLIENT_IP="127.0.0.1",
        )
        self.assertEqual((response.status_code, response["Location"]), (302, "/manage/pages/"))

    def _post(self, path: str, values: dict, *, client: Client | None = None):
        client = client or self.client
        return client.post(
            path, urlencode(values | {"csrfmiddlewaretoken": client.cookies["csrftoken"].value}, doseq=True),
            content_type="application/x-www-form-urlencoded",
            HTTP_X_ESTAKADA_CLIENT_IP="127.0.0.1",
        )

    def _create(self, kind: str, name: str, target: str, parent: Page | None) -> Page:
        form = self.client.get("/manage/pages/new/")
        self.assertEqual(form.status_code, 200)
        page_id = form.context["page_id"]
        response = self._post("/manage/pages/new/", {
            "page_id": str(page_id),
            "base_structure_generation": str(form.context["structure_generation"]),
            "kind": kind, "name": name,
            "parent_id": str(parent.id) if parent else "root", "primary_path": target,
        })
        self.assertEqual(response.status_code, 302, response.content)
        page = Page.objects.get(pk=page_id)
        self.assertFalse(page.is_published)
        return page

    def _save_form(self, page: Page, *, rich: dict | None = None,
                   steps: list | None = None, h1: str | None = None,
                   client: Client | None = None):
        client = client or self.client
        form = client.get(f"/manage/pages/{page.id}/")
        self.assertEqual(form.status_code, 200)
        fields = PageContent.objects.get(page=page).current_payload["fields"]
        values = {
            "operation_id": str(form.context["save_operation_id"]),
            "base_generation": str(form.context["generation"]),
            "base_current_hash": form.context["base_current_hash"],
        }
        if form.context["is_owner"]:
            values |= {
                "seo.title": fields["seo"]["title"],
                "seo.description": fields["seo"]["description"],
                "seo.allow_index": str(int(fields["seo"]["allow_index"])),
                "heading.h1": fields["heading"]["h1"] if h1 is None else h1,
            }
        for control in form.context["rich_controls"]:
            changed = rich is not None and control.name in rich
            values[f"rich.{control.name}.changed"] = "1" if changed else "0"
            if changed:
                values[f"rich.{control.name}.value"] = rich[control.name]
        if form.context["price_control"] is not None:
            values["price.changed"] = "0"
        if form.context["process_control"] is not None:
            values["process.changed"] = "1" if steps is not None else "0"
            if steps:
                values["process.step"] = [f'{row["title"]}\t{row["body"]}' for row in steps]
        return values

    def _save(self, page: Page, **kwargs):
        values = self._save_form(page, **kwargs)
        return self.client.post(
            f"/manage/pages/{page.id}/save/",
            values | {"csrfmiddlewaretoken": self.client.cookies["csrftoken"].value},
        )

    def _undo(self, page: Page, editor):
        return self.client.post(f"/manage/pages/{page.id}/undo/", {
            "operation_id": str(editor.context["undo_operation_id"]),
            "base_generation": str(editor.context["generation"]),
            "base_current_hash": editor.context["base_current_hash"],
            "csrfmiddlewaretoken": self.client.cookies["csrftoken"].value,
        })

    def _publish(self, page: Page, value: bool = True):
        path = f"/manage/pages/{page.id}/publication/"
        form = self.client.get(path)
        self.assertEqual(form.status_code, 200)
        return self._post(path, {
            "base_structure_generation": str(form.context["structure_generation"]),
            "desired_published": str(int(value)),
        })

    def _article(self, suffix: str, parent: Page | None = None) -> Page:
        page = self._create(PageKind.ARTICLE, f"Новая статья {suffix}",
                            f"/articles/new-{suffix}", parent or self.catalog)
        response = self._save(page, rich={"intro": "<p>Вступление из админки</p>",
                                          "body": "<p>Текст новой статьи</p>"})
        self.assertEqual(response.status_code, 302, response.content)
        response = self._publish(page)
        self.assertEqual(response.status_code, 302, response.content)
        return page

    def _delete(self, page: Page):
        path = f"/manage/pages/{page.id}/delete/"
        form = self.client.get(path)
        self.assertEqual(form.status_code, 200, form.content)
        preview = form.context["preview"]
        return self._post(path, {
            "base_structure_generation": str(preview.structure_generation),
            "composition_digest": preview.composition_digest,
            "expected_name": preview.name, "expected_primary_path": preview.primary_path,
            "current_password": PASSWORD, "confirm_delete": "1",
        })

    def _move(self, page: Page, parent: Page):
        path = f"/manage/pages/{page.id}/move/"
        form = self.client.get(path)
        self.assertEqual(form.status_code, 200)
        return self._post(path, {
            "base_structure_generation": str(form.context["structure_generation"]),
            "placement": f"{parent.id}|end",
        })

    def _state(self):
        return (
            list(Page.objects.order_by("id").values_list("id", "parent_id", "position", "is_published")),
            list(PageContent.objects.order_by("page_id").values()),
            list(Route.objects.order_by("id").values_list("id", "page_id", "target", "mode")),
            SiteSettings.objects.get().structure_generation,
            list(AuditEvent.objects.order_by("id").values_list("id", "action")),
            list(Asset.objects.order_by("id").values()),
            list(AssetFile.objects.order_by("id").values()),
            list(AssetUsage.objects.order_by("id").values()),
        )

    def _home(self):
        self.review_page, _assets, _urls = self._make_reviews()
        self.page, self.payload = self._make_home()
        return self.page

    def _legacy_home(self):
        home = self._home()
        content = PageContent.objects.get(page=home)
        payload = copy.deepcopy(content.current_payload)
        payload["fields"].pop("home_profile")
        payload["fields"]["media"] = {
            slot: None if slot == "hero" else [] for slot in payload["fields"]["media"]
        }
        content.current_payload = payload
        content.current_hash = canonical_payload_hash(payload)
        content.save(update_fields=("current_payload", "current_hash"))
        AssetUsage.objects.filter(target_uuid=home.id, scope=UsageScope.PAGE_CURRENT).delete()
        return home, payload

    def test_create_save_publish_article_immediately_renders_catalog_and_text(self) -> None:
        page = self._article("first")
        catalog = self.get("/articles/")
        article = self.get("/articles/new-first")
        self.assertEqual((catalog.status_code, article.status_code), (200, 200))
        self.assertContains(catalog, 'href="/articles/new-first"')
        self.assertContains(catalog, "Новая статья first")
        self.assertContains(article, "Текст новой статьи")
        self.assertNotContains(article, 'src=""')
        self.assertNotContains(article, 'class="es-article-hero"')
        self.assertEqual(self._save(page, rich={"body": "<p>Текст после сохранения</p>"}).status_code, 302)
        self.assertContains(self.get("/articles/new-first"), "Текст после сохранения")
        editor = self.client.get(f"/manage/pages/{page.id}/")
        response = self._undo(page, editor)
        self.assertEqual(response.status_code, 302)
        self.assertContains(self.get("/articles/new-first"), "Текст новой статьи")
        self.assertNotContains(self.get("/articles/new-first"), "Текст после сохранения")

    def test_reorder_hide_show_delete_articles_keeps_catalog_available(self) -> None:
        first, second = self._article("one"), self._article("two")
        form = self.client.get(f"/manage/pages/reorder/?parent={self.catalog.id}")
        self.assertEqual(form.status_code, 200)
        response = self._post("/manage/pages/reorder/", {
            "parent": str(self.catalog.id),
            "base_structure_generation": str(form.context["structure_generation"]),
            "child_id": [str(row["id"]) for row in form.context["children"]],
            "move": f"{second.id}|up",
        })
        self.assertEqual(response.status_code, 302)
        html = self.get("/articles/").content.decode()
        self.assertLess(html.index('href="/articles/new-two"'), html.index('href="/articles/new-one"'))
        self.assertEqual(self._publish(first, False).status_code, 302)
        self.assertNotContains(self.get("/articles/"), 'href="/articles/new-one"')
        hidden = self.get("/articles/new-one")
        self.assertEqual((hidden.status_code, hidden.content), (200, b""))
        self.assertEqual(self._publish(first).status_code, 302)
        self.assertContains(self.get("/articles/"), 'href="/articles/new-one"')
        self.assertEqual(self._delete(first).status_code, 302)
        self.assertEqual(self.get("/articles/new-one").status_code, 404)
        self.assertNotContains(self.get("/articles/"), 'href="/articles/new-one"')
        self.assertEqual(self._delete(second).status_code, 302)
        self.assertEqual(self.get("/articles/").status_code, 200)
        self.assertNotContains(self.get("/articles/"), 'class="es-article-card"')

    def test_unready_gallery_album_publication_refuses_without_partial_changes(self) -> None:
        catalog = Page.objects.get(kind=PageKind.GALLERY_CATALOG)
        self._content(catalog)
        album = self._create(PageKind.GALLERY_ALBUM, "Пустой альбом", "/gallery-of-works/empty", catalog)
        before = self._state()
        response = self._publish(album)
        self.assertEqual(response.status_code, 409, response.content)
        self.assertEqual(self._state(), before)
        self.assertContains(response, "публикац", status_code=409)
        self.assertEqual(self.get("/gallery-of-works/").status_code, 200)

    def test_wrong_parent_article_publication_refuses_without_partial_changes(self) -> None:
        article = self._create(PageKind.ARTICLE, "Статья без раздела", "/wrong-article", None)
        before = self._state()
        response = self._publish(article)
        self.assertEqual(response.status_code, 409, response.content)
        self.assertEqual(self._state(), before)
        self.assertEqual(self.get("/wrong-article").content, b"")

    def test_incompatible_move_refuses_and_keeps_public_pages_and_urls(self) -> None:
        article = self._article("stay")
        master = self.make_page(PageKind.SERVICES_MASTER_CATALOG, target="/services/")
        section = self.make_page(PageKind.SERVICE_CATALOG, target="/services/repair/")
        section.parent = master
        section.save(update_fields=("parent",))
        before = self._state()
        response = self._move(article, section)
        self.assertEqual(response.status_code, 409, response.content)
        self.assertEqual(self._state(), before)
        self.assertEqual(self.get("/articles/new-stay").status_code, 200)
        self.assertContains(self.get("/articles/"), 'href="/articles/new-stay"')
        self.assertEqual(self.get("/services/repair/").status_code, 200)

    def test_supported_move_updates_both_catalogs_without_changing_url(self) -> None:
        article = self._article("move")
        destination = self._create(PageKind.ARTICLES_CATALOG, "Советы", "/guides/", None)
        self.assertEqual(self._publish(destination).status_code, 302)
        self.assertEqual(self._move(article, destination).status_code, 302)
        self.assertNotContains(self.get("/articles/"), 'href="/articles/new-move"')
        self.assertContains(self.get("/guides/"), 'href="/articles/new-move"')
        self.assertContains(self.get("/articles/new-move"),
                            'class="es-articles-back" href="/guides/"')

    def test_delete_reviews_keeps_home_usable_and_removes_video_links(self) -> None:
        self._home()
        shared_asset = self._make_shared_review_image_article()
        media_before = (list(Asset.objects.order_by("id").values()),
                        list(AssetFile.objects.order_by("id").values()))
        foreign_usage = AssetUsage.objects.get(asset=shared_asset, slot="hero")
        self.assertContains(self.get("/"), 'class="es-video-reviews-banner"')
        self.assertEqual(self._delete(self.review_page).status_code, 302)
        response = self.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'class="es-video-reviews-banner"')
        self.assertNotContains(response, 'href="/reviews"')
        self.assertContains(response, "es-yandex-widget")
        self.assertEqual((list(Asset.objects.order_by("id").values()),
                          list(AssetFile.objects.order_by("id").values())), media_before)
        self.assertTrue(AssetUsage.objects.filter(pk=foreign_usage.pk).exists())
        self.assertEqual(self.get("/articles/shared-image").status_code, 200)

    def _make_shared_review_image_article(self):
        review_usage = AssetUsage.objects.get(target_uuid=self.review_page.id, slot="thumbnail", position=0)
        asset = review_usage.asset
        page = self.make_page(PageKind.ARTICLE, target="/articles/shared-image")
        page.parent = self.catalog
        page.save(update_fields=("parent",))
        content = PageContent.objects.get(page=page)
        content.current_payload["fields"]["media"]["hero"] = str(asset.id)
        content.current_hash = canonical_payload_hash(content.current_payload)
        content.save(update_fields=("current_payload", "current_hash"))
        AssetUsage.objects.create(asset=asset, scope=UsageScope.PAGE_CURRENT, target_uuid=page.id,
                                  slot="hero", position=0)
        return asset

    def test_process_save_zero_four_five_six_twelve_and_undo_reaches_home(self) -> None:
        home = self._home()
        previous_steps = None
        for count in (0, 4, 5, 6, 12):
            with self.subTest(count=count):
                steps = [{"title": f"WF этап {index + 1} <{count}>", "body": f"Описание {index + 1}"}
                         for index in range(count)]
                self.assertEqual(self._save(home, steps=steps).status_code, 302)
                response = self.get("/")
                self.assertEqual(response.status_code, 200)
                html = response.content.decode()
                if not count:
                    self.assertNotIn('id="es-process"', html)
                else:
                    process = html.split('id="es-process"', 1)[1].split("</section>", 1)[0]
                    self.assertEqual(re.findall(r"<h3>(.*?)</h3>", process),
                                     [escape(row["title"]) for row in steps])
                    for row in steps:
                        self.assertIn(row["body"], process)
                    self.assertNotIn('src=""', process)
                    self.assertEqual(process.count("<img "), min(5, count))
                if count == 6:
                    editor = self.client.get(f"/manage/pages/{home.id}/")
                    self.assertEqual(self._undo(home, editor).status_code, 302)
                    restored = self.get("/")
                    self.assertEqual(restored.status_code, 200)
                    self.assertContains(restored, escape(previous_steps[0]["title"]))
                    self.assertEqual(self._save(home, steps=steps).status_code, 302)
                previous_steps = steps

    def test_thirteen_process_steps_rejected_and_public_home_unchanged(self) -> None:
        home = self._home()
        before = self._state()
        before_html = self.get("/").content
        response = self._save(home, steps=[{"title": f"Шаг {i}", "body": ""} for i in range(13)])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self._state(), before)
        self.assertEqual(self.get("/").content, before_html)

    def test_long_process_text_is_preserved_for_illustrated_and_text_steps(self) -> None:
        home = self._home()
        title, body = "Я" * 500, "Б" * 4000
        steps = [{"title": title, "body": body} for _ in range(6)]
        self.assertEqual(self._save(home, steps=steps).status_code, 302)
        public = self.get("/")
        self.assertEqual(public.status_code, 200)
        process = public.content.decode().split('id="es-process"', 1)[1].split("</section>", 1)[0]
        self.assertEqual(process.count(title), 6)
        self.assertEqual(process.count(body), 6)

    def test_profiled_home_cannot_replace_an_original_via_content_save(self) -> None:
        home = self._home()
        replacement = self._asset(gallery=True)
        content = PageContent.objects.get(page=home)
        candidate = copy.deepcopy(content.current_payload)
        candidate["fields"]["media"]["works"][1] = str(replacement.id)
        candidate["fields"]["home_profile"]["works"][0]["asset_id"] = str(replacement.id)
        before, before_html = self._state(), self.get("/").content
        with self.assertRaises(PageCommandError):
            save_page_content(
                actor_id=self.owner.id, session_generation=self.owner.generation,
                page_id=home.id, operation_id=uuid.uuid4(),
                base_generation=content.generation, base_current_hash=content.current_hash,
                changes=candidate,
            )
        self.assertEqual(self._state(), before)
        public = self.get("/")
        self.assertEqual(public.status_code, 200)
        self.assertEqual(public.content, before_html)

    def test_profiled_and_legacy_home_can_undo_in_both_directions(self) -> None:
        home = self._home()
        content = PageContent.objects.get(page=home)
        profiled_hash = content.current_hash
        legacy = copy.deepcopy(content.current_payload)
        legacy["fields"].pop("home_profile")
        legacy["fields"]["media"] = {
            slot: None if slot == "hero" else [] for slot in legacy["fields"]["media"]
        }
        content.previous_payload = legacy
        content.previous_hash = canonical_payload_hash(legacy)
        content.previous_author = self.owner
        content.previous_created_at = content.current_created_at
        content.save(update_fields=("previous_payload", "previous_hash", "previous_author", "previous_created_at"))
        assets_before = list(Asset.objects.order_by("id").values())
        files_before = list(AssetFile.objects.order_by("id").values())
        original_html = self.get("/").content
        for expected_hash in (canonical_payload_hash(legacy), profiled_hash):
            editor = self.client.get(f"/manage/pages/{home.id}/")
            self.assertEqual(editor.status_code, 200)
            self.assertEqual(self._undo(home, editor).status_code, 302)
            content.refresh_from_db()
            self.assertEqual(content.current_hash, expected_hash)
            self.assertEqual(self.get("/").status_code, 200)
        self.assertEqual(self.get("/").content, original_html)
        self.assertEqual(list(Asset.objects.order_by("id").values()), assets_before)
        self.assertEqual(list(AssetFile.objects.order_by("id").values()), files_before)

    def test_legacy_home_empty_media_renders_but_declared_and_extra_usages_fail_closed(self) -> None:
        home, payload = self._legacy_home()
        baseline = self.get("/")
        self.assertEqual(baseline.status_code, 200)
        asset = self._asset()
        declared = copy.deepcopy(payload)
        declared["fields"]["media"]["hero"] = str(asset.id)
        PageContent.objects.filter(page=home).update(
            current_payload=declared, current_hash=canonical_payload_hash(declared),
        )
        usage = AssetUsage.objects.create(
            asset=asset, scope=UsageScope.PAGE_CURRENT, target_uuid=home.id,
            slot="hero", position=0,
        )
        self.assertEqual(self.get("/").status_code, 503)
        PageContent.objects.filter(page=home).update(
            current_payload=payload, current_hash=canonical_payload_hash(payload),
        )
        self.assertEqual(self.get("/").status_code, 503)
        usage.delete()
        self.assertEqual(self.get("/").content, baseline.content)

    def test_legacy_home_refuses_content_publication_and_structure_drift(self) -> None:
        from .. import public

        home, payload = self._legacy_home()
        content = PageContent.objects.get(page=home)
        structure_generation = SiteSettings.objects.get().structure_generation
        project_media = public.project_public_page_media
        self.assertEqual(self.get("/").status_code, 200)
        for drift in ("content_generation", "current_hash", "publication", "structure", "missing_content"):
            with self.subTest(drift=drift):
                def project_and_drift(**kwargs):
                    projected = project_media(**kwargs)
                    if drift == "content_generation":
                        PageContent.objects.filter(page=home).update(generation=content.generation + 1)
                    elif drift == "current_hash":
                        PageContent.objects.filter(page=home).update(current_hash="e" * 64)
                    elif drift == "publication":
                        Page.objects.filter(pk=home.id).update(is_published=False)
                    elif drift == "structure":
                        SiteSettings.objects.update(structure_generation=structure_generation + 1)
                    else:
                        PageContent.objects.filter(page=home).delete()
                    return projected

                with patch("modules.pages.public.project_public_page_media", side_effect=project_and_drift):
                    self.assertEqual(self.get("/").status_code, 503)
                PageContent.objects.filter(page=home).update(
                    generation=content.generation, current_hash=canonical_payload_hash(payload),
                )
                Page.objects.filter(pk=home.id).update(is_published=True)
                SiteSettings.objects.update(structure_generation=structure_generation)

    def test_profiled_home_prior_hash_and_schema_must_be_proved_before_save(self) -> None:
        home = self._home()
        self.assertEqual(self._save(home, steps=[{"title": "Проверка", "body": "Основа"}]).status_code, 302)
        content = PageContent.objects.get(page=home)
        prior_payload, prior_hash = copy.deepcopy(content.previous_payload), content.previous_hash
        for corruption in ("hash", "schema"):
            with self.subTest(corruption=corruption):
                invalid = copy.deepcopy(prior_payload)
                if corruption == "schema":
                    invalid["schema_version"] = 999
                invalid_hash = "e" * 64 if corruption == "hash" else canonical_payload_hash(invalid)
                PageContent.objects.filter(page=home).update(
                    previous_payload=invalid, previous_hash=invalid_hash,
                )
                before, before_html = self._state(), self.get("/").content
                with self.assertRaises(PageCommandError):
                    save_page_content(
                        actor_id=self.owner.id, session_generation=self.owner.generation,
                        page_id=home.id, operation_id=uuid.uuid4(),
                        base_generation=content.generation, base_current_hash=content.current_hash,
                        changes=copy.deepcopy(content.current_payload),
                    )
                self.assertEqual(self._state(), before)
                self.assertEqual(self.get("/").content, before_html)
                PageContent.objects.filter(page=home).update(
                    previous_payload=prior_payload, previous_hash=prior_hash,
                )

    def test_stale_editor_save_cannot_overwrite_public_article(self) -> None:
        page = self._article("cas")
        stale = self._save_form(page, rich={"body": "<p>Устаревший текст</p>"})
        self.assertEqual(self._save(page, rich={"body": "<p>Новый текст</p>"}).status_code, 302)
        response = self.client.post(f"/manage/pages/{page.id}/save/", stale | {
            "csrfmiddlewaretoken": self.client.cookies["csrftoken"].value})
        self.assertEqual(response.status_code, 409)
        public = self.get("/articles/new-cas")
        self.assertContains(public, "Новый текст")
        self.assertNotContains(public, "Устаревший текст")

    def test_publication_audit_failure_rolls_back_flag_generation_and_event(self) -> None:
        article = self._create(PageKind.ARTICLE, "Откат", "/articles/rollback", self.catalog)
        before = self._state()
        with patch("modules.pages.commands.append_event", side_effect=RuntimeError("synthetic audit failure")):
            response = self._publish(article)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self._state(), before)
        self.assertEqual(self.get("/articles/rollback").content, b"")

    def test_publication_projection_failure_rolls_back_candidate(self) -> None:
        from ..public import PublicReadError

        article = self._create(PageKind.ARTICLE, "Проверка кандидата", "/articles/projection-failure", self.catalog)
        before = self._state()
        with patch("modules.pages.public.project_public_document", side_effect=PublicReadError("UNAVAILABLE")):
            response = self._publish(article)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self._state(), before)
        self.assertEqual(self.get("/articles/projection-failure").content, b"")

    def test_move_audit_failure_rolls_back_tree_and_public_outcomes(self) -> None:
        article = self._article("move-rollback")
        destination = self._create(PageKind.ARTICLES_CATALOG, "Советы", "/move-guides/", None)
        self.assertEqual(self._publish(destination).status_code, 302)
        before = self._state()
        with patch("modules.pages.commands.append_event", side_effect=RuntimeError("synthetic audit failure")):
            response = self._move(article, destination)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self._state(), before)
        self.assertContains(self.get("/articles/"), 'href="/articles/new-move-rollback"')
        self.assertNotContains(self.get("/move-guides/"), 'href="/articles/new-move-rollback"')
        self.assertEqual(self.get("/articles/new-move-rollback").status_code, 200)

    def test_missing_csrf_and_employee_cannot_apply_owner_workflows(self) -> None:
        home = self._home()
        employee = User.objects.create_user(username="workflow-editor", password=PASSWORD,
                                             role=StaffRole.EMPLOYEE)
        PageGrant.objects.create(staff=employee, page=home, groups=["text"])
        client = Client(enforce_csrf_checks=True)
        self._login(client, employee.username)
        before = self._state()
        for path in ("/manage/pages/new/", f"/manage/pages/{home.id}/publication/",
                     f"/manage/pages/{home.id}/move/", f"/manage/pages/{home.id}/delete/"):
            with self.subTest(path=path):
                self.assertEqual(client.get(path).status_code, 403)
                self.assertEqual(self._post(path, {}, client=client).status_code, 403)
        values = self._save_form(home, client=client)
        values |= {"process.changed": "1", "process.step": ["Подмена\t"]}
        response = client.post(f"/manage/pages/{home.id}/save/", values | {
            "csrfmiddlewaretoken": client.cookies["csrftoken"].value})
        self.assertEqual((response.status_code, response.content), (403, b"FORBIDDEN"))
        self.assertEqual(self._state(), before)
        anonymous = Client(enforce_csrf_checks=True)
        self.assertEqual(anonymous.post(f"/manage/pages/{home.id}/save/", {}).status_code, 403)
        self.assertEqual(self._state(), before)

    def _assert_editable_home_text(self, home: Page, *, profiled: bool) -> None:
        initial = self.get("/")
        self.assertEqual(initial.status_code, 200)
        if profiled:
            self.assertIn('<h1><span>АВТОТЕХЦЕНТР</span><br><mark>ЭСТАКАДА</mark></h1>', initial.content.decode())
        h1 = 'Ремонт <машин> & диагностика'
        about = '<p>WF_ABOUT_OWNER</p><table><tbody><tr><td>WF_ABOUT_TABLE</td></tr></tbody></table>'
        contact = '<p>WF_CONTACT_OWNER <a href="/contacts">Как проехать</a></p>'
        lead = '<p>WF_LEAD_OWNER</p>'
        changed = self._save(home, h1=h1, rich={"lead": lead, "about": about, "contact_text": contact})
        self.assertEqual(changed.status_code, 302, changed.content)
        fields = PageContent.objects.get(page=home).current_payload["fields"]
        self.assertEqual(fields["heading"]["h1"], h1)
        for key, expected in (("lead", lead), ("about", about), ("contact_text", contact)):
            self.assertEqual(fields[key], expected)
        response = self.get("/")
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn(escape(h1), html)
        self.assertNotIn(h1, html)
        for fragment in (lead, about, contact):
            self.assertIn(fragment, html)
        if profiled:
            self.assertLess(html.index('WF_ABOUT_OWNER'), html.index('class="es-photo-strip"'))
            self.assertLess(html.index('class="es-contact-main"'), html.index('WF_CONTACT_OWNER'))
            self.assertLess(html.index('WF_CONTACT_OWNER'), html.index('class="es-contact-list"'))
        editor = self.client.get(f"/manage/pages/{home.id}/")
        self.assertEqual(self._undo(home, editor).status_code, 302)
        self.assertEqual(self.get("/").content, initial.content)
        self.assertEqual(self._save(home, rich={"about": about, "contact_text": contact}).status_code, 302)
        self.assertEqual(self._save(home, rich={"about": "", "contact_text": ""}).status_code, 302)
        self.assertEqual(self.get("/").content, initial.content)

    def test_profiled_home_owner_h1_about_contact_save_undo_and_clear_reach_site(self) -> None:
        self._assert_editable_home_text(self._home(), profiled=True)

    def test_legacy_home_owner_h1_about_contact_save_undo_and_clear_reach_site(self) -> None:
        home, _payload = self._legacy_home()
        self._assert_editable_home_text(home, profiled=False)

    def test_home_long_heading_and_rich_text_are_preserved_and_other_pages_do_not_receive_them(self) -> None:
        home = self._home()
        self.make_page(PageKind.LEGACY_UNDER_CONSTRUCTION, target="/home-contact-isolation/")
        h1 = "Ж" * 255
        long_word = "А" * 4000
        about = f'<p>{long_word}</p>'
        contact = '<p>WF_CONTACT_ONLY_HOME</p>'
        response = self._save(home, h1=h1, rich={"about": about, "contact_text": contact})
        self.assertEqual(response.status_code, 302, response.content)
        public = self.get("/")
        self.assertEqual(public.status_code, 200)
        self.assertContains(public, h1)
        self.assertContains(public, long_word)
        self.assertContains(public, 'WF_CONTACT_ONLY_HOME')
        self.assertNotContains(self.get("/articles/"), 'WF_CONTACT_ONLY_HOME')
        self.assertNotContains(self.get("/reviews"), 'WF_CONTACT_ONLY_HOME')
        self.assertNotContains(self.get("/home-contact-isolation/"), 'WF_CONTACT_ONLY_HOME')

    def test_home_heading_over_limit_is_rejected_without_changing_public_content(self) -> None:
        home = self._home()
        before, public_before = self._state(), self.get("/").content
        response = self._save(home, h1="Ж" * 256)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self._state(), before)
        self.assertEqual(self.get("/").content, public_before)

    def test_legacy_home_long_heading_and_each_rich_field_remain_visible(self) -> None:
        home, _payload = self._legacy_home()
        h1, word = "Ж" * 255, "Б" * 4000
        rich = {name: f'<p>{name}_{word}</p>' for name in ("lead", "about", "contact_text")}
        response = self._save(home, h1=h1, rich=rich)
        self.assertEqual(response.status_code, 302, response.content)
        public = self.get("/")
        self.assertEqual(public.status_code, 200)
        self.assertContains(public, h1)
        for fragment in rich.values():
            self.assertContains(public, fragment)

    def test_legacy_home_contact_only_is_rendered_and_empty_removal_has_no_copy_container(self) -> None:
        home, _payload = self._legacy_home()
        response = self._save(home, rich={"lead": "", "about": "", "contact_text": '<p>WF_CONTACT_ONLY_LEGACY</p>'})
        self.assertEqual(response.status_code, 302, response.content)
        public = self.get("/")
        self.assertContains(public, 'WF_CONTACT_ONLY_LEGACY')
        self.assertNotContains(public, 'es-legacy-card-empty')
        self.assertEqual(self._save(home, rich={"contact_text": ""}).status_code, 302)
        cleared = self.get("/")
        self.assertNotContains(cleared, 'WF_CONTACT_ONLY_LEGACY')
        self.assertNotContains(cleared, 'es-home-contact-copy')
        self.assertContains(cleared, 'es-legacy-card-empty')
