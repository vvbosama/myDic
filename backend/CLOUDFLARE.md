# Cloudflare Workers + Hyperdrive + Neon 部署

Phase 4 方案 B 使用以下拓扑：

```text
微信小程序
    ↓ HTTPS
Cloudflare Python Worker（FastAPI）
    ├─ Hyperdrive → Neon 免费 PostgreSQL
    └─ Workers AI → @cf/zai-org/glm-4.7-flash
```

Cloudflare Python Workers 使用同步 SQLAlchemy 适配层。本地开发继续使用异步 SQLAlchemy + PostgreSQL。`cloudflare_entry.py` 会在第一次请求前读取 Hyperdrive connection string 和 Workers AI binding。

## 需要准备

1. Cloudflare 账号并启用 Workers AI。
2. Neon 免费 PostgreSQL 数据库和连接字符串。
3. Hyperdrive 配置。
4. Cloudflare API Token，权限至少包含 Workers 部署、Hyperdrive 配置和 Workers AI 使用权限。

## 创建 Hyperdrive

在 `backend` 目录执行：

```powershell
npx wrangler login
npx wrangler hyperdrive create expression-network-db --connection-string="postgresql://USER:PASSWORD@HOST/DATABASE?sslmode=require"
```

把命令输出的配置 ID 填入 `backend/wrangler.toml` 的 `REPLACE_WITH_HYPERDRIVE_ID`。

## 初始化 Neon 数据库

用 Neon 提供的连接字符串配置一次本地环境，然后执行迁移：

```powershell
$env:DATABASE_URL="postgresql+asyncpg://USER:PASSWORD@HOST/DATABASE?ssl=require"
Set-Location backend
python -m alembic upgrade head
python -m app.seed
```

## 本地预览 Cloudflare Worker

Cloudflare Python Workers 当前要求 Python 3.13 或更高版本。安装 `uv` 后：

```powershell
Set-Location backend
uv sync --extra cloudflare
uv run pywrangler dev
```

## 部署

```powershell
Set-Location backend
uv run pywrangler deploy
```

部署完成后会得到一个 `workers.dev` HTTPS 地址。将小程序构建时的 API 地址设置为：

```powershell
$env:APP_API_BASE_URL="https://你的-worker.workers.dev/api/v1"
$env:APP_DATA_MODE="api"
Set-Location ..\miniapp
npm run build:weapp
```

然后在微信公众平台将该 Worker 域名加入 `request 合法域名`。

## 重要配置

`backend/wrangler.toml` 已默认配置：

- `AI_PROVIDER=cloudflare-workers-ai`
- `AI_MODEL=@cf/zai-org/glm-4.7-flash`
- `AI` Workers AI binding
- `HYPERDRIVE` PostgreSQL binding

Workers AI 免费计划每天有 10,000 Neurons 免费额度。超过额度后请求会失败，需要升级 Workers Paid。Neon 免费层和 Cloudflare 免费额度属于两个独立服务，均需在各自控制台确认当前额度。

## 当前限制

- 本地 `start-phase2-preview.ps1` 继续使用 Docker PostgreSQL 和异步 SQLAlchemy。
- Cloudflare Worker 使用同步 SQLAlchemy + `pg8000`，这是为了适配 Python Workers 当前对异步 SQLAlchemy 的限制。
- `alembic` 和 `seed` 在本地或 CI 执行，Worker 启动时不执行迁移。
- 用户登录仍属于 Phase 4 后续工作，当前 Worker 继续使用 `DEV_USER_ID`。
