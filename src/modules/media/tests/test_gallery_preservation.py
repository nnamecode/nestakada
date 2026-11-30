from __future__ import annotations

import uuid

from django.test import TestCase

from ..api import MediaUsageError, replace_page_usages
from ..models import Asset, AssetFile, AssetPurpose, AssetState, AssetUsage, FileKind, MediaType, UsageScope


class GalleryPreservationTests(TestCase):
    def setUp(self) -> None:
        self.page_id = uuid.uuid4()
        self.originals = [self._asset(AssetPurpose.GALLERY_ORIGINAL) for _ in range(4)]
        self.content = [self._asset(AssetPurpose.CONTENT) for _ in range(3)]
        self.current = {"works": [str(asset.id) for asset in self.originals[:2]],
                        "hero": [str(self.content[0].id)]}
        self.previous = {"works": [str(self.originals[2].id)], "hero": [str(self.content[1].id)]}
        self._seed()

    def _asset(self, purpose: str) -> Asset:
        asset = Asset.objects.create(purpose=purpose, state=AssetState.READY, source_sha256="a" * 64)
        gallery = purpose == AssetPurpose.GALLERY_ORIGINAL
        segment = "legacy-public" if gallery else "main"
        AssetFile.objects.create(
            asset=asset, kind=FileKind.LEGACY_PUBLIC if gallery else FileKind.MAIN,
            storage_key=f"img/{asset.id}/{segment}.webp", sha256="b" * 64,
            byte_size=1024, mime_type=MediaType.WEBP, width=800, height=600,
        )
        return asset

    def _seed(self) -> None:
        AssetUsage.objects.filter(target_uuid=self.page_id).delete()
        for scope, media in ((UsageScope.PAGE_CURRENT, self.current),
                             (UsageScope.PAGE_PREVIOUS, self.previous)):
            for slot, values in media.items():
                for position, asset_id in enumerate(values):
                    AssetUsage.objects.create(
                        asset_id=asset_id, target_uuid=self.page_id,
                        scope=scope, slot=slot, position=position,
                    )

    def _state(self):
        return (
            list(AssetUsage.objects.order_by("id").values()),
            list(Asset.objects.order_by("id").values()),
            list(AssetFile.objects.order_by("id").values()),
        )

    def _replace(self, current=None, previous=None, **kwargs) -> None:
        replace_page_usages(
            page_id=self.page_id,
            current=self.current if current is None else current,
            previous=self.previous if previous is None else previous,
            **kwargs,
        )

    def _reject(self, **kwargs) -> None:
        before = self._state()
        with self.assertRaises(MediaUsageError):
            self._replace(**kwargs)
        self.assertEqual(self._state(), before)

    def test_save_and_undo_rotate_only_scope_and_keep_files_and_foreign_usage(self) -> None:
        foreign_page = uuid.uuid4()
        foreign_usage = AssetUsage.objects.create(
            asset=self.originals[0], target_uuid=foreign_page,
            scope=UsageScope.PAGE_CURRENT, slot="works", position=0,
        )
        foreign_before = AssetUsage.objects.filter(pk=foreign_usage.id).values().get()
        assets_before = list(Asset.objects.order_by("id").values())
        files_before = list(AssetFile.objects.order_by("id").values())
        new_current = self.current | {"hero": [str(self.content[2].id)]}
        self._replace(current=new_current, previous=self.current,
                      expected_current=self.current, expected_previous=self.previous)
        self._replace(current=self.current, previous=new_current,
                      expected_current=new_current, expected_previous=self.current)
        actual = set(AssetUsage.objects.filter(target_uuid=self.page_id).values_list(
            "scope", "slot", "position", "asset_id"))
        expected = {(scope, slot, position, uuid.UUID(value))
                    for scope, media in ((UsageScope.PAGE_CURRENT, self.current),
                                         (UsageScope.PAGE_PREVIOUS, new_current))
                    for slot, values in media.items() for position, value in enumerate(values)}
        self.assertEqual(actual, expected)
        self.assertEqual(AssetUsage.objects.filter(pk=foreign_usage.id).values().get(), foreign_before)
        self.assertEqual(list(Asset.objects.order_by("id").values()), assets_before)
        self.assertEqual(list(AssetFile.objects.order_by("id").values()), files_before)

    def test_gallery_without_both_prior_maps_has_no_preservation_authority(self) -> None:
        self._reject()
        self._reject(expected_current=self.current)
        self._reject(expected_previous=self.previous)

    def test_new_gallery_uuid_position_and_slot_are_rejected(self) -> None:
        changed = (
            self.current | {"works": [str(self.originals[3].id), str(self.originals[1].id)]},
            self.current | {"works": list(reversed(self.current["works"]))},
            {"hero": [str(self.originals[0].id)], "works": [str(self.originals[1].id)]},
        )
        for current in changed:
            with self.subTest(current=current):
                self._reject(current=current, expected_current=self.current, expected_previous=self.previous)

    def test_corrupt_extra_missing_slot_and_position_usage_cannot_authorize_gallery(self) -> None:
        for corruption in ("extra", "missing", "slot", "position"):
            with self.subTest(corruption=corruption):
                self._seed()
                row = AssetUsage.objects.get(target_uuid=self.page_id, scope=UsageScope.PAGE_CURRENT,
                                             slot="works", position=0)
                if corruption == "extra":
                    AssetUsage.objects.create(
                        asset=self.originals[3], target_uuid=self.page_id,
                        scope=UsageScope.PAGE_CURRENT, slot="extra", position=0,
                    )
                elif corruption == "missing":
                    row.delete()
                else:
                    AssetUsage.objects.filter(pk=row.id).update(**{corruption: "wrong" if corruption == "slot" else 9})
                self._reject(expected_current=self.current, expected_previous=self.previous)

    def test_staged_original_is_rejected_without_writes(self) -> None:
        Asset.objects.filter(pk=self.originals[0].id).update(state=AssetState.STAGED)
        self._reject(expected_current=self.current, expected_previous=self.previous)

    def test_content_only_replacement_keeps_existing_contract_without_prior_maps(self) -> None:
        target = uuid.uuid4()
        # Historical CONTENT-only commands may establish a projection from content.
        replace_page_usages(
            page_id=target, current={"hero": [str(self.content[0].id)]},
            previous={"hero": [str(self.content[1].id)]},
        )
        self.assertEqual(set(AssetUsage.objects.filter(target_uuid=target).values_list("scope", "asset_id")), {
            (UsageScope.PAGE_CURRENT, self.content[0].id),
            (UsageScope.PAGE_PREVIOUS, self.content[1].id),
        })

    def test_site_asset_stays_forbidden_even_if_prior_usage_exists(self) -> None:
        site_asset = self._asset(AssetPurpose.SITE_ASSET)
        self._reject(current={"hero": [str(site_asset.id)]},
                     expected_current=self.current, expected_previous=self.previous)
