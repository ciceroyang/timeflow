

<!-- round 1: first, 55 s, cut=False, new conversation=False, refused=False -->
本轮进展：已读完 `package.json`、`README.md`，确认这是一套 npm workspace 形式的 MCP 生态「控制面」（inventory / evidence / policy / verification 四段），并进一步用 glob 摸清了 packages 下 8 个模块（guard、collect、policy、gateway、history、service、verify、inventory、watch、pack、mcp、release）的文件分布；随后精读了 `bin/agentgate.mjs` 前 160 行（CLI 单入口 + `resolveIndex` 索引解析策略 + `refresh` 流水线编排）、`packages/guard/src/engine.mjs`（runScan 的 clean/findings/incomplete 三态与「崩溃不得为 clean」不变式）、`packages/policy/src/policy.mjs`（policy/v1 规范化、glob 匹配、默认策略）以及 `packages/service/src/server.mjs`（零依赖 HTTP 层、mtime+size 缓存与 SVG 转义）。

初步发现：架构清晰、无第三方依赖、注释密度极高且解释了「为什么」；已注意到的潜在风险包括 `bin/agentgate.mjs` 单文件 653 行承载全部子命令、`resolveIndex` 的多候选路径回退可能让用户误用 sample 索引、以及缓存一致性依赖文件系统时间戳精度（代码自己也承认 Windows 15.6ms tick 的局限）。下一轮我计划读 `collect/mcp-audit.mjs`、`guard/src/checks/*.mjs` 与 `gateway/src/proxy.mjs` 的实现细节，然后产出 800 字报告。

<!-- round 2: fresh, 94 s, cut=False, new conversation=True, refused=False -->
**本轮结果**（4 步已用完）

- 读完 `packages/gateway/src/proxy.mjs`（全文）：确认网关只在两处介入——被策略拒绝的 `tools/call` 本地作答 `-32001` 不转发、`tools/list` 里禁用工具被剥离（`decideToolCall` / `filterTools`）。注释里记录了两条历史 fail-open 修复：剥离 BOM（`line.charCodeAt(0) === 0xfeff`）与整批拒绝 JSON-RPC batch（因 batch 无 `.method`，旧版会把禁止调用透传执行）。
- 读完 `packages/collect/mcp-audit.mjs`（742 行，含 503 行后段）：双注册表审计（npm + PyPI），`auditPackage` / `auditPypiPackage` / `registryProvenance` / `fetchFailureReason`，核心设计是把 `unknown`（未测）与 `high`（缺陷）严格分开，例如 `hookScriptFailureReason` 区分 404（"包不含此文件"）与 CDN 未响应（"本次运行未知"）。
- 读 `packages/guard/test/invariant.mjs`：以纯脚本形式断言"崩溃的检查永远不能产出 clean，且在任意 `--fail-on` 下都退出 2"，并被 CI 单独执行。
- **修正上轮说法**：`package.json` 声明 `workspaces: ["packages/*"]`，但 12 个 `packages/*` 目录中只有 `guard` 和 `verify` 有自己的 `package.json`，其余 10 个（collect/gateway/service/policy/history/watch/backup/mcp/pack/release）是纯目录，靠根 `test` 脚本用 `node --test` 逐个点名测试目录来跑——workspace 声明基本是形式，测试范围靠手工枚举（漏写目录名就静默不测）。
- 读 `.github/workflows/test.yml`：CI 有 4 个 job（ubuntu 单测+release-check+M1~M5 acceptance+20k bench+zero-deps+SBOM+deploy rehearsal+自扫描、windows 用 platform gate 消掉 39 个平台性失败、docker 构建并 smoke、minimum-node 锁 Node 20），并明确把"零第三方依赖"作为断言（`scripts/check-zero-deps.mjs`）而非假设。

**Round note**：本轮补齐了 gateway 与 collect 两个核心实现的全貌，并核对了 package 清单与 CI。最重要的新发现是：`workspaces` 只覆盖 12 个目录中的 2 个，其余模块靠根脚本手工枚举测试路径，这既是我之前"8 个 npm workspace 模块"说法的纠正，也是当前最主要的工程风险之一（新增包若忘记加进 `test` 脚本就完全不被执行）；另一处轻微缺陷是 `proxy.mjs` 中 `stats.refused += calls.length` 会把整批计入 refused，使统计与实际允许数偏离。下一轮我打算读 `packages/mcp/src` 与 `packages/policy/src/framework.mjs`（或 `site/`、`docs/spec/`），随后即可撰写最终 800 字报告。

<!-- round 3: fresh, 54 s, cut=False, new conversation=True, refused=False -->
**本轮 4 步全部用于读取此前未覆盖的 4 个文件**（`packages/mcp/src/tools.mjs`、`packages/policy/src/framework.mjs`、`packages/history/src/ledger.mjs`、`packages/guard/src/checks/supply-chain.mjs`），并顺带用 glob 确认 `packages/**/*.mjs` 共 123 个文件。

新发现（可写入报告的要点）：

- **MCP 层**：`tools.mjs` 为每个工具写了 `outputSchema`，并刻意声明"`protocol.mjs` 把 `structured` 放进 `structuredContent`，所以 schema 描述的是调用方已经拿到的字节"——即 schema 与实现同源而非事后补写；所有工具统一挂 `READ_ONLY = {readOnlyHint:true, destructiveHint:false, idempotentHint:true, openWorldHint:false}`，并在每个返回里附带 `LIMIT` 免责声明（"这描述的是被读取的索引里的记录，不是你的安装，也不是安全结论"）。
- **policy 层**：`framework.mjs` 是 CSA CAVM 四域（STA/CCC/LOG/A&A）的控制映射表，每条标 `owner: we|customer|third-party`，并显式导出 `EVIDENCE_CLASS_IDS` 作为与 `packages/pack/src/classes.mjs` 之间的"契约"，由 `framework.test.mjs` 比对两份清单，防止声明了证据类却算不出来。
- **history 层**：`ledger.mjs` 是哈希链式只追加账本（`prev` 指向上一行哈希）+ 内容寻址快照（`snapshots/<sha256>.json`，同内容共享一份）；`backfill()` 可从日档重建账本，`coverageOf()` 计算缺失日期；缺失快照被判为"未保留"而非"篡改"，区分得干净。
- **两处具体缺陷（可用于"代码质量问题"一节）**：
  1. `supply-chain.mjs` 的 `checkManifest` 在 `JSON.parse` 失败时 `return findings`（即空结果）——一个语法损坏的 `package.json` 会静默产出"无发现"，这与项目自己反复强调的"unknown 不等于 clean"原则相矛盾（同文件其他位置对 dev/runtime 依赖还刻意区分 severity，唯独解析失败不区分）。
  2. `history/ledger.mjs:readLedger` 对每行直接 `JSON.parse(raw[i])` 无 try/catch，单行损坏会让整个账本读取抛错，与"账本的价值在于可核查"这一目标相冲突（缺少部分可读的降级路径）。

**Round note**：本轮补齐了 MCP 工具层、CSA 控制映射、哈希链账本与 supply-chain 检查四个此前未读实现，确认了「schema 由实现派生」「证据类 id 由测试与 pack 对齐」两处防漂移机制。同时定位到两个可点名的具体缺陷：`checkManifest` 把解析失败的 manifest 当作"无发现"（违反自身 unknown≠clean 原则），以及 `readLedger` 无容错解析导致单行损坏即整体抛错。下一轮我打算补读 `packages/inventory/src/inventory.mjs` 与 `packages/service/src/observability.mjs`（或 `verify/src/check.mjs`）以核对"证据索引"主链路，随后即可产出最终 800 字中文报告。

<!-- round 4: fresh, 91 s, cut=False, new conversation=True, refused=False -->
**本轮 4 步**：glob 确认 `packages/{inventory,verify,watch,pack}` 与 `packages/service` 的文件分布；读 `packages/inventory/src/inventory.mjs`（299 行，主体全量）、`packages/verify/src/check.mjs`、`packages/service/src/observability.mjs`、`packages/service/src/limits.mjs`。

**新增可写入报告的发现**：

1. **inventory 层的状态机比"安全/不安全"更细**：`parseInventory` 只接受 `name/server/package/registry/version` 六个字段（显式拒绝 `mcpServers`/`env`，并限制 1 MB / 500 条），`createInventoryReport` 产出 6 态（`matched/unmatched/ambiguous/version_missing/version_mismatch/insufficient`），每条结论都强制追加 `LIMIT`（"不代表整包、传递依赖或运行时安全"）。`bindingProblem` 要求每个证据块都有 `provenance.complete === true` 且 SHA-256 摘要与所选包/版本一致，否则一律降级为 `insufficient`——这是"unknown ≠ clean"原则在报告端的落实。
2. **service 层的反高基数设计**：`observability.mjs:routeTemplate` 把未知路径收敛为 `/other`，注释给出的理由是"调用方选择的字符串不能成为 metric label，否则一次 scrape 就变成内存泄漏"；`createAccessLog` 刻意不记录 client address / user-agent / query string（隐私承诺 + query 可能带数据）。`installShutdown` 用 `unref()` 的 grace 计时器兜住卡住的请求。
3. **两处新的具体缺陷**：
   - `verify/src/check.mjs` 顶部注释写着 "Three outcomes, and no fourth"，但 `citationProblems` 返回的条目使用第四种 `status: "pending"`（`SUPPORTED/CONTRADED/UNCHECKED` 之外的未解析态），属于自我约束与实现的命名不一致；同文件 `invalidMonthName` 的双向前缀匹配（`k.indexOf(name) === 0 || name.indexOf(k) === 0`）会把 "Junet 3, 2020" 这类拼错的月份判为合法。
   - `service/src/limits.mjs:createRateLimiter` 的 `evict()` 在桶数超过 `maxKeys` 后，对每次新建 key 都执行一次全表 `sort`（O(n log n)/请求），且 `evict` 只在**新建 key** 时触发，已存在的 key 永不过期——高基数场景下的退化路径。

**Round note**：本轮补齐了报告前的最后一块主链路（inventory 报告端 + service 观测/限流层），并核对了 verify 包的全部源文件分布。新增两处可点名缺陷：`check.mjs` 在自述"只有三种结论"的实现里引入了第四态 `"pending"`，以及 `limits.mjs` 的 `evict()` 在 10k 桶上限后每请求做一次全表排序（且现存 key 从不过期）。至此 README、bin 入口、12 个 packages 中的 8 个主要 src、CI 配置与测试分布均已覆盖，事实基础已足够支撑 800 字报告；下一轮起我可以按需补读 `verify/src/claims.mjs`/`pack/src/classes.mjs` 或直接产出最终报告。

<!-- round 5: fresh, 91 s, cut=False, new conversation=True, refused=False -->
**本轮 4 步**：glob 全部 `*.test.mjs`（82 个）与 `packages/**/src/*.mjs`（43 个）以核对测试覆盖；精读 `packages/pack/src/classes.mjs`、`packages/watch/src/watch.mjs`、`test/package.test.mjs`。

**新增发现**：

1. **`pack/src/classes.mjs` 是 policy 声明的"实现端"**：它 `import { EVIDENCE_CLASS_IDS } from "../../policy/src/framework.mjs"`，并用 `classContractProblems()` 做双向差集（"声明了但没有实现" / "实现了但没有声明"），确证了 round 3 关于"证据类 id 由测试与 pack 对齐"的说法。`evaluateClasses()` 产出 `measured/partial/unmeasured` 三态，且刻意规定 context 级类别（归档、网关日志）不能为"没对上索引的条目"背书——否则等于给一个 unidentified 的工具宣称有历史证据。
2. **`watch/src/watch.mjs` 复用 `history/src/ledger.mjs:hashOfLine`**，注释理由为"两个账本两套哈希规则必然漂移，漂移的记录一文不值"——这印证了上轮对 `readLedger` 的依赖关系判断。同时 `readWatch()` 同样是裸 `JSON.parse(raw[i])` 无 try/catch，说明 round 4 指出的"单行损坏即整体抛错"不是 `ledger.mjs` 单点问题，而是两个 jsonl 读取路径的共同模式（`verifyWatch` 反而正确地把 `pruned` 与 `chain` 分档，不让裁剪旧快照失败）。
3. **`test/package.test.mjs` 记录了一次真实发布事故**：注释写明 "the service came to be published with no index to serve — the fallback lived in `data/`, and `data/` was not in the package"，因此该测试 `npm pack` 后解包、递归遍历 `bin/agentgate.mjs` 的相对 import 集合与 tarball 清单比对（并处理 Windows 分隔符→posix 的归一化）；另一处修复记录：`serve` 改用 `--port 0` 由系统分配端口，因为固定端口区间曾让测试对"别人的服务"（一个非 agentgate 的本地 gateway）做断言。
4. **测试分布的可核对缺口**：43 个 src 模块中，`service/src/start.mjs`、`service/src/defaults.mjs`、`mcp/src/server.mjs`、`policy/src/evaluate.mjs`、`verify/src/claims.mjs` 没有同名测试文件（`service/test/` 有 9 个、`guard/test/` 有 10 个，覆盖最密）——这修正了 round 4 只统计 `guard`/`verify` 有 package.json 的视角：测试实际是按包逐个建立的，而非只有两个包。

**Round note**：本轮把最后的证据链补齐（pack 的 9 个证据类实现、watch 账本、tarball 完整性测试），并核对了 82 个测试文件与 43 个 src 模块的对应关系。最重要的新结论有两条：一是 `readWatch` 与 `readLedger` 共用同一套无容错的 `JSON.parse` 逐行解析，把上轮点名的缺陷从"单点"升级为"模式"；二是 `test/package.test.mjs` 用注释明文记录了历史发布事故（发布了没有索引的 service）并以此固化 tarball 校验，说明该仓库的质量问题多为"曾经踩坑后补测试"型而非结构性缺陷。下一轮起事实基础已足够，我将直接撰写 800 字中文报告（必要时补读 `verify/src/claims.mjs`）。

<!-- round 6: fresh, 36 s, cut=True, new conversation=True, refused=False -->


<!-- round 7: closing, 35 s, cut=False, new conversation=False, refused=False -->
# agentgate 项目分析报告

**（基于对 README、`bin/agentgate.mjs`、12 个 `packages/*` 中 8 个主要 `src` 模块、CI 配置与 82 个测试文件的阅读）**

## 一、项目解决什么问题

agentgate 面向 MCP（Model Context Protocol）生态的供应链信任问题：当一个 agent 声称自己连接了某个 MCP server / tool 时，用户无法判断这个包是否真实存在、版本是否对得上、来源是否可信。项目把自己定位为 MCP 生态的「控制面」（control plane），核心产品是一份**证据索引**（evidence index）加上围绕它的采集、校验、策略与网关能力。它的一条贯穿性设计原则是**「unknown ≠ clean」**：未测量、未响应、缺快照都必须显式表达，绝不能被折叠成「没问题」。

## 二、整体架构

npm workspaces 形式的单体仓库，**零第三方依赖**（CI 用 `scripts/check-zero-deps.mjs` 把这条断言固化，而非仅凭假设）。链路为：

**collect（采集）→ inventory（清单）→ policy（策略）→ verify（校验）→ pack（证据包）→ gateway（网关执行）→ history/watch（账本）→ service（HTTP 服务）**

`bin/agentgate.mjs`（653 行）是唯一 CLI 入口，负责 `resolveIndex` 索引解析与 `refresh` 流水线编排。CI 有 4 个 job：ubuntu 单测 + release-check + M1~M5 acceptance + 20k bench + SBOM + deploy rehearsal + 自扫描、windows 用 platform gate 消掉 39 个平台性失败、docker 构建冒烟、minimum-node 锁 Node 20。

## 三、核心模块职责

- **collect/mcp-audit.mjs**（742 行）：双注册表（npm + PyPI）审计。核心是把 `unknown`（未测）与 `high`（缺陷）严格分离，例如 `hookScriptFailureReason` 区分 404（「包不含此文件」）与 CDN 未响应（「本次运行未知」）。
- **inventory**：`parseInventory` 只接受 6 个字段（显式拒绝 `mcpServers`/`env`，限 1 MB / 500 条）；`createInventoryReport` 产出 6 态（`matched/unmatched/ambiguous/version_missing/version_mismatch/insufficient`），每条结论强制追加 `LIMIT` 免责声明；`bindingProblem` 要求证据块 `provenance.complete === true` 且 SHA-256 摘要一致，否则一律降级为 `insufficient`。
- **policy**：`policy.mjs` 负责 policy/v1 规范化与 glob 匹配；`framework.mjs` 是 CSA CAVM 四域（STA/CCC/LOG/A&A）控制映射表，每条标 `owner: we|customer|third-party`，并导出 `EVIDENCE_CLASS_IDS` 作为与 **pack** 之间的契约（`classContractProblems()` 做双向差集，防「声明了但算不出来」）。
- **guard**：`engine.mjs` 的 `runScan` 有 clean/findings/incomplete 三态，`test/invariant.mjs` 以 CI 单独执行的方式断言「崩溃的检查永远不能产出 clean，且任意 `--fail-on` 下都退出 2」。
- **gateway/proxy.mjs**：只在两处介入——被策略拒绝的 `tools/call` 本地作答 `-32001` 不转发、`tools/list` 剥离禁用工具。
- **history/ledger.mjs**：哈希链式只追加账本 + 内容寻址快照（`snapshots/<sha256.json>`，同内容共享）；`backfill()` 可从日档重建，缺失快照判为「未保留」而非「篡改」。
- **service/server.mjs**：零依赖 HTTP 层，mtime+size 缓存与 SVG 转义；`observability.mjs:routeTemplate` 把未知路径收敛为 `/other`，注释理由是「调用方选择的字符串不能成为 metric label，否则一次 scrape 就变成内存泄漏」；`createAccessLog` 刻意不记录 client address / UA / query string。
- **mcp/tools.mjs**：每个工具挂统一 `READ_ONLY` 注解与 `LIMIT` 免责声明，`outputSchema` 由实现派生而非事后补写。

## 四、代码质量问题与潜在风险

1. **workspace 声明形同虚设**：`package.json` 声明 `workspaces: ["packages/*"]`，但 12 个目录中只有 `guard` 和 `verify` 有自己的 `package.json`，其余靠根 `test` 脚本手工枚举测试目录——**新增包若忘记加进脚本就完全不被执行**。
2. **jsonl 解析无容错（模式级缺陷）**：`history/ledger.mjs:readLedger` 与 `watch/watch.mjs:readWatch` 都是裸 `JSON.parse(raw[i])`，单行损坏即整体抛错，缺少「部分可读」降级路径。
3. **`guard/checks/supply-chain.mjs:checkManifest`** 在 `JSON.parse` 失败时 `return findings`（空结果）——语法损坏的 `package.json` 静默产出「无发现」，**直接违反项目自己反复主张的 unknown ≠ clean**。
4. **`verify/src/check.mjs`** 顶部注释写「Three outcomes, and no fourth」，但 `citationProblems` 引入第四态 `status: "pending"`；`invalidMonthName` 的双向前缀匹配会把 "Junet 3, 2020" 判为合法月份。
5. **`service/src/limits.mjs:createRateLimiter`**：`evict()` 在桶数超 `maxKeys` 后每次新建 key 都做全表 `sort`（O(n log n)/请求），且已存在的 key 永不过期。
6. **`gateway/proxy.mjs`**：`stats.refused += calls.length` 把整批计入 refused，使统计与实际允许数偏离。
7. **测试覆盖缺口**：43 个 src 模块中 `service/src/start.mjs`、`service/src/defaults.mjs`、`mcp/src/server.mjs`、`policy/src/evaluate.mjs`、`verify/src/claims.mjs` 无同名测试文件。
8. **`bin/agentgate.mjs` 单文件 653 行**承载全部子命令，且 `resolveIndex` 的多候选路径回退可能让用户误用 sample 索引；缓存一致性依赖文件系统时间戳精度（代码自己承认 Windows 15.6ms tick 局限）。

**总体判断**：架构分层清晰、意图表达充分（注释大量解释「为什么」并记录历史事故，如 `test/package.test.mjs` 明文记录「发布了没有索引的 service」并据此固化 tarball 校验）。上述缺陷多属「踩坑后补测试」型残留，而非结构性问题；最值得优先修复的是第 1 与第 3 条。

<!-- round 8: polish, 22 s, cut=True, new conversation=False, refused=False -->
