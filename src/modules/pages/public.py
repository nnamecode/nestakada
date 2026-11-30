from __future__ import annotations

import copy
import re
import uuid
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

from django.core.exceptions import ValidationError
from django.db import DatabaseError, models
from django.db.models import Count, Subquery

from modules.gallery.api import GalleryAlbum, GalleryPhoto
from modules.media.api import (
    MediaUsageError,
    PublicPageMediaFile,
    project_public_gallery_files,
    project_public_page_media,
)

from .content import ContentValidationError, canonical_payload_hash, validate_payload
from .models import Page, PageContent, PageKind, Route, RouteMode, RouteOutcome, SiteSettings


_PAGE_CAP = 512


class PublicReadError(RuntimeError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class PublicBlank:
    pass


@dataclass(frozen=True, slots=True)
class PublicPage:
    page_id: uuid.UUID
    kind: str
    requested_target: str
    primary_target: str
    requested_mode: str


@dataclass(frozen=True, slots=True)
class PublicRedirect:
    primary_target: str
    status: int = 301


@dataclass(frozen=True, slots=True)
class PublicNavigationItem:
    page_id: uuid.UUID
    name: str
    primary_target: str
    children: tuple[PublicNavigationItem, ...]


@dataclass(frozen=True, slots=True)
class PublicSeo:
    title: str
    description: str
    allow_index: bool


@dataclass(frozen=True, slots=True)
class PublicExternalLink:
    label: str
    https_url: str


@dataclass(frozen=True, slots=True)
class PublicPartnerLinksDocument:
    page_id: uuid.UUID
    primary_target: str
    h1: str
    seo: PublicSeo
    breadcrumbs: tuple[PublicServiceLink, ...]
    links: tuple[PublicExternalLink, ...]


@dataclass(frozen=True, slots=True)
class PublicEmptyDocument:
    page_id: uuid.UUID
    primary_target: str
    h1: str
    seo: PublicSeo
    breadcrumbs: tuple[PublicServiceLink, ...]


@dataclass(frozen=True, slots=True)
class PublicLegacyTextDocument:
    page_id: uuid.UUID
    primary_target: str
    h1: str
    seo: PublicSeo
    kind: str
    intro: str
    body: str
    breadcrumbs: tuple[PublicServiceLink, ...]


@dataclass(frozen=True, slots=True)
class PublicServiceLink:
    label: str
    target: str


@dataclass(frozen=True, slots=True)
class PublicServiceSection:
    label: str
    target: str
    items: tuple[PublicServiceLink, ...]
    image: PublicImage | None = None


@dataclass(frozen=True, slots=True)
class PublicServiceCatalogDocument:
    page_id: uuid.UUID
    primary_target: str
    h1: str
    seo: PublicSeo
    intro: str
    is_master: bool
    breadcrumbs: tuple[PublicServiceLink, ...]
    sections: tuple[PublicServiceSection, ...]
    related_works: tuple[PublicHomeWork, ...] = ()


@dataclass(frozen=True, slots=True)
class PublicImage:
    url: str
    mime_type: str
    width: int | None
    height: int | None
    alt: str


@dataclass(frozen=True, slots=True)
class PublicServicePriceRow:
    label: str
    values: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PublicServiceBeforeAfter:
    image: PublicImage
    caption: str


@dataclass(frozen=True, slots=True)
class PublicServiceContentDocument:
    page_id: uuid.UUID
    primary_target: str
    h1: str
    seo: PublicSeo
    intro: str
    body: str
    breadcrumbs: tuple[PublicServiceLink, ...]
    children: tuple[PublicServiceLink, ...]
    hero: PublicImage | None
    body_images: tuple[PublicImage, ...]
    works: tuple[PublicImage, ...]
    price_columns: tuple[str, ...]
    price_rows: tuple[PublicServicePriceRow, ...]
    related_works: tuple[PublicHomeWork, ...] = ()
    before_after: tuple[PublicServiceBeforeAfter, ...] = ()
    category_navigation: PublicServiceSection | None = None


@dataclass(frozen=True, slots=True)
class PublicGalleryCard:
    label: str
    target: str
    photo_count: int
    cover: PublicImage
    photos: tuple[PublicImage, ...]


@dataclass(frozen=True, slots=True)
class PublicGalleryCatalogDocument:
    page_id: uuid.UUID
    primary_target: str
    h1: str
    seo: PublicSeo
    intro: str
    breadcrumbs: tuple[PublicServiceLink, ...]
    cards: tuple[PublicGalleryCard, ...]
    is_second_page: bool


@dataclass(frozen=True, slots=True)
class PublicGalleryAlbumDocument:
    page_id: uuid.UUID
    primary_target: str
    h1: str
    seo: PublicSeo
    intro: str
    breadcrumbs: tuple[PublicServiceLink, ...]
    photos: tuple[PublicImage, ...]


@dataclass(frozen=True, slots=True)
class PublicArticleCard:
    label: str
    target: str
    category: str
    image: PublicImage | None


@dataclass(frozen=True, slots=True)
class PublicArticlesCatalogDocument:
    page_id: uuid.UUID
    primary_target: str
    h1: str
    seo: PublicSeo
    intro: str
    breadcrumbs: tuple[PublicServiceLink, ...]
    cards: tuple[PublicArticleCard, ...]


@dataclass(frozen=True, slots=True)
class PublicArticleDocument:
    page_id: uuid.UUID
    primary_target: str
    h1: str
    seo: PublicSeo
    intro: str
    body: str
    breadcrumbs: tuple[PublicServiceLink, ...]
    hero: PublicImage | None


@dataclass(frozen=True, slots=True)
class PublicActionCard:
    title: str
    title_prefix: str
    title_accent: str
    title_suffix: str
    body: str
    internal_url: str
    image: PublicImage


@dataclass(frozen=True, slots=True)
class PublicActionsDocument:
    page_id: uuid.UUID
    primary_target: str
    h1: str
    seo: PublicSeo
    intro: str
    breadcrumbs: tuple[PublicServiceLink, ...]
    cards: tuple[PublicActionCard, ...]


@dataclass(frozen=True, slots=True)
class PublicReviewCard:
    title: str
    https_url: str
    caption: str
    image: PublicImage


@dataclass(frozen=True, slots=True)
class PublicReviewsDocument:
    page_id: uuid.UUID
    primary_target: str
    h1: str
    seo: PublicSeo
    intro: str
    breadcrumbs: tuple[PublicServiceLink, ...]
    cards: tuple[PublicReviewCard, ...]


@dataclass(frozen=True, slots=True)
class PublicContactsDocument:
    page_id: uuid.UUID
    primary_target: str
    h1: str
    seo: PublicSeo
    intro: str
    body: str
    breadcrumbs: tuple[PublicServiceLink, ...]
    gallery: tuple[PublicImage, ...]


@dataclass(frozen=True, slots=True)
class PublicHomeComparison:
    heading: str
    bullets: tuple[str, ...]
    result_mark: str
    result_text: str


@dataclass(frozen=True, slots=True)
class PublicHomeStep:
    title: str
    body: str
    image: PublicImage | None


@dataclass(frozen=True, slots=True)
class PublicHomeService:
    label: str
    caption: str
    target: str
    image: PublicImage


@dataclass(frozen=True, slots=True)
class PublicHomePriceRow:
    label: str
    target: str
    price_text: str


@dataclass(frozen=True, slots=True)
class PublicHomePriceGroup:
    key: str
    label: str
    target: str
    rows: tuple[PublicHomePriceRow, ...]


@dataclass(frozen=True, slots=True)
class PublicHomeWork:
    label: str
    photo_count_text: str
    target: str
    image: PublicImage
    photos: tuple[PublicImage, ...]


@dataclass(frozen=True, slots=True)
class PublicHomeDocument:
    page_id: uuid.UUID
    primary_target: str
    h1: str
    seo: PublicSeo
    lead: str
    about: str
    contact_text: str
    hero: PublicImage
    advantages: tuple[str, ...]
    comparisons: tuple[PublicHomeComparison, ...]
    steps: tuple[PublicHomeStep, ...]
    services: tuple[PublicHomeService, ...]
    prices: tuple[PublicHomePriceGroup, ...]
    photo_strip: PublicImage
    works: tuple[PublicHomeWork, ...]
    reviews_heading: str
    reviews_target: str
    reviews_label: str
    review_previews: tuple[PublicReviewCard, ...]


@dataclass(frozen=True, slots=True)
class PublicHomeLegacyDocument:
    page_id: uuid.UUID
    primary_target: str
    h1: str
    seo: PublicSeo
    lead: str
    about: str
    contact_text: str


_LEGACY_PLAIN_KINDS = {
    PageKind.LEGACY_PARTNER_LINKS,
    PageKind.LEGACY_DIRECTOR_MESSAGE,
    PageKind.LEGACY_NEWS_ARTICLE,
    PageKind.LEGACY_EMPTY_MAIN,
    PageKind.LEGACY_NEWS_CATALOG,
    PageKind.LEGACY_UNDER_CONSTRUCTION,
    PageKind.LEGACY_CAMERA_SCHEDULE_TEXT,
}
_SERVICE_CATALOG_KINDS = {
    PageKind.SERVICES_MASTER_CATALOG,
    PageKind.SERVICE_CATALOG,
}
_SERVICE_CONTENT_KINDS = {
    PageKind.SERVICE_SECTION_OVERVIEW,
    PageKind.SERVICE_DETAIL,
}
_ARTICLE_KINDS = {
    PageKind.ARTICLES_CATALOG,
    PageKind.ARTICLE,
}
_ARTICLE_CATEGORIES = {
    "/articles/zamena-masla-v-dvigatele": "Обслуживание",
    "/articles/zamena-texnicheskix-zhidkostej": "Обслуживание",
    "/articles/zamena-filtrov-avtomobilya": "Обслуживание",
    "/articles/kompyuternaya-diagnostika-avtomobilya": "Диагностика",
    "/articles/remen-grm": "Двигатель",
    "/articles/remont-akpp": "Трансмиссия",
    "/articles/remont-dvigatelya-avtomobilya": "Двигатель",
    "/articles/remont-i-diagnostika-avtoelektriki": "Электрика",
    "/articles/remont-mkpp": "Трансмиссия",
    "/articles/polirovka-far": "Оптика",
    "/articles/regulirovka-razval-sxozhdeniya-koles": "Ходовая",
    "/articles/kachestvennyie-uslugi-shinomontazha": "Колёса",
    "/articles/sistema-oxlazhdeniya-dvigatelya": "Двигатель",
    "/articles/ochistka-kondiczionera": "Климат",
    "/articles/kuzovnoj-remont-avtomobilya": "Кузов",
    "/articles/povrezhdenie-lakokrasochnogo-pokryitiya": "Кузов",
    "/articles/pokraska-bampera": "Кузов",
    "/articles/kompleksnaya-shumoizolyacziya": "Комфорт",
}


def _target_is_valid(target: object) -> bool:
    if not isinstance(target, str) or not 1 <= len(target) <= 2048:
        return False
    if target.startswith("//"):
        return False
    if re.search(r"%(?![0-9A-Fa-f]{2})", target):
        return False
    try:
        parsed = urlsplit(target)
        decoded_path = unquote(parsed.path, errors="strict")
        decoded_query = unquote(parsed.query, errors="strict")
    except (UnicodeDecodeError, ValueError):
        return False
    return not (
        not target.startswith("/")
        or parsed.scheme
        or parsed.netloc
        or parsed.fragment
        or "\\" in target
        or "\\" in decoded_path
        or any(
            ord(char) < 32 or ord(char) == 127 or char.isspace()
            for char in target + decoded_path + decoded_query
        )
        or any(segment in {".", ".."} for segment in decoded_path.split("/"))
    )


def _settings_annotations() -> dict[str, Subquery]:
    grouped = (
        SiteSettings.objects.filter(singleton_key=True)
        .values("singleton_key")
        .annotate(row_count=Count("id"))
    )
    return {
        "public_settings_count": Subquery(
            grouped.values("row_count"),
            output_field=models.IntegerField(),
        ),
        "public_structure_generation": Subquery(
            SiteSettings.objects.filter(singleton_key=True).values(
                "structure_generation"
            ),
            output_field=models.PositiveBigIntegerField(),
        ),
    }


def _exact_generation() -> int:
    values = list(
        SiteSettings.objects.filter(singleton_key=True)
        .values_list("structure_generation", flat=True)[:2]
    )
    if len(values) != 1 or type(values[0]) is not int or values[0] < 1:
        raise PublicReadError("UNAVAILABLE")
    return values[0]


def _validate_route(route: Route) -> None:
    if (
        route.mode not in RouteMode.values
        or route.outcome not in RouteOutcome.values
        or route.page.kind not in PageKind.values
    ):
        raise PublicReadError("UNAVAILABLE")
    try:
        route.clean()
    except ValidationError:
        raise PublicReadError("UNAVAILABLE") from None


def _primary_route(routes: list[Route]) -> Route:
    primary = [route for route in routes if route.mode == RouteMode.PRIMARY]
    if len(primary) != 1:
        raise PublicReadError("UNAVAILABLE")
    _validate_route(primary[0])
    return primary[0]


@dataclass(frozen=True, slots=True)
class _HomePriceFact:
    row_id: str
    amount: str | None
    from_amount: bool | None


@dataclass(frozen=True, slots=True)
class _HomeSourceFact:
    page_id: str
    present: bool
    visible: bool
    generation: int | None
    payload_hash: str | None
    primary_target: str | None
    prices: tuple[_HomePriceFact, ...]


@dataclass(frozen=True, slots=True)
class _HomeWorkGalleryProjection:
    signature: tuple
    photos: tuple[PublicImage, ...]


def _home_bindings(profile: dict) -> dict[str, set[str]]:
    bindings: dict[str, set[str]] = {}

    def add(page_id, row_id=None) -> None:
        if page_id is None:
            return
        rows = bindings.setdefault(page_id, set())
        if row_id is not None:
            rows.add(row_id)

    for item in profile["services"]:
        add(item["source_page_id"])
    for group in profile["prices"]:
        add(group["source_page_id"])
        for row in group["rows"]:
            add(row["source_page_id"], row["source_row_id"])
    for item in profile["works"]:
        add(item["source_page_id"])
    if len(bindings) > 64:
        raise PublicReadError("UNAVAILABLE")
    return bindings


def _capture_home_sources(profile: dict) -> tuple[_HomeSourceFact, ...]:
    bindings = _home_bindings(profile)
    page_ids = list(bindings)
    pages = list(Page.objects.filter(pk__in=page_ids).order_by("id")[:65])
    if len(pages) > 64:
        raise PublicReadError("UNAVAILABLE")
    page_by_id = {str(page.id): page for page in pages}
    routes = list(
        Route.objects.select_related("page")
        .filter(page_id__in=[page.id for page in pages], mode=RouteMode.PRIMARY)
        .order_by("page_id", "id")[:65]
    )
    route_by_page: dict[str, Route] = {}
    for route in routes:
        key = str(route.page_id)
        if key in route_by_page:
            raise PublicReadError("UNAVAILABLE")
        _validate_route(route)
        route_by_page[key] = route
    contents = list(
        PageContent.objects.filter(page_id__in=[page.id for page in pages])
        .order_by("page_id")[:65]
    )
    content_by_page = {str(content.page_id): content for content in contents}
    if len(content_by_page) != len(contents):
        raise PublicReadError("UNAVAILABLE")

    facts: list[_HomeSourceFact] = []
    for page_id in sorted(bindings):
        page = page_by_id.get(page_id)
        if page is None:
            facts.append(_HomeSourceFact(page_id, False, False, None, None, None, ()))
            continue
        route = route_by_page.get(page_id)
        content = content_by_page.get(page_id)
        if route is None or content is None:
            raise PublicReadError("UNAVAILABLE")
        if canonical_payload_hash(content.current_payload) != content.current_hash:
            raise PublicReadError("UNAVAILABLE")
        validate_payload(content.current_payload, page.kind)
        wanted_rows = bindings[page_id]
        price_facts: list[_HomePriceFact] = []
        if wanted_rows:
            fields = content.current_payload["fields"]
            price_rows = fields.get("price_rows")
            indexed = (
                {row["id"]: row for row in price_rows["rows"]}
                if isinstance(price_rows, dict)
                else {}
            )
            if isinstance(price_rows, dict) and len(indexed) != len(price_rows["rows"]):
                raise PublicReadError("UNAVAILABLE")
            for row_id in sorted(wanted_rows):
                row = indexed.get(row_id)
                amounts = (
                    [cell for cell in row["cells"] if cell["kind"] == "amount"]
                    if row is not None
                    else []
                )
                price_facts.append(
                    _HomePriceFact(
                        row_id,
                        amounts[0]["amount"] if len(amounts) == 1 else None,
                        amounts[0]["from"] if len(amounts) == 1 else None,
                    )
                )
        facts.append(
            _HomeSourceFact(
                page_id=page_id,
                present=True,
                visible=page.is_published,
                generation=content.generation,
                payload_hash=content.current_hash,
                primary_target=route.target,
                prices=tuple(price_facts),
            )
        )
    return tuple(facts)


def _home_visible(item: dict, sources: dict[str, _HomeSourceFact]) -> bool:
    source_id = item["source_page_id"]
    if source_id is None:
        return item["fallback_visible"]
    source = sources[source_id]
    return source.visible if source.present else item["fallback_visible"]


def _format_amount(amount: str, from_amount: bool) -> str:
    try:
        value = Decimal(amount)
    except (InvalidOperation, TypeError, ValueError):
        raise PublicReadError("UNAVAILABLE") from None
    if not value.is_finite() or value < 0 or type(from_amount) is not bool:
        raise PublicReadError("UNAVAILABLE")
    text = format(value.normalize(), "f")
    whole, dot, fraction = text.partition(".")
    chunks = [
        whole[max(0, len(whole) - offset - 3):len(whole) - offset]
        for offset in range(0, len(whole), 3)
    ]
    grouped = " ".join(reversed(chunks))
    return ("от " if from_amount else "") + grouped + (dot + fraction if fraction else "") + " ₽"


def _public_image(file: PublicPageMediaFile, alt: str) -> PublicImage:
    return PublicImage(
        url=f"/media/{file.storage_key}",
        mime_type=file.mime_type,
        width=file.width,
        height=file.height,
        alt=alt,
    )


def _capture_home_work_gallery(
    item: dict,
    sources: dict[str, _HomeSourceFact],
    cover: PublicImage,
) -> _HomeWorkGalleryProjection:
    source_id = item["source_page_id"]
    if source_id is None or not sources[source_id].present:
        return _HomeWorkGalleryProjection(signature=(), photos=(cover,))
    source = sources[source_id]
    if not source.visible or source.primary_target != item["url"]:
        raise PublicReadError("UNAVAILABLE")
    albums = list(
        GalleryAlbum.objects.select_related("page", "page__parent")
        .filter(page_id=source_id)
        .order_by("id")[:2]
    )
    if len(albums) != 1:
        raise PublicReadError("UNAVAILABLE")
    album = albums[0]
    if (
        type(album.generation) is not int
        or album.generation < 1
        or album.page.kind != PageKind.GALLERY_ALBUM
        or not album.page.is_published
        or album.page.parent is None
        or album.page.parent.kind != PageKind.GALLERY_CATALOG
    ):
        raise PublicReadError("UNAVAILABLE")
    _typed_physical_chain(album.page)
    photos = tuple(
        GalleryPhoto.objects.filter(album_id=album.id).order_by("position", "id")[:65]
    )
    if not 1 <= len(photos) <= 64:
        raise PublicReadError("UNAVAILABLE")
    for photo in photos:
        photo.clean()
    files = project_public_gallery_files([photo.asset_id for photo in photos])
    signature = (
        album.id,
        album.generation,
        album.page_id,
        album.page.parent_id,
        tuple((photo.id, photo.asset_id, photo.position, photo.alt) for photo in photos),
        tuple(
            (
                file.asset_id,
                file.storage_key,
                file.mime_type,
                file.width,
                file.height,
            )
            for file in sorted(files.values(), key=lambda value: value.asset_id)
        ),
    )
    return _HomeWorkGalleryProjection(
        signature=signature,
        photos=tuple(_public_image(files[photo.asset_id], photo.alt) for photo in photos),
    )


def project_home(
    page: PublicPage,
) -> PublicBlank | PublicHomeDocument | PublicHomeLegacyDocument:
    if not isinstance(page, PublicPage) or page.kind != PageKind.HOME:
        raise PublicReadError("UNAVAILABLE")
    try:
        try:
            current = (
                Page.objects.select_related("content")
                .annotate(**_settings_annotations())
                .get(pk=page.page_id)
            )
        except (Page.DoesNotExist, PageContent.DoesNotExist):
            raise PublicReadError("UNAVAILABLE") from None
        if (
            current.public_settings_count != 1
            or type(current.public_structure_generation) is not int
            or current.public_structure_generation < 1
            or current.kind != PageKind.HOME
        ):
            raise PublicReadError("UNAVAILABLE")
        if not current.is_published:
            return PublicBlank()
        content = current.content
        if canonical_payload_hash(content.current_payload) != content.current_hash:
            raise PublicReadError("UNAVAILABLE")
        media_values = validate_payload(content.current_payload, PageKind.HOME)
        routes = list(Route.objects.select_related("page").filter(page_id=current.id).order_by("id"))
        primary = _primary_route(routes)
        if primary.target != page.primary_target:
            raise PublicReadError("UNAVAILABLE")
        requested = [
            route for route in routes
            if route.target == page.requested_target and route.mode == page.requested_mode
        ]
        if len(requested) != 1:
            raise PublicReadError("UNAVAILABLE")
        _validate_route(requested[0])

        fields = content.current_payload["fields"]
        seo_fields = fields["seo"]
        common = {
            "page_id": current.id,
            "primary_target": primary.target,
            "h1": fields["heading"]["h1"],
            "seo": PublicSeo(
                title=seo_fields["title"],
                description=seo_fields["description"],
                allow_index=seo_fields["allow_index"],
            ),
        }
        profile = fields.get("home_profile")
        if profile is None:
            if any(media_values.values()):
                raise PublicReadError("UNAVAILABLE")
            project_public_page_media(page_id=current.id, expected_media=media_values)
            final_page = Page.objects.select_related("content").get(pk=current.id)
            if (
                not final_page.is_published
                or final_page.content.generation != content.generation
                or final_page.content.current_hash != content.current_hash
                or _exact_generation() != current.public_structure_generation
            ):
                raise PublicReadError("UNAVAILABLE")
            return PublicHomeLegacyDocument(
                **common,
                lead=fields["lead"],
                about=fields["about"],
                contact_text=fields["contact_text"],
            )
        first_sources = _capture_home_sources(profile)
        projected_media = project_public_page_media(
            page_id=current.id,
            expected_media=media_values,
        )
        sources = {fact.page_id: fact for fact in first_sources}
        files = {
            str(file.asset_id): file
            for values in projected_media.values()
            for file in values
        }
        hero = _public_image(files[profile["hero"]["asset_id"]], profile["hero"]["alt"])
        steps = tuple(
            PublicHomeStep(
                title=copy_row["title"],
                body=copy_row["body"],
                image=(
                    _public_image(
                        files[profile["steps"][position]["asset_id"]],
                        profile["steps"][position]["alt"],
                    )
                    if position < len(profile["steps"]) else None
                ),
            )
            for position, copy_row in enumerate(fields["process_steps"])
        )
        services = tuple(
            PublicHomeService(
                label=item["label"],
                caption=item["caption"],
                target=item["url"],
                image=_public_image(files[item["asset_id"]], item["alt"]),
            )
            for item in profile["services"]
            if _home_visible(item, sources)
        )
        price_groups: list[PublicHomePriceGroup] = []
        for group in profile["prices"]:
            group_source = sources.get(group["source_page_id"])
            if group_source is not None and group_source.present and not group_source.visible:
                continue
            rows: list[PublicHomePriceRow] = []
            for item in group["rows"]:
                if not _home_visible(item, sources):
                    continue
                price_text = item["price_text"]
                if item["source_page_id"] is not None:
                    source = sources[item["source_page_id"]]
                    if source.present and source.visible:
                        price = next(
                            (value for value in source.prices if value.row_id == item["source_row_id"]),
                            None,
                        )
                        if price is None or price.amount is None or price.from_amount is None:
                            continue
                        price_text = _format_amount(price.amount, price.from_amount)
                rows.append(PublicHomePriceRow(item["label"], item["url"], price_text))
            if rows:
                price_groups.append(
                    PublicHomePriceGroup(group["key"], group["label"], group["url"], tuple(rows))
                )
        works_list: list[PublicHomeWork] = []
        work_gallery_signatures: list[tuple[dict, tuple]] = []
        for item in profile["works"]:
            if not _home_visible(item, sources):
                continue
            cover = _public_image(files[item["asset_id"]], item["alt"])
            gallery = _capture_home_work_gallery(item, sources, cover)
            work_gallery_signatures.append((item, gallery.signature))
            works_list.append(
                PublicHomeWork(
                    label=item["label"],
                    photo_count_text=item["photo_count_text"],
                    target=item["url"],
                    image=cover,
                    photos=gallery.photos,
                )
            )
        works = tuple(works_list)
        try:
            reviews_page = resolve_public_target(profile["reviews"]["url"])
        except PublicReadError as exc:
            if exc.code != "NOT_FOUND":
                raise
            reviews_page = PublicBlank()
        review_previews = ()
        if not isinstance(reviews_page, PublicBlank):
            if not isinstance(reviews_page, PublicPage) or reviews_page.kind != PageKind.REVIEWS:
                raise PublicReadError("UNAVAILABLE")
            reviews_document = project_reviews(reviews_page)
            if not isinstance(reviews_document, PublicBlank):
                if not isinstance(reviews_document, PublicReviewsDocument) or len(reviews_document.cards) != 10:
                    raise PublicReadError("UNAVAILABLE")
                review_previews = reviews_document.cards[:3]
        for item, signature in work_gallery_signatures:
            cover = _public_image(files[item["asset_id"]], item["alt"])
            if _capture_home_work_gallery(item, sources, cover).signature != signature:
                raise PublicReadError("UNAVAILABLE")
        final_sources = _capture_home_sources(profile)
        if first_sources != final_sources:
            raise PublicReadError("UNAVAILABLE")
        final_page = Page.objects.select_related("content").get(pk=current.id)
        if (
            not final_page.is_published
            or final_page.content.generation != content.generation
            or final_page.content.current_hash != content.current_hash
            or _exact_generation() != current.public_structure_generation
        ):
            raise PublicReadError("UNAVAILABLE")
        return PublicHomeDocument(
            **common,
            lead=fields["lead"],
            about=fields["about"],
            contact_text=fields["contact_text"],
            hero=hero,
            advantages=tuple(profile["advantages"]),
            comparisons=tuple(
                PublicHomeComparison(
                    item["heading"], tuple(item["bullets"]), item["result_mark"], item["result_text"]
                )
                for item in profile["comparisons"]
            ),
            steps=steps,
            services=services,
            prices=tuple(price_groups),
            photo_strip=_public_image(
                files[profile["photo_strip"]["asset_id"]], profile["photo_strip"]["alt"]
            ),
            works=works,
            reviews_heading=profile["reviews"]["heading"],
            reviews_target=profile["reviews"]["url"],
            reviews_label=profile["reviews"]["label"],
            review_previews=review_previews,
        )
    except PublicReadError:
        raise
    except (
        ContentValidationError,
        DatabaseError,
        KeyError,
        MediaUsageError,
        Page.DoesNotExist,
        PageContent.DoesNotExist,
        TypeError,
        ValueError,
        ValidationError,
    ):
        raise PublicReadError("UNAVAILABLE") from None


def project_legacy_plain(
    page: PublicPage,
) -> PublicBlank | PublicPartnerLinksDocument | PublicEmptyDocument | PublicLegacyTextDocument:
    if not isinstance(page, PublicPage) or page.kind not in _LEGACY_PLAIN_KINDS:
        raise PublicReadError("UNAVAILABLE")
    try:
        try:
            current = (
                Page.objects.select_related("content", "parent")
                .annotate(**_settings_annotations())
                .get(pk=page.page_id)
            )
        except (Page.DoesNotExist, PageContent.DoesNotExist):
            raise PublicReadError("UNAVAILABLE") from None
        if (
            current.public_settings_count != 1
            or type(current.public_structure_generation) is not int
            or current.public_structure_generation < 1
            or current.kind != page.kind
        ):
            raise PublicReadError("UNAVAILABLE")
        if not current.is_published:
            return PublicBlank()
        is_news_article = current.kind == PageKind.LEGACY_NEWS_ARTICLE
        if not is_news_article and current.parent_id is not None:
            raise PublicReadError("UNAVAILABLE")

        content = current.content
        if canonical_payload_hash(content.current_payload) != content.current_hash:
            raise PublicReadError("UNAVAILABLE")
        content_snapshot = (content.generation, content.current_hash)
        media = validate_payload(content.current_payload, current.kind)
        if any(media.values()):
            raise PublicReadError("UNAVAILABLE")

        routes = list(
            Route.objects.select_related("page")
            .filter(page_id=current.id)
            .order_by("id")
        )
        primary = _primary_route(routes)
        if primary.target != page.primary_target:
            raise PublicReadError("UNAVAILABLE")
        requested = [
            route
            for route in routes
            if route.target == page.requested_target and route.mode == page.requested_mode
        ]
        if len(requested) != 1:
            raise PublicReadError("UNAVAILABLE")
        _validate_route(requested[0])

        navigation = project_public_navigation()
        found_path = (
            _typed_navigation_path(current, navigation)
            if is_news_article else _navigation_path(navigation, current.id)
        )
        if found_path is None or (not is_news_article and len(found_path) != 1):
            raise PublicReadError("UNAVAILABLE")
        item = found_path[-1]
        if item.primary_target != primary.target or (
            item.children and current.kind != PageKind.LEGACY_NEWS_CATALOG
        ):
            raise PublicReadError("UNAVAILABLE")
        if is_news_article:
            parent_routes = list(Route.objects.select_related("page")
                                 .filter(page_id=current.parent_id).order_by("id"))
            parent_primary = _primary_route(parent_routes)
            if parent_primary.target != "/news/" or (
                current.parent.is_published
                and found_path[0].primary_target != parent_primary.target
            ):
                raise PublicReadError("UNAVAILABLE")

        if current.kind == PageKind.LEGACY_NEWS_CATALOG:
            children = list(Page.objects.filter(parent=current).order_by("position", "id")[:4])
            if (
                len(children) != 3
                or any(
                    child.kind != PageKind.LEGACY_NEWS_ARTICLE
                    or not child.is_published
                    for child in children
                )
                or tuple(child.id for child in children)
                != tuple(child.page_id for child in found_path[0].children)
                or any(child.children for child in found_path[0].children)
            ):
                raise PublicReadError("UNAVAILABLE")
        elif not is_news_article and Page.objects.filter(parent=current).exists():
            raise PublicReadError("UNAVAILABLE")

        if (
            PageContent.objects.filter(pk=content.pk).values_list(
                "generation", "current_hash"
            ).get()
            != content_snapshot
            or _exact_generation() != current.public_structure_generation
        ):
            raise PublicReadError("UNAVAILABLE")

        fields = content.current_payload["fields"]
        seo_fields = fields["seo"]
        seo = PublicSeo(
            title=seo_fields["title"],
            description=seo_fields["description"],
            allow_index=seo_fields["allow_index"],
        )
        common = {
            "page_id": current.id,
            "primary_target": primary.target,
            "h1": fields["heading"]["h1"],
            "seo": seo,
            "breadcrumbs": tuple(
                PublicServiceLink(ancestor.name, ancestor.primary_target)
                for ancestor in found_path
            ),
        }
        if current.kind == PageKind.LEGACY_PARTNER_LINKS:
            return PublicPartnerLinksDocument(
                **common,
                links=tuple(
                    PublicExternalLink(link["label"], link["https_url"])
                    for link in fields["links"]
                ),
            )
        if current.kind == PageKind.LEGACY_EMPTY_MAIN:
            return PublicEmptyDocument(**common)
        return PublicLegacyTextDocument(
            **common,
            kind=current.kind,
            intro=fields["intro"],
            body=fields.get("body", ""),
        )
    except PublicReadError:
        raise
    except (
        ContentValidationError,
        DatabaseError,
        KeyError,
        PageContent.DoesNotExist,
        TypeError,
        ValueError,
        ValidationError,
    ):
        raise PublicReadError("UNAVAILABLE") from None


def project_actions(page: PublicPage) -> PublicBlank | PublicActionsDocument:
    if not isinstance(page, PublicPage) or page.kind != PageKind.ACTIONS:
        raise PublicReadError("UNAVAILABLE")
    try:
        try:
            current = (
                Page.objects.select_related("content")
                .annotate(**_settings_annotations())
                .get(pk=page.page_id)
            )
        except (Page.DoesNotExist, PageContent.DoesNotExist):
            raise PublicReadError("UNAVAILABLE") from None
        if (
            current.public_settings_count != 1
            or type(current.public_structure_generation) is not int
            or current.public_structure_generation < 1
            or current.kind != PageKind.ACTIONS
        ):
            raise PublicReadError("UNAVAILABLE")
        if not current.is_published:
            return PublicBlank()
        if current.parent_id is not None:
            raise PublicReadError("UNAVAILABLE")

        content = current.content
        if canonical_payload_hash(content.current_payload) != content.current_hash:
            raise PublicReadError("UNAVAILABLE")
        content_snapshot = (content.generation, content.current_hash)
        media = validate_payload(content.current_payload, current.kind)
        projected_media = project_public_page_media(
            page_id=current.id,
            expected_media=media,
        )
        fields = content.current_payload["fields"]
        actions = fields["actions"]
        banners = projected_media.get("banner", ())
        if len(actions) != 2 or len(banners) != 2:
            raise PublicReadError("UNAVAILABLE")

        routes = list(
            Route.objects.select_related("page")
            .filter(page_id=current.id)
            .order_by("id")
        )
        primary = _primary_route(routes)
        if primary.target != "/actions" or primary.target != page.primary_target:
            raise PublicReadError("UNAVAILABLE")
        requested = [
            route
            for route in routes
            if route.target == page.requested_target and route.mode == page.requested_mode
        ]
        if len(requested) != 1:
            raise PublicReadError("UNAVAILABLE")
        _validate_route(requested[0])

        found_path = _navigation_path(project_public_navigation(), current.id)
        if (
            found_path is None
            or len(found_path) != 1
            or found_path[0].primary_target != primary.target
            or found_path[0].children
            or PageContent.objects.filter(pk=content.pk).values_list(
                "generation", "current_hash"
            ).get() != content_snapshot
            or _exact_generation() != current.public_structure_generation
        ):
            raise PublicReadError("UNAVAILABLE")
        seo_fields = fields["seo"]
        cards: list[PublicActionCard] = []
        for action, banner in zip(actions, banners, strict=True):
            match = re.search(r"скидка(?: на ремонт)? \d+%", action["title"], re.IGNORECASE)
            prefix, accent, suffix = (
                (
                    action["title"][:match.start()],
                    action["title"][match.start():match.end()],
                    action["title"][match.end():],
                )
                if match is not None
                else ("", "", action["title"])
            )
            cards.append(
                PublicActionCard(
                    title=action["title"],
                    title_prefix=prefix,
                    title_accent=accent,
                    title_suffix=suffix,
                    body=action["body"],
                    internal_url=action["internal_url"],
                    image=_public_image(banner, action["title"]),
                )
            )
        return PublicActionsDocument(
            page_id=current.id,
            primary_target=primary.target,
            h1=fields["heading"]["h1"],
            seo=PublicSeo(
                title=seo_fields["title"],
                description=seo_fields["description"],
                allow_index=seo_fields["allow_index"],
            ),
            intro=fields["intro"],
            breadcrumbs=(PublicServiceLink(current.name, primary.target),),
            cards=tuple(cards),
        )
    except PublicReadError:
        raise
    except (
        ContentValidationError,
        DatabaseError,
        KeyError,
        MediaUsageError,
        PageContent.DoesNotExist,
        TypeError,
        ValueError,
        ValidationError,
    ):
        raise PublicReadError("UNAVAILABLE") from None


def project_reviews(page: PublicPage) -> PublicBlank | PublicReviewsDocument:
    if not isinstance(page, PublicPage) or page.kind != PageKind.REVIEWS:
        raise PublicReadError("UNAVAILABLE")
    try:
        try:
            current = (
                Page.objects.select_related("content")
                .annotate(**_settings_annotations())
                .get(pk=page.page_id)
            )
        except (Page.DoesNotExist, PageContent.DoesNotExist):
            raise PublicReadError("UNAVAILABLE") from None
        if (
            current.public_settings_count != 1
            or type(current.public_structure_generation) is not int
            or current.public_structure_generation < 1
            or current.kind != PageKind.REVIEWS
        ):
            raise PublicReadError("UNAVAILABLE")
        if not current.is_published:
            return PublicBlank()
        if current.parent_id is not None:
            raise PublicReadError("UNAVAILABLE")

        content = current.content
        if canonical_payload_hash(content.current_payload) != content.current_hash:
            raise PublicReadError("UNAVAILABLE")
        content_snapshot = (content.generation, content.current_hash)
        media = validate_payload(content.current_payload, current.kind)
        projected_media = project_public_page_media(
            page_id=current.id,
            expected_media=media,
        )
        fields = content.current_payload["fields"]
        reviews = fields["reviews"]
        thumbnails = projected_media.get("thumbnail", ())
        if len(reviews) != 10 or len(thumbnails) != 10:
            raise PublicReadError("UNAVAILABLE")

        routes = list(
            Route.objects.select_related("page")
            .filter(page_id=current.id)
            .order_by("id")
        )
        primary = _primary_route(routes)
        if primary.target != "/reviews" or primary.target != page.primary_target:
            raise PublicReadError("UNAVAILABLE")
        requested = [
            route
            for route in routes
            if route.target == page.requested_target and route.mode == page.requested_mode
        ]
        if len(requested) != 1:
            raise PublicReadError("UNAVAILABLE")
        _validate_route(requested[0])

        found_path = _navigation_path(project_public_navigation(), current.id)
        if (
            found_path is None
            or len(found_path) != 1
            or found_path[0].primary_target != primary.target
            or found_path[0].children
            or PageContent.objects.filter(pk=content.pk).values_list(
                "generation", "current_hash"
            ).get() != content_snapshot
            or _exact_generation() != current.public_structure_generation
        ):
            raise PublicReadError("UNAVAILABLE")

        cards = tuple(
            PublicReviewCard(
                title=review["title"],
                https_url=review["https_url"],
                caption=review["caption"],
                image=_public_image(thumbnail, review["title"]),
            )
            for review, thumbnail in zip(reviews, thumbnails, strict=True)
        )
        seo_fields = fields["seo"]
        return PublicReviewsDocument(
            page_id=current.id,
            primary_target=primary.target,
            h1=fields["heading"]["h1"],
            seo=PublicSeo(
                title=seo_fields["title"],
                description=seo_fields["description"],
                allow_index=seo_fields["allow_index"],
            ),
            intro=fields["intro"],
            breadcrumbs=(PublicServiceLink(current.name, primary.target),),
            cards=cards,
        )
    except PublicReadError:
        raise
    except (
        ContentValidationError,
        DatabaseError,
        KeyError,
        MediaUsageError,
        PageContent.DoesNotExist,
        TypeError,
        ValueError,
        ValidationError,
    ):
        raise PublicReadError("UNAVAILABLE") from None


def project_contacts(page: PublicPage) -> PublicBlank | PublicContactsDocument:
    if not isinstance(page, PublicPage) or page.kind != PageKind.CONTACTS:
        raise PublicReadError("UNAVAILABLE")
    try:
        try:
            current = (
                Page.objects.select_related("content")
                .annotate(**_settings_annotations())
                .get(pk=page.page_id)
            )
        except (Page.DoesNotExist, PageContent.DoesNotExist):
            raise PublicReadError("UNAVAILABLE") from None
        if (
            current.public_settings_count != 1
            or type(current.public_structure_generation) is not int
            or current.public_structure_generation < 1
            or current.kind != PageKind.CONTACTS
        ):
            raise PublicReadError("UNAVAILABLE")
        if not current.is_published:
            return PublicBlank()
        if current.parent_id is not None:
            raise PublicReadError("UNAVAILABLE")

        content = current.content
        if canonical_payload_hash(content.current_payload) != content.current_hash:
            raise PublicReadError("UNAVAILABLE")
        content_snapshot = (content.generation, content.current_hash)
        media = validate_payload(content.current_payload, current.kind)
        projected_media = project_public_page_media(
            page_id=current.id,
            expected_media=media,
        )
        fields = content.current_payload["fields"]
        gallery = projected_media.get("gallery", ())
        if len(gallery) != 5:
            raise PublicReadError("UNAVAILABLE")

        routes = list(
            Route.objects.select_related("page")
            .filter(page_id=current.id)
            .order_by("id")
        )
        primary = _primary_route(routes)
        if primary.target != "/contacts" or primary.target != page.primary_target:
            raise PublicReadError("UNAVAILABLE")
        requested = [
            route
            for route in routes
            if route.target == page.requested_target and route.mode == page.requested_mode
        ]
        if len(requested) != 1:
            raise PublicReadError("UNAVAILABLE")
        _validate_route(requested[0])

        found_path = _navigation_path(project_public_navigation(), current.id)
        if (
            found_path is None
            or len(found_path) != 1
            or found_path[0].primary_target != primary.target
            or found_path[0].children
            or PageContent.objects.filter(pk=content.pk).values_list(
                "generation", "current_hash"
            ).get() != content_snapshot
            or _exact_generation() != current.public_structure_generation
        ):
            raise PublicReadError("UNAVAILABLE")

        seo_fields = fields["seo"]
        return PublicContactsDocument(
            page_id=current.id,
            primary_target=primary.target,
            h1=fields["heading"]["h1"],
            seo=PublicSeo(
                title=seo_fields["title"],
                description=seo_fields["description"],
                allow_index=seo_fields["allow_index"],
            ),
            intro=fields["intro"],
            body=fields["body"],
            breadcrumbs=(PublicServiceLink(current.name, primary.target),),
            gallery=tuple(
                _public_image(image, f"Автотехцентр «Эстакада» — фото {position:02d}")
                for position, image in enumerate(gallery, start=1)
            ),
        )
    except PublicReadError:
        raise
    except (
        ContentValidationError,
        DatabaseError,
        KeyError,
        MediaUsageError,
        PageContent.DoesNotExist,
        TypeError,
        ValueError,
        ValidationError,
    ):
        raise PublicReadError("UNAVAILABLE") from None


def project_articles(
    page: PublicPage,
) -> PublicBlank | PublicArticlesCatalogDocument | PublicArticleDocument:
    if not isinstance(page, PublicPage) or page.kind not in _ARTICLE_KINDS:
        raise PublicReadError("UNAVAILABLE")
    try:
        try:
            current = (
                Page.objects.select_related("content", "parent")
                .annotate(**_settings_annotations())
                .get(pk=page.page_id)
            )
        except (Page.DoesNotExist, PageContent.DoesNotExist):
            raise PublicReadError("UNAVAILABLE") from None
        if (
            current.public_settings_count != 1
            or type(current.public_structure_generation) is not int
            or current.public_structure_generation < 1
            or current.kind != page.kind
        ):
            raise PublicReadError("UNAVAILABLE")
        if not current.is_published:
            return PublicBlank()

        content = current.content
        if canonical_payload_hash(content.current_payload) != content.current_hash:
            raise PublicReadError("UNAVAILABLE")
        media = validate_payload(content.current_payload, current.kind)
        projected_media = project_public_page_media(
            page_id=current.id,
            expected_media=media,
        )
        if current.kind == PageKind.ARTICLES_CATALOG:
            if any(projected_media.values()):
                raise PublicReadError("UNAVAILABLE")
        elif (
            len(projected_media.get("hero", ())) > 1
            or projected_media.get("body")
            or projected_media.get("works")
        ):
            raise PublicReadError("UNAVAILABLE")

        routes = list(
            Route.objects.select_related("page")
            .filter(page_id=current.id)
            .order_by("id")
        )
        primary = _primary_route(routes)
        if primary.target != page.primary_target:
            raise PublicReadError("UNAVAILABLE")
        requested = [
            route
            for route in routes
            if route.target == page.requested_target and route.mode == page.requested_mode
        ]
        if len(requested) != 1:
            raise PublicReadError("UNAVAILABLE")
        _validate_route(requested[0])

        found_path = _typed_navigation_path(current, project_public_navigation())
        item = found_path[-1]
        if item.primary_target != primary.target:
            raise PublicReadError("UNAVAILABLE")
        if current.kind == PageKind.ARTICLES_CATALOG and any(
            child.children for child in item.children
        ):
            raise PublicReadError("UNAVAILABLE")

        fields = content.current_payload["fields"]
        seo_fields = fields["seo"]
        common = {
            "page_id": current.id,
            "primary_target": primary.target,
            "h1": fields["heading"]["h1"],
            "seo": PublicSeo(
                title=seo_fields["title"],
                description=seo_fields["description"],
                allow_index=seo_fields["allow_index"],
            ),
            "intro": fields["intro"],
            "breadcrumbs": tuple(
                PublicServiceLink(ancestor.name, ancestor.primary_target)
                for ancestor in found_path
            ),
        }
        if current.kind == PageKind.ARTICLES_CATALOG:
            child_ids = [child.page_id for child in item.children]
            child_pages = {
                child.id: child
                for child in Page.objects.select_related("content").filter(pk__in=child_ids)
            }
            if len(child_pages) != len(child_ids):
                raise PublicReadError("UNAVAILABLE")
            child_snapshot = tuple(
                (
                    child.page_id,
                    child_pages[child.page_id].content.generation,
                    child_pages[child.page_id].content.current_hash,
                )
                for child in item.children
            )
            cards: list[PublicArticleCard] = []
            for child in item.children:
                article = child_pages.get(child.page_id)
                category = _ARTICLE_CATEGORIES.get(child.primary_target, "")
                if (
                    article is None
                    or article.kind != PageKind.ARTICLE
                    or article.parent_id != current.id
                    or not article.is_published
                    or article.name != child.name
                ):
                    raise PublicReadError("UNAVAILABLE")
                article_content = article.content
                if canonical_payload_hash(article_content.current_payload) != article_content.current_hash:
                    raise PublicReadError("UNAVAILABLE")
                article_media = validate_payload(article_content.current_payload, article.kind)
                article_projection = project_public_page_media(
                    page_id=article.id,
                    expected_media=article_media,
                )
                hero_files = article_projection.get("hero", ())
                if (
                    len(hero_files) > 1
                    or article_projection.get("body")
                    or article_projection.get("works")
                ):
                    raise PublicReadError("UNAVAILABLE")
                cards.append(
                    PublicArticleCard(
                        label=child.name,
                        target=child.primary_target,
                        category=category,
                        image=_public_image(hero_files[0], child.name) if hero_files else None,
                    )
                )
            refreshed_content = {
                page_id: (generation, current_hash)
                for page_id, generation, current_hash in PageContent.objects.filter(
                    page_id__in=child_ids
                ).values_list("page_id", "generation", "current_hash")
            }
            refreshed_snapshot = tuple(
                (page_id, *refreshed_content.get(page_id, (None, None)))
                for page_id, _generation, _current_hash in child_snapshot
            )
            if (
                refreshed_snapshot != child_snapshot
                or _exact_generation() != current.public_structure_generation
            ):
                raise PublicReadError("UNAVAILABLE")
            return PublicArticlesCatalogDocument(
                **common,
                cards=tuple(cards),
            )
        if _exact_generation() != current.public_structure_generation:
            raise PublicReadError("UNAVAILABLE")
        return PublicArticleDocument(
            **common,
            body=fields["body"],
            hero=(
                _public_image(projected_media["hero"][0], fields["heading"]["h1"])
                if projected_media.get("hero") else None
            ),
        )
    except PublicReadError:
        raise
    except (
        ContentValidationError,
        DatabaseError,
        KeyError,
        MediaUsageError,
        PageContent.DoesNotExist,
        TypeError,
        ValueError,
        ValidationError,
    ):
        raise PublicReadError("UNAVAILABLE") from None


def _service_catalog_intro(intro: str, *, internal_prefix: str | None = None) -> str:
    """Omit only imported service-navigation groups, retaining other rich text."""
    group = re.compile(
        r'<h2><a href="(?P<prefix>/services/[^/"<>?#\s]+/)"><strong>[^<>]+</strong></a></h2>'
        r'\s*<ul>(?P<items>(?:\s*<li><a href="[^"<>]+"><strong>[^<>]+</strong></a></li>)+\s*)</ul>'
    )

    def omit_navigation(match: re.Match) -> str:
        prefix = match.group("prefix")
        targets = re.findall(r'href="([^"<>]+)"', match.group("items"))
        if not _target_is_valid(prefix) or any(
            not _target_is_valid(target)
            or not target.startswith(prefix)
            or target == prefix
            or urlsplit(target).path != target
            for target in targets
        ):
            return match.group(0)
        return ""

    rendered = group.sub(omit_navigation, intro)
    if internal_prefix is not None:
        line_offsets = [0, *(match.end() for match in re.finditer("\n", rendered))]

        class TopLevelLists(HTMLParser):
            def __init__(self):
                super().__init__(convert_charrefs=False)
                self.depth = 0
                self.starts: set[int] = set()

            def handle_starttag(self, tag, attrs):
                if tag == "ul" and self.depth == 0:
                    line, column = self.getpos()
                    self.starts.add(line_offsets[line - 1] + column)
                if tag != "br":
                    self.depth += 1

            def handle_endtag(self, tag):
                if tag != "br":
                    self.depth -= 1

        parser = TopLevelLists()
        parser.feed(rendered)
        parser.close()
        flat_group = re.compile(
            r'<ul>(?P<items>(?:\s*<li><a href="[^"<>]+"><strong>[^<>]+</strong></a></li>)+\s*)</ul>'
        )

        def omit_flat_navigation(match: re.Match) -> str:
            if match.start() not in parser.starts:
                return match.group(0)
            targets = re.findall(r'href="([^"<>]+)"', match.group("items"))
            if (
                not _target_is_valid(internal_prefix)
                or not internal_prefix.startswith("/services/")
                or not internal_prefix.endswith("/")
                or urlsplit(internal_prefix).path != internal_prefix
                or any(
                    not _target_is_valid(target)
                    or not target.startswith(internal_prefix)
                    or target == internal_prefix
                    or urlsplit(target).path != target
                    for target in targets
                )
            ):
                return match.group(0)
            return ""

        rendered = flat_group.sub(omit_flat_navigation, rendered)
    return rendered if rendered.strip() else ""


def _optional_service_home_snapshot() -> tuple[tuple, PageContent | None]:
    """Capture the optional canonical cover source, including no-cover states."""
    settings = tuple(
        SiteSettings.objects.filter(singleton_key=True)
        .values_list("id", "structure_generation", "settings_generation")[:2]
    )
    if (
        len(settings) != 1
        or type(settings[0][1]) is not int
        or settings[0][1] < 1
        or type(settings[0][2]) is not int
        or settings[0][2] < 1
    ):
        raise PublicReadError("UNAVAILABLE")
    route = Route.objects.select_related("page").filter(target="/").first()
    if route is None:
        return (settings, (), None, None), None
    _validate_route(route)
    current = route.page
    routes = list(Route.objects.select_related("page").filter(page_id=current.id).order_by("id"))
    primary = _primary_route(routes)
    route_facts = tuple((item.id, item.page_id, item.target, item.mode, item.outcome) for item in routes)
    content = PageContent.objects.filter(page_id=current.id).first()
    content_fact = (
        (content.pk, content.generation, content.current_hash, copy.deepcopy(content.current_payload))
        if content is not None else None
    )
    signature = (
        settings,
        route_facts,
        (current.id, current.kind, current.parent_id, current.is_published),
        content_fact,
    )
    if (
        route.mode != RouteMode.PRIMARY
        or primary.target != "/"
        or current.kind != PageKind.HOME
        or not current.is_published
    ):
        return signature, None
    if current.parent_id is not None or content is None:
        raise PublicReadError("UNAVAILABLE")
    return signature, content


def _service_catalog_home_snapshot() -> tuple[tuple, PageContent | None]:
    """The cover dependency, separate from the optional related-work section."""
    return _optional_service_home_snapshot()


def _service_related_works() -> tuple[PublicHomeWork, ...]:
    """Reuse only HOME work bindings and prove the complete optional snapshot."""
    first_home, content = _optional_service_home_snapshot()
    works: list[PublicHomeWork] = []
    if content is not None:
        if canonical_payload_hash(content.current_payload) != content.current_hash:
            raise PublicReadError("UNAVAILABLE")
        media = validate_payload(content.current_payload, PageKind.HOME)
        projected = project_public_page_media(page_id=content.page_id, expected_media=media)
        profile = content.current_payload["fields"].get("home_profile")
        if profile is None:
            if any(media.values()):
                raise PublicReadError("UNAVAILABLE")
        elif profile["works"]:
            work_profile = {"services": [], "prices": [], "works": profile["works"]}
            first_sources = _capture_home_sources(work_profile)
            sources = {fact.page_id: fact for fact in first_sources}
            # Existing API proves all current HOME usages; only selected work
            # sources are projected, without its services/prices/reviews readers.
            files = {str(file.asset_id): file for values in projected.values() for file in values}
            galleries: list[tuple[dict, PublicImage, tuple]] = []
            for item in profile["works"]:
                if not _home_visible(item, sources):
                    continue
                cover = _public_image(files[item["asset_id"]], item["alt"])
                gallery = _capture_home_work_gallery(item, sources, cover)
                galleries.append((item, cover, gallery.signature))
                works.append(PublicHomeWork(
                    label=item["label"],
                    photo_count_text=item["photo_count_text"],
                    target=item["url"],
                    image=cover,
                    photos=gallery.photos,
                ))
            for item, cover, signature in galleries:
                if _capture_home_work_gallery(item, sources, cover).signature != signature:
                    raise PublicReadError("UNAVAILABLE")
            if _capture_home_sources(work_profile) != first_sources:
                raise PublicReadError("UNAVAILABLE")
        if project_public_page_media(page_id=content.page_id, expected_media=media) != projected:
            raise PublicReadError("UNAVAILABLE")
    final_home, _ = _optional_service_home_snapshot()
    if first_home != final_home:
        raise PublicReadError("UNAVAILABLE")
    return tuple(works)


def _service_before_after(
    primary_target: str, files: tuple[PublicPageMediaFile, ...],
) -> tuple[PublicServiceBeforeAfter, ...]:
    if primary_target != "/services/kuzovnoj-remont/remont-kuzova":
        return ()
    approved = (
        ("a316c25c-7bda-54ce-8bdc-03fab360a37a",
         "Синяя боковая дверь и задняя часть кузова до и после устранения вмятин",
         "Восстановление двери и задней боковины"),
        ("ad7e0feb-0144-539d-86a7-4830ee276a2c",
         "Серебристое переднее крыло автомобиля до и после кузовного ремонта",
         "Восстановление переднего крыла"),
    )
    if tuple(str(file.asset_id) for file in files[:2]) != tuple(row[0] for row in approved):
        return ()
    return tuple(
        PublicServiceBeforeAfter(image=_public_image(file, row[1]), caption=row[2])
        for file, row in zip(files[:2], approved)
    )


def _service_catalog_covers(
    content: PageContent | None,
    sections: tuple[PublicNavigationItem, ...],
) -> dict[uuid.UUID, PublicImage]:
    if content is None:
        return {}
    if canonical_payload_hash(content.current_payload) != content.current_hash:
        raise PublicReadError("UNAVAILABLE")
    media = validate_payload(content.current_payload, PageKind.HOME)
    projected = project_public_page_media(page_id=content.page_id, expected_media=media)
    profile = content.current_payload["fields"].get("home_profile")
    if profile is None:
        if any(media.values()):
            raise PublicReadError("UNAVAILABLE")
        return {}
    files = {str(file.asset_id): file for values in projected.values() for file in values}
    covers: dict[uuid.UUID, PublicImage] = {}
    for section in sections:
        candidates = [
            item for item in profile["services"]
            if (
                item["source_page_id"] == str(section.page_id)
                if item["source_page_id"] is not None
                else item["url"] == section.primary_target
            )
        ]
        if len(candidates) > 1:
            raise PublicReadError("UNAVAILABLE")
        if candidates:
            item = candidates[0]
            covers[section.page_id] = _public_image(files[item["asset_id"]], item["alt"])
    return covers


def project_service_catalog(
    page: PublicPage,
) -> PublicBlank | PublicServiceCatalogDocument:
    if not isinstance(page, PublicPage) or page.kind not in _SERVICE_CATALOG_KINDS:
        raise PublicReadError("UNAVAILABLE")
    try:
        try:
            current = (
                Page.objects.select_related("content", "parent")
                .annotate(**_settings_annotations())
                .get(pk=page.page_id)
            )
        except (Page.DoesNotExist, PageContent.DoesNotExist):
            raise PublicReadError("UNAVAILABLE") from None
        if (
            current.public_settings_count != 1
            or type(current.public_structure_generation) is not int
            or current.public_structure_generation < 1
            or current.kind != page.kind
        ):
            raise PublicReadError("UNAVAILABLE")
        if not current.is_published:
            return PublicBlank()

        catalog_settings = tuple(
            SiteSettings.objects.filter(singleton_key=True)
            .values_list("id", "structure_generation", "settings_generation")[:2]
        )
        content = current.content
        if canonical_payload_hash(content.current_payload) != content.current_hash:
            raise PublicReadError("UNAVAILABLE")
        media = validate_payload(content.current_payload, current.kind)
        projected_media = project_public_page_media(page_id=current.id, expected_media=media)
        hero_files = projected_media.get("hero", ())
        if (
            len(hero_files) > 1
            or (current.kind == PageKind.SERVICES_MASTER_CATALOG and any(projected_media.values()))
        ):
            raise PublicReadError("UNAVAILABLE")

        routes = list(
            Route.objects.select_related("page")
            .filter(page_id=current.id)
            .order_by("id")
        )
        primary = _primary_route(routes)
        if primary.target != page.primary_target:
            raise PublicReadError("UNAVAILABLE")
        requested = [
            route
            for route in routes
            if route.target == page.requested_target and route.mode == page.requested_mode
        ]
        if len(requested) != 1:
            raise PublicReadError("UNAVAILABLE")
        _validate_route(requested[0])

        found_path = _typed_navigation_path(current, project_public_navigation())
        item = found_path[-1]
        if item.primary_target != primary.target:
            raise PublicReadError("UNAVAILABLE")

        needs_home_cover = (
            current.kind == PageKind.SERVICES_MASTER_CATALOG
            or (bool(item.children) and not hero_files)
        )
        if needs_home_cover:
            home_snapshot, home_content = _service_catalog_home_snapshot()
        home_covers = {}
        if current.kind == PageKind.SERVICES_MASTER_CATALOG:
            covers = _service_catalog_covers(home_content, item.children)
            home_covers = covers
            sections = tuple(
                PublicServiceSection(
                    label=section.name,
                    target=section.primary_target,
                    items=tuple(
                        PublicServiceLink(child.name, child.primary_target)
                        for child in section.children
                    ),
                    image=covers.get(section.page_id),
                )
                for section in item.children
            )
            breadcrumbs = (PublicServiceLink(item.name, item.primary_target),)
        else:
            cover = None
            if hero_files:
                cover = _public_image(hero_files[0], content.current_payload["fields"]["heading"]["h1"])
            elif needs_home_cover:
                home_covers = _service_catalog_covers(home_content, (item,))
                cover = home_covers.get(item.page_id)
            sections = (
                PublicServiceSection(
                    label=item.name,
                    target=item.primary_target,
                    items=tuple(
                        PublicServiceLink(child.name, child.primary_target)
                        for child in item.children
                    ),
                    image=cover,
                ),
            )
            breadcrumbs = tuple(
                PublicServiceLink(ancestor.name, ancestor.primary_target)
                for ancestor in found_path
            )

        related_works = (
            _service_related_works()
            if current.kind == PageKind.SERVICE_CATALOG else ()
        )
        if needs_home_cover:
            cover_sections = item.children if current.kind == PageKind.SERVICES_MASTER_CATALOG else (item,)
            if _service_catalog_covers(home_content, cover_sections) != home_covers:
                raise PublicReadError("UNAVAILABLE")
            final_home_snapshot, _ = _service_catalog_home_snapshot()
            if home_snapshot != final_home_snapshot:
                raise PublicReadError("UNAVAILABLE")
        if project_public_page_media(page_id=current.id, expected_media=media) != projected_media:
            raise PublicReadError("UNAVAILABLE")
        final_page = (
            Page.objects.select_related("content")
            .annotate(**_settings_annotations()).get(pk=current.id)
        )
        final_routes = tuple(
            Route.objects.filter(page_id=current.id).order_by("id")
            .values_list("id", "page_id", "target", "mode", "outcome")
        )
        if (
            final_page.kind != current.kind
            or final_page.parent_id != current.parent_id
            or final_page.is_published != current.is_published
            or final_page.content.generation != content.generation
            or final_page.content.current_hash != content.current_hash
            or canonical_payload_hash(final_page.content.current_payload) != content.current_hash
            or final_page.public_settings_count != 1
            or final_page.public_structure_generation != current.public_structure_generation
            or final_routes != tuple((route.id, route.page_id, route.target, route.mode, route.outcome) for route in routes)
            or tuple(
                SiteSettings.objects.filter(singleton_key=True)
                .values_list("id", "structure_generation", "settings_generation")[:2]
            ) != catalog_settings
            or _exact_generation() != current.public_structure_generation
        ):
            raise PublicReadError("UNAVAILABLE")
        fields = content.current_payload["fields"]
        seo_fields = fields["seo"]
        return PublicServiceCatalogDocument(
            page_id=current.id,
            primary_target=primary.target,
            h1=fields["heading"]["h1"],
            seo=PublicSeo(
                title=seo_fields["title"],
                description=seo_fields["description"],
                allow_index=seo_fields["allow_index"],
            ),
            intro=_service_catalog_intro(
                fields["intro"],
                internal_prefix=primary.target if current.kind == PageKind.SERVICE_CATALOG else None,
            ),
            is_master=current.kind == PageKind.SERVICES_MASTER_CATALOG,
            breadcrumbs=breadcrumbs,
            sections=sections,
            related_works=related_works,
        )
    except PublicReadError:
        raise
    except (
        ContentValidationError,
        DatabaseError,
        KeyError,
        MediaUsageError,
        Page.DoesNotExist,
        PageContent.DoesNotExist,
        TypeError,
        ValueError,
        ValidationError,
    ):
        raise PublicReadError("UNAVAILABLE") from None


def _navigation_path(
    navigation: tuple[PublicNavigationItem, ...],
    page_id: uuid.UUID,
) -> tuple[PublicNavigationItem, ...] | None:
    found: tuple[PublicNavigationItem, ...] | None = None

    def visit(
        items: tuple[PublicNavigationItem, ...],
        prefix: tuple[PublicNavigationItem, ...] = (),
    ) -> None:
        nonlocal found
        for item in items:
            candidate = (*prefix, item)
            if item.page_id == page_id:
                if found is not None:
                    raise PublicReadError("UNAVAILABLE")
                found = candidate
            visit(item.children, candidate)

    visit(navigation)
    return found


def _service_amount(amount: str, from_amount: bool) -> str:
    whole, dot, fraction = amount.partition(".")
    grouped = " ".join(
        reversed(
            [
                whole[max(0, len(whole) - offset - 3):len(whole) - offset]
                for offset in range(0, len(whole), 3)
            ]
        )
    )
    return ("от " if from_amount else "") + grouped + (dot + fraction if dot else "") + " ₽"


def _typed_physical_chain(current: Page) -> tuple[Page, ...]:
    """Validate the bounded physical ancestry independently of visibility."""
    parents = {
        PageKind.ARTICLES_CATALOG: {None},
        PageKind.ARTICLE: {PageKind.ARTICLES_CATALOG},
        PageKind.GALLERY_CATALOG: {None},
        PageKind.GALLERY_ALBUM: {PageKind.GALLERY_CATALOG},
        PageKind.LEGACY_NEWS_CATALOG: {None},
        PageKind.LEGACY_NEWS_ARTICLE: {PageKind.LEGACY_NEWS_CATALOG},
        PageKind.SERVICES_MASTER_CATALOG: {None},
        PageKind.SERVICE_CATALOG: {PageKind.SERVICES_MASTER_CATALOG},
        PageKind.SERVICE_SECTION_OVERVIEW: {PageKind.SERVICES_MASTER_CATALOG},
        PageKind.SERVICE_DETAIL: {
            PageKind.SERVICES_MASTER_CATALOG, PageKind.SERVICE_CATALOG,
            PageKind.SERVICE_SECTION_OVERVIEW,
        },
    }
    physical: list[Page] = []
    seen: set[uuid.UUID] = set()
    node: Page | None = current
    while node is not None:
        if node.id in seen or len(physical) >= _PAGE_CAP or node.kind not in parents:
            raise PublicReadError("UNAVAILABLE")
        seen.add(node.id)
        try:
            parent = node.parent
        except Page.DoesNotExist:
            raise PublicReadError("UNAVAILABLE") from None
        if (parent.kind if parent is not None else None) not in parents[node.kind]:
            raise PublicReadError("UNAVAILABLE")
        physical.append(node)
        node = parent
    return tuple(reversed(physical))


def _typed_navigation_path(
    current: Page,
    navigation: tuple[PublicNavigationItem, ...],
) -> tuple[PublicNavigationItem, ...]:
    """Match transparent hidden ancestry to the coherent public navigation."""
    physical = _typed_physical_chain(current)
    visible = tuple((node.id, node.name) for node in physical if node.is_published)
    found = _navigation_path(navigation, current.id)
    if found is None or tuple((item.page_id, item.name) for item in found) != visible:
        raise PublicReadError("UNAVAILABLE")
    return found


def project_service_content(
    page: PublicPage,
) -> PublicBlank | PublicServiceContentDocument:
    if not isinstance(page, PublicPage) or page.kind not in _SERVICE_CONTENT_KINDS:
        raise PublicReadError("UNAVAILABLE")
    try:
        try:
            current = (
                Page.objects.select_related("content", "parent")
                .annotate(**_settings_annotations())
                .get(pk=page.page_id)
            )
        except (Page.DoesNotExist, PageContent.DoesNotExist):
            raise PublicReadError("UNAVAILABLE") from None
        if (
            current.public_settings_count != 1
            or type(current.public_structure_generation) is not int
            or current.public_structure_generation < 1
            or current.kind != page.kind
        ):
            raise PublicReadError("UNAVAILABLE")
        if not current.is_published:
            return PublicBlank()

        content = current.content
        if canonical_payload_hash(content.current_payload) != content.current_hash:
            raise PublicReadError("UNAVAILABLE")
        media = validate_payload(content.current_payload, current.kind)
        service_settings = tuple(
            SiteSettings.objects.filter(singleton_key=True)
            .values_list("id", "structure_generation", "settings_generation")[:2]
        )
        projected_media = project_public_page_media(page_id=current.id, expected_media=media)
        hero_files = projected_media["hero"]
        if len(hero_files) > 1:
            raise PublicReadError("UNAVAILABLE")

        routes = list(
            Route.objects.select_related("page")
            .filter(page_id=current.id)
            .order_by("id")
        )
        primary = _primary_route(routes)
        if primary.target != page.primary_target:
            raise PublicReadError("UNAVAILABLE")
        requested = [
            route
            for route in routes
            if route.target == page.requested_target and route.mode == page.requested_mode
        ]
        if len(requested) != 1:
            raise PublicReadError("UNAVAILABLE")
        _validate_route(requested[0])

        found_path = _typed_navigation_path(current, project_public_navigation())
        if found_path[-1].primary_target != primary.target:
            raise PublicReadError("UNAVAILABLE")

        fields = content.current_payload["fields"]
        price_columns: tuple[str, ...] = ()
        price_rows: tuple[PublicServicePriceRow, ...] = ()
        if current.kind == PageKind.SERVICE_DETAIL:
            raw_price = fields["price_rows"]
            columns = raw_price["columns"]
            price_columns = tuple(column["label"] for column in columns)
            column_ids = tuple(column["id"] for column in columns)
            built_rows: list[PublicServicePriceRow] = []
            for row in raw_price["rows"]:
                cells = {cell["column_id"]: cell for cell in row["cells"]}
                values: list[str] = []
                for column_id in column_ids:
                    cell = cells.get(column_id)
                    if cell is None:
                        values.append("")
                    elif cell["kind"] == "text":
                        values.append(cell["text"])
                    else:
                        values.append(_service_amount(cell["amount"], cell["from"]))
                built_rows.append(PublicServicePriceRow(row["label"], tuple(values)))
            price_rows = tuple(built_rows)

        related_works = _service_related_works() if not projected_media["works"] else ()
        if project_public_page_media(page_id=current.id, expected_media=media) != projected_media:
            raise PublicReadError("UNAVAILABLE")
        final_page = (
            Page.objects.select_related("content")
            .annotate(**_settings_annotations()).get(pk=current.id)
        )
        final_routes = tuple(
            Route.objects.filter(page_id=current.id).order_by("id")
            .values_list("id", "page_id", "target", "mode", "outcome")
        )
        if (
            final_page.kind != current.kind
            or final_page.name != current.name
            or final_page.parent_id != current.parent_id
            or final_page.is_published != current.is_published
            or final_page.content.generation != content.generation
            or final_page.content.current_hash != content.current_hash
            or canonical_payload_hash(final_page.content.current_payload) != content.current_hash
            or final_page.public_settings_count != 1
            or final_page.public_structure_generation != current.public_structure_generation
            or final_routes != tuple((route.id, route.page_id, route.target, route.mode, route.outcome) for route in routes)
            or tuple(
                SiteSettings.objects.filter(singleton_key=True)
                .values_list("id", "structure_generation", "settings_generation")[:2]
            ) != service_settings
        ):
            raise PublicReadError("UNAVAILABLE")
        if _exact_generation() != current.public_structure_generation:
            raise PublicReadError("UNAVAILABLE")
        seo_fields = fields["seo"]
        h1 = fields["heading"]["h1"]
        hero = _public_image(hero_files[0], h1) if hero_files else None
        if current.kind == PageKind.SERVICE_SECTION_OVERVIEW or len(found_path) > 1:
            category = found_path[-1] if current.kind == PageKind.SERVICE_SECTION_OVERVIEW else found_path[-2]
            category_navigation = PublicServiceSection(
                label=category.name,
                target=category.primary_target,
                items=tuple(
                    PublicServiceLink(child.name, child.primary_target)
                    for child in category.children
                ),
                image=hero,
            )
        else:
            # Hidden ancestors are transparent. Never expose their targets or
            # borrow unrelated public roots when no visible category remains.
            category_navigation = PublicServiceSection(
                label="Услуги",
                target="",
                items=(PublicServiceLink(found_path[-1].name, primary.target),),
                image=hero,
            )
        return PublicServiceContentDocument(
            page_id=current.id,
            primary_target=primary.target,
            h1=h1,
            seo=PublicSeo(
                title=seo_fields["title"],
                description=seo_fields["description"],
                allow_index=seo_fields["allow_index"],
            ),
            intro=fields["intro"],
            body=fields["body"],
            breadcrumbs=tuple(
                PublicServiceLink(ancestor.name, ancestor.primary_target)
                for ancestor in found_path
            ),
            children=(
                tuple(
                    PublicServiceLink(child.name, child.primary_target)
                    for child in found_path[-1].children
                )
                if current.kind == PageKind.SERVICE_SECTION_OVERVIEW
                else ()
            ),
            hero=hero,
            body_images=tuple(
                _public_image(file, h1) for file in projected_media.get("body", ())
            ),
            works=tuple(
                _public_image(file, f"Пример работы: {h1}")
                for file in projected_media["works"]
            ),
            price_columns=price_columns,
            price_rows=price_rows,
            related_works=related_works,
            before_after=_service_before_after(primary.target, projected_media.get("body", ())),
            category_navigation=category_navigation,
        )
    except PublicReadError:
        raise
    except (
        ContentValidationError,
        DatabaseError,
        KeyError,
        MediaUsageError,
        Page.DoesNotExist,
        PageContent.DoesNotExist,
        TypeError,
        ValueError,
        ValidationError,
    ):
        raise PublicReadError("UNAVAILABLE") from None


def _gallery_page_content(page: Page) -> tuple[PageContent, dict]:
    try:
        content = page.content
    except PageContent.DoesNotExist:
        raise PublicReadError("UNAVAILABLE") from None
    if canonical_payload_hash(content.current_payload) != content.current_hash:
        raise PublicReadError("UNAVAILABLE")
    media = validate_payload(content.current_payload, page.kind)
    if media:
        raise PublicReadError("UNAVAILABLE")
    return content, content.current_payload["fields"]


def _gallery_page_routes(page: Page, requested: PublicPage) -> Route:
    routes = list(
        Route.objects.select_related("page")
        .filter(page_id=page.id)
        .order_by("id")
    )
    primary = _primary_route(routes)
    if primary.target != requested.primary_target:
        raise PublicReadError("UNAVAILABLE")
    matches = [
        route
        for route in routes
        if route.target == requested.requested_target
        and route.mode == requested.requested_mode
    ]
    if len(matches) != 1:
        raise PublicReadError("UNAVAILABLE")
    _validate_route(matches[0])
    return primary


def _gallery_seo(fields: dict) -> PublicSeo:
    seo = fields["seo"]
    return PublicSeo(
        title=seo["title"],
        description=seo["description"],
        allow_index=seo["allow_index"],
    )


def project_gallery(
    page: PublicPage,
) -> PublicBlank | PublicGalleryCatalogDocument | PublicGalleryAlbumDocument:
    if not isinstance(page, PublicPage) or page.kind not in {
        PageKind.GALLERY_CATALOG,
        PageKind.GALLERY_ALBUM,
    }:
        raise PublicReadError("UNAVAILABLE")
    try:
        initial_generation = _exact_generation()
        try:
            current = Page.objects.select_related("content", "parent").get(pk=page.page_id)
        except (Page.DoesNotExist, PageContent.DoesNotExist):
            raise PublicReadError("UNAVAILABLE") from None
        if current.kind != page.kind:
            raise PublicReadError("UNAVAILABLE")
        if not current.is_published:
            return PublicBlank()
        _content, fields = _gallery_page_content(current)
        primary = _gallery_page_routes(current, page)

        if current.kind == PageKind.GALLERY_CATALOG:
            if current.parent_id is not None:
                raise PublicReadError("UNAVAILABLE")
            page2_target = f"{primary.target}?page=2"
            if page.requested_target == primary.target:
                is_second_page = False
            elif page.requested_target == page2_target:
                is_second_page = True
            else:
                raise PublicReadError("UNAVAILABLE")

            children = list(
                Page.objects.select_related("content")
                .filter(parent_id=current.id)
                .order_by("id")[:65]
            )
            if len(children) > 64 or any(
                child.kind != PageKind.GALLERY_ALBUM for child in children
            ):
                raise PublicReadError("UNAVAILABLE")
            visible = [child for child in children if child.is_published]
            albums = list(
                GalleryAlbum.objects.select_related("page", "page__content")
                .filter(page_id__in=[child.id for child in visible])
                .order_by("position", "id")[:65]
            )
            if len(albums) != len(visible) or len(albums) > 64:
                raise PublicReadError("UNAVAILABLE")
            if {album.page_id for album in albums} != {child.id for child in visible}:
                raise PublicReadError("UNAVAILABLE")
            selected = albums[10:] if is_second_page else albums
            if is_second_page and len(albums) <= 10:
                raise PublicReadError("UNAVAILABLE")

            facts: list[tuple[GalleryAlbum, Route, tuple[GalleryPhoto, ...]]] = []
            for album in selected:
                if type(album.generation) is not int or album.generation < 1:
                    raise PublicReadError("UNAVAILABLE")
                _gallery_page_content(album.page)
                routes = list(
                    Route.objects.select_related("page")
                    .filter(page_id=album.page_id)
                    .order_by("id")
                )
                album_primary = _primary_route(routes)
                photos = tuple(
                    GalleryPhoto.objects.filter(album_id=album.id)
                    .order_by("position", "id")[:65]
                )
                if not 1 <= len(photos) <= 64:
                    raise PublicReadError("UNAVAILABLE")
                for photo in photos:
                    photo.clean()
                facts.append((album, album_primary, photos))

            projected_facts = tuple(
                (
                    album,
                    album_primary,
                    photos,
                    project_public_gallery_files([photo.asset_id for photo in photos]),
                )
                for album, album_primary, photos in facts
            )
            cards = tuple(
                PublicGalleryCard(
                    label=album.page.name,
                    target=album_primary.target,
                    photo_count=len(photos),
                    cover=_public_image(files[photos[0].asset_id], photos[0].alt),
                    photos=tuple(
                        _public_image(files[photo.asset_id], photo.alt)
                        for photo in photos
                    ),
                )
                for album, album_primary, photos, files in projected_facts
            )
            if _exact_generation() != initial_generation:
                raise PublicReadError("UNAVAILABLE")
            return PublicGalleryCatalogDocument(
                page_id=current.id,
                primary_target=primary.target,
                h1=fields["heading"]["h1"],
                seo=_gallery_seo(fields),
                intro=fields["intro"],
                breadcrumbs=(PublicServiceLink(current.name, primary.target),),
                cards=cards,
                is_second_page=is_second_page,
            )

        found_path = _typed_navigation_path(current, project_public_navigation())
        if found_path[-1].primary_target != primary.target:
            raise PublicReadError("UNAVAILABLE")
        try:
            album = GalleryAlbum.objects.get(page_id=current.id)
        except GalleryAlbum.DoesNotExist:
            raise PublicReadError("UNAVAILABLE") from None
        photos = list(
            GalleryPhoto.objects.filter(album_id=album.id)
            .order_by("position", "id")[:65]
        )
        if not 1 <= len(photos) <= 64:
            raise PublicReadError("UNAVAILABLE")
        for photo in photos:
            photo.clean()
        files = project_public_gallery_files([photo.asset_id for photo in photos])
        parent_routes = list(
            Route.objects.select_related("page")
            .filter(page_id=current.parent_id)
            .order_by("id")
        )
        parent_primary = _primary_route(parent_routes)
        if current.parent.is_published and found_path[0].primary_target != parent_primary.target:
            raise PublicReadError("UNAVAILABLE")
        if _exact_generation() != initial_generation:
            raise PublicReadError("UNAVAILABLE")
        return PublicGalleryAlbumDocument(
            page_id=current.id,
            primary_target=primary.target,
            h1=fields["heading"]["h1"],
            seo=_gallery_seo(fields),
            intro=fields["intro"],
            breadcrumbs=tuple(
                PublicServiceLink(ancestor.name, ancestor.primary_target)
                for ancestor in found_path
            ),
            photos=tuple(
                _public_image(files[photo.asset_id], photo.alt)
                for photo in photos
            ),
        )
    except PublicReadError:
        raise
    except (
        ContentValidationError,
        DatabaseError,
        KeyError,
        MediaUsageError,
        PageContent.DoesNotExist,
        TypeError,
        ValueError,
        ValidationError,
    ):
        raise PublicReadError("UNAVAILABLE") from None


def resolve_public_target(target: str) -> PublicBlank | PublicPage | PublicRedirect:
    if not _target_is_valid(target):
        raise PublicReadError("NOT_FOUND")
    try:
        try:
            requested = (
                Route.objects.select_related("page")
                .annotate(**_settings_annotations())
                .get(target=target)
            )
        except Route.DoesNotExist:
            raise PublicReadError("NOT_FOUND") from None
        if (
            requested.public_settings_count != 1
            or type(requested.public_structure_generation) is not int
            or requested.public_structure_generation < 1
        ):
            raise PublicReadError("UNAVAILABLE")
        _validate_route(requested)
        if requested.mode in {RouteMode.PRIMARY, RouteMode.ALIAS} and not requested.page.is_published:
            return PublicBlank()

        routes = list(
            Route.objects.select_related("page")
            .filter(page_id=requested.page_id)
            .order_by("id")
        )
        primary = _primary_route(routes)
        final_generation = _exact_generation()
        if final_generation != requested.public_structure_generation:
            raise PublicReadError("UNAVAILABLE")
        if requested.mode == RouteMode.REDIRECT:
            if primary.target == requested.target:
                raise PublicReadError("UNAVAILABLE")
            status = (
                302
                if requested.page.kind == PageKind.GALLERY_CATALOG
                and requested.target == f"{primary.target}?page=1"
                else 301
            )
            return PublicRedirect(primary.target, status)
        if requested.mode not in {RouteMode.PRIMARY, RouteMode.ALIAS}:
            raise PublicReadError("UNAVAILABLE")
        return PublicPage(
            page_id=requested.page_id,
            kind=requested.page.kind,
            requested_target=requested.target,
            primary_target=primary.target,
            requested_mode=requested.mode,
        )
    except PublicReadError:
        raise
    except (DatabaseError, TypeError, ValueError, ValidationError):
        raise PublicReadError("UNAVAILABLE") from None


def project_public_document(page: PublicPage):
    """Project a public candidate without HTTP, rendering or filesystem access."""
    if not isinstance(page, PublicPage):
        raise PublicReadError("UNAVAILABLE")
    if page.kind == PageKind.HOME:
        return project_home(page)
    if page.kind == PageKind.ACTIONS:
        return project_actions(page)
    if page.kind == PageKind.REVIEWS:
        return project_reviews(page)
    if page.kind == PageKind.CONTACTS:
        return project_contacts(page)
    if page.kind in _SERVICE_CATALOG_KINDS:
        return project_service_catalog(page)
    if page.kind in _SERVICE_CONTENT_KINDS:
        return project_service_content(page)
    if page.kind in {PageKind.GALLERY_CATALOG, PageKind.GALLERY_ALBUM}:
        return project_gallery(page)
    if page.kind in _ARTICLE_KINDS:
        return project_articles(page)
    if page.kind in _LEGACY_PLAIN_KINDS:
        return project_legacy_plain(page)
    raise PublicReadError("UNAVAILABLE")


def project_public_navigation() -> tuple[PublicNavigationItem, ...]:
    try:
        initial_generation = _exact_generation()
        pages = list(Page.objects.order_by("id")[: _PAGE_CAP + 1])
        if len(pages) > _PAGE_CAP:
            raise PublicReadError("UNAVAILABLE")
        page_by_id = {page.id: page for page in pages}
        if len(page_by_id) != len(pages):
            raise PublicReadError("UNAVAILABLE")
        routes = list(
            Route.objects.select_related("page")
            .filter(page_id__in=page_by_id, mode=RouteMode.PRIMARY)
            .order_by("page_id", "id")
        )
        final_generation = _exact_generation()
        if initial_generation != final_generation:
            raise PublicReadError("UNAVAILABLE")

        primary_by_page: dict[uuid.UUID, Route] = {}
        for route in routes:
            if route.page_id in primary_by_page:
                raise PublicReadError("UNAVAILABLE")
            _validate_route(route)
            primary_by_page[route.page_id] = route
        for page in pages:
            if page.parent_id is not None and page.parent_id not in page_by_id:
                raise PublicReadError("UNAVAILABLE")
            if page.kind not in PageKind.values:
                raise PublicReadError("UNAVAILABLE")
            if page.is_published and page.id not in primary_by_page:
                raise PublicReadError("UNAVAILABLE")

        done: set[uuid.UUID] = set()
        for page in pages:
            if page.id in done:
                continue
            path: list[uuid.UUID] = []
            seen: set[uuid.UUID] = set()
            current: Page | None = page
            while current is not None and current.id not in done:
                if current.id in seen:
                    raise PublicReadError("UNAVAILABLE")
                seen.add(current.id)
                path.append(current.id)
                current = (
                    page_by_id[current.parent_id]
                    if current.parent_id is not None
                    else None
                )
            done.update(path)

        children: dict[uuid.UUID | None, list[Page]] = {}
        for page in pages:
            if not page.is_published:
                continue
            ancestor_id = page.parent_id
            while ancestor_id is not None and not page_by_id[ancestor_id].is_published:
                ancestor_id = page_by_id[ancestor_id].parent_id
            children.setdefault(ancestor_id, []).append(page)
        for siblings in children.values():
            siblings.sort(key=lambda page: (page.position, str(page.id)))

        def materialize(parent_id: uuid.UUID | None) -> tuple[PublicNavigationItem, ...]:
            return tuple(
                PublicNavigationItem(
                    page_id=page.id,
                    name=page.name,
                    primary_target=primary_by_page[page.id].target,
                    children=materialize(page.id),
                )
                for page in children.get(parent_id, ())
            )

        return materialize(None)
    except PublicReadError:
        raise
    except (DatabaseError, KeyError, TypeError, ValueError, ValidationError):
        raise PublicReadError("UNAVAILABLE") from None
