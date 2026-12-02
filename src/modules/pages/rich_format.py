"""Closed rich HTML carrier, source admission and server-side formatting.

This module accepts no user selectors, CSS property names, scripts or templates.
The public/private renderers use the same validated atoms without requiring JS.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from html import escape
from html.parser import HTMLParser
from typing import Iterable

import html5lib
import nh3
import tinycss2


MIB = 1_048_576
MAX_ATOMS = 2048
MAX_DISPLAY_ATOMS = 4096
MAX_NODES = 20_000
MAX_DEPTH = 32
MAX_VISIBLE = 200_000
FONT_FAMILIES = {
    "inter": "Inter,Arial,sans-serif",
    "oswald": "Oswald,Arial,sans-serif",
    "arial": "Arial,sans-serif",
    "georgia": "Georgia,serif",
    "times-new-roman": '"Times New Roman",serif',
    "courier-new": '"Courier New",monospace',
}
FONT_PARTS = {
    "inter": ("inter", "arial", "sans-serif"),
    "oswald": ("oswald", "arial", "sans-serif"),
    "arial": ("arial", "sans-serif"),
    "georgia": ("georgia", "serif"),
    "times-new-roman": ("times new roman", "serif"),
    "courier-new": ("courier new", "monospace"),
}
TAGS = frozenset({
    "p", "br", "h1", "h2", "h3", "blockquote", "ul", "ol", "li",
    "strong", "em", "u", "s", "sub", "sup", "span", "a", "table",
    "caption", "thead", "tbody", "tr", "th", "td",
})
INLINE_TAGS = frozenset({"br", "strong", "em", "u", "s", "sub", "sup", "span", "a"})
BLOCK_FORMAT_TAGS = frozenset({"p", "h1", "h2", "h3", "blockquote"})
MARGIN_TAGS = BLOCK_FORMAT_TAGS | {"ul", "ol", "table"}
FORMAT_ATTRS = frozenset({"data-es-font", "data-es-size", "data-es-fg", "data-es-bg"})
MARGIN_ATTRS = frozenset({"data-es-mt", "data-es-mr", "data-es-mb", "data-es-ml"})
BASE_ATTRIBUTE_ORDER = ("href", "title", "colspan", "rowspan", "scope")
ALIASES = {"b": "strong", "i": "em"}


class RichFormatError(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class RichFacts:
    visible: int
    nodes: int
    atoms: frozenset[tuple[str, str]]
    h1_subtrees: tuple[str, ...]


def attributes_for(tag: str) -> frozenset[str]:
    attrs: set[str] = set()
    if tag == "span":
        attrs.update(FORMAT_ATTRS)
    if tag in BLOCK_FORMAT_TAGS or tag in {"th", "td"}:
        attrs.add("data-es-align")
    if tag in MARGIN_TAGS:
        attrs.update(MARGIN_ATTRS)
    if tag == "table":
        attrs.add("data-es-cellpad")
    if tag == "a":
        attrs.update({"href", "title"})
    if tag in {"th", "td"}:
        attrs.update({"rowspan", "colspan"})
    if tag == "th":
        attrs.add("scope")
    return frozenset(attrs)


ATTRIBUTES = {tag: set(attributes_for(tag)) for tag in TAGS}


def _failure(code: str = "rich-format") -> None:
    raise RichFormatError(code)


def _source_string(value: object, *, source: bool) -> str:
    if not isinstance(value, str) or len(value) > MIB:
        _failure("rich")
    try:
        if len(value.encode("utf-8")) > MIB:
            _failure("rich-bytes")
    except UnicodeEncodeError:
        _failure("rich-unicode")
    if unicodedata.normalize("NFC", value) != value:
        _failure("rich-unicode")
    allowed = "\t\r\n" if source else ""
    if any((ord(char) < 32 and char not in allowed) or ord(char) == 127 for char in value):
        _failure("rich-control")
    return value


def validate_atom(name: str, value: str) -> None:
    if name == "data-es-font":
        valid = value in FONT_FAMILIES
    elif name == "data-es-size":
        valid = (
            len(value) <= 16
            and re.fullmatch(r"(?:[1-9][0-9]*)(?:\.[0-9]*[1-9])?", value, flags=re.ASCII) is not None
            and Decimal("8") <= Decimal(value) <= Decimal("72")
        )
    elif name in {"data-es-fg", "data-es-bg"}:
        valid = re.fullmatch(r"#[0-9a-f]{6}", value, flags=re.ASCII) is not None
        valid = valid or (name == "data-es-bg" and value == "transparent")
    elif name == "data-es-align":
        valid = value in {"left", "center", "right", "justify"}
    elif name in MARGIN_ATTRS or name == "data-es-cellpad":
        maximum = 32 if name == "data-es-cellpad" else 64
        valid = (
            len(value) <= 2
            and re.fullmatch(r"(?:0|[1-9][0-9]*)", value, flags=re.ASCII) is not None
            and int(value) <= maximum
        )
    else:
        valid = False
    if not valid:
        _failure("rich-format-value")


def _validate_link(name: str, value: str) -> None:
    # Lazy import keeps the existing URL authority in content.py, without a
    # module-import cycle. No weaker source-specific URL admission exists.
    from .content import ContentValidationError, _internal, _plain, validate_https

    try:
        if name == "title":
            _plain(value, 500, "rich-title", empty=True)
        elif value.startswith("https://"):
            validate_https(value, "rich-href")
        else:
            _internal(value, "rich-href")
    except ContentValidationError as exc:
        raise RichFormatError(exc.code) from None


def _checked_attributes(tag: str, attrs: list[tuple[str, str | None]], *, canonical: bool) -> dict[str, str]:
    if len(attrs) > len(ATTRIBUTES[tag]):
        _failure("rich-attribute")
    values: dict[str, str] = {}
    for name, value in attrs:
        if name in values or name not in ATTRIBUTES[tag] or value is None:
            _failure("rich-attribute")
        values[name] = value
        if name.startswith("data-es-"):
            validate_atom(name, value)
        elif name in {"href", "title"}:
            _validate_link(name, value)
        elif name in {"rowspan", "colspan"}:
            if re.fullmatch(r"(?:[1-9]|[1-9][0-9]|100)", value, flags=re.ASCII) is None:
                _failure("rich-table-attribute")
        elif name == "scope" and value not in {"row", "col"}:
            _failure("rich-table-attribute")
    if tag == "span" and not values:
        _failure("rich-span-empty")
    format_names = sorted(name for name in values if name.startswith("data-es-"))
    if canonical and format_names:
        expected = [name for name in BASE_ATTRIBUTE_ORDER if name in values] + format_names
        if [name for name, _ in attrs] != expected:
            _failure("rich-attribute-order")
    return values


def _font_css(tokens: list) -> str:
    groups: list[list[str]] = [[]]
    for token in tokens:
        if token.type == "whitespace":
            continue
        if token.type == "literal" and token.value == ",":
            groups.append([])
        elif token.type in {"ident", "string"}:
            groups[-1].append(token.value.lower())
        else:
            _failure("rich-source-style")
    parts = tuple(" ".join(group) for group in groups)
    if not all(parts):
        _failure("rich-source-style")
    for font, family in FONT_PARTS.items():
        if parts == family or parts == family[:1]:
            return font
    _failure("rich-source-style")


def _style_atoms(tag: str, value: str) -> dict[str, str]:
    if "\\" in value or "/*" in value or "*/" in value:
        _failure("rich-source-style")
    result: dict[str, str] = {}
    seen: set[str] = set()
    declarations = tinycss2.parse_declaration_list(value, skip_whitespace=True, skip_comments=False)
    for declaration in declarations:
        if declaration.type != "declaration" or declaration.important:
            _failure("rich-source-style")
        name = declaration.lower_name
        if name in seen:
            _failure("rich-source-style")
        seen.add(name)
        tokens = [token for token in declaration.value if token.type != "whitespace"]
        if not tokens or any(token.type in {"comment", "error", "url", "function", "at-keyword"} for token in tokens):
            _failure("rich-source-style")
        raw = tinycss2.serialize(tokens)
        if name == "font-family":
            attr, normalized = "data-es-font", _font_css(declaration.value)
        elif name == "font-size" and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?px", raw, flags=re.ASCII):
            attr, normalized = "data-es-size", raw[:-2]
        elif name in {"color", "background-color"}:
            attr = "data-es-fg" if name == "color" else "data-es-bg"
            normalized = raw.lower()
        elif name == "text-align":
            attr, normalized = "data-es-align", raw.lower()
        elif name in {"margin-top", "margin-right", "margin-bottom", "margin-left"}:
            if re.fullmatch(r"[0-9]+px", raw, flags=re.ASCII) is None:
                _failure("rich-source-style")
            attr = "data-es-" + {"margin-top": "mt", "margin-right": "mr", "margin-bottom": "mb", "margin-left": "ml"}[name]
            normalized = raw[:-2]
        elif name == "padding" and tag == "table" and re.fullmatch(r"[0-9]+px", raw, flags=re.ASCII):
            # Explicit table-only single-value exception; not CSS shorthand.
            attr, normalized = "data-es-cellpad", raw[:-2]
        else:
            _failure("rich-source-style")
        if attr not in attributes_for(tag) or attr in result:
            _failure("rich-source-style")
        validate_atom(attr, normalized)
        result[attr] = normalized
    if not declarations:
        _failure("rich-source-style")
    return result


class _CarrierParser(HTMLParser):
    def __init__(self, value: str, *, source: bool = False):
        super().__init__(convert_charrefs=True)
        self.value = value
        self.source = source
        self.stack: list[tuple[str, int, int, int]] = []
        self.nodes = 0
        self.visible = 0
        self.breaks = 0
        self.atoms: set[tuple[str, str]] = set()
        self.h1_subtrees: list[str] = []
        self.output: list[str] = []
        self.tag_sequence: list[str] = []
        self.line_offsets = [0]
        self.line_offsets.extend(match.end() for match in re.finditer("\n", value))

    def _offset(self) -> int:
        line, column = self.getpos()
        return self.line_offsets[line - 1] + column

    def _node(self) -> None:
        self.nodes += 1
        if self.nodes > MAX_NODES:
            _failure("rich-shape")

    def handle_starttag(self, original_tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = ALIASES.get(original_tag, original_tag) if self.source else original_tag
        if tag not in TAGS:
            _failure("rich-tag")
        self._node()
        if any(ancestor == "span" for ancestor, _, _, _ in self.stack) and tag not in INLINE_TAGS:
            _failure("rich-span-content")
        if self.source:
            raw: dict[str, str] = {}
            for name, item in attrs:
                if name in raw or item is None:
                    _failure("rich-attribute")
                raw[name] = item
            style = raw.pop("style", None)
            if style is not None:
                formatted = _style_atoms(tag, style)
                if set(raw) & set(formatted):
                    _failure("rich-source-style")
                raw.update(formatted)
            attrs = list(raw.items())
        checked = _checked_attributes(tag, attrs, canonical=not self.source)
        self.atoms.update((name, item) for name, item in checked.items() if name.startswith("data-es-"))
        if len(self.atoms) > MAX_ATOMS:
            _failure("rich-format-atoms")
        self.tag_sequence.append(tag)
        if self.source:
            order = [name for name in BASE_ATTRIBUTE_ORDER if name in checked]
            order += sorted(name for name in checked if name.startswith("data-es-"))
            serialized = "".join(' ' + name + '="' + escape(checked[name], quote=True) + '"' for name in order)
            self.output.append("<" + tag + serialized + ">")
        if tag == "br":
            self.breaks += 1
        else:
            self.stack.append((tag, self._offset(), self.visible, self.breaks))
            if len(self.stack) > MAX_DEPTH:
                _failure("rich-shape")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "br" or not self.source:
            _failure("rich-noncanonical")
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, original_tag: str) -> None:
        tag = ALIASES.get(original_tag, original_tag) if self.source else original_tag
        if not self.stack or self.stack[-1][0] != tag:
            _failure("rich-shape")
        _, start, initial_visible, initial_breaks = self.stack.pop()
        if tag == "span" and self.visible == initial_visible and self.breaks == initial_breaks:
            _failure("rich-span-empty")
        if tag == "h1" and not self.source:
            end = self.value.find(">", self._offset()) + 1
            if end <= 0:
                _failure("rich-shape")
            self.h1_subtrees.append(self.value[start:end])
        if self.source:
            self.output.append("</" + tag + ">")

    def handle_data(self, data: str) -> None:
        if data:
            self._node()
            self.visible += len(data)
            if self.visible > MAX_VISIBLE:
                _failure("rich-visible")
        if self.source:
            # Source indentation is visibly normalized, never accepted as a
            # silent mutation. The UI confirms the returned canonical diff.
            self.output.append(escape(re.sub(r"[\t\r\n]", " ", data), quote=False))

    def handle_comment(self, data: str) -> None:
        _failure("rich-comment")

    def handle_decl(self, decl: str) -> None:
        _failure("rich-declaration")

    def unknown_decl(self, data: str) -> None:
        _failure("rich-declaration")

    def handle_pi(self, data: str) -> None:
        _failure("rich-declaration")

    def finish(self) -> None:
        self.feed(self.value)
        self.close()
        if self.stack:
            _failure("rich-shape")


def _clean(value: str) -> str:
    return nh3.clean(value, tags=set(TAGS), attributes=ATTRIBUTES,
                     url_schemes={"https"}, link_rel=None, strip_comments=True)


def validate_rich_fragment(value: object) -> RichFacts:
    """Validate without rewriting accepted bytes, including legacy fragments."""
    value = _source_string(value, source=False)
    parser = _CarrierParser(value)
    parser.finish()  # Bounded scan before invoking the HTML5 sanitizer.
    cleaned = _clean(value)
    if cleaned != value or _clean(cleaned) != cleaned:
        _failure("rich-noncanonical")
    return RichFacts(parser.visible, parser.nodes, frozenset(parser.atoms), tuple(parser.h1_subtrees))


def normalize_rich_source(source: object) -> str:
    """Return a closed candidate; never strip unknown or active input silently."""
    source = _source_string(source, source=True)
    # Already accepted fragments are exact, even when legacy attribute order
    # differs from the deterministic order used by newly formatted elements.
    try:
        validate_rich_fragment(source)
    except RichFormatError:
        pass
    else:
        return source
    parser = _CarrierParser(source, source=True)
    parser.finish()
    try:
        tree = html5lib.HTMLParser(strict=True, namespaceHTMLElements=False).parseFragment(source)
    except (html5lib.html5parser.ParseError, ValueError):
        _failure("rich-source-structure")
    sequence = [ALIASES.get(element.tag, element.tag) for element in tree.iter() if element is not tree]
    if sequence != parser.tag_sequence:
        _failure("rich-source-structure")
    candidate = _clean("".join(parser.output))
    validate_rich_fragment(candidate)
    return candidate


def protected_h1_unchanged(current: object, candidate: object) -> bool:
    """Per-field content protection; offsets relative to ordinary text may move."""
    return validate_rich_fragment(current).h1_subtrees == validate_rich_fragment(candidate).h1_subtrees


def compile_rich_styles(fragments: Iterable[str], *, atom_cap: int = MAX_DISPLAY_ATOMS) -> str:
    """Compile only admitted atoms, with fixed selectors under host-owned roots."""
    if type(atom_cap) is not int or not 1 <= atom_cap <= MAX_DISPLAY_ATOMS:
        _failure("rich-format-atoms")
    atoms: set[tuple[str, str]] = set()
    for fragment in fragments:
        atoms.update(validate_rich_fragment(fragment).atoms)
        if len(atoms) > atom_cap:
            _failure("rich-format-atoms")
    rules: list[str] = []
    for name, value in sorted(atoms):
        selector = '.es-rich [' + name + '="' + value + '"]'
        if name == "data-es-font":
            declaration = "font-family:" + FONT_FAMILIES[value]
        elif name == "data-es-size":
            declaration = "font-size:" + value + "px"
        elif name == "data-es-fg":
            declaration = "color:" + value
        elif name == "data-es-bg":
            declaration = "background-color:" + value
        elif name == "data-es-align":
            declaration = "text-align:" + value
        elif name in MARGIN_ATTRS:
            declaration = {
                "data-es-mt": "margin-top", "data-es-mr": "margin-right",
                "data-es-mb": "margin-bottom", "data-es-ml": "margin-left",
            }[name] + ":" + value + "px"
        else:
            # Each selector addresses only cells owned by this exact table.
            table = '.es-rich table[' + name + '="' + value + '"]'
            selector = table + ' > :is(thead,tbody) > tr > :is(th,td),' + table + ' > tr > :is(th,td)'
            declaration = "padding:" + value + "px"
        # Existing approved page CSS uses an ID prefix; a closed trusted
        # priority is needed so the chosen stored format wins consistently.
        rules.append(selector + "{" + declaration + "!important}")
    return "\n".join(rules)
