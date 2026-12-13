

<!-- round 1: first, 122 s, cut=False -->
**本轮记录（round note）：** 本轮以只读方式完成了初步勘察：读取 `package.json`（确认 `@zhiliangtech/agentgate` v0.6.0、纯 ESM、零运行时依赖、Node ≥20、AGPL-3.0，以及 `bin/agentgate.mjs` 单一 CLI 入口）、`bin/agentgate.mjs` 前 120 行（确认 `serve / refresh / check / audit / inventory / discover / watch / framework / pack / mcp` 等子命令与 `data/index.json` 索引解析策略），并枚举出 163 个 `packages/**` 源文件，确认存在 collect / guard / policy / verify / service / gateway / history / inventory / watch / pack / mcp / release 共 12 个包；同时详读了 `packages/guard/README.md`，掌握其核心卖点——`clean / findings / incomplete` 三态裁决与"退出码 2 不可被降级"的不变量设计。下一轮计划：读取 `packages/guard/src/engine.mjs`、`packages/collect/mcp-audit.mjs`、`packages/service/src/server.mjs` 与 README 剩余部分（180–414 行），以核实各模块实际职责与代码质量（重复代码、错误处理、测试覆盖），随后产出约 800 字的完整中文报告。

<!-- round 2: resume, 150 s, cut=False -->
**本轮记录（round note）：** 本轮读完 `README.md` 剩余部分（181–414 行）、`packages/guard/src/engine.mjs`（全文）、`packages/service/src/server.mjs`（前 140/217 行）与 `packages/policy/src/evaluate.mjs`（全文），把之前"12 个包"的猜测与 README 的 `Layout` 段（只列 8 个：guard/collect/policy/gateway/history/service/verify）做了对齐，确认 `inventory / watch / pack / mcp / release` 是 README 结构图未同步列出的新增包。核心不变量在代码里确实落地：`guard/src/engine.mjs` 的 `runScan()` 用 `checksFailed.length > 0 ? "incomplete" : ...` 决定 verdict，`exitCodeFor(result, failOn)` 刻意在 incomplete 时忽略 `--fail-on` 直接返回 2；`policy/src/evaluate.mjs` 另行实现了同名 `exitCodeFor(result)`（签名不同、不接收 failOn），并在 `checksFailed / evidenceMissing / executionIncomplete / malformed` 四类任一非空时强制 incomplete，说明"三态裁决"在 guard 与 policy 两处是各自独立实现而非共享，存在规则漂移风险。另外记录若干具体实现细节：`service/src/server.mjs` 的 `loadIndex()` 用 `mtime+size` 做 Map 缓存并明确注释了 Windows 15.6ms 时间戳粒度的盲区，`svg()` 对 badge 文本做了 XML 转义，但 `/health` 里的 `stale: age > 26` 是硬编码阈值。下一轮计划读 `packages/gateway/src/proxy.mjs`、`packages/history/src/ledger.mjs`、`packages/collect/src/execution.mjs`，并抽查 `packages/guard/test/*` 与 `packages/policy/test/*` 以核实"崩溃检查永不出 clean"这条不变量是否真有测试覆盖。

<!-- round 3: resume, 101 s, cut=False -->
**本轮记录（round note）：** 本轮读了 `packages/gateway/src/proxy.mjs`、`packages/history/src/ledger.mjs`（前 130/227 行）、`packages/collect/src/execution.mjs`（前 130/157 行）和 `packages/guard/test/invariant.mjs`，补齐了"运行时网关 / 历史账本 / 扫描执行凭证 / 不变量测试"四块。发现两处可写进报告的具体缺陷：一是 `proxy.mjs` 的 `handleClientLine` 在拒绝 JSON-RPC 批量请求时，只写回一条 `{"jsonrpc":"2.0","id":null,...}`，而批量里每个调用各自的 `id` 永远收不到应答（客户端会挂起等待），且 `createProxy` 只监听了 `child.on("exit")`、没有 `child.on("error")`，`spawn` 失败时会静默；二是 `ledger.mjs` 的 `readLedger()` 对每行直接 `JSON.parse(raw[i])` 且无 try/catch，单行损坏会让 `verifyLedger`/`summarize` 整体抛错，且 `appendFileSync` 无文件锁、并发捕获可能破坏 `prev` 链。同时确认 `collect/src/execution.mjs` 有意保留 `scanner_execution` 的 snake_case 字段以对齐上游 `modelcontextprotocol/registry#1404`，而 `buildScanExecution()` 里的 `digestOk = !digest || digest.matches !== false` 意味着"缺 digest"仍可能被判为 complete，与 `guard` 侧"缺证据即 incomplete"的口径不一致，值得在报告中作为风险点提出。

<!-- round 4: resume, 148 s, cut=False -->
**本轮记录（round note）：** 本轮读了 `bin/agentgate.mjs` 的 121–320 行（`refresh` 的 GitHub census/classify 分支、`recordsFor`、`runCheck`、`renderResult`、`check`、`watchCommand`）、`packages/policy/src/policy.mjs` 全文、`packages/guard/src/fs-scan.mjs` 全文，并用 glob 枚举了 gateway/inventory/watch/release/mcp 五个包的全部文件。两点新发现：一是 **`packages/inventory` 是整个 monorepo 里唯一没有 `test/` 目录的包**（`src/` 下有 `inventory.mjs`、`report.mjs`、`web.mjs` 三个文件），且 `package.json` 的 `test` 脚本里也确实没有列它，与 README 宣称的"每个包都有测试"口径不符；二是 `severityRank` 与 `RANK`/`ORDER` 严重度映射在 `packages/policy/src/policy.mjs`（`RANK`）和 `packages/guard/src/engine.mjs`（`ORDER`）里各写了一份，`exitCodeFor` 也有两个签名不同的实现（guard 版收 `(result, failOn)`、policy 版只收 `(result)`），属于重复且已开始漂移的逻辑。另外确认 `runCheck` 里 `--checks` 拼错会 `process.exit(3)`、`recordsFor` 会拒绝 `snapshot/sample` 索引，这些与 README 描述一致。下一轮计划抽查 `packages/policy/test/policy.test.mjs` 与 `packages/mcp/src/tools.mjs`，并确认 `packages/backup` 是否真实存在（`test` 脚本引用了它但首次 glob 未列出）。

<!-- round 5: resume, 150 s, cut=False -->
**本轮记录（round note）：** 本轮确认了 `packages/backup` 确实存在（仅 `src/backup.mjs` + `test/backup.test.mjs` 两个文件，README 的 `Layout` 段完全没提它），并读了 `packages/gateway/src/decide.mjs` 全文、`packages/mcp/src/tools.mjs` 前 110/419 行、`packages/policy/test/policy.test.mjs` 前 90/151 行。发现一处明确的默认值不一致：`packages/policy/src/policy.mjs` 里 `normalizePolicy({})` 的 threshold 默认是 `"high"`（测试第 15 行也断言 `"high"`），但同文件 `DEFAULT_POLICY_DOC` 给 `defaultPolicy()` 用的却是 `"threshold": "medium"`——即"内置默认策略"比"空策略文档"更宽松，README 里只说默认"什么都不额外拒绝"，没披露这个差异。另一处是 `evaluate()` 完全没有消费 `policy.forbiddenTools`（只有 `gateway/src/decide.mjs` 的 `decideToolCall` 用），所以静态 `check` 与运行时 `proxy` 对"禁用工具"的执行力不对称。同时记下 `decideToolCall` 复用 `matchesServer` 做工具名匹配，而 `matchesServer("acme/*", "acme/thing/extra")` 返回 true（测试第 23 行明确断言），说明 `*` 实际跨 `/` 匹配、并非注释所称的"整段匹配"。下一轮计划读 `packages/collect/src/coverage.mjs` 与 `bin/agentgate.mjs` 剩余 320–653 行，随后即可撰写最终报告。

<!-- round 6: resume, 199 s, cut=False -->
**本轮记录（round note）：** 本轮读完 `bin/agentgate.mjs` 剩余 321–653 行（`audit`/`diff`/`history`/`inventory`/`discover`/`framework`/`mcp`/`proxy`/`packCommand` 与命令分发链）、`packages/collect/src/coverage.mjs` 全文、`packages/guard/src/checks/index.mjs` 与 `packages/guard/src/checks/mcp-config.mjs` 前 80 行。新增两条可写入报告的缺陷：一是 `bin/agentgate.mjs` 末尾 `else if (args.command === "framework") framework(args.flags).catch(...)` 对**同步函数**的返回值调用 `.catch()`（`framework()` 内部各分支都以 `process.exit()` 收尾、从不返回，所以错误被掩盖），且该分支的 catch 文案写的是 `"watch: "`，是从 `watch` 分支复制的残留；二是 `collect/src/coverage.mjs` 头部注释明确声称"CLI 与 MCP server 都从这里取数，因为同一份计数不该有两套实现"，但 `packages/service/src/server.mjs` 的 `/v1/index/summary` 里又内联重算了一遍 `execution` 计数（`complete/incomplete/absent`）而没有调用 `computeCoverage()`，正是该注释想避免的漂移。另外确认 `guard/src/checks/index.mjs` 确实导出 9 个 check（与 README「nine checks」一致），`mcp-config.mjs` 新增规则 `AG-MCP-016`（malformed 字段）不在 README 的 `AG-MCP-001…015` 区间内，属文档未同步。下一轮计划抽查 `packages/service/src/limits.mjs`、`packages/verify/src/check.mjs` 与 `packages/pack/src/pack.mjs`，之后即可产出最终报告。

<!-- round 7: resume, 224 s, cut=False -->
**本轮记录（round note）：** 本轮读了 `packages/service/src/limits.mjs`、`packages/verify/src/check.mjs`、`packages/pack/src/pack.mjs`（前 90/385 行）、`packages/watch/src/watch.mjs`（前 90/233 行）。三处新发现：一是 `verify/src/check.mjs` 开篇断言"只有三种结论、不存在第四种"，但 `citationProblems()` 返回的条目里用了 `status: "pending"`，既不在 `SUPPORTED/CONTRADICTED/UNCHECKED` 常量内、也不在 `resolveUrl()` 的返回集合内，属于文档与实现自相矛盾；同时 `defaultHead(url)` 名字暗示 HEAD，实际发的是 `fetch(url, {method:"GET"})`。二是 `service/src/limits.mjs` 的 `evict()` 只在**新建** bucket 时触发，已存在的 key 永不回收（只按 `idleMs` 在遍历顺带清理），且 `evict` 是全量 O(n) 遍历 + 排序，在 `maxKeys=10000` 下每次新增都排序一次；`securityHeaders()` 只有 `nosniff/referrer-policy/cache-control`，没有 CSP 与 HSTS。三是 `watch/src/watch.mjs` 正确地复用了 `history/src/ledger.mjs` 的 `hashOfLine`（避免了它注释里警告的"两套哈希规则会漂移"），但又在文件顶部重新定义了一份私有 `sha256Hex`，而 `history` 里同名的 `sha256Hex` 并未导出——重复实现，属可合并的技术债。下一轮计划读 `packages/inventory/src/inventory.mjs`（该包无测试，需确认其解析边界）与 `packages/service/src/start.mjs`，之后产出最终报告。

<!-- round 8: resume, 128 s, cut=False -->
**本轮记录（round note）：** 本轮读了 `packages/inventory/src/inventory.mjs`（前 110/299 行）、`packages/service/src/start.mjs`（前 100/126 行）、`packages/policy/src/sarif.mjs` 全文、`packages/guard/src/discover.mjs`（前 80/240 行），把最后一块无测试的包补上了。三条新事实：一是 **runner 词表在 guard 内部有两套且不一致**——`packages/guard/src/checks/mcp-config.mjs` 的 `RUNNERS` 是 `["npx","uvx","bunx","pnpx","pipx","dlx"]`，而 `packages/guard/src/discover.mjs` 的 `JS_RUNNERS` 是 `["npx","bunx","pnpx","pnpm","yarn"]`（外加 `PY_RUNNERS` 与 `JUMP` 列表），两者对"什么算包管理器"的判断不同，会导致 `discover` 认得的 `pnpm`/`yarn` 在 `check` 里不被当作 unpinned runner。二是 `packages/policy/src/sarif.mjs` 的 `toSarif()` 对 `evidenceMissing` 和 `malformed` 同时产出 result 与 notification，但 `executionIncomplete` 只进 notification、不进 results，与它注释承诺的"所有让本次运行不完整的因素都会可见"不完全一致。三是 `packages/service/src/start.mjs` 里 `for (const name of Object.keys(securityHeaders())) res.setHeader(name, securityHeaders()[name])` 每个 header 都重新构造一次对象（`securityHeaders()` 每次 `return` 新字面量），属小性能浪费。至此我已覆盖 README、入口、以及 guard/policy/gateway/history/collect/service/verify/pack/watch/inventory/mcp 十一个包的源码与两处测试，材料足够；下一轮我将产出约 800 字的最终中文报告。

<!-- round 9: resume, 4 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 10: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 11: resume, 196 s, cut=False -->
# agentgate 仓库分析报告

## 一、项目要解决的问题

`@zhiliangtech/agentgate`（v0.6.0，AGPL-3.0，Node ≥20，**零第三方依赖**）针对的是 MCP 生态的**供应链可见性与策略执行**问题：一个 agent 到底在用哪些工具、这些工具有没有被审计过、公司在 CI 与运行时是否拒绝它。README 把全部设计收敛为一条规则——**`clean` 只在"每一项检查都真的跑完"时才允许输出，任何没测到的部分都是 `unmeasured`，含未测部分的产物只能是 `incomplete`，绝不可能是 `clean`**。这条规则来自一个真实事故（`guard/README.md` 记录：某扫描器崩溃后仍以 INFO 严重度静默通过，上游 issue 为 `agent-audit-kit#743`）。整个仓库可以看作把这条不变量在 CLI、CI、API、网关四条路径上反复兑现。

## 二、整体架构

单体 CLI（`bin/agentgate.mjs`，653 行）是唯一入口，通过 `parse(argv)` 分发到 12 个子命令，背后是 `packages/*` 的 12 个包，数据流是清晰的三段式：

**采集 → 证据索引 → 判定/执行**。`packages/collect` 从公共注册表与 GitHub 生成 `data/census.json` 与 `data/index.json`（`refresh` 子命令串起 census → guard-scan → build-index 三步，并把 `git rev-parse HEAD` 作为 scanner 标识写入，以便日后 diff 知道"当时跑的是哪套规则"）；`packages/policy` 与 `packages/guard` 消费这份索引做判定；`packages/history` 与 `packages/watch` 用哈希链记录每次快照，让"今天的索引贴昨天的日期"变得可检测。

## 三、核心模块职责

| 包 | 职责 | 关键实现 |
|---|---|---|
| `guard` | 静态扫描器本体，9 个 check（`checks/index.mjs`） | `engine.mjs:runScan()` 收集 `checksFailed`，`verdict = checksFailed.length>0 ? "incomplete" : ...`；`exitCodeFor(result, failOn)` 在 incomplete 时**刻意忽略 `--fail-on`** 恒返回 2 |
| `policy` | 策略语言 v1 与评估 | `policy.mjs:normalizePolicy()`、`evaluate.mjs:evaluate()` |
| `collect` | 采集 + 扫描执行凭证 | `execution.mjs:validateScanExecution()` 逐字段校验并拒绝"没要求任何扫描器却自称 complete" |
| `gateway` | stdio 运行时网关 | `proxy.mjs:createProxy()` + `decide.mjs:decideToolCall()` |
| `history` / `watch` | 哈希账本与逐次归档 | `ledger.mjs:hashOfLine()` 被 `watch.mjs` 复用 |
| `service` | 只读证据 API | `server.mjs`（含 SVG badge 的 `xml()` 转义）、`start.mjs`（限流 + `/metrics` 仅 loopback） |
| `inventory` / `pack` / `mcp` / `verify` / `release` / `backup` | 工具清单比对、证据包交付、MCP 只读服务、跨模型主张核验、发布 | — |

## 四、代码质量问题与风险

**1. 同一不变量被多处重复实现，已开始漂移。** `severityRank` 在 `guard/src/engine.mjs`（`ORDER`）与 `policy/src/policy.mjs`（`RANK`）各写一份；`exitCodeFor` 有两个签名不同的实现（guard 版收 `(result, failOn)`，policy 版只收 `(result)`）。更直接的矛盾是 `collect/src/coverage.mjs` 头部注释明写"CLI 与 MCP server 都从这里取数，因为同一份计数不该有两套实现"，而 `service/src/server.mjs` 的 `/v1/index/summary` 又内联重算了一遍 `execution` 计数，没调用 `computeCoverage()`。

**2. 默认值不一致。** `policy.mjs` 中 `normalizePolicy({})` 的 threshold 默认 `"high"`（测试第 15 行也如此断言），但同文件 `DEFAULT_POLICY_DOC` 给 `defaultPolicy()` 用的却是 `"medium"`——内置默认策略比空策略更宽松，README 未披露。

**3. 静态与运行时执行力不对称。** `evaluate()` 完全不消费 `policy.forbiddenTools`，只有 `gateway/src/decide.mjs` 用到它，因此 `check` 与 `proxy` 对"禁用工具"的语义不一致。

**4. 文档与实现的偏差。** `guard/src/checks/mcp-config.mjs` 新增规则 `AG-MCP-016`（malformed 字段）落在 README 声称的 `AG-MCP-001…015` 之外；`verify/src/check.mjs` 开篇断言"只有三种结论、不存在第四种"，但 `citationProblems()` 返回 `status:"pending"`，既不在三个常量内也不在 `resolveUrl()` 的返回集内；同函数名为 `defaultHead` 却发 `method:"GET"`。

**5. 词表分叉。** `guard/src/checks/mcp-config.mjs` 的 `RUNNERS` 是 `[npx,uvx,bunx,pnpx,pipx,dlx]`，而 `guard/src/discover.mjs` 的 `JS_RUNNERS` 是 `[npx,bunx,pnpx,pnpm,yarn]`——`discover` 认得的 `pnpm`/`yarn` 在 `check` 里不会被判为 unpinned runner。

**6. 具体缺陷。** `bin/agentgate.mjs` 末尾 `framework(args.flags).catch(...)` 对**同步函数**的返回值调用 `.catch()`（因 `framework()` 各分支都以 `process.exit()` 收尾才掩盖了异常），且 catch 文案 `"watch: "` 是复制残留；`gateway/src/proxy.mjs:createProxy` 只监听 `child.on("exit")`，缺 `child.on("error")`，且拒绝 JSON-RPC 批量时只回一条 `id:null`，批内各请求 id 永无应答；`history/src/ledger.mjs:readLedger` 对每行裸调 `JSON.parse` 无 try/catch，单行损坏即令 `verifyLedger`/`summarize` 整体抛错，`appendFileSync` 亦无文件锁。

**7. 测试覆盖不均。** `packages/inventory` 是**唯一没有 `test/` 目录**的包，且 `package.json` 的 `test` 脚本也未列入；`packages/backup` 存在但 README 的 `Layout` 段完全没提。

**总体判断：** 设计意图清晰、文档诚实（大量"我们做不到什么"的自述），代码风格统一（全 ESM、零依赖、纯函数优先），工程质量高于一般早期开源项目。主要风险不在风格而在**重复实现的不变量**——这个项目的全部价值系于"clean 必须有据"这一条规则，而该规则目前在 guard、policy、collect、service 四处各写一遍，已经出现可观测的口径分歧；建议把 `severityRank`/`exitCodeFor`/覆盖率统计收敛为单一模块并让其余包全部引用。

<!-- round 12: resume, 4 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 13: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 14: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 15: resume, 5 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 16: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 17: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 18: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 19: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 20: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 21: resume, 5 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 22: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 23: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 24: resume, 5 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 25: resume, 5 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 26: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 27: resume, 4 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 28: resume, 3 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 29: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 30: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 31: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 32: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 33: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 34: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 35: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 36: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 37: resume, 3 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 38: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 39: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 40: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 41: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 42: resume, 3 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 43: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 44: resume, 97 s, cut=False -->
**本轮记录（round note）：** 本轮枚举了仓库根目录的 `test/*.test.mjs`（30 个文件），据此**修正我上一份报告第 7 条的说法**：`packages/inventory` 确实没有包内 `test/` 目录，但它并非无测试——根级 `test/` 下有 `inventory.test.mjs`、`inventory-report.test.mjs`、`inventory-page.test.mjs`、`inventory-workflow.test.mjs` 四个文件覆盖它，且 `package.json` 的 `test` 脚本第一项正是 `test/*.test.mjs`。因此该项目的测试结构是"根级 CLI/文档/治理级测试 + 各包单元测试"两层，`inventory` 只是把测试放在了根级，不构成覆盖缺口；报告中真正剩下的覆盖问题只剩"同一不变量在 guard/policy/collect/service 四处重复实现"这一条。

LONGRUN_STOP: 分析报告已于第 8 轮交付完毕，本轮补做了根级测试清单核查并修正了其中一处关于 inventory 测试覆盖的结论；剩余工作均为重复阅读，无新增价值。

<!-- round 45: resume, 5 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 46: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 47: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 48: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 49: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 50: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 51: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 52: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 53: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 54: closing, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 55: polish, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]