# 网御·星盾 · 通信网络级联故障自愈智能体

> 基于 [Co-Sight 2.0](https://github.com/ZTE-AICloud/Co-Sight) 开源框架二次开发
> 7 智能体 DAG 协同 · 6 类工具联动 · 数字孪生预验证 · 验证失败自动回溯

把一条网络故障，变成一条可审计的自动处置链路：

```
感知 → 诊断 ∥ 影响评估 → 策略 → 数字孪生验证 → 执行审计 → 复盘
                              ↑______ 验证失败则自动回溯 ______|
```

诊断与影响评估并行执行；修复方案先在数字孪生沙箱里验证，通过才生成待人工审批工单，不通过自动回退（换策略 → 重诊断 → 人工兜底，最多 3 轮）。**全程不直接操作生产网。**

---

## 一、解决什么问题

大型活动散场、极端天气、市政施工等高压场景下，通信网络容易出现**级联故障**：一条链路异常，几分钟内演变成基站拥塞、业务卡顿、投诉激增。传统值班方式有两个结构性缺陷：

| 痛点 | 传统做法 | 后果 |
|------|---------|------|
| 告警风暴淹没根因 | 按告警等级排队处理 | 平均 45 分钟才定位根因 |
| 诊断依赖专家经验 | 人工逐层排查 | 首次修复成功率仅 50%–80% |
| 修复缺乏预验证 | 直接下发生产网 | 误操作可能扩大故障 |
| 缺少业务视角 | 只看网络指标 | 120 急救 / 政务等关键业务得不到优先保障 |
| 知识无法沉淀 | 事后人工写报告 | 同类故障反复发生 |

星盾把这套流程反过来做：**按因果距离排序（先修根因）+ 先仿真后执行（失败自动回溯）**。

---

## 二、核心能力

- **7 智能体 DAG**：感知、诊断、影响评估、策略、数字孪生验证、执行审计、复盘，诊断与影响评估并发。
- **6 类工具**：告警 / 性能 KPI / 拓扑 / 客户影响 / 数字孪生仿真 / 工单，统一 JSON 接口，适配器可替换为真实 OSS/NMS、ITSM。
- **级联故障因果图谱**：融合告警、KPI、拓扑、投诉，构建"根因→网络→业务→用户"因果图，BFS 找最长因果链，按因果距离排序。
- **数字孪生动态仿真**：告警分批涌现、KPI 带噪声漂移、投诉随时间累积；策略是否通过**基于当前网络状态动态判定**，支持 `intervention` 干预参数（现场改参数 → 决策自动变化，证明"非查表"）。
- **DAG 动态回溯（三级）**：策略级（换备选）→ 诊断级（重新推理）→ 降级兜底（人工处置），最多 3 轮，全程审计留痕。
- **业务价值驱动**：策略排序融合业务优先级（120 急救 > 政务 > 金融 > 普通）、VIP 保障、速度与风险平衡。
- **Co-Sight 原生接入**：7 角色映射为 Co-Sight `AgentInstance`，工具经 function-skill 注册为 LLM 可见函数，DAG 复用 Co-Sight `Plan` / `TaskManager` 并发引擎。

### 7 个智能体

| 序号 | 角色 | 职责 | 主要工具 |
|------|------|------|---------|
| 0 | 感知智能体 | 聚合告警、KPI、投诉 | `network_get_active_alarms`、`network_get_kpi_snapshot` |
| 1 | 诊断智能体 | 关联拓扑，定位根因与置信度 | `network_query_topology` |
| 2 | 影响评估智能体 | 评估用户/业务/风险（与诊断并行） | `network_get_customer_impact` |
| 3 | 策略智能体 | 生成分级修复方案并排序 | `network_generate_recovery_strategy` |
| 4 | 数字孪生验证智能体 | 沙箱预验证，失败触发回溯 | `network_simulate_recovery` |
| 5 | 执行审计智能体 | 创建待人工审批工单 | `network_create_change_ticket` |
| 6 | 复盘智能体 | 沉淀报告与知识条目 | `network_generate_postmortem` |

DAG 依赖：`{1:[0], 2:[0], 3:[1,2], 4:[3], 5:[4], 6:[5]}`

---

## 三、目录结构（核心部分）

```
提交材料_网御星盾/
├─ app/
│  ├─ network_guard/            # ★ 业务核心（7 智能体 / 6 工具 / 因果图谱 / 规则 / 孪生引擎）
│  │  ├─ orchestrator.py        #   DAG 编排 + 三级回溯
│  │  ├─ tools.py               #   6 类工具 + 4 场景数据 + 因果图谱 + 基准对比
│  │  ├─ twin_engine.py         #   数字孪生仿真引擎（数据随时间演变 + 干预）
│  │  ├─ rules.py               #   7 条处置规则 + 4 条历史知识库
│  │  └─ cosight_agents.py      #   Co-Sight 原生接入（AgentInstance / function-skill）
│  ├─ cosight/                  # Co-Sight 框架（Apache-2.0，见 LICENSE / NOTICE）
│  └─ agent_dispatcher/         # Co-Sight 调度层
├─ cosight_server/              # FastAPI 服务 + WebSocket + 前端 DAG 页面
│  ├─ deep_research/routers/network_guard.py
│  └─ web/network_guard_demo.html
├─ docs/                        # 技术方案文档 / 创新总结报告
├─ config/                      # 多角色 LLM 配置
├─ check.py                     # 零依赖自检（跑通 4 场景）
├─ network_guard_demo.py        # 独立 FastAPI 演示入口
├─ network_guard_workflow.json  # 工作流配置（角色 / DAG / 工具 / 回溯策略）
├─ requirements.txt             # 完整 Co-Sight 依赖
└─ .env_template                # 环境变量模板（复制为 .env 后填密钥）
```

---

## 四、快速开始

### 方式一：零依赖跑通核心逻辑（最快，推荐先试）

`app/network_guard` 核心编排只依赖 Python 标准库，无需安装任何第三方包：

```bash
python check.py
```

会依次跑通 4 个场景，校验 7 步全完成、回溯次数、成功率口径、干预改变决策等不变量。

> 需要 Python 3.10+。

### 方式二：打开可视化演示页面

```bash
pip install fastapi uvicorn websockets python-dotenv
python -m uvicorn network_guard_demo:app --host 127.0.0.1 --port 7789
```

- DAG 实时演示：`http://127.0.0.1:7789/demo`
- Swagger 接口：`http://127.0.0.1:7789/docs`
- 因果图谱：`http://127.0.0.1:7789/causal-graph`

### 方式三：完整 Co-Sight 原生模式

```bash
pip install -r requirements.txt
copy .env_template .env      # 填入 API_KEY / API_BASE_URL / MODEL_NAME
python -m uvicorn network_guard_demo:app --host 127.0.0.1 --port 7789
```

原生编排端点（LLM 自主调用工具，轨迹写回 Plan）：

```http
POST /api/nae-deep-research/v1/network-guard/cosight-native
Content-Type: application/json

{"incident_id": "concert_exit_5g", "llm_driven": true}
```

`llm_driven=false` 时走规则引擎确定性执行，无网络也可演示。

---

## 五、演示场景（仿真环境）

| 场景 | 类别 | 影响用户 | 恢复时长（传统 → 星盾） | 回溯 |
|------|------|---------|------------------------|------|
| 演唱会散场 5G 级联拥塞 | 大型活动 | 12,640 | 45 → 8 分钟 | 0 |
| IoT 批量上线信令风暴 | IoT/核心网 | 8,200 | 60 → 12 分钟 | 0 |
| 骨干光缆双向中断 | 传输/基础设施 | 34,500 | 180 → 15 分钟 | 0 |
| 体育场决赛散场极限负载 | 大型活动 | 28,000 | 60 → 20 分钟 | **2** |

> 数值为**仿真环境设计值**，非生产实测；体育场场景邻区全部满载，系统自动回溯 2 次后改用"应急基站 + 负载均衡组合方案"。

**干预演示**：把邻区容量设为 40%，首选"流量牵引"会被判不可行，系统自动改选"紧急载波聚合"——现场可演示"参数一变，决策就变"。

```bash
# 命令行直接体验干预
python -c "from app.network_guard.twin_engine import NetworkTwinEngine; from app.network_guard.tools import NetworkOpsToolkit; from app.network_guard.orchestrator import NetworkGuardOrchestrator; r=NetworkGuardOrchestrator(toolkit=NetworkOpsToolkit(NetworkTwinEngine('concert_exit_5g', seed=42, intervention={'neighbor_capacity_pct':40}))).run_demo('concert_exit_5g'); print(r['solution'])"
```

---

## 六、边界与数据说明

- 演示数据为**数字孪生仿真生成**，不含任何真实用户或运营商数据；
- 所有指标为**仿真环境设计值**，不是生产实测；
- 系统**不直接操作生产网**，所有变更停在"待人工审批"；
- 生产接入只需替换 `tools.py` 中 6 类工具的数据源（OSS/NMS、性能管理、拓扑、投诉、ITSM），编排与智能体零改动。

---

## 七、归属与许可

- 本仓库基于 **Co-Sight 2.0**（中兴通讯开源，Apache-2.0）二次开发，框架版权归原项目所有，详见 `LICENSE` 与 `NOTICE.md`；
- `app/network_guard/` 业务层（7 角色编排、因果图谱、规则引擎、数字孪生引擎、前端演示页）为在本框架上的二次开发成果；
- 技术方案与创新点详见 `docs/技术方案文档_网御星盾.md`、`docs/创新总结报告_网御星盾.md`。

---

## 引用

若本项目对你有帮助，欢迎引用 Co-Sight 原始工作：

```bibtex
@article{zhang2025cosight,
  title={Co-Sight: Enhancing LLM-Based Agents via Conflict-Aware Meta-Verification and Trustworthy Reasoning with Structured Facts},
  author={Zhang, Hongwei and others},
  journal={arXiv preprint arXiv:2510.21557},
  year={2025}
}
```
