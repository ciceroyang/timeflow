

<!-- round 1: first, 231 s, cut=False, new conversation=False, refused=False -->
本轮进展说明：

已通过 `package.json`、`README.md`（全 414 行）、`bin/agentgate.mjs` 以及 `packages/*` 全部 43 个 `src/*.mjs` 清单，并对 `guard/src/engine.mjs`、`policy/src/evaluate.mjs`、`service/src/server.mjs`、`gateway/src/decide.mjs` 四个核心文件做了源码级抽查，确认这是 `@zhiliangtech/agentgate` v0.6.0——一个零依赖 Node ESM monorepo，围绕 "clean 只在所有检查都真正执行时才允许输出" 这一核心不变量，把 MCP 工具生态的采集(collect)、扫描(guard)、策略(policy)、运行时网关(gateway)、历史(history)、只读服务(service)、验证(verify) 七个域拆成独立包，由单一 CLI 入口分发。

目前观察到的质量线索：`engine.mjs` 中 `exitCodeFor` 重复实现了 `evaluate.mjs` 已有的判定语义（两处阈值/verdict 逻辑需人工同步，属重复逻辑风险）；`service/src/server.mjs` 的 `loadIndex` 用 `mtimeMs + size` 做缓存失效，代码自己承认 Windows 上存在同尺寸同 tick 写入漏检的窗口；`guard` 与 `policy` 之间存在跨包深层相对导入（`../../collect/src/execution.mjs`），耦合方向不清晰。

下一轮我计划继续读 `collect/src/coverage.mjs`、`execution.mjs`、`guard/src/checks/index.mjs` 与 `mcp/src/tools.mjs`，确认"九项检查"的实际实现与覆盖率统计口径，然后产出最终的 800 字中文报告。

<!-- round 2: resume, 175 s, cut=False, new conversation=False, refused=False -->
本轮进展说明：

顺着调用链核对了 4 个新文件（`guard/src/checks/index.mjs`、`collect/src/coverage.mjs`、`collect/src/execution.mjs`、`guard/src/checks/mcp-config.mjs`）以及 `guard/test/invariant.mjs`、`guard/src/fs-scan.mjs`，确认 README 宣称的"九项检查"与 `ALL_CHECKS` 数组完全对应（mcp-config / install-hooks / content-injection / transport / tool-description / supply-chain / agent-settings / a2a / source-injection），且 `computeCoverage` 与 `evaluate` 确实共用 `execution.mjs:componentComplete` 这唯一判定口径，README 里"两套实现会漂移"的说法在代码中站得住。

新发现的两个具体质量问题：一是记录形状不一致——`execution.mjs:canBeClean` 直接读 `record.scanner_execution`，而 `policy/evaluate.mjs` 和 `collect/coverage.mjs` 都通过 `record.scanExecution.scanner_execution`（camelCase 外层包装）取值，同一份记录两种取法说明存在两套数据形状，`canBeClean` 对后者实际永远返回 false；二是 `fs-scan.mjs:walk` 存在静默截断——`maxFiles` 默认 2000 上限和 `readdirSync` 失败都直接 `return` 而不进 `unparsed`/coverage，这与项目自己"绝不静默跳过未读内容"的核心主张相矛盾。

另外 `guard/src/checks/mcp-config.mjs` 的 `PINNED = /@\d/` 只认 `@数字`，`pkg@v1.2.3` 这类带 v 前缀的固定版本会被误报为未固定（AG-MCP-010 假阳性）。下一轮我打算读 `policy/src/policy.mjs` 与 `service/src/server.mjs` 剩余部分，确认 `matchesServer` 的通配符语义与路由实现，再收敛成最终报告。

<!-- round 3: resume, 233 s, cut=False, new conversation=False, refused=False -->
本轮进展说明：

读了 6 个此前未读文件（`policy/src/policy.mjs`、`service/src/server.mjs` 121-217 行、`gateway/src/proxy.mjs`、`history/src/ledger.mjs`、`verify/src/claims.mjs`、`service/src/limits.mjs`、`guard/src/api.mjs`），并 grep 核对了 `canBeClean` 的全部 8 处调用点。

**纠正上轮结论**：`canBeClean` 并非永远返回 false —— `collect/scripts/build-index.mjs:59` 传入的是 `executionFromBlocks` 产出的 scan-execution 文档本身，而 `policy/evaluate.mjs` 是先取 `record.scanExecution` 再取 `.scanner_execution`，两处形状其实一致，我上轮的"两套数据形状"推断不成立，应当撤回。

本轮新增的两条具体缺陷：一是 `policy/src/policy.mjs` 的 `RANK` 与 `guard/src/engine.mjs` 的 `ORDER` 是两张完全相同的严重度表（`critical:4…info:0`）且各导出一个同名 `severityRank`，属应当收敛的重复实现；二是 `gateway/src/proxy.mjs` 在 JSON 解析失败时把原始行直接转发给子进程（`child.stdin.write(line)`），这是一条绕过策略的 fail-open 路径，且拒绝批量请求时回的是 `id: null` 的单个响应，不符合 JSON-RPC 批量语义。另外 `history/src/ledger.mjs:readLedger` 对 `JSON.parse(raw[i])` 没有 try/catch，单行损坏会让整个账本读取抛出。

`service/src/limits.mjs` 则印证了项目的诚实风格：注释直接承认"在 Caddy 之后所有请求都来自 127.0.0.1，按地址分桶等于全局单桶"。下一轮我打算核对 `packages/service/src/observability.mjs`、`start.mjs` 与 `.github/workflows/test.yml`，确认 CI 实际跑了哪些测试，然后收敛为最终报告。

<!-- round 4: fresh, 143 s, cut=False, new conversation=True, refused=False -->
本轮进展说明：

读了 4 个此前未读文件：`.github/workflows/test.yml`、`packages/service/src/observability.mjs`、`packages/service/src/start.mjs`、`packages/guard/src/discover.mjs`，把上轮遗留的"CI 实际跑了什么"这一项补齐。

CI 证据：`test.yml` 有 4 个 job（ubuntu 单测 + M1~M5 验收 + `scripts/bench.mjs 20000 100` 规模检查 + `check-zero-deps.mjs` + SBOM + `rehearse-deploy.mjs` + 自扫描 + `invariant.mjs`；windows-latest 同套但去掉 bench/docker；`docker` job 只做 `docker compose up --build` + `scripts/smoke.mjs`；`minimum-node` 在 node 20 上跑单测与打包验收）。workflow 里的注释自证了两处历史事故（步骤名含冒号导致 YAML 失效被当作静默成功、Windows 上 39 个用例因平台差异失败），说明项目对"静默失败"的警惕是一以贯之的。

本轮新增两条具体缺陷：一是 `packages/service/src/start.mjs` 里 `for (const name of Object.keys(securityHeaders())) res.setHeader(name, securityHeaders()[name])` 在循环条件与循环体里各调用一次 `securityHeaders()`，每个请求重复构造对象（应为一次取值后迭代）；二是 `packages/guard/src/discover.mjs` 的 `discover()` 用 `identityOf`（含 registry/package/version/transport/enabled，非包记录还拼上 name+host+source+projectPath）作为 `byName` 这个 Map 的键，导致同名但来源不同的服务器会在 `servers` 里产生多条同名条目，与变量名和 `renderText` 的"按名输出"预期不符；`renderText` 还因为存在无 package 的条目而整体切换成 JSON 输出，同一函数两种输出格式，属接口不稳定。

`observability.mjs` 与 `start.mjs` 整体质量较好（`routeTemplate` 用有限标签集防止高基数内存膨胀、`requestIdOf` 校验后再采用调用方 ID、`installShutdown` 有 grace 超时），未发现新的功能性缺陷。下一轮我计划读 `packages/policy/src/sarif.mjs` 与 `packages/watch/src/watch.mjs`，或开始收敛为最终 800 字中文报告。

<!-- round 5: resume, 192 s, cut=False, new conversation=False, refused=False -->
本轮进展说明：

读了 4 个此前未读文件：`packages/policy/src/sarif.mjs`、`packages/watch/src/watch.mjs`、`packages/verify/src/sbom.mjs`、`packages/inventory/src/inventory.mjs`（前 295 行）。

新增的具体缺陷，按文件：

- `policy/src/sarif.mjs:toSarif` 生成的 `runs[0].tool.driver` 只有 `name` 和 `version`，没有 `rules` 数组，因此所有 `results[].ruleId`（含自造的 `POLICY-UNMEASURED` / `POLICY-MALFORMED-INPUT` / `AG-INTERNAL-CHECK-FAIL`）在 GitHub code scanning 里都无法回链到规则定义；同一批 `evidenceMissing`/`malformed`/`checksFailed` 条目被同时写进 `results` 和 `toolExecutionNotifications`，属重复上报。另外该函数对 `result.findings` 是直接 `for...of`（缺失即抛 TypeError），而对 `result.coverage.*` 却全部用 `&&` 保护，同一函数两种防御强度不一致。
- `watch/src/watch.mjs:readWatch` 对 `JSON.parse(raw[i])` 没有 try/catch，与上轮在 `history/src/ledger.mjs:readLedger` 指出的缺陷是同一类（一行损坏即整档读取抛出），说明这个模式在两个包中重复出现；`watch.mjs` 又一次用深层相对路径跨包导入（`import { hashOfLine } from "../../history/src/ledger.mjs"`），与 `guard` 反向导入 `collect/src/execution.mjs` 是同一模式，说明 packages 之间没有内部 API 边界。
- `inventory/src/inventory.mjs:fromName` 用 `name.lastIndexOf("@")` 且要求 `at > 0`，导致不带版本的 scoped 名称（如 `@scope/pkg`）解析结果为 `package: null`，而 `discover.mjs` 的 `packageOf` 是允许无版本包名的（`NPM_NAME` 分支）；两个采集入口对"什么算包名"的口径不一致。
- 另有 `verify/src/sbom.mjs:buildSbom` 对 `opts.files` 里的元素直接 `hashOf(file.text)`，缺 `text` 时 `createHash.update(undefined)` 会抛，且不校验 `file.path` 存在。

下一轮我打算读完 `inventory.mjs` 剩余 4 行与 `policy/src/framework.mjs`、`guard/src/report.mjs`，随后收敛为最终 800 字中文报告。

<!-- round 6: resume, 132 s, cut=False, new conversation=False, refused=False -->
本轮进展说明：

读了 4 个此前未读文件：`packages/guard/src/report.mjs`、`packages/mcp/src/protocol.mjs`、`packages/policy/src/framework.mjs`、以及 `packages/inventory/src/inventory.mjs` 的尾部（289-299 行，补全上轮被截断的 `summary` 计算）。

最重要的新发现是**又一处重复实现**：`guard/src/report.mjs:toSarif` 与 `policy/src/sarif.mjs:toSarif` 是两个各写一份的 SARIF 生成器，且产出不一致 —— guard 版 `tool.driver.name` 写成 `"agent-guard"`、只有 `results`；policy 版写 `"agentgate"`、额外产出 `invocations[].toolExecutionNotifications` 与 `POLICY-UNMEASURED`/`POLICY-MALFORMED-INPUT` 两个合成 ruleId。两者都缺 `driver.rules`（上轮已指出），所以同一产品对外暴露两种工具名、两种严格程度的 SARIF；这是继 `policy.mjs:RANK` 与 `engine.mjs:ORDER` 之后第二处同类问题。

`mcp/src/protocol.mjs` 质量问题：`createLineReader` 只实现 `push(chunk)`，没有 `end()`/flush，因此以 EOF 结尾且缺少换行符的最后一条消息永远不会被投递；且 `chunk.toString()` 逐块拼接字符串，`Buffer.byteLength(buffer)` 每次 push 都全量重算，长消息下是 O(n²)。`handleMessage` 对 JSON-RPC 批量的处理（`errorResponse(null, INVALID_REQUEST, ...)`）与 `gateway/src/proxy.mjs` 的批量拒绝路径一致，可确认上轮对 proxy 的批评仅限于"回 `id: null`"而非语义矛盾。

`policy/src/framework.mjs` 是纯数据表（AI-CAIQ 76 条 + EU AI Act 8 条映射），其 `EVIDENCE_CLASS_IDS` 注释声明与 `packages/pack/src/classes.mjs` 的类表由测试比对。下一轮我打算读 `packages/pack/src/classes.mjs` 与 `packages/mcp/src/server.mjs`，核对这个跨包契约是否真的被测试覆盖，并开始收敛最终报告。

<!-- round 7: fresh, 393 s, cut=False, new conversation=True, refused=False -->
**Round note (round 7):**

本轮读了 `packages/pack/src/classes.mjs`、`packages/pack/src/pack.mjs`、`packages/verify/src/check.mjs`、`packages/policy/src/audit.mjs`、`packages/mcp/src/server.mjs`，并 grep 核对了 `FORBIDDEN_WORDS` 的全部引用点。

**验证并确认了上轮的契约说法**：`policy/src/framework.mjs:28` 的 `EVIDENCE_CLASS_IDS`（9 个 id）与 `pack/src/classes.mjs:13` 的 `EVIDENCE_CLASSES` id 集合逐项一致，且 `packages/pack/test/pack.test.mjs:72-74` 确实通过 `classContractProblems()` 加 `assert.equal(EVIDENCE_CLASS_IDS.length, 9)` 强制校验，README/framework.mjs 注释里的"由测试比对"是真的。

本轮新增缺陷：(a) `pack/src/pack.mjs:renderPackHtml` 里 `stateLabel(entry.state) === entry.state ? entry.label || entry.state : entry.label || entry.state` 是一个两分支完全相同的死三元表达式；(b) `buildPack` 为 `owner === "we"` 且 `declared.length === 0` 准备的 `state = "unmeasured"` 分支实际不可达——`assertPackIntegrity` 对同一条件直接抛错，代码写出的状态永远无法交付；(c) `FORBIDDEN_WORDS` 只在 `test/pack-cli.test.mjs:85` 与 `pack.test.mjs:150` 被检查，`buildPack`/`writePack` 运行时不校验，"不许印出的词"仅由测试而非代码保证；(d) `policy/src/audit.mjs:aggregateAudit` 内部自相矛盾——`counts` 把未识别 verdict 归一化为 `incomplete`，而 `incomplete:` 数组用 `e.verdict === "incomplete"` 原始比较，导致这类条目被计入却不出现在明细里；(e) `verify/src/check.mjs` 开头声明"三种结果、没有第四种"，`citationProblems` 却返回 `status: "pending"`，属导出词表之外的第四个值，且 `defaultHead` 实际发的是 `method: "GET"` 而非 HEAD。

另确认 `guard/src/known-configs.mjs` 的 `PROJECT_SOURCES` 与其文档主张（"One catalogue, because two lists drift"）自相矛盾——注释自认"Mirrors CONFIG_PATHS in checks/mcp-config.mjs on purpose"，这是继 `RANK`/`ORDER`、两份 `toSarif` 之后第三处同类重复。测试规模已确认为 86 个文件（`packages/*/test` 53 个 + 根 `test/` 33 个）。下一轮继续读 `inventory/src/report.mjs`、`web.mjs`、`collect/src/repository-records.mjs` 等剩余 6 个未读 src 文件，随后收敛最终报告。

<!-- round 8: closing, 213 s, cut=False, new conversation=False, refused=False -->
# agentgate 代码分析报告

**版本**：`@zhiliangtech/agentgate` v0.6.0 ｜ 零依赖 Node ESM monorepo ｜ `packages/*` 下 43 个 `src/*.mjs`、86 个测试文件（`packages/*/test` 53 个 + 根 `test/` 33 个）

## 一、这个项目解决什么问题

它面向 MCP 工具生态的"供应链与配置可信性"问题：一个团队装了哪些 MCP server、版本是否固定、配置是否被注入、上游包是否可追溯，通常只有口头答案。agentgate 的立场是把这些问题变成**可执行判定**，并围绕一条核心不变量组织全部代码——**只有当所有该跑的检查都真正跑完，才允许输出 `clean`；任何"没测到"都不得算作通过**。项目反复强调"不合规结论、只出证据"，`packages/pack/src/pack.mjs` 甚至用 `FORBIDDEN_WORDS` 禁止自己印出"合规通过/保证合规"这类词。

## 二、整体架构

单一 CLI 入口 `bin/agentgate.mjs` 按子命令分发到各包，包之间靠深路径相对导入（`../../x/src/y.mjs`）而非内部 API 边界。数据流大致是：

**collect（采集/索引）→ guard（扫描）→ policy（判定/报告）→ pack（交付）**，旁路有 **gateway（运行时网关）**、**history/watch（账本与变更）**、**inventory（清单）**、**service（只读 HTTP 服务）**、**verify（SBOM/声明核验）**、**mcp（stdio 工具服务）**、**release/backup**。

CI（`.github/workflows/test.yml`）有 4 个 job：ubuntu 单测 + M1~M5 验收 + `bench.mjs 20000 100` 规模检查 + `check-zero-deps.mjs` + SBOM + `rehearse-deploy.mjs` + 自扫描 + `invariant.mjs`；windows-latest 同套（去 bench/docker）；docker job 做 `compose up --build` + `smoke.mjs`；`minimum-node` 在 node 20 上跑。workflow 注释自证过两次历史事故（步骤名含冒号导致 YAML 失效被当静默成功、Windows 上 39 个用例平台差异），可见对"静默失败"的警惕是一以贯之的。

## 三、核心模块职责

- **collect**：`build-index.mjs` 建索引，`coverage.mjs` 算覆盖率，`execution.mjs:componentComplete` 是"扫描是否跑全"的**唯一判定口径**，`guard` 与 `policy` 都复用它。
- **guard**：`checks/index.mjs:ALL_CHECKS` 恰好九项（mcp-config / install-hooks / content-injection / transport / tool-description / supply-chain / agent-settings / a2a / source-injection），与 README 声明一致；`engine.mjs` 汇聚 verdict，`report.mjs` 出 SARIF，`discover.mjs` + `known-configs.mjs` 负责发现各客户端配置。
- **policy**：`evaluate.mjs` 判定、`policy.mjs` 严重度表、`sarif.mjs` 输出、`framework.mjs` 是 AI-CAIQ 76 条 + EU AI Act 8 条的纯映射表。
- **gateway**：`decide.mjs` 事前决策、`proxy.mjs` 子进程代理。
- **service**：`server.mjs`/`start.mjs` 只读 HTTP，`observability.mjs`（`routeTemplate` 限标签防高基数）、`limits.mjs`（自认在 Caddy 之后按 IP 分桶等于全局单桶）、`healthcheck/alert/cache`。
- **pack**：`classes.mjs` 定义 9 个证据类，`pack.mjs` 产出 `pack.json/html/answers.md + manifest.txt + manifest.sha256` 五件套，`assertPackIntegrity` 校验所有引用闭合。
- **verify / history / watch / inventory / mcp / release / backup**：SBOM 与声明核验、JSONL 账本与 diff、文件监听、清单与页面、stdio JSON-RPC、发布与备份。

## 四、代码质量问题与潜在风险

**1. 重复实现（最系统性的一类）**
- `guard/src/engine.mjs:exitCodeFor` 重复实现了 `policy/src/evaluate.mjs` 已有的 verdict/阈值语义；
- `policy/src/policy.mjs:RANK` 与 `engine.mjs:ORDER` 是两张完全相同的严重度表（`critical:4…info:0`），且各导出同名 `severityRank`；
- 存在**两份 SARIF 生成器**：`guard/src/report.mjs:toSarif`（`tool.driver.name = "agent-guard"`，仅 `results`）与 `policy/src/sarif.mjs:toSarif`（`"agentgate"`，额外产 `invocations[].toolExecutionNotifications` 与 `POLICY-UNMEASURED`/`POLICY-MALFORMED-INPUT` 合成 ruleId）。同一产品对外暴露两种工具名、两种严格度；且两者都缺 `driver.rules`，导致所有 `ruleId`（含自造的 `AG-INTERNAL-CHECK-FAIL`）在 GitHub code scanning 里无法回链规则定义；
- `guard/src/known-configs.mjs` 顶部写"One catalogue, because two lists drift"，注释却自认"Mirrors CONFIG_PATHS in checks/mcp-config.mjs on purpose"——把重复当作设计保留。

**2. 违反自身"绝不静默跳过"主张**
- `guard/src/fs-scan.mjs:walk`：`maxFiles` 默认 2000 上限与 `readdirSync` 失败都直接 `return`，不写入 `unparsed`/coverage；
- `gateway/src/proxy.mjs`：JSON 解析失败时把原始行直接 `child.stdin.write(line)` 转发，是一条**绕过策略的 fail-open 路径**；拒绝批量请求时只回 `id: null` 单条响应，不符合 JSON-RPC 批量语义（`mcp/src/protocol.mjs` 同样如此）；
- `mcp/src/protocol.mjs:createLineReader` 只有 `push()` 没有 `end()`/flush，以 EOF 结尾且缺换行的最后一条消息永不投递；`Buffer.byteLength(buffer)` 每次 push 全量重算，长消息 O(n²)。

**3. 派生字段自相矛盾 / 死代码**
- `policy/src/audit.mjs:aggregateAudit`：`counts` 把未识别 verdict 归一化为 `incomplete`，但 `incomplete: []` 用 `e.verdict === "incomplete"` 原始比较，这类条目**计入却不列明细**；
- `pack/src/pack.mjs:buildPack`：为 `owner==="we" && declared.length===0` 准备的 `state="unmeasured"` 分支不可达——`assertPackIntegrity` 对同一条件直接抛错；`renderPackHtml` 里 `stateLabel(entry.state) === entry.state ? entry.label || entry.state : entry.label || entry.state` 是两分支完全相同的死三元；
- `FORBIDDEN_WORDS` 仅在 `test/pack-cli.test.mjs:85`、`pack.test.mjs:150` 被检查，运行时不校验——"不许印出的词"只由测试而非代码保证；
- `verify/src/check.mjs` 开篇声明"三种结果、没有第四种"，`citationProblems` 却返回 `status:"pending"`（导出词表外的第四值），且名为 `fetchHead` 的 `defaultHead` 实际发 `method:"GET"`。

**4. 一致性与健壮性**
- `history/src/ledger.mjs:readLedger` 与 `watch/src/watch.mjs:readWatch` 都对 `JSON.parse(raw[i])` 无 try/catch，**单行损坏即整档读取抛出**；
- `inventory/src/inventory.mjs:fromName` 要求 `name.lastIndexOf(" @") > 0`，无版本 scoped 名解析成 `package: null`，而 `discover.mjs:packageOf` 允许无版本包名——两个采集入口对"什么算包名"口径不一致；
- `guard/src/checks/mcp-config.mjs` 的 `PINNED = / @\d/` 只认 ` @数字`，`pkg@v1.2.3` 会被 AG-MCP-010 误报为未固定；
- `service/src/start.mjs` 在循环条件与循环体各调一次 `securityHeaders()`，每请求重复构造对象；
- `service/src/server.mjs:loadIndex` 以 `mtimeMs + size` 做缓存失效，代码自认 Windows 存在同尺寸同 tick 写入漏检窗口；
- `verify/src/sbom.mjs:buildSbom` 直接 `hashOf(file.text)`，缺 `text` 时 `createHash.update(undefined)` 抛 TypeError，且不校验 `file.path`；
- `guard/src/discover.mjs` 用 `identityOf` 作 `byName` 的 Map 键，同名不同来源会产生多条同名条目，且 `renderText` 因存在无 package 条目而整体切换为 JSON 输出——同一函数两种输出格式，接口不稳定。

**总体评价**：架构分层清晰、判定口径收敛（`componentComplete` 单一实现、`EVIDENCE_CLASS_IDS` 与 `EVIDENCE_CLASSES` 由 `pack.test.mjs:72-74` 强制比对）、fail-closed 取向明确，工程质量整体较高；主要风险集中在**多处本应收敛却各写一份的判定/输出实现**（SARIF 两份、严重度表两份、verdict 判定两份），以及**若干与项目自身"不静默跳过"主张相冲突的 fail-open / 静默截断路径**（proxy 转发、fs-scan 截断、JSONL 无容错）。这些是最值得优先修的两类。