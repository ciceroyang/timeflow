

<!-- round 1: first, 187 s, cut=False, new conversation=False, refused=False -->
本轮进展说明（非最终报告）：

- **已读内容**：`README.md`（前 160 行）、根 `package.json`、`bin/agentgate.mjs`（前 120 行）、`packages/guard/src/engine.mjs`、`packages/policy/src/evaluate.mjs`、`packages/verify/src/check.mjs`，以及 `packages/**` 的完整文件清单（163 个文件）。
- **项目定位**：agentgate 是一个面向「Agent/MCP 工具链」的控制面（inventory + evidence + policy + verification 四段式），核心不变量是 `clean` 只有在所有检查都真正跑过时才允许输出；任何崩溃/缺证据都会降级为 `incomplete`（退出码 2），而非 `clean`。
- **模块结构**：CLI 单入口 `bin/agentgate.mjs`（653 行）扇出到 11 个 package：`collect`（注册表枚举/取证）、`guard`（10 个 check：transport / tool-description / supply-chain / source-injection / install-hooks / mcp-config / content-injection / agent-settings / a2a + 语料库 corpus 与 regression 脚本）、`policy`（policy/evaluate/sarif/html-report/framework/audit）、`service`（server/start/observability/limits/healthcheck/alert）、`verify`（claims/sbom/deps/check）、`history`（ledger/diff）、`gateway`、`inventory`、`watch`、`backup`、`mcp`、`pack`、`release`。
- **待补充**：`collect`、`gateway`、`service/src/server.mjs`、`watch` 尚未细读，且需要核实 README 中提到的 0.5.0「误判 pass」缺陷、测试覆盖与 `private: false`+`workspaces` 打包一致性；下一轮补齐后即可产出 800 字中文报告。

<!-- round 2: resume, 237 s, cut=False, new conversation=False, refused=False -->
本轮（round 2）完成情况与发现：

- **读了什么**：`packages/collect/**` 清单与 `src/execution.mjs`、`packages/service/src/server.mjs`、`packages/gateway/src/proxy.mjs` + `src/decide.mjs`、`packages/guard/src/checks/index.mjs`、`packages/policy/src/policy.mjs`、根 `test/**` 清单，并 grep 了 TODO/FIXME。
- **纠正上轮说法**：`ALL_CHECKS` 实际导出 **9** 个 check（mcp-config / install-hooks / content-injection / transport / tool-description / supply-chain / agent-settings / a2a / source-injection），上轮我数成 10 个，以此为准。
- **新发现的具体质量问题**：
  1. `package.json` 声明 `"workspaces": ["packages/*"]`，但 `packages/*/*.json` 只匹配到 **2** 个 package.json（`guard`、`verify`）；`service/policy/gateway/inventory/history/watch/backup/mcp/pack/release/collect` 都没有 package.json，说明这些"包"只是目录，且 `files: ["packages/"]` 会把全部测试与 corpus 一起发布。
  2. `severityRank` 在 `guard/src/engine.mjs`（`ORDER`）和 `policy/src/policy.mjs`（`RANK`）各实现一份；`gateway/src/decide.mjs` 用相对路径 `../../policy/src/policy.mjs` 跨包 import，绕过了 workspace 依赖声明。
  3. `matchesServer(pattern, name)` 只支持恰好一个 `*`（`parts.length !== 2` 直接返回 false），因此 `**`、`a*b*c` 静默不匹配，而 `normalizePolicy` 对字符串不做任何校验，策略写错不会报错只会永不命中；该函数还被复用于 tool 名匹配（命名与语义不符）。
  4. `gateway/src/proxy.mjs` 对 JSON-RPC 批量请求只回一条 `id: null` 的错误响应（而非按每个 id 回复），客户端按 id 匹配时会挂住；同时无法解析的行被原样转发给子进程，是注释里承认的 fail-open 路径。
- **下一步**：读 `packages/watch/src/watch.mjs`、`packages/inventory/src/inventory.mjs`、`test/governance.test.mjs`/`coverage-stats.test.mjs`，核实 README 里 0.5.0「误判 pass」的修复位置与测试覆盖缺口，然后产出 800 字报告。

<!-- round 3: resume, 169 s, cut=False, new conversation=False, refused=False -->
本轮（round 3）完成情况：

- **读了什么**：`packages/watch/src/watch.mjs`（`hashOfLine` 链式记录 + `projectionOf`/`diffProjections`）、`packages/inventory/src/inventory.mjs`（`parseInventory`/`fromName`/`exactVersion`）、`test/governance.test.mjs`、`test/coverage-stats.test.mjs`、`docs/capabilities.md`、`scripts/check-zero-deps.mjs`、`.github/workflows`（test/publish/pages/action-verify + dependabot）。
- **新增实质发现**：
  1. `docs/capabilities.md` 是这个仓库最有信息量的一页：它用 grep 自证「Merkle 证明 / Ed25519 签名 / 行为序列检测 / 4D 信任评分 / LangGraph / SSO / RBAC」全部 **0 命中**，并写明"**第一个外部用户还没有**"、Team/Enterprise 定价是"未经客户验证的价格假设"。也就是说 README 层面的产品叙事与实际能力之间存在被作者自己承认的差距，这是评估风险时最重要的证据。
  2. `test/governance.test.mjs` 把文档与代码绑死（断言 `POLICY_VERSION === "agentgate.policy/v1"`、`SCHEMA_VERSION === "agentgate.scan-execution/v1"`、`PACK_SCHEMA === "agentgate.evidence-pack/v1"`，并要求 CHANGELOG 与 upgrade.md 版本集合完全相等）；`scripts/check-zero-deps.mjs` 用 `packages/verify/src/deps.mjs` 的 `scanBareImports` 扫描 `bin/packages/scripts/test` 来证明"零依赖"。
  3. 目录一致性缺口：`packages/inventory` 没有 `test/` 目录（其测试放在根 `test/inventory*.test.mjs`），而其余包都有 `packages/*/test`；根 `package.json` 的 `test` 脚本因此只能靠显式枚举路径，新增包若忘记加入列表就不会被跑到。
- **对报告结论的影响**：确认了架构分层（collect → guard → policy → service/gateway/watch/pack）与"三值判据 + 不完整传染"这一核心不变量在代码里确实被实现（`runScan`、`evaluate`、`buildScanExecution`、`componentComplete`），可在最终报告中作为主线，并把"能力夸大风险""workspaces 只有 2 个包有 package.json""`matchesServer` 单星号限制""gateway 批量响应 `id: null`"列为主要风险。

<!-- round 4: fresh, 219 s, cut=False, new conversation=True, refused=False -->
本轮（round 4）4 步全部用于补读此前未读的 4 个源文件：`packages/verify/src/deps.mjs`、`packages/policy/src/sarif.mjs`、`packages/history/src/ledger.mjs`、`packages/service/src/limits.mjs`。

主要发现（含对此前结论的补充/修正）：

- **`verify/src/deps.mjs` 的"零依赖"证明有漏判**：`bareImportsOf` 是逐行正则（PATTERNS 第 1 条要求行首是 `import … from`），因此多行写法 `import {\n a\n} from "foo"` 的 `} from "foo"` 行不匹配任何模式，依赖会被静默漏掉；且 `isLocalSpecifier` 把 `/^[a-z]+:/i` 一律视为本地，于是 `npm:`/`https:` 形式的说明符也永不报错。
- **`policy/src/sarif.mjs`**：`tool.driver.version` 回退值硬编码 `"0.1.0"`（实际包版本 0.5.x），且 `runs[0]` 不输出 `rules` 数组、结果无 `fingerprints/partialFingerprints`，导致 code scanning 无法跨次去重；`toSarif` 对无 `file` 的 finding 给出空 `locations`。`executionSuccessful: result.verdict !== "incomplete"` 与 `results` 双写（evidenceMissing 同时出现在 results 与 notifications），这是有意设计并有注释说明。
- **`history/src/ledger.mjs`**：`readLedger` 对每行裸调 `JSON.parse`，无 try/catch——单行损坏会让 `verifyLedger`/`summarize` 直接抛异常，与该文件"缺证据要报告而不是假装"的主张矛盾；`backfill` 通过 `appendCapture` 把补录日期追加到链尾，破坏时间序；同日第二次捕获不更新 `<day>.json`（首写不覆写），因此日归档只反映当天第一次扫描；无文件锁，单进程假设未强制。链式哈希无签名（与 capabilities.md 自证"无 Ed25519/Merkle 证明"一致）。
- **`service/src/limits.mjs`**：令牌桶实现正确（`perMinute===0` 时短路），但 `evict` 在超过 `maxKeys` 后每次插入都做 O(n) 排序；注释已诚实说明"Caddy 之后所有请求都来自 127.0.0.1，等于全局限流"；`securityHeaders()` 缺 CSP（HTML 报告响应无 CSP）。

至此 README、bin 入口、11 个 package 的核心 src 文件、根 test、scripts、CI workflows、docs 均已覆盖，事实收集阶段完成；下一轮可开始撰写最终 800 字中文报告（主线：collect → guard → policy → service/gateway/watch/pack 分层 + 三值判据传染不变量；风险清单：能力夸大、workspaces 仅 2 个包有 package.json、`matchesServer` 单星号限制、gateway 批量响应 `id: null`、`deps.mjs` 多行 import 漏判、`readLedger` 无容错）。

<!-- round 5: resume, 178 s, cut=False, new conversation=False, refused=False -->
本轮（round 5）续读 4 个此前未读文件：`packages/policy/src/html-report.mjs`、`packages/verify/src/claims.mjs`、`packages/service/src/observability.mjs`、`packages/history/src/diff.mjs`。

新增的具体发现（含 2 个可确认的缺陷）：

- **`service/src/observability.mjs`：`render(gauges, nowMs)` 未对 `nowMs` 做校验**，调用方省略第二个参数时会输出 `agentgate_uptime_seconds NaN`，恰好违反同文件注释里"a scraper never receives a NaN"的自我承诺（该保证只对 gauges 实现，uptime 没有）。`isLoopback` 只认 `127.0.0.1/::1/::ffff:127.0.0.1` 三种写法，未覆盖 `::ffff:0:127.0.0.1`；`requestIdOf` 的 `^[A-Za-z0-9._-]{8,64}$` 白名单与 `routeTemplate` 的 `/other` 收敛（避免 label 基数爆炸）实现得干净。
- **`history/src/diff.mjs`：`findingsKey` 只用 `blockName + ":" + f.rule` 拼接**，不含 severity/message，因此同一条 rule 的 severity 从 high 降到 low 不会出现在 diff 里——正好削弱了该文件自称要抓的"静默变更"。`byServer` 用 Map 收敛同名记录（后者覆盖前者）且丢弃 `server` 非字符串的记录，都不报错；`renderDiff` 只渲染前 20 条（`slice(0, 20)`）而计数是全集，属有意设计。
- **`verify/src/claims.mjs`**：`SOURCE` 正则把英文 `report|research|survey` 也算作"可核查来源"，会把大量观点句误判为可验证声明；`splitSentences` 的 `maskUrls` 在 URL 位置插入空格，改变原文分词；`extractClaims` 只做抽取不做核查，说明 verify 这一环在"声明→证据"上仍是正则启发式。
- **`policy/html-report.mjs`**：`evidenceMissing` 被 `slice(0, 200)` 截断，而 `findings.map` 不限量——同一个报告里两种截断策略不一致；`.verdict` 的 CSS 只定义 clean/findings/incomplete/unknown 四个类，其他 verdict 字符串会渲染成无底色；`esc()` 对 `& < > " '` 全覆盖，HTML 注入面无问题。

剩余未读：`policy/framework.mjs`、`policy/audit.mjs`、`verify/sbom.mjs`、`gateway/src` 其余文件、`mcp/`、`pack/`、`release/`、`backup/`、`service/healthcheck.mjs`、`service/alert.mjs`、`guard/src/corpus*`。下一轮继续补 3–4 个后即可写最终报告。

<!-- round 6: resume, 181 s, cut=False, new conversation=False, refused=False -->
本轮（round 6）读完 4 个文件：`packages/policy/src/framework.mjs`、`packages/policy/src/audit.mjs`、`packages/verify/src/sbom.mjs`、`packages/service/src/healthcheck.mjs`。

关键发现：

- **`policy/src/audit.mjs` 有两处与项目自身"未测≠通过"不变量冲突的实现漏洞**：(a) `aggregateAudit([])` 时空列表会得出 `verdict: "clean"`（`counts.incomplete > 0` 与 `counts.findings > 0` 都为假即回落 clean），而同仓库的 `service/src/healthcheck.mjs:runChecks` 对"什么都没检查"是显式返回 `nothing_checked` 的，两处标准不一致；(b) `counts` 把无法识别的 verdict 归为 incomplete，但 `incomplete` 明细数组是用 `e.verdict === "incomplete"` 严格筛的，因此被强制降级的那条记录不会出现在"哪些目录没测完"列表里。
- **`policy/src/framework.mjs`**：`EVIDENCE_CLASS_IDS`（9 项）注释声明与 `packages/pack/src/classes.mjs` 是"契约"且"有测试比对两个列表"——这是下一轮需要核实的具体断言；`frameworkById` 用 `hasOwnProperty` 正确挡住了原型链污染，但 `ownerCounts` 对未知 owner 会动态加新 key（`OWNERS[key] || key` 兜底），没有校验；EU-AIA 表明确写了"12(3)、12(4) 不在范围内"，与 capabilities.md 的诚实风格一致。
- **`verify/src/sbom.mjs`**：`metadata.timestamp` 默认值是 `"1970-01-01T00:00:00.000Z"`（不是当前时间，便于确定性但也意味着调用方不传就得到纪元时间）；`hashOf(file.text)` 用 utf8 字符串哈希，对二进制文件会失真；CycloneDX `components` 里的 file 组件没有 `bom-ref`，因此 `dependencies.dependsOn` 为空是必然结果而非真实依赖关系。
- **`service/src/healthcheck.mjs`**：`checkLedger` 对 `verifyLedger` 的字符串/对象双形态做了兼容，但对象缺 `problem` 字段时会输出 `"undefined：..."`；`buildMessage` 不校验 `opts.from/to`，缺失时邮件头写成 `From: undefined`；`DEFAULTS.maxAgeHours=26` 与 `backupMaxAgeHours=36` 分离（注释说明是刻意的）。

下一步：核实 `packages/pack/src/classes.mjs` 与 `EVIDENCE_CLASS_IDS` 的一致性断言是否真有测试覆盖，然后开始撰写最终 800 字报告。

<!-- round 7: resume, 99 s, cut=False, new conversation=False, refused=False -->
本轮（round 7）核实并扩展：

- **上轮提出的断言成立**：`packages/pack/src/classes.mjs` 确实 `import { EVIDENCE_CLASS_IDS } from "../../policy/src/framework.mjs"` 并实现 `classContractProblems()`（双向比对：声明未实现 / 实现未声明）；`packages/pack/test/pack.test.mjs:74` 另有 `assert.equal(EVIDENCE_CLASS_IDS.length, 9)` 的硬编码长度断言——即"契约"由两处保证：真正的双向比对函数 + 一个写死数字的断言（后者对列表增删敏感，属脆弱测试）。
- **`packages/gateway` 只有 `proxy.mjs` + `decide.mjs`（含 2 个测试与 1 个 fixture）**，即此前对 gateway 的阅读已完整覆盖，无遗漏。
- **`packages/pack/src/classes.mjs` 新增一处可指出的实现问题**：`evaluateClasses` 里 context 类（`change-history`/`archive-integrity`/`coverage-accounting`/`gateway-decisions`）在 `items` 为空时 `backing` 与 `missing` 都为空数组，会算出 `state: "unmeasured"`——即"归档完好但清单为空"时，一个本该 measured 的 context 类被记为 unmeasured；这与 `context("change-history")` 要求"至少 2 次快照"的设计一致，但对空清单场景没有单独处理。

剩余未读仅剩：`packages/mcp/src/{tools,server,protocol}.mjs`、`packages/release/`、`packages/backup/`、`packages/guard/src/corpus*`。下一轮读 mcp 后即可产出最终中文报告。

<!-- round 8: resume, 176 s, cut=False, new conversation=False, refused=False -->
本轮（round 8）读完 `packages/mcp/src/{tools,protocol,server}.mjs`，并确认 `packages/release`、`packages/backup` 各只有 1 个 src + 1 个 test。

新发现（MCP 层）：

- **`protocol.mjs:createLineReader` 用 `buffer += chunk.toString()` 累积**，逐 chunk 调用 `toString()` 会把跨 chunk 切割的多字节 UTF-8 字符解成 U+FFFD（正确做法是累积 Buffer 再解码）；这是 stdio 传输上唯一的实质性缺陷。另外超长行触发 `tooLarge` 时把 buffer 清空，该条消息的剩余片段随后会再触发一次 parse error。
- **`tools.mjs:lookupServer` 用 `record.server !== server` 严格字符串相等匹配**，不做大小写/`@scope` 规范化，而 `inventoryTools` 走的是 `parseInventory`/`createInventoryReport` 的规范化路径——同一份数据两种匹配语义。
- **`checkProject` 的 `root` 参数未做白名单校验**（`resolve(args.root || ".")`），任何可读目录都能扫；而 `READ_ONLY` 常量声明 `openWorldHint: false`，与实际"可读任意路径"存在轻微口径差。`readPackageName` 用 try/catch 静默吞掉 package.json 解析错误。
- **`server.mjs:answer` 用 `Promise.resolve().then(...)` 异步写回**，工具处理耗时不同会让响应乱序返回（协议允许，但客户端按 id 匹配之外无顺序保证）；`startMcpServer` 没有 `installShutdown` 之类的信号处理（`service/src/observability.mjs` 有，MCP 侧没有）。
- **`protocol.mjs` 对 JSON-RPC 批量请求返回 `INVALID_REQUEST`（"batches are not part of this protocol version"）**，这与 `packages/gateway/src/proxy.mjs` 对批量请求"回一条 `id: null` 错误响应"的做法不一致——同一仓库两处对 batch 的策略不同，前者的处理更规范。

下一轮：读 `packages/release/src/release.mjs` 与 `packages/backup/src/backup.mjs`（最后两个未读 src），随后产出最终中文报告。

<!-- round 9: fresh, 211 s, cut=False, new conversation=True, refused=False -->
本轮（round 9）读完最后两个 src：`packages/release/src/release.mjs`、`packages/backup/src/backup.mjs`，并补读 `packages/guard/src/report.mjs`、`packages/guard/src/api.mjs`。至此 `packages/*/src` 全部覆盖完毕，事实收集阶段结束。

新增发现（含 1 处需修正上轮说法）：

- **`guard/src/report.mjs` 与 `policy/src/sarif.mjs` 是两份独立实现的 SARIF 生成器**：前者 `toSarif` 写 `tool.driver.name: "agent-guard"`、后者写 agentgate 且 `version` 回退 `"0.1.0"`，两者都不输出 `runs[0].rules`。同一仓库两个 SARIF 出口意味着同一份扫描可能产出两种不同签名的 SARIF（去重/关联困难）。同时 `guard/report.mjs:toSarif` 把崩溃的 check 写成 `AG-INTERNAL-CHECK-FAIL` error 结果——这正是 README 所说 0.5.0「误判 pass」修复在 guard 侧的落点，与 `engine.mjs` 的 `incomplete` 传染一致。
- **`guard/src/report.mjs:count()` 不校验 `f.severity`**：缺失 severity 的 finding 会在 JSON 的 summary 里生成字面量 `"undefined": 3` 键。
- **`guard/src/api.mjs` 只导出 2 个 check**（`install-hooks` + `supply-chain`）却自称"供其他工具复用规则、避免重复实现"；其余 7 个 check 因依赖文件系统未进入该 API，可复用面只有 2/9。
- **`backup.mjs:walk()` 用 `entry.isDirectory()/isFile()` 判定，跳过所有 symlink**，而 `createArchive` 的 `cpSync(..., {recursive:true})` 会把 symlink 原样拷进 staging——结果是归档里有该文件、manifest 里没有，`verifyRestored` 也永远不会核对它（静默漏保）。
- **`backup.mjs:pruneArchives()` 对文件名不匹配 `agentgate-YYYYMMDDTHHMMSSZ.tgz` 的归档永久保留**（`at === null → keep`），且这些文件排序时落在末尾、永远不会成为被保留的 index 0；目录里若持续产生非规范名归档会无限堆积。
- **`release.mjs:summarize()` 只识别 `level === "problem" | "warning"`**，`level` 写错的 check 无论通过与否都被静默丢弃，与该模块"把发布前置条件表达为可测数据"的目的相悖；`versionFromTag` 只剥一个前导 `v`。

**结论**：agentgate 是一个零依赖（`check-zero-deps.mjs` 自证）的 Agent/MCP 治理 CLI，架构为 collect → guard(9 checks) → policy(policy/evaluate/sarif/html-report/framework/audit) → service/gateway/watch/history/pack/verify/mcp/release/backup，核心不变量是 clean/findings/incomplete 三值 + 「缺证据即 incomplete」；主要风险为能力叙事夸大（`docs/capabilities.md` 自证 Merkle/Ed25519/RBAC 等 0 命中）、`workspaces` 仅 2 个包有 package.json、`matchesServer` 仅支持单星号、`deps.mjs` 多行 import 漏判、`readLedger` 无容错、`audit` 空列表回落 clean、SARIF 双实现无 `rules`、backup 跳过 symlink。最终 800 字中文报告待下一轮输出。

<!-- round 10: resume, 74 s, cut=True, new conversation=False, refused=False -->
