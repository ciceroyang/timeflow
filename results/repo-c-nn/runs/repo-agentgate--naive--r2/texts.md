

<!-- round 1: first, 547 s, cut=False -->
已读完 README、CLI 入口、guard/policy/gateway/service/collect/watch/inventory 等核心源码、CI 工作流与 Dockerfile。以下是分析报告。

---

# agentgate 仓库分析报告

## 一、这个项目解决什么问题

agentgate（npm 包 `@zhiliangngtech`→`@zhiliangtech/agentgate`，v0.6.0，AGPL-3.0-only，零运行时依赖，Node ≥20）把自己定位为**"Agent 所运行工具的控制平面"**：针对 MCP server / agent 工具链做供应链治理。它做四件事——**盘清家底（inventory）→ 留存证据（evidence）→ 声明禁令（policy）→ 在 CI 与运行时执行（enforce）**。

它的核心卖点是一条反直觉的不变量：**只有全部检查真正跑完才允许输出 `clean`；任何测不到的部分是 `unmeasured`，产物就是 `incomplete`（退出码 2），绝不降级为通过**。README 与 `packages/guard/README.md` 说明这条规则源自上游真实事故（`sattyamjjain/agent-audit-kit#743`：扫描器崩溃被记为 INFO，分数仍显示 100/A、SARIF 零结果、退出码 0）。这条不变量贯穿 engine、policy、collect、watch、pack，是整份代码的组织原则。

## 二、整体架构

单一入口 `bin/agentgate.mjs`（653 行）做命令分发（serve/refresh/check/audit/inventory/discover/pack/watch/diff/mcp/proxy/framework/history/version），业务逻辑全部落在 `packages/*` 的 13 个 workspace 包里，全部用原生 `node:` 模块实现（CI 用 `scripts/check-zero-deps.mjs` 断言零依赖）。

数据流水线是"采集 → 索引 → 分发"：`packages/collect/mcp-audit.mjs` 生成 census → `collect/scripts/guard-scan.mjs` → `build-index.mjs` 合成 `data/index.json`（附带 `github-census`/`repository-classification`/`package-audit`，按 `--repositories` 增量开启）→ 由 `packages/service` 以只读 HTTP API（`/health`、`/metrics`、`/v1/servers`、`/badge/:name.svg`）和 `site/*.html` 静态站对外提供。索引本身通过 `packages/history/ledger.mjs` 的哈希链存档，`watch` 复用同一 `hashOfLine` 追加链式归档。CI 有 ubuntu / windows / minimum-node 三个 job 加 docker 构建冒烟，`.github/workflows` 里还额外校验所有 YAML 可解析。

## 三、核心模块职责

| 包 | 职责 |
| --- | --- |
| `guard` | 扫描器本体：`engine.mjs`（runScan + exitCodeFor + 严重度排序）、`fs-scan.mjs`（遍历 + 16MB 读取上限，超限抛错而非静默跳过）、9 个 check（mcp-config / install-hooks / content-injection / transport / tool-description / supply-chain / agent-settings / a2a / source-injection）、`codex-toml.mjs`（手写 TOML 解析）、自带 CLI 与 GitHub Action |
| `collect` | 注册表/仓库普查、`execution.mjs`（`agentgate.scan-execution/v1` 证据块，字段刻意对齐 registry#1404 而非本地 camelCase）、`coverage.mjs`、`cache.mjs` |
| `policy` | `policy.mjs`（v1 语言 + 极简 glob 匹配，刻意不支持正则）、`evaluate.mjs`（三态裁决）、`sarif.mjs`、`html-report.mjs`（含 HTML 转义）、`framework.mjs`（AI-CAIQ 58 条归属划分） |
| `gateway` | stdio 中间人代理：拒绝的 `tools/call` 本地应答、`tools/list` 移除禁用工具、全量 JSONL 审计日志 |
| `service` | 零依赖 HTTP 层：按 mtime+size 缓存索引、loopback-only `/metrics`、有界令牌桶限流、安全响应头、显式设置 headers/request/keepAlive 超时 |
| `verify` | 交叉核验"声明"：日期合法性、引用标记与 URL 可达性（明确拒绝"置信度分数"） |
| `inventory` / `pack` / `watch` / `history` / `mcp` / `backup` / `release` | 输入解析与匹配（拒绝 env/凭据、上限 500 项 / 1MB）、证据包与封条、链式归档、索引 diff、MCP stdio 只读服务、备份、发布检查 |

## 四、代码质量问题与潜在风险

1. **`--fail-on` 被静默忽略。** `bin/agentgate.mjs:318`（`audit` 用法）与 `action.yml` 都接受 `--fail-on`，但 `runCheck`/`evaluate` 从不读取 `flags["fail-on"]`，阈值只来自策略文件；只有 `packages/guard/bin/agent-guard.mjs` 真正使用它。这与项目对 `--checks` 明确坚持的"未知参数是错误而非静默跳过"自相矛盾。
2. **同名函数双份实现且语义分歧。** `exitCodeFor` 在 `guard/src/engine.mjs`（受 `failOn` 影响）与 `policy/src/evaluate.mjs`（任何 finding 即 1）各写一遍；`severityRank` 也同时存在于 engine 与 policy。`collect/src/execution.mjs` 已导出 `canBeClean`，`evaluate.mjs` 却把同样判定内联重写。这类复制是漂移温床，而 README 承诺的不变量测试只覆盖 guard 那一份。
3. **入口文件里的死代码。** `framework(args.flags).catch(...)` 调用的是同步函数（所有分支都 `process.exit`），`.catch` 永不生效，一旦将来有分支返回就会抛 `TypeError`；该分支的错误文案还写成 `"watch:"`（复制粘贴）。同一文件里 `check`/`audit` 用 `process.exit`，`inventory`/`discover` 用 `process.exitCode`，风格不统一。
4. **入口承载渲染逻辑。** 653 行的 CLI 把控制台文本拼装写在 `runCheck` 内，而其他命令都在 `packages/`；入口既是路由又兼业务，结构不对称。
5. **service 层小瑕疵。** `for (const name of Object.keys(securityHeaders())) res.setHeader(name, securityHeaders()[name])` 每请求重复构造 N+1 次；`/v1/index/summary` 对 records 做三次独立遍历且结果不缓存（只缓存解析后的 JSON）；`verdicts[r.verdict]` 未过滤非法 verdict，会生成 `"undefined"` 键，而 badge 路由反而做了白名单校验。
6. **gateway 协议正确性。** 拒绝 JSON-RPC batch 时返回单个 `"id": null` 对象而非数组响应；`stats.refused += calls.length` 把一个 batch 里所有调用都记为拒绝，而实际只有一个被禁；`spawn` 只挂了 `exit`，没有 `error` 监听，子进程 spawn 失败会变成 unhandled error。
7. **容器与平台。** Dockerfile 以 root 运行且无 `HEALTHCHECK`；`COPY . /app` 全量拷贝。CI 注释自陈"测试在 Windows 上曾有 39 个失败，实为平台差异（SIGTERM/符号链接）"，改用平台门控后仍意味着开发机上的绿灯证据被削弱。
8. **规模与一致性。** `data/` 提交大量 JSON（`reviewed-criticals.json`、`atr-conditions.json`）带来仓库体积与 churn；README 自陈企业能力（SSO/RBAC/多租户/签名审计导出）尚未实现，定价属未验证假设，且明确说托管服务当前健康状态未被断言。
9. **风格两套方言**：`inventory.mjs`/`pack` 用箭头函数 + 单引号，`policy`/`guard`/`engine` 用 ES5 `function` + 双引号，仓库无格式化配置统一。

## 五、验证说明

本次运行仅有只读工具，无法执行 `npm test`（约 669 个 `test()` 用例，含 `packages/*/test`），因此上述结论全部来自源码阅读，未经运行验证。总体判断：架构分层清晰、不变量设计一致且有测试与 CI 矩阵支撑，主要风险集中在**同一语义的多处重复实现**、**被忽略的 CLI 参数**以及**零依赖策略带来的自研解析器维护负担**（手写 TOML、SVG、SARIF、限流器均由自测保证正确性）。