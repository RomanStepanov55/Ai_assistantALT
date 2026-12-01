from brain.cycle_kernel import CycleKernel
from brain.cognitive_state_manager import CognitiveStateManager


def test_kernel_exposes_integrity_audit_read_only():
    state=CognitiveStateManager.create("c1","test goal")
    kernel=CycleKernel(state)
    scheduler={}
    report=kernel.audit_integrity(scheduler)
    assert report.consistent
    assert scheduler=={}
    assert state.status.value=="CREATED"
