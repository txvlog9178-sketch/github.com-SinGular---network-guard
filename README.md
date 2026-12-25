# 网御·星盾 · 通信网络级联故障自愈智能体

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-Apache--2.0-green)
![Tests](https://img.shields.io/badge/tests-pytest-brightgreen)
[![CI](https://github.com/txvlog9178-sketch/github.com-SinGular---network-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/txvlog9178-sketch/github.com-SinGular---network-guard/actions/workflows/ci.yml)
![Docker](https://img.shields.io/badge/docker-ready-2496ED)

> 一个把「找根因 → 出方案 → 先仿真 → 再执行」做成**自动、可审计、可回溯**闭环的多智能体系统。
> 基于 [Co-Sight 2.0](https://github.com/ZTE-AICloud/Co-Sight) 开源框架二次开发 · 7 智能体 DAG · 数字孪生预验证 · 三级动态回溯。

---

## ✨ 项目亮点

- **7 智能体 DAG 协同**：感知 → 诊断 ∥ 影响评估 → 策略 → 数字孪生验证 → 执行审计 → 复盘，诊断与影响评估并发执行。
- **先仿真、后执行**：修复方案先进数字孪生沙箱验证，通过才生成「待人工审批」工单，**绝不直接改生产网**。
- **三级动态回溯**：验证失败自动回退（换策略 → 重诊断 → 人工兜底，最多 3 轮），全程审计留痕。
- **数字孪生动态判定（非查表）**：数据随时间演变、判定基于当前网络状态，支持 `intervention` 干预参数——**改参数，决策就变**。
- **因果图谱排序**：按「根因→网络→业务→用户」因果距离排序，而非告警数量。
- **工程化完备**：`pytest` 单元测试 + `check.py` 零依赖自检 + GitHub Actions 多版本 CI + `Docker` 一键启动 + 依赖分层。

## 🎬 效果预览

运行后打开 `http://127.0.0.1:7789/demo` 可看到 7 步 DAG 实时推进、回溯连线与结果面板（诊断/因果图谱/策略/验证/基准/工单/复盘）。

| 场景 | 类别 | 影响用户 | 恢复时长（传统 → 星盾） | 回溯 |
|------|------|---------|------------------------|------|
| 演唱会散场 5G 级联拥塞 | 大型活动 | 12,640 | 45 → 8 分钟 | 0 |
| IoT 批量上线信令风暴 | IoT/核心网 | 8,200 | 60 → 12 分钟 | 0 |
| 骨干光缆双向中断 | 传输/基础设施 | 34,500 | 180 → 15 分钟 | 0 |
| 体育场决赛散场极限负载 | 大型活动 | 28,000 | 60 → 20 分钟 | **2** |

> 数值为**仿真环境设计值**，非生产实测。体育场场景邻区全部满载，系统自动回溯 2 次后改用「应急基站 + 负载均衡组合方案」。

## 🏗️ 系统架构

```
接入层   FastAPI REST + WebSocket + 前端 DAG 可视化
   │
编排层   NetworkGuardOrchestrator（DAG 引擎：并发分支 / 三级回溯 / Plan 审计）
   │
能力层   6 类工具 · 数字孪生引擎 · 规则引擎(7 规则) · 知识库(4 案例)
   │
数据层   4 类故障场景数据 + 数字孪生仿真引擎
   │
适配层   OSS/NMS · 性能管理 · 拓扑 · 投诉 · ITSM（生产替换点，已预留）
```

```
感知(0) → 诊断(1) ∥ 影响评估(2) → 策略(3) → 数字孪生验证(4) → 执行审计(5) → 复盘(6)
                                       ↑________ 验证失败则自动回溯 ________|
```

> 更完整的设计（分层、回溯状态机、孪生判定、设计权衡）见 **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**。

## 🧠 核心能力

**7 个智能体**

| 序号 | 角色 | 职责 | 主要工具 |
|------|------|------|---------|
| 0 | 感知 | 聚合告警、KPI、投诉 | `network_get_active_alarms` / `network_get_kpi_snapshot` |
| 1 | 诊断 | 关联拓扑定位根因（∥ 2） | `network_query_topology` |
| 2 | 影响评估 | 评估用户/业务/风险（∥ 1） | `network_get_customer_impact` |
| 3 | 策略 | 生成分级方案并排序 | `network_generate_recovery_strategy` |
| 4 | 数字孪生验证 | 沙箱预验证，失败回溯 | `network_simulate_recovery` |
| 5 | 执行审计 | 创建待人工审批工单 | `network_create_change_ticket` |
| 6 | 复盘 | 沉淀报告与知识条目 | `network_generate_postmortem` |

**6 类工具**：告警 / 性能 KPI / 拓扑 / 客户影响 / 数字孪生仿真 / 工单，统一 JSON 接口，适配器可替换为真实系统。

## 🚀 快速开始

### 方式一：Docker 一键启动（最省事）

```bash
docker compose up --build
# 打开 http://127.0.0.1:7789/demo
```

### 方式二：本地启动演示服务（仅核心依赖）

```bash
pip install -r requirements-core.txt
python -m uvicorn network_guard_demo:app --host 127.0.0.1 --port 7789
# DAG 演示 /demo · Swagger /docs · 因果图谱 /causal-graph
```

Windows 可直接双击 `启动网御星盾.bat`（自动检测 `.venv`/`python`，缺依赖会提示安装）。

### 方式三：零第三方依赖跑通核心逻辑（最快体验）

`app/network_guard` 核心编排只依赖 Python 标准库：

```bash
python check.py        # 端到端自检 4 场景
pytest -q              # 单元测试（需 pip install pytest）
```

### 方式四：完整 Co-Sight 原生模式（LLM 自主调用工具）

```bash
pip install -r requirements.txt
copy .env_template .env      # 填入 API_KEY / API_BASE_URL / MODEL_NAME
python -m uvicorn network_guard_demo:app --host 127.0.0.1 --port 7789
```

```http
POST /api/nae-deep-research/v1/network-guard/cosight-native
{"incident_id": "concert_exit_5g", "llm_driven": true}
```

## ✅ 测试与工程质量

| 能力 | 说明 |
|------|------|
| 单元测试 | `tests/test_network_guard.py`：覆盖 7 步闭环、回溯次数、结构化输出、成功率口径、孪生动态判定、干预决策、因果图谱、规则匹配 |
| 端到端自检 | `check.py`：零第三方依赖，跑通 4 场景不变量 |
| CI | `.github/workflows/ci.yml`：Python 3.10/3.11/3.12 跑 `check.py` + `pytest` + 演示应用导入 |
| 依赖分层 | `requirements-core.txt`（演示最小依赖） / `requirements.txt`（完整 Co-Sight） |
| 代码规范 | `pyproject.toml` 内置 `ruff` / `pytest` 配置 |

## 📁 目录结构

```
├─ app/network_guard/        ★ 业务核心：7 智能体编排 / 6 工具 / 因果图谱 / 规则 / 孪生引擎
│  ├─ orchestrator.py         DAG 编排 + 三级回溯
│  ├─ tools.py                6 类工具 + 4 场景数据 + 因果图谱 + 基准
│  ├─ twin_engine.py          数字孪生仿真引擎（动态数据 + 干预）
│  ├─ rules.py                7 规则 + 4 知识库
│  └─ cosight_agents.py       Co-Sight 原生接入（AgentInstance / function-skill）
├─ cosight_server/           FastAPI 服务 + WebSocket + 前端 DAG 页面
├─ tests/                    pytest 单元测试
├─ docs/                     架构文档 / 贡献边界 / 技术方案 / 创新报告
├─ check.py                  零依赖自检
├─ Dockerfile / docker-compose.yml
├─ requirements-core.txt / requirements.txt
└─ pyproject.toml
```

## 🧩 我的贡献

本仓库 = **Co-Sight 2.0 框架（Apache-2.0）+ 本人二次开发的应用层**。
哪些文件是本人原创、哪些来自框架，逐文件列在 **[docs/CONTRIBUTIONS.md](docs/CONTRIBUTIONS.md)**；归属与许可见 **[NOTICE.md](NOTICE.md)**。

## ⚖️ 边界与数据说明

- 演示数据为**数字孪生仿真生成**，不含任何真实用户或运营商数据；
- 所有指标为**仿真环境设计值**，非生产实测；
- 系统**不直接操作生产网**，所有变更停在「待人工审批」；
- 生产接入只需替换 `tools.py` 中 6 类工具的数据源，编排与智能体零改动。

## 🗺️ Roadmap

- [ ] 工具层 Adapter 接口化（Strategy 模式），把「换真实 OSS/NMS 只改数据源」落到代码结构
- [ ] 场景数据外置为 YAML/JSON 配置
- [ ] 接入 OpenTelemetry 链路追踪与结构化日志
- [ ] 前端结果面板响应式 / 深色主题

## 📄 许可与归属

- 基于 **Co-Sight 2.0**（Apache-2.0）二次开发，框架版权归原作者所有（见 `LICENSE` / `NOTICE.md`）；
- 业务层（`app/network_guard/` 等）为二次开发成果。

<details>
<summary>引用 Co-Sight 原始工作</summary>

```bibtex
@article{zhang2025cosight,
  title={Co-Sight: Enhancing LLM-Based Agents via Conflict-Aware Meta-Verification and Trustworthy Reasoning with Structured Facts},
  author={Zhang, Hongwei and others},
  journal={arXiv preprint arXiv:2510.21557},
  year={2025}
}
```
</details>
