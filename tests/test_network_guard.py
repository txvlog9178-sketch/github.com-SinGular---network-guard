"""网御·星盾 核心业务单元测试。

覆盖：场景完整性、DAG 7 步闭环、三级回溯、结构化 solution、
成功率口径、数字孪生动态判定、干预驱动决策、因果图谱、规则匹配。
所有用例只依赖标准库，可在 CI 中零第三方依赖运行（仅需 pytest）。
"""

import pytest

from app.network_guard.orchestrator import NetworkGuardOrchestrator
from app.network_guard.rules import NetworkRuleEngine
from app.network_guard.tools import NetworkOpsToolkit
from app.network_guard.twin_engine import NetworkTwinEngine

# 场景 -> (期望回溯次数, 期望"首次修复成功率"提升口径)
SCENARIO_EXPECT = {
    "concert_exit_5g": (0, "+30 个百分点"),
    "core_signaling_storm": (0, "+45 个百分点"),
    "backbone_fiber_cut": (0, "+15 个百分点"),
    "stadium_extreme_congestion": (2, "+55 个百分点"),
}


def _run(scenario, **twin_kwargs):
    toolkit = NetworkOpsToolkit(NetworkTwinEngine(scenario, seed=42, **twin_kwargs))
    return NetworkGuardOrchestrator(toolkit=toolkit).run_demo(scenario)


def test_available_scenarios():
    ids = {s["incident_id"] for s in NetworkGuardOrchestrator().available_scenarios()}
    assert ids == set(SCENARIO_EXPECT)


@pytest.mark.parametrize("scenario,expected", SCENARIO_EXPECT.items())
def test_scenario_closes_loop(scenario, expected):
    expected_backtrack, expected_success = expected
    result = _run(scenario)

    steps = result["plan"]["steps"]
    assert len(steps) == 7, "DAG 应为 7 步"
    assert all(s["status"] == "completed" for s in steps), "所有步骤应完成"

    assert result["backtrack_count"] == expected_backtrack
    assert isinstance(result["solution"], dict) and result["solution"].get("selected")
    assert result["safety"]["real_network_changes"] is False

    metric = next(
        m for m in result["benchmark"]["detailed_metrics"] if m["name"] == "首次修复成功率"
    )
    assert metric["improvement"] == expected_success


def test_intervention_changes_decision():
    base = _run("concert_exit_5g")["solution"]["selected"]
    intervened = _run("concert_exit_5g", intervention={"neighbor_capacity_pct": 40})["solution"]["selected"]
    assert base != intervened, "邻区容量不足时应自动更换策略"


def test_causal_graph_structure():
    cg = _run("concert_exit_5g")["causal_graph"]
    assert cg["total_nodes"] >= 5
    assert cg["root_cause_path"], "应能找到从根因到用户影响的最长因果链"
    assert set(cg["layers"]) == {"root_cause", "network_impact", "service_impact", "user_impact"}


def test_twin_engine_dynamic_judgement():
    engine = NetworkTwinEngine("stadium_extreme_congestion", seed=42)
    # 邻区全部满载 → 纯流量牵引应判定不可行（基于状态而非硬编码）
    verdict = engine.simulate_recovery("traffic_steering_only", "stadium_extreme_congestion")
    assert verdict["approved"] is False


def test_rules_engine_matches():
    engine = NetworkRuleEngine()
    rules = engine.match_rules(
        "concert_exit_5g",
        category="大型活动",
        diagnosis={},
        impact={"affected_users": 12640, "vip_users": 18},
    )
    matched_ids = {r["id"] for r in rules}
    assert "R001" in matched_ids, "大型活动应命中 R001 流量调度规则"
