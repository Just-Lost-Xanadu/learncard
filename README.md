# LearnCard

将学习资料整理成可回查原文的问答卡。工作台并排显示卡片和来源段落，修改问题或答案后仍能定位到原文。复习时先回忆，再查看答案并评分，系统据此安排下一次复习。

[65 秒操作录屏](docs/demo.mp4) · [三页项目介绍](docs/showcase.pdf) · [手机界面](docs/screenshots/mobile.png) · [自动化测试](.github/workflows/ci.yml)

![工作台中搜索「节点」，对照原文和关联卡片](docs/screenshots/workbench.png)

| 资料库与最近学习 | 专注复习 | 学习统计 |
| --- | --- | --- |
| [![资料库](docs/screenshots/library.png)](docs/screenshots/library.png) | [![复习](docs/screenshots/review.png)](docs/screenshots/review.png) | [![统计](docs/screenshots/stats.png)](docs/screenshots/stats.png) |

录屏使用独立测试账号和同步任务模式，演示导入内置长文、搜索选文、添加卡片、评分与调整目标。资料来源见下方「内置资料」。

| 手头的资料 | 建议入口 | 处理方式 |
| --- | --- | --- |
| 文章、笔记、含表格的讲义 | 添加资料 → 长文摘录 | 本地选句并生成填空题，也可在工作台选文制卡 |
| 已有成对的问题与答案 | 导入已有问答 | 本地逐组验证格式，保留原问题与答案 |
| 想先体验复习流程 | 内置资料 | 按需导入一份长文或一组问答 |
| 希望按备考、概念等方向出题 | 从资料生成 | 需配置外部模型服务，使用前请确认资料可以外发 |

## 快速体验

安装 Docker Desktop 并启动 Linux 容器引擎，或使用带 Compose 插件的 Docker。以下命令在项目根目录的 PowerShell 中执行。先用 `docker version` 确认能看到 Server 信息。

```powershell
if (!(Test-Path .env)) {
    Copy-Item .env.example .env
    python -c "import secrets; print(secrets.token_urlsafe(32))"
}
```

首次配置时把输出的随机值写入 `.env` 的 `JWT_SECRET`。已有配置无需覆盖。长文摘录、内置资料和问答导入都允许 `LLM_API_KEY` 留空。

```powershell
docker compose up -d --build
docker compose ps
```

确认 postgres、redis 和 backend 显示 healthy，worker 与 frontend 正在运行。可通过[健康检查](http://localhost:5173/api/health)验证前端到 API 的转发。

1. 打开 [资料库](http://localhost:5173)，注册本地账号。选择「内置资料 → 长文阅读」，导入《一次导出任务积压的排查笔记》。
2. 打开资料，搜索「进度」，按回车定位。点击段落或卡片可双向定位。选中同一段里的文字后点击「选文制卡」，填写问题并保存。表格也能手动制卡。
3. 到「今日复习」按空格显示答案，按 1 至 5 从「完全忘记」到「简单」评分。默认每轮最多 30 张，专注模式按 Esc 退出。
4. 在「学习统计」调整每日复习目标，查看最近 26 周热力图和掌握度。目标默认 20 张，按上海时间统计，不会限制当天复习量。

资料库按文件名、分类和状态筛选，可新建、重命名和删除分类。删除分类会保留资料。最近学习显示最后打开或复习的三份资料，可从选中的段落继续。阅读位置、分类和目标随账号保存。

[接口文档](http://localhost:8000/docs) · [接口约定](docs/api.md) · [数据库结构](docs/schema.sql)

## 从资料到复习

「添加资料」支持文件或粘贴正文。长文默认最多生成 30 张，清空数量后使用自动上限。勾选「预览后再加入复习」时，先在工作台查看来源、修改题目，再逐张或批量勾选。未选中的问答仍保留在工作台，不计入计划。内置资料和手动新增的卡片直接进入复习队列。

复习页可以限定某份资料、某个分类、收藏或累计遗忘至少两次的卡片，再选择每轮 5、10、20、30 或 50 张。筛选只影响已到期的卡片。暂停后保留原到期时间，恢复时不会重置记忆间隔。

```mermaid
flowchart LR
    上传 --> 排队 --> 解析
    解析 --> 本地摘录或导入 --> 保存
    解析 --> 逐段生成 --> 保存
    保存 --> 待确认 --> 复习
    保存 --> 复习
    复习 --> 评分 --> 下次到期 --> 复习
```

### 任务恢复

资料库可取消处理中或排队中的任务。正在进行的单次服务请求可能已产生费用，取消会阻止后续处理和最终写入。列表查询与进度轮询会将超过 30 分钟无状态更新的任务标为超时。失败或取消后点击「重试」，原文件和处理设置保留，批次号增加。旧任务在处理下一段和提交结果前重新核对状态及批次号。部分生成失败时保留已得到的结果并标明缺失，不自动再次请求服务。

### 数据库版本

API 启动时执行 Alembic 升级。初始版本 001 接管原有八张表，002 增加批次、预览、数量上限、暂停与收藏字段。旧资料的卡片保持原来的排期。升级已有环境前建议备份数据库和上传目录。在 backend 目录可运行 `python -m alembic current` 查看版本，使用 `python -m alembic check` 检查模型差异。Compose 等 API 健康检查通过后再启动前端和后台任务。

## 内置资料

「长文阅读」提供 4 份不含预制问答的 Markdown，共 90,850 个字符。排查笔记混有时间线、列表、表格和代码。另三份围绕服务发现、工作负载、持久化存储，改编自 Kubernetes 中文文档，原作 © The Kubernetes Authors，按 CC BY 4.0 共享。[文章与署名](frontend/public/readings/sources.md)随前端一起发布。

### 问答卡组

在「资料库」点击「内置资料」，选取一组问答导入。10 组共 684 张卡，正文与问题合计 91,815 个字符（各文件去首尾空白，换行按 LF 计算）。每组都小于默认 30,000 字符限制。导入所在账号的复习队列只增加所选资料，保留原有三张入门示例。

| 分类 | 卡片 |
|---|---:|
| JavaScript 与编程基础 | 87 |
| 浏览器与页面性能 | 73 |
| 网络与数据传输 | 58 |
| HTTP 方法与响应状态 | 61 |
| HTML 元素与语义 | 82 |
| CSS 布局、排版、外观、动画、边框与间距 | 323 |

[资料包](frontend/public/materials)改编自 MDN Web Docs 中文资料，署名 Mozilla Contributors，问答按 CC BY-SA 4.0 共享。[原文链接与署名](frontend/public/materials/sources.md)与各组卡片一一对应。通过前端静态资源按需加载，走本地问答导入流程。

完整集成测试在独立 PostgreSQL schema 和 Redis 测试库中提交全部资料包，逐卡检查来源，再连续评分 30 次并核对下一批的剩余数量与卡片 ID。

## 资料处理

- **长文摘录**为页面默认选项，支持上传文件或粘贴文本。服务端本地切分段落，每块最多 640 字符，优先遮住定义、关系句、数值或术语，生成可编辑的填空题。跳过识别出的表格行、围栏代码和标题。每段最多一张，去重后若超过 300 张会沿全文均匀采样。正文仍可完整阅读。遇到只含表格、短标题或没有合适句子的资料，允许零张自动卡片，可手动补卡。

- **导入已有问答**只在本地处理。使用 UTF-8 编码的 TXT 或 Markdown，每组之间空一行。格式有误时整批停止并提示组号。
- **从资料生成**需要配置 `LLM_BASE_URL`、`LLM_MODEL` 和 `LLM_API_KEY`，修改后重新执行 `docker compose up -d`。备考、答辩、概念和术语模式按段落生成，过滤不完整或重复的问答。结构模板模式整篇提取章节，可导出 Markdown，不进入复习队列。资料文本及补充要求会发送给所配置的模型服务。

```text
问：什么是间隔复习？
答：将同一内容分散在不同时间复习，逐渐拉长复习间隔。

问：为什么要先回忆再查看答案？
答：先回忆可以帮助发现尚未掌握的内容。
```

支持 DOCX、文本型 PDF、Markdown 和 TXT。默认单文件最多 20 MB，长文摘录最多 200,000 字符（MAX_EXTRACT_CHARS），其他方式最多 30,000 字符（MAX_DOC_CHARS），超过限制时请拆分。扫描件不做文字识别。来源位置以清理空白后的文本为准，不能还原 PDF 页内坐标。结构模板的来源是整篇文档。

## 运行机制

- React、TypeScript 和 Ant Design 构建前端，ECharts 按需加载统计图。Nginx 转发 `/api` 并关闭响应缓冲。
- FastAPI 按用户和文件摘要去重。API 与 Celery 通过共享卷访问上传文件。Redis 负责任务队列和短期进度，PostgreSQL 保存处理状态、原文块、卡片与复习记录。
- 页面通过 SSE 订阅进度，刷新后重新订阅未完成任务。完成状态以数据库为准。部分分块请求失败时保留可用结果并显示提示。失败和已取消的任务可直接重试。
- 复习使用简化的 SM-2 调度。评分时锁定卡片并检查是否到期，在同一事务内更新间隔和写入日志。统计按上海时区划分日期。删除卡片会同时删除其复习记录。
- 数据库结构由 Alembic 管理。Compose 默认只绑定本机端口。若后台进程意外中止，进行中的任务可能需要手动重新提交。

### 长文工作台

[双栏虚拟列表](frontend/src/components/VirtualPane.tsx) 使用 TanStack Virtual。原文和卡片各自只挂载可视行及上下各 4 行缓冲，动态测量高度，宽度或字号变化时重新测量。搜索范围仍覆盖内存中的完整文本。按稳定 ID 查找目标行，再通过索引滚动到尚未挂载的段落或卡片。虚拟化减少页面节点，首次请求仍加载完整资料。

| 本地样本 | 分块 / 卡片 | 初始 DOM 元素数（原版 → 当前） | 输入到两次动画帧（原版 → 当前） |
| --- | ---: | ---: | ---: |
| 内置工作负载文档 | 191 / 190 | 6,454 → 379 | 97–186 → 11–20 ms |
| 20 万字符课堂记录 | 313 / 300 | 8,851 → 334 | 172–245 → 11–19 ms |

对照版本为 `560f0b0`。本机无头 Edge，1366 × 850，生产构建。用后端 `extract` 生成数据，模拟资料、段落和卡片接口，分别输入「节 → 节点 → 清空」和「窗 → 窗口 → 清空」，各重复三轮。记录输入事件至第二次 requestAnimationFrame 的范围，包含帧等待，仅作本机对照。20 万字符输入采用 [test_full_length_lecture](backend/tests/test_api.py) 的样本构造方法。线上 INP、网络与服务端耗时需单独测量。

[跨屏回归](frontend/tests/long-document.spec.ts) 用 240 段文档检查初始挂载量、末段搜索、字号切换、卡片反查和指定阅读位置恢复。

## 代码导览

| 操作 | 页面或入口 | 服务端实现 |
| --- | --- | --- |
| 上传、取消和重试 | [资料库](frontend/src/pages/Documents.tsx) | [资料接口](backend/app/api/documents.py) 与 [后台任务](backend/app/tasks/pipeline.py) |
| 长文摘录和来源定位 | [工作台](frontend/src/pages/Workbench.tsx) | [本地摘录](backend/app/services/extract.py) 与 [卡片接口](backend/app/api/cards.py) |
| 领取到期卡片和评分 | [今日复习](frontend/src/pages/Review.tsx) | [复习事务](backend/app/api/review.py) 与 [排期计算](backend/app/services/srs.py) |
| 目标和热力图 | [学习统计](frontend/src/pages/Stats.tsx) | [统计接口](backend/app/api/stats.py) |

## 运行排查

- **无法连接 Docker 引擎**。先检查 Docker Desktop 是否完成启动，确认 `docker version` 能获取服务端版本。
- **资料长期排队**。执行 `docker compose logs --tail 80 worker backend redis`，检查任务是否被消费、后台进程是否能访问共享上传目录。
- **工作台有卡片，复习队列为空**。确认已将卡片加入计划、未暂停且到期，清除资料或收藏筛选后再查看。

## 本地开发

以下命令使用 PowerShell，在不同终端分别启动 API、后台任务和前端。先按快速体验步骤配置根目录的 `.env`，只启动数据库和队列。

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

在 `backend` 中执行 `python -m pytest -q`。未配置测试服务时跳过相应的集成测试。完整验证需要 PostgreSQL 16 和独立的 Redis 测试实例，参考 [持续集成配置](.github/workflows/ci.yml)。

- `TEST_DATABASE_URL` 使用 SQLAlchemy 的 `postgresql+psycopg://` 连接串。每个用例创建独立 schema，结束时清理。
- `REDIS_URL` 和 `TEST_REDIS_URL` 设为相同的测试地址，启用 Celery 消费测试。测试使用固定的模型响应，不调用外部服务。
- 在 `frontend` 中执行 `npm ci` 和 `npm run build`，运行类型检查和生产构建。

### 浏览器流程测试

构建前端后，在已激活后端虚拟环境、可调用 Python 的终端中设置专用的 `TEST_DATABASE_URL` 和 `TEST_REDIS_URL`。使用可销毁的测试数据库，此流程会写入测试账号和学习记录。在 `frontend` 运行 `npx playwright install chromium` 及 `npm run test:e2e`。也可用已安装的 Edge（设置 `BROWSER_CHANNEL=msedge`）。测试服务在 4173 端口托管前端构建和 API，使用同步任务模式，分别以 1366 和 390 像素宽度运行。真实队列由后端集成测试单独覆盖。
