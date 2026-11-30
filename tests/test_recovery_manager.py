import os, tempfile, unittest
from brain.contracts import CycleCheckpoint, CycleStatus
from brain.local_event_store import LocalEventStore
from brain.recovery_manager import RecoveryManager, ReplayError


class TestRecoveryManager(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.store=LocalEventStore(os.path.join(self.temp.name,"db.sqlite"))
        self.cp=CycleCheckpoint("c",CycleStatus.CREATED,goal="g").to_dict()
        self.store.save_checkpoint("c",self.cp)
    def tearDown(self):
        self.store.close(); self.temp.cleanup()
    def test_replay_state_patch(self):
        self.store.append("c","state_patch",{"patch":{"x":1}})
        result=RecoveryManager().recover(self.store,"c")
        self.assertEqual(result["checkpoint"].state,{"x":1})
        self.assertEqual(result["replayed_events"],1)
    def test_unknown_event_fails_closed(self):
        self.store.append("c","execute_external",{"operation":"do"})
        with self.assertRaises(ReplayError): RecoveryManager().recover(self.store,"c")
    def test_cycle_mismatch_fails(self):
        self.store.save_checkpoint("c",dict(self.cp,cycle_id="other"))
        with self.assertRaises(ReplayError): RecoveryManager().recover(self.store,"c")
    def test_steps_validated(self):
        self.store.append("c","steps_updated",{"completed":["a"],"pending":["a"]})
        with self.assertRaises(ValueError): RecoveryManager().recover(self.store,"c")
    def test_execution_requires_reconciliation(self):
        self.store.append("c","lifecycle_transition",{"target":"UNDERSTANDING"})
        self.store.append("c","lifecycle_transition",{"target":"RETRIEVING"})
        self.store.append("c","lifecycle_transition",{"target":"REASONING"})
        self.store.append("c","lifecycle_transition",{"target":"PLANNING"})
        self.store.append("c","lifecycle_transition",{"target":"EXECUTING"})
        result=RecoveryManager().recover(self.store,"c")
        self.assertTrue(result["needs_reconciliation"])


if __name__=="__main__": unittest.main()
