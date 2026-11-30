from __future__ import annotations

import copy
from unittest.mock import patch

from django.test import Client, TestCase

from modules.media.models import AssetUsage, UsageScope

from .. import public
from ..content import canonical_payload_hash
from ..models import Page, PageContent, PageKind, Route, RouteMode, SiteSettings
from . import test_public_home as home_fixtures
from .test_public_http import PublicHttpFixture


class PublicServiceCatalogTests(PublicHttpFixture, TestCase):
    # Import the module, not its TestCase, to avoid duplicate test discovery.
    _asset = home_fixtures.PublicHomeTests._asset
    _make_home = home_fixtures.PublicHomeTests._make_home

    def setUp(self) -> None:
        self.client = Client()
        self.make_base()
        self.master = self.make_page(PageKind.SERVICES_MASTER_CATALOG, target="/services/")
        self.section = self._child(PageKind.SERVICE_CATALOG, "/services/service-1/", self.master)
        self.detail = self._child(PageKind.SERVICE_DETAIL, "/services/service-1/exact-work", self.section)
        self.home, self.home_payload = self._make_home()

    def _child(self, kind, target, parent, *, published=True):
        page = self.make_page(kind, target=target, published=published)
        page.parent = parent
        page.save(update_fields=("parent",))
        return page

    def _save_home(self, payload):
        PageContent.objects.filter(page=self.home).update(
            current_payload=payload, current_hash=canonical_payload_hash(payload)
        )

    def _document(self):
        response = self.get("/services/")
        self.assertEqual(response.status_code, 200)
        return response, response.context["document"]

    def _set_intro(self, page, intro):
        payload = copy.deepcopy(PageContent.objects.get(page=page).current_payload)
        payload["fields"]["intro"] = intro
        PageContent.objects.filter(page=page).update(
            current_payload=payload, current_hash=canonical_payload_hash(payload)
        )

    def _legacy_group(self, *, target="/services/service-1/", label="Старый раздел"):
        return (
            f'<h2><a href="{target}"><strong>{label}</strong></a></h2>'
            f'<ul><li><a href="{target}old-work"><strong>Старая услуга</strong></a></li></ul>'
        )

    def _race(self, mutation):
        original = public._service_catalog_home_snapshot
        calls = 0

        def capture():
            nonlocal calls
            result = original()
            calls += 1
            if calls == 1:
                mutation()
            return result

        with patch.object(public, "_service_catalog_home_snapshot", side_effect=capture):
            self.assertEqual(self.get("/services/").status_code, 503)
        self.assertGreaterEqual(calls, 2)

    def test_exact_ssr_children_and_head_with_unbound_cover(self):
        response, document = self._document()
        service = self.home_payload["fields"]["home_profile"]["services"][0]
        section = document.sections[0]
        self.assertEqual(section.image.url, f'/media/img/{service["asset_id"]}/main.webp')
        self.assertEqual(section.image.alt, service["alt"])
        self.assertContains(response, 'href="/services/service-1/exact-work"')
        self.assertContains(response, section.image.url)
        self.assertContains(response, "es-services-wide")
        head = self.client.head("/services/", HTTP_X_ESTAKADA_REQUEST_TARGET="/services/")
        self.assertEqual((head.status_code, head.content), (200, b""))

    def test_binding_survives_rename_reorder_and_stale_profile_url(self):
        payload = copy.deepcopy(self.home_payload)
        service = payload["fields"]["home_profile"]["services"][0]
        service.update(source_page_id=str(self.section.id), url="/old-cover-target/")
        self._save_home(payload)
        self.section.name = "Новое имя <раздела>"
        self.section.position = 50
        self.section.save(update_fields=("name", "position"))
        second = self._child(PageKind.SERVICE_CATALOG, "/services/new-section/", self.master)
        _, document = self._document()
        self.assertEqual([item.target for item in document.sections], ["/services/new-section/", "/services/service-1/"])
        self.assertIsNone(document.sections[0].image)
        self.assertEqual(document.sections[1].label, self.section.name)
        self.assertEqual(document.sections[1].image.alt, service["alt"])
        self.assertNotEqual(second.id, self.section.id)

    def test_bound_card_never_falls_back_to_its_url(self):
        other = self._child(PageKind.SERVICE_CATALOG, "/services/other/", self.master)
        payload = copy.deepcopy(self.home_payload)
        payload["fields"]["home_profile"]["services"][0]["source_page_id"] = str(other.id)
        self._save_home(payload)
        _, document = self._document()
        self.assertIsNone(document.sections[0].image)
        self.assertIsNotNone(document.sections[1].image)

    def test_hidden_children_omitted_and_new_sections_have_no_cover(self):
        self.detail.is_published = False
        self.detail.save(update_fields=("is_published",))
        new = self._child(PageKind.SERVICE_CATALOG, "/services/new/", self.master)
        response, document = self._document()
        self.assertNotContains(response, 'href="/services/service-1/exact-work"')
        self.assertEqual(document.sections[0].items, ())
        self.assertEqual(document.sections[1].target, "/services/new/")
        self.assertIsNone(document.sections[1].image)
        new.is_published = False
        new.save(update_fields=("is_published",))
        self.assertEqual(len(self._document()[1].sections), 1)

    def test_ambiguous_bound_unbound_and_bound_plus_unbound_are_rejected(self):
        for mode in ("bound", "unbound", "mixed"):
            with self.subTest(mode=mode):
                payload = copy.deepcopy(self.home_payload)
                cards = payload["fields"]["home_profile"]["services"]
                cards[1]["url"] = cards[0]["url"]
                if mode in {"bound", "mixed"}:
                    cards[0]["source_page_id"] = str(self.section.id)
                if mode == "bound":
                    cards[1]["source_page_id"] = str(self.section.id)
                self._save_home(payload)
                self.assertEqual(self.get("/services/").status_code, 503)

    def test_absent_hidden_legacy_and_wrong_kind_home_have_no_cover(self):
        original = copy.deepcopy(self.home_payload)
        self.home.is_published = False
        self.home.save(update_fields=("is_published",))
        self.assertIsNone(self._document()[1].sections[0].image)
        self.home.is_published = True
        self.home.save(update_fields=("is_published",))
        legacy = copy.deepcopy(original)
        del legacy["fields"]["home_profile"]
        legacy["fields"]["media"] = {"hero": None, "service_cards": [], "process": [], "works": [], "brand_logos": []}
        AssetUsage.objects.filter(target_uuid=self.home.id, scope=UsageScope.PAGE_CURRENT).delete()
        self._save_home(legacy)
        self.assertIsNone(self._document()[1].sections[0].image)
        self.home.kind = PageKind.LEGACY_EMPTY_MAIN
        self.home.save(update_fields=("kind",))
        Route.objects.filter(page=self.home).update(outcome=PageKind.LEGACY_EMPTY_MAIN)
        self.assertIsNone(self._document()[1].sections[0].image)
        Route.objects.filter(page=self.home).update(target="/alternate-home/")
        self.assertIsNone(self._document()[1].sections[0].image)

    def test_deleted_home_page_leaves_catalog_available_without_cover(self):
        Page.objects.filter(pk=self.home.pk).delete()
        self.assertIsNone(self._document()[1].sections[0].image)

    def test_declared_home_hash_schema_or_usage_corruption_is_rejected(self):
        content = PageContent.objects.get(page=self.home)
        PageContent.objects.filter(pk=content.pk).update(current_hash="0" * 64)
        self.assertEqual(self.get("/services/").status_code, 503)
        self._save_home(self.home_payload)
        payload = copy.deepcopy(self.home_payload)
        payload["fields"]["home_profile"]["unexpected"] = True
        self._save_home(payload)
        self.assertEqual(self.get("/services/").status_code, 503)
        self._save_home(self.home_payload)
        AssetUsage.objects.filter(target_uuid=self.home.id, slot="service_cards", position=0).delete()
        self.assertEqual(self.get("/services/").status_code, 503)

    def test_home_has_no_reviews_gallery_or_price_source_dependencies(self):
        # Base fixtures deliberately lack Reviews/Gallery PageContent and albums.
        with patch.object(public, "project_home", side_effect=AssertionError("full HOME dependency")), \
             patch.object(public, "_capture_home_sources", side_effect=AssertionError("source dependency")), \
             patch.object(public, "project_reviews", side_effect=AssertionError("reviews dependency")), \
             patch.object(public, "_capture_home_work_gallery", side_effect=AssertionError("gallery dependency")):
            self._document()

    def test_internal_catalog_fallback_cover_reads_home_but_empty_catalog_does_not_read_cover(self):
        response = self.get("/services/service-1/")
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(response.context["document"].sections[0].image)
        self.detail.is_published = False
        self.detail.save(update_fields=("is_published",))
        with patch.object(public, "_service_catalog_home_snapshot", side_effect=AssertionError("no children")):
            response = self.get("/services/service-1/")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["document"].is_master)
        self.assertIsNone(response.context["document"].sections[0].image)
        self.assertNotContains(response, "es-services-wide")

    def test_home_current_hash_generation_and_publication_races_are_rejected(self):
        for field, value in (("current_hash", "f" * 64), ("generation", 2)):
            with self.subTest(field=field):
                original = PageContent.objects.get(page=self.home)
                try:
                    self._race(lambda: PageContent.objects.filter(page=self.home).update(**{field: value}))
                finally:
                    PageContent.objects.filter(page=self.home).update(**{field: getattr(original, field)})
        self._race(lambda: Page.objects.filter(pk=self.home.pk).update(is_published=False))

    def test_no_cover_snapshot_still_detects_absent_hidden_legacy_wrong_kind_races(self):
        route = Route.objects.get(page=self.home, mode=RouteMode.PRIMARY)
        Route.objects.filter(pk=route.pk).update(target="/alternate-home/")
        self._race(lambda: Route.objects.filter(pk=route.pk).update(target="/"))
        Page.objects.filter(pk=self.home.pk).update(is_published=False)
        self._race(lambda: Page.objects.filter(pk=self.home.pk).update(is_published=True))
        payload = copy.deepcopy(self.home_payload)
        del payload["fields"]["home_profile"]
        payload["fields"]["media"] = {"hero": None, "service_cards": [], "process": [], "works": [], "brand_logos": []}
        AssetUsage.objects.filter(target_uuid=self.home.id).delete()
        self._save_home(payload)
        self._race(lambda: PageContent.objects.filter(page=self.home).update(generation=2))
        Page.objects.filter(pk=self.home.pk).update(kind=PageKind.LEGACY_EMPTY_MAIN)
        Route.objects.filter(page=self.home).update(outcome=PageKind.LEGACY_EMPTY_MAIN)
        self._race(lambda: Page.objects.filter(pk=self.home.pk).update(is_published=False))

    def test_home_primary_route_race_is_rejected(self):
        self._race(lambda: Route.objects.filter(page=self.home).update(target="/moved-home/"))

    def test_catalog_content_kind_parent_publication_and_structure_races_are_rejected(self):
        changes = (
            lambda: PageContent.objects.filter(page=self.master).update(generation=2),
            lambda: PageContent.objects.filter(page=self.master).update(current_hash="e" * 64),
            lambda: Page.objects.filter(pk=self.master.pk).update(is_published=False),
            lambda: Page.objects.filter(pk=self.master.pk).update(parent_id=self.home.id),
            lambda: Page.objects.filter(pk=self.master.pk).update(kind=PageKind.SERVICE_CATALOG),
            lambda: SiteSettings.objects.filter(pk=self.settings.pk).update(structure_generation=2),
            lambda: SiteSettings.objects.filter(pk=self.settings.pk).update(settings_generation=2),
        )
        for mutation in changes:
            with self.subTest(mutation=mutation):
                try:
                    self._race(mutation)
                finally:
                    PageContent.objects.filter(page=self.master).update(generation=1, current_hash=canonical_payload_hash(self.master.content.current_payload))
                    Page.objects.filter(pk=self.master.pk).update(is_published=True, parent_id=None, kind=PageKind.SERVICES_MASTER_CATALOG)
                    SiteSettings.objects.filter(pk=self.settings.pk).update(structure_generation=1, settings_generation=1)

    def test_no_cover_catalog_race_is_still_rejected(self):
        Page.objects.filter(pk=self.home.pk).update(is_published=False)
        self._race(lambda: PageContent.objects.filter(page=self.master).update(generation=2))

    def test_deleted_catalog_during_projection_is_a_closed_response(self):
        self.detail.delete()
        self.section.delete()
        self.assertEqual(self._document()[1].sections, ())
        self._race(lambda: self.master.delete())

    def test_imported_navigation_intro_is_removed_without_empty_wrapper_or_writes(self):
        intro = "".join(self._legacy_group(target=f"/services/old-{index}/") for index in range(5))
        self._set_intro(self.master, intro)
        before = list(PageContent.objects.order_by("page_id").values())
        response, document = self._document()
        self.assertEqual(document.intro, "")
        self.assertNotContains(response, "es-catalog-intro")
        self.assertNotContains(response, "Старая услуга")
        self.assertContains(response, 'href="/services/service-1/exact-work"')
        head = self.client.head("/services/", HTTP_X_ESTAKADA_REQUEST_TARGET="/services/")
        self.assertEqual((head.status_code, head.content), (200, b""))
        self.assertEqual(list(PageContent.objects.order_by("page_id").values()), before)

    def test_narrative_before_between_and_after_imported_groups_is_preserved_exactly(self):
        before = "<p>Самостоятельное <strong>описание</strong>.</p>"
        middle = "<h2>Почему выбирают нас</h2><p>Важный текст.</p>"
        after = "<p>Заключение.</p>"
        self._set_intro(self.master, before + self._legacy_group() + middle + self._legacy_group(target="/services/stale/") + after)
        response, document = self._document()
        self.assertEqual(document.intro, before + middle + after)
        self.assertContains(response, before + middle + after)
        self.assertNotContains(response, "Старый раздел")

    def test_custom_nonservice_and_mixed_rich_lists_are_preserved_exactly(self):
        examples = (
            '<h2>Самостоятельный заголовок</h2><ul><li>Важный пункт.</li></ul>',
            self._legacy_group(target="/articles/topic/"),
            '<h2><a href="/services/service-1/">Без strong</a></h2><ul><li>Текст.</li></ul>',
            '<h2><a href="/services/service-1/"><strong>Условия</strong></a></h2><ul><li><a href="/services/service-1/work"><strong>Работа</strong></a></li><li>Самостоятельное пояснение.</li></ul>',
            '<h2><a href="/services/service-1/"><strong>Условия</strong></a></h2><ul><li><a href="/articles/other/"><strong>Другая тема</strong></a></li></ul>',
            '<h2><a href="/services/service-1/"><strong>Условия</strong></a></h2><ul><li><a href="/services/different/work"><strong>Другая услуга</strong></a></li></ul>',
        )
        for intro in examples:
            with self.subTest(intro=intro):
                self._set_intro(self.master, intro)
                response, document = self._document()
                self.assertEqual(document.intro, intro)
                self.assertContains(response, intro)

    def test_imported_navigation_stays_removed_after_section_rename_and_hide(self):
        self._set_intro(self.master, self._legacy_group())
        Page.objects.filter(pk=self.section.pk).update(name="Переименованный раздел")
        response, document = self._document()
        self.assertEqual(document.intro, "")
        self.assertContains(response, "Переименованный раздел")
        self.assertNotContains(response, "Старый раздел")
        Page.objects.filter(pk=self.section.pk).update(is_published=False)
        response, document = self._document()
        self.assertEqual(document.intro, "")
        self.assertNotContains(response, "Старый раздел")
        self.assertContains(response, 'href="/services/service-1/exact-work"')

    def test_section_only_intro_is_not_filtered(self):
        intro = "<h2>Самостоятельный раздел</h2><p>Содержательное описание.</p>"
        self._set_intro(self.section, intro)
        response = self.get("/services/service-1/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["document"].intro, intro)

    def _attach_media(self, page, slot="hero"):
        asset = self._asset()
        payload = copy.deepcopy(PageContent.objects.get(page=page).current_payload)
        payload["fields"]["media"][slot] = str(asset.id) if slot == "hero" else [str(asset.id)]
        PageContent.objects.filter(page=page).update(current_payload=payload, current_hash=canonical_payload_hash(payload))
        AssetUsage.objects.create(asset=asset, scope=UsageScope.PAGE_CURRENT, target_uuid=page.id, slot=slot, position=0)
        return asset

    def _overview(self):
        page = self._child(PageKind.SERVICE_SECTION_OVERVIEW, "/services/overview/", self.master)
        child = self._child(PageKind.SERVICE_DETAIL, "/services/overview/exact-child", page)
        return page, child

    def _internal(self, page):
        target = Route.objects.get(page=page, mode=RouteMode.PRIMARY).target
        response = self.get(target)
        self.assertEqual(response.status_code, 200)
        return response, response.context["document"]

    def _internal_race(self, page, mutation):
        target = Route.objects.get(page=page, mode=RouteMode.PRIMARY).target
        original = public._typed_navigation_path

        def navigation(current, items):
            result = original(current, items)
            if current.pk == page.pk:
                mutation()
            return result

        with patch.object(public, "_typed_navigation_path", side_effect=navigation):
            self.assertEqual(self.get(target).status_code, 503)

    def test_internal_catalog_own_hero_skips_cover_lookup_but_validates_shared_works(self):
        asset = self._attach_media(self.section)
        with patch.object(public, "_service_catalog_home_snapshot", side_effect=AssertionError("own hero")):
            response, document = self._internal(self.section)
        self.assertEqual(document.sections[0].image.url, f"/media/img/{asset.id}/main.webp")
        self.assertContains(response, document.sections[0].image.url, count=1)
        self.assertEqual(len(document.related_works), 6)
        PageContent.objects.filter(page=self.home).update(current_hash="0" * 64)
        with patch.object(public, "_service_catalog_home_snapshot", side_effect=AssertionError("own hero")):
            self.assertEqual(self.get("/services/service-1/").status_code, 503)

    def test_internal_catalog_bound_cover_uses_identity_after_rename(self):
        payload = copy.deepcopy(self.home_payload)
        payload["fields"]["home_profile"]["services"][0].update(source_page_id=str(self.section.id), url="/previous-url/")
        self._save_home(payload)
        Page.objects.filter(pk=self.section.pk).update(name="Изменённый каталог")
        response, document = self._internal(self.section)
        self.assertIsNotNone(document.sections[0].image)
        self.assertEqual(document.sections[0].label, "Изменённый каталог")
        self.assertContains(response, 'href="/services/service-1/exact-work"')

    def test_internal_catalog_missing_hidden_legacy_home_is_not_required(self):
        Page.objects.filter(pk=self.home.pk).update(is_published=False)
        self.assertIsNone(self._internal(self.section)[1].sections[0].image)
        Page.objects.filter(pk=self.home.pk).update(is_published=True)
        Route.objects.filter(page=self.home).update(target="/alternate-home/")
        self.assertIsNone(self._internal(self.section)[1].sections[0].image)
        Route.objects.filter(page=self.home).update(target="/")
        payload = copy.deepcopy(self.home_payload)
        del payload["fields"]["home_profile"]
        payload["fields"]["media"] = {"hero": None, "service_cards": [], "process": [], "works": [], "brand_logos": []}
        AssetUsage.objects.filter(target_uuid=self.home.pk).delete()
        self._save_home(payload)
        self.assertIsNone(self._internal(self.section)[1].sections[0].image)

    def test_internal_catalog_ambiguous_and_corrupt_fallback_are_closed(self):
        payload = copy.deepcopy(self.home_payload)
        payload["fields"]["home_profile"]["services"][1]["url"] = "/services/service-1/"
        self._save_home(payload)
        self.assertEqual(self.get("/services/service-1/").status_code, 503)
        self._save_home(self.home_payload)
        AssetUsage.objects.filter(target_uuid=self.home.pk, slot="service_cards", position=0).delete()
        self.assertEqual(self.get("/services/service-1/").status_code, 503)

    def test_internal_catalog_declared_own_hero_corruption_does_not_fall_back(self):
        self._attach_media(self.section)
        AssetUsage.objects.filter(target_uuid=self.section.pk, slot="hero").delete()
        with patch.object(public, "_service_catalog_home_snapshot", side_effect=AssertionError("invalid own hero")):
            self.assertEqual(self.get("/services/service-1/").status_code, 503)

    def test_internal_catalog_fallback_home_race_is_closed_even_without_cover(self):
        Page.objects.filter(pk=self.home.pk).update(is_published=False)
        original = public._service_catalog_home_snapshot
        calls = 0

        def capture():
            nonlocal calls
            result = original()
            calls += 1
            if calls == 1:
                Page.objects.filter(pk=self.home.pk).update(is_published=True)
            return result

        with patch.object(public, "_service_catalog_home_snapshot", side_effect=capture):
            self.assertEqual(self.get("/services/service-1/").status_code, 503)
        self.assertEqual(calls, 2)

    def test_internal_catalog_current_content_and_route_races_are_closed(self):
        self._attach_media(self.section)
        self._internal_race(self.section, lambda: PageContent.objects.filter(page=self.section).update(generation=2))
        PageContent.objects.filter(page=self.section).update(generation=1)
        self._internal_race(self.section, lambda: Route.objects.filter(page=self.section).update(target="/services/moved/"))

    def test_overview_preserves_intro_body_table_hero_works_and_history(self):
        page, child = self._overview()
        hero = self._attach_media(page)
        work = self._attach_media(page, "works")
        payload = copy.deepcopy(PageContent.objects.get(page=page).current_payload)
        long_word = "Неразрывноеслово" * 60
        headers = "".join(f'<th scope="col">Столбец {index}</th>' for index in range(1, 14))
        cells = f'<td colspan="2">{long_word}</td>' + "".join(
            f"<td>Значение {index}</td>" for index in range(3, 14)
        )
        wide_table = f"<table><thead><tr>{headers}</tr></thead><tbody><tr>{cells}</tr></tbody></table>"
        payload["fields"]["intro"] = (
            "<p>Самостоятельное вступление.</p><h2>Условия обслуживания</h2>"
            "<p>Содержательное пояснение перед таблицей.</p><h3>Подробные параметры</h3>"
            + wide_table
        )
        table = '<table><thead><tr><th scope="col">Работа</th><th scope="col">Цена</th></tr></thead><tbody><tr><td>Осмотр</td><td>1000</td></tr></tbody></table>'
        payload["fields"]["body"] = "<h2>Полное описание</h2><p>Не удалять.</p>" + table
        PageContent.objects.filter(page=page).update(current_payload=payload, current_hash=canonical_payload_hash(payload), previous_payload=copy.deepcopy(payload), previous_hash=canonical_payload_hash(payload), previous_author=self.owner, previous_created_at=PageContent.objects.get(page=page).current_created_at)
        before = list(PageContent.objects.order_by("page_id").values())
        with patch.object(public, "_service_catalog_home_snapshot", side_effect=AssertionError("overview own media")):
            response, document = self._internal(page)
        self.assertEqual(document.intro, payload["fields"]["intro"])
        self.assertEqual(document.body, payload["fields"]["body"])
        self.assertEqual(document.hero.url, f"/media/img/{hero.id}/main.webp")
        self.assertEqual(document.works[0].url, f"/media/img/{work.id}/main.webp")
        self.assertContains(response, payload["fields"]["intro"], count=1)
        self.assertContains(response, payload["fields"]["body"], count=1)
        self.assertContains(response, document.hero.url, count=1)
        self.assertContains(response, document.works[0].url, count=1)
        self.assertContains(response, 'href="/services/overview/exact-child"')
        target = Route.objects.get(page=page, mode=RouteMode.PRIMARY).target
        head = self.client.head(target, HTTP_X_ESTAKADA_REQUEST_TARGET=target)
        self.assertEqual((head.status_code, head.content), (200, b""))
        self.assertEqual(list(PageContent.objects.order_by("page_id").values()), before)

    def test_overview_content_settings_and_route_races_are_closed(self):
        page, _ = self._overview()
        self._attach_media(page)
        self._internal_race(page, lambda: PageContent.objects.filter(page=page).update(current_hash="e" * 64))
        payload = PageContent.objects.get(page=page).current_payload
        PageContent.objects.filter(page=page).update(current_hash=canonical_payload_hash(payload))
        self._internal_race(page, lambda: SiteSettings.objects.filter(pk=self.settings.pk).update(settings_generation=2))
        SiteSettings.objects.filter(pk=self.settings.pk).update(settings_generation=1)
        self._internal_race(page, lambda: Route.objects.filter(page=page).update(target="/services/overview-moved/"))

    def test_internal_navigation_rename_reorder_create_hide_and_hidden_root(self):
        extra = self._child(PageKind.SERVICE_DETAIL, "/services/service-1/new-exact", self.section, published=False)
        Page.objects.filter(pk=self.detail.pk).update(name="Новое имя", position=50)
        Page.objects.filter(pk=extra.pk).update(is_published=True)
        response, document = self._internal(self.section)
        self.assertEqual([item.target for item in document.sections[0].items], ["/services/service-1/new-exact", "/services/service-1/exact-work"])
        self.assertEqual(document.sections[0].items[1].label, "Новое имя")
        Page.objects.filter(pk=extra.pk).update(is_published=False)
        Page.objects.filter(pk=self.master.pk).update(is_published=False)
        response, document = self._internal(self.section)
        self.assertEqual([item.target for item in document.sections[0].items], ["/services/service-1/exact-work"])
        self.assertContains(response, 'href="/services/service-1/exact-work"')
        self.assertNotContains(response, 'href="/services/service-1/new-exact"')

    def test_internal_catalog_prose_survives_known_navigation_filter_even_empty(self):
        prose = "<p>Содержательное описание.</p><h2>Условия</h2><p>Подробности.</p>"
        self._set_intro(self.section, self._legacy_group() + prose)
        response, document = self._internal(self.section)
        self.assertEqual(document.intro, prose)
        self.assertContains(response, prose)
        Page.objects.filter(pk=self.detail.pk).update(is_published=False)
        response, document = self._internal(self.section)
        self.assertEqual(document.sections[0].items, ())
        self.assertContains(response, prose)

    def test_leaf_detail_and_childless_catalog_do_not_gain_home_cover_dependencies(self):
        with patch.object(public, "_service_catalog_home_snapshot", side_effect=AssertionError("leaf")):
            response, document = self._internal(self.detail)
        self.assertEqual(document.children, ())
        self.assertContains(response, "Описание услуги")
        asset = self._attach_media(self.section)
        prose = "<p>Описание каталога сохраняется без подразделов.</p>"
        self._set_intro(self.section, prose)
        with patch.object(public, "_service_catalog_home_snapshot", side_effect=AssertionError("childless")):
            before, document = self._internal(self.section)
            self.assertContains(before, 'href="/services/service-1/exact-work"')
            self.assertEqual(document.sections[0].image.url, f"/media/img/{asset.id}/main.webp")
            Page.objects.filter(pk=self.detail.pk).update(is_published=False)
            hidden, document = self._internal(self.section)
            self.assertEqual(document.sections[0].items, ())
            self.assertEqual(document.sections[0].image.url, f"/media/img/{asset.id}/main.webp")
            self.assertContains(hidden, 'class="es-service-subcategories"')
            self.assertContains(hidden, 'class="es-service-subcategories-category is-current"')
            self.assertNotContains(hidden, 'href="/services/service-1/exact-work"')
            self.assertContains(hidden, prose)
            Page.objects.filter(pk=self.detail.pk).update(is_published=True)
            restored, document = self._internal(self.section)
            self.assertEqual(document.sections[0].image.url, f"/media/img/{asset.id}/main.webp")
            self.assertContains(restored, 'class="es-service-subcategories"')
            self.assertContains(restored, 'href="/services/service-1/exact-work"')
            self.assertContains(restored, prose)

    def test_overview_missing_hero_has_no_home_fallback_and_invalid_hero_is_closed(self):
        page, _ = self._overview()
        with patch.object(public, "_service_catalog_home_snapshot", side_effect=AssertionError("overview")):
            _, document = self._internal(page)
        self.assertIsNone(document.hero)
        self.assertEqual(len(document.children), 1)
        self._attach_media(page)
        AssetUsage.objects.filter(target_uuid=page.pk, slot="hero").delete()
        self.assertEqual(self.get("/services/overview/").status_code, 503)

    def test_overview_navigation_updates_keep_exact_links_with_hidden_master(self):
        page, child = self._overview()
        extra = self._child(PageKind.SERVICE_DETAIL, "/services/overview/new-exact", page, published=False)
        Page.objects.filter(pk=child.pk).update(name="Изменённая услуга", position=50)
        Page.objects.filter(pk=extra.pk).update(is_published=True)
        _, document = self._internal(page)
        self.assertEqual([item.target for item in document.children], ["/services/overview/new-exact", "/services/overview/exact-child"])
        self.assertEqual(document.children[1].label, "Изменённая услуга")
        Page.objects.filter(pk=extra.pk).update(is_published=False)
        Page.objects.filter(pk=self.master.pk).update(is_published=False)
        response, document = self._internal(page)
        self.assertEqual([item.target for item in document.children], ["/services/overview/exact-child"])
        self.assertContains(response, 'href="/services/overview/exact-child"')
        self.assertNotContains(response, 'href="/services/overview/new-exact"')

    def test_childless_overview_retains_own_hero_and_full_copy_without_home_cover(self):
        page, child = self._overview()
        self._attach_media(page)
        Page.objects.filter(pk=child.pk).update(is_published=False)
        with patch.object(public, "_service_catalog_home_snapshot", side_effect=AssertionError("childless overview")):
            response, document = self._internal(page)
        self.assertEqual(document.children, ())
        self.assertIsNotNone(document.hero)
        self.assertContains(response, "Вступление раздела")
        self.assertContains(response, "Описание раздела")

    def test_internal_shared_links_resolve_exact_nonhierarchical_targets_get_and_head(self):
        overview, _ = self._overview()
        for parent, target, hidden_target in (
            (self.section, "/legacy-exact-work/", "/hidden-legacy-exact-work/"),
            (overview, "/legacy-other-work/", "/hidden-legacy-other-work/"),
        ):
            with self.subTest(parent=parent.kind):
                child = self._child(PageKind.SERVICE_DETAIL, target, parent)
                Page.objects.filter(pk=child.pk).update(name="<узел>& точная ссылка")
                self._child(PageKind.SERVICE_DETAIL, hidden_target, parent, published=False)
                response, document = self._internal(parent)
                links = document.sections[0].items if parent.kind == PageKind.SERVICE_CATALOG else document.children
                self.assertContains(
                    response,
                    f'<a class="es-service-subcategories-link" href="{target}"><span>&lt;узел&gt;&amp; точная ссылка</span><span aria-hidden="true">↗</span></a>',
                    html=True,
                )
                self.assertContains(response, "&lt;узел&gt;&amp; точная ссылка")
                self.assertNotContains(response, "<узел>& точная ссылка")
                self.assertNotContains(response, f'href="{hidden_target}"')
                self.assertIn(target, [link.target for link in links])
                self.assertNotIn(hidden_target, [link.target for link in links])
                for link in links:
                    get_response = self.get(link.target, follow=False)
                    head_response = self.client.head(link.target, HTTP_X_ESTAKADA_REQUEST_TARGET=link.target)
                    self.assertEqual((get_response.status_code, head_response.status_code), (200, 200))
                    self.assertEqual(head_response.content, b"")
                    self.assertNotIn("Location", get_response.headers)
                    self.assertNotIn("Location", head_response.headers)

    def test_internal_flat_imported_navigation_removed_with_prose_history_and_hide_preserved(self):
        flat = (
            '<ul><li><a href="/services/service-1/exact-work"><strong>Старое имя работы</strong></a></li>'
            '<li><a href="/services/service-1/old-work/"><strong>Старая скрытая работа</strong></a></li></ul>'
        )
        self._set_intro(self.section, flat)
        response, document = self._internal(self.section)
        self.assertEqual(document.intro, "")
        self.assertNotContains(response, "es-catalog-intro")
        self.assertNotContains(response, "Старое имя работы")
        prose = "<p>Самостоятельное описание.<br>Продолжение.</p>"
        table = '<table><tbody><tr><th scope="row">Условие</th><td>Сохранить</td></tr></tbody></table>'
        # The rich-field schema rejects newlines; exercise offset handling
        # directly while keeping the HTTP fixture canonical and valid.
        self.assertEqual(
            public._service_catalog_intro(prose + "\n" + flat + table, internal_prefix="/services/service-1/"),
            prose + "\n" + table,
        )
        self._set_intro(self.section, prose + flat + table)
        content = PageContent.objects.get(page=self.section)
        PageContent.objects.filter(page=self.section).update(
            previous_payload=copy.deepcopy(content.current_payload),
            previous_hash=content.current_hash,
            previous_author=self.owner,
            previous_created_at=content.current_created_at,
        )
        before = list(PageContent.objects.order_by("page_id").values())
        Page.objects.filter(pk=self.detail.pk).update(name="Новое имя работы")
        response, document = self._internal(self.section)
        self.assertEqual(document.intro, prose + table)
        self.assertContains(response, prose + table, count=1)
        self.assertContains(response, 'href="/services/service-1/exact-work"')
        self.assertContains(response, "Новое имя работы")
        self.assertNotContains(response, "Старое имя работы")
        Page.objects.filter(pk=self.detail.pk).update(is_published=False)
        response, document = self._internal(self.section)
        self.assertEqual(document.intro, prose + table)
        self.assertContains(response, prose + table, count=1)
        self.assertNotContains(response, "Старая скрытая работа")
        self.assertNotContains(response, 'href="/services/service-1/exact-work"')
        head = self.client.head("/services/service-1/", HTTP_X_ESTAKADA_REQUEST_TARGET="/services/service-1/")
        self.assertEqual((head.status_code, head.content), (200, b""))
        self.assertEqual(list(PageContent.objects.order_by("page_id").values()), before)

    def test_internal_flat_filter_preserves_mixed_nested_off_prefix_lists_and_master(self):
        flat = '<ul><li><a href="/services/service-1/exact-work"><strong>Самостоятельная ссылка</strong></a></li></ul>'
        cases = (
            '<p>Содержательный текст.</p><ul><li>Самостоятельный пункт.</li></ul>',
            flat.replace("</ul>", "<li>Важное пояснение.</li></ul>"),
            flat.replace("</ul>", '<li><a href="/articles/topic/"><strong>Статья</strong></a></li></ul>'),
            flat.replace("</ul>", '<li><a href="https://example.test/topic"><strong>Внешний материал</strong></a></li></ul>'),
            '<ul><li><a href="/services/service-1/exact-work">Обычная ссылка без strong</a></li></ul>',
            "<blockquote>" + flat + "</blockquote>",
            "<ul><li>Пояснение" + flat + "</li></ul>",
            flat.replace("/services/service-1/exact-work", "/services/service-10/exact-work"),
            flat.replace("/services/service-1/exact-work", "/services/service-1/"),
            flat.replace("/services/service-1/exact-work", "/services/service-1/exact-work?page=1"),
        )
        for intro in cases:
            with self.subTest(intro=intro):
                self._set_intro(self.section, intro)
                response, document = self._internal(self.section)
                self.assertEqual(document.intro, intro)
                self.assertContains(response, intro, count=1)
        self._set_intro(self.master, flat)
        response, document = self._document()
        self.assertEqual(document.intro, flat)
        self.assertContains(response, flat, count=1)
        # Fragment hrefs are invalid canonical rich content even before filtering.
        self._set_intro(self.section, flat.replace("exact-work", "exact-work#fragment"))
        self.assertEqual(self.get("/services/service-1/").status_code, 503)
