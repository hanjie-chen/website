# Personal Dashboard

[hanjie-chen.com](https://hanjie-chen.com) 是一个公开的个人网站和个人信息中枢，聚合技术知识库、Daily Brief、个人项目与介绍。
首页是我与个人系统之间的界面：由系统向我交付需要我知道或处理的事情，而不是新闻页或网站介绍，详见 [web-app 设计说明](./web-app/DESIGN.md#homepage)。
我把这个系统叫作「她」：她的由来、她做什么、如何对待我，见 [Personal Dashboard](./docs/personal-dashboard.md)。

笔记来自独立的 [knowledge-base](https://github.com/hanjie-chen/knowledge-base) 仓库：知识库里的所有笔记（包括草稿）都在本站 Notes 中可读，网站是主人查看知识库的窗口。

每日简报由 [Daily Brief](https://github.com/hanjie-chen/daily-brief) 项目生成，通过本站页面与公开只读 JSON API 提供。
本站按 `Asia/Singapore` 日期滚动保留今天及此前 13 天的简报，过期内容停止提供，过期文件在下次成功发布简报时自动清理。

核心技术栈：Flask + Docker Compose + Nginx (ModSecurity) + GitHub Actions + GCP + Cloudflare

## Architecture

- 站点访问：`Client → Cloudflare → GCP VM 上的 Nginx → Flask`；部分静态资源由 Nginx 直接提供。
- 笔记更新：`knowledge-base push → content-sync workflow → articles-sync → web-app 整批生成后一次切换`；生成失败时保留上一版，每日定时同步会重试。
- 笔记编辑：`登录后在网页上修改、新建或删除 → 提交到 GitHub 上的 knowledge-base → 按上面的笔记更新流程同步回来`；网站自己不另存笔记。
- 简报发布：`独立 Daily Brief 生成器 → 认证发布接口 → JSON 存储 → 页面与公开 API`。

## Repository Layout

| Path | Purpose | Documentation |
| --- | --- | --- |
| `docs/` | 整个项目的理念 | [Personal Dashboard](./docs/personal-dashboard.md) |
| `web-app/` | Flask 应用、模板、静态资源与测试 | [README](./web-app/README.md)、[DESIGN](./web-app/DESIGN.md) |
| `articles-sync/` | 知识库同步与笔记重建触发 | [README](./articles-sync/README.md) |
| `nginx-modsecurity/` | HTTPS、反向代理、WAF 与日志面板入口 | [README](./nginx-modsecurity/README.md) |
| `scripts/deploy/` | 应用初始化、部署与健康检查 | [README](./scripts/deploy/README.md) |
| `scripts/security/` | 容器安全检查与漏洞例外策略 | [README](./scripts/security/README.md) |
| `.github/workflows/` | CI/CD、内容同步与基础设施、安全自动化 | [README](./.github/workflows/README.md) |
| `infra/gcp/` | GCP 云资源管理与主机初始化 | [README](./infra/gcp/README.md) |
| `infra/cloudflare/` | DNS、SSL/TLS 和缓存规则 | [README](./infra/cloudflare/README.md) |
| `compose.yml`、`compose.dev.yml` | 生产运行配置与本地开发覆盖配置 | — |

## Development & Deployment

项目通过 Docker Compose 运行。生产使用 `compose.yml`；本地开发叠加 `compose.dev.yml`，配置本地构建、源码挂载与 Flask 调试模式。

- 应用构建、测试与代码检查：见 [web-app/README.md](./web-app/README.md#running-and-testing)。
- 生产初始化、版本部署与健康检查：见 [scripts/deploy/README.md](./scripts/deploy/README.md)。

## Infrastructure

- [GCP Terraform](./infra/gcp/README.md) 管理 VM 和允许 Cloudflare 访问源站的 HTTPS 防火墙规则。
- [Cloudflare Terraform](./infra/cloudflare/README.md) 管理主域名和 `www` 的 DNS 记录、HTTPS 策略、静态资源缓存和 Passkey 验证请求限流。它使用独立的远程 State，手动执行。源站 IP 变更时，先更新 GCP State，再同步 Cloudflare。
- 在新的 Ubuntu VM 上，以部署用户运行 [bootstrap.sh](./infra/gcp/README.md#host-bootstrap)，安装 Docker Engine、Buildx 和 Compose，配置开机自启和用户权限。

## CI/CD

项目使用 GitHub Actions 执行检查、发布镜像并部署到 GCP VM：

- **CI**：面向 `main` 的 pull request、`main` push、Dependabot 自动合并和手动触发都会运行配置校验、代码检查、测试、容器安全检查与 runtime smoke checks。
- **依赖更新**：Dependabot 按类型分组。Python minor / patch 和容器更新通过 PR 检查后自动 squash 合并，Python 大版本和 GitHub Actions 更新留给人工处理。
- **发布和部署**：`main` push 或自动合并后，CI 检查通过才将应用镜像发布到 GHCR。CD 使用成功发布的 commit SHA 部署并验证。PR 和手动 CI 只做检查。

Workflow 职责、触发条件与维护说明见 [.github/workflows/README.md](./.github/workflows/README.md)；部署流程与回滚范围见 [scripts/deploy/README.md](./scripts/deploy/README.md)。

## Security

网站支持站主使用原生 Passkey 登录，没有公开注册、密码或邮箱登录入口。服务器命令可授权首次注册、添加备用密钥和紧急恢复，详见 [Passkey 操作说明](./web-app/README.md#owner-passkeys)。普通访客仍可直接阅读公开内容。

公开 Daily Brief API 提供只读访问；内容发布与笔记重建接口使用独立 token 鉴权，日志面板、首页的服务器状态和笔记编辑只对已用 Passkey 登录的站主开放。网站用一个只能读写 knowledge-base 仓库的 GitHub token 保存笔记，见[笔记编辑](./web-app/README.md#editing-notes)。

接口说明见 [web-app/README.md](./web-app/README.md)，TLS、WAF 与日志面板访问控制见 [nginx-modsecurity/README.md](./nginx-modsecurity/README.md)。

容器更新由 Dependabot 提交 PR；每日漏洞扫描负责报警，CI 检查更新镜像的安全性与运行情况。
扫描策略与漏洞例外见 [scripts/security/README.md](./scripts/security/README.md)。

## TODO

1. 为 [knowledge-base](https://github.com/hanjie-chen/knowledge-base) 仓库的文章用代码绘制封面（统一风格与比例，跟随深浅色），替换网上找的封面图。这是 knowledge-base 的工作，本站没有封面功能。

2. 网站改版稳定后，重新评估 [Cloudflare 缓存规则](./infra/cloudflare/cache.tf)。
