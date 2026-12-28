"""Synthetic fixtures only. Run via unittest discovery in tools/."""
import json
import struct
import tempfile
import unittest
from pathlib import Path

from audit300 import audit, ownership, parse300


def sample():
    fields = struct.pack(">IIBII2IH", 0, 42, 3, 100, 2, 7, 8, 3)
    tail = struct.pack(">x5I2xI", 9, 10, 0, 11, 0, 1)
    return fields + b"abc" + tail + bytes(14 + 56)


def parent():
    return bytes(30) + struct.pack(">11I", 1, 10, 2, 9, 11, 1, 12, 0, 0, 0, 0)


class AuditTest(unittest.TestCase):
    def test_variable_fields(self):
        row = parse300(sample() + bytes(7))
        self.assertEqual((row["params"], row["label"], row["extra_bytes"]), ((7, 8), "abc", 7))

    def test_short_data(self):
        for length in range(len(sample())):
            with self.assertRaises(ValueError):
                parse300(sample()[:length])

    def test_duplicate_parent(self):
        with self.assertRaises(ValueError):
            ownership([(42, parent()), (43, parent())])

    def test_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for pair, key, body in [(270, 42, parent()), (300, 12, sample()),
                                    (301, 9, struct.pack(">II", 0, 42)),
                                    (299, 10, struct.pack(">II", 0, 43))]:
                path = folder / f"pair{pair}_raw_records.json"
                path.write_text(json.dumps([dict(id=key, body=body.hex())]), encoding="utf-8")
            result = audit(folder)
            self.assertNotIn("labels", result)
            self.assertEqual(result["checks"]["primary301_same_parent"], 1)
            self.assertEqual(result["checks"]["optional299_ownership_mismatch"], 1)
            self.assertEqual(result["checks"]["secondary301_missing"], 1)
            self.assertEqual(audit(folder, True)["labels"], [[12, 3, "abc"]])
