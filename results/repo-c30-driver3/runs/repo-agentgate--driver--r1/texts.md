

<!-- round 1: first, 228 s, cut=False, new conversation=False, refused=False -->
本轮进展说明（暂不出具完整报告）：

- 已完成的探查：读取了 `package.json`、`README.md`（前 120 行）、`bin/agentgate.mjs`（1–420/653 行）、`packages/guard/src/engine.mjs`、`packages/guard/src/checks/index.mjs`、`packages/policy/src/evaluate.mjs`、`packages/gateway/src/decide.mjs`，并 glob 出 `packages/` 下 123 个 `.mjs` 与根目录树，另做了一次全仓 TODO/FIXME 扫描（结果：仅 46 处命中，且多为数据文件正则串与文档记录，代码里几乎没有 TODO 债）。
- 关键发现：这是一个 **零依赖（zero-deps）的 MCP/Agent 工具供应链"控制平面"**，核心不变量是 `clean` 只在全部检查真正跑完时才允许输出，否则降级为 `incomplete`（`engine.mjs` 的 `runScan`/`exitCodeFor` 与 `policy/src/evaluate.mjs` 双重实现该不变量，exit code 0/1/2 语义明确）。架构为 1 个 CLI 入口 `bin/agentgate.mjs` 分发到 11 个 workspace 子包（collect / guard / policy / verify / service / inventory / history / gateway / watch / pack / release / mcp）。
- 已注意到的可疑点（待下一轮验证）：`runCheck` 里 `recordsFor` 与 `evaluate` 存在职责重叠、`server.mjs` 中 `inventory` 局部变量遮蔽外层同名概念、`xml()` 转义未覆盖单引号、`watch` 输出中英文混杂（`console.error("归档：…")` vs 英文错误串）的一致性问题，以及 `evaluate.mjs` 中 `executionIncomplete` 可能对同一记录重复 push 两次（state 非 complete 与 requiredScanners 缺失各一次）。
- 下一步：确认 `collect`（census/build-index/provenance）与 `verify`（claims/sbom/crosscheck）的实现细节，以及 `.github` CI 与 Docker/deploy 链路，然后再产出约 800 字的中文分析报告。

<!-- round 2: resume, 239 s, cut=False, new conversation=False, refused=False -->
本轮（round 2）核对结果与修正：

- **新增阅读**：`packages/collect/src/execution.mjs`、`packages/collect/scripts/build-index.mjs`、`packages/verify/src/check.mjs`、`packages/verify/src/claims.mjs`、`packages/service/src/start.mjs`、`packages/guard/src/fs-scan.mjs`、`packages/policy/src/policy.mjs`、`packages/history/src/ledger.mjs`、`.github/`（5 个文件：test/publish/pages/action-verify workflow + dependabot）。
- **纠正上一轮的说法**：`server.mjs` 的 `xml()` 未转义单引号其实**不是缺陷**（转义了 `& < > "`，而值只落在文本节点与被引号包裹的 `aria-label` 里，单引号安全）；真正值得写进报告的是 `start.mjs:60` 的 `for (const name of Object.keys(securityHeaders())) res.setHeader(name, securityHeaders()[name])` —— 在循环里反复调用工厂函数（N+1 次分配），以及 `history/ledger.mjs:46` 的 `readLedger` 对 `JSON.parse(raw[i])` 无 try/catch：一行损坏会让 `agentgate history` 抛栈退出，而不是按项目自己的规则报成 `FAIL`/`incomplete`。
- **已确认的具体质量问题（可写进报告）**：严重度分级表在 5 处重复定义（`guard/src/engine.mjs:10` `ORDER`、`policy/src/policy.mjs:12` `RANK`、`collect/scripts/build-index.mjs:18` `RANK`、`collect/scripts/scan-repos.mjs:103` `rank`、`collect/mcp-audit.mjs:628` `severityRank`），`asJson()` 也在 `policy.mjs:15` 与 `build-index.mjs:64` 各写一份；`policy/src/evaluate.mjs` 对同一条记录可能把 `executionIncomplete` **push 两次**（state 非 complete 与 requiredScanners 缺失各一次），会让统计数虚高。
- **架构结论补强**：`collect/src/execution.mjs` 明确采用 `agentgate.scan-execution/v1`，字段命名刻意对齐 `modelcontextprotocol/registry#1404`；`build-index.mjs:aggregateVerdict()` 把 `clean` 卡在完成度上、而 `findings` 不卡（注释记录了曾因错误 gate 把 871 条 finding 误发布为 incomplete 的事故）——这正是 README 那句"clean 只在全部检查跑完时才允许"的工程化落点。
- 下一步：还剩 `guard/src/discover.mjs`、`mcp/src/*`、`pack/src/*`、`docs/` 与测试清单未读；下一轮补齐后即可产出约 800 字中文报告。

<!-- round 3: fresh, 163 s, cut=False, new conversation=True, refused=False -->
本轮（round 3）阅读与发现：

**新增阅读**：`packages/guard/src/discover.mjs`、`packages/mcp/src/server.mjs`、`packages/pack/src/pack.mjs`（1–160/385）、`packages/guard/test/invariant.mjs`。

**新发现（可写入报告）**：
- `guard/src/discover.mjs` 的 `runnerOf()` 用 `String(command).split(/[\\/]/).pop()` 取 runner 名，再与 `JS_RUNNERS = ["npx","bunx","pnpx","pnpm","yarn"]` 精确比对。Windows 上配置里写的通常是 `npx.cmd`/`pnpm.cmd`，`runnerOf` 返回 `"npx.cmd"` 不在白名单内 → `packageOf()` 直接返回 `null`，条目被降级成 `identityStatus: "unresolved"`。这是纯字符串比对带来的跨平台漏检，且不会报错（静默降级）。
- `pack/src/pack.mjs` 通过相对路径 `import { fileDigest } from "../../history/src/ledger.mjs"` 跨包取工具函数，绕开了 workspace 包名解析，属于包边界泄漏（一处 `fileDigest` 的两份职责：ledger 与 pack 共用）。
- `pack.mjs` 里 `pack.index.records = (report.index && report.index.total) || items.length`：当 `total === 0` 时会被 `||` 吞掉并回填 `items.length`，把"注册表里确实 0 条"与"没有 index"两种状态合并。
- `pack.mjs` 的 `FORBIDDEN_WORDS`（禁止打印"已满足/合规通过/认证通过…"）与 `LIMITS` 是硬编码中文字符串常量，而 `mcp/server.mjs`、`watch` 的错误串是英文——文案语言在包间不统一（`pack` 全中文、`guard/engine` 全英文）。
- `mcp/src/server.mjs`：`answer()` 对任何解析出的消息都回 `errorResponse`，包括 JSON-RPC notification（无 `id` 的通知按协议不应回响应），会把通知也变成一条 `id: null` 的错误帧。
- `guard/test/invariant.mjs` 是纯脚本式断言（`console.error` + `process.exit(1)`），与同目录 `engine.test.mjs` 等 `node:test` 风格不一致，说明核心不变量的测试是后补的、形态未统一。

**本轮说明（round 3）**：补齐了 `guard/src/discover.mjs`、`mcp/src/server.mjs`、`pack/src/pack.mjs` 与 `guard/test/invariant.mjs` 四个此前未读文件。确认了 pack 层"引用完整性失败即抛错"（`assertPackIntegrity`）与 mcp 层"stdout 只走协议、日志一律 stderr"的设计约束；新增两处具体缺陷候选：`runnerOf()` 在 Windows 下因不识别 `npx.cmd` 导致静默漏检，以及 `pack.mjs` 用相对路径跨包 import `fileDigest`。下一轮计划核对 `.github/workflows/test.yml` 与 `packages/mcp/src/protocol.mjs`，确认通知/响应处理与测试实际入口，然后产出约 800 字中文报告。

<!-- round 4: resume, 172 s, cut=False, new conversation=False, refused=False -->
本轮（round 4）核对结果：

**新增阅读**：`.github/workflows/test.yml`（全文）、`packages/mcp/src/protocol.mjs`（全文）、`packages/gateway/src/proxy.mjs`（全文）；并 glob 确认 `packages/` 实际为 12 个包（多出的 `backup` 此前漏记，`framework` 不存在）。

**CI 面貌比之前判断的更完整**：`test.yml` 有 4 个 job（test / windows / docker / minimum-node），且注释本身记录了两次历史事故——"step 名里的冒号曾让整份 YAML 失效、GitHub 没建 job、失败看起来像静默成功"，以及"39 个用例在 Windows 上失败且报错与代码无关"，现已加平台门控。另有 `scripts/check-zero-deps.mjs`、`scripts/bench.mjs 20000 100`（p50 > 10ms 即失败）、`packages/guard/scripts/regression.mjs`、`scripts/invariant.mjs` 式的 `node -e "import('./packages/guard/test/invariant.mjs')"` 门控。这说明 CI 覆盖面很广，但也意味着 `npm test` 与 `node scripts/*.mjs` 是硬契约。

**proxy.mjs 新发现的 4 个具体缺陷（可写入报告）**：
1. **协议正确性**：`handleClientLine` 处理 JSON-RPC batch 时，只写出**一个** `id: null` 的错误响应来代表整批，而 JSON-RPC 2.0 要求 batch 的响应是"每个 request id 一条"。客户端无法把这条 `id: null` 对应回任何请求 id。
2. **统计虚高**：同一分支里 `stats.refused += calls.length`，把整批所有 `tools/call` 全记成 refused，而实际只有部分被拒；`stats.allowed`/`refused` 因此不可信。
3. **无字节上限**：`mcp/src/protocol.mjs` 有 `MAX_LINE_BYTES = 8 * 1024 * 1024` 且超限时明确丢弃并回错，而 `proxy.mjs` 的 `clientBuffer`/`serverBuffer` 只按 `\n` 切分、没有任何长度上限——一个永不输出换行的子进程会让内存无限增长。两个 MCP 面（server 侧 / proxy 侧）在同一个防护上标准不一致。
4. **审计日志 fail-open**：`log()` 用 `try { appendFileSync(...) } catch (error) { /* never break the pipe for a log */ }` 吞掉一切写入失败。文件系统的错误被静默丢弃，而注释声称"the log is what an audit reads"——日志缺失时没有任何降级信号。
5. **`child.on("exit")` 有、`child.on("error")` 无**：`spawn` 失败（命令不存在）时 Node 抛 uncaught error，`createProxy` 没有兜底。

**跨模块不一致（新增证据）**：`mcp/src/protocol.mjs` 明确拒绝 batch（"batches are not part of this protocol version; send one message per line"），`gateway/src/proxy.mjs` 却支持并向后转发 batch——同一仓库对 JSON-RPC batch 的两种相反策略。

**本轮说明（round 4）**：读完 `test.yml`、`mcp/src/protocol.mjs`、`gateway/src/proxy.mjs`，并确认 `packages/` 实为 12 个子包（此前漏记 `backup`）。新增 5 条可落名的缺陷候选，其中 batch 只回一条 `id: null` 响应、`stats.refused += calls.length` 虚高、proxy 缺 `MAX_LINE_BYTES` 上限最值得写进报告。剩余未读：`inventory/src/report.mjs`、`backup/src/backup.mjs`、`service/src/observability.mjs`；下一轮补完后产出约 800 字中文报告。

<!-- round 5: resume, 164 s, cut=False, new conversation=False, refused=False -->
本轮（round 5）阅读与**对前几轮结论的修正**：

**新增阅读**：`packages/backup/src/backup.mjs`、`packages/service/src/observability.mjs`、`packages/gateway/test/proxy.test.mjs`、`packages/inventory/src/report.mjs`。

**修正 round 4 的一条判断**：`proxy.mjs` 的 batch 处理其实**是有测试锁定的**——`proxy.test.mjs` 里 `test("a forbidden call inside a batch never reaches the server")` 明确断言 `res.reached` 为空且 `error.message` 匹配 `/batch containing a forbidden call/`，注释还说明这是修复回归（"Looking only at .method meant a forbidden call inside one was forwarded and executed… Both were reproduced against a recording server before the fix"）。所以"整批只回一条 `id: null`"是**有意设计**而非疏漏；但测试只断言错误文本，**完全没有断言响应 id 与请求 id 的对应关系**，这条 JSON-RPC 偏差仍无测试保护。另外 `runProxy()` 只返回 `{out, log, reached}`，**从不返回 `stats`**，所以 `stats.refused += calls.length` 的虚高问题在测试里不可见——`stats` 整体是未覆盖的。

**新增具体缺陷**：
1. `backup/src/backup.mjs` 的 `walk()` 用 `readdirSync(withFileTypes)` 后只处理 `entry.isDirectory()` / `entry.isFile()`，**符号链接（`isSymbolicLink()`）被静默丢弃**——备份会漏掉 symlink 文件且不报错，与本项目"缺了就必须报告"的核心主张相冲突。
2. `backup.mjs` 的 `sha256OfFile()` 用 `createHash().update(readFileSync(path))` 整文件读入内存，大归档场景是内存放大点（其余地方如 `history/ledger.mjs` 同样用 `readFileSync`）。
3. `verifyRestored()` 的路径穿越校验写对了：`resolve(base, String(file.path))` 后判 `target !== base && target.indexOf(base + sep) !== 0`。
4. **两份 HTML 转义实现不一致**：`inventory/src/report.mjs` 的 `esc()` 转义了 `'` → `&#39;`，而 `service/src/server.mjs` 的 `xml()` 只转义 `& < > "`（round 2 已判定其安全性依赖"值只落在文本节点与双引号属性内"）。同一仓库内两个 HTML 生成器 + 两套不同转义强度，属重复实现。
5. **风格不一致（新证据）**：`inventory/src/report.mjs` 全文使用分号结尾，而 `pack.mjs` / `discover.mjs` / `protocol.mjs` / `observability.mjs` 一律无分号。
6. `observability.mjs` 的 `render(gauges, nowMs)` 内部对 gauge 值严格 `Number.isFinite` 过滤并额外导出 `agentgate_metrics_nonfinite_total` 来暴露缺口，但 `agentgate_uptime_seconds` 直接算 `(nowMs - startedAtMs) / 1000`，调用方漏传 `nowMs` 时会输出字面量 `NaN` —— 与该函数自己"绝不让 scraper 收到 NaN"的意图相矛盾。

**本轮说明（round 5）**：补读 backup / observability / inventory-report 三个源文件与 gateway 的 proxy 测试。最重要的修正是：proxy 的 batch 行为有回归测试锁定，因此我上一轮的"协议偏差"结论要降级为"有意设计但测试未覆盖响应 id 映射"，同时 `stats` 对象整体无测试覆盖。剩余未读：`service/src/{limits,defaults,healthcheck,alert}.mjs`、`inventory/src/{inventory,web}.mjs`、`pack/src/classes.mjs`、`verify/src/{sbom,deps}.mjs`、`release/src/release.mjs`、`collect/src/*`。

<!-- round 6: resume, 208 s, cut=False, new conversation=False, refused=False -->
本轮（round 6）阅读与发现：

**新增阅读**：`packages/pack/src/classes.mjs`、`packages/service/src/limits.mjs`、`packages/verify/src/sbom.mjs`；并 glob 确认 `packages/collect/src/` 仅含 4 个文件（`repository-records.mjs` / `execution.mjs` / `coverage.mjs` / `cache.mjs`），且 `packages/framework/` 确实不存在（此前 round 4 的修正成立）。

**强化 round 2/3 的"跨包相对路径 import"结论**：现在已有**两处**同类证据 —— `pack/src/pack.mjs` 用 `import { fileDigest } from "../../history/src/ledger.mjs"`，`pack/src/classes.mjs` 用 `import { EVIDENCE_CLASS_IDS } from "../../policy/src/framework.mjs"`。说明这不是孤例而是该仓库的既有惯例（用相对路径而非 workspace 包名做包间依赖）。
**另一处重复实现**：`sha256 → hex` 这个工具函数在 3 个文件各写一份 —— `history/src/ledger.mjs` 的 `fileDigest`、`backup/src/backup.mjs` 的 `sha256OfFile`、`verify/src/sbom.mjs` 的 `hashOf`，都是 `createHash("sha256").update(x).digest("hex")`，未提取共享 util。

**`service/src/limits.mjs` 的新缺陷**：
1. `evict(nowMs)` 先 `for (const [key, bucket] of buckets)` 全表扫描淘汰 idle 桶，若仍超 `maxKeys` 则 `Array.from(buckets.entries()).sort(...)` 全表排序。而 `allow()` 只在**新建 key 且 size > maxKeys** 时调用它 —— 意味着超过 10000 个 key 之后，**每个新 key 都触发一次 O(n log n) 全表排序**，限流器自身变成热点。
2. `securityHeaders()` 每次调用都新建对象。这正是 round 2 指出的 `start.mjs:60` `for (const name of Object.keys(securityHeaders())) res.setHeader(name, securityHeaders()[name])` 的根因：工厂函数无缓存 + 循环内重复调用，双重放大。
3. 安全头集合只有 `x-content-type-options` / `referrer-policy` / `cache-control` 三项，**没有 HSTS/CSP**；考虑到 `/inventory.html` 是自建 HTML 页面，缺 CSP 是可提及的加固缺口（注释解释为"no cookies or forms"，属有意取舍）。

**`verify/src/sbom.mjs` 的具体问题**：
- `metadata.tools[0]` 里 `vendor: "zhiliang"` 与 `name: "agentgate"` 是**硬编码**，而 `component.name` 走 `opts.name` —— 两处名称来源不一致：改 `--name` 后 component 与 tools 会不一致。
- `purlOf(name, version)` 对 `"@"` 这种退化输入会产出 `pkg:npm/%40/undefined@…`（`name.slice(1).split("/")` 得到 `["",""]`），无校验。
- `metadata.timestamp` 默认 `"1970-01-01T00:00:00.000Z"`（而非当前时间）——这是刻意的确定性设计，与 `buildSbom` 整体"可复现"取向一致，不是缺陷。

**本轮说明（round 6）**：读完 `pack/src/classes.mjs`、`service/src/limits.mjs`、`verify/src/sbom.mjs`，并确认 collect 包 src 仅 4 文件、无 framework 包。新增两条可写进报告的结论：跨包相对路径 import 是**惯例而非孤例**（pack 两处），以及 `sha256→hex` 在 3 个文件重复实现；另发现 `limits.mjs` 的 `evict()` 在超过 maxKeys 后每次插入触发 O(n log n) 全表排序。剩余未读仅 `collect/src/{repository-records,coverage,cache}.mjs`、`release/src/release.mjs`、`watch/src/watch.mjs`、`service/src/{defaults,healthcheck,alert}.mjs`。

<!-- round 7: fresh, 289 s, cut=False, new conversation=True, refused=False -->
本轮（round 7）阅读与发现：

**新增阅读**：`release/src/release.mjs`、`watch/src/watch.mjs`、`service/src/{defaults,healthcheck,alert}.mjs`、`collect/src/coverage.mjs`，并 glob 出全部 54 个测试文件（12 个包各 1–13 个）。至此 `packages/` 下主要源文件已全部覆盖，仅剩 `collect/src/{repository-records,cache}.mjs`。

**修正/强化既有结论**：
1. `sha256 → hex` 的实现数从 round 6 记的 3 处增至 **5 处**：`release/src/release.mjs` 的 `sha256()`、`watch/src/watch.mjs` 的 `sha256Hex()`，加上此前记的 `history/ledger.mjs:fileDigest`、`backup/backup.mjs:sha256OfFile`、`verify/sbom.mjs:hashOf`。
2. **跨包相对路径 import 是第 3 处**：`watch/src/watch.mjs` 用 `import { hashOfLine } from "../../history/src/ledger.mjs"`（前两处为 `pack→history`、`pack→policy`）。
3. **round 2 指出的 `readLedger` 无 try/catch 是同类惯例而非孤例**：`watch.mjs:readWatch` 同样对 `JSON.parse(raw[i])` 不做异常处理，一行损坏即让 `agentgate watch` 抛栈退出。

**新发现的具体缺陷**：
- `release/src/release.mjs:summarize()` 只统计 `check.level === "problem"` 与 `"warning"`；`level` 缺失或拼错的 check 既不报错也不计入，`ok` 仍为 `true` —— 这是发布门控里唯一的 fail-open 点。
- `collect/src/coverage.mjs:computeCoverage()` 把 `exec.state !== "complete"` 一律记为 `incomplete`，`"absent"` 与任何异常值（如误写 `"completed"`）被合并；与同文件 `states.absent` 自己区分"无块"的取向不一致。另外 `stats.problems.push(record.server + …)` 未用 `watch.keyOf()` 那类兜底，`server` 缺失时输出 `undefined: clean without a coverage block`。
- `service/src/healthcheck.mjs` 的注释自证了一个未收敛的数据契约：`checkHealth/checkDisk` 产出 `{id, detail}`，而 `verifyLedger` 返回字符串、`verifyWatch` 返回 `{line, problem, detail}`，`checkLedger` 为此写了 `typeof first === "string" ? first : ...` 的双形态兼容分支——同一"问题对象"在仓库内有三种形状。
- `service/src/alert.mjs:sendAlert()` 的凭据处理是对的（`mkdtempSync` + `mode 0o600` + 覆写后删除，避免 argv 经 `ps` 泄露），但 `netrcText()` 对 `config.user/pass` 不做任何转义，含空白的口令会破坏 netrc 解析。

**本轮说明（round 7）**：读完 release / watch / service 剩余三件 / collect-coverage 五个源文件并建立 54 个测试文件的清单。核心新增证据是 `sha256→hex` 已有 5 份实现、跨包相对路径 import 已有 3 处、`JSON.parse` 无保护出现在 2 处，另新增 `release.summarize()` 的 fail-open 与 `healthcheck` 三种"问题对象"形状两条可点名缺陷。下一轮可读 `collect/src/{repository-records,cache}.mjs` 补完最后两个文件，随后即可产出约 800 字中文报告。

<!-- round 8: resume, 76 s, cut=True, new conversation=False, refused=False -->
Reading the last two unread source files to close out coverage.

<!-- round 9: closing, 251 s, cut=False, new conversation=False, refused=False -->
# agentgate 代码分析报告

## 一、这个项目解决什么问题
agentgate 是一个**零依赖（zero-deps）的 MCP / Agent 工具供应链"控制平面"**。它针对的问题是：MCP server 生态（官方 registry 约 2000 条，GitHub 上自称 MCP server 的仓库数万）缺少可信、可复算的元数据与审计聚合，企业接入某个 server 时无从判断其来源、许可、维护状态与审计结论。项目的核心主张是"结论必须可复算"，并把它固化成一条硬不变量：**`clean` 只有在全部检查真正跑完后才允许输出，否则一律降级为 `incomplete`；"没检查"不等于"通过"**（`guard/src/engine.mjs:runScan/exitCodeFor` 与 `policy/src/evaluate.mjs` 双重实现，exit code 0/1/2 语义明确）。

## 二、整体架构
单一 CLI 入口 `bin/agentgate.mjs`（653 行）按子命令分发到 **12 个 npm workspace 子包**。绝大多数子包被刻意写成"纯函数进、数据出"，I/O 集中在少数入口文件，以便在不碰真实机器的情况下测掉失败分支。CI 覆盖面较广：`.github/workflows/test.yml` 含 test / windows / docker / minimum-node 四个 job，并串了 `scripts/check-zero-deps.mjs`、`scripts/bench.mjs 20000 100`（p50 > 10ms 即失败）与 `guard/scripts/regression.mjs`；workflow 注释本身记录过两次历史事故（step 名里的冒号导致整份 YAML 失效、39 个用例在 Windows 上失败）。

## 三、核心模块各自负责什么
- **collect**：census / build-index / execution / coverage / cache / repository-records，产出 `agentgate.scan-execution/v1`（字段刻意对齐 `modelcontextprotocol/registry#1404`）；`build-index.mjs:aggregateVerdict()` 只把 `clean` 卡在完成度上、`findings` 不卡（注释记录了曾因错误 gate 把 871 条 finding 误发布为 incomplete 的事故）。
- **guard**：扫描引擎（engine / checks/index / discover / fs-scan / api / a2a）。
- **policy**：evaluate / framework / sarif / html-report，把记录转成 verdict 与报告。
- **verify**：check / claims / sbom / deps / crosscheck，含 CycloneDX SBOM 生成。
- **service**：start（HTTP）、limits（限流 + 安全头）、observability（Prometheus 指标）、healthcheck（外部视角巡检）、alert（经 curl 发信，口令写入 0600 netrc 而不进 argv）。
- **history**：`hashOfLine` 哈希链账本与 diff。
- **gateway**：decide（白名单判定）+ proxy（代理子进程 MCP 管道并写审计日志）。
- **mcp**：protocol（JSON-RPC 帧、`MAX_LINE_BYTES = 8MB`）+ server（stdout 只走协议、日志一律 stderr）。
- **pack / release**：打包与发布前门控（`REQUIRED_FILES` / `FORBIDDEN_PATTERNS` / `manifestProblems`）。
- **watch / backup**：采集快照（内容寻址 + 只追加）与归档校验（含路径穿越校验）。

## 四、代码质量问题与潜在风险
1. **同一规则多处重复、未收敛**：严重度分级表在 5 处各写一份（`guard/engine.mjs:10 ORDER`、`policy/policy.mjs:12 RANK`、`collect/scripts/build-index.mjs:18`、`collect/scripts/scan-repos.mjs:103`、`collect/mcp-audit.mjs:628`）；`asJson()` 两份；`sha256→hex` 共 5 份（`history/ledger.mjs:fileDigest`、`backup/backup.mjs:sha256OfFile`、`verify/sbom.mjs:hashOf`、`release/release.mjs:sha256`、`watch/watch.mjs:sha256Hex`）。
2. **跨包依赖走相对路径而非 workspace 包名**（`pack→history`、`pack→policy`、`watch→history`），包边界形同虚设。
3. **统计虚高**：`policy/evaluate.mjs` 对同一条记录可能把 `executionIncomplete` push 两次（state 非 complete 与 requiredScanners 缺失各一次）；`gateway/proxy.mjs` 的 `stats.refused += calls.length` 把整批全记为 refused，而 `runProxy()` 从不返回 `stats`，整个 `stats` 对象无测试锁定。
4. **健壮性缺口**：`history/ledger.mjs:46` 与 `watch/readWatch` 的 `JSON.parse` 均无 try/catch，一行损坏即抛栈退出，而不是按项目自身规则报成 FAIL；`proxy.mjs` 的 client/server buffer 无字节上限（与 `mcp/protocol.mjs` 的 8MB 上限标准不一致）、`log()` 用 `try{}catch{}` 吞掉一切写失败（审计日志 fail-open）、`child` 只监听 `"exit"` 缺 `"error"`；`release/summarize()` 只认 `level === "problem" | "warning"`，其他 level 被静默忽略而 `ok` 仍为 `true` —— 发布门控上唯一的 fail-open。
5. **跨平台静默漏检**：`guard/discover.mjs:runnerOf()` 用 `String(command).split(/[\\/]/).pop()` 与 `["npx","bunx","pnpx","pnpm","yarn"]` 精确比对，Windows 配置里写的 `npx.cmd` 不匹配 → 条目静默降级为 `identityStatus:"unresolved"`，不报错。
6. **性能与一致性**：`service/limits.mjs:evict()` 在超过 maxKeys 后每次插入触发一次 O(n log n) 全表排序，限流器自身成热点；`securityHeaders()` 无缓存且 `start.mjs:60` 在循环内重复调用（N+1 次分配）；`sbom.mjs` 的 `metadata.tools` 硬编码 `vendor:"zhiliang"/name:"agentgate"`，与可配的 `component.name` 来源不一致，`purlOf(" @")` 会产出 `pkg:npm/%40/undefined`。
7. **契约与风格不统一**：同一"问题对象"存在三种形状（healthcheck 的 `{id,detail}`、watch 的 `{line,problem,detail}`、`verifyLedger` 返回的字符串），`checkLedger` 为此写了双形态兼容分支；文案中英混用（`pack`/`healthcheck` 全中文、`guard`/`mcp` 全英文）；分号风格不一（`inventory/report.mjs` 有分号，多数文件无）；`guard/test/invariant.mjs` 是 `console.error + process.exit(1)` 脚本式断言，与同目录 `node:test` 风格不一致。

**总体判断**：设计取向（零依赖、纯函数、结论可复算、CI 多重门控）明显高于一般个人项目水准，注释大量记录"为什么"与历史事故，可信度高。主要风险不在业务逻辑，而在**同一规则的多份重复实现与若干 fail-open 点**：一旦某份副本漂移（尤其 sha256 与严重度分级），核心不变量会在部分路径上被静默破坏。建议优先把 `sha256→hex`、严重度表、`asJson` 提取为单一 util，并为 `proxy.stats`、JSONL 解析补上测试。