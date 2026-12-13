

<!-- round 1: first, 274 s, cut=False, new conversation=False, refused=False -->
**本轮小结（Round 1）**

已通过 README、`package.json`、`bin/agentgate.mjs`(653 行)、`packages/*/src` 全量清单（43 个源文件、13 个子包）以及 `guard/src/engine.mjs`、`policy/src/evaluate.mjs`、`service/src/server.mjs` 三个核心文件的实读，确认项目定位为 **MCP/agent 工具供应链的"控制平面"**：核心不变量是 `clean` 只在所有检查真正跑完时才允许发出，任何崩溃/缺证据一律降级为 `incomplete`（退出码 2，且刻意不受 `--fail-on` 影响）。

架构上确认了分层：`collect`（清单+证据）→ `guard`（正则规则扫描，含 `source-injection.mjs` 等 checks 目录）→ `policy`（policy/evaluate/sarif/html-report/framework）→ `verify`（claims/sbom/deps 交叉核验）→ `service`（零依赖 HTTP 服务 + mtime 缓存）+ `gateway/history/watch/pack/mcp/backup/release` 外围包。

代码质量方面已初步取证：全仓 `packages/` 下**零 TODO/FIXME**（41 处命中全是变量名 `todo` 与 `atr-conditions.json` 正则里的 "hack"），`server.mjs` 里的注释明确记录了 Windows 15.6ms 时间戳精度导致的缓存失效边界，说明注释密度与真实缺陷追踪都较高；`engine.mjs` 与 `evaluate.mjs` 存在**两处平行实现的 severityRank/exitCodeFor 与 verdict 判定逻辑**，这是我目前看到的最主要结构性重复风险。

下一步（若继续）：确认 `collect/src/coverage.mjs`、`gateway/src/decide.mjs`、`verify/src/claims.mjs` 的实现细节与测试覆盖，再输出 800 字完整中文报告。

<!-- round 2: resume, 213 s, cut=False, new conversation=False, refused=False -->
**本轮小结（Round 2）**

沿调用链补读了 `gateway/src/decide.mjs`、`collect/src/coverage.mjs`、`verify/src/claims.mjs`、`policy/src/policy.mjs`，并核对了全部 82 个测试文件。

三条**纠正/新增结论**：

1. **纠正上轮说法**——`policy/src/evaluate.mjs` 并非无测试，它被 `packages/policy/test/policy.test.mjs`、`robustness.test.mjs` 和根目录 `test/trust-regressions.test.mjs` 三处覆盖；真正的结构性问题是 `severityRank` 被**重复实现两次**（`guard/src/engine.mjs` 的 `ORDER` 与 `policy/src/policy.mjs` 的 `RANK`），且 `exitCodeFor` 也存在两个签名不同的副本（engine 版接收 `failOn`，evaluate 版不接收）。
2. **阈值默认值不一致**：`normalizePolicy({})` 缺省返回 `threshold: "high"`，而 `DEFAULT_POLICY_DOC` 写的是 `"medium"` —— 一份不写 threshold 的策略文件与"完全没有策略文件"行为不同，属于易踩的静默差异。
3. **`matchesServer` 只支持单个 `*`**（`parts.length !== 2` 直接返回 false），因此 `*foo*` 这类双通配模式永远匹配不上；而 `gateway/src/decide.mjs` 里 `decideToolCall` 直接复用这个"server"匹配函数来匹配 tool 名，命名与语义被跨域复用。

另外确认 `collect/src/coverage.mjs` 的 `computeCoverage` 会把"`clean` 但自身 coverage 不完整"记录进 `problems`，并有 `verdictIncompleteButComplete` 计数器，说明该不变量在索引侧也被反向校验。`verify/src/claims.mjs` 的 `NUMBER` 正则为 `\b\d+` 无单位即命中，主张抽取偏宽松，属启发式而非真验证。

下一步：读 `service/src/start.mjs` + `limits.mjs` 与 `collect/src/execution.mjs`，确认 `componentComplete` 判定标准后收口成 800 字报告。

<!-- round 3: fresh, 267 s, cut=False, new conversation=True, refused=False -->
本轮小结（Round 3）

按上轮计划补读了 `collect/src/execution.mjs`、`service/src/limits.mjs`、`service/src/start.mjs`、`service/src/observability.mjs`、`service/src/healthcheck.mjs`、`service/src/alert.mjs`，并核对了 `packages/service/test/`、`packages/collect/test/` 的命中情况。

主要发现（新增，含对既有结论的补充）：

1. **`componentComplete` 判定标准已确认**：`status === "completed" && output_present && output_parseable && semantic_consistency === "ok"` 四条件全真；`canBeClean` 再叠加 `validateScanExecution(record).ok`，即"结论 clean"必须同时通过构造期与校验期两道一致。但 `buildScanExecution` 里 `digestOk = !digest || digest.matches !== false`——一个字段残缺的 digest 会被 `normalizeDigest` 归一化成 `null`，于是**损坏的摘要等同于"没有摘要"而不是"不完整"**，属于少数几处向"宽松"倾斜的边界。
2. `executionFromBlocks` 对所有 block 硬编码 `required: true` 且 `output_present: true`（即便 block 是 unmeasured 也声称输出存在），因此从 blocks 生成的记录无法表达"可选扫描器"。
3. `service/src/observability.mjs` 里的 `installShutdown` 已导出且支持注入 `exit` 以便测试，但 `start.mjs` 并未 import/调用它，且 `**/test/**` 全量 grep 对 `installShutdown` 零命中——**优雅停机路径既没接进 HTTP 启动路径，也没有测试**，是本轮找到的最明确的功能-接线缺口。
4. `start.mjs` 每请求调用 `securityHeaders()` 4 次（1 次取 keys + 3 次索引），且 `gaugeSnapshot` 每次抓取都 `JSON.parse` 整个 `/health` body；`alert.mjs` 的 `netrcText` 用空白分隔字段，密码含空格会破坏 curl netrc 解析（Windows 上 `mode: 0o600` 亦基本无效）。
5. `checkLedger` 需要同时接受"字符串"和"`{problem, detail}` 对象"两种 problem 形状，注释明说是为了迁就 `verifyLedger`——印证上轮"同一概念多处平行实现"的判断：problem 记录在仓库里存在两套 schema。

下一步：读 `packages/gateway/src` 余下文件与 `packages/watch`/`history`，确认 index 写入侧与 `verifyLedger` 的 problem 形状后，收口 800 字中文报告。

<!-- round 4: resume, 332 s, cut=False, new conversation=False, refused=False -->
本轮小结（Round 4）

补读了 `gateway/src/proxy.mjs`、`history/src/ledger.mjs`、`watch/src/watch.mjs`、`history/src/diff.mjs` 以及 `gateway/test/proxy.test.mjs`，把外围三包的实现与上轮的"重复实现"结论补齐。

新增结论：

1. **跨包相对导入**：`packages/watch/src/watch.mjs` 用 `import { hashOfLine } from "../../history/src/ledger.mjs"` 直接伸手进 `history` 的内部路径（而不是包名入口），同时又在文件里**重新定义了一份自己的 `sha256Hex`**——注释写着"Two ledgers with two hash rules would drift"，但哈希原语仍是两处各写一遍。
2. **problem 记录形状已有三种**，可确认为结构性不一致：`history/ledger.mjs:verifyLedger` 返回**字符串数组**、`service/healthcheck.mjs:checkHealth` 返回 `{id, detail}`、`watch/watch.mjs:verifyWatch` 返回 `{line, problem, detail}`；`checkLedger` 之所以要做类型分支兼容，正是这个差异的补丁。
3. **`readLedger` / `readWatch` 对单行 JSON 解析没有 try/catch**：`ledger.jsonl` 里任意一行坏掉会让 `summarize`、`verifyLedger`、`appendCapture` 全部抛异常（服务侧表现为 500），而不是把"某行损坏"作为可报告问题；且 `appendCapture` 每次追加都全量 `readLedger`，`backfill()` 在循环里调用它，整体是 O(n²)。
4. `ledger.countsOf` 只认 `clean/findings/incomplete` 三个 verdict，其他值会新增计数键；`verifyLedger` 的比较只遍历快照算出的 counts，**记录行上多出来的 counts 键永远不会被发现**。
5. `proxy.mjs` 拒绝整个 batch 时只回一条 `{"jsonrpc":"2.0","id":null,...}`，而 JSON-RPC 批处理要求每个 id 各有一条响应——batch 里合法的其它请求也拿不到回复；`proxy.test.mjs` 只断言错误文本，没断言响应形状。另外 `createProxy` 只注册了 `child.on("exit")`，**没有 `child.on("error")`**，命令不存在时会抛未捕获异常；`clientBuffer` 也没有长度上限，与 `service` 侧对 `content-length` 直接 413 的自律形成反差。
6. 测试质量正面证据：`proxy.test.mjs` 是 spawn `bin/agentgate.mjs` + `fixtures/fake-server.mjs` 的端到端测试，用 `AGENTGATE_RECORD` 证明"被拒绝的调用确实没到达 server"，且注释显式记录了历史回归（batch 曾绕过策略）。

下一步：还剩 `pack`/`mcp`/`backup`/`release` 四包与 `scripts/`；读完即可收口 800 字报告。

<!-- round 5: resume, 185 s, cut=False, new conversation=False, refused=False -->
本轮小结（Round 5）

读了 `mcp/src/protocol.mjs`、`backup/src/backup.mjs`、`pack/src/pack.mjs`（前 120/385 行）、`release/src/release.mjs`，并列出 `scripts/`（31 个脚本）与 `.github/workflows/`（test/publish/pages/action-verify 四条）。

新增结论：

1. **`packages/` 不是真正的 npm workspaces**：全仓 13 个子包里只有 `packages/verify/package.json` 和 `packages/guard/package.json` 两个存在，其余 11 个没有清单。这正好解释了上轮看到的跨包相对导入——`pack/src/pack.mjs` 用 `import { fileDigest } from "../../history/src/ledger.mjs"`、`watch/src/watch.mjs` 用 `import { hashOfLine } from "../../history/src/ledger.mjs"`：因为没有包名可解析，只能伸手进彼此源码路径。
2. **同一仓库里两套 batch 策略**：`mcp/src/protocol.mjs:handleMessage` 对数组直接回 `INVALID_REQUEST`（"batches are not part of this protocol version"），而 `gateway/src/proxy.mjs` 会拆批量并整批拒绝；两者对 JSON-RPC 批处理的态度不一致，且只有后者产生了上轮指出的 `id: null` 单响应写法。
3. `mcp/src/protocol.mjs:createLineReader` 有 `MAX_LINE_BYTES = 8 * 1024 * 1024` 且超限时产出 `{tooLarge:true}`（不无界增长）——与 `gateway/src/proxy.mjs` 里无上限的 `clientBuffer` 形成对照，说明同类防护只在部分模块落实。
4. `backup/src/backup.mjs:verifyRestored` 做了路径逃逸检查（`target.indexOf(base + sep) !== 0`），`pruneArchives` 显式保留最新一份；但 `sha256OfFile` 用 `readFileSync` 整文件读入（非流式），大文件备份时内存开销线性增长。
5. `release/src/release.mjs`：`manifestProblems` 交叉校验 `package.json`/`server.json`/`lhm.plugin.json` 三处版本一致，`FORBIDDEN_PATTERNS` 阻止 `.env`、`data/history/`、`node_modules/` 进包，`packedReceiptProblems` 注释明确写"Detect accidental replacement between acceptance and publish; this is not a signature"——即完整性靠 sha512 而非签名，属已知边界而非缺陷。
6. `scripts/` 下存在 `acceptance.mjs` 与 `acceptance-m2..m5.mjs` 四份里程碑验收脚本，以及 `check-zero-deps.mjs`（自动验证"零依赖"这一对外承诺）。

下一步：资料已足够，下一轮直接收口输出约 800 字的完整中文分析报告。

<!-- round 6: fresh, 303 s, cut=False, new conversation=True, refused=False -->
**本轮小结（Round 6）**

补读了此前只数到却没读过的 `packages/inventory/`（`inventory.mjs`，299 行，中英双语的 `matched/unmatched/ambiguous/version_missing/version_mismatch/insufficient` 状态机，含 `MAX_BYTES=1MB`/`MAX_ENTRIES=500` 上限与 `exactVersion` 对 `latest`、`1.x`、区间语的拒绝），以及 `collect/src/cache.mjs`、`guard/src/api.mjs`、`policy/src/sarif.mjs`、`mcp/src/tools.mjs` 四个此前未读文件。

三条新增/修正结论：

1. **severity 词表在仓库里有三套**：`inventory/src/inventory.mjs` 用 5 值 `['critical','high','medium','low','info']`（`bindingProblem` 据此拒绝未知等级）、`mcp/src/tools.mjs` 用 6 值（多出 `"unknown"` 并把它作为计数桶）、`policy/src/sarif.mjs` 的 `LEVEL` 又是 5 键映射且 `LEVEL[f.severity] || "warning"` 会把未知等级静默降为 warning。这把上轮"重复实现"的结论从 2 处扩展到 3 处，且第一次出现**语义分歧**（同一份记录在 inventory 侧被判 invalid，在 mcp 侧被计入 unknown）。
2. **同一查询的两种判定**：`mcp/src/tools.mjs:lookupServer` 用严格 `record.server !== server` 精确匹配，而 `gateway/src/decide.mjs:matchesServer` 支持单 `*` 通配——同一"按 server 名找记录"的动作在两个包里规则不同。
3. `cache.mjs:fingerprint` 直接 `sha256(JSON.stringify(value))`，**对对象键顺序敏感**，等价内容换键序即换 cacheKey；`codeFingerprint` 同样 `readFileSync` 全量读文件（与上轮 `backup.sha256OfFile` 同一非流式模式），且 `service/src/server.mjs` 另有一套 mtime 缓存，仓库内并存两套缓存实现。

另确认 `guard/src/api.mjs` 仅 7 行，注释写明存在目的是"让别的工具复用规则而不是各自重写"，与上面仍存在的三处重复形成对照。剩余未读：`verify/src/{sbom,deps,check}.mjs`、`policy/src/{html-report,framework,audit}.mjs`、`pack/src/classes.mjs`、`mcp/src/server.mjs`、`guard/src/{report,known-configs,fs-scan,discover,codex-toml}.mjs` 及 `checks/*`。

<!-- round 7: resume, 156 s, cut=False, new conversation=False, refused=False -->
**本轮小结（Round 7）**

读了此前未读的 `policy/src/audit.mjs`、`guard/src/fs-scan.mjs`、`mcp/src/server.mjs`、`verify/src/check.mjs`。

三条新增结论（含两处对既有结论的加强）：

1. **`aggregateAudit` 内部自相矛盾**（`policy/src/audit.mjs`）：`counts` 走归一化路径（`KNOWN.indexOf(entry.verdict) === -1` 时折算成 `incomplete`），但 `aggregate.incomplete` 数组用原始 `e.verdict === "incomplete"` 过滤，`renderAudit` 也直接打印原始 `entry.verdict`。结果一条 `verdict: "banana"` 的记录会让 `counts.incomplete` 加一、整体 verdict 变 `incomplete`，却不出现在 `incomplete` 明细里——即"计数口径"与"明细口径"不一致。
2. **`walk` 的静默截断违反本项目自己的不变量**（`guard/src/fs-scan.mjs`）：`maxFiles = 2000` 上限，`rec()` 在 `out.length >= maxFiles` 时直接 return，且不返回任何 `truncated` 标记，因此超过 2000 文件的仓库会基于部分文件得出 `clean`。同一文件里 `makeReader` 的注释明确写着"Silently skipping it would report clean about something that was never read"，而 `walk` 正是这么做的；对照 `inventory.mjs` 有 `MAX_ENTRIES = 500` 且显式导出 `index.truncated`，`walk` 是同类边界里唯一没上报的一处。
3. **`verify/src/check.mjs` 违反自己声明的"三态"**：文件头写 "Three outcomes, and no fourth"，但 `citationProblems` 对每个 URL 返回 `{status: "pending"}` —— 第四个状态值；且 `defaultHead` 名为 Head 实为 `fetch(url,{method:"GET"})`，从不读取或取消 response body，每个解析过的 URL 都会挂留一个未消费响应流。

另外确认 `mcp/src/server.mjs:startMcpServer` 与 `protocol.mjs` 的 8 MB 上限一致（`onData` 里的 `opts.maxBytes || 8*1024*1024` 与 `createLineReader` 的 `MAX_LINE_BYTES` 同源），错误路径经 `errorResponse` 落回 stdout、日志走 stderr，符合其"stdout 只走协议"的注释。

至此 43 个 `packages/**/src/*.mjs` 中已读 30 个；剩余未读为 `verify/src/{sbom,deps}.mjs`、`policy/src/{html-report,framework}.mjs`、`pack/src/classes.mjs`、`guard/src/{report,known-configs,discover,codex-toml}.mjs` 与 `guard/src/checks/*`。