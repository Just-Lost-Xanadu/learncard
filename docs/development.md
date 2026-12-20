# LearnCard 开发与测试

[项目首页](../README.md) · [首次配置](../README.md#快速启动) · [使用指南](guide.md) · [接口约定](api.md) · [数据库结构](schema.sql)

以下命令从仓库根目录开始执行。服务启动后可查看[本地接口文档](http://localhost:8000/docs)。

## 代码导览

| 操作 | 页面或入口 | 服务端实现 |
| --- | --- | --- |
| 上传、取消和重试 | [资料库](../frontend/src/pages/Documents.tsx) | [资料接口](../backend/app/api/documents.py) 与 [后台任务](../backend/app/tasks/pipeline.py) |
| 长文摘录和来源定位 | [工作台](../frontend/src/pages/Workbench.tsx) | [本地摘录](../backend/app/services/extract.py) 与 [卡片接口](../backend/app/api/cards.py) |
| 领取到期卡片和评分 | [今日复习](../frontend/src/pages/Review.tsx) | [复习事务](../backend/app/api/review.py) 与 [排期计算](../backend/app/services/srs.py) |
| 目标和热力图 | [学习统计](../frontend/src/pages/Stats.tsx) | [统计接口](../backend/app/api/stats.py) |

## 运行机制

- React、TypeScript 和 Ant Design 构建前端，ECharts 按需加载统计图。Nginx 转发 `/api` 并关闭响应缓冲。
- FastAPI 按用户和文件摘要去重。API 与 Celery 通过共享卷访问上传文件。Redis 负责任务队列和短期进度，PostgreSQL 保存处理状态、原文块、卡片与复习记录。
- 页面通过 SSE 订阅进度，刷新后重新订阅未完成任务。完成状态以数据库为准。部分分块请求失败时保留可用结果并显示提示。失败和已取消的任务可直接重试。
- 复习使用简化的 SM-2 调度。评分时锁定卡片并检查是否到期，在同一事务内更新间隔和写入日志。统计按上海时区划分日期。删除卡片会同时删除其复习记录。
- 数据库结构由 Alembic 管理。Compose 默认只绑定本机端口。若后台进程意外中止，进行中的任务可能需要手动重新提交。

### 数据库版本

个人密钥固定使用 DeepSeek 官方接口和 deepseek-flash，优先于站点的可选 LLM_API_KEY。密钥用按账号派生的密钥加密保存，API 与 worker 必须使用相同、稳定的高强度 JWT_SECRET。更换它后需重新登录并重新填写个人密钥。公网部署请使用 HTTPS。任务队列只传文档 ID 和批次，换钥或删除后旧任务在下一次发起请求前停止。

API 启动时执行 Alembic 升级。初始版本 001 接管原有八张表，002 增加批次、预览、数量上限、暂停与收藏字段，003 增加游客到期时间和索引，004 增加个人密钥密文与文档任务的配置版本。旧资料的卡片保持原来的排期。升级已有环境前建议备份数据库和上传目录。在 backend 目录可运行 `python -m alembic current` 查看版本，使用 `python -m alembic check` 检查模型差异。Compose 等 API 健康检查通过后再启动前端和后台任务。

### 长文工作台

[双栏虚拟列表](../frontend/src/components/VirtualPane.tsx) 使用 TanStack Virtual。原文和卡片各自只挂载可视行及上下各 4 行缓冲，动态测量高度，宽度或字号变化时重新测量。搜索范围仍覆盖内存中的完整文本。按稳定 ID 查找目标行，再通过索引滚动到尚未挂载的段落或卡片。虚拟化减少页面节点，首次请求仍加载完整资料。

| 本地样本 | 分块 / 卡片 | 初始 DOM 元素数（原版 → 当前） | 输入到两次动画帧（原版 → 当前） |
| --- | ---: | ---: | ---: |
| 内置工作负载文档 | 191 / 190 | 6,454 → 379 | 97–186 → 11–20 ms |
| 20 万字符课堂记录 | 313 / 300 | 8,851 → 334 | 172–245 → 11–19 ms |

对照版本为 `560f0b0`。本机无头 Edge，1366 × 850，生产构建。用后端 `extract` 生成数据，模拟资料、段落和卡片接口，分别输入「节 → 节点 → 清空」和「窗 → 窗口 → 清空」，各重复三轮。记录输入事件至第二次 requestAnimationFrame 的范围，包含帧等待，仅作本机对照。20 万字符输入采用 [test_full_length_lecture](../backend/tests/test_api.py) 的样本构造方法。线上 INP、网络与服务端耗时需单独测量。

[跨屏回归](../frontend/tests/long-document.spec.ts) 用 240 段文档检查初始挂载量、末段搜索、字号切换、卡片反查和指定阅读位置恢复。

## 内置资料集成测试

完整集成测试在独立 PostgreSQL schema 和 Redis 测试库中提交全部资料包，逐卡检查来源，再连续评分 30 次并核对下一批的剩余数量与卡片 ID。

## 运行排查

- **无法连接 Docker 引擎**。先检查 Docker Desktop 是否完成启动，确认 `docker version` 能获取服务端版本。
- **资料长期排队**。执行 `docker compose logs --tail 80 worker backend redis`，检查任务是否被消费、后台进程是否能访问共享上传目录。
- **工作台有卡片，复习队列为空**。确认已将卡片加入计划、未暂停且到期，清除资料或收藏筛选后再查看。

## 本地开发

以下命令使用 PowerShell，在不同终端分别启动 API、后台任务和前端。先按[快速启动](../README.md#快速启动)步骤配置根目录的 `.env`，只启动数据库和队列。

```powershell
docker compose up -d postgres redis
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

```powershell
cd backend
.\.venv\Scripts\python.exe -m celery -A app.tasks.celery_app worker -l info --pool=solo
```

```powershell
cd frontend
npm ci
npm run dev
```

## 验证

在 `backend` 中执行 `python -m pytest -q`。未配置测试服务时跳过相应的集成测试。完整验证需要 PostgreSQL 16 和独立的 Redis 测试实例，参考 [持续集成配置](../.github/workflows/ci.yml)。

- `TEST_DATABASE_URL` 使用 SQLAlchemy 的 `postgresql+psycopg://` 连接串。每个用例创建独立 schema，结束时清理。
- `REDIS_URL` 和 `TEST_REDIS_URL` 设为相同的测试地址，启用 Celery 消费测试。测试使用固定的模型响应，不调用外部服务。
- 在 `frontend` 中执行 `npm ci` 和 `npm run build`，运行类型检查和生产构建。

### 浏览器流程测试

构建前端后，在已激活后端虚拟环境、可调用 Python 的终端中设置专用的 `TEST_DATABASE_URL` 和 `TEST_REDIS_URL`。使用可销毁的测试数据库，此流程会写入测试账号和学习记录。在 `frontend` 运行 `npx playwright install chromium` 及 `npm run test:e2e`。也可用已安装的 Edge（设置 `BROWSER_CHANNEL=msedge`）。测试服务在 4173 端口托管前端构建和 API，使用同步任务模式，分别以 1366 和 390 像素宽度运行。真实队列由后端集成测试单独覆盖。
