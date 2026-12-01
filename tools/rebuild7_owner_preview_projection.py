from __future__ import annotations

import hashlib
import copy
import json
import os
import stat
import sys
import uuid
from pathlib import Path, PurePosixPath


PROJECT = Path("/source-authority")
LOGO_PROJECT = Path("/app")
RESTORED_MEDIA = Path("/restore-media")
BASELINE = Path("/projection-authority/baseline.json")
BASE_INVENTORY = Path("/base-authority/media-inventory.json")
USAGE_NAMESPACE = uuid.UUID("df7dbf40-c9f7-5e92-bb52-03bdb835bf93")
EXPECTED_BASE_FILES = 265
EXPECTED_BASE_BYTES = 48_667_032
EXPECTED_ADDED_FILES = 61
EXPECTED_ADDED_BYTES = 10_862_163
SERVICE_ADDED_FILES = 60
LOGO_ASSET_ID = "c0528367-ced4-51af-8fa2-7c6681091ee0"
LOGO_FILE_ID = "fbe3e3a4-c89e-5ead-8a9b-ea46805148bc"
HOME_PAGE_ID = "e80c3de1-feea-4847-b550-325a825ffc0e"
HOME_TEXT_BASELINE = "home-text.json"
FAILURE_STAGES = frozenset({
    "UNAVAILABLE",
    "SERVICE_AUTHORITY",
    "DB_CONTENT_LOAD",
    "DB_SITE_LOGO",
    "DB_IDENTITY_PRESTATE",
    "DB_CONTENT_PRESTATE",
    "DB_PAYLOAD_BIND",
    "DB_BASELINE_WRITE",
    "DB_ASSET_CREATE",
    "DB_MAP019_RELOCATE",
    "DB_USAGE_BIND",
    "DB_POSTSTATE_REFRESH",
    "DB_BASELINE_READ",
    "DB_POSTSTATE_VERIFY",
    "PROBE_SNAPSHOT_BEFORE",
    "PROBE_APPLY",
    "PROBE_ROLLBACK_COMPARE",
    "HOME_TEXT",
})
FAILURE_STAGE = "UNAVAILABLE"
DIAGNOSTIC_CODE = "R7_OWNER_PROJECTION_DIAGNOSTIC_UNAVAILABLE"


def stage_code(value: str) -> str:
    if value not in FAILURE_STAGES:
        return DIAGNOSTIC_CODE
    if value == "UNAVAILABLE":
        return "R7_OWNER_PROJECTION_UNAVAILABLE"
    return f"R7_OWNER_PROJECTION_{value}_UNAVAILABLE"


FAILURE_CODES = frozenset(stage_code(value) for value in FAILURE_STAGES)


def fail() -> None:
    raise RuntimeError(stage_code(FAILURE_STAGE))


def set_stage(value: str) -> None:
    global FAILURE_STAGE
    if value not in FAILURE_STAGES:
        raise RuntimeError(DIAGNOSTIC_CODE)
    FAILURE_STAGE = value


def normalized_failure(exc: BaseException) -> str:
    code = str(exc)
    if code in FAILURE_CODES or code == DIAGNOSTIC_CODE:
        return code
    return stage_code(FAILURE_STAGE)


def storage_key(row: dict[str, object]) -> str:
    asset_id = uuid.UUID(str(row["asset_id"]))
    if row == logo_row():
        return f"img/{asset_id}/main.svg"
    source = PurePosixPath(str(row["source_path"]))
    if source.is_absolute() or ".." in source.parts or source.suffix != ".webp":
        fail()
    return f"img/{asset_id}/main.webp"


def logo_row() -> dict[str, object]:
    """One approved source asset; never an arbitrary upload or static URL bypass."""
    return {
        "asset_id": LOGO_ASSET_ID,
        "file_id": LOGO_FILE_ID,
        "source_path": "modules/pages/static/pages/estakada-logo-clean.svg",
        "byte_size": 12313,
        "sha256": "c486d09a70cb484dd42aabf9675c3d3bd160a57cd5ac41766c9e04aec580a153",
    }


def normalized(value: object) -> object:
    if isinstance(value, dict):
        return {str(key): normalized(item) for key, item in sorted(value.items())}
    if isinstance(value, (list, tuple)):
        return [normalized(item) for item in value]
    if value is None or type(value) in {str, int, bool}:
        return value
    return str(value)


def settings_unchanged_digest(settings: object) -> str:
    values = {
        field.attname: getattr(settings, field.attname)
        for field in settings._meta.concrete_fields
        if field.attname not in {"logo_asset_id", "settings_generation"}
    }
    return hashlib.sha256(canonical(normalized(values))).hexdigest()


def validate_logo_baseline(value: object) -> None:
    if type(value) is not dict or set(value) != {
        "settings_id", "old_logo_id", "old_generation", "settings_unchanged_sha256",
        "old_logo_metadata_sha256", "new_asset_id", "new_file_id", "new_sha256", "new_bytes",
    }:
        fail()
    row = logo_row()
    if (
        value["new_asset_id"] != row["asset_id"]
        or value["new_file_id"] != row["file_id"]
        or value["new_sha256"] != row["sha256"]
        or type(value["new_bytes"]) is not int or value["new_bytes"] != row["byte_size"]
        or type(value["old_generation"]) is not int
        or not 1 <= value["old_generation"] < 9223372036854775807
    ):
        fail()
    for key in ("settings_id", "old_logo_id"):
        try:
            valid_uuid = type(value[key]) is str and str(uuid.UUID(value[key])) == value[key]
        except (ValueError, AttributeError):
            valid_uuid = False
        if not valid_uuid:
            fail()
    if value["old_logo_id"] == row["asset_id"]:
        fail()
    for key in ("settings_unchanged_sha256", "old_logo_metadata_sha256"):
        if type(value[key]) is not str or len(value[key]) != 64 or any(char not in "0123456789abcdef" for char in value[key]):
            fail()


def old_logo_metadata_digest(settings_id: uuid.UUID, asset_id: uuid.UUID) -> str:
    from modules.media.models import Asset, AssetFile, AssetUsage, UsageScope

    value = {
        "assets": list(Asset.objects.filter(pk=asset_id).order_by("id").values()),
        "files": list(AssetFile.objects.filter(asset_id=asset_id).order_by("id").values()),
        "foreign_usages": list(AssetUsage.objects.filter(asset_id=asset_id)
                               .exclude(scope=UsageScope.SITE_SETTINGS, target_uuid=settings_id)
                               .order_by("id").values()),
    }
    return hashlib.sha256(canonical(normalized(value))).hexdigest()


def site_logo_projection(settings: object, baseline: dict[str, object], *, apply: bool) -> None:
    from modules.media.api import project_public_site_logo, replace_site_logo_usage
    from modules.media.models import Asset, AssetFile, AssetPurpose, AssetState, FileKind, MediaType

    set_stage("DB_SITE_LOGO")
    validate_logo_baseline(baseline)
    row = logo_row()
    if apply:
        if (
            str(settings.id) != baseline["settings_id"]
            or str(settings.logo_asset_id) != baseline["old_logo_id"]
            or settings.settings_generation != baseline["old_generation"]
            or settings_unchanged_digest(settings) != baseline["settings_unchanged_sha256"]
        ):
            fail()
        Asset.objects.create(id=uuid.UUID(LOGO_ASSET_ID), purpose=AssetPurpose.SITE_ASSET,
                             state=AssetState.READY, source_sha256=row["sha256"])
        AssetFile.objects.create(id=uuid.UUID(LOGO_FILE_ID), asset_id=uuid.UUID(LOGO_ASSET_ID),
                                 kind=FileKind.MAIN, storage_key=storage_key(row), sha256=row["sha256"],
                                 byte_size=row["byte_size"], mime_type=MediaType.SVG, width=None, height=None)
        replace_site_logo_usage(settings_id=settings.id, current_asset_id=settings.logo_asset_id,
                                new_asset_id=uuid.UUID(LOGO_ASSET_ID))
        settings.logo_asset_id = uuid.UUID(LOGO_ASSET_ID)
        settings.settings_generation += 1
        settings.save(update_fields=("logo_asset", "settings_generation"))
    settings.refresh_from_db()
    if (
        str(settings.id) != baseline["settings_id"]
        or str(settings.logo_asset_id) != LOGO_ASSET_ID
        or settings.settings_generation != baseline["old_generation"] + 1
        or settings_unchanged_digest(settings) != baseline["settings_unchanged_sha256"]
        or old_logo_metadata_digest(settings.id, uuid.UUID(baseline["old_logo_id"])) != baseline["old_logo_metadata_sha256"]
    ):
        fail()
    logo = project_public_site_logo(settings_id=settings.id, logo_asset_id=settings.logo_asset_id)
    asset = Asset.objects.get(pk=LOGO_ASSET_ID)
    files = list(AssetFile.objects.filter(asset_id=LOGO_ASSET_ID).order_by("id"))
    if (
        asset.source_sha256 != row["sha256"] or len(files) != 1 or str(files[0].id) != LOGO_FILE_ID
        or (logo.storage_key, logo.sha256, logo.byte_size, logo.mime_type, logo.width, logo.height)
        != (storage_key(row), row["sha256"], row["byte_size"], MediaType.SVG, None, None)
    ):
        fail()


def usage_id(row: dict[str, object]) -> uuid.UUID:
    slot, position = row["slot"], row["position"]
    if (
        slot not in {"hero", "body"}
        or type(position) is not int
        or (slot == "hero" and position != 0)
        or (slot == "body" and position not in {0, 1})
    ):
        fail()
    return uuid.uuid5(USAGE_NAMESPACE, f"{slot}:{row['page_id']}:{row['asset_id']}")


def canonical(value: object) -> bytes:
    try:
        return json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
    except (TypeError, ValueError):
        fail()


def value_text(value: object) -> str | None:
    if value is None:
        return None
    return str(value)


def write_baseline(value: dict[str, object]) -> None:
    if BASELINE.name != "baseline.json":
        fail()
    root_fd = open_root(BASELINE.parent)
    try:
        fd = os.open(
            BASELINE.name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=root_fd,
        )
    except OSError:
        os.close(root_fd)
        fail()
    os.close(root_fd)
    try:
        write_all(fd, canonical(value) + b"\n")
        os.fsync(fd)
    finally:
        os.close(fd)


def read_baseline() -> dict[str, object]:
    root_fd = open_root(BASELINE.parent)
    try:
        fd = open_relative_file(root_fd, BASELINE.name)
    finally:
        os.close(root_fd)
    try:
        raw = b""
        while chunk := os.read(fd, 1024 * 1024):
            raw += chunk
    except OSError:
        os.close(fd)
        fail()
    os.close(fd)
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        fail()
    if canonical(value) + b"\n" != raw:
        fail()
    if type(value) is not dict or set(value) != {
        "schema", "pages", "map019_infographic_preserved", "site_logo"
    }:
        fail()
    if (
        value["schema"] != "estakada.r7-owner-projection-baseline-v4"
        or type(value["map019_infographic_preserved"]) is not bool
    ):
        fail()
    validate_logo_baseline(value["site_logo"])
    pages = value["pages"]
    if type(pages) is not dict or len(pages) != 58:
        fail()
    for key, row in pages.items():
        if (
            type(key) is not str
            or type(row) is not dict
            or set(row) != {"kind", "untouched_sha256", "projected_current_sha256"}
            or type(row["kind"]) is not str
            or type(row["untouched_sha256"]) is not str
            or len(row["untouched_sha256"]) != 64
            or type(row["projected_current_sha256"]) is not str
            or len(row["projected_current_sha256"]) != 64
        ):
            fail()
    return value


def relative_parts(value: str) -> tuple[str, ...]:
    pure = PurePosixPath(value)
    if pure.is_absolute() or ".." in pure.parts or "\\" in value or not pure.parts:
        fail()
    return pure.parts


def open_root(path: Path) -> int:
    try:
        return os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        fail()


def open_relative_file(root_fd: int, value: str, flags: int = os.O_RDONLY) -> int:
    parts = relative_parts(value)
    parent_fd = os.dup(root_fd)
    try:
        for part in parts[:-1]:
            child_fd = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd
            )
            os.close(parent_fd)
            parent_fd = child_fd
        result = os.open(parts[-1], flags | os.O_NOFOLLOW, dir_fd=parent_fd)
    except OSError:
        os.close(parent_fd)
        fail()
    os.close(parent_fd)
    try:
        mode = os.fstat(result).st_mode
    except OSError:
        os.close(result)
        fail()
    if not stat.S_ISREG(mode):
        os.close(result)
        fail()
    return result


def checked_source(row: dict[str, object]) -> int:
    relative = PurePosixPath(str(row["source_path"]))
    is_logo = row == logo_row()
    if relative.suffix != ".webp" and not is_logo:
        fail()
    root_fd = open_root(LOGO_PROJECT if is_logo else PROJECT)
    try:
        return open_relative_file(root_fd, str(row["source_path"]))
    finally:
        os.close(root_fd)


def digest_fd(fd: int) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    try:
        os.lseek(fd, 0, os.SEEK_SET)
        while chunk := os.read(fd, 1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
        os.lseek(fd, 0, os.SEEK_SET)
    except OSError:
        fail()
    return size, digest.hexdigest()


def write_all(fd: int, value: bytes) -> None:
    view = memoryview(value)
    while view:
        try:
            written = os.write(fd, view)
        except OSError:
            fail()
        if written < 1:
            fail()
        view = view[written:]


def copy_files(rows: tuple[dict[str, object], ...]) -> None:
    restore_fd = open_root(RESTORED_MEDIA)
    try:
        img_fd = os.open("img", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=restore_fd)
    except OSError:
        os.close(restore_fd)
        fail()
    try:
        for row in rows:
            source_fd = checked_source(row)
            source_size, source_digest = digest_fd(source_fd)
            if source_size != row["byte_size"] or source_digest != row["sha256"]:
                os.close(source_fd)
                fail()
            asset_component = str(uuid.UUID(str(row["asset_id"])))
            asset_fd = None
            try:
                os.mkdir(asset_component, mode=0o755, dir_fd=img_fd)
                asset_fd = os.open(
                    asset_component,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                    dir_fd=img_fd,
                )
                destination_fd = os.open(
                    PurePosixPath(storage_key(row)).name,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                    0o644,
                    dir_fd=asset_fd,
                )
            except OSError:
                if asset_fd is not None:
                    os.close(asset_fd)
                os.close(source_fd)
                fail()
            digest = hashlib.sha256()
            size = 0
            try:
                while chunk := os.read(source_fd, 1024 * 1024):
                    write_all(destination_fd, chunk)
                    digest.update(chunk)
                    size += len(chunk)
                os.fsync(destination_fd)
            except OSError:
                fail()
            finally:
                os.close(source_fd)
                os.close(destination_fd)
                os.close(asset_fd)
            if size != row["byte_size"] or digest.hexdigest() != row["sha256"]:
                fail()
    finally:
        os.close(img_fd)
        os.close(restore_fd)


def read_base_inventory() -> tuple[dict[str, object], ...]:
    root_fd = open_root(BASE_INVENTORY.parent)
    try:
        fd = open_relative_file(root_fd, BASE_INVENTORY.name)
    finally:
        os.close(root_fd)
    try:
        raw = b""
        while chunk := os.read(fd, 1024 * 1024):
            raw += chunk
    except OSError:
        os.close(fd)
        fail()
    os.close(fd)
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        fail()
    if type(value) is not list or len(value) != EXPECTED_BASE_FILES:
        fail()
    previous = ""
    rows = []
    for row in value:
        if type(row) is not dict or set(row) != {"path", "sha256", "bytes"}:
            fail()
        path = row["path"]
        if (
            type(path) is not str
            or path <= previous
            or type(row["sha256"]) is not str
            or len(row["sha256"]) != 64
            or type(row["bytes"]) is not int
            or row["bytes"] < 1
        ):
            fail()
        relative_parts(path)
        previous = path
        rows.append(row)
    if sum(row["bytes"] for row in rows) != EXPECTED_BASE_BYTES:
        fail()
    return tuple(rows)


def walk_inventory(fd: int, prefix: str = "") -> dict[str, tuple[int, str]]:
    result: dict[str, tuple[int, str]] = {}
    try:
        names = sorted(os.listdir(fd))
    except OSError:
        fail()
    for name in names:
        if name in {"", ".", ".."} or "/" in name or "\\" in name:
            fail()
        try:
            child_fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd)
        except OSError:
            fail()
        try:
            mode = os.fstat(child_fd).st_mode
            relative = f"{prefix}/{name}" if prefix else name
            if stat.S_ISDIR(mode):
                result.update(walk_inventory(child_fd, relative))
            elif stat.S_ISREG(mode):
                result[relative] = digest_fd(child_fd)
            else:
                fail()
        finally:
            os.close(child_fd)
    return result


def verify_files(rows: tuple[dict[str, object], ...]) -> tuple[int, int, str]:
    base = read_base_inventory()
    expected = {
        row["path"]: (row["bytes"], row["sha256"])
        for row in base
    }
    for row in rows:
        key = storage_key(row)
        if key in expected:
            fail()
        expected[key] = (row["byte_size"], row["sha256"])
    if len(expected) != EXPECTED_BASE_FILES + EXPECTED_ADDED_FILES:
        fail()
    restore_fd = open_root(RESTORED_MEDIA)
    try:
        actual = walk_inventory(restore_fd)
    finally:
        os.close(restore_fd)
    if actual != expected:
            fail()
    inventory = [
        {"path": path, "bytes": expected[path][0], "sha256": expected[path][1]}
        for path in sorted(expected)
    ]
    byte_count = sum(row["bytes"] for row in inventory)
    if byte_count != EXPECTED_BASE_BYTES + EXPECTED_ADDED_BYTES:
        fail()
    return len(inventory), byte_count, hashlib.sha256(canonical(inventory)).hexdigest()


def home_text_payload(payload: dict[str, object]) -> dict[str, object]:
    """Rendering fixture only; no media, commands, publication or history changes."""
    from modules.pages.content import validate_payload

    before = validate_payload(payload, "home")
    changed = copy.deepcopy(payload)
    fields = changed["fields"]
    fields["heading"]["h1"] = "Ж" * 255
    for name in ("lead", "about", "contact_text"):
        cells = "".join(f"<td>HOME_LONG_{name}_{index:02d}</td>" for index in range(13))
        fields[name] = (
            f"<p>HOME_LONG_{name}_BEGIN</p><p>{'Б' * 4000}</p>"
            f"<table><tbody><tr>{cells}</tr></tbody></table>"
            f"<p>HOME_LONG_{name}_END</p>"
        )
    if validate_payload(changed, "home") != before:
        fail()
    return changed


def home_text_baseline(*, write: dict[str, object] | None = None) -> dict[str, object]:
    """Private, run-bound baseline; no caller-controlled paths or payload logging."""
    root_fd = open_root(BASELINE.parent)
    try:
        if write is not None:
            raw = canonical(write) + b"\n"
            if len(raw) > 5 * 1024 * 1024:
                fail()
            fd = os.open(HOME_TEXT_BASELINE, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=root_fd)
        else:
            fd = open_relative_file(root_fd, HOME_TEXT_BASELINE)
    finally:
        os.close(root_fd)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 5 * 1024 * 1024):
            fail()
        if write is not None:
            write_all(fd, raw)
            os.fsync(fd)
            return write
        raw = b""
        while chunk := os.read(fd, 65536):
            raw += chunk
            if len(raw) > 5 * 1024 * 1024:
                fail()
        value = json.loads(raw)
        if canonical(value) + b"\n" != raw or type(value) is not dict or set(value) != {
            "schema", "database", "page_id", "before", "unchanged_sha256", "fixture_sha256"
        }:
            fail()
        return value
    finally:
        os.close(fd)


def home_text_projection(*, apply: bool) -> None:
    from django.apps import apps
    from django.core.serializers.json import DjangoJSONEncoder
    from django.db import connection, transaction
    from modules.pages.content import canonical_payload_hash, validate_payload
    from modules.pages.models import Page, PageContent, Route

    set_stage("HOME_TEXT")
    if (os.environ.get("DJANGO_SETTINGS_MODULE") != "config.settings.local_restore"
            or os.environ.get("ESTAKADA_LOCAL_RESTORE") != "1"
            or os.environ.get("ESTAKADA_RESTORE_VERIFY_WRITE") != "1"):
        fail()
    database = connection.settings_dict["NAME"]
    prefix = "estakada_r7_"
    suffix = database[len(prefix):] if database.startswith(prefix) else ""
    if len(suffix) != 32 or uuid.UUID(hex=suffix).hex != suffix:
        fail()
    with connection.cursor() as cursor:
        cursor.execute("SELECT shobj_description(oid, 'pg_database') FROM pg_database WHERE datname = current_database()")
        if cursor.fetchone() != (f"estakada.r7-local-restore:{suffix}",):
            fail()
    read_baseline()  # The ordinary projection must already have its own authority.

    def normalize(value: object) -> object:
        return json.loads(json.dumps(value, cls=DjangoJSONEncoder))

    def unchanged_digest() -> str:
        # Exclude only this HOME's content and its coherent operation-result hash.
        result = {}
        for model in apps.get_models(include_auto_created=True):
            if not model._meta.managed or model._meta.proxy:
                continue
            records = list(model._base_manager.order_by(model._meta.pk.name).values())
            if model is PageContent:
                for record in records:
                    if str(record["page_id"]) == HOME_PAGE_ID:
                        record.pop("current_payload")
                        record.pop("current_hash")
                        record.pop("last_result_hash")
            result[model._meta.db_table] = records
        return hashlib.sha256(canonical(normalize(result))).hexdigest()

    with transaction.atomic():
        page = Page.objects.select_for_update().get(pk=HOME_PAGE_ID, kind="home", is_published=True)
        if (Page.objects.filter(kind="home").count() != 1
                or list(Route.objects.filter(page=page, mode="PRIMARY").values_list("target", flat=True)) != ["/"]):
            fail()
        content = PageContent.objects.select_for_update().get(page=page)
        current = content.current_payload
        if canonical_payload_hash(current) != content.current_hash:
            fail()
        validate_payload(current, "home")
        if content.last_result_hash not in (None, content.current_hash):
            fail()
        before_row = normalize(PageContent.objects.filter(page=page).values().get())
        unchanged = unchanged_digest()
        if apply:
            expected = home_text_payload(current)
            if expected == current:
                fail()
            baseline = {
                "schema": "estakada.r7-home-text-v1", "database": database, "page_id": HOME_PAGE_ID,
                "before": before_row, "unchanged_sha256": unchanged,
                "fixture_sha256": canonical_payload_hash(expected),
            }
            home_text_baseline(write=baseline)  # Durable before database commit.
        else:
            baseline = home_text_baseline()
            if (baseline["schema"] != "estakada.r7-home-text-v1" or baseline["database"] != database
                    or baseline["page_id"] != HOME_PAGE_ID or baseline["unchanged_sha256"] != unchanged
                    or type(baseline["before"]) is not dict):
                fail()
            original = baseline["before"]["current_payload"]
            expected_overlay = home_text_payload(original)
            if (canonical_payload_hash(original) != baseline["before"]["current_hash"]
                    or canonical_payload_hash(expected_overlay) != baseline["fixture_sha256"]
                    or current != expected_overlay or content.current_hash != baseline["fixture_sha256"]):
                fail()
            expected_row = copy.deepcopy(baseline["before"])
            expected_row["current_payload"] = expected_overlay
            expected_row["current_hash"] = baseline["fixture_sha256"]
            expected_row["last_result_hash"] = (
                None if baseline["before"]["last_result_hash"] is None else baseline["fixture_sha256"]
            )
            if before_row != expected_row:
                fail()
            expected = original
        if PageContent.objects.filter(page=page, current_hash=content.current_hash,
                                      current_payload=current).update(
                current_payload=expected, current_hash=canonical_payload_hash(expected),
                last_result_hash=(None if content.last_result_hash is None else canonical_payload_hash(expected))) != 1:
            fail()
        if unchanged_digest() != unchanged:
            fail()
        after_row = normalize(PageContent.objects.filter(page=page).values().get())
        if apply:
            after_row["current_payload"] = current
            after_row["current_hash"] = content.current_hash
            after_row["last_result_hash"] = content.last_result_hash
            if after_row != before_row:
                fail()
        elif after_row != baseline["before"]:
            fail()


def database_projection(rows: tuple[dict[str, object], ...], *, apply: bool) -> None:
    from django.db import transaction

    from modules.media.models import (
        Asset,
        AssetFile,
        AssetPurpose,
        AssetState,
        AssetUsage,
        FileKind,
        MediaType,
        UsageScope,
    )
    from modules.pages.content import canonical_payload_hash, validate_payload
    from modules.pages.models import PageContent, SiteSettings
    from modules.media.api import project_public_site_logo
    from rebuild3_importer.service_media import (
        INFOGRAPHIC_ASSET_ID,
        MAP019_PAGE_ID,
        bind_service_media,
        service_body_media_rows,
    )

    page_ids = list(dict.fromkeys(uuid.UUID(str(row["page_id"])) for row in rows))
    asset_ids = [uuid.UUID(str(row["asset_id"])) for row in rows]
    file_ids = [uuid.UUID(str(row["file_id"])) for row in rows]
    projected_usage_ids = [usage_id(row) for row in rows]

    def usage_projection(page_id: uuid.UUID, scope: str) -> tuple[tuple[str, str, int], ...]:
        return tuple(sorted(
            (str(asset_id), str(slot), int(position))
            for asset_id, slot, position in AssetUsage.objects.filter(
                scope=scope, target_uuid=page_id
            ).values_list("asset_id", "slot", "position")
        ))

    def expected_projection(payload: dict[str, object], kind: str) -> tuple[tuple[str, str, int], ...]:
        references = validate_payload(payload, kind)
        return tuple(sorted(
            (str(asset_id), slot, position)
            for slot, values in references.items()
            for position, asset_id in enumerate(values)
        ))

    def untouched_digest(content: object) -> str:
        previous_usages = usage_projection(content.page_id, UsageScope.PAGE_PREVIOUS)
        value = {
            "page_id": str(content.page_id),
            "generation": int(content.generation),
            "current_author_id": value_text(content.current_author_id),
            "current_created_at": value_text(content.current_created_at),
            "previous_payload": content.previous_payload,
            "previous_hash": content.previous_hash,
            "previous_author_id": value_text(content.previous_author_id),
            "previous_created_at": value_text(content.previous_created_at),
            "previous_usages": previous_usages,
            "last_operation_id": value_text(content.last_operation_id),
            "last_operation_action": content.last_operation_action,
            "last_result_generation": content.last_result_generation,
            "last_result_hash": content.last_result_hash,
        }
        return hashlib.sha256(canonical(value)).hexdigest()

    set_stage("DB_CONTENT_LOAD")
    with transaction.atomic():
        set_stage("DB_SITE_LOGO")
        settings_query = SiteSettings.objects.order_by("id")
        if apply:
            settings_query = settings_query.select_for_update()
        settings_rows = list(settings_query[:2])
        if len(settings_rows) != 1 or settings_rows[0].singleton_key is not True:
            fail()
        settings = settings_rows[0]
        logo_authority = logo_row()
        if apply:
            project_public_site_logo(settings_id=settings.id, logo_asset_id=settings.logo_asset_id)
            if (Asset.objects.filter(pk=LOGO_ASSET_ID).exists()
                    or AssetFile.objects.filter(pk=LOGO_FILE_ID).exists()
                    or AssetUsage.objects.filter(asset_id=LOGO_ASSET_ID).exists()):
                fail()
            logo_baseline = {
                "settings_id": str(settings.id), "old_logo_id": str(settings.logo_asset_id),
                "old_generation": settings.settings_generation,
                "settings_unchanged_sha256": settings_unchanged_digest(settings),
                "old_logo_metadata_sha256": old_logo_metadata_digest(settings.id, settings.logo_asset_id),
                "new_asset_id": logo_authority["asset_id"], "new_file_id": logo_authority["file_id"],
                "new_sha256": logo_authority["sha256"], "new_bytes": logo_authority["byte_size"],
            }
            validate_logo_baseline(logo_baseline)
        set_stage("DB_CONTENT_LOAD")
        content_queryset = PageContent.objects.select_related("page")
        if apply:
            content_queryset = content_queryset.select_for_update()
        contents = {
            str(content.page_id): content
            for content in content_queryset.filter(page_id__in=page_ids)
        }
        if len(contents) != 58:
            fail()

        if apply:
            set_stage("DB_IDENTITY_PRESTATE")
            if (
                Asset.objects.filter(id__in=asset_ids).exists()
                or AssetFile.objects.filter(id__in=file_ids).exists()
                or AssetUsage.objects.filter(id__in=projected_usage_ids).exists()
            ):
                fail()
            candidates: dict[str, tuple[object, dict[str, object], str, tuple[object, ...]]] = {}
            for page_id in page_ids:
                content = contents[str(page_id)]
                set_stage("DB_CONTENT_PRESTATE")
                if (
                    canonical_payload_hash(content.current_payload) != content.current_hash
                    or any(value is not None for value in (
                        content.last_operation_id,
                        content.last_operation_action,
                        content.last_result_generation,
                        content.last_result_hash,
                    ))
                    or usage_projection(content.page_id, UsageScope.PAGE_CURRENT)
                    != expected_projection(content.current_payload, content.page.kind)
                ):
                    fail()
                if content.previous_payload is None:
                    if any(value is not None for value in (
                        content.previous_hash,
                        content.previous_author_id,
                        content.previous_created_at,
                    )) or usage_projection(content.page_id, UsageScope.PAGE_PREVIOUS):
                        fail()
                elif (
                    canonical_payload_hash(content.previous_payload) != content.previous_hash
                    or usage_projection(content.page_id, UsageScope.PAGE_PREVIOUS)
                    != expected_projection(content.previous_payload, content.page.kind)
                ):
                    fail()
                set_stage("DB_PAYLOAD_BIND")
                candidate = bind_service_media(content.current_payload, str(content.page_id))
                validate_payload(candidate, content.page.kind)
                candidates[str(content.page_id)] = (
                    content,
                    candidate,
                    canonical_payload_hash(candidate),
                    (
                        copy.deepcopy(content.previous_payload),
                        content.previous_hash,
                        content.previous_author_id,
                        content.previous_created_at,
                    ),
                )

            set_stage("DB_BASELINE_WRITE")
            map019_body = candidates[MAP019_PAGE_ID][1]["fields"]["media"]["body"]
            before_after_ids = [row["asset_id"] for row in service_body_media_rows()]
            if map019_body not in (before_after_ids, before_after_ids + [INFOGRAPHIC_ASSET_ID]):
                fail()
            map019_infographic_preserved = map019_body == before_after_ids + [INFOGRAPHIC_ASSET_ID]
            write_baseline({
                "schema": "estakada.r7-owner-projection-baseline-v4",
                "site_logo": logo_baseline,
                "map019_infographic_preserved": map019_infographic_preserved,
                "pages": {
                    page_id: {
                        "kind": str(candidates[page_id][0].page.kind),
                        "untouched_sha256": untouched_digest(candidates[page_id][0]),
                        "projected_current_sha256": candidates[page_id][2],
                    }
                    for page_id in sorted(candidates)
                },
            })
            baseline = read_baseline()

            set_stage("DB_ASSET_CREATE")
            for row in rows:
                Asset.objects.create(
                    id=uuid.UUID(str(row["asset_id"])),
                    purpose=AssetPurpose.CONTENT,
                    source_sha256=str(row["sha256"]),
                    state=AssetState.READY,
                )
                AssetFile.objects.create(
                    id=uuid.UUID(str(row["file_id"])),
                    asset_id=uuid.UUID(str(row["asset_id"])),
                    kind=FileKind.MAIN,
                    storage_key=storage_key(row),
                    sha256=str(row["sha256"]),
                    byte_size=int(row["byte_size"]),
                    mime_type=MediaType.WEBP,
                    width=None,
                    height=None,
                )

            set_stage("DB_MAP019_RELOCATE")
            infographic_usage = AssetUsage.objects.select_for_update().filter(
                scope=UsageScope.PAGE_CURRENT,
                target_uuid=uuid.UUID(MAP019_PAGE_ID),
                asset_id=uuid.UUID(INFOGRAPHIC_ASSET_ID),
                slot="hero",
                position=0,
            )
            infographic_body_usage = AssetUsage.objects.filter(
                scope=UsageScope.PAGE_CURRENT,
                target_uuid=uuid.UUID(MAP019_PAGE_ID),
                slot="body",
            )
            if infographic_body_usage.exists():
                fail()
            if baseline["map019_infographic_preserved"]:
                if infographic_usage.count() != 1:
                    fail()
                infographic_usage.update(slot="body", position=2)
            elif infographic_usage.exists():
                fail()

            set_stage("DB_USAGE_BIND")
            for row in rows:
                AssetUsage.objects.create(
                    id=usage_id(row),
                    asset_id=uuid.UUID(str(row["asset_id"])),
                    scope=UsageScope.PAGE_CURRENT,
                    target_uuid=uuid.UUID(str(row["page_id"])),
                    slot=str(row["slot"]),
                    position=int(row["position"]),
                )
            for content, candidate, current_hash, _previous in candidates.values():
                content.current_payload = candidate
                content.current_hash = current_hash
                content.save(update_fields=("current_payload", "current_hash"))
            site_logo_projection(settings, baseline["site_logo"], apply=True)

            set_stage("DB_POSTSTATE_REFRESH")
            refreshed = {
                str(content.page_id): content
                for content in PageContent.objects.select_related("page").filter(page_id__in=page_ids)
            }
            for page_id, (_content, _candidate, _current_hash, previous) in candidates.items():
                content = refreshed[page_id]
                if (
                    content.previous_payload,
                    content.previous_hash,
                    content.previous_author_id,
                    content.previous_created_at,
                ) != previous:
                    fail()
            contents = refreshed
        else:
            set_stage("DB_BASELINE_READ")
            baseline = read_baseline()
            site_logo_projection(settings, baseline["site_logo"], apply=False)

        set_stage("DB_POSTSTATE_VERIFY")
        for page_id in sorted(contents):
            baseline_row = baseline["pages"].get(page_id)
            content = contents[page_id]
            if (
                type(baseline_row) is not dict
                or baseline_row["kind"] != content.page.kind
                or baseline_row["untouched_sha256"] != untouched_digest(content)
                or baseline_row["projected_current_sha256"] != content.current_hash
            ):
                fail()

        assets = {
            str(item.id): item
            for item in Asset.objects.filter(id__in=asset_ids)
        }
        files = {
            str(item.id): item
            for item in AssetFile.objects.filter(id__in=file_ids)
        }
        if len(assets) != SERVICE_ADDED_FILES or len(files) != SERVICE_ADDED_FILES:
            fail()
        for row in rows:
            content = contents[str(row["page_id"])]
            try:
                media = content.current_payload["fields"]["media"]
            except (KeyError, TypeError):
                fail()
            expected_map019_body = [body_row["asset_id"] for body_row in service_body_media_rows()] + (
                [INFOGRAPHIC_ASSET_ID]
                if baseline["map019_infographic_preserved"]
                else []
            )
            if (
                (row["slot"] == "hero" and media["hero"] != row["asset_id"])
                or (row["slot"] == "body" and media["body"][row["position"]] != row["asset_id"])
            ) or (
                str(content.page_id) == MAP019_PAGE_ID
                and media["body"] != expected_map019_body
            ):
                fail()
            if (
                canonical_payload_hash(content.current_payload) != content.current_hash
                or usage_projection(content.page_id, UsageScope.PAGE_CURRENT)
                != expected_projection(content.current_payload, content.page.kind)
            ):
                fail()
            if content.previous_payload is None:
                if any(value is not None for value in (
                    content.previous_hash,
                    content.previous_author_id,
                    content.previous_created_at,
                )):
                    fail()
            elif (
                canonical_payload_hash(content.previous_payload) != content.previous_hash
                or usage_projection(content.page_id, UsageScope.PAGE_PREVIOUS)
                != expected_projection(content.previous_payload, content.page.kind)
            ):
                fail()
            asset = assets[str(row["asset_id"])]
            file = files[str(row["file_id"])]
            if (
                asset.purpose != AssetPurpose.CONTENT
                or asset.source_sha256 != row["sha256"]
                or asset.state != AssetState.READY
                or str(file.asset_id) != row["asset_id"]
                or file.kind != FileKind.MAIN
                or file.storage_key != storage_key(row)
                or file.sha256 != row["sha256"]
                or file.byte_size != row["byte_size"]
                or file.mime_type != MediaType.WEBP
                or file.width is not None
                or file.height is not None
            ):
                fail()
        if AssetUsage.objects.filter(id__in=projected_usage_ids).count() != SERVICE_ADDED_FILES:
            fail()
        for row in rows:
            projected = AssetUsage.objects.filter(id=usage_id(row)).values_list(
                "asset_id", "scope", "target_uuid", "slot", "position"
            )
            if list(projected) != [(
                uuid.UUID(str(row["asset_id"])),
                UsageScope.PAGE_CURRENT,
                uuid.UUID(str(row["page_id"])),
                row["slot"],
                row["position"],
            )]:
                fail()


def database_rollback_probe(rows: tuple[dict[str, object], ...], *, home_text: bool = False) -> None:
    from django.db import transaction

    from modules.media.models import Asset, AssetFile, AssetUsage
    from modules.pages.models import PageContent, SiteSettings

    page_ids = list(dict.fromkeys(uuid.UUID(str(row["page_id"])) for row in rows))
    asset_ids = [uuid.UUID(str(row["asset_id"])) for row in rows]
    file_ids = [uuid.UUID(str(row["file_id"])) for row in rows]
    usage_ids = [usage_id(row) for row in rows]

    def normalize(value: object) -> object:
        if isinstance(value, dict):
            return {str(key): normalize(item) for key, item in sorted(value.items())}
        if isinstance(value, (list, tuple)):
            return [normalize(item) for item in value]
        if value is None or type(value) in {str, int, bool}:
            return value
        return str(value)

    def snapshot() -> str:
        value = {
            "site_settings": list(SiteSettings.objects.order_by("id").values()),
            "site_usages": list(AssetUsage.objects.filter(scope="SITE_SETTINGS").order_by("id").values()),
            "old_logo_assets": list(Asset.objects.filter(pk__in=SiteSettings.objects.values("logo_asset_id")).order_by("id").values()),
            "old_logo_files": list(AssetFile.objects.filter(asset_id__in=SiteSettings.objects.values("logo_asset_id")).order_by("id").values()),
            "logo_assets": list(Asset.objects.filter(pk=LOGO_ASSET_ID).values()),
            "logo_files": list(AssetFile.objects.filter(pk=LOGO_FILE_ID).values()),
            "content": list(PageContent.objects.filter(page_id__in=page_ids).order_by("page_id").values()),
            "home_content": list(PageContent.objects.filter(page_id=HOME_PAGE_ID).values()),
            "assets": list(Asset.objects.filter(id__in=asset_ids).order_by("id").values()),
            "files": list(AssetFile.objects.filter(id__in=file_ids).order_by("id").values()),
            "usages": list(AssetUsage.objects.filter(target_uuid__in=page_ids).order_by("id").values()),
            "projected_usages": list(AssetUsage.objects.filter(id__in=usage_ids).order_by("id").values()),
        }
        return hashlib.sha256(canonical(normalize(value))).hexdigest()

    set_stage("PROBE_SNAPSHOT_BEFORE")
    before = snapshot()

    class RollbackProbe(Exception):
        pass

    try:
        with transaction.atomic():
            set_stage("PROBE_APPLY")
            database_projection(rows, apply=True)
            if home_text:
                home_text_projection(apply=True)
                with transaction.atomic():
                    original = PageContent.objects.get(page_id=HOME_PAGE_ID)
                    drift = copy.deepcopy(original.current_payload)
                    drift["fields"]["heading"]["h1"] = "Unexpected fixture mutation"
                    PageContent.objects.filter(page_id=HOME_PAGE_ID).update(current_payload=drift)
                    try:
                        home_text_projection(apply=False)
                    except RuntimeError as exc:
                        if str(exc) != "R7_OWNER_PROJECTION_HOME_TEXT_UNAVAILABLE":
                            raise
                    else:
                        fail()
                    transaction.set_rollback(True)
                home_text_projection(apply=False)
            raise RollbackProbe
    except RollbackProbe:
        pass
    set_stage("PROBE_ROLLBACK_COMPARE")
    if snapshot() != before:
        fail()


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in {
        "apply", "verify", "probe", "probe-home", "home-text-apply", "home-text-restore"
    }:
        fail()
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.local_restore")
    import django

    django.setup()
    from rebuild3_importer.service_media import service_projection_media_rows

    set_stage("SERVICE_AUTHORITY")
    rows = service_projection_media_rows()
    if sys.argv[1] in {"probe", "probe-home"}:
        home_text = sys.argv[1] == "probe-home"
        database_rollback_probe(rows, home_text=home_text)
        suffix = "-home-text-roundtrip-drift" if home_text else ""
        print(f"R7_OWNER_PROJECTION_PROBE_OK cases=transaction-map019-history-rollback{suffix}")
    elif sys.argv[1] in {"home-text-apply", "home-text-restore"}:
        home_text_projection(apply=sys.argv[1] == "home-text-apply")
        print(f"R7_OWNER_PROJECTION_{sys.argv[1].upper().replace('-', '_')}_OK")
    elif sys.argv[1] == "apply":
        copy_files(rows + (logo_row(),))
        database_projection(rows, apply=True)
        files, byte_count, digest = verify_files(rows + (logo_row(),))
        print(
            "R7_OWNER_PROJECTION_APPLY_OK assets=61 files=61 usages=60 site_logos=1 "
            f"media_files={files} media_bytes={byte_count} media_sha256={digest}"
        )
    else:
        database_projection(rows, apply=False)
        files, byte_count, digest = verify_files(rows + (logo_row(),))
        print(
            "R7_OWNER_PROJECTION_VERIFY_OK assets=61 files=61 usages=60 site_logos=1 "
            f"media_files={files} media_bytes={byte_count} media_sha256={digest}"
        )


if __name__ == "__main__":
    try:
        main()
    except BaseException as exc:
        raise RuntimeError(normalized_failure(exc)) from None
