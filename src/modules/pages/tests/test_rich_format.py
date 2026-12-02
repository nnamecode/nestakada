from __future__ import annotations

from django.test import SimpleTestCase

from modules.pages.content import ContentValidationError, validate_payload
from modules.pages.rich_format import (
    RichFormatError,
    compile_rich_styles,
    normalize_rich_source,
    protected_h1_unchanged,
    validate_rich_fragment,
)


def _service_payload(intro: str, body: str) -> dict:
    return {
        "schema": "estakada.page-content", "schema_version": 1,
        "kind": "service_detail", "fields": {
            "seo": {"title": "Title", "description": "", "allow_index": True},
            "heading": {"h1": "Heading"}, "intro": intro, "body": body,
            "price_rows": {"columns": [], "rows": []},
            "media": {"hero": None, "body": [], "works": []},
        },
    }


class RichCarrierTests(SimpleTestCase):
    def test_existing_unformatted_fragments_are_admitted_without_rewriting(self):
        cases = (
            "", "<p>Text <strong>жирный &amp; 🚗</strong><br>next</p>",
            '<p><a title="Test" href="/services/">Link</a></p>',
            '<table><caption>Caption</caption><tbody><tr><th scope="row" rowspan="2">A</th><td colspan="2">B</td></tr><tr><td>C</td><td>D</td></tr></tbody></table>',
            '<table><tbody><tr><td><table><tbody><tr><td>Nested</td></tr></tbody></table></td></tr></tbody></table>',
        )
        for fragment in cases:
            with self.subTest(fragment=fragment):
                facts = validate_rich_fragment(fragment)
                self.assertEqual(normalize_rich_source(fragment), fragment)
                self.assertEqual(facts.atoms, frozenset())
                self.assertEqual(compile_rich_styles([fragment]), "")

    def test_all_closed_format_groups_compile_without_script(self):
        fragment = (
            '<h1 data-es-align="center" data-es-mb="12" data-es-ml="0" data-es-mr="64" data-es-mt="24">'
            '<span data-es-bg="transparent" data-es-fg="#12ab34" data-es-font="oswald" data-es-size="24.5">Title</span></h1>'
            '<table data-es-cellpad="4"><tbody><tr><td data-es-align="right">Cell</td></tr></tbody></table>'
        )
        facts = validate_rich_fragment(fragment)
        css = compile_rich_styles([fragment])
        self.assertEqual(len(facts.atoms), 11)
        self.assertEqual(len(css.splitlines()), 11)
        for expected in (
            "font-family:Oswald,Arial,sans-serif!important", "font-size:24.5px!important",
            "color:#12ab34!important", "background-color:transparent!important",
            "text-align:center!important", "margin-top:24px!important", "padding:4px!important",
        ):
            self.assertIn(expected, css)
        self.assertNotIn("<", css)
        self.assertNotIn("url(", css)
        self.assertTrue(all(rule.startswith(".es-rich ") for rule in css.splitlines()))

    def test_table_padding_targets_only_direct_owned_cells(self):
        fragment = '<table data-es-cellpad="4"><tbody><tr><td>A</td></tr></tbody></table>'
        css = compile_rich_styles([fragment])
        self.assertIn('table[data-es-cellpad="4"] > :is(thead,tbody) > tr > :is(th,td)', css)
        self.assertNotIn('] td', css)
        self.assertEqual(compile_rich_styles([fragment, fragment]), css)

    def test_unknown_duplicate_noncanonical_and_active_formats_refuse(self):
        cases = (
            '<p class="x">A</p>', '<p id="x">A</p>', '<p onclick="alert(1)">A</p>',
            '<p style="color:red">A</p>', '<script>alert(1)</script>',
            '<span data-es-fg="#000000" data-es-fg="#ffffff">A</span>',
            '<span data-es-fg="#ABCDEF">A</span>', '<span data-es-fg="#abc">A</span>',
            '<span data-es-bg="url(x)">A</span>', '<span data-es-fg="transparent">A</span>',
            '<span data-es-font="remote">A</span>', '<span data-es-size="08">A</span>',
            '<span data-es-size="8.0">A</span>', '<span data-es-size="7.9">A</span>',
            '<span data-es-size="72.1">A</span>', '<span data-es-size="1e1">A</span>',
            '<span data-es-size="Infinity">A</span>', '<span data-es-size="8px">A</span>',
            '<p data-es-mt="65">A</p>', '<p data-es-mt="00">A</p>',
            '<p data-es-mt="-1">A</p>', '<p data-es-align="start">A</p>',
            '<table data-es-cellpad="33"><tbody><tr><td>A</td></tr></tbody></table>',
            '<span>A</span>', '<span data-es-fg="#000000"></span>',
            '<span data-es-fg="#000000"><p>A</p></span>',
            '<p data-es-size="12">A</p>', '<td data-es-mt="4">A</td>',
            '<span data-es-size="12" data-es-font="inter">A</span>',
            '<p data-es-mt="4" data-es-align="left">A</p>',
        )
        for fragment in cases:
            with self.subTest(fragment=fragment), self.assertRaises(RichFormatError):
                validate_rich_fragment(fragment)

    def test_numeric_boundaries_and_break_only_format_are_valid(self):
        for size in ("8", "8.00000000000001", "71.999", "72"):
            validate_rich_fragment('<span data-es-size="' + size + '">A</span>')
        for value in ("0", "64"):
            validate_rich_fragment('<h1 data-es-mt="' + value + '">A</h1>')
        validate_rich_fragment('<span data-es-fg="#000000"><br></span>')

    def test_atom_budget_is_aggregated_across_fields(self):
        def fragment(start, count):
            return "".join('<span data-es-fg="#' + format(index, "06x") + '">x</span>' for index in range(start, start + count))
        intro, body = fragment(0, 1024), fragment(1024, 1024)
        validate_payload(_service_payload(intro, body), "service_detail")
        with self.assertRaises(ContentValidationError) as error:
            validate_payload(_service_payload(intro, body + fragment(2048, 1)), "service_detail")
        self.assertEqual(error.exception.code, "rich-format-atoms")
        # A display can project more than one payload, but never exceed4096.
        self.assertEqual(len(compile_rich_styles([intro, body]).splitlines()), 2048)
        with self.assertRaises(RichFormatError):
            compile_rich_styles([intro, body], atom_cap=2047)

    def test_atom_budget_includes_action_bodies_and_display_contexts(self):
        def fragment(start, count):
            return "".join('<span data-es-fg="#' + format(index, "06x") + '">x</span>' for index in range(start, start + count))
        payload = {
            "schema": "estakada.page-content", "schema_version": 1, "kind": "actions",
            "fields": {
                "seo": {"title": "Title", "description": "", "allow_index": True},
                "heading": {"h1": "Heading"}, "intro": fragment(0, 1024),
                "actions": [{"title": "Action", "body": fragment(1024, 1024), "internal_url": "/services/"}],
                "media": {"banner": []},
            },
        }
        validate_payload(payload, "actions")
        payload["fields"]["actions"][0]["body"] += fragment(2048, 1)
        with self.assertRaises(ContentValidationError) as error:
            validate_payload(payload, "actions")
        self.assertEqual(error.exception.code, "rich-format-atoms")
        self.assertEqual(len(compile_rich_styles([fragment(0, 2048), fragment(2048, 2048)]).splitlines()), 4096)
        with self.assertRaises(RichFormatError):
            compile_rich_styles([fragment(0, 2048), fragment(2048, 2048), fragment(4096, 1)])

    def test_shape_source_and_unicode_caps_precede_dom_normalization(self):
        cases = (
            "<blockquote>" * 33 + "x" + "</blockquote>" * 33,
            "<p>" + "x" * 200001 + "</p>",
            "<p>" + "я" * 524288 + "</p>",
            "<p>bad\x00</p>", "<p>bad\ud800</p>",
        )
        for fragment in cases:
            with self.subTest(length=len(fragment)), self.assertRaises(RichFormatError):
                validate_rich_fragment(fragment)

    def test_h1_protection_is_exact_ordered_and_per_field(self):
        before = '<p>Before</p><h1 data-es-align="left"><strong>One</strong></h1><h1>Two</h1>'
        moved = '<h1 data-es-align="left"><strong>One</strong></h1><p>After</p><h1>Two</h1>'
        self.assertTrue(protected_h1_unchanged(before, moved))
        for candidate in (
            '<p>Before</p><h1>Two</h1>',
            '<h1>Two</h1><h1 data-es-align="left"><strong>One</strong></h1>',
            before.replace("One", "Changed"), before.replace('"left"', '"right"'),
            before + '<h1>New</h1>', before.replace("strong", "em"),
        ):
            with self.subTest(candidate=candidate):
                self.assertFalse(protected_h1_unchanged(before, candidate))


class RichSourceTests(SimpleTestCase):
    def test_aliases_and_finite_css_have_a_deterministic_candidate(self):
        source = (
            '<h1 style="text-align: center; margin-top: 24px">Title</h1>'
            '<p><b>Bold</b> <i>Italic</i> '
            '<span style="font-family: Oswald, Arial, sans-serif; font-size: 24.5px; color: #ABCDEF; background-color: transparent">Text</span></p>'
            '<table style="padding: 4px"><tbody><tr><td style="text-align: right">Cell</td></tr></tbody></table>'
        )
        expected = (
            '<h1 data-es-align="center" data-es-mt="24">Title</h1>'
            '<p><strong>Bold</strong> <em>Italic</em> '
            '<span data-es-bg="transparent" data-es-fg="#abcdef" data-es-font="oswald" data-es-size="24.5">Text</span></p>'
            '<table data-es-cellpad="4"><tbody><tr><td data-es-align="right">Cell</td></tr></tbody></table>'
        )
        self.assertEqual(normalize_rich_source(source), expected)
        self.assertEqual(normalize_rich_source(expected), expected)

    def test_source_layout_whitespace_is_explicitly_normalized(self):
        source = '<p>First\nnext\tword</p>\r\n<p>Second</p>'
        self.assertEqual(normalize_rich_source(source), '<p>First next word</p>  <p>Second</p>')

    def test_source_never_silently_strips_unknown_or_unsafe_input(self):
        cases = (
            '<p>A<script>alert(1)</script>B</p>', '<iframe src="https://example.com/"></iframe>',
            '<p class="x">A</p>', '<p data-es-unknown="x">A</p>', '<!--comment--><p>A</p>',
            '<!doctype html><p>A</p>', '<?xml x?><p>A</p>',
            '<p><a href="javascript:alert(1)">A</a></p>', '<p><a href="//example.com/">A</a></p>',
            '<p><a href="https://example.com/" target="_blank">A</a></p>',
            '<span style="color:#000000!important">A</span>',
            '<span style="color:#000000;color:#ffffff">A</span>',
            '<span style="color:var(--x)">A</span>', '<span style="color:rgb(0,0,0)">A</span>',
            '<span style="color:#000000;/*x*/">A</span>',
            '<span style="\\63olor:#000000">A</span>',
            '<span style="@import url(https://example.com)">A</span>',
            '<span style="background-image:url(https://example.com/)">A</span>',
            '<span style="font-family:Unknown,serif">A</span>',
            '<p style="margin:4px">A</p>', '<p style="font-size:12px">A</p>',
            '<table style="padding:4px 8px"><tbody><tr><td>A</td></tr></tbody></table>',
            '<p style="text-align:left" style="text-align:right">A</p>',
            '<p data-es-align="left" style="text-align:left">A</p>',
            '<p><b>A</p></b>', '<p><p>A</p></p>',
            '<table><tr><td>A</td></tr></table>',
            '<table>non-cell text<tbody><tr><td>A</td></tr></tbody></table>',
            '<p>A</p><unknown>B</unknown>',
        )
        for source in cases:
            with self.subTest(source=source), self.assertRaises(RichFormatError):
                normalize_rich_source(source)

    def test_complex_table_and_entities_remain_exact_in_canonical_mode(self):
        source = '<table><caption>A &amp; B</caption><tbody><tr><th colspan="2" scope="col">Header</th></tr><tr><td>A</td><td>B</td></tr></tbody></table>'
        self.assertEqual(normalize_rich_source(source), source)
