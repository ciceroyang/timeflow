

<!-- round 1: first, 746 s, cut=False -->
## agentgate 仓库分析报告

### 一、项目要解决的问题

agentgate（`@zhiliangtech/agentgate` v0.6.0，AGPL-3.0）针对的是 **AI Agent 所使用工具（主要是 MCP server）的供应链治理与取证问题**：一个企业到底在用哪些 MCP 工具、这些工具有没有被真正扫描过、公司的禁令有没有在 CI 和运行时被执行。

它的全部设计围绕一条不变式（README、`guard/src/engine.mjs`、`policy/src/evaluate.mjs` 都反复重申）：**`clean` 只有在所有检查都真正跑过时才允许输出**；任何"没测到"（unmeasured）都会把结论降级为 `incomplete`（退出码 2），从而杜绝安全扫描器最常见的失效模式——"活儿没干却亮了绿灯"。0/1/2 三态退出码（clean/findings/incomplete）在 CLI、GitHub Action、证据包里保持一致，且 `incomplete` 优先级高于 `--fail-on`。

### 二、整体架构

架构是**"单一 CLI 入口 + 多包分层 + 一份可校验索引"**，运行期零第三方依赖（CI 用 `scripts/check-zero-deps.mjs` 断言这一点）：

- **数据层**：`packages/collect` 产出 `data/index.json`（证据索引）；`data/` 里还提交了 `sample-index.json` 与 `reviewed-criticals.json`。
- **逻辑层**：guard（扫描）/ policy（判定）/ history（快照与 diff）/ verify（声明核查）。
- **交付层**：`bin/agentgate.mjs` 一个入口分发 13 个子命令（serve / refresh / check / audit / inventory / discover / pack / watch / diff / mcp / proxy / framework / history）；`packages/service` 提供只读 HTTP API；`site/` 是自建静态站（中英双份 HTML）；`Dockerfile`+`docker-compose.yml`+`deploy/`（Caddyfile、systemd、cron）+ 5 个 GitHub Workflow（test 分别在 ubuntu / windows / minimum-node 三个 job 上跑，另有 publish、pages、action-verify）。

### 三、核心模块职责

| 模块 | 职责 |
|---|---|
| `collect` | MCP registry 与 GitHub topic 普查（`mcp-audit.mjs`、`github-census.mjs`）→ `guard-scan.mjs` → `build-index.mjs`；并生成 `scan-execution/v1` 执行块（`execution.mjs`：哪些 scanner 跑了、输出是否存在且可解析、是否自洽） |
| `guard` | 静态扫描引擎 `runScan` + 9 个 check（mcp-config / install-hooks / content-injection / transport / tool-description / supply-chain / agent-settings / a2a / source-injection）。抛异常的 check 记入 `checksFailed` 并把 verdict 强制改为 `incomplete` |
| `policy` | 声明式策略 v1（threshold / required.pinnedPackages / required.measuredEvidence / required.scanners / forbidden.*）、`evaluate`、SARIF 生成、静态 HTML 报告、AI-CAIQ 58 条问题映射（`framework.mjs`） |
| `gateway` | stdio 形式的 MCP 代理：策略拒绝的 `tools/call` 本地作答不转发，被禁工具从 `tools/list` 移除，所有决策写 JSONL 日志 |
| `history` | 哈希链账本（每行 `prev` 指向上一行 hash）+ 索引 diff，重点指标是"版本没变但证据变了"的 silent 变更 |
| `service` | 只读 API：`/health`、`/metrics`、`/v1/index/summary`（registry 与 repository 两类记录分开计数）、`/v1/servers/:name`、`/badge/:name.svg`；按 mtime+size 做解析缓存 |
| `verify` | 声明核查：supported / contradicted / unchecked 三态，刻意不给置信度分数 |
| `watch` / `pack` / `inventory` / `mcp` / `backup` / `release` | 增量捕获归档、证据包（含 manifest 封条与 `--verify`）、工具清单比对、MCP server 本体、备份、发布一致性 |

### 四、代码质量问题与潜在风险

1. **`workspaces` 声明与实际不符**：根 `package.json` 声明 `workspaces: ["packages/*"]`，但 13 个 packages 目录里只有 `guard` 和 `verify` 有 `package.json`，其余 11 个只是裸目录。打包完全依赖根 `files` 白名单，历史上确实因此发布过"没有索引可服务"的版本；这种结构下次仍会漏文件。
2. **重复实现泛滥**：`parse()/parseArgs()` 有 12 份；`severityRank` 在 `guard/src/engine.mjs` 与 `policy/src/policy.mjs` 各一份；`exitCodeFor` 有两份且语义不同（engine 版接受 `failOn`，policy 版固定）；HTML 转义有 4 份（`inventory/report.mjs`、`policy/html-report.mjs`、`pack/pack.mjs`、`service/server.mjs` 的 `xml()`）。这是"零依赖"策略的直接代价，任何一处修复都要改多处。
3. **CLI 参数解析有缺陷**：`bin/agentgate.mjs` 的 `parse` 只支持空格分隔，`--port=8080` 会被解析成名为 `port=8080` 的布尔 flag；也无法区分布尔与取值（`--verbose file.json` 会把位置参数吞成 `--verbose` 的值）。
4. **gateway 协议正确性风险**：对 JSON-RPC batch 只回一条 `id: null` 的错误，而客户端会期待 N 条响应，可能挂住；无法解析的行被原样转发给子进程（fail-open），仅处理了 BOM；子进程 stderr 用 `inherit`，不进入审计日志；且代理侧对消息长度无上限，而 `mcp/protocol.mjs` 自己有 8 MB 上限——两处标准不一致。
5. **`check` 对非 npm 项目实质不可用**：`recordsFor` 靠 `root/package.json` 的 name+version 精确匹配索引记录，非 Node 仓库永远返回 `[]`；一旦策略要求 `measuredEvidence`，结果必然 `incomplete`(2)。这是有意设计，但文档没有明说适用范围。
6. **一致性小瑕疵**：`transport.checkConfig` 遇到 JSON 解析失败静默返回空，而 `mcp-config` 会报 `AG-MCP-001`——同类输入两种处理，削弱"未测到必须可见"的自身主张。
7. **仓库体积与噪声**：多 MB 的 `data/sample-index.json`、`data/reviewed-criticals.json` 与 `site/` 根/en 双份 HTML 都提交进 git，而索引每天重建，长期会产生大量提交 churn。
8. **能力夸大风险已被自己记录**：`docs/capabilities.md` 明确承认 SSO/SAML、RBAC、多租户、签名审计导出均未实现，Team/Enterprise 定价是"未验证假设"；README 也承认对内部服务健康状态不做断言。对外承诺与代码实现之间仍需持续核对。

**总体判断**：项目概念清晰、文档与测试密度极高（多 acceptance 脚本 + 语料回归 + 基准测试 + 自扫描），工程纪律强；主要风险不在算法而在**工程结构性问题**——包边界与 CLI 解析的重复/缺陷、gateway 的协议正确性，以及把数据与站点提交进仓库带来的维护成本。