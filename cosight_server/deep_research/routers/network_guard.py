"""网御·星盾演示 API。"""

import asyncio
import json
import queue
import threading
import time
import uuid
from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.network_guard import NetworkGuardOrchestrator
from cosight_server.sdk.common.api_result import json_result


networkGuardRouter = APIRouter(tags=["network-guard"])
orchestrator = NetworkGuardOrchestrator()


class DemoRequest(BaseModel):
    incident_id: str = Field(default="concert_exit_5g",
                             description="内置演示事件 ID（4 个可用）：concert_exit_5g=演唱会散场5G级联拥塞 / core_signaling_storm=IoT信令风暴 / backbone_fiber_cut=骨干光缆中断 / stadium_extreme_congestion=体育场极限负载(自然回溯)")
    force_backtrack: bool = Field(default=False, description="强制触发回溯（演示用）")
    llm_driven: bool = Field(default=True, description="Co-Sight 原生模式：true=LLM 工具链，false=规则引擎确定性执行")
    seed: int | None = Field(default=None, description="数字孪生仿真随机种子（None=每次运行随机，固定值=可复现）")
    intervention: dict | None = Field(default=None, description="网络状态干预参数，如 {'neighbor_capacity_pct': 40} 邻区容量不足")


@networkGuardRouter.get("/network-guard/scenarios")
def list_scenarios():
    """获取可演示的脱敏通信网络故障场景。"""
    return json_result(0, "success", orchestrator.available_scenarios())


@networkGuardRouter.post("/network-guard/demo")
def run_demo(request: DemoRequest):
    """运行多智能体 DAG、工具调用与数字孪生验证的完整演示。"""
    try:
        orch = orchestrator
        if request.force_backtrack:
            from app.network_guard.tools import NetworkOpsToolkit
            class _BDT(NetworkOpsToolkit):
                cc = 0
                def simulate_recovery(self, s, i='concert_exit_5g'):
                    self.cc += 1; r = super().simulate_recovery(s, i)
                    if self.cc <= 2: r['approved'] = False; r['reason'] = f'[回溯演示 #{self.cc}] 模拟验证失败'
                    return r
            orch = NetworkGuardOrchestrator(toolkit=_BDT())
        return json_result(0, "success", orch.run_demo(request.incident_id))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@networkGuardRouter.post("/network-guard/cosight-native")
def run_cosight_native(request: DemoRequest):
    """以 Co-Sight 原生 Agent 体系运行星盾 DAG。

    与 /network-guard/demo 的区别：
    - demo:        确定性编排（演示稳定、速度快）
    - cosight-native: 每个角色是独立 Co-Sight AgentInstance（BaseAgent），
      工具通过 Co-Sight function-skill 注册机制暴露给 LLM，
      DAG 复用 Co-Sight Plan + get_ready_steps 并发引擎。

    请求体:
        {"incident_id": "concert_exit_5g",
         "force_backtrack": false,
         "llm_driven": true}   # llm_driven=false 时走规则引擎确定性执行（无网络兜底）
    """
    try:
        from app.network_guard.cosight_agents import run_cosight_native as _run_native
        llm_driven = getattr(request, "llm_driven", True)
        result = _run_native(request.incident_id, llm_driven=llm_driven,
                             seed=request.seed, intervention=request.intervention)
        return json_result(0, "success", result)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Co-Sight 原生编排执行失败: {exc}") from exc


@networkGuardRouter.get("/network-guard/workflow-config")
def export_workflow_config(fmt: str = Query(default="json", description="导出格式：json 或 yaml")):
    """导出 Co-Sight 工作流配置文件（比赛必交材料）。

    包含智能体角色定义、DAG 结构、工具接口、回溯策略等完整配置。
    支持 JSON 和 YAML 两种格式。
    """
    config = orchestrator.export_workflow_config(fmt)
    if fmt == "yaml":
        try:
            import yaml
            yaml_str = yaml.dump(config, allow_unicode=True, default_flow_style=False, sort_keys=False)
            return PlainTextResponse(content=yaml_str, media_type="application/x-yaml")
        except ImportError:
            pass  # 降级为 JSON
    return json_result(0, "success", config)


@networkGuardRouter.get("/network-guard/workflow-config/download")
def download_workflow_config(fmt: str = Query(default="json", description="文件格式：json 或 yaml")):
    """下载工作流配置文件。"""
    config = orchestrator.export_workflow_config(fmt)
    if fmt == "yaml":
        try:
            import yaml
            yaml_str = yaml.dump(config, allow_unicode=True, default_flow_style=False, sort_keys=False)
            return PlainTextResponse(
                content=yaml_str,
                media_type="application/x-yaml",
                headers={"Content-Disposition": "attachment; filename=network_guard_workflow.yaml"},
            )
        except ImportError:
            pass
    return PlainTextResponse(
        content=json.dumps(config, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=network_guard_workflow.json"},
    )


# ═══════════════════════════════════════════════════════════════
#  WebSocket 实时推送 DAG 进度
# ═══════════════════════════════════════════════════════════════

@networkGuardRouter.websocket("/network-guard/demo-stream")
async def demo_stream(websocket: WebSocket):
    """WebSocket 端点：实时推送 DAG 每个步骤的执行进度。

    客户端连接后发送 JSON:
        {"incident_id": "concert_exit_5g"}

    服务端实时推送:
        {"type": "lui-message-manus-step", "content": {...plan...}}
        {"type": "control-status-message", "content": {"status": "finished_successfully"}}
    """
    await websocket.accept()

    # 用于跨线程通信的队列
    progress_queue: queue.Queue[dict] = queue.Queue()
    running = True

    def on_progress(data: dict) -> None:
        """orchestrator 回调：将进度数据放入队列。"""
        if running:
            progress_queue.put(data)

    async def send_loop():
        """从队列取出数据并推送到 WebSocket。"""
        while running:
            try:
                # 非阻塞检查队列
                try:
                    data = progress_queue.get(timeout=0.1)
                except queue.Empty:
                    await asyncio.sleep(0.05)
                    continue

                await websocket.send_json({
                    "topic": "network-guard-demo",
                    "data": {
                        "type": data.get("type", "lui-message-manus-step"),
                        "uuid": msg_uuid,
                        "timestamp": int(time.time() * 1000),
                        "from": "ai",
                        "changeType": "replace",
                        "initData": data.get("content", {}),
                        "status": "in_progress",
                    }
                })
            except WebSocketDisconnect:
                break
            except Exception:
                break

    try:
        # 接收客户端请求
        raw = await websocket.receive_text()
        try:
            req = json.loads(raw)
            incident_id = req.get("incident_id", "concert_exit_5g")
            demo_delay = float(req.get("demo_delay", 0.8))
            force_backtrack = req.get("force_backtrack", False)
        except (json.JSONDecodeError, ValueError):
            incident_id = "concert_exit_5g"
            demo_delay = 0.8

        msg_uuid = str(uuid.uuid4())

        # 发送开始消息
        await websocket.send_json({
            "topic": "network-guard-demo",
            "data": {
                "type": "lui-message-manus-step",
                "uuid": msg_uuid,
                "timestamp": int(time.time() * 1000),
                "from": "ai",
                "changeType": "replace",
                "initData": {
                    "title": "网御·星盾｜通信网络级联故障自愈",
                    "steps": orchestrator.STEPS,
                    "step_statuses": {s: "not_started" for s in orchestrator.STEPS},
                    "dependencies": {str(k): v for k, v in orchestrator.DEPENDENCIES.items()},
                    "progress": {"total": 7, "completed": 0, "in_progress": 0, "blocked": 0, "not_started": 7},
                },
                "status": "in_progress",
            }
        })

        # 创建带延时的编排器实例（演示模式）
        tk = None
        if force_backtrack:
            from app.network_guard.tools import NetworkOpsToolkit as TK
            class BacktrackDemoToolkit(TK):
                call_count = 0
                def simulate_recovery(self, strategy, incident_id='concert_exit_5g'):
                    self.call_count += 1
                    result = super().simulate_recovery(strategy, incident_id)
                    if self.call_count <= 2:
                        result['approved'] = False
                        result['reason'] = f'[回溯演示 #{self.call_count}] 模拟数字孪生验证失败'
                    return result
            tk = BacktrackDemoToolkit()
        demo_orch = NetworkGuardOrchestrator(toolkit=tk, demo_delay=demo_delay)

        # 在后台线程运行编排器，通过回调推送进度
        send_task = asyncio.create_task(send_loop())

        def run_in_thread():
            try:
                demo_orch.run_demo_streaming(incident_id, on_progress=on_progress)
            except Exception:
                pass
            finally:
                nonlocal running
                running = False

        thread = threading.Thread(target=run_in_thread, daemon=True)
        thread.start()

        # 不阻塞事件循环地等待线程完成
        while thread.is_alive():
            await asyncio.sleep(0.1)

        running = False
        await send_task

        # 发送完成消息
        await websocket.send_json({
            "topic": "network-guard-demo",
            "data": {
                "type": "control-status-message",
                "uuid": msg_uuid,
                "timestamp": int(time.time() * 1000),
                "from": "ai",
                "initData": {"status": "finished_successfully"},
            }
        })

    except WebSocketDisconnect:
        pass
    finally:
        running = False
