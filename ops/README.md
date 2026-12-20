# 单机部署与恢复验证

本机开发用根目录的 Compose。云端用发布包，在电脑上编译前端，服务器只构建一次后端镜像，API 和 Celery 共用镜像与上传卷。默认单个 worker 串行执行任务。

## 生成发布包

在仓库根目录执行。建议使用干净的检出目录，避免把额外静态文件带进前端构建。

```sh
cd frontend
npm ci
npm run build
cd ..
python ops/pack.py
```

把生成的 `learncard-cloud.tar.gz` 传到安装了 Docker Compose、Python 3、curl 和 Caddy 的 Linux 机器。以下命令用于首次部署的空目录。更新已有实例前先备份，保留原来的项目目录名、卷和 .env。

```sh
mkdir -p /opt/learncard
cd /opt/learncard
tar -xzf /tmp/learncard-cloud.tar.gz
bash start.sh
```

首次启动生成数据库口令和 JWT_SECRET，不配置共享模型密钥。数据库迁移随 API 启动执行。单独保管 .env，密钥变更会影响已保存的个人模型密钥解密。

## 入口与验收

宿主机 Caddy 的站点配置如下，将域名改为自己的解析记录。

```caddyfile
learncard.example.com {
    encode zstd gzip
    reverse_proxy 127.0.0.1:5173
}
```

只对外开放网站的 80 和 443，管理端口按需限制来源。Caddy 直接接收公网请求。前端只绑定宿主机回环地址，API、Redis 和 PostgreSQL 均不映射宿主机端口。

启动脚本从同一 Compose 网络取得网关，生成 Nginx 配置。[仅接受可信网关转发的地址](https://nginx.org/en/docs/http/ngx_http_realip_module.html)，按访客 IP 对认证、上传和密钥保存[限流](https://nginx.org/en/docs/http/ngx_http_limit_req_module.html)。每分钟 30 次，突发额度 15，超限返回 429。若接入 CDN 或更换代理，先重新核对[转发头的信任边界](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy)。从两个不同网络访问，核对前端访问日志中的来源是否区分。

1. 用 `docker compose ps` 检查五个服务。分别从本机和正式域名访问 `/api/health`，再确认 HTTP 跳转 HTTPS。
2. 在新浏览器会话中查看示例，注册保存后重新登录。上传短 Markdown，选本地摘录，等预览出现后确认加入复习。
3. 翻面评分并刷新学习统计。健康接口只返回 API 状态，任务长期排队时查 `docker compose logs --tail 80 worker backend redis`。

## 备份与试恢复

在发布目录运行 `bash backup.sh`。脚本将数据库自定义格式转储和上传目录写入 `/var/backups/learncard/` 下的新目录，验证 SHA-256，在无外部网络的临时 PostgreSQL 16 容器里恢复数据库，逐项核对上传文件引用。出现 `VERIFIED` 才表示检查完成。详见 [pg_dump](https://www.postgresql.org/docs/16/app-pgdump.html)。

数据库和文件分两步读取，选择低写入时段执行。遇到附件缺失先排查并重新备份。该脚本单次执行，不含定时任务、异地存储、.env 或 Redis 队列。故障恢复时先在新环境还原数据库和 uploads 卷，使用原密钥，核对未完成任务，再切换流量。
