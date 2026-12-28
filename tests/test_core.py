import copy
import json
import unittest
from pathlib import Path
from cloudops.core import (normalize, classify, record_for, fingerprint, ValidationError,
                           validate_id, validate_service, limit_value)

FIXTURES = json.loads(Path("sample_data/events.json").read_text())

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.event = copy.deepcopy(FIXTURES[0])

    def test_valid_event(self):
        self.assertEqual(normalize(self.event)["observed_at"], "2026-01-01T12:01:00.000000Z")

    def test_timezone_normalized(self):
        self.event["observed_at"] = "2026-01-01T07:01:00-05:00"
        self.assertEqual(normalize(self.event), normalize(FIXTURES[0]))

    def test_timestamp_without_timezone_rejected(self):
        self.event["observed_at"] = "2026-01-01T12:00:00"
        with self.assertRaises(ValidationError): normalize(self.event)

    def test_bad_uuid(self):
        with self.assertRaises(ValidationError): validate_id("invalid")

    def test_unknown_extra_field(self):
        self.event["secret"] = "not-allowed"
        with self.assertRaises(ValidationError): normalize(self.event)

    def test_missing_field(self):
        del self.event["status"]
        with self.assertRaises(ValidationError): normalize(self.event)

    def test_bad_status(self):
        self.event["status"] = "offline"
        with self.assertRaises(ValidationError): normalize(self.event)

    def test_bool_and_invalid_latency_rejected(self):
        for value in (True, -1, 600001, 1.5, "10"):
            self.event["latency_ms"] = value
            with self.subTest(value=value), self.assertRaises(ValidationError): normalize(self.event)

    def test_bad_service_and_region(self):
        with self.assertRaises(ValidationError): validate_service("Bad/name")
        self.event["region"] = "not-a-region"
        with self.assertRaises(ValidationError): normalize(self.event)

    def test_classification_boundaries(self):
        for status, ms, expected in [("healthy",399,"info"),("healthy",400,"warning"),
                                      ("healthy",999,"warning"),("healthy",1000,"high"),
                                      ("degraded",5,"high"),("down",0,"critical")]:
            self.event.update(status=status, latency_ms=ms)
            with self.subTest(status=status,ms=ms): self.assertEqual(classify(normalize(self.event)),expected)

    def test_fingerprint_order_and_zone_independent(self):
        rev = dict(reversed(list(self.event.items())))
        rev["observed_at"] = "2026-01-01T07:01:00-05:00"
        self.assertEqual(fingerprint(normalize(self.event)), fingerprint(normalize(rev)))

    def test_changed_contents_change_fingerprint(self):
        rev = dict(self.event, latency_ms=999)
        self.assertNotEqual(record_for(self.event)["fingerprint"], record_for(rev)["fingerprint"])

    def test_limit_boundary(self):
        self.assertEqual(limit_value("100"),100)
        for bad in [0,101,"x","1.2"]:
            with self.assertRaises(ValidationError): limit_value(bad)
