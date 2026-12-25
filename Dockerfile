# syntax=docker/dockerfile:1
# 网御·星盾 演示服务镜像（仅核心演示依赖；如需 Co-Sight 原生 LLM 能力请改用 requirements.txt）
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    WORKSPACE_PATH=/app/work_space

WORKDIR /app

# 先装依赖，利用镜像层缓存
COPY requirements-core.txt ./
RUN pip install --no-cache-dir -r requirements-core.txt

# 再拷贝源码
COPY . .

RUN mkdir -p /app/work_space

EXPOSE 7789

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:7789/health').status==200 else 1)"

# 启动 FastAPI 演示服务
CMD ["python", "-m", "uvicorn", "network_guard_demo:app", "--host", "0.0.0.0", "--port", "7789"]
