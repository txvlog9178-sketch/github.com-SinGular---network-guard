"""网御·星盾 规则引擎与知识库。

提供可解释的故障处置规则匹配和历史知识查询，
每个决策都能追溯到具体的规则条目。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


# ═══════════════════════════════════════════════════════════════
#  处置规则库
# ═══════════════════════════════════════════════════════════════

FAULT_RULES: List[Dict[str, Any]] = [
    {
        "id": "R001",
        "name": "大型活动场景优先流量调度",
        "condition": {
            "category": "大型活动",
            "min_affected_users": 5000,
        },
        "priority": 1,
        "recommend_strategy": "traffic_steering_and_neighbor_expansion",
        "avoid_strategy": "reset_transmission_board",
        "reason": "板卡复位在人员密集场景存在二次断连风险，优先采用无损流量调度",
        "evidence": "历史3次大型活动拥塞处置中，流量牵引一次成功率95%，板卡复位仅60%",
    },
    {
        "id": "R002",
        "name": "生命安全业务最高优先级",
        "condition": {
            "critical_services_contains": ["120 急救调度", "急救"],
        },
        "priority": 0,
        "override_approval": True,
        "reason": "涉及生命安全的业务中断时，免除人工审批环节，立即执行最快恢复方案",
        "evidence": "行业规范 ITU-T Y.1540: 紧急通信恢复时间 ≤ 15 分钟",
    },
    {
        "id": "R003",
        "name": "骨干传输故障应急切换",
        "condition": {
            "category": "传输/基础设施",
            "alarm_keywords": ["光缆", "中断", "断点"],
        },
        "priority": 1,
        "recommend_strategy": "emergency_microwave_relay",
        "reason": "物理光缆修复通常需数小时，应先用微波/卫星恢复关键站点，再安排现场熔接",
        "evidence": "2025年市政施工统计：光缆中断平均修复时间 180 分钟，微波中继可在 15 分钟内恢复 70% 站点",
    },
    {
        "id": "R004",
        "name": "核心网负载保护",
        "condition": {
            "category": "IoT/核心网",
            "kpi_thresholds": {"amf_cpu_utilization": 90},
        },
        "priority": 1,
        "recommend_strategy": "gradual_registration_throttling",
        "reason": "核心网元过载时应优先保护已接入用户的业务连续性，通过限流而非阻断恢复",
        "evidence": "3GPP TS 23.501: AMF 过载控制建议采用渐进式流控策略",
    },
    {
        "id": "R005",
        "name": "VIP 用户优先保障",
        "condition": {
            "min_vip_users": 10,
        },
        "priority": 2,
        "action": "ensure_vip_priority",
        "reason": "VIP 用户包含政务、金融等高价值客户，恢复方案须确保其优先获得服务",
    },
    {
        "id": "R006",
        "name": "单小区变更上限",
        "condition": {},  # 全局规则
        "priority": 99,
        "constraint": {"max_cell_change_pct": 15},
        "reason": "单小区参数变更不超过 15%，避免连锁反应导致更大范围故障",
        "evidence": "运维最佳实践：大规模变更需分批执行，每批次间隔 ≥ 5 分钟",
    },
    {
        "id": "R007",
        "name": "回退保护阈值",
        "condition": {},  # 全局规则
        "priority": 99,
        "constraint": {"rollback_trigger": "丢包率 > 3% OR 投诉量 > 50 条/5min"},
        "reason": "执行过程中任一项指标恶化超过阈值，立即触发自动回退",
    },
]


# ═══════════════════════════════════════════════════════════════
#  故障知识库
# ═══════════════════════════════════════════════════════════════

KNOWLEDGE_ENTRIES: List[Dict[str, Any]] = [
    {
        "id": "K001",
        "fault_pattern": "传输板卡退化 → 回传带宽下降 → 小区拥塞",
        "occurrences": 3,
        "typical_scenario": "大型活动散场时突发高负载，暴露出老化板卡的性能瓶颈",
        "best_practice": "流量牵引 + 邻区临时扩容（一次成功率 95%）",
        "lessons_learned": [
            "板卡预防性更换应在大活动前 72 小时完成",
            "远程复位可能触发保护倒换失败，仅作为升级处置手段",
            "SON 自动邻区优化可提前分担 30% 负载",
        ],
        "resolution_time_avg_minutes": 8,
    },
    {
        "id": "K002",
        "fault_pattern": "IoT 批量注册 → AMF 过载 → PDU 会话失败",
        "occurrences": 2,
        "typical_scenario": "智能设备固件批量升级导致信令风暴",
        "best_practice": "分阶段注册限流 + AMF 过载保护（一次成功率 90%）",
        "lessons_learned": [
            "固件升级应分批次、分时段进行，单批次 ≤ 2000 台",
            "AMF 需预设过载保护阈值（CPU > 80% 触发流控）",
            "NB-IoT 终端应配置随机接入退避算法",
        ],
        "resolution_time_avg_minutes": 12,
    },
    {
        "id": "K003",
        "fault_pattern": "光缆中断 → 保护倒换失败 → 批量退服",
        "occurrences": 5,
        "typical_scenario": "市政施工挖断光缆，保护路由同管道敷设导致同时中断",
        "best_practice": "应急微波中继恢复关键站点 + 现场熔接（一次成功率 70%）",
        "lessons_learned": [
            "保护路由应与主路由物理分离（不同管道/不同方向）",
            "高价值区域应预置应急微波设备",
            "关键业务（120/政务）须有独立卫星备份链路",
        ],
        "resolution_time_avg_minutes": 15,
    },
    {
        "id": "K004",
        "fault_pattern": "小区拥塞 → 切换失败 → 用户体验下降",
        "occurrences": 12,
        "typical_scenario": "突发人流聚集引发局部高负载",
        "best_practice": "负载均衡参数调整 + 临时扩容",
        "lessons_learned": [
            "大型活动保障应提前 24 小时部署临时基站",
            "实时 KPI 监控阈值应动态调整（日常 vs 活动模式）",
            "用户投诉关键词可辅助快速定位故障区域",
        ],
        "resolution_time_avg_minutes": 8,
    },
]


# ═══════════════════════════════════════════════════════════════
#  RuleEngine
# ═══════════════════════════════════════════════════════════════

class NetworkRuleEngine:
    """网络故障处置规则引擎。

    提供三个核心能力：
    1. match_rules()    — 根据当前故障条件匹配适用的处置规则
    2. query_knowledge() — 根据故障模式查询历史知识和最佳实践
    3. explain()        — 生成可解释的决策理由
    """

    def __init__(self):
        self.rules = FAULT_RULES
        self.knowledge = KNOWLEDGE_ENTRIES

    # ── 规则匹配 ──

    def match_rules(
        self,
        incident_id: str,
        category: str = "",
        diagnosis: Optional[Dict[str, Any]] = None,
        impact: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """根据当前故障条件，匹配所有适用的处置规则（按优先级排序）。"""
        matched = []
        for rule in self.rules:
            if self._rule_matches(rule, incident_id, category, diagnosis, impact):
                matched.append(rule)
        matched.sort(key=lambda r: r.get("priority", 99))
        return matched

    @staticmethod
    def _rule_matches(
        rule: Dict[str, Any],
        incident_id: str,
        category: str,
        diagnosis: Optional[Dict[str, Any]],
        impact: Optional[Dict[str, Any]],
    ) -> bool:
        cond = rule.get("condition", {})
        if not cond:  # 空条件 = 全局规则，始终匹配
            return True

        # 场景类别匹配
        if "category" in cond and cond["category"] != category:
            return False

        # 最少受影响用户
        if "min_affected_users" in cond:
            users = (impact or {}).get("affected_users", 0)
            if users < cond["min_affected_users"]:
                return False

        # 最少 VIP 用户
        if "min_vip_users" in cond:
            vip = (impact or {}).get("vip_users", 0)
            if vip < cond["min_vip_users"]:
                return False

        # 关键服务包含检查
        if "critical_services_contains" in cond:
            services = (impact or {}).get("priority_services", [])
            keywords = cond["critical_services_contains"]
            if not any(kw in " ".join(services) for kw in keywords):
                return False

        # 告警关键词匹配（支持中文子串匹配）
        if "alarm_keywords" in cond:
            evidence_str = " ".join(str(e) for e in (diagnosis or {}).get("evidence", []))
            keywords = cond["alarm_keywords"]
            if not any(kw in evidence_str for kw in keywords):
                return False

        return True

    # ── 知识查询 ──

    def query_knowledge(
        self,
        incident_pattern: str = "",
        max_results: int = 3,
    ) -> List[Dict[str, Any]]:
        """根据故障模式查询历史知识条目。

        匹配逻辑：检查故障模式中的核心词是否出现在知识条目的模式描述中。
        对中文文本使用子串包含匹配，而非依赖空格分词。
        """
        if not incident_pattern:
            return self.knowledge[:max_results]

        # 提取核心关键词（中文字符序列 + 英文单词）
        import re
        # 匹配长度为 2-4 的中文字符串（滑动窗口切分）
        chinese_chars = re.findall(r'[一-鿿]+', incident_pattern)
        tokens = []
        for chunk in chinese_chars:
            for size in [4, 3, 2]:
                for i in range(len(chunk) - size + 1):
                    tokens.append(chunk[i:i+size])
        # 加上英文/数字 token
        tokens += re.findall(r'[a-zA-Z0-9-]{2,}', incident_pattern)
        # 去重，优先保留较长的 token
        tokens = sorted(set(tokens), key=len, reverse=True)
        if not tokens:
            tokens = [incident_pattern[:10]]

        scored = []
        for entry in self.knowledge:
            entry_text = entry["fault_pattern"]
            score = 0
            matched_keywords = []
            for token in tokens:
                if token in entry_text:
                    score += 1
                    matched_keywords.append(token)
            if score > 0:
                scored.append((score, entry))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [entry for _, entry in scored[:max_results]]

    def find_similar_incidents(self, root_cause: str) -> List[Dict[str, Any]]:
        """查找与当前根因相似的历史事件。"""
        return self.query_knowledge(incident_pattern=root_cause)

    # ── 决策解释 ──

    def explain_decision(
        self,
        selected_strategy: str,
        matched_rules: List[Dict[str, Any]],
        similar_incidents: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """生成可解释的决策理由。

        返回结构化的解释，可直接展示给运维人员和评委。
        """
        applied_rules = [
            r for r in matched_rules
            if r.get("recommend_strategy") == selected_strategy
        ]

        # 规则驱动的理由
        rule_reasons = []
        for rule in applied_rules:
            rule_reasons.append({
                "rule_id": rule["id"],
                "rule_name": rule["name"],
                "reason": rule.get("reason", ""),
                "evidence": rule.get("evidence", ""),
            })

        # 知识驱动的理由
        knowledge_reasons = []
        for entry in similar_incidents[:2]:
            knowledge_reasons.append({
                "knowledge_id": entry["id"],
                "pattern": entry["fault_pattern"],
                "best_practice": entry.get("best_practice", ""),
                "historical_occurrences": entry.get("occurrences", 0),
                "avg_resolution_time": f"{entry.get('resolution_time_avg_minutes', '?')} 分钟",
            })

        return {
            "decision": selected_strategy,
            "explanation_type": "规则引擎 + 历史知识联合决策",
            "applied_rules": rule_reasons,
            "similar_historical_cases": knowledge_reasons,
            "confidence_note": (
                f"基于 {len(applied_rules)} 条匹配规则和 "
                f"{len(similar_incidents)} 个相似历史案例做出决策"
            ) if applied_rules or similar_incidents else "无匹配规则，使用默认策略排序",
        }

    # ── 约束检查 ──

    def check_constraints(self, strategy: str) -> List[Dict[str, Any]]:
        """检查选中策略是否违反全局约束规则。"""
        violations = []
        for rule in self.rules:
            constraint = rule.get("constraint", {})
            if not constraint:
                continue

            # 检查是否选择了应避免的策略
            if rule.get("avoid_strategy") == strategy:
                violations.append({
                    "rule_id": rule["id"],
                    "rule_name": rule["name"],
                    "violation": f"选择了应避免的策略: {strategy}",
                    "reason": rule.get("reason", ""),
                })

        return violations

    def to_dict(self) -> Dict[str, Any]:
        """导出规则库和知识库摘要。"""
        return {
            "total_rules": len(self.rules),
            "total_knowledge_entries": len(self.knowledge),
            "rules": [
                {"id": r["id"], "name": r["name"], "priority": r.get("priority", 99)}
                for r in sorted(self.rules, key=lambda x: x.get("priority", 99))
            ],
            "knowledge_coverage": [
                k["fault_pattern"] for k in self.knowledge
            ],
        }
