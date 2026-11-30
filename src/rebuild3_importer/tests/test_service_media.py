import copy
from unittest import TestCase
from unittest.mock import patch

from rebuild3_importer import service_media
from rebuild3_importer.errors import ManifestError
from rebuild3_importer.service_media import (
    INFOGRAPHIC_ASSET_ID,
    MAP019_PAGE_ID,
    bind_service_media,
    service_body_media_rows,
    service_media_by_pair,
    service_media_by_page,
    service_media_rows,
    service_projection_media_rows,
)


class ServiceMediaAuthorityTests(TestCase):
    def payload(self, *, hero=None, body=None):
        return {"fields": {"media": {"hero": hero, "body": [] if body is None else body}}}

    def test_exact58_ids_and_map019_supports_closed_null_or_infographic_prestates(self):
        rows = service_media_rows()
        self.assertEqual(len(rows), 58)
        self.assertIn("MAP-115", {row["map_id"] for row in rows})
        body_ids = [row["asset_id"] for row in service_body_media_rows()]

        source = self.payload(hero=INFOGRAPHIC_ASSET_ID)
        result = bind_service_media(source, MAP019_PAGE_ID)
        self.assertEqual(source["fields"]["media"]["hero"], INFOGRAPHIC_ASSET_ID)
        self.assertEqual(
            result["fields"]["media"],
            {
                "hero": service_media_by_page()[MAP019_PAGE_ID]["asset_id"],
                "body": body_ids + [INFOGRAPHIC_ASSET_ID],
            },
        )
        null_source = self.payload(hero=None)
        null_result = bind_service_media(null_source, MAP019_PAGE_ID)
        self.assertIsNone(null_source["fields"]["media"]["hero"])
        self.assertEqual(
            null_result["fields"]["media"],
            {
                "hero": service_media_by_page()[MAP019_PAGE_ID]["asset_id"],
                "body": body_ids,
            },
        )

    def test_approved_before_after_pair_has_closed_order_and_distinct_projection_roles(self):
        body = service_body_media_rows()
        self.assertEqual(
            [(row["asset_id"], row["file_id"], row["slot"], row["position"]) for row in body],
            [
                ("a316c25c-7bda-54ce-8bdc-03fab360a37a", "24609a3c-d0f0-5211-a8a1-6f42c80bd302", "body", 0),
                ("ad7e0feb-0144-539d-86a7-4830ee276a2c", "5bc1cb43-bdf5-5be7-ba79-8d35d896f4bc", "body", 1),
            ],
        )
        self.assertEqual({row["page_id"] for row in body}, {MAP019_PAGE_ID})
        self.assertEqual(sum(row["byte_size"] for row in body), 318_372)
        all_rows = service_projection_media_rows()
        self.assertEqual((len(all_rows), len(service_media_by_pair())), (60, 60))
        self.assertEqual(len({row["page_id"] for row in all_rows}), 58)
        self.assertEqual(sum(row["byte_size"] for row in all_rows), 10_849_850)
        self.assertEqual(
            [{key: value for key, value in row.items() if key not in {"slot", "position"}}
             for row in all_rows if row["slot"] == "hero"],
            list(service_media_rows()),
        )
        for row in all_rows:
            self.assertEqual(service_media_by_pair()[(row["sha256"], row["byte_size"])], row)

    def test_before_after_authority_rejects_missing_duplicate_reordered_or_malformed_rows(self):
        rows = service_media._BODY_ROWS
        invalid = (
            (), rows[:1], rows + rows[:1], (rows[0], rows[0]), tuple(reversed(rows)),
            ((rows[0][0], 0, rows[0][2], rows[0][3]), rows[1]),
            ((rows[0][0], rows[0][1], "g" * 64, rows[0][3]), rows[1]),
        )
        for candidate in invalid:
            with self.subTest(candidate=candidate):
                with patch.object(service_media, "_BODY_ROWS", candidate):
                    with self.assertRaisesRegex(ManifestError, "service-body-media-authority"):
                        service_body_media_rows()

    def test_unexpected_prior_media_fails_closed(self):
        other_page = next(row["page_id"] for row in service_media_rows() if row["page_id"] != MAP019_PAGE_ID)
        cases = (
            (other_page, self.payload(hero="00000000-0000-4000-8000-000000000001")),
            (MAP019_PAGE_ID, self.payload(hero="00000000-0000-4000-8000-000000000001")),
            (MAP019_PAGE_ID, self.payload(hero=[])),
            (MAP019_PAGE_ID, self.payload(hero=None, body=[INFOGRAPHIC_ASSET_ID])),
            (MAP019_PAGE_ID, self.payload(hero=INFOGRAPHIC_ASSET_ID, body=[INFOGRAPHIC_ASSET_ID])),
            (MAP019_PAGE_ID, self.payload(hero=None, body=[row["asset_id"] for row in service_body_media_rows()])),
        )
        for page_id, payload in cases:
            with self.subTest(page_id=page_id, payload=copy.deepcopy(payload)):
                before = copy.deepcopy(payload)
                with self.assertRaisesRegex(ManifestError, "service-media-payload"):
                    bind_service_media(payload, page_id)
                self.assertEqual(payload, before)
