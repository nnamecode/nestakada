from __future__ import annotations

import copy
import uuid
from unittest.mock import patch

from django.test import Client, TestCase

from modules.gallery.models import GalleryPhoto
from modules.media.models import Asset, AssetFile, AssetPurpose, AssetState, AssetUsage, FileKind, MediaType, UsageScope

from .. import public
from ..content import canonical_payload_hash
from ..models import Page, PageContent, PageKind, Route, RouteMode, SiteSettings
from . import test_public_home as home_fixtures
from .test_public_http import PublicHttpFixture


class ServiceRestorationTests(PublicHttpFixture, TestCase):
    _asset = home_fixtures.PublicHomeTests._asset
    _make_home = home_fixtures.PublicHomeTests._make_home
    _save_payload = home_fixtures.PublicHomeTests._save_payload
    _bind_first_work_to_album = home_fixtures.PublicHomeTests._bind_first_work_to_album

    def setUp(self):
        self.client = Client()
        self.make_base()
        self.page, self.payload = self._make_home()
        self.master = self.make_page(PageKind.SERVICES_MASTER_CATALOG, target="/services/")
        self.catalog = self._service(PageKind.SERVICE_CATALOG, "/services/service-1/", self.master)
        self.detail = self._service(PageKind.SERVICE_DETAIL, "/services/service-1/detail", self.catalog)
        self.overview = self._service(PageKind.SERVICE_SECTION_OVERVIEW, "/services/overview/", self.master)
        self._service(PageKind.SERVICE_DETAIL, "/services/overview/child", self.overview)

    def _service(self, kind, target, parent):
        page = self.make_page(kind, target=target)
        page.parent = parent
        page.save(update_fields=("parent",))
        return page

    def _target(self, page):
        return Route.objects.get(page=page, mode=RouteMode.PRIMARY).target

    def _response(self, page):
        response = self.get(self._target(page))
        self.assertEqual(response.status_code, 200)
        return response, response.context["document"]

    def _families(self):
        return self.catalog, self.overview, self.detail

    def _state(self):
        return {
            "content": list(PageContent.objects.order_by("page_id").values()),
            "usages": list(AssetUsage.objects.order_by("id").values()),
            "assets": list(Asset.objects.order_by("id").values()),
            "files": list(AssetFile.objects.order_by("id").values()),
            "photos": list(GalleryPhoto.objects.order_by("id").values()),
        }

    def _write(self, page, payload):
        content = PageContent.objects.get(page=page)
        current_usages = list(AssetUsage.objects.filter(target_uuid=page.pk, scope=UsageScope.PAGE_CURRENT).values("asset_id", "slot", "position"))
        AssetUsage.objects.filter(target_uuid=page.pk, scope=UsageScope.PAGE_PREVIOUS).delete()
        AssetUsage.objects.bulk_create([
            AssetUsage(target_uuid=page.pk, scope=UsageScope.PAGE_PREVIOUS, **usage)
            for usage in current_usages
        ])
        PageContent.objects.filter(page=page).update(
            current_payload=payload, current_hash=canonical_payload_hash(payload), generation=content.generation + 1,
            previous_payload=content.current_payload, previous_hash=content.current_hash,
            previous_author=content.current_author, previous_created_at=content.current_created_at,
        )

    def _media(self, page, slot, assets):
        payload = copy.deepcopy(PageContent.objects.get(page=page).current_payload)
        payload["fields"]["media"][slot] = [str(asset.id) for asset in assets]
        self._write(page, payload)
        for position, asset in enumerate(assets):
            AssetUsage.objects.create(asset=asset, scope=UsageScope.PAGE_CURRENT, target_uuid=page.pk, slot=slot, position=position)

    def _approved_asset(self, asset_id):
        asset = Asset.objects.create(id=asset_id, purpose=AssetPurpose.CONTENT, state=AssetState.READY, source_sha256="a" * 64)
        AssetFile.objects.create(asset=asset, kind=FileKind.MAIN, storage_key=f"img/{asset.id}/main.webp", sha256="b" * 64, byte_size=1024, mime_type=MediaType.WEBP, width=800, height=600)
        return asset

    def test_three_service_families_render_six_shared_viewers_exact_link_and_keep_history(self):
        before = self._state()
        for page in self._families():
            with self.subTest(kind=page.kind):
                response, document = self._response(page)
                self.assertEqual(len(document.related_works), 6)
                self.assertContains(response, 'data-gallery-open="0"', count=6)
                self.assertContains(response, "data-gallery-dialog", count=6)
                self.assertContains(response, 'href="/gallery-of-works/"')
                self.assertContains(response, "/static/pages/public_gallery.css?v=5")
                self.assertContains(response, "/static/pages/public_gallery.js?v=5")
                self.assertContains(response, "data-gallery-prev", count=6)
                self.assertContains(response, "data-gallery-next", count=6)
                target = self._target(page)
                head = self.client.head(target, HTTP_X_ESTAKADA_REQUEST_TARGET=target)
                self.assertEqual((head.status_code, head.content), (200, b""))
        self.assertEqual(self._state(), before)

    def test_absent_canonical_hidden_legacy_and_deleted_home_are_optional(self):
        def assert_no_related():
            before = self._state()
            for page in self._families():
                response, document = self._response(page)
                self.assertEqual(document.related_works, ())
                self.assertNotContains(response, 'class="es-work-card"')
            self.assertEqual(self._state(), before)

        Page.objects.filter(pk=self.page.pk).update(is_published=False)
        assert_no_related()
        Page.objects.filter(pk=self.page.pk).update(is_published=True)
        Route.objects.filter(page=self.page).update(target="/alternate-home/")
        assert_no_related()
        Route.objects.filter(page=self.page).update(target="/")
        payload = copy.deepcopy(self.payload)
        del payload["fields"]["home_profile"]
        payload["fields"]["media"] = {"hero": None, "service_cards": [], "process": [], "works": [], "brand_logos": []}
        self._write(self.page, payload)
        AssetUsage.objects.filter(target_uuid=self.page.pk, scope=UsageScope.PAGE_CURRENT).delete()
        assert_no_related()
        extra = self._asset()
        usage = AssetUsage.objects.create(
            asset=extra, scope=UsageScope.PAGE_CURRENT, target_uuid=self.page.pk, slot="service_cards", position=0,
        )
        before = self._state()
        for page in self._families():
            self.assertEqual(self.get(self._target(page)).status_code, 503)
        self.assertEqual(self._state(), before)
        usage.delete()
        assert_no_related()
        Page.objects.filter(pk=self.page.pk).delete()
        assert_no_related()

    def test_explicit_owned_work_images_override_related_home_without_reading_home(self):
        for page in (self.overview, self.detail):
            self._media(page, "works", [self._asset()])
        hero = self._asset()
        columns = "".join(f'<th scope="col">Столбец {index}</th>' for index in range(13))
        cells = "".join(f"<td>Значение {index}</td>" for index in range(13))
        intro = "<p>" + "Д" * 4000 + "</p><table><thead><tr>" + columns + "</tr></thead><tbody><tr>" + cells + "</tr></tbody></table>"
        payload = copy.deepcopy(PageContent.objects.get(page=self.detail).current_payload)
        payload["fields"]["intro"] = intro
        payload["fields"]["media"]["hero"] = str(hero.pk)
        self._write(self.detail, payload)
        AssetUsage.objects.create(asset=hero, scope=UsageScope.PAGE_CURRENT, target_uuid=self.detail.pk, slot="hero", position=0)
        before = self._state()
        with patch.object(public, "_optional_service_home_snapshot", side_effect=AssertionError("explicit owned works")):
            for page in (self.overview, self.detail):
                response, document = self._response(page)
                self.assertEqual(len(document.works), 1)
                self.assertEqual(document.related_works, ())
                self.assertContains(response, 'class="es-content-works"')
                self.assertContains(response, document.works[0].url)
                self.assertNotContains(response, "data-gallery-open")
                if page.pk == self.detail.pk:
                    self.assertEqual(document.hero.url, f"/media/img/{hero.pk}/main.webp")
                    self.assertEqual(document.intro, intro)
                    self.assertContains(response, '<div class="es-content-intro">' + intro + "</div>", count=1)
                    self.assertContains(response, 'class="es-service-subcategories"', count=1)
                    self.assertNotContains(response, 'class="es-content-hero"')
                    target = self._target(page)
                    head = self.client.head(target, HTTP_X_ESTAKADA_REQUEST_TARGET=target)
                    self.assertEqual((head.status_code, head.content), (200, b""))
        self.assertEqual(self._state(), before)

    def test_unrelated_home_service_and_price_sources_are_ignored_but_usage_proof_is_required(self):
        bad = self._service(PageKind.SERVICE_DETAIL, "/services/unrelated-broken-source", self.catalog)
        PageContent.objects.filter(page=bad).update(current_hash="0" * 64)
        payload = copy.deepcopy(self.payload)
        profile = payload["fields"]["home_profile"]
        profile["services"][0]["source_page_id"] = str(bad.pk)
        profile["prices"][0]["source_page_id"] = str(bad.pk)
        profile["prices"][0]["rows"][0].update(source_page_id=str(bad.pk), source_row_id=str(uuid.uuid4()))
        self._write(self.page, payload)
        for page in self._families():
            self.assertEqual(len(self._response(page)[1].related_works), 6)
        AssetUsage.objects.filter(target_uuid=self.page.pk, slot="service_cards", position=0).delete()
        for page in self._families():
            self.assertEqual(self.get(self._target(page)).status_code, 503)

    def test_bound_gallery_photos_hide_show_transparent_parent_and_race(self):
        album_page, album, _, urls, _ = self._bind_first_work_to_album()
        _, document = self._response(self.detail)
        self.assertEqual([image.url for image in document.related_works[0].photos], urls)
        self.assertEqual(len(document.related_works), 6)
        Page.objects.filter(pk=album_page.pk).update(is_published=False)
        self.assertEqual(len(self._response(self.detail)[1].related_works), 5)
        Page.objects.filter(pk=album_page.pk).update(is_published=True)
        Page.objects.filter(pk=album_page.parent_id).update(is_published=False)
        _, document = self._response(self.detail)
        self.assertEqual([image.url for image in document.related_works[0].photos], urls)
        self.assertEqual(len(document.related_works), 6)
        original = public._capture_home_work_gallery
        changed = False

        def capture(item, sources, cover):
            nonlocal changed
            result = original(item, sources, cover)
            if item["source_page_id"] == str(album_page.pk) and not changed:
                changed = True
                GalleryPhoto.objects.filter(album=album, position=0).update(alt="Изменено во время чтения")
            return result

        with patch.object(public, "_capture_home_work_gallery", side_effect=capture):
            self.assertEqual(self.get(self._target(self.detail)).status_code, 503)
        self.assertTrue(changed)

    def test_all_families_reject_service_content_settings_and_route_drift(self):
        original = public._service_related_works
        cover_id = self.payload["fields"]["home_profile"]["services"][0]["asset_id"]
        cover_file = AssetFile.objects.get(asset_id=cover_id, kind=FileKind.MAIN)
        home_before = PageContent.objects.get(page=self.page)
        self.assertEqual(self._response(self.catalog)[1].sections[0].image.width, cover_file.width)
        content_before = self._state()["content"]

        def change_cover_before_related_snapshot():
            # Cover A was projected already. Related works captures stable B,
            # so only the final cover recapture can reject this mixed response.
            AssetFile.objects.filter(pk=cover_file.pk).update(width=cover_file.width + 1)
            return original()

        try:
            with patch.object(public, "_service_related_works", side_effect=change_cover_before_related_snapshot) as related:
                self.assertEqual(self.get(self._target(self.catalog)).status_code, 503)
            related.assert_called_once()
            self.assertEqual(AssetFile.objects.get(pk=cover_file.pk).width, cover_file.width + 1)
            self.assertEqual(self._state()["content"], content_before)
            home_after = PageContent.objects.get(page=self.page)
            self.assertEqual((home_after.generation, home_after.current_hash), (home_before.generation, home_before.current_hash))
        finally:
            AssetFile.objects.filter(pk=cover_file.pk).update(width=cover_file.width)
        for page in self._families():
            content = PageContent.objects.get(page=page)
            route = Route.objects.get(page=page, mode=RouteMode.PRIMARY)
            settings = SiteSettings.objects.get(pk=self.settings.pk)
            mutations = (
                lambda: PageContent.objects.filter(page=page).update(generation=content.generation + 1),
                lambda: PageContent.objects.filter(page=page).update(current_hash="f" * 64),
                lambda: Route.objects.filter(pk=route.pk).update(target=route.target + "changed"),
                lambda: SiteSettings.objects.filter(pk=settings.pk).update(settings_generation=settings.settings_generation + 1),
            )
            for mutation in mutations:
                with self.subTest(kind=page.kind, mutation=mutation):
                    def capture():
                        result = original()
                        mutation()
                        return result
                    try:
                        with patch.object(public, "_service_related_works", side_effect=capture):
                            self.assertEqual(self.get(route.target).status_code, 503)
                    finally:
                        PageContent.objects.filter(page=page).update(generation=content.generation, current_hash=content.current_hash)
                        Route.objects.filter(pk=route.pk).update(target=route.target)
                        SiteSettings.objects.filter(pk=settings.pk).update(settings_generation=settings.settings_generation)

    def test_approved_before_after_pair_has_two_captions_four_labels_and_keeps_extra_image(self):
        page = self._service(PageKind.SERVICE_DETAIL, "/services/kuzovnoj-remont/remont-kuzova", self.catalog)
        assets = [self._approved_asset("a316c25c-7bda-54ce-8bdc-03fab360a37a"), self._approved_asset("ad7e0feb-0144-539d-86a7-4830ee276a2c"), self._asset()]
        self._media(page, "body", assets)
        payload = copy.deepcopy(PageContent.objects.get(page=page).current_payload)
        payload["fields"]["body"] = "<p>Описание.</p><h2>Результат кузовного ремонта</h2>"
        self._write(page, payload)
        before = self._state()
        response, document = self._response(page)
        self.assertEqual(len(document.before_after), 2)
        self.assertEqual(len(document.body_images), 3)
        self.assertEqual(len(response.context["service_body_images"]), 1)
        self.assertContains(response, 'class="es-service-before-after-label"', count=4)
        self.assertContains(response, "<figcaption>", count=2)
        self.assertContains(response, "Восстановление двери и задней боковины")
        self.assertContains(response, "Восстановление переднего крыла")
        for asset in assets:
            self.assertContains(response, f"/media/img/{asset.pk}/main.webp", count=1)
        html = response.content.decode()
        self.assertLess(html.index("Результат кузовного ремонта"), html.index('class="es-service-before-after"'))
        self.assertEqual(self._state(), before)

    def test_arbitrary_owner_body_images_remain_ordinary_images_without_false_labels(self):
        page = self._service(PageKind.SERVICE_DETAIL, "/services/kuzovnoj-remont/remont-kuzova", self.catalog)
        assets = [self._asset(), self._asset()]
        self._media(page, "body", assets)
        response, document = self._response(page)
        self.assertEqual(document.before_after, ())
        self.assertEqual(len(response.context["service_body_images"]), 2)
        self.assertNotContains(response, 'class="es-service-before-after-label"')
        self.assertContains(response, 'class="es-content-images"')
        for asset in assets:
            self.assertContains(response, f"/media/img/{asset.pk}/main.webp", count=1)

    def test_five_structured_prices_precede_body_without_added_heading_and_show_current_amounts(self):
        targets = (
            "/services/remont/remont-tormoznoj-sistemyi", "/services/remont/remont-podveski",
            "/services/remont/remont-xodovoj-chasti", "/services/remont/remont-sistemyi-oxlazhdeniya",
            "/services/remont/remont-generatora",
        )
        for target in targets:
            with self.subTest(target=target):
                page = self._service(PageKind.SERVICE_DETAIL, target, self.catalog)
                payload = copy.deepcopy(PageContent.objects.get(page=page).current_payload)
                column, row = str(uuid.uuid4()), str(uuid.uuid4())
                payload["fields"]["body"] = "<p>ПОСЛЕ ТАБЛИЦЫ</p>"
                payload["fields"]["price_rows"] = {"columns": [{"id": column, "label": "Цена"}], "rows": [{"id": row, "label": "РЕАЛЬНАЯ ЦЕНА", "cells": [{"column_id": column, "kind": "amount", "amount": "2468.50", "from": True}]}]}
                self._write(page, payload)
                before = self._state()
                response, _ = self._response(page)
                self.assertContains(response, "от 2 468.50 ₽")
                self.assertNotContains(response, 'id="es-price-title"')
                html = response.content.decode()
                self.assertLess(html.index("РЕАЛЬНАЯ ЦЕНА"), html.index("ПОСЛЕ ТАБЛИЦЫ"))
                head = self.client.head(target, HTTP_X_ESTAKADA_REQUEST_TARGET=target)
                self.assertEqual((head.status_code, head.content), (200, b""))
                self.assertEqual(self._state(), before)
                payload["fields"]["price_rows"]["rows"][0]["cells"][0]["amount"] = "3579"
                self._write(page, payload)
                self.assertContains(self._response(page)[0], "от 3 579 ₽")
