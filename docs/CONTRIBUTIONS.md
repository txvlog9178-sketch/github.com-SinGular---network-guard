# 我的贡献与代码边界（CONTRIBUTIONS）

> 本仓库是「在 Co-Sight 2.0 开源框架基础上二次开发」的产物。为便于评审 / 面试快速判断，
> 这里明确区分**框架代码**与**本人二次开发**部分。详见 `NOTICE.md`。

## 一、仓库构成

- **Co-Sight 2.0 框架**（Apache-2.0，版权归中兴通讯 / 原作者）——提供多智能体运行时、工具注册、
  前端 DAG 可视化、搜索/代码/文件等通用工具。
- **网御·星盾应用层**（本人二次开发）——提供通信网络故障处置的领域模型、编排、算法与演示。

## 二、代码归属

| 模块 / 文件 | 归属 | 说明 |
|---|---|---|
| `app/network_guard/orchestrator.py` | **本人** | 7 智能体 DAG 编排 + 三级动态回溯 |
| `app/network_guard/tools.py` | **本人** | 6 类工具 + 4 场景数据 + 因果图谱 + 性能基准 |
| `app/network_guard/twin_engine.py` | **本人** | 数字孪生动态仿真引擎（含干预参数） |
| `app/network_guard/rules.py` | **本人** | 规则引擎（7 规则）+ 知识库（4 案例） |
| `app/network_guard/cosight_agents.py` | **本人** | Co-Sight 原生接入：7 角色 → AgentInstance、工具 function-skill 注册 |
| `cosight_server/deep_research/routers/network_guard.py` | **本人** | FastAPI 路由 + WebSocket 实时推送 |
| `cosight_server/web/network_guard_demo.html` | **本人** | 实时 DAG 可视化页面 |
| `network_guard_demo.py` / `check.py` / `tests/` / `network_guard_workflow.json` | **本人** | 独立演示入口 / 自检 / 单元测试 / 工作流配置 |
| `app/cosight/**`、`app/agent_dispatcher/**`、`app/common/**` | Co-Sight 框架 | 多智能体运行时与调度（上游代码） |
| `cosight_server/**`（除 network_guard 相关） | Co-Sight 框架 | Web 服务与通用路由 |
| `tools/**`、`CoSight.py`、`llm.py`、`config/**` | Co-Sight 框架 | 打包脚本、入口、配置 |

> 说明：`app/network_guard/` 目录下的业务文件均基于框架提供的 `Plan` 等数据结构编写，属二次开发成果；
> 框架本身未做原创声明。

## 三、本人承担的核心工作

1. **领域建模**：把通信运维的告警 / KPI / 拓扑 / 投诉抽象为统一工具接口与场景数据结构；
2. **编排算法**：7 角色 DAG 并发编排、三级动态回溯及其状态机不变量；
3. **算法实现**：级联故障因果图谱（BFS 最长因果链）、规则引擎加权排序、知识库中文检索；
4. **数字孪生**：随时间演变的数据源 + 基于网络状态的动态判定 + 干预驱动决策；
5. **工程化**：独立演示入口、零依赖自检、pytest 用例、Docker、CI、启动脚本健壮化、文档。

## 四、数据声明

- 所有场景数据由数字孪生仿真生成，**不含任何真实用户或运营商数据**；
- 性能指标为**仿真环境设计值**，非生产实测，基线参考公开行业口径设定。

## 五、面试/评审口径

> "框架能力（多智能体运行时、DAG 可视化）来自 Co-Sight 开源项目；我在其上完成了通信网络故障处置的
> 领域建模、编排与回溯算法、因果图谱、规则引擎、数字孪生引擎和整套工程化。哪些是我写的，
> CONTRIBUTIONS 里逐文件标明了。"
