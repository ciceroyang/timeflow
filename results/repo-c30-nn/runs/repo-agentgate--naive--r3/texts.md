

<!-- round 1: first, 475 s, cut=False -->
阅读已覆盖 README（中英双语）、package.json、bin CLI、guard/policy/service/gateway/collect/verify/history/watch/pack/mcp 各包源码、CI 工作流与 Dockerfile。以下是分析报告。

---

# agentgate 仓库分析报告

## 一、项目解决什么问题

agentgate（npm 包 `@zhiliangangtech/agentgate`，v0.6.0，AGPL-3.0）是一个面向 **AI Agent 工具层（MCP server 生态）的"控制面"**：清点公司在用的 MCP 工具、为每条结论保留可复现的证据、以声明式策略写明公司拒绝什么，并在 CI 和运行时执行该决定。它针对的核心痛点是安全扫描器常见的"给没做过的活发绿灯"：项目规定 `clean` 只有在**所有检查都真实运行**时才可给出，任何崩溃或缺失的检查都会把结论降级为 `incomplete`（退出码 2），且无法通过降低 `--fail-on` 阈值来洗白。项目刻意保持**零第三方依赖**（CI 里有 `check-zero-deps.mjs` 断言这一点），只做静态分析，从不执行被扫描的工具。

## 二、整体架构

架构是"单 CLI 入口 + 每包单一职责"的 monorepo（`packages/*` workspaces）：

- **数据流水线**：`collect` 从官方 MCP 注册表分页抓取 → 生成 `data/index.json`（含 `refresh` 快照、`history/ledger.jsonl` 哈希链账本）；
- **判定层**：`guard` 静态扫描 + `policy` 策略评估，产出三态结论（clean / findings / incomplete）；
- **交付层**：`service`（只读 HTTP 服务 + Prometheus 指标 + SVG badge）、`inventory`（浏览器内比对报告）、`pack`（带 manifest 哈希封条的证据包）、`mcp`（把只读查询以 stdio MCP server 形式暴露）；
- **执行层**：`gateway` 作为 stdio 代理在运行时拦截被禁的工具调用。

## 三、核心模块职责

| 模块 | 职责 |
|---|---|
| `bin/agentgate.mjs` | 唯一 CLI：serve/refresh/check/inventory/watch/mcp/pack 等，653 行 |
| `guard` | 9 个检查器（supply-chain、mcp-config、transport、injection 等）+ 引擎；引擎把"检查抛异常"记入 `checksFailed` 并强制 verdict=incomplete（`engine.mjs`） |
| `policy` | v1 策略语言（threshold、forbidden rules/servers/tools、required scanners）与 `evaluate()` 三态评估、SARIF/HTML 渲染 |
| `collect` | 注册表普查、版本去重（newestPerServer）、仓库归类、provenance 校验、guard-scan 与 build-index |
| `verify` | 用外部事实检验断言：URL 可达性（404=contradicted）、日期/月份有效性、引用标记，刻意不给"置信度分数" |
| `history` | 追加式哈希链账本 + 内容寻址快照，防"把今天的索引标上昨天的日期" |
| `gateway` | stdio JSON-RPC 代理：拒绝 forbidden `tools/call`（含 batch 整体拒绝）、从 `tools/list` 移除被禁工具、审计日志 |
| `service` | 零依赖 HTTP 层：mtime+size 缓存索引、缺索引时 503 而非空答复、限流器（有界 bucket 防内存泄漏）、HEAD 支持、安全响应头 |

## 四、代码质量问题与潜在风险

**优点**先说一句：注释质量极高（大量解释"为什么"）、CI 覆盖 Ubuntu/Windows/最低 Node/Docker 四套矩阵、有 benchmark 与自扫描步骤。

**问题与风险**：

1. **CLI 参数解析脆弱**（`bin/agentgate.mjs` 的 `parse()`）：不支持 `--flag=value` 形式；`--flag --other` 会把 `--other` 吞为 true 值后偏移解析；`--port abc` 会 `Number()` 成 NaN 而无校验。
2. **无 lint/格式化配置**：仓库没有 eslint/prettier 配置，风格仅靠人工自律；代码里存在重复实现——`sha256Hex` 在 `watch.mjs` 与 `ledger.mjs` 各写一份（watch 已 import `hashOfLine`，说明有去重意识但没做彻底），`exitCodeFor` 也在 `guard/engine.mjs` 和 `policy/evaluate.mjs` 各有一份且语义不同（前者支持 fail-on，后者不支持）。
3. **纯 JS 无类型检查**：零依赖策略的代价是没有 TypeScript，大量 `typeof x === "object"` 手写防御散落在各模块（如 `discover.mjs` 的 entriesFromMap），字段拼写错误只能靠测试兜底。
4. **verify 模块的语义不一致**：`check.mjs` 宣称三态（supported/contradicted/unchecked），但 `citationProblems()` 返回 `status: "pending"` 这个第四态；`dateProblem` 只检查句中**第一个**日期；月份名匹配用双向 `indexOf` 前缀比较，"jan"、"ma" 都算合法月份，判定过宽。
5. **semver 比较过于简化**：`mcp-audit.mjs` 的 `compareVersions` 只取前三段数字，四段版本被截断，prerelease 只做 0/1 排序，`2.0.0-beta.2` 与 `2.0.0-beta.10` 会被判等。
6. **安全面**：`Dockerfile` 以 root 运行 node 且无 HEALTHCHECK；service 无认证（对只读服务可接受，但 `SECURITY.md` 承诺的托管端点值得注意）；`readLedger` 对畸形 JSONL 行直接抛异常而非降级报告。
7. **单维护者风险**：SECURITY.md 自述"one maintainer, no bug bounty"，AGPL 许可 + private:false 的商业模式对长期维护是现实约束。

总体评价：工程纪律和文档诚实度明显高于同规模项目，主要短板集中在手工参数解析、缺少静态检查工具链，以及个别工具函数（版本比较、日期解析）的实现精度不足以支撑其"证据必须严谨"的产品主张。