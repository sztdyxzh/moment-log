# Moment Log

本地优先的随手记录应用：随时写一句话，附图片或视频，记录时间和地点，按关键词、时间、地点和媒体类型回看。

## 快速开始

```bash
# 环境准备
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e .

# 初始化数据目录
python -m moment_log init

# 启动 Web UI
streamlit run app/ui.py
```

访问 http://localhost:8501

## 高德地图配置（可选）

在项目根目录创建 `.env` 文件：

```
AMAP_WEB_SERVICE_KEY="你的高德Web服务Key"
```

不配置则仅支持自动获取经纬度，不自动解析地点名称。

## CLI 使用

```bash
# 新增记录
python -m moment_log add "在静安寺吃面" \
  --image /path/to/photo.jpg \
  --video /path/to/clip.mp4 \
  --place "上海 静安寺" \
  --lat 31.223121 --lon 121.445144

# 搜索
python -m moment_log search "静安寺 面" --media-type image

# 统计
python -m moment_log stats
```

## Docker 部署

```bash
# 生成自签名 SSL 证书（定位功能需要 HTTPS）
mkdir -p nginx/certs
openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout nginx/certs/server.key \
  -out nginx/certs/server.crt \
  -subj "/CN=localhost"

# 启动
docker compose up -d
```

- HTTP 直连: http://localhost:8501（定位功能不可用）
- HTTPS（通过 Nginx）: https://localhost:8443（完整功能）

## 项目结构

| 路径 | 说明 |
|------|------|
| `moment_log/` | 核心库：CLI、数据模型、存储层、服务层、内部 API |
| `app/ui.py` | Streamlit Web UI |
| `tests/` | pytest 单元测试 |
| `nginx/` | Nginx 反向代理配置（HTTPS 终端） |
| `data/` | 运行时数据目录（不入版本控制） |

## 运行测试

```bash
pip install -e ".[dev]"
pytest
```

## 数据结构

每条记录包含：`text`、`created_at`、`captured_at`、`timezone`、`place_name`、`latitude`、`longitude`、`source_device`、`visibility`、`sync_state`、`media_items`

## 当前限制

- 浏览器定位依赖用户授权
- 暂无多端同步
- 暂无视频转码和缩略图生成
- 暂无账号体系
