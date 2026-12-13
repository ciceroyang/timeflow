

<!-- round 1: first, 114 s, cut=False, new conversation=False, refused=False -->
已读完 README、根 `package.json`、`bin/agentgate.mjs` 入口，以及 `guard/src/engine.mjs`、`policy/src/evaluate.mjs`、`gateway/src/proxy.mjs`、`service/src/server.mjs` 四个核心模块。已确认项目定位是「Agent/MCP 工具的控制面」：inventory→evidence→policy→runtime 四层，核心不变量是 `clean` 只在所有检查真正跑完时才产出（`verdict` 三态 clean/findings/incomplete，exit 0/1/2）。下一轮计划补看 `collect`（census/build-index）、`guard/src/checks/*` 具体规则实现、`mcp`/`pack`/`watch` 与测试目录，以核实实现质量与 README 声明是否一致。

<!-- round 2: resume, 156 s, cut=False, new conversation=False, refused=False -->
本轮读了 `guard/src/checks/index.mjs`（确认 9 个 check 与 README 一致）、`collect/src/execution.mjs`、`guard/test/invariant.mjs`、`policy/src/policy.mjs`、`guard/src/checks/mcp-config.mjs`、`mcp/src/tools.mjs` 前 90 行、`guard/src/fs-scan.mjs`。

具体发现（可写进报告）：
- `policy.mjs` 里 `DEFAULT_POLICY_DOC.threshold = "medium"`，而 README 示例与文档语气用 `high`；且 `DEFAULT_POLICY_DOC` 缺 `required.scanners`（靠 `asArray` 兜底）。
- 严重度词汇表被复制三份：`engine.mjs` 的 `ORDER`、`policy.mjs` 的 `RANK`、`execution.mjs` 的 `SEVERITIES`，而 `mcp/src/tools.mjs` 又用了含 `"unknown"` 的第四套列表。
- 两个同名 `exitCodeFor` 签名不同（`engine.mjs` 带 `failOn`，`policy/evaluate.mjs` 不带）。
- `fs-scan.walk()` 默认 `maxFiles: 2000` 且截断时不上报，与「测不到就不能叫 clean」的核心不变量相冲突（`runScan` 只把抛错的 check 计入 `checksFailed`，不检测 walk 截断）。

下一轮计划：读 `collect/scripts/build-index.mjs` 与 `collect/src/coverage.mjs`，并抽查 `packages/guard/test/checks.test.mjs`、`packages/service/test/*`，核实测试覆盖面（例如是否有针对 walk 截断、缓存失效的测试）。

<!-- round 3: resume, 147 s, cut=False, new conversation=False, refused=False -->
本轮补读了 `collect/src/coverage.mjs`、`collect/scripts/build-index.mjs`（全文）、`guard/test/checks.test.mjs`、`service/test/server.test.mjs`、`gateway/src/decide.mjs`、`test/governance.test.mjs`。

新增可写进报告的具体结论：
- `build-index.mjs` 里 `deriveVerdict()` 明确把 `unknown` 及任何未登记严重度判为 `incomplete`（注释记录了「32 条被误判为 clean」「871 条 findings 被误降级为 incomplete」两次真实事故），`aggregateVerdict()` 只对 `clean` 施加 `canBeClean(execution)` 闸门——注释说明这是刻意把闸门放在「结论」而非「证据」上。
- 重复输入的处理：`guardByPackage`/`repoBySlug` 遇到重复键时替换成 `{status:"duplicate-results", findings:[]}`，从而降级为 unmeasured 而不是任选一条。
- `coverage.mjs` 的 `computeCoverage()` 复用 `execution.mjs` 的 `componentComplete`，并把自相矛盾记录（`verdictIncompleteButComplete`、`problems`）单独报告而非抹平。
- `gateway/src/decide.mjs` 只校验 `policy.forbiddenTools`（复用 `matchesServer`），不做服务器身份校验。
- 测试面：根目录 33 个 test 文件 + 各包 test；`test/governance.test.mjs` 是「文档即代码」断言（spec 必须声明 stability、CHANGELOG 与 upgrade.md 版本集合必须完全相等）——属于脆弱型断言，值得在风险里提一句。

下一步：核对 `service/src/server.mjs` 的 `/v1/index/summary` 是否复用 `computeCoverage()`（coverage.mjs 注释声称 CLI 与 MCP 共用一处实现，若 service 另有实现即为重复计数风险）。

<!-- round 4: fresh, 186 s, cut=False, new conversation=True, refused=False -->
本轮为核对 round 3 留下的疑问并补看未读模块，做了 4 步：全局 grep `computeCoverage`、glob 全部 `packages/**/*.mjs`、尝试读 `packages/service/src/cache.mjs`（不存在）、读 `packages/watch/src/watch.mjs` 全文。

核对结果：
- `computeCoverage` 的**唯一实现**在 `packages/collect/src/coverage.mjs:26`，被 `packages/mcp/src/tools.mjs:17` 和 `scripts/coverage-stats.mjs:16` 两处 import（后者第 25 行只是 re-export 的兼容壳，并配 `test/coverage-stats.test.mjs`）。`packages/service/src/server.mjs` **不在** import 列表内 → MCP 与 CLI 确实共用一处计数，service 侧另有自己的汇总路径，不存在「两套计数」但也不存在 service 复用 coverage。
- `packages/service/src/` 只有 limits/defaults/healthcheck/alert/observability/start/server 七个源文件，却有 `test/cache.test.mjs` → 缓存逻辑内联在 `server.mjs` 内，未按模块拆出（与其他包「一源文件一测试」的惯例不一致，属结构不一致）。
- `watch.mjs` 通过深相对路径 `import { hashOfLine } from "../../history/src/ledger.mjs"` 复用 history 的链式哈希原语（注释明确说明「两个 ledger 两套哈希规则必然漂移」），但这也让 watch 直接依赖 history 内部实现；`webhookPayload` 对未知 format 抛**中文**错误消息，而其余包普遍用英文消息（错误文案风格不统一）。
- `watch.mjs` 的 `readWatch()` 对 `watch.jsonl` 每行直接 `JSON.parse`，无 try/catch：任一行损坏即整个读取抛出，而 `verifyWatch()` 却能把问题逐行报告——同一文件两种容错标准，值得列入风险清单。

round note：本轮确认了「索引计数只有一处实现、被 CLI 脚本与 MCP 工具共用，service 未复用」，解决了上一轮遗留疑问；同时发现 `packages/service/test/cache.test.mjs` 没有对应的 `src/cache.mjs`（缓存逻辑内联在 server.mjs），以及 `watch.mjs` 里 `readWatch` 无容错解析、深相对路径跨包依赖、中英文错误消息混用三处代码质量问题。剩余时间计划抽查 `guard/src/api.mjs` 与 `service/src/server.mjs` 的职责重叠，随后即可撰写最终中文报告。

<!-- round 5: resume, 157 s, cut=False, new conversation=False, refused=False -->
本轮读了 4 个此前未读的源文件：`packages/guard/src/api.mjs`、`packages/service/src/limits.mjs`、`packages/verify/src/claims.mjs`、`packages/inventory/src/inventory.mjs`（前 295 行）。

新增可写进报告的具体结论：

- **`guard/src/api.mjs` 只有 10 行**，导出 `manifestFindings(text, rel)`，直接 `installHookFindings(...).concat(supplyChainFindings(...))`。这条路径**绕过了 `engine.mjs` 的 `runScan`/verdict 三态与 `checksFailed` 记账**：同一批规则因此有两种取用方式（走 engine 有 clean/findings/incomplete 判定，走 api 只有一堆 finding 而无「是否跑完」的概念）。这正好与 round 2/3 反复出现的「不变量只在一处实现才可靠」主题相冲突，值得在风险里点名。
- **`service/src/limits.mjs`**：`createRateLimiter()` 的 `evict()` 在每次插入新 key 且超过 `maxKeys` 时做**全表 O(n) 扫描 + 排序**；且过期桶只在「新增 key」时清理，已有 key 永不回收（`idleMs` 对热 key 形同无效）。注释本身很诚实地承认「Caddy 之后所有请求都来自 127.0.0.1，per-address 桶实际等价于一个全局限流桶」。`securityHeaders()` 只给 `x-content-type-options`/`referrer-policy`/`cache-control`，无 HSTS/CSP（与 README 的 web 定位有关，可作为待改进项）。
- **`inventory.mjs`（inventory 包，即 README 的 inventory 层实现）**：`MAX_BYTES = 1024*1024`、`MAX_ENTRIES = 500` 两处硬编码，且「A single inventory can contain at most 500 tools.」这条字符串在 `parseInventory` 与 `createInventoryReport` 各写一次（未提取常量）。更重要的是 `bindingProblem()` 里再次实现了「`status==='clean' && findings.length>0`（或反向）即为矛盾」「verdict 不在 `['clean','findings','incomplete']` 内即 incomplete」这两条判定——与 `collect/src/build-index.mjs:deriveVerdict` 和 `collect/src/coverage.mjs` 构成**同一不变量的第三份实现**，进一步印证 round 2 记下的「严重度/判定词汇表被复制多份」问题，并把它扩展到「矛盾检测逻辑」层面。
- **`verify/src/claims.mjs`**：正则抽取「可核查断言」。`NUMBER = /\b\d+(?:\.\d+)?\s*(?:%|percent|万|亿|...)?/` 的单位部分是可选的，因此**任意裸数字**都会命中 `number`，`extractClaims` 会把大量非断言句子计入（过度匹配）；`URL` 字符类 `[^\s)\]}>,,"'。、!?!?;:]` 依赖全角标点，跨语言文档（无中文标点时）行为不一致。`splitSentences` 用变长后行 `(?<=...)`，仅 Node ≥ 9 支持——与 `package.json`  engines 未声明版本形成隐性耦合。

round note：本轮补齐了 guard 的对外 API（`api.mjs` 绕过 engine 的 verdict 机制）、service 的自限流实现（O(n) eviction、缺 HSTS/CSP）与 inventory 包主体（发现「矛盾检测」在 build-index / coverage / inventory 三处各写一份）。下一轮计划读完 `inventory.mjs` 剩余 4 行与 `inventory/src/report.mjs`，确认 `summary` 字段结构与 `watch.mjs` 读取的 `report.summary.matched` 是否一致，随后即可撰写最终中文报告。

<!-- round 6: resume, 114 s, cut=True, new conversation=False, refused=False -->


<!-- round 7: closing, 123 s, cut=False, new conversation=False, refused=False -->
# AgentGate 代码分析报告

（分析范围：`_ref/repos/agentgate` 全仓只读浏览，覆盖 README、`bin/agentgate.mjs`、`packages/{collect,guard,policy,gateway,service,mcp,inventory,watch,verify,history}` 主要源文件与 33 个根测试文件中的抽样。）

## 一、项目解决的问题

AgentGate 面向「如何向第三方证明某个 AI Agent / MCP 工具是被真正检查过的」这一治理需求。它不做安全扫描器本身，而是把外部扫描器（scanner）产出的证据（evidence）收集、登记、判定，再对外产出一份**可核查**的合规结论。核心不变量贯穿全仓：只有当所有必需检查真正跑完时才能给出 `clean`；`verdict` 为 `clean / findings / incomplete` 三态，退出码 `0/1/2`。README 明确否认知悉即认证，报告中反复注入「结论只覆盖列出的已检查材料，不代表整包、传递依赖或运行时安全」这类限界声明。

## 二、整体架构

项目是纯 Node ESM 单仓多包（`packages/*`），无第三方运行时依赖，按数据流分层：

1. **collect（证据索引层）**：`scripts/build-index.mjs` 汇总各包结果，`src/execution.mjs` 记录「哪些扫描器跑过」，`src/coverage.mjs` 计算覆盖率。
2. **guard（规则检测层）**：`src/engine.mjs` + `src/checks/index.mjs`（9 个 check）+ `src/fs-scan.mjs`、`src/discover.mjs`。
3. **policy（策略判定层）**：`src/policy.mjs` 定义策略文档，`src/evaluate.mjs` 判定，另有 `sarif.mjs` / `html-report.mjs` / `framework.mjs` 输出。
4. **gateway（运行时闸门）**：`src/proxy.mjs` 代理 MCP 调用，`src/decide.mjs` 依据 `policy.forbiddenTools` 放行。
5. **service（对外服务）**：`src/server.mjs` 提供 `/v1/index/summary` 等接口，配 `limits.mjs` 自限流与 `securityHeaders()`。
6. **inventory / watch / history**：面向客户的清单-证据匹配、变更归档与哈希链账本。
7. **mcp**：`src/tools.mjs` / `protocol.mjs` 把上述能力以 MCP 工具形式暴露。

## 三、核心模块职责

- `build-index.mjs:deriveVerdict()` 把 `unknown` 及任何未登记严重度判为 `incomplete`，代码注释记录了两次真实事故（32 条被误判 clean、871 条 findings 被误降级）；`aggregateVerdict()` 刻意只把 `canBeClean(execution)` 闸门施加在「结论」而非「证据」上。重复输入统一降级为 `{status:"duplicate-results"}` 而非任选一条。
- `guard/engine.mjs` 统一调度 checks，`runScan` 把抛错的 check 计入 `checksFailed`。
- `policy/policy.mjs` + `evaluate.mjs` 负责阈值与 fail 判定。
- `gateway/decide.mjs` 仅校验 `policy.forbiddenTools`（复用 `matchesServer`），**不做服务器身份校验**。
- `collect/coverage.mjs` 复用 `execution.mjs:componentComplete`，并把 `verdictIncompleteButComplete` 这类自相矛盾记录单独报告而不抹平。
- `history/ledger.mjs` 与 `watch/watch.mjs` 共用 `hashOfLine`，各自维护 append-only JSONL + 内容寻址快照（`snapshots/<sha256>.json`）。

## 四、代码质量问题与潜在风险

1. **词汇表与判定逻辑重复**：严重度列表在 `engine.mjs:ORDER`、`policy.mjs:RANK`、`execution.mjs:SEVERITIES` 各写一份，`mcp/src/tools.mjs` 又用含 `"unknown"` 的第四套；「clean 与 findings 不得矛盾」的判定也在 `build-index.mjs`、`coverage.mjs`、`inventory.mjs:bindingProblem()` 三处各实现一次。任何一处漂移都会静默改变结论。
2. **`fs-scan.walk()` 默认 `maxFiles: 2000` 且截断不上报**，`runScan` 只把抛错的 check 计入 `checksFailed`，与「测不到就不能叫 clean」的核心不变量直接冲突。
3. **默认值与文档不一致**：`policy.mjs` 的 `DEFAULT_POLICY_DOC.threshold = "medium"`，而 README 示例用 `high`；同一文档缺 `required.scanners`，仅靠 `asArray` 兜底。
4. **API 面重复**：`guard/src/api.mjs:manifestFindings()` 只拼接 install-hooks 与 supply-chain 的 findings，**绕过 engine 的 verdict 记账**，同一规则存在两条语义不同的出口；另有同名 `exitCodeFor` 在 `engine.mjs`（带 `failOn`）与 `policy/evaluate.mjs`（不带）签名不同。
5. **健壮性**：`watch.mjs:readWatch()` 与 `ledger.mjs:readLedger()` 对每行裸调 `JSON.parse`，任一行损坏即整体抛出，而 `verifyWatch()` 却能逐行报告问题——同文件两种容错标准。`service/src/limits.mjs:createRateLimiter()` 的 `evict()` 为 O(n) 全表扫描排序，且过期桶仅在新增 key 时清理。`securityHeaders()` 未含 HSTS/CSP。
6. **结构一致性**：`packages/service` 存在 `test/cache.test.mjs` 却无 `src/cache.mjs`（缓存逻辑内联于 `server.mjs`），与「一源文件一测试」的包内惯例不符；`watch.mjs` 通过深相对路径 `../../history/src/ledger.mjs` 直接依赖另一包内部实现。
7. **测试面**：根目录 33 个 test 加各包 test，覆盖面广；但 `test/governance.test.mjs` 属「文档即代码」强断言（spec 必须声明 stability、CHANGELOG 与 upgrade.md 版本集合须完全相等），脆弱且易造成无关失败；未见针对 `walk()` 截断场景的测试。

**总体评价**：架构分层清晰、无外部依赖、注释质量高且诚实记录了历史事故，工程成熟度较好；主要风险集中在**同一不变量的多处重复实现**与**扫描截断未被记账**两点，建议抽取共享词汇表/判定函数，并让 `walk()` 截断参与 `checksFailed` 计算。

<!-- round 8: polish, 112 s, cut=False, new conversation=False, refused=False -->
# AgentGate 代码分析报告

（依据：本会话对 `_ref/repos/agentgate` 的只读通读——README、根 `package.json`、`bin/agentgate.mjs`，`packages/{collect,guard,policy,gateway,service,mcp,inventory,watch,verify,history,backup,pack,release}` 主要源文件，以及 33 个根测试文件的抽样。）

## 一、项目解决的问题

AgentGate 不实现安全扫描器，而是做 **Agent / MCP 工具的「控制面」**：把外部 scanner 产出的证据收集、登记、判定，再对外产出可核查的合规结论。全仓贯彻一条核心不变量——**只有全部必需检查真正跑完才允许给出 `clean`**；`verdict` 为 `clean / findings / incomplete` 三态，对应退出码 `0 / 1 / 2`。输出侧反复注入限界声明（如 `inventory.mjs` 的 `LIMIT_ZH`：「结论只覆盖列出的已检查材料，不代表整包、传递依赖或运行时安全」），刻意区分「有证据」与「被认证」。

## 二、整体架构

纯 Node ESM 单仓多包（`packages/*`），**零第三方运行时依赖**，按数据流分层：

| 层 | 包 | 职责 |
|---|---|---|
| 证据索引 | `collect` | 汇总 scanner 结果、构建索引、记录执行覆盖 |
| 规则检测 | `guard` | 9 个 check + 引擎调度 + 文件系统扫描/发现 |
| 策略判定 | `policy` | 策略文档、评估、SARIF/HTML 报告 |
| 运行时闸门 | `gateway` | MCP 代理与放行决策 |
| 对外服务 | `service` | HTTP 接口、限流、健康检查、告警、指标 |
| 客户面 | `inventory` / `watch` / `history` | 清单-证据匹配、变更归档、哈希链账本 |
| 接口封装 | `mcp` | 把上述能力以 MCP 工具暴露 |

## 三、核心模块职责

- **`collect/scripts/build-index.mjs`**：`deriveVerdict()` 把 `unknown` 及任何未登记严重度判为 `incomplete`（注释记录两次真实事故：32 条被误判 clean、871 条 findings 被误降级）；`aggregateVerdict()` 刻意只把 `canBeClean(execution)` 闸门施加在「结论」而非「证据」上；重复输入统一降级为 `{status:"duplicate-results", findings:[]}`，不任选一条。
- **`collect/src/coverage.mjs`**：`computeCoverage()` 复用 `execution.mjs:componentComplete`，并把 `verdictIncompleteButComplete` 等自相矛盾记录单独报告而不抹平。经 grep 核实该函数为**唯一实现**，被 `mcp/src/tools.mjs:17` 与 `scripts/coverage-stats.mjs:16` 共用（后者仅为 re-export 兼容壳）；`service` 侧未复用，走自己的汇总路径。
- **`guard`**：`engine.mjs` 调度 `checks/index.mjs`（9 个 check，与 README 一致），`runScan` 把抛错的 check 计入 `checksFailed`；`fs-scan.mjs` 负责遍历，`discover.mjs` 负责发现配置文件。
- **`policy`**：`policy.mjs` 定义策略文档，`evaluate.mjs` 判定，另有 `sarif.mjs` / `html-report.mjs` / `framework.mjs` 输出。
- **`gateway`**：`proxy.mjs` 代理 MCP 调用；`decide.mjs` 仅校验 `policy.forbiddenTools`（复用 `matchesServer`），**不做服务器身份校验**。
- **`inventory/src/inventory.mjs`**：`parseInventory()`（上限 1 MB / 500 项）→ `createInventoryReport()`，用 `candidateGroups`/`candidatesFor` 匹配候选，`bindingProblem()` 校验证据完整性；`report.mjs` 渲染无脚本静态 HTML（含 `esc()` 全量转义、`renderExecution()` 显式声明「没有记录不等于跑完过」）。
- **`history/ledger.mjs` 与 `watch/watch.mjs`**：`hashOfLine` 串联的 append-only JSONL + 内容寻址快照，`verifyWatch()` 把「快照被裁剪」与「记录自相矛盾」区分开。

## 四、代码质量问题与潜在风险

1. **同一不变量多处重复实现（最大风险）**：严重度词汇表分散在 `engine.mjs:ORDER`、`policy.mjs:RANK`、`execution.mjs:SEVERITIES`，`mcp/src/tools.mjs` 另有含 `"unknown"` 的第四套；「clean 与 findings 不得矛盾」的判定在 `build-index.mjs`、`coverage.mjs`、`inventory.mjs:bindingProblem()` 三处各写一份。任一处漂移都会静默改变对外结论。另有同名 `exitCodeFor` 签名不一致（`engine.mjs` 带 `failOn`，`policy/evaluate.mjs` 不带）。
2. **`guard/src/fs-scan.mjs:walk()` 默认 `maxFiles: 2000` 且截断不上报**：`runScan` 只把抛错的 check 计入 `checksFailed`，不检测截断——与「测不到就不能叫 clean」直接冲突。
3. **默认值与文档不一致**：`policy.mjs` 的 `DEFAULT_POLICY_DOC.threshold = "medium"`，README 示例用 `high`；同一文档缺 `required.scanners`，仅靠 `asArray` 兜底。
4. **API 出口语义分叉**：`guard/src/api.mjs:manifestFindings()` 仅拼接 install-hooks + supply-chain 的 findings，**绕过 engine 的 verdict 记账**，同一规则存在两条语义不同的出口。
5. **健壮性**：`watch.mjs:readWatch()` 与 `ledger.mjs:readLedger()` 对每行裸调 `JSON.parse`，任一行损坏即整体抛出，而同文件的 `verifyWatch()` 却能逐行报告问题——两种容错标准。`service/src/limits.mjs:createRateLimiter()` 的 `evict()` 为 O(n) 全表扫描排序，且过期桶仅在新增 key 时清理；`securityHeaders()` 缺 HSTS/CSP。
6. **结构一致性**：`packages/service` 有 `test/cache.test.mjs` 却无 `src/cache.mjs`（逻辑内联于 `server.mjs`），与包内「一源文件一测试」惯例不符；`watch.mjs` 通过深相对路径 `../../history/src/ledger.mjs` 直接依赖他包内部实现；`verify/src/claims.mjs` 的 `NUMBER` 正则单位可选，导致任意裸数字都命中 `number`（过度匹配），且其全角标点字符类在非中文文档下行为不一致。
7. **测试面**：覆盖面广（根目录 33 个 test + 各包 test），但 `test/governance.test.mjs` 属「文档即代码」强耦合断言（spec 必须声明 stability、CHANGELOG 与 upgrade.md 版本集合须完全相等），易造成无关失败；未见针对 `walk()` 截断场景的测试。

**总体评价**：架构分层清晰、零依赖、注释质量高且诚实记录历史事故，工程成熟度较好；主要风险集中于**不变量的重复实现**与**扫描截断未被记账**两点。建议：抽取共享词汇表与统一矛盾判定函数，并让 `walk()` 截断参与 `checksFailed` 计算。

<!-- round 9: polish, 62 s, cut=False, new conversation=False, refused=False -->
# AgentGate 代码分析报告

（依据：本会话对 `_ref/repos/agentgate` 的只读通读——README、根 `package.json`、`bin/agentgate.mjs`，`packages/{collect,guard,policy,gateway,service,mcp,inventory,watch,verify,history,backup,pack,release}` 主要源文件，以及 33 个根测试文件的抽样。）

## 一、项目解决的问题

AgentGate 不实现安全扫描器，而是做 **Agent / MCP 工具的「控制面」**：收集、登记、判定外部 scanner 产出的证据，再对外产出可核查的合规结论。全仓贯彻一条核心不变量——**只有全部必需检查真正跑完才允许给出 `clean`**；`verdict` 为 `clean / findings / incomplete` 三态，对应退出码 `0 / 1 / 2`。输出侧刻意区分「有证据」与「被认证」，反复注入限界声明（如 `inventory.mjs` 的 `LIMIT_ZH`：「结论只覆盖列出的已检查材料，不代表整包、传递依赖或运行时安全」）。

## 二、整体架构

纯 Node ESM 单仓多包（`packages/*`），**零第三方运行时依赖**，按数据流分层：

| 层 | 包 | 职责 |
|---|---|---|
| 证据索引 | `collect` | 汇总 scanner 结果、构建索引、记录执行覆盖 |
| 规则检测 | `guard` | 9 个 check + 引擎调度 + 文件系统扫描与发现 |
| 策略判定 | `policy` | 策略文档、评估、SARIF / HTML 报告 |
| 运行时闸门 | `gateway` | MCP 代理与放行决策 |
| 对外服务 | `service` | HTTP 接口、限流、健康检查、告警、指标 |
| 客户面 | `inventory` / `watch` / `history` | 清单-证据匹配、变更归档、哈希链账本 |
| 接口封装 | `mcp` | 把上述能力以 MCP 工具形式暴露 |

## 三、核心模块职责

- **`collect/scripts/build-index.mjs`**：`deriveVerdict()` 把 `unknown` 及任何未登记严重度判为 `incomplete`（注释记录两次真实事故：32 条被误判 clean、871 条 findings 被误降级）；`aggregateVerdict()` 刻意只把 `canBeClean(execution)` 闸门施加在「结论」而非「证据」上；重复输入统一降级为 `{status:"duplicate-results", findings:[]}`，不任选一条。
- **`collect/src/coverage.mjs`**：`computeCoverage()` 复用 `execution.mjs:componentComplete`，并把 `verdictIncompleteButComplete` 等自相矛盾记录单独报告而不抹平。经 grep 核实为**唯一实现**，由 `mcp/src/tools.mjs:17` 与 `scripts/coverage-stats.mjs:16` 共用（后者仅为 re-export 兼容壳）；`service` 侧未复用，走自己的汇总路径。
- **`guard`**：`engine.mjs` 调度 `checks/index.mjs`（9 个 check，与 README 一致），`runScan` 把抛错的 check 计入 `checksFailed`；`fs-scan.mjs` 遍历、`discover.mjs` 发现配置文件。
- **`policy`**：`policy.mjs` 定义策略文档，`evaluate.mjs` 判定，另有 `sarif.mjs` / `html-report.mjs` / `framework.mjs` 输出。
- **`gateway`**：`proxy.mjs` 代理 MCP 调用；`decide.mjs` 仅校验 `policy.forbiddenTools`（复用 `matchesServer`），**不做服务器身份校验**。
- **`inventory`**：`parseInventory()`（上限 1 MB / 500 项）→ `createInventoryReport()`，经 `candidateGroups` / `candidatesFor` 匹配候选、`bindingProblem()` 校验证据完整性；`report.mjs` 渲染无脚本静态 HTML（`esc()` 全量转义，`renderExecution()` 明写「没有记录不等于跑完过」）。
- **`history/ledger.mjs` 与 `watch/watch.mjs`**：以 `hashOfLine` 串联的 append-only JSONL + 内容寻址快照；`verifyWatch()` 把「快照被裁剪」与「记录自相矛盾」区分开。

## 四、代码质量问题与潜在风险

1. **同一不变量多处重复实现（首要风险）**：严重度词汇表分散于 `engine.mjs:ORDER`、`policy.mjs:RANK`、`execution.mjs:SEVERITIES`，`mcp/src/tools.mjs` 另有含 `"unknown"` 的第四套；「clean 与 findings 不得矛盾」的判定在 `build-index.mjs`、`coverage.mjs`、`inventory.mjs:bindingProblem()` 三处各写一份。任一处漂移都会静默改变对外结论。另有同名 `exitCodeFor` 签名不一致（`engine.mjs` 带 `failOn`，`policy/evaluate.mjs` 不带）。
2. **`guard/src/fs-scan.mjs:walk()` 默认 `maxFiles: 2000` 且截断不上报**：`runScan` 只统计抛错的 check，不检测截断，与「测不到就不能叫 clean」直接冲突。
3. **默认值与文档不一致**：`policy.mjs` 的 `DEFAULT_POLICY_DOC.threshold = "medium"`，README 示例用 `high`；同一文档缺 `required.scanners`，仅靠 `asArray` 兜底。
4. **API 出口语义分叉**：`guard/src/api.mjs:manifestFindings()` 仅拼接 install-hooks + supply-chain 的 findings，**绕过 engine 的 verdict 记账**，使同一规则存在两条语义不同的出口。
5. **健壮性**：`watch.mjs:readWatch()` 与 `ledger.mjs:readLedger()` 对每行裸调 `JSON.parse`，任一行损坏即整体抛出，而同文件的 `verifyWatch()` 却能逐行报告——两种容错标准。`service/src/limits.mjs:createRateLimiter()` 的 `evict()` 为 O(n) 全表扫描排序，且过期桶仅在新增 key 时清理；`securityHeaders()` 缺 HSTS/CSP。
6. **结构一致性**：`packages/service` 有 `test/cache.test.mjs` 却无 `src/cache.mjs`（逻辑内联于 `server.mjs`），与包内「一源文件一测试」惯例不符；`watch.mjs` 以深相对路径 `../../history/src/ledger.mjs` 直接依赖他包内部实现；`verify/src/claims.mjs` 的 `NUMBER` 正则单位可选，导致任意裸数字都命中 `number`（过度匹配），且其全角标点字符类在非中文文档下行为不一致。
7. **测试面**：覆盖面广（根目录 33 个 test + 各包 test），但 `test/governance.test.mjs` 属「文档即代码」强耦合断言（spec 必须声明 stability、CHANGELOG 与 upgrade.md 版本集合须完全相等），易造成无关失败；未见针对 `walk()` 截断场景的测试。

**总体评价**：架构分层清晰、零依赖、注释质量高且诚实记录历史事故，工程成熟度较好；主要风险集中于**不变量的重复实现**与**扫描截断未被记账**两点。建议：抽取共享词汇表与统一的矛盾判定函数，并让 `walk()` 截断参与 `checksFailed` 计算。