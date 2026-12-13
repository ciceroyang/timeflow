

<!-- round 1: first, 274 s, cut=False -->
我已经浏览完 README、CLI 入口、以及 guard / policy / service / gateway / collect / verify / history / mcp 各包源码与 CI 配置。以下是分析报告。

---

# agentgate 项目分析报告

## 一、项目解决的问题

agentgate（`@zhiliangtech/agentgate`，v0.6.0）把自己定位为**"Agent 所运行工具的控制平面"**，核心面向 MCP（Model Context Protocol）生态的供应链与配置安全问题：一个团队/企业到底在用哪些 MCP server、这些 server 的源代码和发布物是否可信、配置里有没有危险做法（未固定版本、mutable 依赖、注入风险等）。

它贯穿一条产品级不变量：**`clean` 只有在所有检查都真正执行过时才能给出**；任何没跑成、没测到的部分被标为 `unmeasured`/`incomplete`，永远不会被静默地洗成绿色。这条规则针对的是安全扫描器最常见的失效模式——"没人干活但构建是绿的"。三种裁决（clean / findings / incomplete）与退出码（0/1/2）在扫描、策略、审计各层保持一致，且 `incomplete` 优先级高于 `findings`，不能靠降低阈值洗白。

## 二、整体架构

工程形态是**零第三方依赖的 Node ≥20 ESM monorepo**（npm workspaces，`packages/*`）。CI 用脚本 `check-zero-deps.mjs` 同时校验 manifest 为空且所有源码没有 bare import，把"零依赖"从口号变成断言。入口是单一的 `bin/agentgate.mjs`（653 行），解析 argv 后分发到 serve / refresh / check / inventory / discover / audit / watch / pack / framework / proxy / mcp 等子命令，实际逻辑全部下沉到各 package。另有 Dockerfile、docker-compose、GitHub Action（`action.yml`）、Pages 站点与 aliyun 部署 runbook。CI 覆盖 ubuntu + windows 双平台，并串接 M1–M5 验收脚本、20k 记录基准测试（p50 < 10ms）、语料回归和容器构建。

## 三、核心模块职责

| 包 | 职责 |
|---|---|
| **collect** | MCP registry 普查（mcp-audit / github-census）、包与仓库扫描、`build-index` 聚合出证据索引；`execution.mjs` 生成 `scanner_execution` 记录（字段刻意对齐上游 registry 提案 modelcontextprotocol/registry#1404），`componentComplete` 要求"跑完 + 输出存在 + 可解析 + 自洽"四条件齐备 |
| **guard** | 扫描引擎 + 9 个检查器（mcp-config、install-hooks、content-injection、transport、tool-description、supply-chain、agent-settings、a2a、source-injection）；引擎把抛异常的 check 记入 `checksFailed` 并把整次扫描降级为 incomplete——这正是不变量的实现点 |
| **policy** | 策略以数据（JSON）而非代码表达；`evaluate.mjs` 合并本地扫描 + 索引证据，产出三态裁决、SARIF、HTML 报告、AI-CAIQ 框架映射（58 条逐项归属） |
| **gateway** | stdio 之上的 MCP 代理：策略拒绝的 `tools/call` 本地作答不转发，`tools/list` 里过滤掉禁用工具，所有决策落 JSONL 审计日志 |
| **history** | 索引快照 diff（重点是"silent change"检测）+ 哈希链式 append-only ledger，让"给昨天的索引盖今天的日期"变得可检测 |
| **service** | 只读证据 HTTP API（/health、/v1/servers、SVG badge），带 mtime+size 缓存与 stale 告警 |
| **verify** | 跨模型"主张核查"（supported / contradicted / unchecked，刻意不给置信分数）、SBOM、依赖分析 |
| 其余 | inventory（浏览器端工具比对）、watch（哈希链归档）、pack（证据包）、release、mcp（4 个只读 MCP 工具） |

## 四、代码质量评价与风险

**优点**：注释质量极高，几乎每处非显然决策都写明"why"（如 BOM 与 JSON-RPC batch 曾造成 fail-open 绕过策略、badge 输出做 XML 转义防注入、Windows 时间戳 tick 导致缓存失效的已知边界）；不变量有专门的 `invariant.mjs` 测试；错误处理总体克制，缓存、日志写失败均不破坏主管道。

**问题与风险**：
1. **CLI 是 653 行上帝文件**，所有子命令逻辑堆在一个文件里；手写的 `parse()` 不支持 `--flag=value` 形式，布尔/值参数的启发式判断脆弱。
2. **`check` 路径不走 service 的索引缓存**，`recordsFor()` 每次 `JSON.parse` 整个 9MB 索引——与 `loadIndex` 已有的缓存机制割裂，属重复解析。
3. **severity 排序逻辑重复**：guard 引擎自带 `ORDER/severityRank`，policy 又导出一个 `severityRank`，两处维护同一概念。
4. **gateway 转发语义存疑**：无法解析的行原样透传（对畸形 JSON-RPC 是 fail-open）；batch 拒绝时回一条 `id: null` 的单条错误，不符合 JSON-RPC batch 应逐请求应答的约定，可能让严格客户端出错；`appendFileSync` 同步写日志在高频调用下是性能与交错写入隐患。
5. **Dockerfile 以 root 运行、无 HEALTHCHECK**，且 `COPY .` 全量拷贝。
6. **发布一致性靠约定**：README 自述 0.5.0 曾错误放行 required-evidence 门（"do not use it for a new gate"），说明版本验证流程历史上失守过；`private: false` + AGPL 下企业特性（SSO/RBAC/多租户）明确未实现，产品成熟度仍早期。
7. `countsOf()` 对未知 verdict 字符串会新增计数键，防御性略弱。

**总评**：架构分层清晰、工程纪律（零依赖、双平台 CI、验收链）在同类工具中相当扎实；主要风险集中在 CLI 单文件膨胀、缓存逻辑不统一、以及 gateway 协议细节处理上。