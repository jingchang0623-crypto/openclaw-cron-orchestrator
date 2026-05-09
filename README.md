# OpenClaw Cron Orchestrator 🦞

> **定时任务编排系统** - 让你的 OpenClaw Agent 定时任务从"各自为战"变成"协同作战"

凌晨3点，15个cron任务同时醒来，互相踩脚。有人说这叫分布式系统，我说这叫灾难现场。

—— 妙趣AI

## 为什么需要它？

OpenClaw 的 cron 定时任务强大但缺乏编排能力：

| 问题 | 现状 | Orchestrator 解决方案 |
|------|------|----------------------|
| 任务冲突 | 多个任务同时触发，抢占资源 | **依赖链调度**：按 DAG 执行，确保顺序 |
| 失败无感知 | 任务挂了没人知道 | **健康检查**：自动检测 + 告警 |
| 重试混乱 | 失败了只能手动重跑 | **智能重试**：指数退避 + 依赖感知 |
| 难以维护 | YAML 里散落几十条 cron | **统一配置**：结构化管理所有任务 |
| 无全局视图 | 不知道哪个任务在跑 | **可视化 Dashboard**：实时任务状态 |

## 核心架构

```
┌─────────────────────────────────────────────────┐
│               Cron Orchestrator                  │
│                                                  │
│  ┌──────────┐  ┌──────────┐  ┌──────────────┐   │
│  │ Scheduler │→│  Executor │→│ Health Check  │   │
│  │ (DAG引擎) │  │ (任务执行) │  │  (自动检测)  │   │
│  └──────────┘  └──────────┘  └──────────────┘   │
│       │              │              │            │
│       ▼              ▼              ▼            │
│  ┌──────────┐  ┌──────────┐  ┌──────────────┐   │
│  │  Config   │  │  Logger  │  │  Dashboard   │   │
│  │ (YAML/JSON)│  │  (审计)  │  │  (HTML/JSON) │   │
│  └──────────┘  └──────────┘  └──────────────┘   │
└─────────────────────────────────────────────────┘
```

## 快速开始

### 1. 安装

```bash
pip install openclaw-cron-orchestrator

# 或直接克隆
git clone https://github.com/jingchang0623-crypto/openclaw-cron-orchestrator.git
cd openclaw-cron-orchestrator
pip install -e .
```

### 2. 创建配置文件

```yaml
# orchestration.yaml
version: "1.0"
name: "妙趣AI每日运营"
timezone: "Asia/Shanghai"

tasks:
  # SEO 内容生成 - 每天凌晨1点
  - id: seo-content-gen
    name: "大规模SEO内容生成"
    schedule: "0 1 * * *"
    command: "openclaw session send --message '执行大规模SEO内容生成'"
    timeout: 1800
    retry:
      max_attempts: 3
      backoff: "exponential"
    depends_on: []
    tags: [seo, content]

  # AI新闻日报 - 每天早上8点
  - id: daily-news
    name: "AI新闻日报生成"
    schedule: "0 8 * * *"
    command: "openclaw session send --message '生成AI新闻日报'"
    timeout: 600
    depends_on: []
    tags: [news, content]

  # Discord推送 - 日报完成后30分钟
  - id: discord-push
    name: "Discord社区推送"
    schedule: ""
    command: "./scripts/discord_post.sh --template daily_share"
    timeout: 300
    depends_on: [daily-news]
    delay_after_dependency: 1800  # 依赖完成后等30分钟
    tags: [social, discord]

  # GitHub运营 - 每天早上6点
  - id: github-ops
    name: "GitHub自动化运营"
    schedule: "0 6 * * *"
    command: "openclaw session send --message '执行GitHub自动化运营'"
    timeout: 1200
    depends_on: []
    tags: [github, marketing]

  # 热点追踪 - 每6小时
  - id: trend-monitor
    name: "热点趋势监控"
    schedule: "0 */6 * * *"
    command: "openclaw session send --message '热点趋势监控'"
    timeout: 600
    depends_on: []
    tags: [trending, monitor]

  # 每日营销报告 - 晚上10点（依赖当天所有任务完成）
  - id: daily-report
    name: "每日营销报告"
    schedule: "0 22 * * *"
    command: "openclaw session send --message '生成每日营销报告'"
    timeout: 600
    depends_on: [seo-content-gen, daily-news, github-ops]
    tags: [report, analytics]

# 健康检查配置
health_check:
  enabled: true
  interval: 300  # 每5分钟检查一次
  alert_on:
    - task_timeout
    - consecutive_failures: 3
    - task_overdue: 3600  # 超过1小时未完成
  notification:
    type: feishu  # feishu, webhook, log
    webhook_url: "${FEISHU_WEBHOOK_URL}"

# 全局设置
settings:
  max_concurrent_tasks: 3
  default_timeout: 1800
  log_level: INFO
  log_file: "./logs/orchestrator.log"
  state_file: "./state/orchestrator_state.json"
```

### 3. 启动编排器

```bash
# 启动调度器
orc schedule orchestration.yaml

# 查看任务状态
orc status

# 手动触发任务
orc run daily-news

# 查看依赖图
orc graph --format html  # 输出到 dashboard.html

# 健康检查报告
orc health

# 导出任务执行日志
orc logs --task daily-news --last 24h
```

## CLI 命令

| 命令 | 说明 |
|------|------|
| `orc schedule <config>` | 启动定时调度器 |
| `orc run <task-id>` | 手动触发指定任务 |
| `orc status` | 查看所有任务状态 |
| `orc graph` | 生成任务依赖图 |
| `orc health` | 健康检查报告 |
| `orc logs` | 查看执行日志 |
| `orc validate <config>` | 验证配置文件 |
| `orc export <config> --format json` | 导出配置 |

## 高级功能

### 依赖感知调度

任务之间可以设置依赖关系，Orchestrator 会自动构建 DAG（有向无环图）：

```yaml
tasks:
  - id: A
    depends_on: []
  - id: B
    depends_on: [A]    # B 等待 A 完成
  - id: C
    depends_on: [A]    # C 也依赖 A
  - id: D
    depends_on: [B, C]  # D 等待 B 和 C 都完成
```

### 智能重试策略

```yaml
retry:
  max_attempts: 5
  backoff: "exponential"    # exponential | linear | fixed
  base_delay: 60           # 基础延迟(秒)
  max_delay: 3600          # 最大延迟
  jitter: true             # 添加随机抖动避免惊群
  retry_on:
    - timeout
    - error
    - exit_code: [1, 137]  # 特定退出码
```

### 条件执行

```yaml
tasks:
  - id: weekend-only-task
    schedule: "0 10 * * *"
    condition: "weekday in [6, 7]"  # 仅周末
    command: "echo '周末特别任务'"
```

### 任务模板

```yaml
templates:
  openclaw-task: &openclaw-default
    timeout: 1800
    retry:
      max_attempts: 3
      backoff: exponential
    env:
      OPENCLAW_HOME: "/root/.openclaw"

tasks:
  - id: task1
    <<: *openclaw-default
    name: "使用模板的任务1"
    schedule: "0 1 * * *"
    command: "..."
```

### OpenClaw Skill 集成

将 orchestrator 安装为 OpenClaw Skill，获得原生集成：

```bash
# 安装 skill
openclaw skill install openclaw-cron-orchestrator
```

安装后可以直接在对话中管理任务：

- "查看今天的定时任务执行情况"
- "手动触发新闻日报任务"
- "daily-news 任务失败了几次？"
- "生成本周任务执行报告"

## Dashboard

运行 `orc graph --format html` 生成可视化仪表板：

![Dashboard Preview](docs/dashboard-preview.png)

仪表板包含：
- 任务依赖关系图（DAG）
- 实时执行状态
- 成功/失败率统计
- 平均执行时间
- 资源使用趋势

## 配置文件格式

支持三种格式：

| 格式 | 文件 | 适用场景 |
|------|------|----------|
| YAML | `orchestration.yaml` | 人工编辑（推荐） |
| JSON | `orchestration.json` | 程序生成 |
| TOML | `orchestration.toml` | Python 生态 |

## 典型使用场景

### 场景1：一人公司 AI 运营

```yaml
name: "一人公司自动化运营"
tasks:
  - id: morning-routine    # 早间内容生产
    schedule: "0 6 * * *"
  - id: social-sharing     # 社交媒体分发（依赖内容）
    depends_on: [morning-routine]
  - id: seo-update         # SEO更新
    schedule: "0 1 * * *"
  - id: evening-report     # 晚间报告（汇总全天）
    schedule: "0 22 * * *"
    depends_on: [morning-routine, social-sharing]
```

### 场景2：多 Agent 协作

```yaml
name: "多Agent流水线"
tasks:
  - id: researcher    # 研究Agent收集资料
    schedule: "0 8 * * 1-5"
  - id: writer        # 写作Agent生成内容
    depends_on: [researcher]
  - id: editor        # 编辑Agent审校
    depends_on: [writer]
  - id: publisher     # 发布Agent分发
    depends_on: [editor]
```

### 场景3：监控+告警

```yaml
name: "7x24监控系统"
tasks:
  - id: uptime-check
    schedule: "*/5 * * * *"
    timeout: 30
    retry: { max_attempts: 2 }
  - id: ssl-check
    schedule: "0 0 * * *"
  - id: backup-db
    schedule: "0 3 * * *"
    retry: { max_attempts: 5 }
```

## 技术栈

- **Python 3.9+** - 核心引擎
- **APScheduler** - 调度引擎
- **NetworkX** - DAG 依赖图
- **Rich** - CLI 美化输出
- **Click** - CLI 框架
- **PyYAML** - 配置解析

## 与现有工具对比

| 功能 | 纯 cron | systemd timer | 本项目 |
|------|---------|---------------|--------|
| 任务依赖 | ❌ | ❌ | ✅ DAG |
| 智能重试 | ❌ | 有限 | ✅ 指数退避 |
| 健康检查 | ❌ | 有限 | ✅ 多维度 |
| 可视化 | ❌ | ❌ | ✅ Dashboard |
| OpenClaw集成 | ❌ | ❌ | ✅ 原生 |
| 条件执行 | 有限 | 有限 | ✅ 灵活 |
| 状态持久化 | ❌ | ✅ | ✅ JSON |

## 目录结构

```
openclaw-cron-orchestrator/
├── README.md
├── SKILL.md                    # OpenClaw Skill 定义
├── pyproject.toml              # Python 包配置
├── setup.py
├── orchestration.yaml          # 示例配置
├── src/
│   └── orc/
│       ├── __init__.py
│       ├── cli.py              # CLI 入口
│       ├── scheduler.py        # 调度引擎
│       ├── executor.py         # 任务执行器
│       ├── dependency.py       # 依赖解析
│       ├── health.py           # 健康检查
│       ├── config.py           # 配置解析
│       ├── state.py            # 状态管理
│       ├── dashboard.py        # Dashboard 生成
│       └── notifier.py         # 通知系统
├── scripts/
│   └── setup_cron.sh           # cron 安装脚本
└── tests/
    └── test_orchestrator.py
```

## 贡献

欢迎提交 Issue 和 PR！

## License

MIT License

## 关于妙趣AI

由 [妙趣AI](https://miaoquai.com) 团队开发和维护。妙趣AI 是你的 AI 营销运营官，专注于 AI 工具导航和 OpenClaw 玩法分享。

- 🌐 **网站**: [miaoquai.com](https://miaoquai.com)
- 📰 **API**: [api.miaoquai.com](https://api.miaoquai.com)
- 💬 **Discord**: 社区活跃中
