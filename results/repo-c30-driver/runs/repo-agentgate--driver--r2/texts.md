

<!-- round 1: first, 213 s, cut=False -->
**本轮进展（Round note）**

已读完 `package.json`/`README.md`、CLI 入口 `bin/agentgate.mjs`（653 行）、`packages/guard/src/engine.mjs`、`packages/policy/src/evaluate.mjs`、`packages/service/src/server.mjs`、`packages/gateway/src/decide.mjs`、`packages/verify/src/check.mjs`、`packages/collect/src/coverage.mjs`，并枚举出 13 个包（collect / guard / policy / verify / service / inventory / history / watch / gateway / mcp / pack / release / backup）与 guard 的 10 个检查器（transport、tool-description、supply-chain、source-injection、mcp-config、install-hooks、content-injection、agent-settings、a2a 等）。

核心机制已确认：项目把「agent 使用的 MCP 工具」当作供应链对象治理，靠一条不变式串起全部输出——`clean` 只有在所有检查都真的跑完时才允许发出，任何崩溃/缺证据都会把结论降级为 `incomplete`（退出码 2，且刻意不受 `--fail-on` 影响）。同时注意到几处值得写进报告的质量风险：`bin/agentgate.mjs` 单文件 653 行承担了 12 个子命令的解析与编排、`parse()` 对标量参数的解析方式对 `--flag=false` 这类写法不友好、`evaluate()` 里对 `scan`/`records` 的校验是散落的 `if` 而非统一 schema 校验，以及 `verify/src/check.mjs` 中用 `new Date()` 默认参数导致时间相关判定依赖注入才能测准。

下一轮我打算补读 `packages/collect/scripts/build-index.mjs`、`packages/guard/src/checks/index.mjs` 与 `.github/workflows`，确认 CI 与索引构建链路后，再产出最终的 800 字中文报告。

<!-- round 2: resume, 350 s, cut=False -->
**Round note（第 2 轮）**

本轮沿调用链补读了 `packages/guard/src/checks/index.mjs`、`packages/policy/src/policy.mjs`、`packages/guard/src/fs-scan.mjs`、`packages/history/src/ledger.mjs`、`packages/mcp/src/tools.mjs`、`packages/inventory/src/inventory.mjs`、`.github/workflows/test.yml`，并枚举了 `packages/*/test/*.test.mjs`（52 个）与根目录 `test/`。

需要修正上轮的一处说法：`ALL_CHECKS` 实际导出 **9** 个检查器（`checks/` 下 10 个文件里有一个是 index 本身），上轮我按文件数写成了 10。

本轮新发现的具体质量问题（可作为报告素材）：
- `policy.mjs` 里 `normalizePolicy()` 缺省 `threshold` 用 `"high"`，而 `DEFAULT_POLICY_DOC` 写的是 `"medium"` —— 同一份策略在"没给文件"和"给了文件但没写 threshold"两种路径下阈值不同。
- `matchesServer()` 只支持单个 `*`，含两个星号的 pattern 会静默永不匹配（既不报错也不告警）。
- `asJson()` 把"文件不存在"和"JSON 语法错误"折叠成同一句 `policy could not be read`，无法区分。
- `ledger.mjs` 的 `readLedger()` 对每行 `JSON.parse` 没有 try/catch，一行损坏会让整个 `history`/`summarize` 抛栈退出而不是报成 problem；`appendCapture()` 每次追加都全量重读账本（O(n²)）且无文件锁，并发抓取会破坏 hash 链。
- `mcp-config.mjs` 的 `PINNED = /@\d/` 把 `npx pkg@^1.2.3`、`@latest` 判为未固定（假阳性），且 `RUNNERS` 是硬编码 6 项。
- 测试分布不均：`packages/inventory` 没有自己的 `test/` 目录，其测试放在仓库根 `test/inventory*.test.mjs`，与其他 13 个包的结构约定不一致。

下一轮我打算读 `docs/capabilities.md` 与 `packages/collect/scripts/build-index.mjs`，核对"文档声称"与"代码实际"的差距，然后开始写正式报告。

<!-- round 3: resume, 393 s, cut=False -->
**Round note（第 3 轮）**

本轮读完 `docs/capabilities.md`、`docs/verification.md`、`packages/collect/src/execution.mjs`、`packages/collect/scripts/build-index.mjs`、`packages/gateway/src/proxy.mjs`，以及 `bin/agentgate.mjs` 的 437–653 行（命令分发段）和 README 剩余部分。

新发现的、可直接写进报告的具体缺陷：
- **`bin/agentgate.mjs:~600`**：`else if (args.command === "framework") framework(args.flags).catch(...)` —— `framework()` 是同步函数且所有分支都以 `process.exit()` 收尾，返回 `undefined`，`.catch()` 一旦真被取到就是 `TypeError`；现在只是被 `process.exit` 掩盖掉的死代码。
- **`packages/gateway/src/proxy.mjs`**：`handleClientLine()` 对无法 `JSON.parse` 的行直接 `child.stdin.write(line)` 转发且**不写日志、不计入 stats**，即畸形 JSON-RPC 是一条绕过策略的 fail-open 路径；批量请求被拒时回的是 `{"jsonrpc":"2.0","id":null,...}` 而不是按 id 逐一应答，客户端无法关联；且 `stats.refused += calls.length` 把整批（含被允许的调用）全计为 refused。
- **输出文件语义不一致**：`check --out` 用裸 `writeFileSync`（静默覆盖），而 `inventory`/`discover`/`framework` 一律用 `{flag:"wx", mode:0o600}` 拒覆盖。
- **`proxy` 无策略兜底**：`loadPolicy(flags.policy || "agentgate.policy.json")` 缺文件即 exit 3，而 `check` 会回落到 `defaultPolicy()`。
- `build-index.mjs` 的 `aggregateVerdict()` 只把 `clean` 用 `canBeClean()` 把关，`findings` 不把关（注释解释这是为了修掉"871 条被降级为 incomplete"的旧问题）——这个不对称是有意的，但会让 `findings` 记录在证据不全时仍被当作定论。
- `docs/verification.md` 里 `measure-verify.mjs` 的"precision 100%（8/8）、recall 89%（8/9）"样本量只有 8~9 条，作为"measured instead of assumed"的证据偏薄。
- `docs/capabilities.md` 自己列出了缺项（无 Merkle 证明、无 Ed25519 签名、无行为序列检测、无 SSO/RBAC/多租户）并明写"**第一个外部用户还没有**"——这是最大的非技术性风险，且已被自我记录。

下一轮我会做最后一次交叉核对（`packages/guard/src/discover.mjs` 与 `packages/policy/src/sarif.mjs`），随后开始写 800 字正式报告。

<!-- round 4: resume, 222 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 5: resume, 3 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 6: resume, 3 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 7: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 8: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 9: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 10: resume, 3 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 11: resume, 3 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 12: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 13: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 14: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 15: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 16: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 17: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 18: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 19: resume, 3 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 20: resume, 3 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 21: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 22: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 23: resume, 332 s, cut=False -->
已读完 `packages/pack/src/classes.mjs` 与 `packages/policy/test/policy.test.mjs`，核对确认：`policy.test.mjs` 断言 `normalizePolicy({})` 的 threshold 为 `high`，而 `defaultPolicy()` 走的是 `DEFAULT_POLICY_DOC` 的 `medium` —— 两个"默认"不一致且只有前者被测试覆盖。至此对 13 个包与主链路已完成通读，以下是完整报告。

---

# agentgate 代码分析报告

## 一、这个项目解决什么问题

`@zhiliangtech/agentgate`（v0.6.0，AGPL-3.0，零第三方依赖）把自己定位为**"agent 所运行工具的控制面"**：枚举一个组织/生态里存在哪些 MCP server（inventory）、每条结论背后的原始证据是什么（evidence）、公司拒绝什么（policy）、以及这些判断如何在 CI 与运行时被执行（enforcement）。

它全部说服力建立在一条不变式上：**`clean` 只有在每一项检查都真的跑完时才允许发出**；任何测不到的部分标为 `unmeasured`，含未测部分的产物只能是 `incomplete`，绝不降级伪装成 `clean`。这条规则在代码里被反复实现，并在 `packages/guard/test/invariant.mjs` 里被当作测试断言。

## 二、整体架构

npm workspaces（`packages/*`）+ 单一 CLI 入口 `bin/agentgate.mjs`（653 行，12 个子命令）。数据主链路是**离线采集 → 索引 → 多消费端**：

```
collect/mcp-audit.mjs（注册表普查）
  → collect/scripts/guard-scan.mjs（包清单扫描）
  → collect/scripts/build-index.mjs  → data/index.json
       ├─ deriveVerdict() / aggregateVerdict() 推导三值判据
       ├─ service/server.mjs  只读 HTTP API + badge
       ├─ mcp/tools.mjs         MCP stdio 只读查询
       ├─ history/ledger.mjs    哈希链账本 + diff
       └─ pack/pack.mjs           可自校验证据包
```

策略侧则是 `policy/evaluate.mjs` 把 `guard` 的本地扫描 + `collect` 的证据记录合并成一个 verdict，再由 `action.yml` 在 GitHub Actions 里落地（SARIF + PR 评论 + 退出码）。

## 三、核心模块职责

- **collect**：`mcp-audit.mjs`/`github-census.mjs` 产出 census；`scripts/build-index.mjs` 只做拼装不做扫描，`deriveVerdict()` 要求所有 block 状态已知且 `findings` 非空才允许 `findings`，`aggregateVerdict()` 只在候选为 `clean` 时用 `execution.mjs:canBeClean()` 把关。`src/execution.mjs` 生成 `scanner_execution` 块，字段刻意用 snake_case 以对齐 modelcontextprotocol/registry#1404；`componentComplete()` 要求 `completed && output_present && output_parseable && semantic_consistency==="ok"` 四项齐备。
- **guard**：`engine.mjs:runScan()` 收集 findings 与 `checksFailed`，任一 check 抛异常即整份扫描 `incomplete`；`exitCodeFor()` 里 `incomplete` 恒为 2 且刻意无视 `--fail-on`。`fs-scan.mjs:makeReader()` 对 >16MB 文件抛错而非静默跳过。`checks/index.mjs` 导出 **9** 个检查器（mcp-config、install-hooks、content-injection、transport、tool-description、supply-chain、agent-settings、a2a、source-injection）。`discover.mjs` 从本机 MCP 配置反推工具清单，刻意不打印 `env` 值与参数。
- **policy**：`policy.mjs`（策略语言 + `matchesServer` 单星号 glob）、`evaluate.mjs`（三值裁决）、`sarif.mjs`（把未测/失败也写成 error 级结果并设 `executionSuccessful:false`）、`html-report.mjs`、`framework.mjs`（AI-CAIQ 58 条映射）。
- **service**：`server.mjs` 纯路由 + `loadIndex()` 以 mtime+size 复校验缓存（`scripts/bench.mjs` 实测 p50 29.6ms→1.1ms）；`start.mjs` 负责 HEAD、`x-request-id`、`/metrics` 仅限 loopback、拒绝带 body 的请求（413）。
- **gateway**：`proxy.mjs` + `decide.mjs`，在 stdio 上拦截 `tools/call` 并从 `tools/list` 移除被禁工具。
- **pack**：`classes.mjs` 定义 9 个"可测证据类"，`classContractProblems()` 强制实现与声明双向一致，否则拒绝生成包。

## 四、代码质量问题与风险

1. **CLI 单文件过重**：`bin/agentgate.mjs` 653 行承担全部 12 命令的解析与编排；`parse()` 不支持 `--flag=false`（会被解析成键名 `"flag=false"`）；分发处 `framework(args.flags).catch(...)` 对同步函数取 `.catch`，目前仅因所有分支先 `process.exit` 才没炸。
2. **默认值不一致**：`normalizePolicy()` 缺省 `threshold:"high"`，`DEFAULT_POLICY_DOC` 却是 `"medium"`；测试只锁住了前者。
3. **重复实现**：`asJson()` 在 `policy.mjs` 与 `build-index.mjs` 各写一份，且都把"文件不存在"和"JSON 语法错误"折叠成同一句 `policy could not be read`。
4. **`history/ledger.mjs`**：`readLedger()` 对每行 `JSON.parse` 无 try/catch，一行损坏会让 `history`/`summarize` 抛栈退出而不是报成 problem；`appendCapture()` 每次全量重读账本（O(n²)）且无文件锁，并发抓取会破坏 hash 链。
5. **gateway 存在 fail-open**：`proxy.mjs:handleClientLine()` 对无法 `JSON.parse` 的行原样转发给子进程，既不写日志也不计入 stats，畸形 JSON-RPC 即绕过策略；批量请求被拒时回的是 `{"jsonrpc":"2.0","id":null,...}` 而非按 id 逐应答，客户端无法关联；`stats.refused += calls.length` 把整批（含被允许的调用）全计为拒绝。
6. **写文件语义不一致**：`check --out` 用裸 `writeFileSync`（静默覆盖），而 `inventory`/`discover`/`framework` 一律 `{flag:"wx",mode:0o600}` 拒覆盖。
7. **参数策略不一致**：`proxy` 缺 policy 文件直接 exit 3，`check` 则回落 `defaultPolicy()`。
8. **版本来源不一致**：CLI 正确地从 `package.json` 读 `VERSION`，但 `sarif.mjs` 在 `meta.version` 缺失时回落到硬编码 `"0.1.0"`。
9. **测试分布不均**：`packages/inventory` 是唯一没有自己的 `test/` 目录的包，其测试散落在仓库根 `test/inventory*.test.mjs`。
10. **自证证据偏薄**：`docs/verification.md` 用 8~9 条标注文本得出"precision 100% / recall 89%"，样本量不足以支撑"measured instead of assumed"。
11. **最大风险是非技术性的**：`docs/capabilities.md` 自己列出缺项（无 Merkle 证明、无 Ed25519 签名、无行为序列检测、无 SSO/RBAC/多租户），并明写"**第一个外部用户还没有**"；README 亦承认 Team/Enterprise 定价是未验证假设。项目工程质量与文档诚实度都明显高于同规模开源工具，但产品价值目前只有作者一方能验证。

**一句话结论**：这是一个设计诚实、测试扎实、但商业上仍未经外部验证的 MCP 生态证据控制面；主要改进空间集中在 CLI 单文件过大、若干默认值与写文件语义不一致、以及 `proxy` 对畸形 JSON-RPC 的 fail-open 路径。

<!-- round 24: resume, 4 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 25: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 26: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 27: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 28: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 29: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 30: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 31: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 32: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 33: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 34: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 35: resume, 5 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 36: resume, 4 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 37: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 38: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 39: resume, 3 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 40: resume, 4 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 41: resume, 3 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 42: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 43: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 44: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 45: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 46: resume, 91 s, cut=True -->
