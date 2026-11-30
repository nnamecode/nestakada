from __future__ import annotations

import copy
from dataclasses import replace
from html import escape
from html.parser import HTMLParser
from unittest.mock import patch

from django.test import Client, TestCase

from modules.media.models import AssetUsage

from .. import public_http
from ..content import canonical_payload_hash
from ..models import Page, PageContent, PageKind, Route, RouteMode, SiteSettings
from .test_public_http import PublicHttpFixture


class _HeaderNavigation(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.in_menu = False
        self.links = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "nav" and values.get("id") == "es-nav":
            self.in_menu = True
        elif self.in_menu and tag == "a":
            self.links.append(values)

    def handle_endtag(self, tag):
        if tag == "nav":
            self.in_menu = False


class PublicHeaderNavigationTests(PublicHttpFixture, TestCase):
    """HRESP07-02/03/04: published identities and actual rendered current state."""

    def setUp(self):
        self.client = Client()
        self.make_base()
        self.home = self.make_page(PageKind.HOME, target="/")
        self.home.name = "Главная"
        self.home.save(update_fields=("name",))
        home_payload = copy.deepcopy(self.home.content.current_payload)
        home_payload["fields"].update({
            "lead": "<p>Главная страница</p>", "service_refs": [], "process_steps": [],
            "about": "<p>Об автотехцентре</p>", "brand_refs": [], "review_refs": [],
            "contact_text": "<p>Контакты автотехцентра</p>",
            "media": {"hero": None, "service_cards": [], "process": [], "works": [], "brand_logos": []},
        })
        PageContent.objects.filter(page=self.home).update(
            current_payload=home_payload, current_hash=canonical_payload_hash(home_payload),
        )
        self.services = self.make_page(PageKind.SERVICES_MASTER_CATALOG, target="/services/")
        self.services.name = "Услуги и цены"
        self.services.save(update_fields=("name",))
        self.section = self.make_page(PageKind.SERVICE_SECTION_OVERVIEW, target="/services/repair/")
        self.section.parent = self.services
        self.section.save(update_fields=("parent",))
        self.detail = self.make_page(PageKind.SERVICE_DETAIL, target="/services/repair/detail")
        self.detail.parent = self.section
        self.detail.save(update_fields=("parent",))
        self.unrelated = self.make_page(target="/services/unrelated-root/")

    def _target(self, page):
        return Route.objects.get(page=page, mode=RouteMode.PRIMARY).target

    def _response(self, page, *, target=None):
        response = self.get(target or self._target(page), follow=False)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Location", response)
        return response

    def _active(self, response, expected_target=None, *, state="page"):
        menu = response.context["shell"].menu
        active = [(item.target, item.aria_current) for item in menu if item.is_current]
        expected = [] if expected_target is None else [(expected_target, state)]
        self.assertEqual(active, expected)
        self.assertTrue(all(item.aria_current == "" for item in menu if not item.is_current))
        links = _HeaderNavigation(response.content.decode("utf-8")).links
        self.assertEqual([link["href"] for link in links], [item.target for item in menu])
        self.assertEqual(
            [(link["href"], link["aria-current"]) for link in links if "aria-current" in link],
            expected,
        )
        return menu

    def test_home_is_first_of_seven_approved_links_and_only_home_is_current(self):
        response = self._response(self.home)
        menu = self._active(response, "/")
        self.assertEqual(
            [(item.label, item.target) for item in menu],
            [("Главная", "/"), ("Услуги и цены", "/services/"), ("Акции", "/actions"),
             ("Наши работы", "/gallery-of-works/"), ("Отзывы", "/reviews"),
             ("Статьи", "/articles/"), ("Контакты", "/contacts")],
        )
        child = self.make_page(target="/home-child/")
        child.parent = self.home
        child.save(update_fields=("parent",))
        # Legacy empty pages are leaves and cannot be nested under HOME.
        self.assertEqual(self.get(self._target(child)).status_code, 503)
        child.parent = None
        child.save(update_fields=("parent",))
        self._active(self._response(child))
        # The HOME-only branch is a pure menu boundary check on an immutable
        # snapshot, not a claim that this composition is valid stored content.
        navigation = public_http.project_public_navigation()
        observer = next(item for item in navigation if item.page_id == child.pk)
        home_contains_observer = tuple(
            replace(item, children=(*item.children, observer))
            if item.page_id == self.home.pk else item
            for item in navigation if item.page_id != observer.page_id
        )
        boundary_menu = public_http._validate_menu(home_contains_observer, current_page_id=observer.page_id)
        self.assertFalse(any(item.is_current for item in boundary_menu))

    def test_current_root_and_nested_detail_have_page_and_location_states(self):
        self._active(self._response(self.services), "/services/", state="page")
        self._active(self._response(self.section), "/services/", state="location")
        self._active(self._response(self.detail), "/services/", state="location")

    def test_aliases_and_nonprefix_child_targets_follow_page_identity(self):
        Route.objects.create(page=self.home, target="/home-alias", mode=RouteMode.ALIAS, outcome=self.home.kind)
        self._active(self._response(self.home, target="/home-alias"), "/")
        Route.objects.filter(page=self.detail, mode=RouteMode.PRIMARY).update(target="/historical-exact-work/")
        Route.objects.create(page=self.detail, target="/unrelated-alias", mode=RouteMode.ALIAS, outcome=self.detail.kind)
        self._active(self._response(self.detail), "/services/", state="location")
        self._active(self._response(self.detail, target="/unrelated-alias"), "/services/", state="location")

    def test_unrelated_url_prefixes_never_activate_services(self):
        self._active(self._response(self.unrelated))
        other = self.make_page(target="/services-extra/")
        self._active(self._response(other))

    def test_hidden_or_moved_service_root_is_not_linked_and_does_not_activate(self):
        Page.objects.filter(pk=self.services.pk).update(is_published=False)
        response = self._response(self.detail)
        menu = self._active(response)
        self.assertNotIn("/services/", [item.target for item in menu])
        Page.objects.filter(pk=self.services.pk).update(is_published=True, parent=self.unrelated)
        # The forced move makes this legacy leaf an invalid parent; retain its
        # fail-closed assertion and inspect the menu from an independent leaf.
        self.assertEqual(self.get(self._target(self.unrelated)).status_code, 503)
        observer = self.make_page(target="/header-service-observer/")
        response = self._response(observer)
        menu = self._active(response)
        self.assertNotIn("/services/", [item.target for item in menu])

    def test_home_visibility_move_delete_keep_only_available_published_roots(self):
        observer = self.make_page(target="/header-home-observer/")
        Page.objects.filter(pk=self.home.pk).update(is_published=False)
        self.assertNotIn("/", [item.target for item in self._active(self._response(observer))])
        Page.objects.filter(pk=self.home.pk).update(is_published=True, parent=self.unrelated)
        self.assertEqual(self.get(self._target(self.unrelated)).status_code, 503)
        self.assertNotIn("/", [item.target for item in self._active(self._response(observer))])
        Page.objects.filter(pk=self.home.pk).update(parent=None)
        self.assertEqual(self._active(self._response(observer))[0].target, "/")
        self.home.delete()
        self.assertNotIn("/", [item.target for item in self._active(self._response(observer))])

    def test_renames_are_escaped_and_unapproved_or_private_roots_are_excluded(self):
        Page.objects.filter(pk=self.services.pk).update(name="<Услуги>& цены")
        Page.objects.filter(pk=self.home.pk).update(name="<Начало>&")
        self.make_page(target="/private-unapproved/")
        response = self._response(self.detail)
        menu = self._active(response, "/services/", state="location")
        self.assertEqual([item.label for item in menu[:2]], ["<Начало>&", "<Услуги>& цены"])
        html = response.content.decode("utf-8")
        self.assertIn("&lt;Услуги&gt;&amp; цены", html)
        self.assertIn("&lt;Начало&gt;&amp;", html)
        self.assertNotIn("<Услуги>", html)
        links = _HeaderNavigation(html).links
        self.assertNotIn("/private-unapproved/", [link["href"] for link in links])
        self.assertFalse(any(link["href"].startswith(("/manage/", "/admin/")) for link in links))
        self.assertNotIn("private@example.test", html)

    def test_head_and_current_previous_media_are_unchanged_by_navigation_render(self):
        content = PageContent.objects.get(page=self.detail)
        PageContent.objects.filter(page=self.detail).update(
            previous_payload=content.current_payload, previous_hash=content.current_hash,
            previous_author=self.owner, previous_created_at=content.current_created_at,
        )
        before_content = list(PageContent.objects.order_by("page_id").values())
        before_usages = list(AssetUsage.objects.order_by("id").values())
        response = self._response(self.detail)
        self._active(response, "/services/", state="location")
        target = self._target(self.detail)
        head = self.client.head(target, HTTP_X_ESTAKADA_REQUEST_TARGET=target)
        self.assertEqual((head.status_code, head.content), (200, b""))
        self.assertEqual(list(PageContent.objects.order_by("page_id").values()), before_content)
        self.assertEqual(list(AssetUsage.objects.order_by("id").values()), before_usages)

    def test_full_length_contact_text_is_escaped_and_keeps_exact_phone_and_map_targets(self):
        phone_prefix = "<Телефон>&"
        address_prefix = "<Адрес>& "
        hours_prefix = "<Часы>& "
        phone = phone_prefix + "7" * (64 - len(phone_prefix))
        address = address_prefix + "А" * (255 - len(address_prefix))
        hours = hours_prefix + "Ч" * (128 - len(hours_prefix))
        original_phone_target = self.settings.phone_e164
        original_map_target = self.settings.map_url
        self.settings.phone_display = phone
        self.settings.address = address
        self.settings.opening_hours = hours
        self.settings.settings_generation += 1
        self.settings.full_clean()
        self.settings.save(update_fields=("phone_display", "address", "opening_hours", "settings_generation"))

        response = self._response(self.detail)
        self._active(response, "/services/", state="location")
        header = response.content.decode("utf-8").split('<header class="es-header">', 1)[1].split("</header>", 1)[0]
        for value in (phone, address, hours):
            self.assertIn(escape(value), header)
            self.assertNotIn(value, header)
        self.assertIn(f'href="tel:{original_phone_target}"', header)
        self.assertNotIn(f'href="tel:{escape(phone)}"', header)
        address_link = header.split('class="es-header-address"', 1)[1].split("</a>", 1)[0]
        self.assertIn(f'href="{escape(original_map_target)}"', address_link)
        self.assertNotIn(self.settings.organization_name, address_link)
        self.assertEqual(response.context["shell"].phone_e164, original_phone_target)
        self.assertEqual(response.context["shell"].map_url, original_map_target)

    def test_structure_drift_after_navigation_snapshot_fails_closed(self):
        original = public_http.project_public_navigation

        def mutate():
            navigation = original()
            SiteSettings.objects.filter(pk=self.settings.pk).update(structure_generation=2)
            return navigation

        with patch.object(public_http, "project_public_navigation", side_effect=mutate):
            response = self.get(self._target(self.unrelated))
        self.assertEqual((response.status_code, response.content), (503, b"UNAVAILABLE"))
        self.assertNotIn("sessionid", response.cookies)

    def test_ambiguous_active_identity_cannot_render_multiple_current_links(self):
        original = public_http.project_public_navigation

        def duplicated_membership():
            navigation = original()
            current = next(item for item in navigation if item.page_id == self.unrelated.pk)
            return tuple(
                replace(item, children=(*item.children, current))
                if item.primary_target in {"/services/", "/articles/"} else item
                for item in navigation
            )

        with patch.object(public_http, "project_public_navigation", side_effect=duplicated_membership):
            response = self.get(self._target(self.unrelated))
        self.assertEqual((response.status_code, response.content), (503, b"UNAVAILABLE"))
