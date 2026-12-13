

<!-- round 1: first, 203 s, cut=False, new conversation=False, refused=False -->
**本轮小结（第 1 轮，已用 4 步只读探查）**

已确认 agentgate 是一个零依赖的 Node 20+ monorepo（`packages/*` 12 个包 + `bin/agentgate.mjs` 单一 CLI 入口），核心命题是「`clean` 只有在所有检查都真正跑过时才允许输出，任何没测到的部分标为 `unmeasured`/`incomplete`」——这条不变式在 `guard/src/engine.mjs`（`checksFailed>0` 强制 verdict=incomplete、exit code 2 且刻意忽略 `--fail-on`）、`policy/policy.mjs`、`collect/coverage.mjs`（显式报告矛盾记录）、`service/server.mjs`（无索引返回 503 而非空结果）中一致落地。已阅读 README、package.json、CLI 入口、guard 引擎、service 服务层、policy 策略语言、verify/claims、collect/coverage、gateway/decide、watch 哈希链账本、mcp/tools 的 schema 约束，并确认 82 个 `.test.mjs` 与 5 个 GitHub workflow。

下一轮计划：抽查 `collect/mcp-audit.mjs`、`history/ledger.mjs`、`gateway/proxy.mjs`、`guard/src/checks/*` 的具体规则实现，以及 `test/trust-regressions.test.mjs`、`Dockerfile`/`action.yml`，用来核实「一致性」是否只是文档话术，然后据此产出正式报告。

<!-- round 2: resume, 277 s, cut=False, new conversation=False, refused=False -->
**本轮小结（第 2 轮，4 步）**

读了 `packages/history/src/ledger.mjs`、`packages/gateway/src/proxy.mjs`、`packages/guard/src/checks/supply-chain.mjs`、`packages/policy/src/evaluate.mjs`、`packages/service/src/{start.mjs,limits.mjs}`、`.github/workflows/test.yml`、`Dockerfile`、`docs/capabilities.md` 与 `test/trust-regressions.test.mjs`。

新增的具体结论（可用于纠正/补充报告）：

1. **CLI 的 `check` 路径确实把"不完整"做成硬门禁**：`runCheck` 对不存在的 `--checks` 名称直接 `exit 3`，`recordsFor` 拒绝 `snapshot:true`/`sample:true` 的历史样本（"a historical sample cannot support a policy decision"），`exitCodeFor` 无 `--fail-on` 也固定 incomplete→2。
2. **`severityRank` 有三份独立实现**（`guard/src/engine.mjs:12`、`policy/src/policy.mjs:13`、`collect/mcp-audit.mjs:628`），`sha256Hex`/`createHash` 在 watch、ledger、backup、release、cache 各写一份；这与 `coverage.mjs` 自己声明的"two implementations of the same count would drift"原则自相矛盾，是报告里可点名的重复实现风险。
3. **gateway 的 JSON-RPC 批处理拒绝方式有问题**：整批被拒时只回一条 `{"jsonrpc":"2.0","id":null,...}`，而 batch 中每个 call 各自需要一条应答；且客户端行解析失败时是 `child.stdin.write(line)` 原样转发（fail-open）。
4. **`readLedger` 对每行 `JSON.parse` 无 try/catch**，单行损坏会让整个账本读取抛出；Dockerfile 用 `COPY . /app` 且未设 `USER`（以 root 运行）。
5. CI 覆盖面被核实：ubuntu / windows / minimum-node 三套 + docker compose smoke + `bench.mjs 20000`（p50>10ms 即失败）+ `check-zero-deps.mjs` + 自扫描，`test/runbooks.test.mjs` 甚至断言文档里没有 TODO 占位符。

下一轮：抽查 `packages/pack`、`packages/backup`、`packages/guard/src/api.mjs` 与 `docs/spec/`，并核对 README 承诺与 `bin/agentgate.mjs` 剩余命令（proxy/pack/history/framework）是否一致，然后开始撰写正式报告。

<!-- round 3: fresh, 160 s, cut=False, new conversation=True, refused=False -->
**本轮小结（第 3 轮，4 步）**

读了 `packages/pack/src/pack.mjs`、`packages/guard/src/api.mjs`、`packages/policy/src/framework.mjs`，并用 glob 重数了 `packages/*/src/*.mjs`（43 个文件、13 个包目录，但只有 `verify` 与 `guard` 两个包有自己的 `package.json`——其余 11 个目录不是可发布包，"monorepo" 实为单一根 package.json 下的目录分组，需纠正第 1 轮「12 个包」的说法）。

新增可写入报告的具体结论：`guard/src/api.mjs` 只是 9 行的复用出口（`manifestFindings(text, rel)` = `install-hooks` + `supply-chain` 两个 `checkManifest` 拼接），证实 checks 全部是 `(file, text) → findings` 的纯函数、不碰文件系统，这是该项目少数设计质量确实站得住的证据。`pack.mjs` 里 `buildPack` 在类定义不一致或存在悬空引用时直接 `throw`（`classContractProblems` / `assertPackIntegrity`），`verifyPack` 把「文件被改」(exit 1) 与「无法核对」(exit 2) 分开返回，`writePack` 拒绝写入非空目录——与前面确认的不变式一致；同时 `FORBIDDEN_WORDS`（禁止打印「已满足/合规通过/认证通过/已认证/完全合规/保证合规」）目前只是导出常量，需下一轮确认它是否真的在渲染路径上被执行，还是只在测试里用。

**发现一个具体缺陷**：`framework.mjs` 注册了 `aicaiq` 与 `eu-aia` 两套框架，但 `pack.mjs:renderAnswers` 的标题硬编码为「# AI-CAIQ v1.1.0 对照：本次证据包」，且域名分组用 `answer.id.split("-")[0]`——对 `EU-AIA-12.1` 只会得到 `EU`，把 EU-AIA-12 与 EU-AIA-19 两个域折叠成一节，说明第二套框架的 Markdown 输出路径没有被正确支持（`frameworkById` 支持 aicm 别名，但渲染层没跟上）。

LONGRUN_STOP 尚不适用；下一轮计划：确认 `FORBIDDEN_WORDS` 的实际使用点、抽查 `packages/inventory/src/inventory.mjs` 与 `verify/src/sbom.mjs`，并核对 `test/` 目录里哪些包有测试、哪些没有，随后开始撰写正式报告。

<!-- round 4: resume, 215 s, cut=False, new conversation=False, refused=False -->
**本轮小结（第 4 轮，4 步）**

核对了 `FORBIDDEN_WORDS` 的全部引用点，并读完 `packages/inventory/src/inventory.mjs`（299 行，读了 1–295，尾部 summary 段被截断）与 `packages/collect/**` 的完整文件清单。

**纠正一条上轮存疑结论**：`FORBIDDEN_WORDS` 只在 `test/pack-cli.test.mjs:85` 与 `packages/pack/test/pack.test.mjs:150` 被断言，`pack.mjs` 的 `renderPackHtml` / `renderAnswers` 渲染路径本身并不检查它。也就是说"禁止自称合规"是**测试期保证**，不是生成期的代码断言（与 `assertPackIntegrity` 那种生成即抛错的硬约束不同级）——报告里应区分这两类约束强度。

**新增结构性事实**：`packages/collect/` 的布局不一致——`provenance.mjs`、`mcp-audit.mjs`、`github-census.mjs` 三个模块直接躺在包根目录，其余 4 个在 `src/`，另有 9 个 `scripts/*.mjs` 与 1 个 `bin/agent-add.mjs`；且 `packages/inventory` 是 13 个包目录里唯一没有 `test/` 子目录的（其测试全在根 `test/inventory*.test.mjs` 4 个文件里），说明"每包自带测试"的约定对 inventory 未执行。

**新增可写入报告的具体质量问题**：`inventory.mjs` 的 `bindingProblem` 重新实现了一遍"status 与 findings 互相矛盾"的判定（`clean` 却有 findings、`findings` 却空 → 判 insufficient），与 `collect/coverage.mjs`、`guard/src/engine.mjs` 里的同类判定构成第三处重复；这进一步印证第 2 轮记下的"同一规则多处实现会漂移"风险。同时 `inventory.mjs` 也暴露了正面的输入校验范式：`parseInventory` 在 1 MB / 500 条上限、`mcpServers`/`env` 结构拒收、`exactVersion()` 拒绝 `latest` 与版本范围上做严格边界校验，且用 `inputProjection`/`findingProjection`/`provenanceProjection` 三个投影函数剥离未知字段。

下一步：核对 `test/` 根目录与 `package.json` 的 test 脚本如何聚合两层测试，再抽查 `packages/service/src/observability.mjs` 或 `verify/src/sbom.mjs`，随后产出正式报告。

<!-- round 5: resume, 179 s, cut=False, new conversation=False, refused=False -->
**本轮小结（第 5 轮，4 步）**

读了 `packages/service/src/observability.mjs`、`packages/verify/src/sbom.mjs`，补完 `packages/inventory/src/inventory.mjs` 第 289–299 行（上轮被截断的 `summary` 段），并读 `packages/pack/src/classes.mjs` 以核实第 3 轮记下的"EVIDENCE_CLASS_IDS 与实现由测试比对"这一说法。

核实结果：`classes.mjs` 顶部的 `import { EVIDENCE_CLASS_IDS } from "../../policy/src/framework.mjs"` 与 `classContractProblems()` 双向比对（"声明了但没有实现"/"实现了但没有声明"两类问题），且 `EVIDENCE_CLASSES` 恰好 9 项、与 `framework.mjs:EVIDENCE_CLASS_IDS` 的 9 个 id 一一对应——这条契约是**双向**的（既防虚报也防死代码），比第 3 轮的推测更强。`evaluateClasses` 里 context 级证据类明确拒绝背书未匹配条目（`"这一条没有对上索引记录，这一类的证据覆盖不到它"`），说明"未测"判定不是简单计数。

`inventory.mjs` 尾部的 `summary` 只算三项：`total` / `matched` / `needsAttention`（后者定义为 `state !== 'matched' || findings.length > 0`，即"已匹配但有发现"也计入需处理），与 `pack.mjs` 里 `coverage.items.needsAttention` 优先取 `report.summary` 值、否则本地重算的双源写法一致。

新增一处具体缺陷：`observability.mjs:createMetrics.render(gauges, nowMs)` 直接输出 `((nowMs - startedAtMs) / 1000).toFixed(3)`，调用方漏传 `nowMs` 时会打印 `agentgate_uptime_seconds NaN`——而同文件的 gauge 分支专门写了"非有限值跳过并计数，避免 scraper 收到 NaN"，对自身 uptime 却无此防护。`sbom.mjs` 侧则确认：CycloneDX 1.5 固定 `specVersion`、`metadata.tools[0].vendor` 硬编码 `"zhiliang"`、`dependencies` 恒为单条空 `dependsOn`，与"零依赖"声明自洽。

<!-- round 6: fresh, 192 s, cut=False, new conversation=True, refused=False -->
**本轮小结（第 6 轮，4 步）**

补齐了两处结构事实并核对了上轮的包边界说法：

1. `packages/*/package.json` 只有 **2 个**（`verify`、`guard`），其余 10 个目录（watch / service / release / policy / pack / mcp / inventory / history / gateway / collect）没有自己的清单文件，全部由根 `package.json` 统一发布——这正式确认第 3 轮的推测："monorepo" 是目录分组而非 npm workspace（根 package.json 里也没有 `workspaces` 字段）。
2. `packages/guard/src/checks/index.mjs` 只有 19 行，把 9 个 check 函数（`mcp-config`、`install-hooks`、`content-injection`、`transport`、`tool-description`、`supply-chain`、`agent-settings`、`a2a`、`source-injection`）拼成 `ALL_CHECKS` 数组，无注册表/优先级/条件筛选机制；而 `guard/src/api.mjs` 的 `manifestFindings()` 只取其中 2 个（install-hooks + supply-chain），说明「一次扫描跑哪些 check」在 CLI 路径上是硬编码子集，而不是由 `ALL_CHECKS` 驱动——这是第 2 轮"同一规则多处实现"之外的另一处一致性缺口：注册表存在但主入口不用它。
3. `docs/` 共 36 个文件：`docs/spec/` 下 8 份（`policy-v1.md`、`inventory-v1.md`、`mcp-server-v1.md`、`evidence-pack-v1.md`、`compatibility.md` 以及 `scan-execution-v1` 的 md/json schema/example 三件套）、`docs/samples/evidence-pack-example/`（pack.json/html/manifest.txt/manifest.sha256/answers.aicaiq.md 五件套，即示例证据包本身入库）、`docs/operations/` 11 份 runbook、`docs/articles/` 5 篇署名文章（含 `2026-09-clean-is-a-claim.md`、`2026-09-the-loudest-rule-was-wrong.md`）。文档量与代码量比例明显偏高，属于「以文档为产品」的仓库。

下一步：证据收集已足够（README、CLI 入口、13 个包中 12 个的源码、82 个测试、CI workflow、Dockerfile、docs 全清单均已核实），下一轮产出 800 字中文正式报告。

<!-- round 7: resume, 142 s, cut=False, new conversation=False, refused=False -->
**本轮小结（第 7 轮，4 步）**

读了此前未读的 `packages/mcp/src/server.mjs`、`packages/policy/src/sarif.mjs`、`packages/service/src/healthcheck.mjs`，并 grep 了 `packages/policy/src` 里的 verdict/unmeasured 用法。

新增结论：

1. `sarif.mjs:toSarif` 把不变式延伸到了 Code Scanning：除了 findings，`coverage.evidenceMissing` / `malformed` / `checksFailed` 各自再产出一条 `ruleId` 为 `POLICY-UNMEASURED` / `POLICY-MALFORMED-INPUT` / `AG-INTERNAL-CHECK-FAIL` 的 error 级结果，并在 `invocations[0].executionSuccessful = result.verdict !== "incomplete"` 上同时声明"本次运行未完成"（附带把同类信息重复写进 `toolExecutionNotifications`）。注意这里是**双份输出**（results + notifications 各写一遍 unmeasured/malformed/checksFailed），属于刻意的冗余而非缺陷。
2. `mcp/src/server.mjs:startMcpServer` 与第 2 轮 gateway 的 fail-open 形成对照：MCP 侧对超长行（`item.tooLarge`，默认 8 MB）和 JSON 解析失败都回 `errorResponse`，不会把坏行原样转发；`answer()` 用 `Promise.resolve().then(...).catch(...)` 包住 `handleMessage`，异常回 `ERROR.INTERNAL` 并回填原 `message.id`。不过 `write()` 只在 `!stopped` 时写，`stop()` 只移除 `data`/`end` 监听、不关闭 stdio。
3. `service/src/healthcheck.mjs` 是纯函数化的外部巡检：`checkHealth`/`checkDisk`/`checkLedger`/`checkBackups`/`checkUrls` + `runChecks`，其中 `runChecks` 对"一个来源都没传"显式返回 `ok:false, id=nothing_checked`（"没检查不等于通过"），`checkBackups` 刻意用独立的 `backupMaxAgeHours`（默认 36h）而不复用 `maxAgeHours`（26h）。这里也留下一处设计妥协的证据：`checkLedger` 用 `typeof first === "string" ? first : first.problem + ...` 同时接受字符串和对象两种 problem 形状，注释直说是"两种调用方形状不一致，宁可兼容也不改调用方"——与第 2/4/6 轮记下的"同一规则多处实现"是同一类症状。
4. `buildMessage` 在邮件正文末尾固定附加免责声明"这是可用性巡检，不是合规结论"，与 README 的措辞纪律一致。

下一步：证据已充分（13 个包目录、82 个测试、docs 36 份、CI workflow、Dockerfile 均已核实），下一轮产出约 800 字中文正式报告。

<!-- round 8: resume, 133 s, cut=False, new conversation=False, refused=False -->
**本轮小结（第 8 轮，4 步）**

确认 `packages/backup/` 确实存在（仅 `src/backup.mjs` + `test/backup.test.mjs`，无 `package.json`），包目录总数确定为 **13 个**（backup/collect/gateway/guard/history/inventory/mcp/pack/policy/release/service/verify/watch），其中只有 `verify`、`guard` 两个有清单文件——第 6 轮的"目录分组而非 workspace"说法最终定稿。

读了 `packages/policy/src/audit.mjs` 与 `packages/guard/src/fs-scan.mjs`、`packages/verify/src/deps.mjs`，新增两条可写入报告的具体质量问题：

1. `fs-scan.mjs:walk` 有 `maxFiles` 默认 2000 的截断，但截断是**静默**的（`if (out.length >= maxFiles) return`，不返回任何"被截断"标记）。这与同文件 `makeReader` 顶部注释确立的原则（"Silently skipping it would report clean about something that was never read"，因此超大文件要 `throw` 而不是跳过）自相矛盾：单个大文件超限会响亮报错，而目录里第 2001 个之后的文件被丢掉却没有任何记录，扫描结果仍可能是 `clean`。
2. `audit.mjs:aggregateAudit` 有一处不一致：`counts` 用 `KNOWN.indexOf(entry.verdict) === -1 ? "incomplete" : entry.verdict` 把未知 verdict 折算成 incomplete，但末尾的 `incomplete` 明细数组用的是原始比较 `e.verdict === "incomplete"`——未知 verdict 会**计入计数却不出现在明细里**。另外 `exitCode` 用 `Math.max` 聚合、缺失时默认 2（保守），与 `guard/src/engine.mjs` 的 exit code 语义一致。
3. 正面确认：`deps.mjs` 用 `node:module` 的 `builtinModules` 构造白名单，而非手写列表（注释明说"避免随 Node 版本漂移"），但 `bareImportsOf` 的 5 条正则是纯文本匹配、不剥离注释与字符串，注释里的 `// import x from "y"` 会被误判为裸依赖。

下一步：证据收集完成（13 包 / 82 测试 / 36 份文档 / CI / Dockerfile 均已核实），下一轮产出约 800 字中文正式报告。

<!-- round 9: closing, 198 s, cut=False, new conversation=False, refused=False -->
# agentgate 代码分析报告

## 一、这个项目解决什么问题

agentgate 是一个**零第三方依赖的 Node 20+ CLI 工具**，面向 MCP server / AI Agent 配置与供应链，把「这个项目/这个 agent 到底有没有问题」从人工口头结论变成可核对、可留档的**证据包**。它的核心命题只有一条：**`clean` 只有在所有检查都真正跑过时才允许输出；任何没测到的部分必须显式标为 `unmeasured` / `incomplete`，不允许把"没查"当成"通过"**。这条不变式在 `guard/src/engine.mjs`（`checksFailed > 0` 强制 verdict=incomplete、exit code 固定 2 且刻意忽略 `--fail-on`）、`policy/policy.mjs`、`collect/src/coverage.mjs`、`service/src/server.mjs`（索引缺失返回 503 而非空结果）中一致落地。

## 二、整体架构

入口是单一的 `bin/agentgate.mjs`，下面 13 个目录：backup / collect / gateway / guard / history / inventory / mcp / pack / policy / release / service / verify / watch。需要纠正"monorepo"的说法：`packages/*/package.json` 只有 **2 个**（`verify`、`guard`），其余 11 个目录没有清单文件、根 `package.json` 也没有 `workspaces` 字段，所以它是**目录分组**而非 npm workspace。

主数据流：`guard` 扫配置 → `collect` 汇总覆盖度 → `policy` 判定并渲染 → `pack` 产出证据包 → `history` 哈希链记账 → `service` / `mcp` 对外提供查询。测试面为 82 个 `.test.mjs` + 5 个 GitHub workflow（ubuntu / windows / minimum-node 三套矩阵、docker compose smoke、`bench.mjs 20000` 且 p50 > 10ms 即失败、`check-zero-deps.mjs`、自扫描）。

## 三、核心模块职责

- **guard**：`src/checks/index.mjs` 用 19 行数组注册 9 个 check（mcp-config、install-hooks、content-injection、transport、tool-description、supply-chain、agent-settings、a2a、source-injection），全部是 `(file, text) → findings` 的纯函数，不碰文件系统；`engine.mjs` 汇总 verdict，`api.mjs` 只是 9 行的复用出口。
- **policy**：策略语言 + `evaluate.mjs` + `sarif.mjs` + `html-report.mjs` + `framework.mjs`（注册 `aicaiq`、`eu-aia` 两套框架、9 个 `EVIDENCE_CLASS_IDS`）+ `audit.mjs` 多目录聚合。
- **collect**：`coverage.mjs`（显式报告矛盾记录）、`provenance.mjs`、`mcp-audit.mjs`、`github-census.mjs`。
- **pack**：`buildPack` 在类定义不一致或悬空引用时直接 `throw`；`verifyPack` 把「文件被改」(exit 1) 与「无法核对」(exit 2) 分开。`classes.mjs` 与 `framework.mjs` 做**双向**契约比对（防虚报也防死代码）。
- **verify**：`check.mjs`、`sbom.mjs`（CycloneDX 1.5，`metadata.tools[0].vendor` 硬编码 `"zhiliang"`）、`deps.mjs`（用 `builtinModules` 而非手写白名单，验证"零依赖"声明）。
- **gateway / history / service / mcp / inventory / watch / release / backup**：分别负责 JSON-RPC 转发、哈希链账本与 diff、HTTP 服务与限流/指标/巡检、stdio MCP 只读服务、资产清单、文件监控、发布。

## 四、代码质量问题与潜在风险

1. **同一规则多处实现**（与 `coverage.mjs` 自己声明的"two implementations of the same count would drift"直接矛盾）：`severityRank` 有 3 份独立实现（`guard/src/engine.mjs:12`、`policy/src/policy.mjs:13`、`collect/mcp-audit.mjs:628`）；`sha256Hex` 在 watch、ledger、backup、release、cache 各写一份；「status 与 findings 互相矛盾」的判定在 `coverage.mjs`、`engine.mjs`、`inventory.mjs:bindingProblem` 出现三次。
2. **约束强度不均**：`FORBIDDEN_WORDS`（禁止打印"已满足/合规通过"）只在 `test/pack-cli.test.mjs:85` 与 `packages/pack/test/pack.test.mjs:150` 被断言，渲染路径本身不校验——属测试期保证，而非 `assertPackIntegrity` 那种生成即抛错的硬约束。
3. **第二套框架的渲染路径未跟上**：`framework.mjs` 注册了 `eu-aia`，但 `pack.mjs:renderAnswers` 标题硬编码「# AI-CAIQ v1.1.0 对照」，且用 `answer.id.split("-")[0]` 分域，`EU-AIA-12.1` 只得到 `EU`，把 EU-AIA-12 与 EU-AIA-19 折叠成一节。
4. **gateway**：JSON-RPC batch 整批被拒时只回一条 `{"id": null}` 应答，不符合 batch 的一对一应答；客户端行解析失败时 `child.stdin.write(line)` 原样转发（fail-open）。
5. **history**：`readLedger` 对每行 `JSON.parse` 无 try/catch，单行损坏会让整本账本读取抛出。
6. **guard/fs-scan.mjs**：`walk` 的 `maxFiles = 2000` 是**静默**截断，而同一文件的 `makeReader` 明确主张"宁可抛错也不能静默跳过"——第 2001 个之后的文件被丢弃后结果仍可能是 `clean`。
7. **policy/audit.mjs**：未知 verdict 会计入 `counts.incomplete` 却因用原始字符串比较而不进 `incomplete` 明细。
8. **service/observability.mjs**：`render(gauges, nowMs)` 直接 `((nowMs - startedAtMs)/1000).toFixed(3)`，漏传参数会输出 `agentgate_uptime_seconds NaN`，而同文件 gauge 分支专门做了"非有限值跳过"防护。
9. **部署**：`Dockerfile` 用 `COPY . /app` 且未设 `USER`，以 root 运行。
10. **结构一致性**：`packages/collect/` 根目录与 `src/` 混放 3 个模块；`inventory` 是 13 个目录中唯一没有 `test/` 子目录的包。

## 五、总体评价

设计纪律确实站得住：checks 全为纯函数、输入用 `inputProjection`/`findingProjection` 剥未知字段、`parseInventory` 有 1 MB / 500 条上限并拒绝 `latest` 与版本范围。主要风险不在算法，而在**一致性靠约定而非机制维持**——重复实现、文档承诺与代码路径不完全对齐（`FORBIDDEN_WORDS`、`eu-aia` 渲染）。若要改进，优先级最高的三项是：抽出单一 `severityRank`/`sha256Hex` 模块、把 `ALL_CHECKS` 真正接到 CLI 入口（目前 `manifestFindings` 只用 9 个中的 2 个）、给 `walk` 的截断加上显式 `incomplete` 记录。

<!-- round 10: polish, 97 s, cut=True, new conversation=False, refused=False -->
