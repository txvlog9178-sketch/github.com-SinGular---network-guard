# 归属与许可声明（NOTICE）

本仓库由 **Co-Sight 2.0 开源框架** + **网御·星盾应用层（二次开发）** 两部分组成。

## 一、第三方框架：Co-Sight

- **名称**：Co-Sight
- **版权**：Copyright 2025 ZTE Corporation
- **许可**：Apache License 2.0（见仓库根目录 `LICENSE`）
- **上游仓库**：https://github.com/ZTE-AICloud/Co-Sight
- **论文**：arXiv:2510.21557

本仓库中的框架代码（`app/cosight/`、`app/agent_dispatcher/`、`app/common/`、`cosight_server/`、`tools/`、`CoSight.py`、`llm.py`、`config/` 等）版权归原作者所有，按 Apache-2.0 条款使用，**非本仓库原创**。使用、分发请遵循 Apache-2.0，并保留原始版权与许可声明。

## 二、二次开发部分：网御·星盾

- **代码位置**：
  - `app/network_guard/`（`orchestrator.py`、`tools.py`、`twin_engine.py`、`rules.py`、`cosight_agents.py`）
  - `cosight_server/deep_research/routers/network_guard.py`
  - `cosight_server/web/network_guard_demo.html`
  - `network_guard_demo.py`、`network_guard_workflow.json`、`check.py`
- **内容**：7 智能体 DAG 编排、级联故障因果图谱、规则引擎与知识库、数字孪生动态仿真引擎、DAG 三级动态回溯、前端实时 DAG 可视化。

## 三、数据声明

- 演示场景数据由**数字孪生仿真**生成，**不含任何真实用户或运营商数据**。
- 所有性能指标均为**仿真环境设计值**，非生产实测。

## 四、使用限制

- 本仓库为演示 / 研究原型；
- 系统**不直接操作生产网**，所有变更停在"待人工审批"。
