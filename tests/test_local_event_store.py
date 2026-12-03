import os
import tempfile
import unittest
from brain.local_event_store import LocalEventStore, IntegrityError


class TestLocalEventStore(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp.name, "events.sqlite")
        self.store = LocalEventStore(self.path)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_append_order_and_verify(self):
        a = self.store.append("c1", "started", {"goal": "x"})
        b = self.store.append("c1", "step", {"id": 1})
        self.assertEqual((a["seq"], b["seq"]), (1, 2))
        self.assertTrue(self.store.verify())

    def test_cycle_filter(self):
        self.store.append("a", "event", {})
        self.store.append("b", "event", {})
        self.assertEqual(len(self.store.events(cycle_id="a")), 1)

    def test_checkpoint_roundtrip(self):
        event = self.store.append("c", "started", {"x": 1})
        cp = self.store.save_checkpoint("c", {"state": "ok"})
        self.assertEqual(cp["event_hash"], event["event_hash"])
        self.assertEqual(self.store.load_checkpoint("c")["payload"], {"state": "ok"})

    def test_checkpoint_empty_anchor(self):
        cp = self.store.save_checkpoint("empty", {"state": 1})
        self.assertEqual(cp["seq"], 0)
        self.assertEqual(self.store.load_checkpoint("empty")["payload"], {"state": 1})

    def test_checkpoint_load_verifies_full_journal(self):
        self.store.append("c", "event", {})
        self.store.save_checkpoint("c", {"state": 1})
        self.store._db.execute("UPDATE events SET payload=? WHERE seq=1", ('{"tampered":true}',))
        self.store._db.commit()
        with self.assertRaises(IntegrityError):
            self.store.load_checkpoint("c")

    def test_checkpoint_missing(self):
        self.assertIsNone(self.store.load_checkpoint("missing"))

    def test_explicit_input_validation(self):
        with self.assertRaises(ValueError):
            self.store.append("", "event", {})
        with self.assertRaises(TypeError):
            self.store.append("c", "event", [])

    def test_tampering_detected(self):
        self.store.append("c", "event", {"value": 1})
        self.store._db.execute("UPDATE events SET payload=? WHERE seq=1", ('{"value":2}',))
        self.store._db.commit()
        with self.assertRaises(IntegrityError):
            self.store.verify()

    def test_chain_link_detected(self):
        self.store.append("c", "a", {})
        self.store.append("c", "b", {})
        self.store._db.execute("UPDATE events SET prev_hash=? WHERE seq=2", ("wrong",))
        self.store._db.commit()
        with self.assertRaises(IntegrityError):
            self.store.verify()


    def test_event_cursor_global_and_cycle_scoped(self):
        self.store.append("a", "event", {"n": 1})
        self.store.append("b", "event", {"n": 2})
        self.store.append("a", "event", {"n": 3})
        self.assertEqual([e["seq"] for e in self.store.events(after_seq=1)], [2, 3])
        self.assertEqual([e["seq"] for e in self.store.events(cycle_id="a", after_seq=1)], [3])

    def test_event_cursor_validation(self):
        with self.assertRaises(ValueError):
            self.store.events(after_seq=-1)
        with self.assertRaises(ValueError):
            self.store.events(cycle_id="", after_seq=0)


if __name__ == "__main__":
    unittest.main()
