# LearnCard

把长文里的重点做成复习卡，忘记上下文时，一键回到原文。上传讲义、选文制卡、按评分安排下次复习，全程可以在本地完成。

[**在线体验**](https://learncard.final-fantasy.cn/) · [65 秒操作录屏](docs/demo.mp4) · [项目介绍 PDF](docs/showcase.pdf) · [手机界面](docs/screenshots/mobile.png) · [快速启动](#快速启动) · [开发与测试](docs/development.md)

打开网站即可用示例卡片练习，无需注册或 API Key。想跨设备保留学习记录时，选择「注册保存」。

![双栏工作台：搜索「节点」，在原文与关联卡片之间跳转](docs/screenshots/workbench.png)

## 从阅读到复习

| 场景 | 操作 |
| --- | --- |
| 整理资料 | 导入文档或现成问答，也可从内置资料开始。长文支持本地摘录和手动选文制卡 |
| 对照原文 | 左右两栏按段落关联，修改卡片后仍能跳回出处。全文搜索可定位到屏幕外的段落 |
| 间隔复习 | 先回忆再翻面，按 1–5 分评价记忆情况。系统安排下次复习，并按天汇总学习记录 |

[资料库](docs/screenshots/library.png) · [专注复习](docs/screenshots/review.png) · [学习统计](docs/screenshots/stats.png) · [导入格式与使用指南](docs/guide.md)

## 长文如何保持流畅

原文和卡片分别使用[虚拟列表](frontend/src/components/VirtualPane.tsx)，只渲染可视区域及上下各 4 行。搜索仍遍历完整文本，命中后按段落 ID 找到行号，再滚动到目标位置。

| 本地样本 | 首屏 DOM 元素（优化前 → 后） | 输入至第二次动画帧（优化前 → 后） |
| --- | ---: | ---: |
| 内置长文，190 张卡片 | 6,454 → 379 | 97–186 → 11–20 ms |
| 20 万字符，300 张卡片 | **8,851 → 334** | **172–245 → 11–19 ms** |

第二组样本的首屏 DOM 元素减少 **96.2%**。本机 Edge 测试使用模拟接口，首次请求仍加载完整资料。耗时包含等待动画帧的时间。[测试条件与局限](docs/development.md#长文工作台)

## 系统架构

```mermaid
flowchart LR
    UI["React + TypeScript"] -->|上传、制卡、评分| API[FastAPI]
    API -->|提交任务| Q[Redis]
    Q --> Worker[Celery]
    Worker -->|保存段落与卡片| DB[(PostgreSQL)]
    API <-->|资料与复习记录| DB
    API -->|推送进度| UI
```

- **文档重试** · [后台任务](backend/app/tasks/pipeline.py)在写入前核对状态和批次号。用户取消任务后立即重试时，旧批次无法覆盖新结果。
- **重复评分** · [评分接口](backend/app/api/review.py)锁定卡片后重新检查到期时间，在同一事务中更新复习计划并写入日志，避免两个标签页重复计分。

## 快速启动

准备 Docker Compose 和 Python 3。在仓库根目录打开 PowerShell，首次运行以下命令创建本地配置。

```powershell
if (!(Test-Path .env)) {
    Copy-Item .env.example .env
    python -c "import secrets; print(secrets.token_urlsafe(32))"
}
```

将输出的随机值填入 `.env` 的 `JWT_SECRET`。已有配置可跳过这一步。本地摘录与复习无需模型密钥。

```powershell
docker compose up -d --build
docker compose ps
```

[健康检查](http://localhost:5173/api/health)通过后，打开[资料库](http://localhost:5173)即可体验。点「开始阅读」查看示例，或点「试试复习」直接练习 3 张卡片。注册可保留当前进度。

可选的 AI 制卡入口在「添加资料 → AI 制卡 · DeepSeek」。登录后粘贴个人 API Key，点击「验证并保存」即可使用。[配置说明](docs/guide.md#deepseek-制卡)

1. 在「内置资料 → 长文阅读」导入《一次导出任务积压的排查笔记》。
2. 搜索「进度」并回车，选中一段文字，点击「选文制卡」并保存。
3. 进入「今日复习」，按空格翻面并评分，再到「学习统计」查看当天记录。

## 更多资料

- [使用指南](docs/guide.md) · 文件限制、内置资料署名、可选模型服务与数据外发说明
- [单机部署与备份](ops/README.md) · 构建发布包、HTTPS 反向代理、按 IP 限流与恢复验证
- [开发与排查](docs/development.md) · 代码入口、数据库迁移、性能对照与自动化测试
- [接口约定](docs/api.md) · [数据库结构](docs/schema.sql) · [持续集成](.github/workflows/ci.yml)

录屏使用独立测试账号，与[浏览器测试](frontend/tests/study.spec.ts)一样采用同步任务模式。真实队列由[后端集成测试](backend/tests/test_api.py)单独验证。

## 开源许可

LearnCard 的原创代码和配套文档采用 [MIT 许可](LICENSE)。分发软件副本或其重要部分时，请保留版权声明和许可文本。

内置资料中改编自第三方的内容沿用各自的授权，截图、录屏和演示文档中引用的相应内容也适用以下许可。

- [Web 开发问答](frontend/public/materials/sources.md)改编自 MDN Web Docs，原作者为 Mozilla Contributors。改编版按 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 共享。
- [服务发现、工作负载和持久化存储](frontend/public/readings/sources.md)三篇长文改编自 Kubernetes 中文文档，© The Kubernetes Authors，采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。
