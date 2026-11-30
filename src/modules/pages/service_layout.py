from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser


# Observed original-template layout, independent of editable wording.
# Each entry: full top-level tag sequence, half-open display spans, list shapes.
# Source inventory: SREST-01..08; no files or data sources are read at runtime.
_PROFILES = {
    "/services/kuzovnoj-remont/vosstanovlenie-geometrii-kuzova": (
        "h2 table p p p", (), (),
    ),
    "/services/kuzovnoj-remont/zamena-detalej-kuzova": (
        "h2 p h2 p p h2 p", (), (),
    ),
    "/services/kuzovnoj-remont/stekla-i-faryi": (
        "h2 table h2 p", (), (),
    ),
    "/services/kuzovnoj-remont/polirovka-kuzova": (
        "h2 table p p h2 p ul p p", (), (),
    ),
    "/services/kuzovnoj-remont/zamena-lobovogo-stekla": (
        "h2 p h2 p p", (), (),
    ),
    "/services/kuzovnoj-remont/": (
        "h2 p h2 p h2 p h2 p p p p h2 table p p p p",
        ((2, 8, "stages"), (13, 14, "note"), (14, 15, "note"), (15, 17, "closing")),
        (),
    ),
    "/services/planovoe-to/": (
        "h2 p p ul p",
        ((3, 4, "body-types"), (4, 5, "closing")),
        ((3, 5, ()),),
    ),
    "/services/diagnostika/": (
        "table p p h2 p p h2 p p",
        ((8, 9, "closing"),),
        (),
    ),
    "/services/drugie-uslugi/shinomontazh/": (
        "p p h2 table h2 table p h2 table h2 p p p",
        ((6, 7, "note"), (12, 13, "closing")),
        (),
    ),
    "/services/drugie-uslugi/sxod-razval": (
        "table p p p p h2 p p p p",
        ((9, 10, "closing"),),
        (),
    ),
    "/services/kuzovnoj-remont/remont-kuzova": (
        "p h2 p ol p p h2",
        ((3, 4, "body-types"),),
        ((3, 4, ()),),
    ),
    "/services/kuzovnoj-remont/pokraska-avtomobilya": (
        "p h2 table p p p p p h2 p p h2 p p p h2 p p p",
        ((3, 4, "note"), (4, 5, "note"), (5, 6, "closing")),
        (),
    ),
    "/services/kuzovnoj-remont/remont-kuzovnyix-detalej-avtomobilya": (
        "h2 table p h2 p ol",
        ((2, 3, "note"), (5, 6, "body-types")),
        ((5, 7, ()),),
    ),
    "/services/kuzovnoj-remont/remont-posle-lobovogo-udara": (
        "h2 table p h2 p ol",
        ((5, 6, "body-types-wide-first"),),
        ((5, 7, ((0, "ul", 3),)),),
    ),
    "/services/kuzovnoj-remont/ustranenie-czarapin": (
        "h2 p p h2 p ol",
        ((5, 6, "body-types"),),
        ((5, 4, ()),),
    ),
    "/services/kuzovnoj-remont/remont-bamperov": (
        "h2 h2 h2 p h2 p h2 p h2 p h2 ol p h2 p ol",
        ((2, 10, "stages"), (11, 12, "body-types"), (12, 13, "note"), (15, 16, "body-types")),
        ((11, 5, ()), (15, 7, ())),
    ),
    "/services/planovoe-to/texnicheskoe-obsluzhivanie-to": (
        "h2 p p ul p",
        ((3, 4, "body-types"), (4, 5, "closing")),
        ((3, 4, ()),),
    ),
    "/services/drugie-uslugi/zapravka-i-remont-kondiczionera/": (
        "p h2 ul h2 table p p p p",
        ((5, 6, "note"), (8, 9, "closing")),
        (),
    ),
    "/services/diagnostika/diagnostirovanie-avto-pered-priobreteniem": (
        "h2 p p",
        ((2, 3, "closing"),),
        (),
    ),
    "/services/planovoe-to/zamena-masla-v-dvigatele": (
        "h2 p p p p",
        ((4, 5, "closing"),),
        (),
    ),
    "/services/drugie-uslugi/polirovka-avto/": (
        "table p p p h2 p ul p p",
        ((8, 9, "closing"),),
        (),
    ),
    "/services/diagnostika/diagnostika-tormoznoj-sistemyi": (
        "p h2 ul p p",
        ((4, 5, "closing"),),
        (),
    ),
    "/services/planovoe-to/zamena-filtrov": (
        "h2 ol",
        ((1, 2, "body-types"),),
        ((1, 4, ()),),
    ),
    "/services/remont/remont-tormoznoj-sistemyi": (
        "p p p p p h2 p ul p",
        ((0, 1, "price-note"), (8, 9, "closing")),
        (),
    ),
    "/services/planovoe-to/zamena-salonnogo-filtra": (
        "h2 p p p h2 p p ul p p",
        ((3, 4, "note"), (7, 8, "body-types"), (8, 9, "note"), (9, 10, "closing")),
        ((7, 3, ()),),
    ),
    "/services/drugie-uslugi/evakuacziya-avtomobilya": (
        "p p h2 p p p",
        ((5, 6, "closing"),),
        (),
    ),
    "/services/drugie-uslugi/obrabotka-porogov": (
        "p p h2 ul p p",
        ((5, 6, "closing"),),
        (),
    ),
    "/services/planovoe-to/zamena-tormoznyix-kolodok": (
        "h2 p p ul p",
        ((3, 4, "body-types"), (4, 5, "closing")),
        ((3, 4, ()),),
    ),
    "/services/remont/remont-podveski": (
        "p p p h2 ul p",
        ((5, 6, "closing"),),
        (),
    ),
    "/services/planovoe-to/zamena-tormoznyix-diskov": (
        "h2 p p p ul p h2 p p",
        ((4, 5, "body-types"), (5, 6, "note"), (8, 9, "closing")),
        ((4, 3, ()),),
    ),
    "/services/remont/remont-xodovoj-chasti": (
        "p p",
        ((0, 1, "price-note"), (1, 2, "closing")),
        (),
    ),
    "/services/remont/remont-rulevogo-upravleniya": (
        "table p p h2 p ul p",
        ((6, 7, "closing"),),
        (),
    ),
    "/services/diagnostika/diagnostika-podveski": (
        "h2 p p p p",
        ((4, 5, "closing"),),
        (),
    ),
    "/services/planovoe-to/zamena-texnichenskix-zhidkostej": (
        "h2 p p h2 ul",
        ((4, 5, "body-types"),),
        ((4, 3, ()),),
    ),
    "/services/diagnostika/diagnostika-xodovoj-chasti": (
        "h2 ul p p",
        ((3, 4, "closing"),),
        (),
    ),
    "/services/planovoe-to/zamena-svechej-zazhiganiya": (
        "h2 p p p p",
        ((4, 5, "closing"),),
        (),
    ),
    "/services/remont/remont-elektrooborudovaniya": (
        "p h2 p ul h2 p ul p",
        ((7, 8, "closing"),),
        (),
    ),
    "/services/diagnostika/diagnostika-elektrooborudovaniya": (
        "h2 p p p",
        ((3, 4, "closing"),),
        (),
    ),
    "/services/remont/zamena-remnya-grm": (
        "p p h2 p p p ul p",
        ((1, 2, "closing"), (7, 8, "closing")),
        (),
    ),
    "/services/remont/kondiczionera-klimatkontrolya-pechki": (
        "p table h2 p p",
        ((4, 5, "closing"),),
        (),
    ),
    "/services/remont/sxod-razval": (
        "p table p p p h2 p p p p",
        ((0, 1, "closing"), (9, 10, "closing")),
        (),
    ),
    "/services/diagnostika/diagnostika-kondiczionerapechki": (
        "table h2 p p p",
        ((4, 5, "closing"),),
        (),
    ),
    "/services/planovoe-to/zamena-shhyotok-stekloochistetelej": (
        "h2 p p p",
        ((3, 4, "closing"),),
        (),
    ),
    "/services/remont/remont-sistemyi-oxlazhdeniya": (
        "p p p ul p h2 ul p p p",
        ((0, 1, "price-note"), (9, 10, "closing")),
        (),
    ),
    "/services/diagnostika/diagnostika-sistemyi-oxlazhdeniya": (
        "p h2 p p p p p",
        ((6, 7, "closing"),),
        (),
    ),
    "/services/remont/remont-akppmkpprkppvariatora": (
        "p h2 ul p p p p h2 ul p",
        ((9, 10, "closing"),),
        (),
    ),
    "/services/drugie-uslugi/regulirovka-far": (
        "p h2 p p ul p h2 table p",
        ((8, 9, "closing"),),
        (),
    ),
    "/services/diagnostika/diagnostika-akppmkpprkppvariatora": (
        "p h2 ul p",
        ((3, 4, "closing"),),
        (),
    ),
    "/services/remont/remont-transmissii": (
        "p p p p p h2 p ul h2 p",
        ((9, 10, "closing"),),
        (),
    ),
    "/services/remont/remont-dvigatelya": (
        "h2 ul h2 table table h2 p p p",
        ((8, 9, "closing"),),
        (),
    ),
    "/services/diagnostika/diagnostika-transmissii": (
        "h2 p p p",
        ((3, 4, "closing"),),
        (),
    ),
    "/services/diagnostika/diagnostika-dvigatelya": (
        "h2 ul p ul p h2 ul p p",
        ((8, 9, "closing"),),
        (),
    ),
    "/services/remont/remont-generatora": (
        "p ul p",
        ((2, 3, "closing"),),
        (),
    ),
    "/services/remont/remont-startera": (
        "p h2 ol p",
        ((3, 4, "closing"),),
        (),
    ),
    "/services/remont/remont-vyixlopnoj-sistemyi": (
        "p h2 p ul p p p",
        ((6, 7, "closing"),),
        (),
    ),
    "/services/remont/remont-sistemyi-zazhiganiya": (
        "p p p h2 ul p p",
        ((6, 7, "closing"),),
        (),
    ),
    "/services/remont/remont-kommercheskogo-negabaritnogo": (
        "h2 p p p p",
        ((4, 5, "closing"),),
        (),
    ),
    "/services/avtomojka": (
        "p h2 table p",
        ((3, 4, "note"),),
        (),
    ),
}

EARLY_PRICE_TARGETS = frozenset({
    "/services/remont/remont-tormoznoj-sistemyi",
    "/services/remont/remont-podveski",
    "/services/remont/remont-xodovoj-chasti",
    "/services/remont/remont-sistemyi-oxlazhdeniya",
    "/services/remont/remont-generatora",
})
PRICE_THREE_COLUMN_TARGETS = frozenset({
    "/services/drugie-uslugi/sxod-razval",
    "/services/remont/sxod-razval",
})

_WRAPPERS = {
    "table": "es-service-table-scroll",
    "body-types": "es-service-body-types",
    "body-types-wide-first": "es-service-body-types es-service-body-types--wide-first",
    "note": "es-service-note",
    "price-note": "es-service-price-note",
    "closing": "es-service-closing",
}


class _ShapeMismatch(ValueError):
    pass


@dataclass(slots=True)
class _Node:
    tag: str
    start: int
    end: int = 0
    children: list[_Node] = field(default_factory=list)


class _BodyNodes(HTMLParser):
    """Locate balanced raw slices without reserializing author content."""

    def __init__(self, body: str):
        super().__init__(convert_charrefs=False)
        self.body = body
        self.line_offsets = [0]
        self.line_offsets.extend(index + 1 for index, char in enumerate(body) if char == "\n")
        self.stack: list[_Node] = []
        self.nodes: list[_Node] = []
        self.count = 0

    def _offset(self) -> int:
        line, column = self.getpos()
        return self.line_offsets[line - 1] + column

    def handle_starttag(self, tag, attrs):
        self.count += 1
        if self.count > 20_000 or len(self.stack) >= 32:
            raise _ShapeMismatch()
        node = _Node(tag, self._offset())
        if self.stack:
            self.stack[-1].children.append(node)
        else:
            self.nodes.append(node)
        if tag == "br":
            node.end = node.start + len(self.get_starttag_text())
        else:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        if tag != "br":
            raise _ShapeMismatch()
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1].tag != tag:
            raise _ShapeMismatch()
        node = self.stack.pop()
        closing_end = self.body.find(">", self._offset())
        if closing_end < 0:
            raise _ShapeMismatch()
        node.end = closing_end + 1

    def handle_data(self, data):
        if not self.stack and data.strip():
            raise _ShapeMismatch()

    def handle_entityref(self, name):
        if not self.stack:
            raise _ShapeMismatch()

    def handle_charref(self, name):
        if not self.stack:
            raise _ShapeMismatch()

    def handle_comment(self, data):
        raise _ShapeMismatch()

    def handle_decl(self, decl):
        raise _ShapeMismatch()

    def handle_pi(self, data):
        raise _ShapeMismatch()


def _list_shape(node: _Node) -> tuple[int, tuple[tuple[int, str, int], ...]]:
    if node.tag not in {"ol", "ul"} or any(child.tag != "li" for child in node.children):
        raise _ShapeMismatch()
    nested = []
    for index, item in enumerate(node.children):
        for child in item.children:
            if child.tag in {"ol", "ul"}:
                count, deeper = _list_shape(child)
                if deeper:
                    raise _ShapeMismatch()
                nested.append((index, child.tag, count))
            else:
                pending = list(child.children)
                while pending:
                    descendant = pending.pop()
                    if descendant.tag in {"ol", "ul"}:
                        raise _ShapeMismatch()
                    pending.extend(descendant.children)
    return len(node.children), tuple(nested)


def _decorate_span(body: str, nodes: list[_Node], start: int, end: int, kind: str) -> str:
    first, last = nodes[start], nodes[end - 1]
    if kind != "stages":
        return f'<div class="{_WRAPPERS[kind]}">' + body[first.start:last.end] + "</div>"
    pieces = ['<div class="es-service-stages">']
    cursor = first.start
    for index in range(start, end, 2):
        heading, paragraph = nodes[index:index + 2]
        if (heading.tag, paragraph.tag) != ("h2", "p"):
            raise _ShapeMismatch()
        pieces.extend((
            body[cursor:heading.start],
            '<div class="es-service-stage">',
            body[heading.start:paragraph.end],
            "</div>",
        ))
        cursor = paragraph.end
    pieces.extend((body[cursor:last.end], "</div>"))
    return "".join(pieces)


def render_service_body(primary_target: str, canonical_body: str) -> str:
    """Decorate validated rich content; every unsupported shape stays byte-exact.

    This is a display adapter, not a sanitizer. The public content projector must
    validate canonical rich HTML before its result is marked safe by HTTP.
    """
    profile = _PROFILES.get(primary_target)
    if profile is None or len(canonical_body) > 1_048_576:
        return canonical_body
    shape, spans, lists = profile
    try:
        parser = _BodyNodes(canonical_body)
        parser.feed(canonical_body)
        parser.close()
        nodes = parser.nodes
        if parser.stack or tuple(node.tag for node in nodes) != tuple(shape.split()):
            return canonical_body
        for index, count, nested in lists:
            if _list_shape(nodes[index]) != (count, nested):
                return canonical_body
        pieces = []
        cursor = 0
        display_spans = sorted((*spans, *((index, index + 1, "table") for index, node in enumerate(nodes) if node.tag == "table")))
        for start, end, kind in display_spans:
            first, last = nodes[start], nodes[end - 1]
            if first.start < cursor or last.end <= first.start:
                return canonical_body
            pieces.append(canonical_body[cursor:first.start])
            pieces.append(_decorate_span(canonical_body, nodes, start, end, kind))
            cursor = last.end
        pieces.append(canonical_body[cursor:])
        return "".join(pieces)
    except (IndexError, KeyError, _ShapeMismatch):
        return canonical_body
