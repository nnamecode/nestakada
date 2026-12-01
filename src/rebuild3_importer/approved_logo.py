"""One reviewed final-import logo replacement; no media reads or registry."""

from __future__ import annotations

import uuid
from typing import Any


LOGO_ASSET_ID = "c0528367-ced4-51af-8fa2-7c6681091ee0"
LOGO_FILE_ID = "fbe3e3a4-c89e-5ead-8a9b-ea46805148bc"
LOGO_SHA256 = "c486d09a70cb484dd42aabf9675c3d3bd160a57cd5ac41766c9e04aec580a153"
LOGO_BYTES = 12_313
# This path must be prepared inside the existing, single source-media root.
# It does not authorize a second root or a fallback to the checkout.
LOGO_SOURCE_PATH = "src/modules/pages/static/pages/estakada-logo-clean.svg"
OLD_LOGO_SHA256 = "39feb78ac1cc832b5819e886311e8424472412cc00bd2dcfd880f308f8f319f5"
OLD_LOGO_BYTES = 30_190
OLD_LOGO_SOURCE_PATH = (
    "media/source-site/assets/"
    "1c7de03c1bd80ebbde8258aca12b3d4ac68bf699085fd8a7923c4b880f41af8a.png"
)


def logo_asset() -> dict[str, Any]:
    return {
        "id": LOGO_ASSET_ID, "purpose": "SITE_ASSET",
        "source_sha256": LOGO_SHA256, "state": "READY",
    }


def logo_file() -> dict[str, Any]:
    return {
        "id": LOGO_FILE_ID, "asset_id": LOGO_ASSET_ID, "kind": "MAIN",
        "source_path": LOGO_SOURCE_PATH, "sha256": LOGO_SHA256,
        "byte_size": LOGO_BYTES, "mime_type": "image/svg+xml",
        "width": None, "height": None,
    }


def final_logo_authority(package: Any, facts: dict) -> tuple[str, dict] | None:
    """Return old source identity and sole new usage only for the closed tuple."""

    reserved = {LOGO_ASSET_ID, LOGO_FILE_ID}
    if any(identity in reserved for _entity, identity in facts):
        return None
    new_assets = [row for row in package.assets if row.get("id") == LOGO_ASSET_ID]
    new_files = [row for row in package.files if row.get("id") == LOGO_FILE_ID]
    new_bindings = [
        row for row in package.media_bindings
        if str(row.target_asset_id) == LOGO_ASSET_ID
        or str(row.target_file_id) == LOGO_FILE_ID
    ]
    if (
        new_assets != [logo_asset()] or new_files != [logo_file()]
        or any(row.get("id") == LOGO_FILE_ID for row in package.assets)
        or any(row.get("id") == LOGO_ASSET_ID for row in package.files)
        or len(new_bindings) != 1
    ):
        return None
    binding = new_bindings[0]
    if (
        str(binding.target_asset_id) != LOGO_ASSET_ID
        or str(binding.target_file_id) != LOGO_FILE_ID
        or binding.origin != "APPROVED_PACKAGE"
        or binding.source_asset_id is not None or binding.source_file_id is not None
        or binding.resolved_unmatched is not False
    ):
        return None

    old_files = [
        (identity, fact) for (entity, identity), fact in facts.items()
        if entity == "file" and len(fact) == 5
        and fact[3:] == (OLD_LOGO_SHA256, OLD_LOGO_BYTES)
    ]
    if len(old_files) != 1:
        return None
    old_file_id, old_file_fact = old_files[0]
    old_asset_id = str(old_file_fact[0])
    old_asset_fact = facts.get(("asset", old_asset_id))
    if (
        old_asset_fact is None or len(old_asset_fact) != 6
        or old_asset_fact[1] != "ready"
        or old_asset_fact[5] not in (None, "", OLD_LOGO_SHA256)
        or old_file_fact[1] != "main"
    ):
        return None
    expected_old_asset = {
        "id": old_asset_id, "purpose": "SITE_ASSET",
        "source_sha256": OLD_LOGO_SHA256, "state": "READY",
    }
    expected_old_file = {
        "id": old_file_id, "asset_id": old_asset_id, "kind": "MAIN",
        "source_path": OLD_LOGO_SOURCE_PATH, "sha256": OLD_LOGO_SHA256,
        "byte_size": OLD_LOGO_BYTES, "mime_type": "image/png",
        "width": None, "height": None,
    }
    old_bindings = [
        row for row in package.media_bindings
        if str(row.target_asset_id) == old_asset_id
        or str(row.target_file_id) == old_file_id
    ]
    if (
        [row for row in package.assets if row.get("id") == old_asset_id] != [expected_old_asset]
        or [row for row in package.files if row.get("id") == old_file_id] != [expected_old_file]
        or len(old_bindings) != 1
    ):
        return None
    binding = old_bindings[0]
    if (
        binding.origin != "SOURCE_DB" or binding.resolved_unmatched is not False
        or str(binding.source_asset_id) != old_asset_id
        or str(binding.target_asset_id) != old_asset_id
        or str(binding.source_file_id) != old_file_id
        or str(binding.target_file_id) != old_file_id
    ):
        return None
    settings_id = package.site_settings.get("id")
    try:
        if str(uuid.UUID(settings_id)) != settings_id:
            return None
    except (ValueError, TypeError, AttributeError):
        return None
    usages = [row for row in package.usages if row.get("scope") == "SITE_SETTINGS"]
    if (
        package.site_settings.get("logo_asset_id") != LOGO_ASSET_ID
        or settings_id in reserved or len(usages) != 1
    ):
        return None
    usage = usages[0]
    usage_id = usage.get("id")
    try:
        if str(uuid.UUID(usage_id)) != usage_id:
            return None
    except (ValueError, TypeError, AttributeError):
        return None
    if (
        usage.get("asset_id") != LOGO_ASSET_ID
        or usage.get("target_uuid") != settings_id
        or usage.get("slot") != "logo"
        or type(usage.get("position")) is not int or usage["position"] != 0
        or usage_id in reserved | {settings_id}
        or [row for row in package.usages if row.get("asset_id") == LOGO_ASSET_ID] != [usage]
    ):
        return None
    return old_asset_id, usage


def replaces_source_shared_logo(source: tuple, target: dict, authority: tuple | None) -> bool:
    """HLOG: the only permitted source-to-different-asset usage mapping."""

    return (
        authority is not None and len(source) == 7
        and str(source[0]) == authority[0]
        and source[1] == "shared_block" and source[4] == "eligible"
        and source[5] is None and source[6] is None
        and target == authority[1]
    )
