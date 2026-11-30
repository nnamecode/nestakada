from __future__ import annotations

import copy
import uuid
from unittest.mock import patch

from django.test import TestCase

from modules.gallery.models import GalleryAlbum, GalleryPhoto
from modules.media.models import Asset, AssetFile, AssetPurpose, AssetState, AssetUsage, UsageScope

from ..content import canonical_payload_hash
from ..models import Page, PageContent, PageKind, Route
from ..public import project_public_navigation
from . import test_admin_public_workflows as workflows
from .test_public_http import PublicHttpFixture


class AdminRemainingWorkflowTests(PublicHttpFixture, TestCase):
    # Compose fixtures/HTTP helpers only; importing a TestCase class would make
    # unittest rediscover its public test methods in this module.
    setUp = workflows.AdminPublicWorkflowTests.setUp
    _asset = workflows.AdminPublicWorkflowTests._asset
    _make_home = workflows.AdminPublicWorkflowTests._make_home
    _make_reviews = workflows.AdminPublicWorkflowTests._make_reviews
    _content = workflows.AdminPublicWorkflowTests._content
    _login = workflows.AdminPublicWorkflowTests._login
    _post = workflows.AdminPublicWorkflowTests._post
    _create = workflows.AdminPublicWorkflowTests._create
    _save_form = workflows.AdminPublicWorkflowTests._save_form
    _save = workflows.AdminPublicWorkflowTests._save
    _publish = workflows.AdminPublicWorkflowTests._publish
    _article = workflows.AdminPublicWorkflowTests._article
    _delete = workflows.AdminPublicWorkflowTests._delete
    _move = workflows.AdminPublicWorkflowTests._move
    _state = workflows.AdminPublicWorkflowTests._state
    _home = workflows.AdminPublicWorkflowTests._home
    _bind_first_work_to_album = workflows.home_fixtures.PublicHomeTests._bind_first_work_to_album
    _save_payload = workflows.home_fixtures.PublicHomeTests._save_payload

    def _gallery_data(self):
        return (
            list(Asset.objects.order_by("id").values()),
            list(AssetFile.objects.order_by("id").values()),
            list(GalleryAlbum.objects.order_by("id").values()),
            list(GalleryPhoto.objects.order_by("id").values()),
            list(Route.objects.order_by("id").values()),
        )

    def _news(self):
        catalog = self._create(PageKind.LEGACY_NEWS_CATALOG, "News", "/news/", None)
        articles = []
        for position in range(3):
            article = self._create(PageKind.LEGACY_NEWS_ARTICLE, f"News {position}",
                                   f"/news/item-{position}", catalog)
            self.assertEqual(self._save(article, rich={"body": f"<p>NEWS_BODY_{position}</p>"}).status_code, 302)
            self.assertEqual(self._publish(article).status_code, 302)
            articles.append(article)
        self.assertEqual(self._publish(catalog).status_code, 302)
        return catalog, articles

    def _public_document(self, target: str):
        response = self.get(target)
        self.assertEqual(response.status_code, 200, response.content)
        return response, response.context["document"]

    def _services(self):
        master = self._create(PageKind.SERVICES_MASTER_CATALOG, "Services", "/services/", None)
        self.assertEqual(self._publish(master).status_code, 302)
        section = self._create(PageKind.SERVICE_CATALOG, "Repair", "/services/repair/", master)
        self.assertEqual(self._publish(section).status_code, 302)
        detail = self._create(PageKind.SERVICE_DETAIL, "Brakes", "/services/brakes", section)
        self.assertEqual(self._publish(detail).status_code, 302)
        return master, section, detail

    def test_hidden_article_catalog_promotes_children_and_show_restores_footer(self) -> None:
        article = self._article("transparent")
        for visible in (False, True):
            self.assertEqual(self._publish(self.catalog, visible).status_code, 302)
            response, document = self._public_document("/articles/new-transparent")
            self.assertEqual(len(document.breadcrumbs), 2 if visible else 1)
            self.assertEqual(document.breadcrumbs[-1].target, "/articles/new-transparent")
            if visible:
                self.assertContains(response, 'class="es-articles-back" href="/articles/"')
            else:
                self.assertNotContains(response, 'class="es-articles-back"')
                self.assertIn(article.id, [item.page_id for item in project_public_navigation()])
                hidden = self.get("/articles/")
                self.assertEqual((hidden.status_code, hidden.content), (200, b""))
                self.assertIn("noindex", hidden["X-Robots-Tag"])

    def test_hidden_service_section_and_master_keep_exact_child_pages_usable(self) -> None:
        master, section, _detail = self._services()
        for page, visible, depth in ((section, False, 2), (master, False, 1),
                                     (section, True, 2), (master, True, 3)):
            self.assertEqual(self._publish(page, visible).status_code, 302)
            _response, document = self._public_document("/services/brakes")
            self.assertEqual(len(document.breadcrumbs), depth)
            self.assertEqual(document.breadcrumbs[-1].target, "/services/brakes")
            if not visible:
                hidden = self.get("/services/repair/" if page.id == section.id else "/services/")
                self.assertEqual((hidden.status_code, hidden.content), (200, b""))

    def test_published_children_can_publish_and_move_under_compatible_hidden_parents(self) -> None:
        self.assertEqual(self._publish(self.catalog, False).status_code, 302)
        article = self._article("hidden-parent")
        self.assertEqual(self.get("/articles/new-hidden-parent").status_code, 200)
        destination = self._create(PageKind.ARTICLES_CATALOG, "Hidden destination", "/hidden-guides/", None)
        self.assertEqual(self._move(article, destination).status_code, 302)
        response, document = self._public_document("/articles/new-hidden-parent")
        self.assertEqual(len(document.breadcrumbs), 1)
        self.assertNotContains(response, 'class="es-articles-back"')
        master, section, _detail = self._services()
        self.assertEqual(self._publish(master, False).status_code, 302)
        self.assertEqual(self._publish(section, False).status_code, 302)
        child = self._create(PageKind.SERVICE_DETAIL, "New service", "/services/new-child", section)
        self.assertEqual(self._publish(child).status_code, 302)
        self.assertEqual(self.get("/services/new-child").status_code, 200)
        before = self._state()
        self.assertEqual(self._move(article, section).status_code, 409)
        self.assertEqual(self._state(), before)
        self.assertEqual(self.get("/articles/new-hidden-parent").status_code, 200)
        with patch("modules.pages.commands.append_event", side_effect=RuntimeError("synthetic audit failure")):
            self.assertEqual(self._move(article, self.catalog).status_code, 503)
        self.assertEqual(self._state(), before)
        self.assertEqual(self.get("/articles/new-hidden-parent").status_code, 200)

    def test_hidden_parent_wrong_kind_and_cycle_still_fail_closed(self) -> None:
        article = self._article("bad-chain")
        self.assertEqual(self._publish(self.catalog, False).status_code, 302)
        Page.objects.filter(pk=self.catalog.id).update(kind=PageKind.SERVICE_CATALOG)
        self.assertEqual(self.get("/articles/new-bad-chain").status_code, 503)
        Page.objects.filter(pk=self.catalog.id).update(kind=PageKind.ARTICLES_CATALOG, parent=article)
        self.assertEqual(self.get("/articles/new-bad-chain").status_code, 503)

    def test_home_originals_republish_and_confirmed_delete_preserve_shared_files(self) -> None:
        home = self._home()
        self.assertEqual(self._save(home, steps=[{"title": "Updated", "body": "Text"}]).status_code, 302)
        original = AssetUsage.objects.filter(target_uuid=home.id, scope=UsageScope.PAGE_CURRENT,
                                             slot="works", position=1).get().asset
        foreign = AssetUsage.objects.create(asset=original, target_uuid=uuid.uuid4(),
                                           scope=UsageScope.PAGE_CURRENT, slot="works", position=0)
        foreign_before = AssetUsage.objects.filter(pk=foreign.id).values().get()
        assets = list(Asset.objects.order_by("id").values())
        files = list(AssetFile.objects.order_by("id").values())
        before_html = self.get("/").content
        self.assertEqual(self._publish(home, False).status_code, 302)
        self.assertEqual(self._publish(home).status_code, 302)
        self.assertEqual(self.get("/").content, before_html)
        self.assertTrue(AssetUsage.objects.filter(target_uuid=home.id, scope=UsageScope.PAGE_PREVIOUS).exists())
        self.assertEqual(self._delete(home).status_code, 302)
        self.assertEqual(self.get("/").status_code, 404)
        self.assertEqual(self.get("/articles/").status_code, 200)
        self.assertFalse(Page.objects.filter(pk=home.id).exists())
        self.assertFalse(AssetUsage.objects.filter(target_uuid=home.id).exists())
        self.assertEqual(AssetUsage.objects.filter(pk=foreign.id).values().get(), foreign_before)
        self.assertEqual(list(Asset.objects.order_by("id").values()), assets)
        self.assertEqual(list(AssetFile.objects.order_by("id").values()), files)

    def test_home_republish_rejects_corrupt_current_usage_and_nonready_original(self) -> None:
        home = self._home()
        self.assertEqual(self._publish(home, False).status_code, 302)
        row = AssetUsage.objects.get(target_uuid=home.id, scope=UsageScope.PAGE_CURRENT,
                                     slot="works", position=1)
        usages = list(AssetUsage.objects.filter(target_uuid=home.id).values())
        for corruption in ("missing", "extra", "position", "slot", "staged", "purpose"):
            with self.subTest(corruption=corruption):
                if corruption == "staged":
                    Asset.objects.filter(pk=row.asset_id).update(state=AssetState.STAGED)
                elif corruption == "purpose":
                    Asset.objects.filter(pk=row.asset_id).update(purpose=AssetPurpose.SITE_ASSET)
                elif corruption == "missing":
                    AssetUsage.objects.filter(pk=row.id).delete()
                elif corruption == "extra":
                    AssetUsage.objects.create(asset_id=row.asset_id, target_uuid=home.id,
                                              scope=UsageScope.PAGE_CURRENT, slot="extra", position=0)
                else:
                    AssetUsage.objects.filter(pk=row.id).update(**{corruption: 99 if corruption == "position" else "wrong"})
                before = self._state()
                response = self._publish(home)
                self.assertEqual((response.status_code, response.content), (503, b"PRIVATE_DATA_UNAVAILABLE"))
                self.assertEqual(self._state(), before)
                AssetUsage.objects.filter(target_uuid=home.id).delete()
                AssetUsage.objects.bulk_create([AssetUsage(**values) for values in usages])
                Asset.objects.filter(pk=row.asset_id).update(state=AssetState.READY,
                                                             purpose=AssetPurpose.GALLERY_ORIGINAL)
        self.assertEqual(self._publish(home).status_code, 302)
        self.assertEqual(self.get("/").status_code, 200)

    def test_home_delete_preview_rejects_current_and_previous_usage_corruption(self) -> None:
        home = self._home()
        self.assertEqual(self._save(home, steps=[]).status_code, 302)
        for scope in (UsageScope.PAGE_CURRENT, UsageScope.PAGE_PREVIOUS):
            with self.subTest(scope=scope):
                row = AssetUsage.objects.get(target_uuid=home.id, scope=scope, slot="works", position=1)
                AssetUsage.objects.filter(pk=row.id).update(position=99)
                before = self._state()
                response = self.client.get(f"/manage/pages/{home.id}/delete/")
                self.assertEqual((response.status_code, response.content), (503, b"PRIVATE_DATA_UNAVAILABLE"))
                self.assertEqual(self._state(), before)
                AssetUsage.objects.filter(pk=row.id).update(position=row.position)
        content = PageContent.objects.get(page=home)
        corrupt = copy.deepcopy(content.previous_payload)
        corrupt["schema_version"] = 999
        PageContent.objects.filter(page=home).update(previous_payload=corrupt,
                                                    previous_hash=canonical_payload_hash(corrupt))
        before = self._state()
        response = self.client.get(f"/manage/pages/{home.id}/delete/")
        self.assertEqual((response.status_code, response.content), (503, b"PRIVATE_DATA_UNAVAILABLE"))
        self.assertEqual(self._state(), before)

    def test_gallery_catalog_hide_show_preserves_direct_album_and_bound_home_viewer(self) -> None:
        self._home()
        page, album, _assets, urls, target = self._bind_first_work_to_album(photo_count=3)
        catalog = page.parent
        before = self._gallery_data()
        for visible in (False, True):
            self.assertEqual(self._publish(catalog, visible).status_code, 302)
            response, document = self._public_document(target)
            self.assertEqual([photo.url for photo in document.photos], urls)
            self.assertEqual(len(document.breadcrumbs), 2 if visible else 1)
            if visible:
                self.assertContains(response, 'class="es-gallery-back"><a href="/gallery-of-works/"')
            else:
                self.assertNotContains(response, 'class="es-gallery-back"')
            home, home_document = self._public_document("/")
            self.assertEqual([photo.url for photo in home_document.works[0].photos], urls)
            self.assertContains(home, 'data-gallery-dialog')
            if not visible:
                hidden = self.get("/gallery-of-works/")
                self.assertEqual((hidden.status_code, hidden.content), (200, b""))
                self.assertIn("noindex", hidden["X-Robots-Tag"])
                self.assertNotIn(catalog.name, [crumb.label for crumb in document.breadcrumbs])
                self.assertIn(page.id, [item.page_id for item in project_public_navigation()])
            self.assertEqual(self._gallery_data(), before)
        self.assertEqual(self._publish(page, False).status_code, 302)
        hidden_home, document = self._public_document("/")
        self.assertNotIn(target, [work.target for work in document.works])
        self.assertNotContains(hidden_home, urls[0])
        self.assertEqual(self._gallery_data(), before)

    def test_hidden_gallery_parent_missing_wrong_kind_and_cycle_are_rejected(self) -> None:
        self._home()
        page, _album, _assets, _urls, target = self._bind_first_work_to_album(photo_count=3)
        catalog = page.parent
        self.assertEqual(self._publish(catalog, False).status_code, 302)
        Page.objects.filter(pk=page.id).update(parent=None)
        self.assertEqual(self.get(target).status_code, 503)
        self.assertEqual(self.get("/").status_code, 503)
        Page.objects.filter(pk=page.id).update(parent=catalog)
        Page.objects.filter(pk=catalog.id).update(kind=PageKind.ARTICLES_CATALOG)
        self.assertEqual(self.get(target).status_code, 503)
        self.assertEqual(self.get("/").status_code, 503)
        Page.objects.filter(pk=catalog.id).update(kind=PageKind.GALLERY_CATALOG, parent=page)
        self.assertEqual(self.get(target).status_code, 503)
        self.assertEqual(self.get("/").status_code, 503)

    def test_news_catalog_hide_show_promotes_exact_three_articles_without_route_changes(self) -> None:
        catalog, articles = self._news()
        routes = list(Route.objects.order_by("id").values())
        for visible in (False, True):
            self.assertEqual(self._publish(catalog, visible).status_code, 302)
            for position, article in enumerate(articles):
                response, document = self._public_document(f"/news/item-{position}")
                self.assertContains(response, f"NEWS_BODY_{position}")
                self.assertEqual(len(document.breadcrumbs), 2 if visible else 1)
                self.assertEqual(document.breadcrumbs[-1].target, f"/news/item-{position}")
                if not visible:
                    self.assertIn(article.id, [item.page_id for item in project_public_navigation()])
            self.assertEqual(Page.objects.filter(parent=catalog).count(), 3)
            self.assertEqual(list(Route.objects.order_by("id").values()), routes)
            news = self.get("/news/")
            self.assertEqual(news.status_code, 200)
            if not visible:
                self.assertEqual(news.content, b"")
                self.assertIn("noindex", news["X-Robots-Tag"])

    def test_hidden_news_parent_primary_identity_stays_exact_and_show_audit_failure_rolls_back(self) -> None:
        catalog, _articles = self._news()
        self.assertEqual(self._publish(catalog, False).status_code, 302)
        Route.objects.filter(page=catalog, mode="PRIMARY").update(target="/wrong-news/")
        self.assertEqual(self.get("/news/item-0").status_code, 503)
        Route.objects.filter(page=catalog, mode="PRIMARY").update(target="/news/")
        self.assertEqual(self.get("/news/item-0").status_code, 200)
        before = self._state()
        with patch("modules.pages.commands.append_event", side_effect=RuntimeError("synthetic audit failure")):
            self.assertEqual(self._publish(catalog).status_code, 503)
        self.assertEqual(self._state(), before)
        self.assertEqual(self.get("/news/item-0").status_code, 200)
