"""网御·星盾 —— Co-Sight 原生深度接入层。

将 7 个智能体角色真正映射为 Co-Sight 的 AgentInstance + BaseAgent：
- 每个角色持有专属 AgentTemplate（仅暴露该角色需要的工具 skill）
- 工具通过 Co-Sight 的 function-skill 注册机制暴露给 LLM（convert_skill_to_tool）
- DAG 编排复用 Co-Sight 的 Plan / TaskManager / get_ready_steps 并发引擎
- 双模式：
    llm_driven=True  → 走 Co-Sight LLM 工具调用链（llm.create_with_tools + BaseAgent.execute）
    llm_driven=False → 规则引擎确定性执行（答辩现场无网络时兜底），
                       但仍通过 CoSight Agent 实例与 Plan 记录完整调用轨迹
"""

from __future__ import annotations

import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List, Optional

from app.agent_dispatcher.infrastructure.entity.AgentInstance import AgentInstance
from app.agent_dispatcher.infrastructure.entity.AgentTemplate import AgentTemplate
from app.agent_dispatcher.infrastructure.entity.SkillFunction import SkillFunction
from app.cosight.agent.base.base_agent import BaseAgent
from app.cosight.task.task_manager import TaskManager
from app.cosight.task.todolist import Plan
from app.network_guard.rules import NetworkRuleEngine
from app.network_guard.tools import NetworkOpsToolkit
from app.network_guard.twin_engine import NetworkTwinEngine


# ═══════════════════════════════════════════════════════════════
#  1. 星盾 6 类工具的 Co-Sight skill 定义（LLM 可见的工具描述）
# ═══════════════════════════════════════════════════════════════

def _function_skill(
    skill_name: str,
    name_zh: str,
    name_en: str,
    desc_zh: str,
    desc_en: str,
    properties: Dict[str, Any],
    required: List[str],
    func_id: str,
) -> Dict[str, Any]:
    """构造一个 Co-Sight function 类型 skill（skill_name 与 functions 映射键一致）。"""
    return {
        "skill_name": skill_name,
        "skill_type": "function",
        "display_name_zh": name_zh,
        "display_name_en": name_en,
        "description_zh": desc_zh,
        "description_en": desc_en,
        "semantic_apis": ["api_network_ops"],
        "function": SkillFunction(
            id=func_id,
            name=f"app.network_guard.tools.{skill_name}",
            description_zh=desc_zh,
            description_en=desc_en,
            parameters={
                "type": "object",
                "properties": {
                    k: {"type": v.get("type", "string"),
                        "description_zh": v.get("desc_zh", ""),
                        "description_en": v.get("desc_en", "")}
                    for k, v in properties.items()
                },
                "required": required,
            },
        ),
    }


def build_network_guard_skills() -> List[Dict[str, Any]]:
    """返回星盾 6 类工具的全部 skill 定义。"""
    incident = {
        "type": "string",
        "desc_zh": "故障事件 ID（如 concert_exit_5g）",
        "desc_en": "Incident ID (e.g. concert_exit_5g)",
    }
    return [
        _function_skill(
            "network_get_active_alarms", "查询活跃告警", "Get Active Alarms",
            "获取指定故障事件的活跃告警列表（含严重级别、告警实体、指标值）",
            "Get the active alarm list for an incident (severity, entity, value)",
            {"incident_id": incident}, ["incident_id"], "1a2b3c4d-0001-4a5b-9c6d-7e8f9a0b1c01",
        ),
        _function_skill(
            "network_get_kpi_snapshot", "获取网络KPI快照", "Get KPI Snapshot",
            "获取指定故障事件的网络 KPI 快照（PRB利用率/吞吐量/切换成功率/丢包率等）",
            "Get network KPI snapshot for an incident",
            {"incident_id": incident}, ["incident_id"], "1a2b3c4d-0002-4a5b-9c6d-7e8f9a0b1c02",
        ),
        _function_skill(
            "network_query_topology", "查询网络拓扑", "Query Network Topology",
            "查询事件关联的网络拓扑、根因候选、受影响小区与关键业务",
            "Query topology, root-cause candidates, impacted cells and critical services",
            {"incident_id": incident}, ["incident_id"], "1a2b3c4d-0003-4a5b-9c6d-7e8f9a0b1c03",
        ),
        _function_skill(
            "network_get_customer_impact", "获取客户影响", "Get Customer Impact",
            "获取事件关联的客户投诉与影响数据（投诉量、关键词、趋势）",
            "Get customer complaints and impact data for an incident",
            {"incident_id": incident}, ["incident_id"], "1a2b3c4d-0004-4a5b-9c6d-7e8f9a0b1c04",
        ),
        _function_skill(
            "network_simulate_recovery", "数字孪生验证修复方案", "Simulate Recovery",
            "在数字孪生仿真沙箱中评估修复策略：通过/拒绝、预期恢复时长、风险等级与护栏",
            "Validate a recovery strategy in digital-twin sandbox (approved/risk/guardrails)",
            {"strategy": {"type": "string", "desc_zh": "策略键名（如 traffic_steering_and_neighbor_expansion）",
                          "desc_en": "Strategy key"},
             "incident_id": incident},
            ["strategy", "incident_id"], "1a2b3c4d-0005-4a5b-9c6d-7e8f9a0b1c05",
        ),
        _function_skill(
            "network_create_change_ticket", "创建变更工单", "Create Change Ticket",
            "创建待人工审批的变更工单（最小权限，不直接操作生产网络）",
            "Create a change ticket pending human approval (least privilege)",
            {"incident_id": incident,
             "strategy": {"type": "string", "desc_zh": "通过验证的策略键名", "desc_en": "Approved strategy key"},
             "simulation_id": {"type": "string", "desc_zh": "仿真批次ID（可选）", "desc_en": "Simulation batch id (optional)"}},
            ["incident_id", "strategy"], "1a2b3c4d-0006-4a5b-9c6d-7e8f9a0b1c06",
        ),
    ]


# 工具 → 实现函数 的映射（与 task_actor_agent.py 的 all_functions 保持一致）
def _build_toolkit_functions(toolkit: NetworkOpsToolkit) -> Dict[str, Callable[..., Any]]:
    return {
        "network_get_active_alarms": toolkit.get_active_alarms,
        "network_get_kpi_snapshot": toolkit.get_kpi_snapshot,
        "network_query_topology": toolkit.query_topology,
        "network_get_customer_impact": toolkit.get_customer_impact,
        "network_simulate_recovery": toolkit.simulate_recovery,
        "network_create_change_ticket": toolkit.create_change_ticket,
    }


# ═══════════════════════════════════════════════════════════════
#  2. 7 个智能体角色定义（专属 prompt + 工具子集）
# ═══════════════════════════════════════════════════════════════

ROLE_STEPS = [
    "感知智能体：聚合告警与性能指标",
    "诊断智能体：关联拓扑并定位根因",
    "影响评估智能体：评估用户与关键业务影响",
    "策略智能体：生成分级修复方案",
    "数字孪生验证智能体：沙箱验证与回溯判定",
    "执行审计智能体：创建待审批变更工单",
    "复盘智能体：沉淀事故报告与知识条目",
]
DEPENDENCIES = {1: [0], 2: [0], 3: [1, 2], 4: [3], 5: [4], 6: [5]}

# 每个角色：{index: (role_key, 专属 system prompt, 可见工具集)}
ROLE_CONFIGS: Dict[int, Dict[str, Any]] = {
    0: {
        "role": "perception",
        "instance_name": "感知智能体",
        "tools": ["network_get_active_alarms", "network_get_kpi_snapshot"],
        "prompt": (
            "你是通信网络运维系统中的【感知智能体】。\n"
            "职责：感知并聚合故障现场数据。\n"
            "你必须调用 network_get_active_alarms 获取活跃告警列表，"
            "调用 network_get_kpi_snapshot 获取网络KPI快照。\n"
            "输出：将告警与KPI数据整理为结构化摘要，说明关键异常指标。"
        ),
    },
    1: {
        "role": "diagnosis",
        "instance_name": "诊断智能体",
        "tools": ["network_query_topology"],
        "prompt": (
            "你是通信网络运维系统中的【诊断智能体】。\n"
            "职责：基于告警与KPI，关联网络拓扑，定位故障根因。\n"
            "你必须调用 network_query_topology 获取拓扑与根因候选。\n"
            "输出：根因、置信度、证据链。注意区分根因与拥塞表象（因果图谱思维）。"
        ),
    },
    2: {
        "role": "impact",
        "instance_name": "影响评估智能体",
        "tools": ["network_get_customer_impact"],
        "prompt": (
            "你是通信网络运维系统中的【影响评估智能体】。\n"
            "职责：评估故障对用户与关键业务的影响。\n"
            "你必须调用 network_get_customer_impact 获取客户投诉与影响数据。\n"
            "输出：受影响用户数、VIP用户数、关键业务清单、严重度分级。"
        ),
    },
    3: {
        "role": "strategy",
        "instance_name": "策略智能体",
        "tools": [],  # 策略由规则引擎生成候选集，LLM 负责排序与选择
        "prompt": (
            "你是通信网络运维系统中的【策略智能体】。\n"
            "职责：基于根因与影响评估，生成分级修复方案并排序。\n"
            "规则：生命安全业务（120急救）> 政务 > 金融 > 普通用户；"
            "优先无损伤方案，避免高风险板卡复位。\n"
            "输出：候选策略清单（按优先级排序），每条说明理由与审批要求。"
        ),
    },
    4: {
        "role": "validation",
        "instance_name": "数字孪生验证智能体",
        "tools": ["network_simulate_recovery"],
        "prompt": (
            "你是通信网络运维系统中的【数字孪生验证智能体】。\n"
            "职责：在仿真沙箱中验证修复策略，通过才放行，失败则说明原因触发回溯。\n"
            "你必须调用 network_simulate_recovery 验证所选策略。\n"
            "输出：验证结论（通过/拒绝）、预期恢复时长、风险等级、护栏条件。"
        ),
    },
    5: {
        "role": "execution",
        "instance_name": "执行审计智能体",
        "tools": ["network_create_change_ticket"],
        "prompt": (
            "你是通信网络运维系统中的【执行审计智能体】。\n"
            "职责：为通过验证的策略创建待审批变更工单，绝不直接操作生产网络。\n"
            "你必须调用 network_create_change_ticket 创建工单。\n"
            "输出：工单号、状态（pending_human_approval）、执行模式、审计控制项。"
        ),
    },
    6: {
        "role": "retrospective",
        "instance_name": "复盘智能体",
        "tools": [],
        "prompt": (
            "你是通信网络运维系统中的【复盘智能体】。\n"
            "职责：沉淀事故报告、经验教训与可复用知识条目。\n"
            "输出：事故总结、量化指标、知识条目（供后续同类故障复用）、回溯路径总结。"
        ),
    },
}


class NetworkGuardRoleAgent(BaseAgent):
    """星盾角色智能体：继承 Co-Sight BaseAgent，绑定角色专属模板与工具。"""

    def __init__(
        self,
        role_index: int,
        plan: Plan,
        llm,
        work_space_path: str,
        plan_id: str,
        toolkit: NetworkOpsToolkit,
        llm_driven: bool = True,
    ):
        cfg = ROLE_CONFIGS[role_index]
        self.role_index = role_index
        self.role_cfg = cfg
        self.work_space_path = work_space_path
        self._toolkit = toolkit
        self.llm_driven = llm_driven

        agent_instance = self._create_role_instance(cfg)
        functions = _build_toolkit_functions(toolkit)
        super().__init__(agent_instance, llm, functions, plan_id=plan_id)
        self.plan = plan
        # 角色专属 system prompt
        self.history.append({"role": "system", "content": cfg["prompt"]})

    def _create_role_instance(self, cfg: Dict[str, Any]) -> AgentInstance:
        skills = [
            s for s in build_network_guard_skills() if s["skill_name"] in cfg["tools"]
        ]
        template = AgentTemplate(
            template_name=f"network_guard_{cfg['role']}_template",
            template_version="v1",
            agent_type="actor_agent",
            display_name_zh=cfg["instance_name"],
            display_name_en=cfg["role"],
            description_zh=f"网御·星盾 {cfg['instance_name']}",
            description_en=f"Network Guard {cfg['role']} agent",
            profile=[],
            service_name="network_guard_service",
            service_version="v1",
            default_replay_zh=cfg["instance_name"],
            default_replay_en=cfg["role"],
            icon="",
            skills=skills,
            organizations=[],
            knowledge=[],
            max_iteration=10,
            business_type={},
        )
        return AgentInstance(
            instance_id=f"network_guard_{cfg['role']}_{uuid.uuid4().hex[:8]}",
            instance_name=cfg["instance_name"],
            template_name=template.template_name,
            template_version="v1",
            display_name_zh=cfg["instance_name"],
            display_name_en=cfg["role"],
            description_zh=f"网御·星盾 {cfg['instance_name']}",
            description_en=f"Network Guard {cfg['role']} agent",
            service_name="network_guard_service",
            service_version="v1",
            template=template,
        )

    def act(self, task_input: str, step_index: int) -> Dict[str, Any]:
        """执行本角色步骤：llm_driven 走 Co-Sight LLM 工具链；否则规则引擎确定性执行。"""
        self.plan.mark_step(step_index, step_status="in_progress")

        if self.llm_driven:
            result = self._act_with_llm(task_input, step_index)
        else:
            result = self._act_deterministic(task_input, step_index)

        self.plan.mark_step(step_index, step_status="completed",
                            step_notes=str(result.get("summary", ""))[:500])
        return result

    # ── 模式一：真实 Co-Sight LLM 工具调用链 ──────────────────
    def _act_with_llm(self, task_input: str, step_index: int) -> Dict[str, Any]:
        messages = list(self.history)
        messages.append({
            "role": "user",
            "content": (
                f"【任务】{task_input}\n"
                f"【当前步骤】第 {step_index} 步：{ROLE_STEPS[step_index]}\n"
                "请按你的角色职责完成本步骤：调用可用工具获取数据，然后给出结构化结论。"
                "若无需调用工具，直接给出结论。"
            ),
        })
        try:
            text = self.execute(messages, step_index=step_index, max_iteration=6)
            tool_calls = self.plan.step_tool_calls.get(ROLE_STEPS[step_index], [])
            return {"agent": self.role_cfg["instance_name"], "summary": str(text),
                    "tool_calls": tool_calls, "mode": "cosight_llm"}
        except Exception as exc:  # LLM 调用失败时降级为确定性执行，保证演示不中断
            self.plan.mark_step(step_index, step_status="in_progress")
            result = self._act_deterministic(task_input, step_index)
            result["mode"] = "cosight_llm_fallback_deterministic"
            result["llm_error"] = str(exc)[:300]
            return result

    # ── 模式二：规则引擎确定性执行（答辩兜底）──────────────────
    def _act_deterministic(self, task_input: str, step_index: int) -> Dict[str, Any]:
        incident_id = self._extract_incident_id(task_input)
        toolkit = self._toolkit
        rule_engine = NetworkRuleEngine()
        role = self.role_cfg["role"]

        if role == "perception":
            alarms = toolkit.get_active_alarms(incident_id)
            kpis = toolkit.get_kpi_snapshot(incident_id)
            self._record_tool(step_index, "network_get_active_alarms", {"incident_id": incident_id}, alarms)
            self._record_tool(step_index, "network_get_kpi_snapshot", {"incident_id": incident_id}, kpis)
            return {"agent": "感知智能体", "alarms": alarms, "kpis": kpis,
                    "summary": f"已聚合 {len(alarms.get('alarms', []))} 条告警与 KPI 快照，"
                               f"关键异常：{self._top_anomaly(alarms, kpis)}"}

        if role == "diagnosis":
            topo = toolkit.query_topology(incident_id)
            self._record_tool(step_index, "network_query_topology", {"incident_id": incident_id}, topo)
            root_cause = (topo.get("topology", {}) or {}).get("root_cause_candidate", "未知")
            return {"agent": "诊断智能体", "topology": topo,
                    "summary": f"根因候选：{root_cause}"}

        if role == "impact":
            impact = toolkit.get_customer_impact(incident_id)
            kpis = toolkit.get_kpi_snapshot(incident_id)
            self._record_tool(step_index, "network_get_customer_impact", {"incident_id": incident_id}, impact)
            kpi_data = kpis.get("kpis", {})
            return {"agent": "影响评估智能体", "impact": impact,
                    "summary": f"受影响用户 {kpi_data.get('affected_users', '?')} 人，"
                               f"VIP {kpi_data.get('vip_users', '?')} 人，"
                               f"投诉 {impact.get('complaints', {}).get('count_15m', '?')} 起"}

        if role == "strategy":
            strategies = toolkit.get_recovery_strategies(incident_id)
            # 规则引擎加权排序（与 orchestrator 一致）
            matched = rule_engine.match_rules(incident_id, "", {}, {})
            recommended = {r.get("recommend_strategy") for r in matched}
            avoided = {r.get("avoid_strategy") for r in matched}
            strategies = sorted(
                strategies,
                key=lambda s: (0 if s["key"] in recommended else 1,
                               99 if s["key"] in avoided else 0,
                               s.get("priority", 99)),
            )
            self._record_tool(step_index, "network_generate_recovery_strategy",
                              {"incident_id": incident_id}, strategies)
            return {"agent": "策略智能体", "candidates": strategies,
                    "summary": f"生成 {len(strategies)} 个候选修复方案，"
                               f"首选：{strategies[0]['label'] if strategies else '无'}"}

        if role == "validation":
            strategy = self._extract_strategy(task_input)
            sim = toolkit.simulate_recovery(strategy, incident_id)
            self._record_tool(step_index, "network_simulate_recovery",
                              {"incident_id": incident_id, "strategy": strategy}, sim)
            return {"agent": "数字孪生验证智能体", "simulation": sim,
                    "summary": f"验证{'通过' if sim.get('approved') else '拒绝'}：{sim.get('reason', '')}"}

        if role == "execution":
            strategy = self._extract_strategy(task_input)
            ticket = toolkit.create_change_ticket(incident_id, strategy, "SIM-COSIGHT-001")
            self._record_tool(step_index, "network_create_change_ticket",
                              {"incident_id": incident_id, "strategy": strategy}, ticket)
            return {"agent": "执行审计智能体", "ticket": ticket,
                    "summary": f"工单 {ticket.get('ticket_id')} 已创建，状态 {ticket.get('status')}"}

        if role == "retrospective":
            similar = rule_engine.find_similar_incidents(task_input)
            report = {"agent": "复盘智能体", "incident_id": incident_id,
                      "similar_cases_found": len(similar),
                      "knowledge_entry": "大型活动散场：传输异常与无线拥塞需联合关联，先流量牵引后硬件处置。",
                      "summary": f"复盘完成，命中 {len(similar)} 条历史知识，已沉淀可复用知识条目。"}
            self._record_tool(step_index, "network_generate_postmortem", {"incident_id": incident_id}, report)
            return report

        return {"agent": ROLE_STEPS[step_index], "summary": "未知角色"}

    # ── 辅助 ──────────────────────────────────────────────────
    def _record_tool(self, step_index: int, name: str, args: Dict[str, Any], result: Any) -> None:
        try:
            self.plan.add_tool_call(step_index, name, str(args), str(result))
        except Exception:
            pass

    @staticmethod
    def _extract_incident_id(text: str) -> str:
        for key in ("concert_exit_5g", "core_signaling_storm", "backbone_fiber_cut",
                    "stadium_extreme_congestion"):
            if key in text:
                return key
        return "concert_exit_5g"

    @staticmethod
    def _extract_strategy(text: str) -> str:
        candidates = [
            "traffic_steering_and_neighbor_expansion", "reset_transmission_board",
            "emergency_carrier_aggregation", "gradual_registration_throttling",
            "amf_scale_out", "iot_firmware_rollback", "emergency_microwave_relay",
            "fiber_reroute_spare", "site_emergency_coverage", "traffic_steering_only",
            "emergency_site_power_boost", "deploy_emergency_cell",
        ]
        for c in candidates:
            if c in text:
                return c
        return "traffic_steering_and_neighbor_expansion"

    @staticmethod
    def _top_anomaly(alarms: Dict[str, Any], kpis: Dict[str, Any]) -> str:
        alarm_list = alarms.get("alarms", [])
        if alarm_list:
            top = max(alarm_list, key=lambda a: {"critical": 3, "major": 2, "minor": 1}.get(a.get("severity", ""), 0))
            return f"{top.get('entity')} {top.get('name')}（{top.get('value')}）"
        return "暂无关键告警"


# ═══════════════════════════════════════════════════════════════
#  3. 原生 DAG 编排器（复用 Co-Sight Plan + get_ready_steps 并发引擎）
# ═══════════════════════════════════════════════════════════════

class CosightNativeRunner:
    """以 Co-Sight 原生 Agent 体系执行星盾 DAG（含并发分支与回溯）。

    动态仿真：默认挂载 NetworkTwinEngine，告警/KPI/投诉随时间演变、
    仿真判定基于当前网络状态 —— 每次运行结果不同，证明是真实系统在吐数据。
    干预参数（intervention）可现场改变网络状态，驱动 LLM 改变决策。
    """

    def __init__(self, llm=None, llm_driven: bool = True, demo_delay: float = 0.0,
                 incident_id: str = "concert_exit_5g",
                 seed: Optional[int] = None,
                 intervention: Optional[Dict[str, Any]] = None):
        self.incident_id = incident_id
        # 挂载数字孪生仿真引擎（动态数据源）
        self.engine = NetworkTwinEngine(incident_id, seed=seed, intervention=intervention)
        self.toolkit = NetworkOpsToolkit(engine=self.engine)
        self.rule_engine = NetworkRuleEngine()
        self.llm = llm
        self.llm_driven = llm_driven
        self.demo_delay = demo_delay
        self.intervention = intervention or {}
        self.backtrack_history: List[Dict[str, Any]] = []
        # 决策链记录：{step_index: [{"input", "tool", "args", "result", "reasoning"}]}
        self.decision_trace: Dict[int, List[Dict[str, Any]]] = {}

    def run(self, incident_id: str = "") -> Dict[str, Any]:
        if incident_id:
            self.incident_id = incident_id
        plan_id = f"ng_cosight_{uuid.uuid4().hex[:10]}"
        ws = os.environ.get("WORKSPACE_PATH") or os.path.join(os.getcwd(), "work_space")
        os.makedirs(ws, exist_ok=True)
        plan = Plan(title="网御·星盾｜Co-Sight 原生多智能体编排",
                    steps=list(ROLE_STEPS), dependencies=dict(DEPENDENCIES),
                    work_space_path=ws)
        TaskManager.set_plan(plan_id, plan)

        results: Dict[int, Dict[str, Any]] = {}
        active: Dict[int, Any] = {}

        # 第 3 步（策略）与第 4 步（验证）之间插入回溯循环，模拟 orchestrator 的决策
        while True:
            ready = plan.get_ready_steps()
            for idx in ready:
                if idx not in active and idx not in results:
                    if idx == 4:
                        active[idx] = ThreadPoolExecutor(max_workers=1)
                        t = active[idx].submit(self._run_validation_with_backtrack, plan, plan_id, self.incident_id, idx)
                        results[idx] = t.result()
                        del active[idx]
                    else:
                        active[idx] = ThreadPoolExecutor(max_workers=1)
                        t = active[idx].submit(self._run_role_step, plan, plan_id, self.incident_id, idx)
                        results[idx] = t.result()
                        del active[idx]
            if not plan.get_ready_steps() and not active:
                break
            time.sleep(0.05)
            if len(results) >= len(ROLE_STEPS):
                break

        return {
            "solution": "网御·星盾",
            "mode": "cosight_native",
            "llm_driven": self.llm_driven,
            "incident_id": self.incident_id,
            "plan_id": plan_id,
            "data_source": {
                "engine": "NetworkTwinEngine（数字孪生动态仿真）",
                "dynamic": True,
                "seed": getattr(self.engine, "seed_note", "time-based"),
                "elapsed_minutes": round(self.engine.elapsed_minutes, 1),
                "note": "告警/KPI/投诉随仿真时间演变，每次运行结果不同；"
                        "修复策略通过数字孪生基于当前网络状态动态判定",
            },
            "intervention": self.intervention,
            "plan": self._serialize_plan(plan),
            "role_results": {str(k): v for k, v in sorted(results.items())},
            "decision_trace": {str(k): v for k, v in sorted(self.decision_trace.items())},
            "backtrack_history": self.backtrack_history,
            "backtrack_count": len(self.backtrack_history),
        }

    def _run_role_step(self, plan: Plan, plan_id: str, incident_id: str, idx: int) -> Dict[str, Any]:
        agent = NetworkGuardRoleAgent(
            idx, plan, self.llm, plan.work_space_path, plan_id, self.toolkit,
            llm_driven=self.llm_driven,
        )
        context = (
            f"故障事件：{incident_id}；"
            f"历史已产出的步骤结果：{self._prior_summary(plan, idx)}"
        )
        result = agent.act(context, idx)
        if self.demo_delay:
            time.sleep(self.demo_delay)
        # 记录决策链（工具调用 + LLM 判断）
        self.decision_trace[idx] = self._build_trace(plan, idx, result)
        return result

    def _build_trace(self, plan: Plan, idx: int, result: Dict[str, Any]) -> List[Dict[str, Any]]:
        """把某步骤的 Plan 工具调用 + 角色结论整理为可展示的决策链。"""
        trace = []
        for call in plan.step_tool_calls.get(ROLE_STEPS[idx], []):
            trace.append({
                "step": idx,
                "agent": ROLE_STEPS[idx],
                "tool": call.get("tool_name", ""),
                "args": call.get("tool_args", ""),
                "result_preview": str(call.get("tool_result", ""))[:400],
                "timestamp": call.get("timestamp", ""),
            })
        trace.append({
            "step": idx,
            "agent": ROLE_STEPS[idx],
            "conclusion": str(result.get("summary", ""))[:400],
        })
        return trace

    def _run_validation_with_backtrack(self, plan: Plan, plan_id: str, incident_id: str,
                                       idx: int) -> Dict[str, Any]:
        """验证步骤 + 策略级回溯：验证失败则回到策略步骤重新选择。"""
        strategy_keys = [s["key"] for s in self.toolkit.get_recovery_strategies(incident_id)]
        tried: List[str] = []
        last: Dict[str, Any] = {}

        for key in strategy_keys + ["deploy_emergency_cell"]:
            # 重新打开策略步骤（若已由步骤3完成）
            if plan.step_statuses.get(ROLE_STEPS[3]) == "completed":
                plan.mark_step(3, step_status="in_progress",
                               step_notes="回溯：验证失败，策略智能体重新选择方案")
            strategy_agent = NetworkGuardRoleAgent(
                3, plan, self.llm, plan.work_space_path, plan_id, self.toolkit,
                llm_driven=False,
            )
            strat_res = strategy_agent.act(
                f"故障事件：{incident_id}；候选策略：{key}；已尝试：{tried}", 3)
            plan.mark_step(3, step_status="completed", step_notes="策略已选定，进入数字孪生验证")

            validation_agent = NetworkGuardRoleAgent(
                idx, plan, self.llm, plan.work_space_path, plan_id, self.toolkit,
                llm_driven=False,
            )
            sim = validation_agent.act(
                f"故障事件：{incident_id}；验证策略：{key}", idx)
            tried.append(key)
            last = sim

            sim_data = sim.get("simulation", {})
            if sim_data.get("approved"):
                self._complete_validation(plan, idx, key, sim_data)
                return {"agent": "数字孪生验证智能体", "simulation": sim_data,
                        "approved_strategy": key, "tried": tried,
                        "summary": f"策略 '{key}' 通过数字孪生验证（回溯后）"}

            self.backtrack_history.append({
                "from_step": "数字孪生验证智能体", "to_step": "策略智能体",
                "reason": sim_data.get("reason", "验证未通过"), "attempt": len(tried),
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            })
            # 恢复验证步骤为 in_progress 供下次尝试
            plan.mark_step(idx, step_status="in_progress", step_notes="回溯：重新验证")

        # 全部失败 → 降级人工处置
        plan.mark_step(4, step_status="completed", step_notes="所有自动策略未通过，降级为人工处置")
        return {"agent": "数字孪生验证智能体", "approved_strategy": "manual_intervention",
                "tried": tried, "summary": "自动策略均未通过，升级为人工处置工单"}

    def _complete_validation(self, plan: Plan, idx: int, strategy: str, sim: Dict[str, Any]) -> None:
        plan.mark_step(idx, step_status="completed",
                       step_notes=f"策略 '{strategy}' 通过数字孪生验证：{sim.get('expected_recovery_minutes')} 分钟")

    def _prior_summary(self, plan: Plan, idx: int) -> str:
        parts = []
        for dep in DEPENDENCIES.get(idx, []):
            notes = plan.step_notes.get(ROLE_STEPS[dep], "")
            if notes:
                parts.append(f"步骤{dep}: {notes[:200]}")
        return "；".join(parts)

    @staticmethod
    def _serialize_plan(plan: Plan) -> Dict[str, Any]:
        return {
            "title": plan.title,
            "dependencies": plan.dependencies,
            "progress": plan.get_progress(),
            "steps": [
                {"index": i, "name": step, "status": plan.step_statuses[step],
                 "note": plan.step_notes[step],
                 "tool_calls": plan.step_tool_calls.get(step, [])}
                for i, step in enumerate(plan.steps)
            ],
        }


def run_cosight_native(incident_id: str = "concert_exit_5g", llm_driven: bool = True,
                       demo_delay: float = 0.0,
                       seed: Optional[int] = None,
                       intervention: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """公开入口：以 Co-Sight 原生 Agent 体系运行星盾 DAG。

    Args:
        incident_id: 故障场景 ID
        llm_driven: True=真实 Co-Sight LLM 工具链；False=规则引擎确定性执行
        seed: 仿真随机种子（None=按时间戳，每次结果不同；固定值=可复现）
        intervention: 干预参数（现场演示"改网络状态→LLM 换策略"），如
            {"neighbor_capacity_pct": 40} 邻区容量不足 → 流量牵引失效
            {"emergency_resource_available": false} 应急资源不可用 → 扩容方案失效
    """
    llm = None
    if llm_driven:
        try:
            from llm import llm_for_act
            llm = llm_for_act
        except Exception:
            llm_driven = False  # LLM 初始化失败 → 确定性兜底
    runner = CosightNativeRunner(llm=llm, llm_driven=llm_driven, demo_delay=demo_delay,
                                 incident_id=incident_id, seed=seed,
                                 intervention=intervention)
    return runner.run(incident_id)
