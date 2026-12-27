# LearnCard 接口

所有路径前加 `/api`。健康检查、创建游客、注册和登录公开，其他接口需提供 `Authorization: Bearer <token>`。业务错误的 `detail` 为字符串，参数校验错误可能返回数组。字段定义见运行服务的 [OpenAPI](http://localhost:8000/docs)。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 进程状态 |
| POST | `/auth/guest` | 创建独立游客和示例，返回令牌和有效秒数 |
| POST | `/auth/claim` | 携带游客令牌，提交注册信息，保留进度并换发正式令牌，旧令牌立即失效 |
| POST | `/auth/register` | 邮箱、密码及可选昵称，返回令牌和有效秒数 |
| POST | `/auth/login` | 邮箱、密码，返回令牌和有效秒数 |
| GET | `/me` | 当前用户、游客状态、到期时间、模型可用性 model_enabled 与个人密钥状态 personal_key |
| PUT | `/me/deepseek` | 登录后提交 api_key，验证可用模型后加密保存，返回更新后的用户信息，不返回密钥 |
| DELETE | `/me/deepseek` | 删除个人密钥，返回更新后的用户信息 |
| GET | `/documents` | 按文件名 q、状态 state（done、active、failed、cancelled）、分类 deck_id（0 为未分类）过滤，按创建时间倒序，page 从 1 开始，size 默认 20，最多 100。响应头 X-Has-Next 为 true 时还有下一页 |
| POST | `/documents` | multipart 上传 file、mode 和可选 focus、deck_id、preview、card_limit，返回 document_id 与 task_id |
| GET | `/documents/{id}` | 状态、字数、块数、卡片数和处理提示 |
| DELETE | `/documents/{id}` | 删除资料及关联的卡片、复习记录与原文件 |
| GET | `/documents/{id}/stream` | SSE 事件 progress、done、error，progress 携带当前批次 attempt，断开后可重新订阅 |
| GET | `/documents/{id}/chunks` | 按 idx 排序的原文块，字符区间左闭右开 |
| GET | `/documents/{id}/cards` | 可用 kind 筛选 qa 或 outline |
| GET | `/documents/{id}/outline.md` | 结构条目导出为 Markdown 文本 |
| GET | `/cards/{id}/source` | chunk_id、content、char_start、char_end 和相邻块中不重叠的 before、after |
| PATCH | `/cards/{id}` | 更新 question 或 answer，至少一项，内容不可全为空白 |
| DELETE | `/cards/{id}` | 删除卡片及其复习记录，返回 204 |
| GET | `/review/next` | 按 document_id、deck_id、favorites、difficult 筛选到期问答，返回 cards 和 due_total，limit 默认 20，最多 100 |
| POST | `/review/submit` | 提交 card_id 和 0 至 5 的 rating，返回间隔天数与下次复习时间，未到期返回 409 |
| GET | `/stats` | 问答总数、当前到期数、间隔至少 21 天的卡片数、连续天数和近七天复习量、182 天热力图、每日目标和掌握度分布 |
| PUT | `/stats/goal` | 保存每日目标 daily_goal（1 至 500），默认 20 |
| GET / POST | `/decks` | 当前账号的分类列表、按 name 新建分类 |
| PATCH / DELETE | `/decks/{id}` | 修改 name 或删除分类，所含资料转至未分类 |
| PATCH | `/documents/{id}/deck` | 指定 deck_id，传 null 取消分类 |
| PUT | `/documents/{id}/position` | 保存当前段落 chunk_id |
| GET | `/recent` | 最近阅读或评分的三份资料和位置 |
| POST | `/documents/{id}/cancel` | 取消排队或处理中的任务 |
| POST | `/documents/{id}/retry` | 重试失败或已取消的任务，保留原文件，批次号加一 |
| PUT | `/documents/{id}/enrollment` | 传 card_ids 数组和 active 布尔值，整批确认、恢复或暂停 |
| PUT | `/cards/{id}/favorite` | 传 favorite 布尔值设置收藏 |
| GET | `/review/scopes` | 返回当前账号可选的资料和分类 |
| POST | `/documents/{id}/cards` | 按 chunk_id、question、answer 补充一张复习卡 |

`mode` 支持 exam、defense、understand、glossary、template、import 和 extract（本地长文摘录）。同一用户重复上传相同内容返回 409，任务入队异常返回 503。文档处理状态为 pending、parsing、generating、done、failed 或 cancelled。本地导入跳过 generating，部分生成成功时 done 也可能带有 error_msg。

上传接口默认 preview=false，页面上的「添加资料」默认勾选预览。开启后新卡的 next_review_at 为空，确认后首次到期。card_limit 取值 1 至 300，仅作用于长文摘录和模型问答生成。暂停保留原到期时间。difficult=true 表示累计低于 3 分至少两次，仅返回未暂停且已到期的卡片。未分类使用 deck_id=0。
