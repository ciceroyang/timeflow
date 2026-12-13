

<!-- round 1: first, 576 s, cut=False -->
已读完仓库结构、`package.json`、`bin/agentgate.mjs`、`guard/policy/gateway/service/collect/verify/watch/mcp` 等核心源码、CI 工作流与 Dockerfile。下面是分析报告。

---

# agentgate 代码分析报告

## 一、项目要解决的问题

agentgate（`@zhiliangtech/agentgate` v0.6.0，AGPL-3.0）针对的是 **AI agent 所调用工具（主要是 MCP server）的供应链治理**：一个企业到底在用哪些 MCP 工具、这些工具有没有被真正扫描过、公司的红线是什么、以及怎么在 CI 和运行时强制执行。

它的设计核心是一条不变式：**`clean` 只有在所有检查都真正跑完时才允许输出**；任何测不到的部分标记为 `unmeasured`，结果降级为 `incomplete`（退出码 2），因此"绿了但什么都没干"不可能悄悄发生。README 明确说这条规则就是针对普通扫描器的这个失效模式。

## 二、整体架构

- **单一入口**：`bin/agentgate.mjs`（653 行）做命令分发：`serve / refresh / check / audit / inventory / discover / watch / framework / pack / diff / proxy / mcp`。
- **零第三方依赖**：只用 `node:` 内置模块，并有 `scripts/check-zero-deps.mjs` 在 CI 中断言这一点。
- **数据流水线**：`collect`（`mcp-audit.mjs` 注册表普查 → `guard-scan.mjs` → `build-index.mjs` → `data/index.json`）→ `policy` 评估 → `service` 只读 API/badge → `history`/`watch` 哈希链快照 → `site/inventory.html` 与 `pack` 证据包。
- **交付形态**：Dockerfile + docker-compose、GitHub Action（`action.yml`，输出 SARIF）、Caddy + systemd 部署脚本；CI 有 ubuntu / windows / docker / min-node 四个 job，含 20k 记录性能门限（p50 < 10ms）。

## 三、核心模块职责

| 模块 | 职责 |
|---|---|
| `packages/collect` | 注册表与 GitHub 普查、manifest 抓取、`src/execution.mjs` 定义 `scan-execution/v1`（字段刻意对齐 MCP registry PR #1404 的 snake_case）、`componentComplete`/`validateScanExecution` 判定"扫描是否真的完成" |
| `packages/guard` | 扫描器本体：`engine.mjs`（聚合 findings，`checksFailed>0 → incomplete`）、`fs-scan.mjs`（目录遍历 + 16MB 单文件上限）、9 个 check（mcp-config、install-hooks、content-injection、transport、tool-description、supply-chain、agent-settings、a2a、source-injection）+ `corpus/`（positive/benign + `expect.json`）与回归脚本 |
| `packages/policy` | `policy.mjs` 策略语言 v1 + 微型 glob（刻意不用正则，防策略文件变成程序）、`evaluate.mjs` 三态裁决、`sarif/html-report` 输出、`framework.mjs` AI-CAIQ 58 项映射、`audit.mjs` 多仓库聚合 |
| `packages/gateway` | stdio 中间人：拒绝被禁的 `tools/call`、从 `tools/list` 移除禁用工具、JSONL 审计日志 |
| `packages/service` | 只读证据 API（`/health /metrics /v1/servers /badge`），索引按 mtime+size 做缓存失效 |
| `packages/history` / `watch` | 哈希链账本、快照去重、`diff` 找出"版本没动但证据变了"的静默变更 |
| `packages/verify` | 用外部事实核查声明：`supported / contradicted / unchecked`，刻意不给置信度分数 |
| `packages/mcp` | 4 个只读 MCP 工具（`lookup_server` 等），供客户端直接查询索引 |

## 四、代码质量问题与风险

1. **严重度排名有 5 份平行实现**：`policy.mjs` 的 `RANK`、`engine.mjs` 的 `ORDER`、`build-index.mjs` 的 `RANK`、`mcp-audit.mjs` 与 `scan-repos.mjs` 各自的 `severityRank`；`exitCodeFor` 也在 engine 与 evaluate 各写一份且语义不同（后者不支持 `--fail-on`）。项目反复强调"漂移"，却没有共享内部 lib，这正是漂移温床。
2. **workspaces 名不副实**：`package.json` 声明 `workspaces: ["packages/*"]`，但 12 个包中只有 `guard` 和 `verify` 有 `package.json`，其余靠 `../../policy/src/policy.mjs` 深路径 import，重构脆弱。
3. **`walk` 静默截断违背自身不变式**：默认 `maxFiles: 2000`，各 check 更只有 400/500/800；超出部分既不报错也不进 `coverage`，一个 5000 文件的仓库只扫 800 个仍可判 `clean`——与"部分完成必须显式化"的核心主张矛盾。
4. **gateway 健壮性不足**：`spawn` 后只挂 `exit`，无 `error` 监听，命令不存在时抛未捕获异常；JSON 解析失败的行原样转发（fail-open）；拒绝 batch 时回 `id: null`，客户端挂起的请求永不 resolve，且 batch 的正确应答应为数组。
5. **CLI 参数解析过简**：`parse()` 不支持 `--port=8080`（会被解析成名为 `port=8080` 的布尔 flag），布尔/取值靠"下一个 token 是否以 `--` 开头"的启发式。
6. **无 lint/format 配置**：仓库无 ESLint/Prettier 配置，也无 `lint` script；风格在 ES5 函数式与新代码箭头函数之间不一致。
7. **Dockerfile 以 root 运行、无 HEALTHCHECK**，`COPY . /app` 全量拷贝；CI 的 docker job 用 `--allow-stale` 放宽了新鲜度校验。
8. 多处注释自陈历史缺陷（0.5.0 误通过 required-evidence gate、版本字符串漂移、workflow 冒号导致 YAML 失效、Windows 上 39 个失败），说明质量改进偏事后补丁式。

## 五、总体评价

工程纪律相当好：注释解释"为什么"而非"做什么"、不变式进测试（`invariant.mjs`）、YAML 语法被断言、平台差异显式门控、README 诚实标注未实现的企业特性（SSO/RBAC/多租户）。主要风险集中在**重复实现缺抽象**、**扫描覆盖上限未纳入覆盖率**、以及 **gateway 的健壮性与 JSON-RPC 语义正确性**三点，建议优先处理第 1、3、4 项。