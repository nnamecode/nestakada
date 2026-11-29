from pathlib import Path

from django.test import SimpleTestCase


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "static" / "pages" / "public_gallery.js"
STYLESHEET = ROOT / "static" / "pages" / "public_gallery.css"
TEMPLATE = ROOT / "templates" / "pages" / "public_gallery.html"
HOME_TEMPLATE = ROOT / "templates" / "pages" / "public_home.html"


class PublicGalleryViewerStaticTests(SimpleTestCase):
    def test_viewer_is_local_dom_only_and_catalog_cards_cannot_navigate(self) -> None:
        script = SCRIPT.read_text(encoding="utf-8")
        stylesheet = STYLESHEET.read_text(encoding="utf-8")
        template = TEMPLATE.read_text(encoding="utf-8")

        self.assertLessEqual(len(script.encode("utf-8")), 16 * 1024)
        for forbidden in (
            "fetch(", "XMLHttpRequest", "WebSocket", "EventSource",
            "localStorage", "sessionStorage", "eval(", "import(",
            "innerHTML", "insertAdjacentHTML", "data-gallery-url",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, script)
        for required in (
            "data-gallery-viewer", "data-gallery-open", "data-gallery-dialog", "data-gallery-photo",
            "data-gallery-thumb", "data-gallery-prev", "data-gallery-next",
            "data-gallery-close", "ArrowLeft", "ArrowRight", "cancel",
            "showModal", "event.preventDefault()", "trigger.focus()",
            "PUBLIC_GALLERY_STATE_INVALID",
        ):
            with self.subTest(required=required):
                self.assertIn(required, script + template)
        self.assertIn("{% for photo in document.photos %}", template)
        self.assertIn("#estakada-public-v4 .es-gallery-stage>img[hidden]{display:none}", stylesheet)
        self.assertIn('<button type="button" class="es-gallery-card"', template)
        self.assertNotIn('href="{{ card.target }}"', template)
        self.assertIn("{% for photo in card.photos %}", template)
        self.assertIn("pages/public_gallery.css' %}?v=5", template)
        self.assertIn("pages/public_gallery.js' %}?v=5", template)
        self.assertIn('<span class="es-gallery-card-media"><img', template)
        self.assertIn("#estakada-public-v4 .es-gallery-card-media>img{display:block;width:100%;height:100%;object-fit:cover", stylesheet)
        self.assertNotIn("<script>", template)

        home_template = HOME_TEMPLATE.read_text(encoding="utf-8")
        self.assertIn('<button type="button" class="es-work-card"', home_template)
        self.assertNotIn('class="es-work-card" href=', home_template)
        self.assertIn("{% for photo in item.photos %}", home_template)
        self.assertIn("pages/public_gallery.css' %}?v=5", home_template)
        self.assertIn("pages/public_gallery.js' %}?v=5", home_template)
