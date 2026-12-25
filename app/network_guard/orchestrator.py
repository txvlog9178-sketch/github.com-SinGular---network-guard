"""网御·星盾多智能体 DAG 编排 —— 含动态回溯。

该编排复用 Co-Sight 的 Plan/DAG 数据结构，并将每个角色与每次工具调用写回计划，
因此可直接复用现有前端的 DAG、步骤状态和工具调用展示能力。

核心创新：DAG 动态回溯
- 验证不通过时自动回退到策略环节尝试备选方案
- 所有备选方案均失败则回溯到诊断环节重新推理
- 每次回溯均记录在 Plan 中，形成可审计的决策轨迹
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List, Tuple, Optional

from app.cosight.task.todolist import Plan
from app.network_guard.rules import NetworkRuleEngine
from app.network_guard.tools import NetworkOpsToolkit


class BacktrackRecord:
    """单次回溯记录。"""

    def __init__(self, from_step: str, to_step: str, reason: str, attempt: int):
        self.from_step = from_step
        self.to_step = to_step
        self.reason = reason
        self.attempt = attempt
        self.timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "from_step": self.from_step,
            "to_step": self.to_step,
            "reason": self.reason,
            "attempt": self.attempt,
            "timestamp": self.timestamp,
        }


class NetworkGuardOrchestrator:
    """执行一个安全、可复现的网络故障处置演示闭环，支持 DAG 动态回溯。"""

    # 步骤定义（含回溯时可能插入的额外步骤）
    STEPS = [
        "感知智能体：聚合告警与性能指标",
        "诊断智能体：关联拓扑并定位根因",
        "影响评估智能体：评估用户与关键业务影响",
        "策略智能体：生成分级修复方案",
        "数字孪生验证智能体：沙箱验证与回溯判定",
        "执行审计智能体：创建待审批变更工单",
        "复盘智能体：沉淀事故报告与知识条目",
    ]

    # 依赖关系：感知(0) 同时驱动 诊断(1) 和 影响评估(2)，两者汇合后驱动 策略(3)
    DEPENDENCIES = {1: [0], 2: [0], 3: [1, 2], 4: [3], 5: [4], 6: [5]}

    # 回溯配置
    MAX_BACKTRACK_ROUNDS = 3  # 最大回溯轮次

    def __init__(self, toolkit: NetworkOpsToolkit | None = None, demo_delay: float = 0) -> None:
        self.toolkit = toolkit or NetworkOpsToolkit()
        self.rule_engine = NetworkRuleEngine()
        self.backtrack_history: List[BacktrackRecord] = []
        self._stream_callback: Any = None  # WebSocket 实时推送回调
        self._demo_delay = demo_delay  # 演示模式步骤间延时（秒），0=不延时

    # ── 公开 API ──────────────────────────────────────────────

    def available_scenarios(self) -> List[Dict[str, str]]:
        return self.toolkit.list_demo_incidents()

    def export_workflow_config(self, fmt: str = "json") -> Dict[str, Any]:
        """导出 Co-Sight 工作流配置文件（比赛必交材料）。

        返回完整的 DAG 编排描述，包含：
        - 智能体角色分工与职责
        - DAG 步骤、依赖关系、并发分支
        - 工具接口定义（6 类工具）
        - 回溯策略配置
        - 场景数据定义
        - 性能基准配置
        """
        config: Dict[str, Any] = {
            "meta": {
                "name": "网御·星盾",
                "version": "1.0.0",
                "framework": "Co-Sight >= 2.0",
                "description": "通信网络级联故障自愈超级智能体",
                "author": "",
                "created": time.strftime("%Y-%m-%d"),
            },
            # ── 智能体角色定义 ──
            "agents": [
                {
                    "id": 0,
                    "name": "感知智能体",
                    "role": "perception",
                    "responsibility": "聚合告警、KPI 与客户投诉数据，触发故障处置流程",
                    "inputs": ["incident_id"],
                    "outputs": ["alarms", "kpi_snapshot"],
                    "tools": ["network_get_active_alarms", "network_get_kpi_snapshot"],
                    "concurrency_group": None,
                },
                {
                    "id": 1,
                    "name": "诊断智能体",
                    "role": "diagnosis",
                    "responsibility": "查询网络拓扑，关联告警与 KPI，定位根因并输出置信度",
                    "inputs": ["alarms", "kpis", "topology"],
                    "outputs": ["root_cause", "confidence", "evidence_chain"],
                    "tools": ["network_query_topology"],
                    "concurrency_group": "branch_a",
                },
                {
                    "id": 2,
                    "name": "影响评估智能体",
                    "role": "impact_assessment",
                    "responsibility": "评估受影响用户数、VIP 用户、关键业务及扩散风险",
                    "inputs": ["alarms", "kpis", "complaints"],
                    "outputs": ["affected_users", "vip_users", "priority_services", "severity"],
                    "tools": ["network_get_customer_impact"],
                    "concurrency_group": "branch_b",
                },
                {
                    "id": 3,
                    "name": "策略智能体",
                    "role": "strategy",
                    "responsibility": "基于根因和影响评估生成多候选修复方案，按业务优先级排序",
                    "inputs": ["root_cause", "impact_assessment"],
                    "outputs": ["candidate_strategies"],
                    "tools": ["network_generate_recovery_strategy"],
                    "concurrency_group": None,
                },
                {
                    "id": 4,
                    "name": "数字孪生验证智能体",
                    "role": "validation",
                    "responsibility": "在仿真沙箱中验证修复策略，通过则放行，失败则触发回溯",
                    "inputs": ["candidate_strategy"],
                    "outputs": ["approved", "expected_metrics", "risk_level"],
                    "tools": ["network_simulate_recovery"],
                    "concurrency_group": None,
                },
                {
                    "id": 5,
                    "name": "执行审计智能体",
                    "role": "execution",
                    "responsibility": "创建待审批变更工单，保留最小权限和审计日志",
                    "inputs": ["approved_strategy", "simulation_result"],
                    "outputs": ["change_ticket"],
                    "tools": ["network_create_change_ticket"],
                    "concurrency_group": None,
                },
                {
                    "id": 6,
                    "name": "复盘智能体",
                    "role": "retrospective",
                    "responsibility": "沉淀事故报告、经验教训与可复用知识条目",
                    "inputs": ["full_execution_trace"],
                    "outputs": ["postmortem_report", "knowledge_entry"],
                    "tools": ["network_generate_postmortem"],
                    "concurrency_group": None,
                },
            ],

            # ── DAG 结构定义 ──
            "dag": {
                "total_steps": 7,
                "total_hops": 7,
                "max_concurrent_branches": 2,
                "steps": [
                    {"index": 0, "name": self.STEPS[0], "dependencies": []},
                    {"index": 1, "name": self.STEPS[1], "dependencies": [0],
                     "note": "与步骤 2 并行（branch_a）"},
                    {"index": 2, "name": self.STEPS[2], "dependencies": [0],
                     "note": "与步骤 1 并行（branch_b）"},
                    {"index": 3, "name": self.STEPS[3], "dependencies": [1, 2],
                     "note": "汇聚两个并行分支"},
                    {"index": 4, "name": self.STEPS[4], "dependencies": [3],
                     "note": "验证失败触发回溯"},
                    {"index": 5, "name": self.STEPS[5], "dependencies": [4]},
                    {"index": 6, "name": self.STEPS[6], "dependencies": [5]},
                ],
                "flow_patterns": {
                    "concurrency": "步骤 1 和 2 并行执行（ThreadPoolExecutor）",
                    "branch": "诊断与影响评估同时进行，汇合后驱动策略",
                    "loop": f"验证失败 → 回溯至策略（最多 {self.MAX_BACKTRACK_ROUNDS} 轮），"
                            "全部失败则回溯至诊断",
                    "fallback": "超过最大回溯轮次 → 降级为人工处置",
                },
            },

            # ── 工具接口定义 ──
            "tools": [
                {
                    "name": "network_get_active_alarms",
                    "category": "告警管理",
                    "description": "获取指定事件的活跃告警列表",
                    "method": "GET",
                    "parameters": {"incident_id": "string (事件 ID)"},
                    "returns": {"alarms": "List[{id, severity, entity, name, value}]",
                                "source": "string"},
                    "adapter_note": "生产环境替换为 OSS/NMS 告警接口",
                },
                {
                    "name": "network_get_kpi_snapshot",
                    "category": "性能管理",
                    "description": "获取指定事件的网络 KPI 快照",
                    "method": "GET",
                    "parameters": {"incident_id": "string (事件 ID)"},
                    "returns": {"kpis": "Dict (PRB 利用率/吞吐量/切换成功率/丢包率等)",
                                "source": "string"},
                    "adapter_note": "生产环境替换为性能管理系统接口",
                },
                {
                    "name": "network_query_topology",
                    "category": "拓扑管理",
                    "description": "查询事件关联的网络拓扑与根因候选",
                    "method": "GET",
                    "parameters": {"incident_id": "string (事件 ID)"},
                    "returns": {"topology": "Dict (root_cause_candidate/impacted_cells/fallback_cells)",
                                "source": "string"},
                    "adapter_note": "生产环境替换为网络资源拓扑服务",
                },
                {
                    "name": "network_get_customer_impact",
                    "category": "客户体验",
                    "description": "获取事件关联的客户投诉与影响数据",
                    "method": "GET",
                    "parameters": {"incident_id": "string (事件 ID)"},
                    "returns": {"complaints": "Dict (count/keywords/trend)",
                                "source": "string"},
                    "adapter_note": "生产环境替换为客户体验/投诉平台接口",
                },
                {
                    "name": "network_simulate_recovery",
                    "category": "数字孪生",
                    "description": "在仿真沙箱中评估修复策略效果",
                    "method": "POST",
                    "parameters": {"strategy": "string (策略键名)",
                                   "incident_id": "string (事件 ID)"},
                    "returns": {"approved": "bool", "expected_recovery_minutes": "int",
                                "risk": "string", "guardrails": "List[string]"},
                    "adapter_note": "生产环境替换为数字孪生/配置预校验平台",
                },
                {
                    "name": "network_create_change_ticket",
                    "category": "工单管理",
                    "description": "创建待人工审批的变更工单",
                    "method": "POST",
                    "parameters": {"incident_id": "string",
                                   "strategy": "string",
                                   "simulation_id": "string"},
                    "returns": {"ticket_id": "string", "status": "string",
                                "execution_mode": "string"},
                    "adapter_note": "生产环境替换为 ITSM/工单系统",
                },
            ],

            # ── 回溯策略配置 ──
            "backtrack": {
                "enabled": True,
                "max_rounds": self.MAX_BACKTRACK_ROUNDS,
                "levels": [
                    {"level": 1, "name": "策略级回溯",
                     "trigger": "数字孪生验证失败",
                     "action": "尝试下一优先级候选策略",
                     "scope": "步骤 3 → 步骤 4"},
                    {"level": 2, "name": "诊断级回溯",
                     "trigger": "所有候选策略均失败",
                     "action": "回溯到诊断智能体强制重新推理",
                     "scope": "步骤 4 → 步骤 1"},
                    {"level": 3, "name": "降级兜底",
                     "trigger": f"超过 {self.MAX_BACKTRACK_ROUNDS} 轮回溯",
                     "action": "升级为人工处置工单",
                     "scope": "终止自动闭环"},
                ],
                "audit_trail": "每次回溯记录时间戳、原因、尝试次数",
            },

            # ── 场景配置（演示数据）──
            "scenarios": self.toolkit.list_demo_incidents(),

            # ── 性能基准对比配置 ──
            "benchmark_metrics": [
                "故障检测时间",
                "根因诊断时间",
                "恢复执行时间",
                "首次修复成功率",
                "受影响用户峰值",
            ],
            "baseline_method": "人工排查 + 按告警等级依次处理",
            "safety_controls": [
                "最小权限：工单需人工审批后方可执行",
                "全链路审计：DAG 每一步状态变更可追溯",
                "回退阈值：仿真设置回退触发条件",
                "脱敏数据：演示环境不含真实用户信息",
            ],

            # ── 规则库与知识库 ──
            "rule_engine": self.rule_engine.to_dict(),
        }

        return config

    def run_demo(self, incident_id: str = "concert_exit_5g") -> Dict[str, Any]:
        """运行完整演示（含回溯闭环）。"""
        self.backtrack_history.clear()

        # 确保 work_space_path 指向小目录，避免 os.walk 遍历 .venv 导致超时
        import os as _os
        _ws = _os.environ.get("WORKSPACE_PATH") or _os.path.join(_os.getcwd(), "work_space")
        if not _os.path.exists(_ws):
            _os.makedirs(_ws, exist_ok=True)
        plan = Plan(
            title="网御·星盾｜通信网络级联故障自愈",
            steps=list(self.STEPS),
            dependencies=dict(self.DEPENDENCIES),
            work_space_path=_ws,
        )

        # ── Step 0: 感知 ──
        alarms, kpis = self._run_step(plan, 0, "感知智能体", [
            ("network_get_active_alarms", {"incident_id": incident_id},
             lambda: self.toolkit.get_active_alarms(incident_id)),
            ("network_get_kpi_snapshot", {"incident_id": incident_id},
             lambda: self.toolkit.get_kpi_snapshot(incident_id)),
        ])

        # ── Step 1 & 2: 诊断 + 影响评估（并行）──
        with ThreadPoolExecutor(max_workers=2) as executor:
            diagnosis_future = executor.submit(
                self._diagnose, plan, incident_id, alarms, kpis
            )
            impact_future = executor.submit(
                self._assess_impact, plan, incident_id, alarms, kpis
            )
            diagnosis = diagnosis_future.result()
            impact = impact_future.result()

        # 构建因果图谱
        causal_graph = self.toolkit.build_causal_graph(incident_id, alarms, kpis, diagnosis)
        diagnosis["causal_graph"] = causal_graph

        # ── Step 3-4: 策略 + 验证（含回溯闭环）──
        strategy, simulation = self._strategy_with_backtrack(
            plan, incident_id, diagnosis, impact
        )

        # ── Step 5-6: 执行 + 复盘 ──
        ticket = self._audit(plan, incident_id, strategy, simulation)
        report = self._retrospective(
            plan, incident_id, diagnosis, impact, strategy, simulation, ticket
        )

        # 性能对比基准
        benchmark = self.toolkit.compute_benchmark(incident_id, simulation)

        return {
            "solution": {
                "name": "网御·星盾",
                "selected": strategy.get("selected"),
                "selected_label": strategy.get("selected_label"),
                "reason": strategy.get("reason"),
                "approval_required": strategy.get("approval_required"),
            },
            "incident_id": incident_id,
            "safety": {
                "real_network_changes": False,
                "execution_mode": "digital_twin_and_human_approval",
            },
            "plan": self._serialize_plan(plan),
            "diagnosis": diagnosis,
            "impact": impact,
            "causal_graph": causal_graph,
            "strategy": strategy,
            "simulation": simulation,
            "ticket": ticket,
            "report": report,
            "benchmark": benchmark,
            "backtrack_history": [r.to_dict() for r in self.backtrack_history],
            "backtrack_count": len(self.backtrack_history),
        }

    def run_demo_streaming(
        self,
        incident_id: str = "concert_exit_5g",
        on_progress: Callable[[Dict[str, Any]], None] | None = None,
    ) -> Dict[str, Any]:
        """流式运行演示，每个步骤状态变更时回调 on_progress。

        on_progress 接收的字典格式：
        {
            "type": "lui-message-manus-step",   # 前端 DAG 可识别
            "content": {
                "title": "网御·星盾｜...",
                "steps": [...],           # 步骤列表
                "step_statuses": {...},   # 步骤状态
                "step_notes": {...},      # 步骤备注
                "dependencies": {...},    # DAG 边
                "progress": {...},        # 进度统计
            }
        }
        """
        self._stream_callback = on_progress
        try:
            return self.run_demo(incident_id)
        finally:
            self._stream_callback = None

    def _notify_stream(self, plan: Plan) -> None:
        """将当前 Plan 状态推送给 WebSocket 回调。"""
        if self._stream_callback is None:
            return
        try:
            self._stream_callback({
                "type": "lui-message-manus-step",
                "content": self._serialize_plan(plan),
            })
        except Exception:
            pass  # 推送失败不阻塞主流程

    # ── 各智能体步骤 ──────────────────────────────────────────

    def _diagnose(
        self,
        plan: Plan,
        incident_id: str,
        alarms: Dict[str, Any],
        kpis: Dict[str, Any],
        force_reason: bool = False,  # 回溯触发时强制重新推理
    ) -> Dict[str, Any]:
        (topology,) = self._run_step(plan, 1, "诊断智能体", [
            ("network_query_topology", {"incident_id": incident_id},
             lambda: self.toolkit.query_topology(incident_id)),
        ])
        root_cause = topology["topology"]["root_cause_candidate"]
        if force_reason:
            root_cause += "（回溯重诊断）"
        evidence = []
        if alarms.get("alarms"):
            evidence.append(alarms["alarms"][0]["id"])
        kpi_data = kpis.get("kpis", {})
        evidence.append(f"packet_loss={kpi_data.get('packet_loss', 'N/A')}%")
        evidence.append("topology_path_confirmed")

        return {
            "agent": "诊断智能体",
            "root_cause": root_cause,
            "confidence": 0.91 if not force_reason else 0.78,
            "evidence": evidence,
            "backtrack_triggered": force_reason,
        }

    def _assess_impact(
        self,
        plan: Plan,
        incident_id: str,
        alarms: Dict[str, Any],
        kpis: Dict[str, Any],
    ) -> Dict[str, Any]:
        (impact_data,) = self._run_step(plan, 2, "影响评估智能体", [
            ("network_get_customer_impact", {"incident_id": incident_id},
             lambda: self.toolkit.get_customer_impact(incident_id)),
        ])
        return {
            "agent": "影响评估智能体",
            "severity": "P1",
            "affected_users": kpis["kpis"]["affected_users"],
            "vip_users": kpis["kpis"]["vip_users"],
            "complaints_15m": impact_data["complaints"]["count_15m"],
            "priority_services": ["应急保障专线", "移动支付"],
        }

    def _strategy_with_backtrack(
        self,
        plan: Plan,
        incident_id: str,
        diagnosis: Dict[str, Any],
        impact: Dict[str, Any],
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """策略 + 验证，含 DAG 动态回溯闭环。

        回溯策略：
        1. 首选方案失败 → 尝试备选方案（策略级回溯）
        2. 所有备选方案失败 → 回溯到诊断环节重新推理（诊断级回溯）
        3. 超过最大回溯轮次 → 降级执行（创建人工介入工单）
        """
        self._start(plan, 3)

        # ── 规则引擎：匹配适用规则 + 查询历史知识 ──
        incident_meta = self.toolkit.list_demo_incidents()
        category = ""
        for inc in incident_meta:
            if inc["incident_id"] == incident_id:
                category = inc.get("category", "")
                break

        matched_rules = self.rule_engine.match_rules(
            incident_id, category, diagnosis, impact,
        )
        similar_cases = self.rule_engine.find_similar_incidents(
            diagnosis.get("root_cause", ""),
        )

        # 获取所有候选策略，按规则推荐重新排序
        candidate_strategies = self.toolkit.get_recovery_strategies(incident_id)
        # 规则推荐加权：匹配的策略提到前面
        recommended_keys = {r.get("recommend_strategy") for r in matched_rules}
        avoid_keys = {r.get("avoid_strategy") for r in matched_rules}
        candidate_strategies.sort(
            key=lambda s: (
                0 if s["key"] in recommended_keys else 1,
                99 if s["key"] in avoid_keys else 0,
                s.get("priority", 99),
            )
        )

        tried_strategies: List[str] = []
        backtrack_round = 0

        current_diagnosis = diagnosis
        strategy = None
        simulation = None

        while backtrack_round < self.MAX_BACKTRACK_ROUNDS:
            # 选择下一个未尝试的策略
            selected = None
            for s in candidate_strategies:
                if s["key"] not in tried_strategies:
                    selected = s
                    break

            if selected is None:
                # 所有策略均已尝试 → 回溯到诊断
                self.backtrack_history.append(BacktrackRecord(
                    from_step="策略智能体",
                    to_step="诊断智能体",
                    reason=f"所有 {len(tried_strategies)} 条策略均未通过数字孪生验证",
                    attempt=backtrack_round + 1,
                ))
                self._record_backtrack(plan, 3, 1, self.backtrack_history[-1])

                # 重新诊断（使用当前诊断结果中的数据回溯）
                backtrack_round += 1
                current_diagnosis = self._diagnose(
                    plan, incident_id,
                    {"alarms": []}, {"kpis": {}},
                    force_reason=True,
                )
                tried_strategies.clear()
                continue

            # 生成策略
            explanation = self.rule_engine.explain_decision(
                selected["key"], matched_rules, similar_cases,
            )
            strategy = {
                "agent": "策略智能体",
                "selected": selected["key"],
                "selected_label": selected["label"],
                "alternatives": [
                    s["key"] for s in candidate_strategies if s["key"] != selected["key"]
                ],
                "reason": selected["reason"],
                "approval_required": selected.get("approval_required", True),
                "root_cause": current_diagnosis["root_cause"],
                "severity": impact["severity"],
                "tried_strategies": list(tried_strategies),
                "backtrack_round": backtrack_round,
                "rule_engine": {
                    "matched_rules_count": len(matched_rules),
                    "similar_cases_count": len(similar_cases),
                    "explanation": explanation,
                },
            }
            tried_strategies.append(selected["key"])

            self._record(
                plan, 3, "network_generate_recovery_strategy",
                {"incident_id": incident_id, "candidate": selected["key"]},
                strategy,
            )
            # 先完成 step 3，使 step 4 的依赖满足
            self._complete(plan, 3, f"已选择策略 '{selected['label']}'，进入数字孪生验证")

            # 数字孪生验证
            simulation = self._validate_step(plan, incident_id, strategy)

            if simulation.get("approved"):
                # 验证通过！
                note = f"策略 '{selected['label']}' 通过数字孪生验证"
                if backtrack_round > 0:
                    note += f"（经 {backtrack_round} 轮回溯）"
                return strategy, simulation

            # 验证失败 → 重新打开 step 3，记录回溯
            plan.mark_step(3, step_status="in_progress", step_notes="回溯：重新选择策略")
            self.backtrack_history.append(BacktrackRecord(
                from_step="数字孪生验证智能体",
                to_step="策略智能体",
                reason=simulation.get("reason", "验证未通过"),
                attempt=len(self.backtrack_history) + 1,
            ))
            self._record_backtrack(plan, 4, 3, self.backtrack_history[-1])
            # 不增加 backtrack_round：单独策略失败不计入诊断回溯轮次
            # 继续尝试下一个候选策略

        # 超过最大回溯轮次 → 降级方案
        strategy = {
            "agent": "策略智能体",
            "selected": "manual_intervention",
            "selected_label": "人工介入（降级方案）",
            "reason": f"经 {backtrack_round} 轮诊断回溯后自动策略均未通过验证，升级为人工处置",
            "approval_required": True,
            "backtrack_round": backtrack_round,
            "tried_strategies": tried_strategies,
            "rule_engine": {
                "matched_rules_count": len(matched_rules),
                "similar_cases_count": len(similar_cases),
                "explanation": self.rule_engine.explain_decision(
                    "manual_intervention", matched_rules, similar_cases,
                ),
            },
        }
        simulation = {
            "approved": True,
            "mode": "manual_escalation",
            "expected_recovery_minutes": 45,
            "note": "人工介入兜底",
        }
        self._complete(
            plan, 3,
            f"自动策略均未通过验证，已升级为人工处置（共 {backtrack_round} 轮诊断回溯）",
        )
        # 标记 step 4 为完成（降级模式），解除 step 5 的依赖
        plan.mark_step(4, step_status="completed",
                       step_notes="数字孪生验证智能体：所有自动策略未通过验证，降级为人工处置")
        return strategy, simulation

    def _validate_step(
        self,
        plan: Plan,
        incident_id: str,
        strategy: Dict[str, Any],
    ) -> Dict[str, Any]:
        """单次验证步骤（不自动 complete，由外层控制）。"""
        if plan.step_statuses.get(self.STEPS[4]) == "not_started":
            self._start(plan, 4)

        result = self.toolkit.simulate_recovery(strategy["selected"], incident_id)
        self._record(
            plan, 4,
            "network_simulate_recovery",
            {"incident_id": incident_id, "strategy": strategy["selected"]},
            result,
        )

        # 验证通过时标记完成；失败时保持 in_progress 等待回溯
        if result.get("approved"):
            self._complete(plan, 4, f"策略通过数字孪生验证：{strategy.get('selected_label', strategy['selected'])}")

        return {"agent": "数字孪生验证智能体", **result}

    def _audit(
        self,
        plan: Plan,
        incident_id: str,
        strategy: Dict[str, Any],
        simulation: Dict[str, Any],
    ) -> Dict[str, Any]:
        (ticket,) = self._run_step(plan, 5, "执行审计智能体", [
            ("network_create_change_ticket",
             {"incident_id": incident_id, "strategy": strategy["selected"]},
             lambda: self.toolkit.create_change_ticket(
                 incident_id, strategy["selected"], "SIM-NG-001"
             )),
        ])
        return {
            "agent": "执行审计智能体",
            **ticket,
            "audit_controls": [
                "最小权限", "人工审批", "可回退阈值", "全链路审计",
            ],
        }

    def _retrospective(
        self,
        plan: Plan,
        incident_id: str,
        diagnosis: Dict[str, Any],
        impact: Dict[str, Any],
        strategy: Dict[str, Any],
        simulation: Dict[str, Any],
        ticket: Dict[str, Any],
    ) -> Dict[str, Any]:
        self._start(plan, 6)

        # 查询相似历史案例
        similar_cases = self.rule_engine.find_similar_incidents(
            diagnosis.get("root_cause", ""),
        )
        knowledge_summary = ""
        if similar_cases:
            best = similar_cases[0]
            knowledge_summary = (
                f"历史上 {best.get('occurrences', '?')} 次类似故障，"
                f"最佳实践：{best.get('best_practice', 'N/A')}，"
                f"平均恢复时间：{best.get('resolution_time_avg_minutes', '?')} 分钟"
            )

        report = {
            "agent": "复盘智能体",
            "incident_id": incident_id,
            "summary": (
                f"已定位根因为：{diagnosis['root_cause']}。"
                f"数字孪生预计将恢复时间缩短至 "
                f"{simulation.get('expected_recovery_minutes', 'N/A')} 分钟。"
            ),
            "expected_metrics": {
                "affected_users_reduced_pct": simulation.get("affected_users_reduced_pct"),
                "packet_loss_after": simulation.get("packet_loss_after"),
                "prb_utilization_after": simulation.get("prb_utilization_after"),
            },
            "knowledge_entry": (
                "大型活动散场场景：传输异常与无线拥塞需联合关联，"
                "先流量牵引、后硬件处置。"
            ),
            "ticket_id": ticket["ticket_id"],
            "backtrack_summary": (
                f"共经历 {len(self.backtrack_history)} 次回溯，"
                f"最终方案为：{strategy.get('selected_label', strategy['selected'])}"
            ) if self.backtrack_history else "一次通过，未触发回溯",
            "lessons_learned": self._generate_lessons(strategy, simulation),
            "knowledge_base_reference": {
                "similar_cases_found": len(similar_cases),
                "summary": knowledge_summary,
                "cases": [
                    {
                        "id": c["id"],
                        "pattern": c["fault_pattern"],
                        "best_practice": c.get("best_practice", ""),
                        "occurrences": c.get("occurrences", 0),
                    }
                    for c in similar_cases[:3]
                ],
            },
        }
        self._record(
            plan, 6, "network_generate_postmortem",
            {"incident_id": incident_id}, report,
        )
        self._complete(plan, 6, "复盘报告与可复用知识条目已生成。")
        return report

    def _generate_lessons(
        self,
        strategy: Dict[str, Any],
        simulation: Dict[str, Any],
    ) -> List[str]:
        """根据回溯历史生成经验教训。"""
        lessons = []
        if self.backtrack_history:
            lessons.append(
                f"经 {len(self.backtrack_history)} 次回溯发现："
                f"首选策略在特定场景下存在风险，已沉淀为处置规则"
            )
            lessons.append(
                "建议将本次回溯路径固化为 SOP 分支，"
                "后续同类故障可跳过无效策略直接执行验证通过的方案"
            )
        else:
            lessons.append("当前场景策略一次性通过验证，处置路径成熟可靠")
        if simulation.get("risk") == "high":
            lessons.append("高风险策略已标记，建议非高峰期进行板卡预防性更换")
        return lessons

    # ── Plan 操作辅助方法 ─────────────────────────────────────

    def _run_step(
        self,
        plan: Plan,
        step_index: int,
        agent: str,
        calls: List[Tuple[str, Dict[str, Any], Callable[[], Dict[str, Any]]]],
    ) -> Tuple[Dict[str, Any], ...]:
        self._start(plan, step_index)
        results = []
        for name, args, function in calls:
            result = function()
            self._record(plan, step_index, name, args, result)
            results.append(result)
        self._complete(plan, step_index, f"{agent}完成 {len(results)} 项工具调用。")
        return tuple(results)

    def _record_backtrack(
        self,
        plan: Plan,
        from_step: int,
        to_step: int,
        record: BacktrackRecord,
    ) -> None:
        """将回溯事件记录为特殊工具调用，前端可直接渲染。"""
        plan.add_tool_call(
            from_step,
            "DAG_BACKTRACK",
            str({"to_step": to_step, "reason": record.reason}),
            str(record.to_dict()),
        )
        self._notify_stream(plan)

    def _start(self, plan: Plan, step_index: int) -> None:
        plan.mark_step(step_index, step_status="in_progress")
        self._notify_stream(plan)

    def _complete(self, plan: Plan, step_index: int, note: str) -> None:
        plan.mark_step(step_index, step_status="completed", step_notes=note)
        self._notify_stream(plan)
        if self._demo_delay > 0:
            time.sleep(self._demo_delay)

    def _record(
        self,
        plan: Plan,
        step_index: int,
        name: str,
        args: Dict[str, Any],
        result: Dict[str, Any],
    ) -> None:
        plan.add_tool_call(step_index, name, str(args), str(result))
        self._notify_stream(plan)

    @staticmethod
    def _serialize_plan(plan: Plan) -> Dict[str, Any]:
        return {
            "title": plan.title,
            "dependencies": plan.dependencies,
            "progress": plan.get_progress(),
            "steps": [
                {
                    "index": index,
                    "name": step,
                    "status": plan.step_statuses[step],
                    "note": plan.step_notes[step],
                    "tool_calls": plan.step_tool_calls.get(step, []),
                }
                for index, step in enumerate(plan.steps)
            ],
        }
