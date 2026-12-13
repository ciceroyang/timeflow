

<!-- round 1: first, 125 s, cut=False, new conversation=False, refused=False -->
**本轮进展（round note）**

已读取 `package.json`、`README.md`（全文 414 行）与 `packages/**` 文件清单，确认这是一套零依赖的 Node 20+ monorepo（`@zhiliangtech/agentgate` v0.6.0，AGPL-3.0），核心分为 collect / guard / policy / verify / gateway / service / history / watch / pack / mcp / inventory 等 11 个包，职责是"MCP 工具的控制面：清单—证据—策略—执行"，核心不变量是 `clean` 只在所有检查都真正跑完时才允许输出（崩溃即 `incomplete`，退出码 2）。

已抽查 `bin/agentgate.mjs`（653 行单文件 CLI 入口）、`packages/guard/src/engine.mjs`、`packages/policy/src/policy.mjs`、`packages/service/src/server.mjs`，观察到若干值得在报告中展开的质量点：CLI 入口把 `parse(argv)` 手写参数解析与十余个命令挤在单文件内、`exitCodeFor` 在 engine 与 policy 两处重复实现严重度排序、`matchesServer` 对多星号 glob 静默返回 false、以及 index 缓存基于 mtime/size 在 Windows 时间戳精度下的已知盲区。

下一轮计划：继续读 `packages/guard/src/checks/*`（9 个检查项）与 `packages/gateway/src/proxy.mjs`、`packages/verify/src/claims.mjs`，以核实策略检查与运行时网关的实现质量，随后汇总 800 字中文报告。

<!-- round 2: resume, 211 s, cut=False, new conversation=False, refused=False -->
**本轮进展（round note）**

沿调用链下钻读了 6 个实现文件：`packages/guard/src/checks/index.mjs`（确认 9 个检查项注册表）、`guard/src/api.mjs`（对外只复用 `install-hooks` 与 `supply-chain` 两个 `checkManifest`，复用面比 README 暗示的窄）、`guard/src/checks/mcp-config.mjs`（AG-MCP-001~016 规则的正则实现，其中 `PINNED = /@\d/` 过于宽松，`pkg@alpha` 与 `npx --yes` 类调用判定不严谨）、`gateway/src/decide.mjs` 与 `gateway/src/proxy.mjs`、`policy/src/evaluate.mjs`、`guard/test/invariant.mjs`。

发现两处值得写进报告的具体缺陷：一是 `gateway/src/decide.mjs` 的 `decideToolCall` 只校验 `policy.forbiddenTools`，运行时完全忽略 `forbiddenServers`/`threshold`，即"同一套策略在 CI 与运行时语义不一致"；二是 `bin/agentgate.mjs` 的 `check` 使用 `policy/src/evaluate.mjs` 的 `exitCodeFor(result)`（只区分 0/1/2），而 `guard/src/engine.mjs` 另有签名不同的 `exitCodeFor(result, failOn)`，导致 `check` 命令接受 `--fail-on` 却不生效，两个同名函数语义分叉。

另外确认 `evaluate.mjs` 里 `verdict` 优先级（incomplete > findings > clean）与 README 描述一致，且 `invariant.mjs` 只是 20 行的自证脚本而非 `node --test` 用例。下一轮计划：核实 `--fail-on` 在 `check`/`audit` 中的实际使用路径，并补读 `collect/src/execution.mjs` 与 `service` 剩余路由，随后产出 800 字报告。

<!-- round 3: resume, 203 s, cut=False, new conversation=False, refused=False -->
**本轮进展（round note）**

本轮把之前两处推测落实为证据，并补读 `packages/collect/src/execution.mjs`、`bin/agentgate.mjs` 剩余段（321-600）与 `packages/gateway/test/proxy.test.mjs`、`packages/mcp/src/server.mjs`。

核实结论：`--fail-on` 在整个仓库里只出现在 `packages/guard/bin/agent-guard.mjs:20,40` 和 `bin/agentgate.mjs` 的两条 usage 文本（318、638 行）中，`runCheck`/`check` 从未读取该 flag，因此 `agentgate check`/`audit` 接受 `--fail-on` 却完全不生效——`check` 用的是 `policy/src/evaluate.mjs` 的 `exitCodeFor(result)`（无阈值参数），而 guard 自己的 CLI 用的是 `engine.mjs` 的 `exitCodeFor(result, failOn)`，两个同名函数签名与语义分叉，这是可写进报告的确证缺陷。

新发现一处一致性风险：`execution.mjs` 的 `buildScanExecution` 里 `digestOk = !digest || digest.matches !== false`，即"缺 digest 也算 complete"，与 README 对 review 要求"必须有完整 SHA-256 provenance"的口径不一致；`normalizeComponent` 则把所有未知 status 一律降级为 `failed`（保守方向正确）。另外 `gateway/test/proxy.test.mjs` 确实通过 spawn 真实 CLI + `fake-server.mjs` + `reached.jsonl` 做端到端断言（含 BOM、batch 两个历史 bug 的回归），测试严谨度高于平均，但 `packages/guard/test/invariant.mjs` 只是 20 行自证脚本、非 `node --test` 用例。

剩余内容已足够支撑报告；下一轮计划补读 `collect/scripts/build-index.mjs` 与 `docs/`（architecture/spec）以核对"四件套"叙述与实现是否一致，然后开始撰写 800 字中文报告。

<!-- round 4: fresh, 378 s, cut=False, new conversation=True, refused=False -->
**本轮进展（round note）**

补读了 `packages/collect/scripts/build-index.mjs`（全文）与 `docs/spec/policy-v1.md`，并用 glob 盘点了 `packages/*/src/*.mjs`（43 个）与 `packages/**/*.test.mjs`（52 个）以核对测试覆盖面。

新发现三处可写进报告的具体问题：一是 `build-index.mjs` 的 `asJson()` 用 `try/catch` 静默吞掉 JSON 解析失败（损坏的 `guard.json` 会静默退化成 `unmeasured` 而不是报错），且 `deriveVerdict` 里 `const min = RANK[threshold] === undefined ? 2 : RANK[threshold]` 对未知 threshold 静默按 medium 处理，与 `docs/spec/policy-v1.md` 结尾"unrecognised threshold is an error rather than a default"的口径相反（`policy.mjs:29` 确实抛错，但 build-index 这条路径不校验）；二是 `policy.mjs:28` 在策略文件缺 `threshold` 时默认 `"high"`，而 `policy.mjs:50` 的内置 `DEFAULT_POLICY.threshold` 是 `"medium"`——同一份规范（字段表写 high、默认文档写 medium）在两种路径下给出不同严格度；三是测试覆盖存在结构性缺口：`packages/inventory`（`web.mjs`/`report.mjs`/`inventory.mjs`）是唯一完全没有测试目录、且目录下连 `package.json` 都没有的包，`verify/check.mjs`、`pack/classes.mjs`、`collect/cache.mjs`、`collect/coverage.mjs`、`service/start.mjs`、`guard/report.mjs` 等也都没有同名测试文件。

同时修正 round 2 的一处判断：`policy-v1.md` 明确把 `forbidden.servers` 限定给 `check`/`audit`、只把 `forbidden.tools` 交给运行时网关，因此 `decide.mjs` 不校验 `forbiddenServers` 是符合规范的，此前的"CI 与运行时语义不一致"应改写为"同一份策略文件在两条路径上各自只生效一半字段"的设计风险；另外 `sarif.mjs:15` 用 `LEVEL[f.severity] || "warning"` 把未知 severity 静默降级为 warning。下一轮起可开始撰写 800 字中文报告（素材已足够，剩余轮次用于校验与成文）。

<!-- round 5: resume, 208 s, cut=False, new conversation=False, refused=False -->
**本轮进展（round note）**

读了 `packages/service/src/limits.mjs`、`packages/history/src/ledger.mjs`（全文 227 行）并核对 `package.json` 的 workspaces 声明，补出三条新证据。

一是结构性问题：根 `package.json` 声明 `"workspaces": ["packages/*"]`，但 13 个包目录里只有 `packages/guard/package.json` 和 `packages/verify/package.json` 存在，其余 11 个目录没有清单文件——workspaces 实际是空转，"monorepo" 只是目录约定，跨包靠相对路径 import，且 `scripts.test` 手工枚举测试目录时确实漏掉了 `packages/inventory`（与上轮"inventory 零测试"互相印证）。二是 `packages/guard/src/fs-scan.mjs` 自相矛盾：`makeReader` 特意注释强调"读取失败必须响亮报错、不能静默跳过"并对超过 16 MB 的文件抛错，但同文件 `walk()` 里 `try { entries = readdirSync(dir,...) } catch { return }` 把无法列出的目录静默跳过，且 `if (!entry.isFile()) continue` 静默跳过符号链接——即"目录级不可读"仍然会让结果看起来是 clean，与 `invariant.mjs` 宣称的"崩溃即 incomplete"口径不一致。三是 `packages/history/src/ledger.mjs`：`readLedger()` 用裸 `JSON.parse(raw[i])`（无 try/catch），一行损坏就让整个 `readLedger`/`summarize`/`verifyLedger` 抛异常，与仓库其余部分"解析失败降级并报 incomplete"的惯例相反；`appendCapture()` 每次追加都 `readLedger` 全量重读以取 `prev`（O(n²)）；`verifyLedger()` 本身实现是扎实的（校验 prev 链、快照摘要、`records`/`counts` 与快照重算值一致、并把 last-capture 时效纳入 ok）。另外 `limits.mjs` 的令牌桶在 `maxKeys` 超限时每次插入都做全量排序（O(n log n)），且注释已承认 Caddy 之后 per-address 实际退化为单桶。

素材已足够充分，下一轮起可开始撰写约 800 字的中文报告。

<!-- round 6: resume, 165 s, cut=False, new conversation=False, refused=False -->
**本轮进展（round note）**

读了 `.github/workflows/test.yml`、`.github/workflows/publish.yml` 与 `packages/collect/src/cache.mjs`，并 grep 了 collect 内的 cache 用法。

先纠正 round 1 的一处说法：collect 的缓存并不是基于 mtime/size，而是 `cache.mjs` 的 `fingerprint()`/`codeFingerprint()`（对脚本源码与输入做 SHA-256）加 24 小时 TTL，并用 `now >= observed` 拒绝未来时间戳（`audit-packages.mjs:119`、`fetch-manifests.mjs:143-144` 都要求 `status === "audited"/"read"` 且 key 命中才复用），所以 round 1 提到的"mtime/size 在 Windows 时间戳精度下的盲区"不适用于这条路径，应当从报告里删掉或改为"缓存以内容哈希为键，无 mtime 盲区"。

CI 侧的证据比预期强：`test.yml` 在 ubuntu / windows / minimum-node(20) 三个 job 上跑 `npm test`，并串起 `scripts/acceptance.mjs`~`acceptance-m5.mjs` 五段验收、`scripts/bench.mjs 20000 100`（p50 > 10 ms 即失败）、`scripts/check-zero-deps.mjs`、SBOM 生成、`rehearse-deploy.mjs` 与自带扫描 `agent-guard.mjs . --fail-on high`；其中 `node -e "import('./packages/guard/test/invariant.mjs')"` 是独立 CI 步骤，说明 round 2 认定的"`invariant.mjs` 不是 `node --test` 用例"是有意设计而非疏漏。另外 windows job 的注释自述历史上"39 个用例在 Windows 上失败"，现改为平台门控——这也印证 `test` 脚本手工枚举目录（漏掉 `packages/inventory`）的做法。`publish.yml` 走 npm Trusted Publishing（OIDC，无 token），且只发 `next` tag、`latest` 需人工 `npm dist-tag add` 提升，并有 tag 与 version 一致性断言。

至此 README/CLI/11 个包/CI/文档五个面都看过且有具体行号证据，下一轮可以开始写 800 字中文报告。

<!-- round 7: fresh, 244 s, cut=False, new conversation=True, refused=False -->
本轮做了两件事：一是把 `docs/` 与 `scripts/` 全量盘点并读了 `docs/verification.md`（540 行）与 `docs/product/four-capabilities.md`，二是定位了之前引用错路径的两个文件。

要点：

- `scripts/` 下确实有 31 个脚本（`acceptance.mjs`、`acceptance-m2..m5.mjs`、`bench.mjs`、`check-zero-deps.mjs`、`sbom.mjs`、`smoke.mjs`、`rehearse-deploy.mjs`、`verify.sh`、`review-criticals.mjs`、`measure-verify.mjs`、`daily-job.sh`、`caddy-append.sh` 等），与 `test.yml` 里引用的路径逐一对得上——round 6 的 CI 结论不是空断言。
- `docs/verification.md` 自带一批实测记录（真实 MCP server 过网关：14 个工具里策略去掉 3 个；bench 从 p50 29.6 ms 降到 1.1 ms 并说明"按 mtime+size 重校验"才是承重部分；claim 抽取 precision 100% / recall 89% / 植入缺陷捕获 88%，且自陈"12 条文本样本太小"），这些是报告里"验证文化"一手的证据；同时它也承认 Docker 镜像构建与 50k 以上规模从未验证。
- 修正 round 4 的一处路径：SARIF 生成在 `packages/policy/src/sarif.mjs`（不在 guard 下）；`packages/pack/` 实际是 `src/pack.mjs` + `src/classes.mjs`。
- `packages/watch/src/watch.mjs`：`appendWatch` 复用了 `history/src/ledger.mjs` 的 `hashOfLine`（避免两套哈希规则漂移，这点做得对），但 `readWatch()` 同样是裸 `JSON.parse(raw[i])` 无 try/catch——与 round 5 指出的 `ledger.mjs` 同一类脆弱点，说明是模式级问题而非单点疏漏。
- `docs/product/four-capabilities.md` 明确记录两个"被测试抓出来才改对"的历史缺陷（`discover` 打印了"不完整"却返回 0；`audit` 聚合把不认识的 verdict 算成 clean），可作为报告中"不变量易破"的佐证，并解释了为何 `exitCodeFor` 这类判定逻辑是这套代码的高危区。

**Round note（round 7）**：本轮补读了 `docs/verification.md`（540 行）与 `docs/product/four-capabilities.md`，并 glob 确认 `scripts/` 下 31 个脚本与 CI 引用完全对应；确认 round 6 的 CI 结论成立，修正了 round 4 对 sarif 路径的记载（实为 `packages/policy/src/sarif.mjs`），并新发现 `packages/watch/src/watch.mjs` 的 `readWatch()` 与 `ledger.mjs` 同样用裸 `JSON.parse` 解析 JSONL（无 try/catch，一行损坏即整链抛错），说明这是模式级而非单点问题。所有素材已齐备，下一轮起可以撰写约 800 字的中文分析报告。

<!-- round 8: closing, 170 s, cut=False, new conversation=False, refused=False -->
# agentgate 代码分析报告

**（仓库：`_ref/repos/agentgate`，`@zhiliangtech/agentgate` v0.6.0，AGPL-3.0，零第三方依赖，Node 20+）**

## 一、项目解决什么问题

它针对的是 MCP 生态的"可审计性"缺口：客户手上既没有一份权威的 MCP 工具清单，也没有办法证明某个"干净"结论是真跑完扫描得到的。项目把这件事收敛成一条硬不变量——**"未测到不等于没有"**：任何读不到、解析不了、没覆盖的情况都必须出现在输出里，并把整体结论降为 `incomplete`（退出码 2），绝不允许静默跳过或退化成 `clean`。对外交付物是三类：证据索引（`data/index.json` + 静态站点）、单项目检查（`check`/`audit`）、以及可追加、可自证的账本（`history`/`watch`）。

## 二、整体架构

架构是"清单 → 证据 → 策略 → 执行"四段式，加一个运行时网关：

- **采集层 collect**：`audit-packages.mjs`/`fetch-manifests.mjs` 取包，`build-index.mjs` 聚合成索引，`cache.mjs` 以内容 SHA-256 为缓存键（`fingerprint`/`codeFingerprint` + 24h TTL，并用 `now >= observed` 拒绝未来时间戳），`execution.mjs`/`provenance.mjs` 记录"哪些扫描器真的跑完了"。
- **检查层 guard**：`engine.mjs` 驱动 `checks/index.mjs` 注册的 9 个检查项（含 `mcp-config.mjs` 的 AG-MCP-001~016 规则），`fs-scan.mjs` 负责遍历，`api.mjs` 对外只复用 `install-hooks` 与 `supply-chain` 两项。
- **策略层 policy**：`policy.mjs` 加载策略、`evaluate.mjs` 产出 verdict（优先级 incomplete > findings > clean）、`sarif.mjs` 输出 SARIF、`framework.mjs` 做 AI-CAIQ 映射。
- **运行时 gateway**：`proxy.mjs` + `decide.mjs`，在真实 MCP server 前面做 `forbiddenTools` 过滤。
- **可信记录 history / watch**：`ledger.mjs` 与 `watch.mjs` 都是"只追加 jsonl + `prev` 指向上一行哈希 + 内容寻址快照"，`--verify` 重算链。
- **交付面**：`service`（HTTP + `limits.mjs` 令牌桶）、`inventory`、`pack`、`mcp/server.mjs`、`action.yml`、Dockerfile/compose，CI 在 ubuntu/windows/minimum-node(20) 三个 job 上跑 `npm test` + 五段 acceptance + bench + zero-deps + SBOM + 部署彩排，发布走 npm Trusted Publishing（OIDC，仅发 `next`，`latest` 需人工提升）。

## 三、代码质量问题（含定位）

1. **`--fail-on` 是空参数**：该 flag 只出现在 `packages/guard/bin/agent-guard.mjs:20,40` 与 `bin/agentgate.mjs:318,638` 的 usage 文本里，`runCheck`/`check` 从不读取它；且存在两个同名分叉实现——`policy/src/evaluate.mjs` 的 `exitCodeFor(result)`（仅 0/1/2）与 `guard/src/engine.mjs` 的 `exitCodeFor(result, failOn)`。
2. **workspaces 名不副实**：根 `package.json` 声明 `"workspaces": ["packages/*"]`，但 13 个包目录只有 `guard`、`verify` 两个有 `package.json`，跨包靠相对路径 import；`scripts.test` 手工枚举目录，确实漏掉了 `packages/inventory`（该包也是唯一零测试、无清单的包）。
3. **静默降级与规范相悖**：`build-index.mjs` 的 `asJson()` 用 try/catch 吞掉 JSON 解析失败（损坏的 `guard.json` 静默变 `unmeasured`），`deriveVerdict` 中 `RANK[threshold] === undefined ? 2 : ...` 对未知 threshold 静默按 medium，而 `docs/spec/policy-v1.md` 明写"unrecognised threshold is an error"（`policy.mjs:29` 确实抛错，此路径不校验）；`policy.mjs:28` 缺字段默认 `high`、`:50` 的 `DEFAULT_POLICY.threshold` 却是 `medium`；`policy/src/sarif.mjs:15` 用 `LEVEL[f.severity] || "warning"` 降级。
4. **自相矛盾的容错**：`guard/src/fs-scan.mjs` 的 `makeReader` 注释强调"读取失败必须响亮报错"并对 >16 MB 抛错，但同文件 `walk()` 用 `try { readdirSync } catch { return }` 静默跳过不可列目录、并用 `if (!entry.isFile()) continue` 跳过符号链接——目录级不可读仍可能整体呈现 clean。
5. **JSONL 解析是模式级脆弱点**：`history/src/ledger.mjs` 的 `readLedger()` 与 `watch/src/watch.mjs` 的 `readWatch()` 都是裸 `JSON.parse`，任意一行损坏即让 `readLedger`/`summarize`/`verifyLedger` 抛异常，与仓库"解析失败降级并报 incomplete"的惯例相反；`appendCapture()` 为取 `prev` 每次全量重读，O(n²)。
6. **策略字段分裂**：`gateway/src/decide.mjs` 只校验 `forbiddenTools`，不校验 `forbiddenServers`/`threshold`。这符合 spec 对两条路径的分工，但一份策略文件在 CI 与运行时各只生效一半，容易误用。
7. **口径不一致**：`collect/src/execution.mjs` 的 `digestOk = !digest || digest.matches !== false` 把"缺 digest"也算 complete，与 README 要求"必须有完整 SHA-256 provenance"不符；`mcp-config.mjs` 的 `PINNED = / @\d/` 过宽（`pkg @alpha` 类判定不严谨）。

## 四、潜在风险

主要风险不在算法而在**一致性**：多处用 `|| 默认值` 消化未知输入，而该项目的全部价值恰恰依赖"未知必须可见"；测试面虽有 52 个 `*.test.mjs`（`gateway/test/proxy.test.mjs` 用 spawn 真实 CLI + `reached.jsonl` 做端到端回归，质量高于平均），但 `inventory`/`verify/check.mjs`/`pack/classes.mjs`/`collect/cache.mjs` 等无同名测试；`docs/verification.md` 自陈 Docker 镜像构建与 50k 以上规模从未实测、Windows 部署测试依赖 bash，多数"已验证"仍来自单机。建议优先修 `--fail-on` 失效与 `asJson` 静默吞错，并把 JSONL 解析统一为"降级 + 报 incomplete"。

**结论**：架构清晰、不变量设计成熟、文档与实测记录异常扎实；主要缺陷集中在 CLI 参数失效、workspaces 空转与若干静默降级路径。

<!-- round 9: polish, 93 s, cut=True, new conversation=False, refused=False -->
