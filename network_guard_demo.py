"""网御·星盾独立演示入口。

避免深度研究模块的可选依赖影响比赛现场演示：
    .venv\\Scripts\\python -m uvicorn network_guard_demo:app --host 127.0.0.1 --port 7789
"""

import os
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from cosight_server.deep_research.routers.network_guard import networkGuardRouter


app = FastAPI(
    title="网御·星盾",
    description="通信网络级联故障自愈超级智能体 - 数字孪生演示环境",
    version="1.0.0",
)
app.include_router(networkGuardRouter, prefix="/api/nae-deep-research/v1")


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "network-guard", "mode": "simulation_only"}


@app.get("/causal-graph", response_class=HTMLResponse)
def causal_graph_page():
    """级联故障因果图谱可视化（PPT 截图用）。"""
    html_path = os.path.join(
        os.path.dirname(__file__),
        "cosight_server", "web", "causal_graph.html"
    )
    if os.path.exists(html_path):
        with open(html_path, "r", encoding="utf-8") as f:
            return f.read()
    return "<h1>文件未找到</h1>"


@app.get("/", response_class=HTMLResponse)
@app.get("/demo", response_class=HTMLResponse)
def demo_page():
    """实时 DAG 可视化演示页面。"""
    html_path = os.path.join(
        os.path.dirname(__file__),
        "cosight_server", "web", "network_guard_demo.html"
    )
    if os.path.exists(html_path):
        with open(html_path, "r", encoding="utf-8") as f:
            return f.read()
    return "<h1>演示页面文件未找到，请确保 network_guard_demo.html 存在</h1>"
