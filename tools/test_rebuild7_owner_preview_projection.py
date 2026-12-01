from __future__ import annotations

import hashlib
import io
import json
import os
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import rebuild7_owner_preview_projection as projection


def row(index: int, payload: bytes, *, slot: str = "hero", position: int = 0) -> dict[str, object]:
    asset_id = uuid.uuid5(uuid.NAMESPACE_URL, f"asset-{index}")
    return {
        "page_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"page-{index}")),
        "asset_id": str(asset_id),
        "file_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"file-{index}")),
        "source_path": f"media/design-concepts/services-v4/file-{index}.webp",
        "byte_size": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "slot": slot,
        "position": position,
    }


class ProjectionFilesystemTests(unittest.TestCase):
    def logo_baseline(self):
        row = projection.logo_row()
        return {
            "settings_id": str(uuid.uuid4()), "old_logo_id": str(uuid.uuid4()), "old_generation": 4,
            "settings_unchanged_sha256": "a" * 64, "old_logo_metadata_sha256": "b" * 64,
            "new_asset_id": row["asset_id"], "new_file_id": row["file_id"],
            "new_sha256": row["sha256"], "new_bytes": row["byte_size"],
        }

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.restore = self.root / "restore"
        self.authority = self.root / "authority"
        self.baseline = self.root / "projection" / "baseline.json"
        (self.source / "media" / "design-concepts" / "services-v4").mkdir(parents=True)
        (self.restore / "img").mkdir(parents=True)
        self.authority.mkdir()
        self.baseline.parent.mkdir()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _home_baseline(self):
        return {
            "schema": "estakada.r7-home-text-v1", "database": "estakada_r7_" + "a" * 32,
            "page_id": projection.HOME_PAGE_ID, "before": {"current_payload": {}},
            "unchanged_sha256": "b" * 64, "fixture_sha256": "c" * 64,
        }

    def test_home_baseline_roundtrip_exclusive_and_symlink_denial(self) -> None:
        value = self._home_baseline()
        with patch.object(projection, "BASELINE", self.baseline):
            projection.home_text_baseline(write=value)
            self.assertEqual(projection.home_text_baseline(), value)
            with self.assertRaises(FileExistsError):
                projection.home_text_baseline(write=value)
            private_file = self.baseline.parent / projection.HOME_TEXT_BASELINE
            private_file.unlink()
            target = self.root / "unrelated"
            target.write_bytes(b"unchanged")
            private_file.symlink_to(target)
            with self.assertRaises(RuntimeError):
                projection.home_text_baseline()
            with self.assertRaises(FileExistsError):
                projection.home_text_baseline(write=value)
            self.assertEqual(target.read_bytes(), b"unchanged")

    def test_home_baseline_rejects_tampered_shape_permissions_and_hardlink(self) -> None:
        value = self._home_baseline()
        private_file = self.baseline.parent / projection.HOME_TEXT_BASELINE
        with patch.object(projection, "BASELINE", self.baseline):
            projection.home_text_baseline(write=value)
            for raw in (
                json.dumps(value).encode(),
                projection.canonical({**value, "extra": True}) + b"\n",
                b'[]\n',
                b'x' * (5 * 1024 * 1024 + 1),
            ):
                with self.subTest(bytes=len(raw)):
                    private_file.write_bytes(raw)
                    with self.assertRaises((RuntimeError, json.JSONDecodeError)):
                        projection.home_text_baseline()
            private_file.write_bytes(projection.canonical(value) + b"\n")
            private_file.chmod(0o644)
            with self.assertRaises(RuntimeError):
                projection.home_text_baseline()
            private_file.chmod(0o600)
            os.link(private_file, self.root / "unexpected-hardlink")
            with self.assertRaises(RuntimeError):
                projection.home_text_baseline()

    def test_exact60_copy_and_full_inventory_drift(self) -> None:
        base_payload = b"base"
        base_path = self.restore / "img" / str(uuid.uuid4()) / "main.webp"
        base_path.parent.mkdir()
        base_path.write_bytes(base_payload)
        base_row = {
            "path": base_path.relative_to(self.restore).as_posix(),
            "bytes": len(base_payload),
            "sha256": hashlib.sha256(base_payload).hexdigest(),
        }
        (self.authority / "media-inventory.json").write_text(
            json.dumps([base_row], separators=(",", ":")), encoding="utf-8"
        )
        rows = []
        added_bytes = 0
        for index in range(60):
            payload = f"payload-{index}".encode()
            item = row(index, payload)
            path = self.source.joinpath(*Path(str(item["source_path"])).parts)
            path.write_bytes(payload)
            rows.append(item)
            added_bytes += len(payload)
        with (
            patch.object(projection, "PROJECT", self.source),
            patch.object(projection, "RESTORED_MEDIA", self.restore),
            patch.object(projection, "BASE_INVENTORY", self.authority / "media-inventory.json"),
            patch.object(projection, "EXPECTED_BASE_FILES", 1),
            patch.object(projection, "EXPECTED_ADDED_FILES", 60),
            patch.object(projection, "EXPECTED_BASE_BYTES", len(base_payload)),
            patch.object(projection, "EXPECTED_ADDED_BYTES", added_bytes),
        ):
            projection.copy_files(tuple(rows))
            files, byte_count, digest = projection.verify_files(tuple(rows))
            self.assertEqual((files, byte_count), (61, len(base_payload) + added_bytes))
            self.assertRegex(digest, r"^[0-9a-f]{64}$")
            base_path.write_bytes(b"drift")
            with self.assertRaisesRegex(RuntimeError, "R7_OWNER_PROJECTION_UNAVAILABLE"):
                projection.verify_files(tuple(rows))

    def test_existing_destination_and_symlink_fail_closed(self) -> None:
        payload = b"payload"
        item = row(0, payload)
        source_path = self.source.joinpath(*Path(str(item["source_path"])).parts)
        source_path.write_bytes(payload)
        with (
            patch.object(projection, "PROJECT", self.source),
            patch.object(projection, "RESTORED_MEDIA", self.restore),
        ):
            projection.copy_files((item,))
            with self.assertRaisesRegex(RuntimeError, "R7_OWNER_PROJECTION_UNAVAILABLE"):
                projection.copy_files((item,))
        source_path.unlink()
        source_path.symlink_to(self.root / "outside.webp")
        with patch.object(projection, "PROJECT", self.source):
            with self.assertRaisesRegex(RuntimeError, "R7_OWNER_PROJECTION_UNAVAILABLE"):
                projection.checked_source(item)

    def test_baseline_is_canonical_exclusive_and_drift_visible(self) -> None:
        value = {
            "schema": "estakada.r7-owner-projection-baseline-v4",
            "site_logo": self.logo_baseline(),
            "map019_infographic_preserved": False,
            "pages": {
                str(uuid.uuid4()): {
                    "kind": "service_detail",
                    "untouched_sha256": "a" * 64,
                    "projected_current_sha256": "b" * 64,
                }
                for _ in range(58)
            },
        }
        with patch.object(projection, "BASELINE", self.baseline):
            projection.write_baseline(value)
            self.assertEqual(projection.read_baseline(), value)
            with self.assertRaisesRegex(RuntimeError, "R7_OWNER_PROJECTION_UNAVAILABLE"):
                projection.write_baseline(value)
            self.baseline.write_bytes(projection.canonical({**value, "schema": "estakada.r7-owner-projection-baseline-v2"}) + b"\n")
            with self.assertRaisesRegex(RuntimeError, "R7_OWNER_PROJECTION_UNAVAILABLE"):
                projection.read_baseline()
            self.baseline.write_text("{}\n", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "R7_OWNER_PROJECTION_UNAVAILABLE"):
                projection.read_baseline()

    def test_ids_and_storage_keys_are_deterministic(self) -> None:
        payload = b"payload"
        item = row(0, payload)
        self.assertEqual(
            projection.storage_key(item),
            f"img/{item['asset_id']}/main.webp",
        )
        self.assertEqual(projection.usage_id(item), projection.usage_id(dict(item)))
        self.assertEqual(
            projection.usage_id(item),
            uuid.uuid5(projection.USAGE_NAMESPACE, f"hero:{item['page_id']}:{item['asset_id']}"),
        )
        body = {**item, "slot": "body", "position": 1}
        self.assertEqual(
            projection.usage_id(body),
            uuid.uuid5(projection.USAGE_NAMESPACE, f"body:{item['page_id']}:{item['asset_id']}"),
        )
        self.assertNotEqual(projection.usage_id(body), projection.usage_id(item))
        for invalid in ({**item, "slot": "works"}, {**item, "position": 1}, {**body, "position": 2}):
            with self.assertRaisesRegex(RuntimeError, "R7_OWNER_PROJECTION_UNAVAILABLE"):
                projection.usage_id(invalid)

    def test_source_and_harness_retain_closed_contracts(self) -> None:
        helper = Path(projection.__file__).read_text(encoding="utf-8")
        harness_path = Path(os.environ["R7_OWNER_PROJECTION_HARNESS"])
        harness = harness_path.read_text(encoding="utf-8")
        for token in (
            "transaction.atomic()",
            'content.save(update_fields=("current_payload", "current_hash"))',
            "select_for_update()",
            'content_queryset = PageContent.objects.select_related("page")',
            "if apply:\n            content_queryset = content_queryset.select_for_update()",
            "write_baseline",
            "untouched_digest",
            'baseline_row["projected_current_sha256"] != content.current_hash',
            "INFOGRAPHIC_ASSET_ID",
            '"map019_infographic_preserved": map019_infographic_preserved',
            'if baseline["map019_infographic_preserved"]:',
            "elif infographic_usage.exists():",
            "expected_map019_body",
            'position=2',
            'slot=str(row["slot"])',
            'position=int(row["position"])',
            "database_rollback_probe",
        ):
            self.assertIn(token, helper)
        self.assertIn("$restoredMediaMount += ',readonly'", harness)
        self.assertIn("$projectionAuthorityMount += ',readonly'", harness)
        self.assertIn("owner-projection-post-verify", harness)
        self.assertIn("owner-projection-probe", harness)
        self.assertIn("assets=61 files=61 usages=60 site_logos=1", harness)
        self.assertIn("$projection.files -ne 326", harness)
        self.assertIn("$projection.bytes -ne 59529195", harness)
        for token in ("replace_site_logo_usage", "settings_query.select_for_update()",
                      'settings.save(update_fields=("logo_asset", "settings_generation"))',
                      '"site_settings": list(SiteSettings.objects', '"site_usages": list(AssetUsage.objects',
                      "site_logo_projection(settings, baseline[\"site_logo\"], apply=True)"):
            self.assertIn(token, helper)

    def test_owner_capture_clone_precedes_generation_and_cleans_exactly(self) -> None:
        harness_path = Path(os.environ["R7_OWNER_PROJECTION_HARNESS"])
        harness = harness_path.read_text(encoding="utf-8")
        ordered = (
            "owner-capture-source-guard-before",
            "New-CaptureCloneDatabase",
            "Invoke-CaptureCloneMigration",
            "Assert-CaptureCloneMigrationState",
            "$captureDatabase = $captureCloneDatabase",
            "$captureLine = Invoke-AppHelper",
            "owner-capture-source-guard-after",
            "Complete-OwnerSourceGuardAfter",
            "owner-capture-clone-drop",
            "Remove-CaptureCloneDatabase",
        )
        cursor = harness.index("owner-capture-source-guard-before")
        for token in ordered:
            cursor = harness.index(token, cursor) + len(token)
        for token in (
            "estakada.r7-owner-capture:",
            "shobj_description",
            "R7_OWNER_CAPTURE_CLONE_OWNERSHIP_UNCERTAIN",
            "R7_OWNER_CAPTURE_MIGRATION_OWNERSHIP_UNCERTAIN",
            "service_requests_servicerequestdeletionprojection",
            "Assert-FileEqual (Join-Path $sourceGuardBefore 'source-guard.json')",
            "$sourceGuardAfterAttempted = $false",
            "if ($OwnerInteractivePreview -and $sourceGuardBeforeComplete -and !$sourceGuardAfterComplete)",
            "Wait-CaptureCloneZeroClients\n    Assert-CaptureCloneOwned\n    Invoke-Docker @('exec', '--user', 'postgres', $dbContainer, 'dropdb'",
            "if ($captureMigrationMayExist)",
            "if ($captureCloneMayExist)",
            "$dbStartMayHaveOccurred",
            "Invoke-DockerBounded",
            "Wait-DatabaseReady",
            "Restore-DatabaseBitmap",
            "[string]$db.State.Status -cne 'exited'",
            "Invoke-RetainedPreviewRecovery",
            "RecoverPreviewNetworkId",
            "R7_OWNER_PREVIEW_RECOVERY_PASS containers=0 networks=0 database=0 staging=0 lock=0 bitmap=exact",
        ):
            self.assertIn(token, harness)

    def test_diagnostic_stage_is_closed_and_preserved(self) -> None:
        projection.set_stage("DB_CONTENT_PRESTATE")
        with self.assertRaisesRegex(
            RuntimeError, "R7_OWNER_PROJECTION_DB_CONTENT_PRESTATE_UNAVAILABLE"
        ):
            projection.fail()
        with self.assertRaisesRegex(
            RuntimeError, "R7_OWNER_PROJECTION_DIAGNOSTIC_UNAVAILABLE"
        ):
            projection.set_stage("bad-stage")
        with self.assertRaisesRegex(
            RuntimeError, "R7_OWNER_PROJECTION_DIAGNOSTIC_UNAVAILABLE"
        ):
            projection.set_stage("UNKNOWN_STAGE")
        projection.set_stage("UNAVAILABLE")
        self.assertEqual(
            projection.normalized_failure(
                RuntimeError("R7_OWNER_PROJECTION_UNKNOWN_STAGE_UNAVAILABLE")
            ),
            "R7_OWNER_PROJECTION_UNAVAILABLE",
        )

    def test_logo_baseline_is_closed_and_rejects_wrong_identity_generation_or_metadata(self):
        baseline = self.logo_baseline()
        projection.validate_logo_baseline(baseline)
        for change in (
            {"new_asset_id": str(uuid.uuid4())}, {"new_file_id": str(uuid.uuid4())},
            {"new_sha256": "0" * 64}, {"new_bytes": 12312}, {"new_bytes": True},
            {"old_generation": 0}, {"old_generation": True}, {"old_generation": 9223372036854775807},
            {"old_logo_id": projection.LOGO_ASSET_ID}, {"settings_id": "not-a-uuid"},
            {"old_logo_metadata_sha256": "g" * 64}, {"extra": "forbidden"},
        ):
            with self.subTest(change=change):
                with self.assertRaisesRegex(RuntimeError, "R7_OWNER_PROJECTION_UNAVAILABLE"):
                    projection.validate_logo_baseline({**baseline, **change})
        incomplete = dict(baseline)
        del incomplete["old_logo_id"]
        with self.assertRaisesRegex(RuntimeError, "R7_OWNER_PROJECTION_UNAVAILABLE"):
            projection.validate_logo_baseline(incomplete)

    def test_approved_svg_copy_uses_app_source_exact_bytes_and_never_overwrites(self):
        payload = b'<svg xmlns="http://www.w3.org/2000/svg"></svg>'
        approved = projection.logo_row()
        self.assertEqual((approved["byte_size"], approved["sha256"]),
                         (12313, "c486d09a70cb484dd42aabf9675c3d3bd160a57cd5ac41766c9e04aec580a153"))
        item = {**approved, "byte_size": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}
        source = self.root / "app"
        path = source.joinpath(*Path(str(item["source_path"])).parts)
        path.parent.mkdir(parents=True)
        path.write_bytes(payload)
        with (patch.object(projection, "LOGO_PROJECT", source),
              patch.object(projection, "logo_row", return_value=item),
              patch.object(projection, "RESTORED_MEDIA", self.restore)):
            self.assertEqual(projection.storage_key(item), f'img/{approved["asset_id"]}/main.svg')
            projection.copy_files((item,))
            destination = self.restore / projection.storage_key(item)
            self.assertEqual(destination.read_bytes(), payload)
            with self.assertRaisesRegex(RuntimeError, "R7_OWNER_PROJECTION_UNAVAILABLE"):
                projection.copy_files((item,))
            self.assertEqual(destination.read_bytes(), payload)
            with self.assertRaisesRegex(RuntimeError, "R7_OWNER_PROJECTION_UNAVAILABLE"):
                projection.storage_key({**item, "sha256": "0" * 64})
            path.write_bytes(b"drift")
            # Fail at the source check before attempting an existing destination.
            with self.assertRaisesRegex(RuntimeError, "R7_OWNER_PROJECTION_UNAVAILABLE"):
                projection.copy_files((item,))
            self.assertEqual(destination.read_bytes(), payload)


if __name__ == "__main__":
    stream = io.StringIO()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ProjectionFilesystemTests)
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)
    if not result.wasSuccessful() or result.testsRun != 11:
        raise RuntimeError("R7_OWNER_PROJECTION_TESTS_UNAVAILABLE")
    print("R7_OWNER_PROJECTION_TESTS_OK cases=11")
