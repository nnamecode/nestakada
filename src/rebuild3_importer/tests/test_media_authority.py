import hashlib
import json
import uuid
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from rebuild3_importer.approved_logo import (
    LOGO_ASSET_ID, LOGO_FILE_ID, LOGO_SHA256, LOGO_BYTES, LOGO_SOURCE_PATH,
    OLD_LOGO_SHA256, OLD_LOGO_BYTES, logo_asset, logo_file,
)
from rebuild3_importer.content import validate_payload
from rebuild3_importer.freeze import (
    EXACT_GALLERY_ALBUMS,
    EXACT_GALLERY_PHOTOS,
    EXACT_LEGACY_PACKAGE_MEDIA,
    EXACT_PACKAGE_MEDIA,
    EXACT_SOURCE_MEDIA,
    EXACT_TARGET_MEDIA,
    FreezeError,
    _canonical,
    _project_public_rows,
    _validate_media_projection,
    freeze_package_digest,
)
from rebuild3_importer.freeze_authority import (
    FreezeCapture,
    _literal_page_route_inputs,
    _thaw_value,
)
from rebuild3_importer.media_authority import (
    LOGO_EVIDENCE_ID,
    _literal_media_descriptors,
    _media_evidence,
    compose_freeze_package,
    compose_run_authority,
)
from rebuild3_importer.manifest import parse_public_manifest
from rebuild3_importer.service_media import service_projection_media_rows, service_source_copy_rows


def _digest(value):
    raw = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _capture():
    page_inputs, route_inputs = _literal_page_route_inputs()
    pages = []
    for row in page_inputs:
        current = row["source_current_payload"]
        previous = row["source_previous_payload"]
        pages.append((
            row["id"], row["name"], row["kind"], row["parent_id"],
            row["position"], True, row["generation"], row["generation"],
            current["schema_version"], current, _digest(current),
            "2026-11-18T00:00:00.000000Z", False, previous,
            None if previous is None else _digest(previous),
            None if previous is None else "2026-11-17T00:00:00.000000Z",
            None if previous is None else previous["schema_version"],
        ))
    routes = tuple((
        str(uuid.uuid4()), row["page_id"], row["target"],
        row["source_kind"], row["source_is_legacy"],
    ) for row in route_inputs)
    shared = (
        (str(uuid.uuid4()), "header", 1, str(uuid.uuid4()), 1,
         "header-v1", "inline", "", "0" * 64, None, "", ""),
        (str(uuid.uuid4()), "footer", 1, str(uuid.uuid4()), 1,
         "footer-v1", "inline", "", "0" * 64, None, "", ""),
    )

    descriptors = _literal_media_descriptors()
    evidence = _media_evidence()
    logo = next(row for row in evidence if row["evidence_id"] == LOGO_EVIDENCE_ID)
    logo_asset_id, logo_file_id = str(uuid.uuid4()), str(uuid.uuid4())
    source_asset_ids = {row["asset_id"] for row in descriptors} | {logo_asset_id}
    service_rows = service_projection_media_rows()
    service_asset_ids = {row["asset_id"] for row in service_rows}
    if len(source_asset_ids) != 238 or source_asset_ids & service_asset_ids:
        raise AssertionError("synthetic-source-media-cohort")
    media = []
    for row in descriptors:
        kind = {"MAIN": "main", "LEGACY_PUBLIC": "legacy-public"}[row["kind"]]
        media.extend((
            ("asset", row["asset_id"],
             [None, "ready", "migration", False, "", row["sha256"]]),
            ("file", row["file_id"],
             [row["asset_id"], kind, "old/key", row["sha256"], row["byte_size"]]),
        ))
    media.extend((
        ("asset", logo_asset_id,
         [None, "ready", "migration", False, "", logo["sha256"]]),
        ("file", logo_file_id,
         [logo_asset_id, "main", "old/logo.png", logo["sha256"], logo["byte_size"]]),
    ))

    usage_index = 0

    def usage(asset_id, kind, slot, classification, scope, target):
        nonlocal usage_index
        if asset_id not in source_asset_ids:
            raise AssertionError("synthetic-usage-outside-source-media")
        usage_index += 1
        media.append((
            "usage", str(uuid.UUID(int=100_000 + usage_index)),
            [asset_id, kind, str(uuid.uuid4()), slot, classification, scope, target],
        ))

    page_refs = []
    package_only_refs = []
    for row in page_inputs:
        for scope, payload in (
            ("PAGE_CURRENT", row["current_payload"]),
            ("PAGE_PREVIOUS", row["previous_payload"]),
        ):
            if payload is None:
                continue
            for slot, asset_ids in validate_payload(payload, payload["kind"]).items():
                for position, asset_id in enumerate(asset_ids):
                    # The literal target adds reviewed service media. Those refs
                    # have no SOURCE_DB asset/file/usage facts in the capture.
                    if asset_id not in source_asset_ids:
                        package_only_refs.append((asset_id, scope, row["id"], slot, position))
                        continue
                    page_refs.append((asset_id, scope, row["id"], slot))
                    usage(asset_id, "current_page", "embedded:current", "eligible", scope, row["id"])
                    usage(asset_id, "ordinary_version", "embedded:revision", "eligible", scope, row["id"])
                    usage(asset_id, "draft", slot, "excluded", None, None)

    expected_package_only_refs = {
        (row["asset_id"], "PAGE_CURRENT", row["page_id"], row["slot"], row["position"])
        for row in service_rows
    }
    if len(package_only_refs) != 60 or set(package_only_refs) != expected_package_only_refs:
        raise AssertionError("synthetic-service-package-only-refs")

    from content.dev10_gallery_apply import _read_package as _read_gallery_package

    gallery = _read_gallery_package()
    for album in gallery["albums"]:
        for photo in album["photos"]:
            usage(photo["asset_id"], "current_page", "embedded:current",
                  "eligible", "PAGE_CURRENT", album["page_id"])
            usage(photo["asset_id"], "ordinary_version", "embedded:revision",
                  "eligible", "PAGE_CURRENT", album["page_id"])
            usage(photo["asset_id"], "draft", "embedded:draft",
                  "excluded", None, None)
    for index in range(7):
        usage(logo_asset_id, "shared_block", f"embedded:logo-{index}",
              "eligible", None, None)
    if usage_index != 736 or len(page_refs) != 29:
        raise AssertionError((usage_index, len(page_refs)))
    return FreezeCapture(tuple(pages), routes, shared, tuple(media))


class MediaAuthorityTests(TestCase):
    def test_exact_literal_evidence_and_package_cohorts(self):
        evidence = _media_evidence()
        descriptors = _literal_media_descriptors()
        self.assertEqual((len(evidence), len(descriptors)), (301, 237))
        self.assertEqual(sum(row["byte_size"] for row in evidence), 56_134_441)
        self.assertEqual(
            len({(row["sha256"], row["byte_size"]) for row in descriptors}), 236,
        )
        self.assertEqual(
            sum(row["purpose"] == "GALLERY_ORIGINAL" for row in descriptors), 214,
        )

    def test_composes_closed_306_media_gallery_settings_and_usage_projection(self):
        package = compose_freeze_package(_capture())
        self.assertEqual(
            (len(package.assets), len(package.files), len(package.gallery_albums),
             len(package.gallery_photos)),
            (EXACT_TARGET_MEDIA, EXACT_TARGET_MEDIA,
             EXACT_GALLERY_ALBUMS, EXACT_GALLERY_PHOTOS),
        )
        self.assertEqual(
            sum(row.origin == "SOURCE_DB" for row in package.media_bindings),
            EXACT_SOURCE_MEDIA,
        )
        self.assertEqual(
            sum(row.origin == "APPROVED_PACKAGE" for row in package.media_bindings),
            EXACT_PACKAGE_MEDIA,
        )
        self.assertEqual(sum(row.resolved_unmatched for row in package.media_bindings), 1)
        self.assertEqual(len(package.usages), 90)
        self.assertEqual(package.site_settings["legal_name"], None)
        self.assertEqual(package.site_settings["max_url"], None)
        self.assertEqual(package.site_settings["telegram_url"], None)
        package_only_ids = {
            str(row.target_asset_id) for row in package.media_bindings
            if row.origin == "APPROVED_PACKAGE"
        }
        service_rows = service_projection_media_rows()
        service_asset_ids = {row["asset_id"] for row in service_rows}
        self.assertTrue(service_asset_ids <= package_only_ids)
        self.assertTrue(all(uuid.UUID(value).version == 5 for value in service_asset_ids))
        self.assertTrue(all(
            uuid.UUID(value).version == 4
            for value in package_only_ids - service_asset_ids - {LOGO_ASSET_ID}
        ))
        service_usages = [
            row for row in package.usages if row["asset_id"] in service_asset_ids
        ]
        self.assertEqual(len(service_usages), 60)
        self.assertEqual(
            {row["target_uuid"] for row in service_usages},
            {row["page_id"] for row in service_rows},
        )
        self.assertEqual(sum(row["slot"] == "hero" for row in service_usages), 58)
        self.assertEqual(
            sorted((row["asset_id"], row["slot"], row["position"]) for row in service_usages if row["slot"] == "body"),
            sorted((row["asset_id"], row["slot"], row["position"]) for row in service_rows if row["slot"] == "body"),
        )
        files_by_asset = {row["asset_id"]: row for row in package.files}
        for row in service_rows:
            file = files_by_asset[row["asset_id"]]
            self.assertEqual(
                (
                    file["id"], file["kind"], file["source_path"],
                    file["byte_size"], file["sha256"], file["mime_type"],
                ),
                (
                    row["file_id"], "MAIN", row["source_path"],
                    row["byte_size"], row["sha256"], "image/webp",
                ),
            )
        _validate_media_projection(package.source_media, package)

    def test_run_authority_closes_exact_limits_and_package_digest(self):
        capture = _capture()
        package, limits, digest = compose_run_authority(capture)
        self.assertEqual(
            (limits.routes, limits.pages, limits.assets, limits.files,
             limits.usages, limits.gallery_albums, limits.gallery_photos),
            (114, 112, 306, 306, 90, 17, 214),
        )
        self.assertEqual(
            (limits.total_file_bytes, limits.gallery_file_bytes),
            (56_868_126, 41_176_391),
        )
        self.assertEqual(limits.trusted_svg_sha256, frozenset(
            row["sha256"] for row in _media_evidence()
            if row["role"] == "trusted_design_svg_not_user_upload"
        ) | {LOGO_SHA256})
        pages, routes, _refs = _project_public_rows(
            tuple(_thaw_value(row) for row in capture.pages),
            tuple(_thaw_value(row) for row in capture.routes),
            package,
        )
        sections = {
            "routes": routes, "pages": pages,
            "assets": list(package.assets), "files": list(package.files),
            "usages": list(package.usages),
            "gallery_albums": list(package.gallery_albums),
            "gallery_photos": list(package.gallery_photos),
        }
        unsigned = {
            "version": 1, "snapshot_id": "1:1:" + "1" * 196,
            "site_settings": package.site_settings, "sections": sections,
        }
        root = {
            **unsigned, "digest": hashlib.sha256(_canonical(unsigned)).hexdigest(),
        }
        self.assertEqual(limits.canonical_bytes, len(_canonical(root)))
        short = {**unsigned, "snapshot_id": "1:2:"}
        short_root = {
            **short, "digest": hashlib.sha256(_canonical(short)).hexdigest(),
        }
        self.assertLessEqual(len(_canonical(short_root)), limits.canonical_bytes)
        self.assertEqual(digest, freeze_package_digest(package))
        self.assertEqual(len(package.files), limits.files)
        manifest = parse_public_manifest(_canonical(root), limits)
        gallery_ids = {row["asset_id"] for row in package.gallery_photos}
        original_uses = [row for row in package.usages
                         if row["asset_id"] in gallery_ids and row["scope"] in {"PAGE_CURRENT", "PAGE_PREVIOUS"}]
        from content.dev12_home_apply import _read_package
        home_authority = _read_package()
        self.assertEqual(len(original_uses), 6)
        self.assertEqual({(row["scope"], row["target_uuid"], row["slot"], row["asset_id"]) for row in original_uses},
                         {("PAGE_CURRENT", home_authority["home"]["page_id"], "works", row["asset_id"])
                          for row in home_authority["profile"]["works"]})
        self.assertEqual(manifest.site_settings["logo_asset_id"], LOGO_ASSET_ID)
        self.assertEqual(
            [row for row in manifest.sections["files"] if row["id"] == LOGO_FILE_ID],
            [logo_file()],
        )

    def test_final_logo_is_separate_package_file_and_sole_current_settings_usage(self):
        package = compose_freeze_package(_capture())
        self.assertEqual(package.site_settings["logo_asset_id"], LOGO_ASSET_ID)
        self.assertEqual([row for row in package.assets if row["id"] == LOGO_ASSET_ID], [logo_asset()])
        self.assertEqual([row for row in package.files if row["id"] == LOGO_FILE_ID], [logo_file()])
        usage, = [row for row in package.usages if row["scope"] == "SITE_SETTINGS"]
        self.assertEqual(
            (usage["asset_id"], usage["target_uuid"], usage["slot"], usage["position"]),
            (LOGO_ASSET_ID, package.site_settings["id"], "logo", 0),
        )
        binding, = [row for row in package.media_bindings if str(row.target_asset_id) == LOGO_ASSET_ID]
        self.assertEqual(
            (str(binding.target_file_id), binding.origin, binding.source_asset_id,
             binding.source_file_id, binding.resolved_unmatched),
            (LOGO_FILE_ID, "APPROVED_PACKAGE", None, None, False),
        )
        self.assertEqual(LOGO_SOURCE_PATH, "src/modules/pages/static/pages/estakada-logo-clean.svg")
        self.assertEqual((LOGO_BYTES, EXACT_SOURCE_MEDIA, EXACT_PACKAGE_MEDIA, EXACT_TARGET_MEDIA), (12313, 238, 68, 306))
        self.assertEqual(EXACT_LEGACY_PACKAGE_MEDIA, 65)

    def test_all_source_identities_hashes_bytes_and_gallery_remain_unchanged(self):
        capture = _capture()
        source_media_digest = _digest(capture.media)
        package = compose_freeze_package(capture)
        self.assertEqual(_digest(capture.media), source_media_digest)
        facts = {(entity, identity): tuple(fact) for entity, identity, fact in capture.media}
        assets = {row["id"]: row for row in package.assets}
        files = {row["id"]: row for row in package.files}
        source_bindings = [row for row in package.media_bindings if row.origin == "SOURCE_DB"]
        self.assertEqual(len(source_bindings), 238)
        for binding in source_bindings:
            asset_id, file_id = str(binding.source_asset_id), str(binding.source_file_id)
            self.assertEqual((str(binding.target_asset_id), str(binding.target_file_id)), (asset_id, file_id))
            self.assertEqual(assets[asset_id]["source_sha256"], facts[("file", file_id)][3])
            self.assertEqual((files[file_id]["sha256"], files[file_id]["byte_size"]), facts[("file", file_id)][3:])
        old_file, = [row for row in package.files if row["sha256"] == OLD_LOGO_SHA256]
        self.assertEqual(old_file["byte_size"], OLD_LOGO_BYTES)
        self.assertNotEqual(old_file["id"], LOGO_FILE_ID)
        from content.dev10_gallery_apply import _read_package
        original = _read_package()
        expected = {
            (photo["image_id"], album["page_id"], photo["asset_id"], photo["position"], photo["alt"])
            for album in original["albums"] for photo in album["photos"]
        }
        self.assertEqual({
            (row["id"], row["album_id"], row["asset_id"], row["position"], row["alt"])
            for row in package.gallery_photos
        }, expected)
        legacy_known = {(row["sha256"], row["byte_size"]) for row in _media_evidence()}
        resolved = {(row["sha256"], row["byte_size"]) for row in package.files}
        self.assertEqual(len(legacy_known), 301)
        self.assertEqual((len(legacy_known | {(LOGO_SHA256, LOGO_BYTES)}), len(resolved), len(package.files)), (302, 303, 306))

    def test_two_service_copies_preserve_home_files_and_reference_independent_assets(self):
        package = compose_freeze_package(_capture())
        from content.dev12_home_apply import _read_package
        original = _read_package()
        originals = {row["asset_id"]: row for row in original["media"]}
        assets = {row["id"]: row for row in package.assets}
        files = {row["id"]: row for row in package.files}
        copies = service_source_copy_rows()
        self.assertEqual(len(copies), 2)
        self.assertEqual(sum(row["byte_size"] for row in copies), 415006)
        for row in copies:
            with self.subTest(page=row["page_id"]):
                old = originals[row["source_asset_id"]]
                self.assertEqual((old["file_id"], old["local_file"], old["sha256"], old["bytes"]),
                                 (row["source_file_id"], row["source_path"], row["sha256"], row["byte_size"]))
                self.assertNotEqual(row["asset_id"], row["source_asset_id"])
                self.assertNotEqual(row["file_id"], row["source_file_id"])
                for file_id in (row["source_file_id"], row["file_id"]):
                    self.assertEqual((files[file_id]["source_path"], files[file_id]["sha256"], files[file_id]["byte_size"]),
                                     (old["local_file"], old["sha256"], old["bytes"]))
                self.assertEqual(assets[row["source_asset_id"]]["source_sha256"], old["sha256"])
                self.assertEqual(assets[row["asset_id"]]["purpose"], "CONTENT")
                binding, = [value for value in package.media_bindings if str(value.target_asset_id) == row["asset_id"]]
                self.assertEqual((binding.origin, binding.source_asset_id, binding.source_file_id, binding.resolved_unmatched),
                                 ("APPROVED_PACKAGE", None, None, False))
                self.assertTrue(any(value["asset_id"] == row["source_asset_id"]
                                    and value["scope"] == "PAGE_CURRENT"
                                    and value["target_uuid"] == original["home"]["page_id"] for value in package.usages))
                uses = [value for value in package.usages if value["asset_id"] == row["asset_id"]]
                self.assertEqual([(value["scope"], value["target_uuid"], value["slot"], value["position"]) for value in uses],
                                 [("PAGE_CURRENT", row["page_id"], "hero", 0)])
        self.assertEqual((len(package.assets), len(package.files), len(package.usages)), (306, 306, 90))
        _validate_media_projection(package.source_media, package)

    def test_service_copy_drift_missing_extra_overlap_and_source_reassignment_fail_closed(self):
        package = compose_freeze_package(_capture())
        copies = service_source_copy_rows()
        row = copies[0]
        for section, identity, field, value in (
            ("assets", row["asset_id"], "purpose", "SITE_ASSET"),
            ("assets", row["asset_id"], "source_sha256", "0" * 64),
            ("files", row["file_id"], "asset_id", row["source_asset_id"]),
            ("files", row["file_id"], "source_path", "other/copy.webp"),
            ("files", row["file_id"], "sha256", "0" * 64),
            ("files", row["file_id"], "byte_size", row["byte_size"] + 1),
            ("files", row["file_id"], "mime_type", "image/png"),
            ("files", row["file_id"], "kind", "PREVIEW"),
        ):
            with self.subTest(section=section, field=field), self.assertRaises(FreezeError):
                changed = tuple({**item, field: value} if item["id"] == identity else item for item in getattr(package, section))
                _validate_media_projection(package.source_media, replace(package, **{section: changed}))
        for rows in (tuple(value for value in package.files if value["id"] != row["file_id"]),
                     package.files + ({**next(value for value in package.files if value["id"] == row["file_id"]), "id": str(uuid.uuid4())},)):
            with self.subTest(file_count=len(rows)), self.assertRaises(FreezeError):
                _validate_media_projection(package.source_media, replace(package, files=rows))
        binding, = [value for value in package.media_bindings if str(value.target_asset_id) == row["asset_id"]]
        for changes in ({"origin": "SOURCE_DB"}, {"source_asset_id": uuid.UUID(row["source_asset_id"])},
                        {"source_file_id": uuid.UUID(row["source_file_id"])}, {"resolved_unmatched": True}):
            with self.subTest(binding=changes), self.assertRaises(FreezeError):
                changed = tuple(replace(value, **changes) if value == binding else value for value in package.media_bindings)
                _validate_media_projection(package.source_media, replace(package, media_bindings=changed))
        use, = [value for value in package.usages if value["asset_id"] == row["asset_id"]]
        for field, value in (("target_uuid", str(uuid.uuid4())), ("scope", "PAGE_PREVIOUS"),
                             ("slot", "body"), ("position", 1), ("position", False)):
            with self.subTest(usage=field, value=value), self.assertRaises(FreezeError):
                changed = tuple({**item, field: value} if item["id"] == use["id"] else item for item in package.usages)
                _validate_media_projection(package.source_media, replace(package, usages=changed))
        source_assets = {value["id"]: value for value in package.assets}
        old_ids = {value["source_asset_id"] for value in copies}
        other = next(value for value in package.media_bindings if value.origin == "SOURCE_DB"
                     and str(value.target_asset_id) not in old_ids
                     and source_assets[str(value.target_asset_id)]["purpose"] == "CONTENT")
        third = next(value for value in service_projection_media_rows()
                     if value["asset_id"] not in {item["asset_id"] for item in copies})
        aid, fid = str(other.target_asset_id), str(other.target_file_id)
        facts = []
        for entity, identity, value in package.source_media:
            fact = list(value)
            if entity == "asset" and identity == aid:
                fact[5] = third["sha256"]
            elif entity == "file" and identity == fid:
                fact[3], fact[4] = third["sha256"], third["byte_size"]
            facts.append((entity, identity, fact))
        assets = tuple({**value, "source_sha256": third["sha256"]} if value["id"] == aid else value for value in package.assets)
        files = tuple({**value, "sha256": third["sha256"], "byte_size": third["byte_size"], "source_path": third["source_path"]}
                      if value["id"] == fid else value for value in package.files)
        with self.assertRaisesRegex(FreezeError, "service-source-copy-authority"):
            _validate_media_projection(tuple(facts), replace(package, assets=assets, files=files))

    def test_new_logo_full_tuple_and_settings_drift_fail_closed(self):
        package = compose_freeze_package(_capture())
        for section, identity, changes in (
            ("assets", LOGO_ASSET_ID, {"purpose": "CONTENT", "source_sha256": "0" * 64, "state": "MISSING"}),
            ("files", LOGO_FILE_ID, {
                "kind": "PREVIEW", "source_path": "other/logo.svg", "sha256": "0" * 64,
                "byte_size": LOGO_BYTES + 1, "mime_type": "image/png", "width": 1, "height": 1,
            }),
        ):
            for field, value in changes.items():
                with self.subTest(section=section, field=field):
                    changed = tuple({**row, field: value} if row["id"] == identity else row for row in getattr(package, section))
                    with self.assertRaises(FreezeError):
                        _validate_media_projection(package.source_media, replace(package, **{section: changed}))
        usage, = [row for row in package.usages if row["scope"] == "SITE_SETTINGS"]
        for field, value in {
            "asset_id": package.assets[0]["id"], "scope": "PAGE_CURRENT",
            "target_uuid": str(uuid.uuid4()), "slot": "hero", "position": 1,
        }.items():
            with self.subTest(usage_field=field), self.assertRaises(FreezeError):
                usages = tuple({**row, field: value} if row["id"] == usage["id"] else row for row in package.usages)
                _validate_media_projection(package.source_media, replace(package, usages=usages))
        with self.assertRaises(FreezeError):
            _validate_media_projection(package.source_media, replace(package, site_settings={**package.site_settings, "logo_asset_id": package.assets[0]["id"]}))

    def test_missing_logo_and_reserved_uuid_collisions_fail_closed(self):
        package = compose_freeze_package(_capture())
        for section, identity in (("assets", LOGO_ASSET_ID), ("files", LOGO_FILE_ID)):
            rows = getattr(package, section)
            for changed in (tuple(row for row in rows if row["id"] != identity), rows + tuple(row for row in rows if row["id"] == identity)):
                with self.subTest(section=section, count=len(changed)), self.assertRaises(FreezeError):
                    _validate_media_projection(package.source_media, replace(package, **{section: changed}))
        for identity in (LOGO_ASSET_ID, LOGO_FILE_ID):
            facts = package.source_media + (("asset", identity, (None, "ready", "migration", False, "", LOGO_SHA256)),)
            with self.subTest(identity=identity), self.assertRaises(FreezeError):
                _validate_media_projection(facts, package)
        binding, = [row for row in package.media_bindings if str(row.target_asset_id) == LOGO_ASSET_ID]
        for values in ({"origin": "SOURCE_DB"}, {"source_asset_id": uuid.uuid4()}, {"source_file_id": uuid.uuid4()}, {"resolved_unmatched": True}):
            with self.subTest(binding=values), self.assertRaises(FreezeError):
                changed = tuple(replace(row, **values) if row == binding else row for row in package.media_bindings)
                _validate_media_projection(package.source_media, replace(package, media_bindings=changed))

    def test_old_logo_missing_or_source_drift_never_qualifies_for_replacement(self):
        package = compose_freeze_package(_capture())
        old_file, = [row for row in package.files if row["sha256"] == OLD_LOGO_SHA256]
        for field_index, value in ((0, LOGO_ASSET_ID), (1, "preview"), (3, "0" * 64), (4, OLD_LOGO_BYTES + 1)):
            changed = []
            for entity, identity, fact in package.source_media:
                if entity == "file" and identity == old_file["id"]:
                    fact = list(fact)
                    fact[field_index] = value
                changed.append((entity, identity, fact))
            with self.subTest(field=field_index), self.assertRaises(FreezeError):
                _validate_media_projection(tuple(changed), package)
        missing = tuple(row for row in package.source_media if not (row[0] == "asset" and row[1] == old_file["asset_id"]))
        with self.assertRaises(FreezeError):
            _validate_media_projection(missing, package)

    def test_only_exact_shared_logo_projection_may_change_asset_identity(self):
        package = compose_freeze_package(_capture())
        shared = next(row for row in package.source_media if row[0] == "usage" and row[2][1] == "shared_block")
        for index, value in ((0, package.assets[0]["id"]), (1, "current_page"), (4, "excluded"), (5, "PAGE_CURRENT"), (6, package.site_settings["id"])):
            fact = list(shared[2])
            fact[index] = value
            changed = tuple((row[0], row[1], fact) if row[1] == shared[1] else row for row in package.source_media)
            with self.subTest(field=index), self.assertRaises(FreezeError):
                _validate_media_projection(changed, package)
        page_usage = next(row for row in package.usages if row["scope"] == "PAGE_CURRENT")
        changed = tuple({**row, "asset_id": LOGO_ASSET_ID} if row["id"] == page_usage["id"] else row for row in package.usages)
        with self.assertRaises(FreezeError):
            _validate_media_projection(package.source_media, replace(package, usages=changed))
        logo_usage = next(row for row in package.usages if row["scope"] == "SITE_SETTINGS")
        with self.assertRaises(FreezeError):
            _validate_media_projection(package.source_media, replace(package, usages=package.usages + ({**logo_usage, "id": str(uuid.uuid4())},)))

    def test_run_authority_rejects_substituted_trusted_svg_and_digest_changes(self):
        capture = _capture()
        package = compose_freeze_package(capture)
        old_svg = next(row for row in package.files if row["mime_type"] == "image/svg+xml" and row["id"] != LOGO_FILE_ID)
        changed = tuple({**row, "sha256": "0" * 64} if row["id"] == old_svg["id"] else row for row in package.files)
        changed_package = replace(package, files=changed)
        self.assertNotEqual(freeze_package_digest(package), freeze_package_digest(changed_package))
        with patch("rebuild3_importer.media_authority.compose_freeze_package", return_value=changed_package):
            with self.assertRaisesRegex(FreezeError, "manifest-limit-authority"):
                compose_run_authority(capture)
