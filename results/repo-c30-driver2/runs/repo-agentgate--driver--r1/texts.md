

<!-- round 1: first, 208 s, cut=False, new conversation=False, refused=False -->
本轮发现（round note）：

- **项目定位已确认**：`@zhiliangtech/agentgate` v0.6.0，AGPL-3.0，Node ≥20 且**零运行时依赖**（`scripts/check-zero-deps.mjs` 强制校验）。它把 MCP 生态的"清单—证据—策略—执行"做成一条链，核心卖点是 `clean` 只在所有检查真正跑完时才允许输出，崩溃的检查会把结果降级为 `incomplete`（exit 2），从而杜绝"绿色构建但没干活"。
- **架构已摸清**：单一 CLI 入口 `bin/agentgate.mjs`（653 行）分发到 12 个 workspace 包（guard 扫描引擎+9 个检查器、collect 采集/索引、policy 评估+SARIF/HTML 报告、gateway stdio 代理、history 快照与 diff、service 只读 HTTP API、verify 声明交叉验证、watch/pack/inventory/mcp/release）。
- **核心不变式在多处一致实现**：`guard/src/engine.mjs`、`policy/src/evaluate.mjs`、`collect/src/coverage.mjs` 三处都用同一套"incomplete 优先于 findings"的判定，`coverage.mjs` 还会主动报告矛盾记录（verdict 为 clean 但 coverage 不完整）。
- **已注意到的质量风险**（待下轮确认后写入报告）：`proxy.mjs` 中 JSON 解析失败时走 `child.stdin.write(line)` 直接转发（fail-open 路径），且 `id: null` 的批量错误响应可能破坏 JSON-RPC 关联；`bin/agentgate.mjs` 单文件 653 行承担了 15+ 子命令，偏胖；仓库无 ESLint/Prettier 配置；`mcp-config.mjs` 的 `PINNED = /@\d/` 判定过于粗糙（`@2` 之外如 `@latest`/`@beta` 与 10.x 之外的写法易误判）。

下一步：读取 `service/src/server.mjs` 剩余部分、`gateway/src/decide.mjs`、`verify/src/claims.mjs` 与 `.github/workflows/test.yml`，以核实路由/鉴权与 CI 实际强制项，然后产出 800 字中文报告。

<!-- round 2: resume, 251 s, cut=False, new conversation=False, refused=False -->
本轮（round 2）继续按调用链下钻，核对了 `policy.mjs`、`collect/src/execution.mjs`、`service/src/server.mjs` 后半段、`gateway/src/decide.mjs`、`mcp/src/server.mjs`、`guard/src/fs-scan.mjs`、`service/src/limits.mjs` 与 `.github/workflows/test.yml`。

新发现（可用于修正报告）：

- **`matchesServer` 只支持单个 `*`**：`pattern.split("*").length !== 2` 时直接返回 `false`，所以形如 `a*b*c` 的模式会**静默永不匹配**——策略里写错一个通配符不会报错，只会让规则形同虚设；同理 `normalizePolicy` 里的 `asArray()` 会静默丢弃非字符串条目，`forbidden.rules: ["AG-001", 5]` 中的 `5` 无声消失。
- **默认策略与 README 示例不一致**：`DEFAULT_POLICY_DOC.threshold = "medium"`，而 README 示例与 `normalizePolicy` 的缺省值都是 `"high"`，两条路径的判定口径不同。
- **`/v1/servers` 与 `/v1/index/summary` 每次请求全量重算**：`loadIndex` 只缓存了 JSON 解析结果，`summary` 里的 verdicts/execution/sources 三段统计仍是每请求 O(n) 遍历；`/v1/history` 更直接 `readFileSync(ledger.jsonl)` 整个文件返回，无大小上限。
- **`fs-scan.walk` 的 `maxFiles` 默认 2000 且截断不进 coverage**：超过上限时静默停止遍历，但 `runScan` 的 `coverage.filesRead` 不会记录"被截断"，与项目自己"未测量必须显式报告"的原则相冲突（`makeReader` 对 >16MB 文件的做法是正确的：抛错→incomplete）。
- **CI 缺 lint 与覆盖率门槛**：test.yml 有 test / windows / docker / minimum-node 四个 job，跑 self-scan、invariant、bench、zero-deps、SBOM，但没有 ESLint（`scripts/coverage-stats.mjs` 存在却未在 CI 中调用）。

下一步：读 `packages/guard/src/engine.mjs` 之外的 `checks/supply-chain.mjs`、`packages/history/src/ledger.mjs` 与 `packages/watch/src/watch.mjs`，核实哈希链与去重逻辑，然后补齐报告。

<!-- round 3: fresh, 192 s, cut=False, new conversation=True, refused=False -->
本轮（round 3）按上轮计划读了 `guard/src/checks/supply-chain.mjs`、`history/src/ledger.mjs`、`watch/src/watch.mjs`，并用 glob 列出 `packages/**/*.mjs` 全部 123 个文件（结果被截断 23 个）以核对还有哪些包缺测试。

本轮发现（round note）：

- **`supply-chain.mjs` 的覆盖面比宣称的窄**：`check.run` 里 `rel` 硬编码为 `"package.json"`，只扫根清单，monorepo 子包的 manifest 永不进入检查；`checkManifest` 对 `JSON.parse` 失败直接 `return findings`（即空结果），损坏的 package.json 静默产出 0 findings，与项目自己"未测量必须显式报告、崩溃要降级为 incomplete"的原则冲突（`asArray`/`maxFiles` 同属一类静默失败）。
- **`ledger.mjs` 有两处工程缺陷**：`readLedger` 对每行 `JSON.parse(raw[i])` 无 try/catch，一行损坏就让 `summarize`/`verifyLedger` 全部抛错，没有部分恢复；`appendCapture` 用 `appendFileSync` 且先 `readLedger` 再追加，两个进程并发捕获会读到同一个 `prev` 造成链分叉，无文件锁。另外 `verifyLedger` 的 JSDoc 被错放在 `summarize` 上方（两段注释连在一起），属文档/代码错位。
- **`watch.mjs` 的哈希不可移植**：`canonical()` 用 `JSON.stringify(a).localeCompare(JSON.stringify(b))` 给数组排序，`localeCompare` 依赖 ICU/locale，同一输入在不同机器可产生不同 `fingerprint`/`inputDigest`；且该文件自己又实现了一份 `sha256Hex`，与它注释里"两份 ledger 两套哈希规则会漂移"的论点自相矛盾（应复用 history 导出的 `hashOfLine`）。`keyOf` 对所有无名条目都返回 `"(未命名)"`，`diffProjections` 按 identity 分组时这些条目会塌缩成一组、只比较 `items[0]`，其余变化被吞掉。
- **测试分布**：`guard/policy/collect/gateway/history/watch/pack/release/verify` 均有 test 目录，但 `packages/inventory/`（`inventory.mjs`/`report.mjs`/`web.mjs`）在列表中未见对应测试。

下一步：读 `packages/inventory/src/inventory.mjs` 与 `packages/gateway/test/decide.test.mjs`、`packages/policy/test/policy.test.mjs`，确认"无测试包"与"策略测试是否覆盖 `matchesServer` 多星号路径"，随后即可定稿 800 字报告。

<!-- round 4: resume, 101 s, cut=False, new conversation=False, refused=False -->
本轮（round 4）读了 `packages/inventory/src/inventory.mjs`、`packages/policy/test/policy.test.mjs`、`packages/gateway/test/decide.test.mjs`，并补读 `packages/guard/src/discover.mjs`，同时确认上轮 glob 中"inventory 无测试"的说法。

本轮发现（round note）：

- **上轮结论需要修正**：`policy.test.mjs` 里有 `test("a glob matches whole segments only")`，明确断言 `matchesServer("a*c","abc")===true` / `("abd")===false`，说明"只支持单个 `*`"是有意设计而非疏漏；但同一测试也暴露 `matchesServer("acme/*","acme/thing/extra")===true`，即 `acme/*` 会跨层级匹配（`acme/a/b` 也算命中），测试名里的 "whole segments only" 与实际语义不符——这条应写进报告的"命名与行为不一致"项。
- **`policy.test.mjs` 反而印证了上轮的另一处疑点**：`loadPolicy({threshold:"medium"})` 与 `normalizePolicy({}).threshold === "high"` 同时存在，两条路径缺省值不同这一判断成立。
- **`gateway/test/decide.test.mjs` 只有 4 个用例**，全部围绕 `forbidden.tools`，`filterTools` 只测了 `{name}` 形状的元素，未覆盖非对象元素/空字符串/`tools` 缺失；相比 `policy.test.mjs` 的 13 个用例，gateway 侧测试密度明显偏低。
- **`discover.mjs` 的 `byName` 实际按 identity 而非 name 分组**（`identityOf(record)` 为 key），因此同名但 identity 不同的两条记录会产出两条同名 `servers`；`renderText` 在任一启用服务器缺 package 时整体退化为 JSON 输出，这个分支是刻意设计且写在注释里。
- **对比 `inventory.mjs`（299 行，`parseInventory`/`bindingProblem`/`candidatesFor`）与 `discover.mjs`**：前者实现了双语错误（`msg(zh,en)` + `locale` 选项），后者 `boundary` 与 `discover` 输出里的提示是硬编码中文，两包在 i18n 上不一致；`inventory.mjs` 的 `candidateGroups` 会跳过 `record.server` 为空的记录，这类记录即使有证据也无法被匹配，属可预期的静默丢失。

下一步：剩余未读且值得核的是 `guard/src/report.mjs`、`policy/src/sarif.mjs` 与 `collect/src/index.mjs`；读完即可定稿 800 字报告。

<!-- round 5: resume, 143 s, cut=False, new conversation=False, refused=False -->
本轮（round 5）读了 `guard/src/report.mjs` 与 `policy/src/sarif.mjs`，并列出 `scripts/` 全部 31 个脚本；`packages/collect/src/index.mjs` 报"File not found"（该包无此文件名，需重新定位索引构建入口）。

本轮发现（round note）：

- **SARIF 有两份重复实现且能力不对等**：`guard/src/report.mjs` 的 `toSarif` 与 `policy/src/sarif.mjs` 的 `toSarif` 共用同一张 `LEVEL` 映射（critical/high→error、medium→warning、low/info→note），但只有 policy 版写出 `runs[0].invocations[0].executionSuccessful` 与 `toolExecutionNotifications`。guard 版既不写 `executionSuccessful`（默认隐含为 true），也不写 notifications，因此一份 verdict 为 `incomplete` 的 guard SARIF 在 GitHub code scanning 里会被读成"成功且无结果"——恰好是 policy 版注释里点名要解决的问题。
- **guard 的 SARIF 丢失了 console 里有的信号**：`toConsole` 会打印 `coverage.unparsedFiles`（"unparsed (not assessed)"），而 `toSarif` 只遍历 `findings` 和 `checksFailed`，未解析文件在 SARIF 中不留痕迹。
- **两处小的一致性问题**：`policy/src/sarif.mjs` 用 `(meta && meta.version) || "0.1.0"` 兜底，与包实际版本 0.6.0 不一致；`guard/src/report.mjs` 的 `count(result)` 与 `history/src/ledger.mjs` 的 `countsOf` 是两份各自实现的按 verdict/severity 计数逻辑，无共享。
- **`scripts/` 里 `acceptance.mjs` 与 `acceptance-m2/m3/m4/m5.mjs` 四个里程碑副本并存**，属按里程碑复制粘贴而非参数化的堆积；`coverage-stats.mjs` 存在但（据 round 2 对 test.yml 的核查）未被 CI 调用。

下一步：用 glob 确认 `packages/collect/src/` 的真实文件名（`index.mjs` 不存在），并读 `scripts/check-zero-deps.mjs` 与 `scripts/acceptance.mjs`，之后即可定稿 800 字中文报告。

<!-- round 6: resume, 125 s, cut=False, new conversation=False, refused=False -->
本轮（round 6）读了 `scripts/check-zero-deps.mjs`、`scripts/coverage-stats.mjs`、`scripts/acceptance.mjs`，并 glob 确认 `packages/collect/src/` 的实际内容。

本轮发现（round note）：

- **修正 round 1 的说法**：`packages/collect/src/` 只有 4 个文件（`repository-records.mjs`、`execution.mjs`、`coverage.mjs`、`cache.mjs`），不存在 `index.mjs`——collect 包并不含"索引构建器"，索引产物来自 `repository-records.mjs`，其余（含 `index.test.mjs`）都是测试。
- **`check-zero-deps.mjs` 的口径**：`SOURCE_ROOTS = ["bin","packages","scripts","test"]`、`SKIP = {node_modules,.git,corpus,data,site,dist}`，双向校验（manifest 为空 + `scanBareImports` 扫描 `.mjs|.js|.cjs` 的裸导入）。因为 `data/`、`site/` 在 SKIP 内，这两处的代码不会被扫描——零依赖声明的实际覆盖范围比"全仓库"要窄一点。
- **`scripts/acceptance.mjs`（M1 验收）有一处脆弱点**：`const first = sample.records[0]` 未判空，`data/sample-index.json` 的 `records` 为空数组时直接 TypeError 崩溃而非报 FAIL；`server.close()` 放在 `finally` 但未 await，随后立刻 `process.exit`，端口释放与进程退出存在竞态；`get()` 对所有非 `parse:false` 端点强制 `JSON.parse`，任何返回纯文本的端点都会以"could not be reached"形式误报。
- **`coverage-stats.mjs` 确认是 `packages/collect/src/coverage.mjs` 的薄封装**（仅 `export { computeCoverage, renderCoverage }` + 解析 `--index/--json`），其退出码 0/1/2 语义写在注释里，与 round 2 结论一致：该脚本存在于仓库但未在 `.github/workflows/test.yml` 中被调用。

下一步：读 `packages/collect/src/repository-records.mjs`（collect 唯一的记录生产者）与 `packages/verify/src/deps.mjs`（被 zero-deps 脚本依赖），补完最后一块拼图后即可输出 800 字中文报告。

<!-- round 7: fresh, 296 s, cut=False, new conversation=True, refused=False -->
本轮（round 7）读了 `packages/collect/src/repository-records.mjs`、`packages/verify/src/deps.mjs`、`packages/policy/src/framework.mjs`、`packages/guard/src/api.mjs`，并用 glob 完整列出 `packages/**` 全部 117 个 `.mjs`（此前被截断的清单现已补全）。

本轮发现（round note）：

- **修正 round 4 的"inventory 无测试"结论并升级为确定性结论**：补全清单后确认 `packages/inventory/` 只有 `src/{inventory,report,web}.mjs` 三个文件、**确实没有 test 目录**，而 guard/gateway/policy/collect/history/watch/pack/release/verify/service 全部有 test；inventory 是 12 个包里唯一零测试的一个。
- **修正 round 6 对 collect 包结构的描述**：`packages/collect/` 除 `src/` 的 4 个文件外，还在包根目录放了 `provenance.mjs`、`mcp-audit.mjs`、`github-census.mjs` 三个模块（外加 `bin/agent-add.mjs` 与 9 个 `scripts/*.mjs`）。同一包内"模块既在 `src/` 又在包根"是目录约定不一致，且这些根目录模块不在 `check-zero-deps.mjs` 的 `SOURCE_ROOTS` 之外——被扫描但不在正常入口约定内。
- **`classes.mjs` 有一处与全仓风格相反的防御性缺口**：`item("content-digest")` 与 `item("package-metadata")` 的 test 直接写 `entry.evidence.some(...)`，未对 `entry.evidence` 判空，而同一文件的 `context` 类（`ctx.archive`/`ctx.calls`）都做了判空保护；`evaluateClasses` 收到缺 `evidence` 字段的条目会抛 TypeError 而非降级为 `unmeasured`，与项目"未测量必须显式报告"的原则冲突。另外 `pack/src/classes.mjs` 通过 `import ... from "../../policy/src/framework.mjs"` 跨包相对路径依赖 policy，绕过了包名解析，文件移动即断。
- **`framework.mjs` 与 `classes.mjs` 之间有一处正向设计值得写进报告**：`EVIDENCE_CLASS_IDS`（policy 声明）与 `EVIDENCE_CLASSES`（pack 实现）由 `classContractProblems()` 双向比对，"声明未实现"和"实现未声明"都算问题——这是全仓少数把"证据类"当成显式契约的地方。但 `renderFrameworkText` 只平铺 `entries`，从不使用 `framework.domains`；且 eu-aia 的 `domains` 值是 `"EU-AIA-12"`/`"EU-AIA-19"` 这类条目号前缀，与 aicaiq 的真域名（STA/CCC/LOG/A&A）形状不一致。
- **`verify/src/deps.mjs` 的口径**：`bareImportsOf` 是逐行正则匹配，多行 `import {\n x\n} from "pkg"` 与跨行 `require` 会被漏掉；`isLocalSpecifier` 用 `/^[a-z]+:/i` 放行任意 URL scheme（`foo:/bar` 也算本地），比注释宣称的"relative/absolute/URL/builtin"更宽。

下一步：剩余值得核对的是 `packages/service/src/observability.mjs`、`packages/policy/src/audit.mjs`、`packages/guard/src/known-configs.mjs`；读完即可定稿 800 字中文报告。

<!-- round 8: resume, 201 s, cut=False, new conversation=False, refused=False -->
本轮（round 8）读了 `packages/policy/src/audit.mjs`、`packages/service/src/observability.mjs`、`packages/guard/src/known-configs.mjs`。

本轮发现（round note）：

- **`policy/src/audit.mjs` 的 `aggregateAudit` 有一处自相矛盾**：`counts` 用 `KNOWN.indexOf(entry.verdict) === -1 ? "incomplete" : entry.verdict` 把无法识别的 verdict 计入 `counts.incomplete`，但同一函数返回的 `incomplete` 数组却用 `e.verdict === "incomplete"` 严格过滤——一条 verdict 为 `"unknown"` 的记录会计入不完整计数、却不出现在"哪些目录不完整"的清单里，正是报告顶部要列的那类信息被吞掉。
- **同一文件里 `findings` 字段的类型与其他包不一致**：`renderAudit` 把 `entry.findings` 当数字拼接（`entry.findings + " 条命中"`），而 `guard/src/report.mjs`、`collect/src/repository-records.mjs`、`policy/src/sarif.mjs` 里的 `findings` 都是数组；另外 `renderAudit(entries, aggregate)` 没有 `entries || []` 兜底（`aggregateAudit` 有），传空会抛 TypeError。
- **`observability.mjs` 的 `render(gauges, nowMs)` 缺少 `nowMs` 兜底**：`((nowMs - startedAtMs) / 1000).toFixed(3)` 在省略第二个参数时输出 `agentgate_uptime_seconds NaN`，而同一个函数对 gauge 值特意做了"非有限值跳过并计数"的保护，唯独自身这行没有。
- **`known-configs.mjs` 再次印证"复制而非共享"的模式**：注释明确写 "Mirrors CONFIG_PATHS in checks/mcp-config.mjs on purpose"，即 `.cursor/mcp.json`、`.continue/config.json` 等路径在 `checks/mcp-config.mjs` 与 `known-configs.mjs` 两处各存一份（与 round 5 发现的 `toSarif` 双实现、round 3 发现的 `sha256Hex` 双实现同属一类）。

下一步：剩余未读仅为 `policy/src/html-report.mjs`、`guard/src/codex-toml.mjs`、`collect/src/cache.mjs`、`mcp/src/protocol.mjs` 等外围文件，证据已足够；下一轮直接产出 800 字中文分析报告。

<!-- round 9: resume, 210 s, cut=True, new conversation=False, refused=False -->
