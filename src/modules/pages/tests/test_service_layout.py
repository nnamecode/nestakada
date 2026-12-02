from __future__ import annotations

import copy
import re

from django.test import Client, SimpleTestCase, TestCase

from ..content import canonical_payload_hash
from ..models import PageContent, PageKind
from ..service_layout import EARLY_PRICE_TARGETS, PRICE_THREE_COLUMN_TARGETS, render_service_body
from .test_public_http import PublicHttpFixture


BODY_REPAIR = "/services/kuzovnoj-remont/"
BUMPER = "/services/kuzovnoj-remont/remont-bamperov"


def _list(tag="ol", count=4, *, nested_first=False):
    items = []
    for index in range(count):
        nested = "<ul><li>Вложенный А</li><li>Вложенный Б</li><li>Вложенный В</li></ul>" if nested_first and index == 0 else ""
        items.append(f"<li><strong>Пункт {index}</strong>{nested}</li>")
    return f"<{tag}>" + "".join(items) + f"</{tag}>"


def _repair_body():
    # Original profile: lead H2/P, three H2/P cards, prose, price table,
    # two note paragraphs and a two-paragraph closing block.
    return "".join((
        "<h2>Общие сведения</h2><p>Вступление.</p>",
        "<h2>Первый этап</h2><p>Текст первого этапа.</p>",
        "<h2>Второй этап</h2><p>Текст второго этапа.</p>",
        "<h2>Третий этап</h2><p>Текст третьего этапа.</p>",
        "<p>Дополнение А.</p><p>Дополнение Б.</p><p>Дополнение В.</p>",
        "<h2>Тарифы</h2><table><tbody><tr><th scope=\"row\">Работа</th><td>1000</td></tr></tbody></table>",
        "<p>Примечание А.</p><p>Примечание Б.</p>",
        "<p>Заключение А.</p><p>Заключение Б.</p>",
    ))


def _bumper_body():
    return (
        "<h2>Введение</h2><h2>Преимущества</h2>"
        + "".join(f"<h2>Этап {index}</h2><p>Подробности {index}.</p>" for index in range(4))
        + "<h2>Порядок работы</h2>" + _list(count=5) + "<p>Примечание.</p>"
        + "<h2>Способы</h2><p>Описание способов.</p>" + _list(count=7)
    )


def _without_wrappers(value):
    # Canonical editor HTML contains no DIV; only the display adapter adds them.
    return re.sub(r"</?div\b[^>]*>", "", value)


class ServiceLayoutTests(SimpleTestCase):
    def test_card_wrapping_preserves_format_attributes_and_inline_content_exact(self):
        body = _repair_body().replace(
            "<h2>Первый этап</h2>",
            '<h2 data-es-align="center" data-es-mt="24"><span data-es-fg="#123456">Первый этап</span></h2>',
        ).replace("<table>", '<table data-es-cellpad="8">')
        rendered = render_service_body(BODY_REPAIR, body)
        self.assertEqual(rendered.count('class="es-service-stage"'), 3)
        self.assertEqual(_without_wrappers(rendered), body)

    def test_three_stage_cards_preserve_all_original_nodes_and_order(self):
        body = _repair_body()
        rendered = render_service_body(BODY_REPAIR, body)
        self.assertEqual(rendered.count('class="es-service-stages"'), 1)
        self.assertEqual(rendered.count('class="es-service-stage"'), 3)
        self.assertEqual(_without_wrappers(rendered), body)
        self.assertLess(rendered.index("Первый этап"), rendered.index("Третий этап"))
        self.assertLess(rendered.index("Тарифы"), rendered.index("Заключение А"))

    def test_four_stage_profile_retains_its_two_separate_list_groups(self):
        body = _bumper_body()
        rendered = render_service_body(BUMPER, body)
        self.assertEqual(rendered.count('class="es-service-stage"'), 4)
        self.assertEqual(rendered.count('class="es-service-body-types"'), 2)
        self.assertEqual(_without_wrappers(rendered), body)

    def test_ordered_and_unordered_card_lists_keep_semantics(self):
        examples = (
            ("/services/kuzovnoj-remont/remont-kuzova", "<p>Вводный текст.</p><h2>Разновидности</h2><p>Пояснение.</p>" + _list(count=4) + "<p>Дополнение.</p><p>Условия.</p><h2>Результат</h2>"),
            ("/services/planovoe-to/", "<h2>Обслуживание</h2><p>Пояснение А.</p><p>Пояснение Б.</p>" + _list("ul", 5) + "<p>Итог.</p>"),
        )
        for target, body in examples:
            with self.subTest(target=target):
                rendered = render_service_body(target, body)
                self.assertEqual(rendered.count('class="es-service-body-types"'), 1)
                self.assertEqual(_without_wrappers(rendered), body)

    def test_nested_collision_repair_list_widens_first_card_without_altering_nested_html(self):
        body = "<h2>Цена</h2><table><tbody><tr><td>1000</td></tr></tbody></table><p>Вступление.</p><h2>Этапы</h2><p>Пояснение.</p>" + _list(count=7, nested_first=True)
        rendered = render_service_body("/services/kuzovnoj-remont/remont-posle-lobovogo-udara", body)
        self.assertIn("es-service-body-types--wide-first", rendered)
        self.assertIn("<ul><li>Вложенный А</li><li>Вложенный Б</li><li>Вложенный В</li></ul>", rendered)
        self.assertEqual(_without_wrappers(rendered), body)

    def test_notes_and_multi_paragraph_closing_preserve_exact_raw_content(self):
        body = _repair_body()
        rendered = render_service_body(BODY_REPAIR, body)
        self.assertEqual(rendered.count('class="es-service-note"'), 2)
        self.assertIn('<div class="es-service-closing"><p>Заключение А.</p><p>Заключение Б.</p></div>', rendered)
        self.assertEqual(_without_wrappers(rendered), body)

    def test_source_price_note_profiles_and_early_price_targets_are_separate(self):
        examples = (
            ("/services/remont/remont-tormoznoj-sistemyi", "<p>Примечание.</p><p>А</p><p>Б</p><p>В</p><p>Г</p><h2>Проверка</h2><p>Д</p><ul><li>Е</li></ul><p>Итог.</p>"),
            ("/services/remont/remont-xodovoj-chasti", "<p>Примечание.</p><p>Итог.</p>"),
            ("/services/remont/remont-sistemyi-oxlazhdeniya", "<p>Примечание.</p><p>А</p><p>Б</p><ul><li>В</li></ul><p>Г</p><h2>Система</h2><ul><li>Д</li></ul><p>Е</p><p>Ж</p><p>Итог.</p>"),
        )
        for target, body in examples:
            with self.subTest(target=target):
                rendered = render_service_body(target, body)
                self.assertTrue(rendered.startswith('<div class="es-service-price-note"><p>Примечание.</p></div>'))
                self.assertEqual(_without_wrappers(rendered), body)
                self.assertIn(target, EARLY_PRICE_TARGETS)
        self.assertEqual(len(EARLY_PRICE_TARGETS), 5)
        self.assertNotIn("/services/remont/sxod-razval", EARLY_PRICE_TARGETS)
        self.assertIn("/services/remont/sxod-razval", PRICE_THREE_COLUMN_TARGETS)
        self.assertIn("/services/drugie-uslugi/sxod-razval", PRICE_THREE_COLUMN_TARGETS)

    def test_editor_wording_and_inline_formatting_changes_keep_layout_and_escaping(self):
        body = _repair_body().replace("Первый этап", "Другой &amp; новый этап").replace("Текст первого этапа.", "Изменённый <strong>текст</strong> &lt;проверен&gt;.")
        rendered = render_service_body(BODY_REPAIR, body)
        self.assertEqual(rendered.count('class="es-service-stage"'), 3)
        self.assertEqual(_without_wrappers(rendered), body)
        swapped = body.replace(
            "<p>Дополнение А.</p><p>Дополнение Б.</p>",
            "<p>Дополнение Б.</p><p>Дополнение А.</p>",
        )
        swapped_rendered = render_service_body(BODY_REPAIR, swapped)
        # Same-tag swaps do not reveal author intent; fixed-slot decoration
        # may remain, but the edited order and every raw fragment must survive.
        self.assertEqual(_without_wrappers(swapped_rendered), swapped)
        self.assertLess(swapped_rendered.index("Дополнение Б."), swapped_rendered.index("Дополнение А."))
        self.assertEqual(swapped_rendered.count("Дополнение А."), 1)
        self.assertEqual(swapped_rendered.count("Дополнение Б."), 1)

    def test_added_removed_or_reordered_tag_shapes_fall_back_losslessly(self):
        body = _repair_body()
        examples = (
            body + "<p>Новый абзац.</p>",
            body.replace("<p>Вступление.</p>", ""),
            body.replace("<h2>Первый этап</h2><p>Текст первого этапа.</p>", "<p>Текст первого этапа.</p><h2>Первый этап</h2>"),
        )
        for changed in examples:
            with self.subTest(changed=changed[:70]):
                self.assertEqual(render_service_body(BODY_REPAIR, changed), changed)

    def test_changed_list_count_or_nested_position_falls_back_without_losing_content(self):
        target = "/services/kuzovnoj-remont/remont-posle-lobovogo-udara"
        prefix = "<h2>Цена</h2><table><tbody><tr><td>1000</td></tr></tbody></table><p>Вступление.</p><h2>Этапы</h2><p>Пояснение.</p>"
        for listing in (
            _list(count=8, nested_first=True),
            _list(count=7),
            _list(count=7, nested_first=True).replace("<li>Вложенный В</li>", ""),
            _list(count=7, nested_first=True).replace("<ul>", "<ol>").replace("</ul>", "</ol>"),
        ):
            changed = prefix + listing
            self.assertEqual(render_service_body(target, changed), changed)

    def test_unknown_routes_and_different_exact_route_spelling_keep_original(self):
        body = _repair_body()
        for target in ("/new-service/", "/services/kuzovnoj-remont", "/services/kuzovnoj-remont/?page=1"):
            self.assertEqual(render_service_body(target, body), body)

    def test_unbalanced_comments_and_root_text_cannot_partially_decorate(self):
        body = _repair_body()
        for changed in (body[:-4], body.replace("</p>", "</h3>", 1), "<!--edit-->" + body, "Свободный текст" + body):
            self.assertEqual(render_service_body(BODY_REPAIR, changed), changed)

    def test_entities_whitespace_br_and_table_spans_are_not_reserialized(self):
        body = _repair_body().replace("<p>Вступление.</p>", "<p>Текст&nbsp;&#160;<br>Далее.</p>").replace('<td>1000</td>', '<td colspan="2">1000</td>')
        body = "\n  " + body.replace("</p><h2>", "</p>\n<h2>") + "\n"
        self.assertEqual(_without_wrappers(render_service_body(BODY_REPAIR, body)), body)

    def test_each_raw_table_has_a_local_scroll_boundary_including_table_only_profiles(self):
        tables = [f'<table><tbody><tr><td colspan="2">Таблица {index}</td></tr></tbody></table>' for index in range(3)]
        body = "<p>А</p><p>Б</p><h2>Легковые</h2>" + tables[0] + "<h2>Кроссоверы</h2>" + tables[1] + "<p>Доплаты.</p><h2>Третий класс</h2>" + tables[2] + "<h2>Пояснения</h2><p>В</p><p>Г</p><p>Д</p>"
        rendered = render_service_body("/services/drugie-uslugi/shinomontazh/", body)
        self.assertEqual(rendered.count('class="es-service-table-scroll"'), 3)
        for table in tables:
            self.assertIn('<div class="es-service-table-scroll">' + table + "</div>", rendered)
        self.assertEqual(_without_wrappers(rendered), body)
        table_only = "<h2>Тариф</h2>" + tables[0] + "<p>А</p><p>Б</p><p>В</p>"
        target = "/services/kuzovnoj-remont/vosstanovlenie-geometrii-kuzova"
        self.assertIn('<div class="es-service-table-scroll">' + tables[0], render_service_body(target, table_only))
        self.assertEqual(render_service_body(target, table_only + "<p>Новая структура.</p>"), table_only + "<p>Новая структура.</p>")


class ServiceLayoutHttpTests(PublicHttpFixture, TestCase):
    def setUp(self):
        self.client = Client()
        self.make_base()
        self.master = self.make_page(PageKind.SERVICES_MASTER_CATALOG, target="/services/")

    def _service(self, kind, target, body):
        page = self.make_page(kind, target=target)
        page.parent = self.master
        page.save(update_fields=("parent",))
        self._edit_body(page, body)
        return page

    def _edit_body(self, page, body):
        content = PageContent.objects.get(page=page)
        payload = copy.deepcopy(content.current_payload)
        payload["fields"]["body"] = body
        PageContent.objects.filter(page=page).update(
            current_payload=payload, current_hash=canonical_payload_hash(payload),
            generation=content.generation + 1,
            previous_payload=content.current_payload, previous_hash=content.current_hash,
            previous_author=content.current_author, previous_created_at=content.current_created_at,
        )

    def _state(self):
        return list(PageContent.objects.order_by("page_id").values())

    def test_real_overview_get_head_decorate_body_keep_subcategories_and_history(self):
        page = self._service(PageKind.SERVICE_SECTION_OVERVIEW, BODY_REPAIR, _repair_body())
        child = self.make_page(PageKind.SERVICE_DETAIL, target="/exact-child-outside-prefix/")
        child.parent = page
        child.save(update_fields=("parent",))
        before = self._state()
        response = self.get(BODY_REPAIR)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["document"].body, _repair_body())
        self.assertContains(response, 'class="es-service-stage"', count=3)
        self.assertContains(response, 'href="/exact-child-outside-prefix/"')
        head = self.client.head(BODY_REPAIR, HTTP_X_ESTAKADA_REQUEST_TARGET=BODY_REPAIR)
        self.assertEqual((head.status_code, head.content), (200, b""))
        self.assertEqual(self._state(), before)

    def test_current_body_edit_changes_visible_words_without_rewriting_previous_on_get(self):
        target = "/services/planovoe-to/texnicheskoe-obsluzhivanie-to"
        body = "<h2>Задачи</h2><p>А</p><p>Б</p>" + _list("ul", 4) + "<p>Итог.</p>"
        page = self._service(PageKind.SERVICE_DETAIL, target, body)
        self.assertEqual(self.get(target).status_code, 200)
        edited = body.replace("Пункт 0", "Новое &amp; проверенное содержание")
        self._edit_body(page, edited)
        before = self._state()
        response = self.get(target)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["document"].body, edited)
        self.assertContains(response, "Новое &amp; проверенное содержание")
        self.assertContains(response, 'class="es-service-body-types"', count=1)
        self.assertEqual(self._state(), before)

    def test_author_structure_change_returns_complete_visible_rich_body(self):
        body = _repair_body() + "<h2>Новый раздел</h2><p>Новые подробности.</p>"
        self._service(PageKind.SERVICE_SECTION_OVERVIEW, BODY_REPAIR, body)
        before = self._state()
        response = self.get(BODY_REPAIR)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, body, count=1)
        self.assertNotContains(response, '<div class="es-service-stage">')
        self.assertEqual(self._state(), before)

    def test_invalid_hash_or_unsafe_rich_content_still_fails_closed_before_decoration(self):
        page = self._service(PageKind.SERVICE_SECTION_OVERVIEW, BODY_REPAIR, _repair_body())
        PageContent.objects.filter(page=page).update(current_hash="0" * 64)
        before = self._state()
        self.assertEqual(self.get(BODY_REPAIR).status_code, 503)
        self.assertEqual(self._state(), before)
        payload = copy.deepcopy(PageContent.objects.get(page=page).current_payload)
        payload["fields"]["body"] = _repair_body().replace("<h2>", '<h2 onclick="alert(1)">', 1)
        PageContent.objects.filter(page=page).update(current_payload=payload, current_hash=canonical_payload_hash(payload))
        before = self._state()
        head = self.client.head(BODY_REPAIR, HTTP_X_ESTAKADA_REQUEST_TARGET=BODY_REPAIR)
        self.assertEqual((head.status_code, head.content), (503, b""))
        self.assertEqual(self._state(), before)
