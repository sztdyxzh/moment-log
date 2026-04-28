FROM python:3.11-slim

WORKDIR /app

# 先安装依赖（利用 Docker 层缓存，源码变动时不会重复安装）
COPY pyproject.toml ./
COPY moment_log/ ./moment_log/
RUN pip install --no-cache-dir . && pip install --no-cache-dir watchdog

# 复制 Streamlit 配置及应用代码
COPY .streamlit/ ./.streamlit/
COPY app/ ./app/

# 数据目录（运行时通过 volume 挂载持久化）
RUN mkdir -p /app/data

# 容器环境变量
ENV MOMENT_LOG_UI_HOST=0.0.0.0
ENV MOMENT_LOG_UI_PORT=8501
ENV MOMENT_LOG_INTERNAL_API_HOST=0.0.0.0
ENV MOMENT_LOG_INTERNAL_API_PORT=8765
ENV MOMENT_LOG_DATA_ROOT=/app/data
ENV MOMENT_LOG_LOG_LEVEL=INFO

EXPOSE 8501 8765

CMD ["streamlit", "run", "app/ui.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.enableXsrfProtection=false", "--server.enableCORS=false"]
