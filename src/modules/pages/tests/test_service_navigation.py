from __future__ import annotations

import copy
from html.parser import HTMLParser
from unittest.mock import patch

from django.test import Client, TestCase

from modules.media.models import AssetUsage, UsageScope

from .. import public
from ..content import canonical_payload_hash
from ..models import Page, PageContent, PageKind, Route, RouteMode, SiteSettings
from . import test_public_home as home_fixtures
from .test_public_http import PublicHttpFixture


class _BlockHTML(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.links = []
        self.images = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.append(dict(attrs))
        elif tag == "img":
            self.images.append(dict(attrs))


class ServiceCategoryNavigationTests(PublicHttpFixture, TestCase):
    """SNAV-01..05: HTTP navigation follows the live published tree."""

    _asset = home_fixtures.PublicHomeTests._asset

    def setUp(self):
        self.client = Client()
        self.make_base()
        self.master = self.make_page(PageKind.SERVICES_MASTER_CATALOG, target="/services/")
        self.catalog = self._child(PageKind.SERVICE_CATALOG, "/services/repair/", self.master)
        self.detail = self._child(PageKind.SERVICE_DETAIL, "/services/repair/detail", self.catalog)
        self.sibling = self._child(PageKind.SERVICE_DETAIL, "/services/repair/second/", self.catalog)
        self.overview = self._child(PageKind.SERVICE_SECTION_OVERVIEW, "/services/check/", self.master)
        self.overview_detail = self._child(PageKind.SERVICE_DETAIL, "/services/check/detail", self.overview)
        self.standalone = self._child(PageKind.SERVICE_DETAIL, "/services/standalone/", self.master)

    def _child(self, kind, target, parent, *, published=True):
        page = self.make_page(kind, target=target, published=published)
        page.parent = parent
        page.save(update_fields=("parent",))
        return page

    def _target(self, page):
        return Route.objects.get(page=page, mode=RouteMode.PRIMARY).target

    def _write(self, page, payload):
        PageContent.objects.filter(page=page).update(
            current_payload=payload, current_hash=canonical_payload_hash(payload)
        )

    def _hero(self, page):
        asset = self._asset()
        payload = copy.deepcopy(PageContent.objects.get(page=page).current_payload)
        payload["fields"]["media"]["hero"] = str(asset.pk)
        self._write(page, payload)
        AssetUsage.objects.create(
            asset=asset, scope=UsageScope.PAGE_CURRENT,
            target_uuid=page.pk, slot="hero", position=0,
        )
        return asset

    def _response(self, page, *, target=None):
        response = self.get(target or self._target(page), follow=False)
        self.assertEqual(response.status_code, 200)
        return response, response.context["document"]

    def _block(self, response):
        html = response.content.decode("utf-8")
        start = html.index('<section class="es-service-subcategories"')
        end = html.index("</section>", start) + len("</section>")
        block = html[start:end]
        self.assertEqual(html.count('<section class="es-service-subcategories"'), 1)
        return block, _BlockHTML(block)

    def _active(self, response, target):
        block, parsed = self._block(response)
        self.assertEqual(
            [link["href"] for link in parsed.links if link.get("aria-current") == "page"],
            [target],
        )
        return block, parsed

    def test_both_category_families_have_current_header_and_all_published_children(self):
        for page, expected in (
            (self.catalog, [self._target(self.detail), self._target(self.sibling)]),
            (self.overview, [self._target(self.overview_detail)]),
        ):
            with self.subTest(kind=page.kind):
                asset = self._hero(page)
                response, document = self._response(page)
                _, parsed = self._active(response, self._target(page))
                self.assertEqual([link["href"] for link in parsed.links], [self._target(page), *expected])
                self.assertEqual(len(parsed.images), 1)
                self.assertEqual(parsed.images[0]["src"], f"/media/img/{asset.pk}/main.webp")
                self.assertContains(response, parsed.images[0]["src"], count=1)
                self.assertEqual(document.primary_target, self._target(page))

    def test_nested_details_use_their_own_image_with_category_siblings_and_full_copy(self):
        for page, category, expected in (
            (self.detail, self.catalog, [self.detail, self.sibling]),
            (self.overview_detail, self.overview, [self.overview_detail]),
        ):
            with self.subTest(category=category.kind):
                asset = self._hero(page)
                response, document = self._response(page)
                block, parsed = self._active(response, self._target(page))
                navigation = document.category_navigation
                self.assertEqual(navigation.target, self._target(category))
                self.assertEqual([item.target for item in navigation.items], [self._target(item) for item in expected])
                self.assertEqual(navigation.image, document.hero)
                self.assertEqual(parsed.images[0]["src"], f"/media/img/{asset.pk}/main.webp")
                self.assertContains(response, parsed.images[0]["src"], count=1)
                self.assertIn(document.h1, block)
                self.assertEqual(document.children, ())
                self.assertNotContains(response, 'class="es-content-hero"')
                self.assertContains(response, document.intro, count=1)
                self.assertContains(response, document.body, count=1)
                self.assertLess(response.content.decode().index(block), response.content.decode().index(document.intro))

    def test_standalone_detail_uses_master_category_without_mixing_other_roots(self):
        response, document = self._response(self.standalone)
        _, parsed = self._active(response, self._target(self.standalone))
        self.assertEqual(document.category_navigation.target, "/services/")
        self.assertEqual(
            [link["href"] for link in parsed.links],
            ["/services/", self._target(self.catalog), self._target(self.overview), self._target(self.standalone)],
        )
        self.assertNotIn("/articles/", [link["href"] for link in parsed.links])

    def test_alias_uses_primary_for_current_marker_and_names_are_escaped(self):
        primary = "/legacy-exact-work/"
        Route.objects.filter(page=self.detail, mode=RouteMode.PRIMARY).update(target=primary)
        Route.objects.create(page=self.detail, target="/legacy-alias", mode=RouteMode.ALIAS, outcome=self.detail.kind)
        Page.objects.filter(pk=self.detail.pk).update(name="<текущая>& услуга")
        Page.objects.filter(pk=self.catalog.pk).update(name="<категория>& услуг")
        response, document = self._response(self.detail, target="/legacy-alias")
        block, parsed = self._active(response, primary)
        self.assertEqual(document.primary_target, primary)
        self.assertNotIn("/legacy-alias", [link["href"] for link in parsed.links])
        self.assertIn("&lt;текущая&gt;&amp; услуга", block)
        self.assertIn("&lt;категория&gt;&amp; услуг", block)
        self.assertNotIn("<текущая>", block)
        self.assertNotIn("<категория>", block)

    def test_sibling_rename_reorder_create_hide_and_republish_follow_current_navigation(self):
        extra = self._child(PageKind.SERVICE_DETAIL, "/another-exact-target", self.catalog, published=False)
        Page.objects.filter(pk=self.sibling.pk).update(name="Изменённая услуга", position=1)
        Page.objects.filter(pk=extra.pk).update(is_published=True, position=2)
        response, document = self._response(self.detail)
        self._active(response, self._target(self.detail))
        self.assertEqual(
            [(item.label, item.target) for item in document.category_navigation.items],
            [("Изменённая услуга", self._target(self.sibling)), (extra.name, "/another-exact-target"), (self.detail.name, self._target(self.detail))],
        )
        Page.objects.filter(pk=self.sibling.pk).update(is_published=False)
        response, document = self._response(self.detail)
        self.assertNotIn(self._target(self.sibling), [item.target for item in document.category_navigation.items])
        self.assertNotContains(response, f'href="{self._target(self.sibling)}"')
        Page.objects.filter(pk=self.sibling.pk).update(is_published=True)
        response, document = self._response(self.detail)
        self.assertEqual(document.category_navigation.items[0].label, "Изменённая услуга")
        for item in document.category_navigation.items:
            direct = self.get(item.target, follow=False)
            head = self.client.head(item.target, HTTP_X_ESTAKADA_REQUEST_TARGET=item.target)
            self.assertEqual((direct.status_code, head.status_code, head.content), (200, 200, b""))
            self.assertNotIn("Location", direct)

    def test_hidden_category_promotes_detail_to_nearest_visible_master(self):
        Page.objects.filter(pk=self.catalog.pk).update(is_published=False)
        response, document = self._response(self.detail)
        _, parsed = self._active(response, self._target(self.detail))
        targets = [link["href"] for link in parsed.links]
        self.assertEqual(document.category_navigation.target, "/services/")
        self.assertIn(self._target(self.sibling), targets)
        self.assertIn(self._target(self.overview), targets)
        self.assertNotIn(self._target(self.catalog), targets)

    def test_all_hidden_ancestors_use_neutral_self_only_without_unrelated_roots(self):
        Page.objects.filter(pk__in=(self.master.pk, self.catalog.pk)).update(is_published=False)
        response, document = self._response(self.detail)
        _, parsed = self._active(response, self._target(self.detail))
        self.assertEqual(document.category_navigation.label, "Услуги")
        self.assertEqual(document.category_navigation.target, "")
        self.assertEqual([link["href"] for link in parsed.links], [self._target(self.detail)])
        self.assertNotIn("/articles/", [link["href"] for link in parsed.links])

    def test_last_child_hidden_keeps_both_category_blocks_and_own_images_without_home(self):
        for page, children in ((self.catalog, (self.detail, self.sibling)), (self.overview, (self.overview_detail,))):
            with self.subTest(kind=page.kind):
                asset = self._hero(page)
                Page.objects.filter(pk__in=[child.pk for child in children]).update(is_published=False)
                with patch.object(public, "_service_catalog_home_snapshot", side_effect=AssertionError("no new cover dependency")):
                    response, _ = self._response(page)
                _, parsed = self._active(response, self._target(page))
                self.assertEqual([link["href"] for link in parsed.links], [self._target(page)])
                self.assertEqual(parsed.images[0]["src"], f"/media/img/{asset.pk}/main.webp")
                self.assertContains(response, "Вступление раздела" if page == self.overview else "Услуги раздела")

    def test_missing_own_image_is_neutral_and_corrupt_own_usage_is_closed(self):
        with patch.object(public, "_service_catalog_home_snapshot", side_effect=AssertionError("detail never uses cover lookup")):
            response, document = self._response(self.detail)
        _, parsed = self._active(response, self._target(self.detail))
        self.assertIsNone(document.category_navigation.image)
        self.assertEqual(parsed.images, [])
        self._hero(self.detail)
        AssetUsage.objects.filter(target_uuid=self.detail.pk, scope=UsageScope.PAGE_CURRENT, slot="hero").delete()
        self.assertEqual(self.get(self._target(self.detail)).status_code, 503)

    def test_sibling_payload_corruption_does_not_infect_current_navigation(self):
        PageContent.objects.filter(page=self.sibling).update(current_hash="0" * 64)
        response, document = self._response(self.detail)
        self._active(response, self._target(self.detail))
        self.assertIn(self._target(self.sibling), [item.target for item in document.category_navigation.items])
        self.assertEqual(self.get(self._target(self.sibling)).status_code, 503)

    def test_get_head_keep_current_previous_media_and_prices_unchanged(self):
        asset = self._hero(self.detail)
        content = PageContent.objects.get(page=self.detail)
        payload = copy.deepcopy(content.current_payload)
        payload["fields"]["price_rows"] = {
            "columns": [{"id": "00000000-0000-4000-8000-000000000001", "label": "Цена"}],
            "rows": [{
                "id": "00000000-0000-4000-8000-000000000002", "label": "Точная работа",
                "cells": [{"column_id": "00000000-0000-4000-8000-000000000001", "kind": "text", "text": "По согласованию"}],
            }],
        }
        self._write(self.detail, payload)
        PageContent.objects.filter(page=self.detail).update(
            previous_payload=content.current_payload, previous_hash=content.current_hash,
            previous_author=self.owner, previous_created_at=content.current_created_at,
        )
        AssetUsage.objects.create(asset=asset, scope=UsageScope.PAGE_PREVIOUS, target_uuid=self.detail.pk, slot="hero", position=0)
        before_content = list(PageContent.objects.order_by("page_id").values())
        before_media = list(AssetUsage.objects.order_by("id").values())
        for page in (self.catalog, self.overview, self.detail, self.standalone):
            response, _ = self._response(page)
            self._active(response, self._target(page))
            target = self._target(page)
            head = self.client.head(target, HTTP_X_ESTAKADA_REQUEST_TARGET=target)
            self.assertEqual((head.status_code, head.content), (200, b""))
            if page == self.detail:
                self.assertContains(response, "Точная работа")
                self.assertContains(response, "По согласованию")
        self.assertEqual(list(PageContent.objects.order_by("page_id").values()), before_content)
        self.assertEqual(list(AssetUsage.objects.order_by("id").values()), before_media)

    def test_structure_generation_change_after_navigation_snapshot_is_closed(self):
        original = public._typed_navigation_path
        for page in (self.overview, self.detail):
            with self.subTest(kind=page.kind):
                def mutate(current, navigation):
                    result = original(current, navigation)
                    if current.pk == page.pk:
                        SiteSettings.objects.filter(pk=self.settings.pk).update(structure_generation=2)
                    return result

                with patch.object(public, "_typed_navigation_path", side_effect=mutate):
                    self.assertEqual(self.get(self._target(page)).status_code, 503)
                SiteSettings.objects.filter(pk=self.settings.pk).update(structure_generation=1)
