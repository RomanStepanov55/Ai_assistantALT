import pytest
from brain.agent_protocol import AgentDescriptor, AgentRegistry, validate_agent_result, normalize_failure
from brain.contracts import AgentResult, Claim


def test_registry_registration_and_capability_lookup():
    r=AgentRegistry()
    r.register(AgentDescriptor("research","Research",("web","analysis")))
    r.register(AgentDescriptor("critic","Critic",("analysis",),enabled=False))
    assert [a.agent_id for a in r.capable("analysis")]==["research"]
    with pytest.raises(ValueError): r.register(AgentDescriptor("research","duplicate"))


def test_descriptor_validates_fields_and_deduplicates_capabilities():
    a=AgentDescriptor("x","role",("z","z","a"))
    assert a.capabilities==("a","z")
    with pytest.raises(ValueError): AgentDescriptor("","role")
    with pytest.raises(ValueError): AgentDescriptor("x","role",max_concurrent_tasks=0)


def test_result_matches_identity_and_status():
    a=AgentDescriptor("r","research",("research",))
    result=AgentResult("r","t","success",claims=[Claim("claim")])
    assert validate_agent_result(result,expected_task_id="t",registered_agent=a).valid
    assert not validate_agent_result(result,expected_task_id="other").valid


def test_failure_result_requires_error():
    result=AgentResult("r","t","failed")
    assert not validate_agent_result(result).valid
    assert normalize_failure("r","t","timeout").errors==["timeout"]


def test_unknown_status_rejected():
    assert not validate_agent_result(AgentResult("a","t","maybe")).valid
