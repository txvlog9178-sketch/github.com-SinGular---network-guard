"""交付前自检：跑通 4 个场景并核对关键不变量。

用法（仓库根目录）：
    python check.py

核心编排只依赖 Python 标准库，无需安装任何第三方包（Python 3.10+）。
"""

from __future__ import annotations

import logging
import os
import sys

# 保证从任意目录运行本脚本都能定位到 app.*
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.network_guard.orchestrator import NetworkGuardOrchestrator
from app.network_guard.tools import NetworkOpsToolkit
from app.network_guard.twin_engine import NetworkTwinEngine

logging.disable(logging.CRITICAL)

# 场景 -> (首次修复成功率提升口径, 期望回溯次数)
EXPECTED = {
    "concert_exit_5g": ("+30 个百分点", 0),
    "core_signaling_storm": ("+45 个百分点", 0),
    "backbone_fiber_cut": ("+15 个百分点", 0),
    "stadium_extreme_congestion": ("+55 个百分点", 2),
}

failures: list[str] = []


def check(condition: bool, message: str) -> None:
    print(("  PASS  " if condition else "  FAIL  ") + message)
    if not condition:
        failures.append(message)


def main() -> int:
    scenarios = [item["incident_id"] for item in NetworkGuardOrchestrator().available_scenarios()]
    check(len(scenarios) == 4, f"场景数量为 4（实际 {len(scenarios)}）")

    for scenario, (expected_success, expected_backtrack) in EXPECTED.items():
        result = NetworkGuardOrchestrator(
            toolkit=NetworkOpsToolkit(NetworkTwinEngine(scenario, seed=42))
        ).run_demo(scenario)

        steps = result["plan"]["steps"]
        check(len(steps) == 7, f"{scenario}：7 个步骤")
        check(all(step["status"] == "completed" for step in steps), f"{scenario}：全部步骤完成")
        check(
            result["backtrack_count"] == expected_backtrack,
            f"{scenario}：回溯 {expected_backtrack} 次（实际 {result['backtrack_count']}）",
        )

        solution = result["solution"]
        check(
            isinstance(solution, dict) and bool(solution.get("selected")),
            f"{scenario}：solution 为结构化对象且含选定策略",
        )
        check(result["safety"]["real_network_changes"] is False, f"{scenario}：不直接改生产网")

        success = next(
            m for m in result["benchmark"]["detailed_metrics"] if m["name"] == "首次修复成功率"
        )
        check(
            success["improvement"] == expected_success,
            f"{scenario}：成功率提升 {expected_success}（实际 {success['improvement']}）",
        )

    # 干预参数应改变决策
    base = NetworkGuardOrchestrator(
        toolkit=NetworkOpsToolkit(NetworkTwinEngine("concert_exit_5g", seed=42))
    ).run_demo("concert_exit_5g")
    intervened = NetworkGuardOrchestrator(
        toolkit=NetworkOpsToolkit(
            NetworkTwinEngine("concert_exit_5g", seed=42, intervention={"neighbor_capacity_pct": 40})
        )
    ).run_demo("concert_exit_5g")
    check(
        base["solution"]["selected"] != intervened["solution"]["selected"],
        "干预参数改变决策（邻区容量 40% → 换策略）",
    )

    print("-" * 50)
    print("全部通过" if not failures else f"{len(failures)} 项失败")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
