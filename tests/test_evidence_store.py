import unittest
from brain.contracts import EvidenceRecord, EvidenceStatus
from brain.evidence_store import EvidenceStore, EvidenceConflict


class TestEvidenceStore(unittest.TestCase):
    def setUp(self):
        self.store = EvidenceStore()
        self.store.add(EvidenceRecord("e1", "source", excerpt="text"))

    def test_duplicate_rejected(self):
        with self.assertRaises(EvidenceConflict):
            self.store.add(EvidenceRecord("e1", "another source"))

    def test_defensive_copy(self):
        record = self.store.get("e1")
        record.metadata["external"] = True
        self.assertNotIn("external", self.store.get("e1").metadata)

    def test_status_filter_and_update(self):
        self.store.update_status("e1", EvidenceStatus.SUPPORTED)
        self.assertEqual(len(self.store.list_records(status="SUPPORTED")), 1)
        self.assertEqual(len(self.store.list_records(status="EXPIRED")), 0)

    def test_refs(self):
        self.assertTrue(self.store.validate_refs(["e1"]))
        self.assertFalse(self.store.validate_refs(["missing"]))

    def test_snapshot_round_trip(self):
        restored = EvidenceStore.from_snapshot(self.store.snapshot())
        self.assertEqual(restored.get("e1").source, "source")

    def test_bad_snapshot_key_rejected(self):
        with self.assertRaises(ValueError):
            EvidenceStore.from_snapshot({"wrong": {"evidence_id": "e1", "source": "s"}})


if __name__ == "__main__":
    unittest.main()
