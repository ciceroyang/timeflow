

<!-- round 1: first, 254 s, cut=False, new conversation=False, refused=False -->
**本轮记录（4 步已完成）**

已读完 README/README.zh-CN、`package.json`、`bin/agentgate.mjs`（653 行 CLI 聚合入口）、`packages/guard/src/engine.mjs`、`packages/guard` 目录清单（9 类检查 + corpus 正/负样例）、`packages/service/src/server.mjs`、`packages/policy/src/evaluate.mjs`、`packages/gateway/src/proxy.mjs`、`packages/collect/mcp-audit.mjs` 前 90 行，以及 `.github/workflows`（test/publish/pages/action-verify + dependabot）与 `docs/` 全量清单（30 篇 md，含 spec、operations、articles）。

核心判断初步成形：项目是面向 MCP/agent 工具链的"清单—证据—策略—执行"控制面，唯一不变式是 `clean` 只在所有检查真正跑完时才允许发出（`engine.mjs` 中 `checksFailed>0 → incomplete → 退出码 2`，且 `exitCodeFor` 刻意让 2 无视 `--fail-on`）；`policy/evaluate.mjs` 把 `incomplete` 置于 `findings` 之上，逻辑与 README 一致。

已注意到的潜在质量问题（待下一轮确认后写入正式报告）：`bin/agentgate.mjs` 的 `parse()` 不支持 `--flag=value` 形式，且 `resolveIndex` 对 `--index` 的处理依赖字符串比较；`service/server.mjs` 的缓存以 `mtimeMs + size` 失效，在 Windows 15.6ms 时钟粒度下存在同尺寸改写漏检（代码注释已承认）；`proxy.mjs` 中 JSON-RPC batch 被整体拒绝并回 `id: null`，属于刻意取舍但会牺牲协议正确性。

下一轮计划：抽查 `packages/verify`、`packages/history`、`packages/policy/policy.mjs` 与若干测试文件，确认代码规模/重复度与测试覆盖，然后产出约 800 字中文报告。

<!-- round 2: resume, 268 s, cut=False, new conversation=False, refused=False -->
**本轮记录（第 2 轮，4 步已完成）**

读了 `packages/policy/src/policy.mjs`、`packages/history/src/ledger.mjs`、`packages/verify/src/check.mjs`、`packages/guard/src/checks/index.mjs`、`packages/guard/src/fs-scan.mjs`、`packages/guard/test/invariant.mjs`、`packages/guard/src/api.mjs`、`packages/gateway/src/decide.mjs`、`packages/mcp/src/server.mjs`、`packages/guard/src/checks/mcp-config.mjs`、`.github/workflows/test.yml`、`scripts/check-zero-deps.mjs`，并统计出 `packages/**/test/*.test.mjs` 共 52 个（另有根目录 `test/` 30 个）。

新增的具体问题（可写入报告，均带文件/函数定位）：① `engine.mjs` 的 `ORDER` 与 `policy.mjs` 的 `RANK` 是同一张严重性表的重复实现，且 `severityRank()` 对未知等级静默返回 0，拼错的 severity 会被降级成 info 而不是报错；② `policy.mjs` 中 `normalizePolicy` 缺 `threshold` 时默认 `high`，而 `DEFAULT_POLICY_DOC` 用 `medium`，内置默认与"缺字段默认"不一致；③ `fs-scan.mjs:walk` 的 `maxFiles`（默认 2000，各 check 另设 400/500/800）超限即 `return` 静默截断，且不写入 `coverage.unparsedFiles`，因此大仓库会出现"只扫了一部分却报 clean"，与项目自身"未测量不得当作 clean"的不变式相矛盾——讽刺的是 `collect` 侧对 `truncated` 处理极严谨（`github-census.test.mjs` 明确断言截断必须置位）；④ `bin/agentgate.mjs:parse` 不支持 `--flag=value` 写法，`--out=x.html` 会被解析成名为 `out=x.html` 的 flag。

同时纠正上一轮的一个判断：`proxy.mjs` 对 JSON-RPC batch 回 `id: null` 并非疏漏，代码注释说明是刻意拒绝整批；而 CI 质量明显高于同类项目（ubuntu/windows/minimum-node/docker 四个 job，含 YAML 解析校验、release-check、5 个 acceptance 脚本、bench、corpus regression、零依赖断言、SBOM、部署预演与自扫描）。下一轮我打算再抽查 `packages/inventory/src/inventory.mjs` 与 `docs/spec/policy-v1.md` 以核对文档与实现是否一致，随后即可产出约 800 字正式报告。

<!-- round 3: fresh, 226 s, cut=False, new conversation=True, refused=False -->
**本轮记录（第 3 轮，4 步已完成）**

读了 `packages/inventory/src/inventory.mjs`（299 行）、`docs/spec/policy-v1.md`、`packages/policy/src/framework.mjs` 前 90 行、`packages/watch/src/watch.mjs` 前 90 行，并列出 `packages/*/test/*.mjs`（53 个）与根 `test/*.mjs`（33 个，其中 3 个是 `tmpdir.mjs/platform.mjs/npm.mjs` 辅助文件）。

核对结果：① 上一轮指出的"threshold 默认值不一致"需要在报告里改写——`docs/spec/policy-v1.md` 自己就同时写了两个默认值（Fields 表写 `Defaults to high`，"When there is no policy file" 段的内置策略是 `threshold: "medium"`），所以这是**文档内部自相矛盾**，而不是 `policy.mjs` 的实现缺陷（代码 `normalizePolicy` 缺字段→`high`、内置文档→`medium`，与文档两句话分别一致）。② 该 spec 明确写出网关对 JSON-RPC batch "整批拒绝"、BOM 剥离、无法解析的行原样转发，印证第 2 轮对 `proxy.mjs` 的更正，并说明 `id: null` 属设计意图。③ 新增可写入报告的结构性问题：测试分布不对称——12 个 package 中只有 11 个有自己的 `test/` 目录，`packages/inventory/src/inventory.mjs`（纯逻辑、被 bin 的 3 条命令直接调用）没有包内测试，只能靠根目录 `test/inventory.test.mjs`/`inventory-report.test.mjs` 覆盖，说明该包是从早期单仓结构迁移而来、分包边界尚未收齐。④ `framework.mjs` 通过 `EVIDENCE_CLASS_IDS` 与 `packages/pack/src/classes.mjs` 用测试对齐来做契约校验，`watch.mjs` 复用 `history/src/ledger.mjs:hashOfLine` 做哈希链（避免两套 hash 规则漂移），但 `watch.mjs:canonical` 用 `localeCompare` 对数组排序，结果依赖 Node 的 ICU 构建，跨环境可能出现同一输入不同指纹的隐患。

下一轮：核对 `docs/spec/inventory-v1.md`、`packages/pack/src/classes.mjs` 与 `packages/gateway/src/decide.mjs` 的过滤规则，即可写正式 800 字报告。

<!-- round 4: resume, 246 s, cut=False, new conversation=False, refused=False -->
**本轮记录（第 4 轮，4 步已完成）**

读了 `docs/spec/inventory-v1.md`、`packages/pack/src/classes.mjs`、`packages/collect/src/coverage.mjs`、`packages/service/src/limits.mjs`、`packages/guard/src/known-configs.mjs`、`packages/verify/src/deps.mjs`，并全仓 grep 了 `createHash("sha256")` 与 `Content-Security-Policy`。

新增可写入报告的具体问题：① **SHA-256 工具函数重复 9 处**（`watch/src/watch.mjs:21`、`history/src/ledger.mjs:23`、`release/src/release.mjs:26`、`verify/src/sbom.mjs:14`、`backup/src/backup.mjs:20`、`collect/src/cache.mjs:5`、`collect/src/repository-records.mjs:111`、`collect/provenance.mjs:56`、`collect/scripts/fetch-manifests.mjs:183`），没有共享 util；讽刺的是 `watch.mjs` 文件头刚写完"两套 hash 规则会漂移，所以复用 `hashOfLine`"，自己又另写了一份 `sha256Hex`；顺带 `collect/provenance.mjs:56` 用单引号而全仓其余用双引号，是引号风格不一致点。② `verify/src/deps.mjs:bareImportsOf` 用 5 条正则逐行取第一个 specifier，注释里也承认靠正则而非解析——多行 import、模板串里的 `import(...)` 都取不到，且 `isLocalSpecifier` 把所有 `^[a-z]+:` 形式（含 `npm:foo`）一律判为 local，会把这类写法漏掉。③ `service/src/limits.mjs:securityHeaders()` 只发 3 个头，服务端响应没有 CSP，CSP 仅存在于 `site/*.html` 与 `inventory/src/report.mjs:197` 的 `<meta>` 里（且站点用 `style-src 'unsafe-inline'`）——这是刻意取舍（注释说明 Caddy 后所有请求都来自 127.0.0.1，per-IP 桶等于全局桶）。④ `collect/src/coverage.mjs:computeCoverage` 明确把"verdict 是 clean 但覆盖块不完整"这类矛盾收集进 `problems` 而不是抹平，但拼接 `record.server` 前没有校验该字段存在（`record` 无 server 时输出 `undefined: clean ...`）。⑤ 核对 `pack/src/classes.mjs`：9 个证据类由 `classContractProblems()` 与 `policy/src/framework.mjs:EVIDENCE_CLASS_IDS` 双向对账，说明"声明但未实现/实现未声明"是被测试守住的，这条要在报告里作为正面设计写出来。

下一轮：再补 1–2 个未读文件（`docs/spec/mcp-server-v1.md` 或 `packages/policy/src/sarif.mjs`）做最后核对，随后输出约 800 字正式中文报告。

<!-- round 5: resume, 218 s, cut=False, new conversation=False, refused=False -->
**本轮记录（第 5 轮，4 步已完成）**

读了 `docs/spec/mcp-server-v1.md`、`packages/policy/src/sarif.mjs`、`packages/guard/src/checks/transport.mjs`、`packages/guard/src/checks/source-injection.mjs`、`packages/verify/src/claims.mjs`、`packages/guard/src/codex-toml.mjs`（并确认 `guard/src/checks/` 共 9 个 check + `index.mjs`）。

新增可写入报告的实质问题：① `policy/src/sarif.mjs:LEVEL` 是严重性映射的**第三份**副本（前有 `guard/src/engine.mjs:ORDER`、`policy/src/policy.mjs:RANK`），且 `LEVEL[f.severity] || "warning"` 与 `severityRank()` 一样把未知等级静默降级，而不是报错——三处各自维护同一张表，是本轮最扎实的可维护性风险。② `checks/transport.mjs:checkConfig` 的 `loopback` 正则把 `0.0.0.0` 也算进 loopback 集合（`/^http:\/\/(localhost|127\.0\.0\.1|\[::1\]|0\.0\.0\.0)([:\/]|$)/`），于是 `http://0.0.0.0:3000` 不会触发 AG-TRANSPORT-001（明文 http），却被 AG-TRANSPORT-004 单独标为 bind 0.0.0.0——同一份配置里两条规则对 `0.0.0.0` 的定性互相矛盾。③ `checks/source-injection.mjs:maskComments` 是手写的注释/字符串遮蔽器（保留长度与换行以便行号映射，注释里记录了两次误报 `tool-selection eval` / `def eval(self)` 的真实案例），配合 `GENERATED`/`BUNDLED` 跳过 `.min.js`；说明该 check 的召回完全依赖正则，覆盖面在文档里被有意收窄。④ `verify/src/claims.mjs:splitSentences` 用 `(?<=[。!?!?\.;])` 断句，字符类里 `?` 重复出现，且 `NUMBER` 无上下文限制，任何数字（含"800 字"）都会生成一条 number 断言——属设计取舍，不是 bug。⑤ `service/src/observability.mjs:routeTemplate` 用固定路由白名单 + `/v1/other`、`/other` 收敛 metric label，`requestIdOf` 用 `^[A-Za-z0-9._-]{8,64}$` 校验外部 X-Request-Id，`labelValue` 做了反斜杠/引号/换行转义，实现质量高。⑥ spec 侧确认 MCP 面只有 4 个只读工具、batch 回 `-32600`、单消息 8 MB 上限、显式 `--index` 缺失不回退样本（回落样本时输出 "index warning"）。

下一轮：再补 `docs/spec/evidence-pack-v1.md` 与 `packages/pack/src/pack.mjs` 做最后一处核对，随后输出约 800 字正式中文报告。

<!-- round 6: fresh, 304 s, cut=False, new conversation=True, refused=False -->
**本轮记录（第 6 轮，4 步已完成）**

按上一轮计划读完 `docs/spec/evidence-pack-v1.md` + `packages/pack/src/pack.mjs`，并顺带补读了 `docs/spec/compatibility.md`、`docs/spec/scan-execution-v1.md`，另外用 glob/grep 核对了 `packages/*/package.json` 与 `esc()` 的分布。

新增可写入报告的具体问题（均带定位）：① **禁用词表与文档不一致**——`packages/pack/src/pack.mjs:20` 的 `FORBIDDEN_WORDS = /已满足|合规通过|认证通过|已认证|完全合规|保证合规/` 少了 spec §1.4 明确列出的「**已合规**」，而 `test/security-assets.test.mjs:65` 用的是另一张更宽的表（含 `已通过(认证|审计)`、`我们已合规`）；即产物里写「该工具已合规」不会被 pack 自己的校验拦下，同一产品存在两套禁用词正则。② **`packages/*` 是名义分包**——根 `package.json:8` 声明 `"workspaces": ["packages/*"]`，但 12 个目录里只有 `packages/guard` 与 `packages/verify` 有 `package.json`，其余 10 个包靠相对路径互相引用（`packages/pack/src/pack.mjs:6` 的 `import { fileDigest } from "../../history/src/ledger.mjs"`），且 `npm test` 的脚本手工枚举 12 个 test 目录却**漏列 `packages/inventory`**（与第 3 轮"inventory 无包内测试"互为印证：迁移没做完）。③ **`esc()` HTML 转义函数重复 4 份**（`inventory/src/report.mjs:2`、`scripts/build-site.mjs:101`、`pack/src/pack.mjs:169`、`policy/src/html-report.mjs:11`，只有最后一份被 export），加上第 4 轮的 `sha256` 9 份、第 5 轮的 severity 表 3 份——本轮在 `packages/collect/src/execution.mjs:19` 找到**第 4 份** severity 清单（`SEVERITIES`），即同一词汇表分散在 `guard/engine.mjs:ORDER`、`policy/policy.mjs:RANK`、`policy/sarif.mjs:LEVEL`、`collect/execution.mjs:SEVERITIES` 四处。④ `pack.mjs` 的 `renderPackHtml` 里 `esc(stateLabel(entry.state) === entry.state ? entry.label || entry.state : entry.label || entry.state)` 两侧分支完全相同，是死逻辑；且 `pack.html` 不带 CSP `<meta>`，而同仓库 `inventory/src/report.mjs:197` 的 report.html 带——同类产物安全头不一致。⑤ 正面确认：`collect/src/execution.mjs` 与 `docs/spec/scan-execution-v1.md` 逐字段一致（未知 `status` → `failed`、`required === 0` 不允许 `complete`、`digest.matches === false` 一律 `incomplete`），spec 也承认 `data/index.json` 之外的 ledger/watch/backup 三个格式"有整数版本但没有 spec"，属自我承认的文档缺口。

下一轮：资料核对已足够充分，将输出约 800 字中文正式报告（必要时仅补读 1 个文件）。

<!-- round 7: resume, 75 s, cut=True, new conversation=False, refused=False -->


<!-- round 8: closing, 174 s, cut=False, new conversation=False, refused=False -->
# agentgate 代码分析报告

**一、项目解决什么问题**
`@zhiliangtech/agentgate` v0.6.0（AGPL-3.0-only，零运行时依赖，Node ≥ 20）为 MCP/agent 工具链提供"清单—证据—策略—执行"控制面。它要解决的核心问题是**"没问题"与"没测到"被混为一谈**：扫描器崩溃后降级成低危发现、留下 exit 0 的空 SARIF，读起来和"跑完且干净"无法区分。项目因此确立唯一不变式——`clean` 只有在全部检查真正完成时才允许发出（`packages/guard/src/engine.mjs`：`checksFailed > 0 → incomplete`，退出码 2 且刻意无视 `--fail-on`）；未知 severity/status/schemaVersion 一律记为 unmeasured，永不静默升级为 pass。

**二、整体架构**
单一 CLI 聚合入口 `bin/agentgate.mjs`（653 行）分发到 12 个 `packages/*` 域包；另有两条服务面：`packages/service/src/server.mjs`（HTTP，Caddy 反代、per-IP 限流、固定路由白名单收敛 metric label）与 `packages/mcp/src/server.mjs`（仅 4 个只读工具，JSON-RPC batch 回 `-32600`，单消息 8 MB 上限）。产物为 `data/index.json`、SARIF、HTML report，以及带 `manifest.sha256` 封条的 evidence pack。CI 质量明显高于同类：ubuntu/windows/minimum-node/docker 四 job，含 YAML 解析校验、零依赖断言、corpus regression、SBOM、bench、5 个 acceptance 脚本与自扫描。

**三、核心模块职责**
`collect`（采集/缓存/覆盖记账，`execution.mjs` 实现 `scan-execution/v1`）、`inventory`（清单匹配与报告）、`guard`（9 类检查 + 正/负 corpus + 引擎）、`policy`（策略加载/评估/SARIF/HTML，`evaluate.mjs` 把 incomplete 置于 findings 之上）、`gateway`（`proxy.mjs`/`decide.mjs`：BOM 剥离、不可解析行原样转发、batch 整批拒绝）、`history`（`ledger.mjs` 哈希链 + `diff.mjs`）、`pack`（`classes.mjs` 9 个证据类与 `framework.EVIDENCE_CLASS_IDS` 双向对账，`assertPackIntegrity` 断链即生成失败）、`verify`（check/deps/sbom/claims）、`watch`/`backup`/`release`。

**四、代码质量问题与潜在风险**
1. **severity 词汇表 4 份副本**：`guard/src/engine.mjs:ORDER`、`policy/src/policy.mjs:RANK`、`policy/src/sarif.mjs:LEVEL`、`collect/src/execution.mjs:SEVERITIES`；且 `severityRank()` 与 `LEVEL[f.severity] || "warning"` 都把拼错的等级静默降为 info/warning，而非报错。
2. **工具函数无共享**：`createHash("sha256")` 重复 9 处，`esc()` 重复 4 份（仅 `policy/src/html-report.mjs:11` 被 export）；讽刺的是 `watch.mjs` 注释刚写"两套 hash 会漂移，故复用 `hashOfLine`"，自己又另写 `sha256Hex`。
3. **分包名不副实**：根 `package.json:8` 声明 `workspaces: ["packages/*"]`，但 12 个目录只有 `guard`、`verify` 有 `package.json`，其余靠相对路径跨包 import（`pack/src/pack.mjs:6` 的 `../../history/src/ledger.mjs`）；`npm test` 手工枚举 12 个 test 目录却漏列 `packages/inventory`。
4. **文档自相矛盾**：`docs/spec/policy-v1.md` 同篇写 threshold "Defaults to high" 与内置策略 `medium`；`FORBIDDEN_WORDS`（`pack.mjs:20`）漏掉 spec §1.4 明列的"已合规"，而 `test/security-assets.test.mjs:65` 另用更宽正则——同一产品两套禁用词表。
5. **`fs-scan.mjs:walk` 的 `maxFiles`（默认 2000，各 check 400/500/800）超限即静默 `return`，且不写 `coverage.unparsedFiles`**，导致大仓库"只扫了一部分却报 clean"，恰与项目自身"未测量不得当作 clean"的不变式冲突。
6. `service/src/server.mjs` 缓存以 `mtimeMs + size` 失效，Windows 15.6 ms 时钟粒度下同尺寸改写会漏检（注释已承认）；`verify/src/deps.mjs:bareImportsOf` 靠 5 条正则取 specifier，多行 import 与模板串取不到，`isLocalSpecifier` 把所有 `^[a-z]+:` 判为 local 而漏 `npm:foo`。
7. `checks/transport.mjs` 的 loopback 正则把 `0.0.0.0` 算作 loopback，于是 `http://0.0.0.0:3000` 不触发 AG-TRANSPORT-001（明文 http）却被 AG-TRANSPORT-004 标为 bind 0.0.0.0——同一配置内两条规则定性矛盾。
8. `watch.mjs:canonical` 用 `localeCompare` 排序，指纹依赖 Node 的 ICU 构建，跨环境可能漂移；`renderPackHtml` 中存在两分支相同的死三元式；`pack.html` 不带 CSP meta 而 `inventory/src/report.mjs:197` 的 report.html 带。
9. **单点维护**：`compatibility.md` 自认 "With one maintainer this is a statement of intent, not an SLA"，且 npm 0.1.0–0.1.2 的 provenance 指向仓库中已不存在的 commit；ledger/watch/backup 三个格式"有整数版本、无 spec"。

**总体判断**：设计意图清晰、不变式贯彻到位、测试与 CI 明显强于同规模项目；主要风险集中在**重复实现（severity 表、sha256、esc）缺乏单一来源**、**分包边界未收齐**，以及 `fs-scan` 截断静默这一处与自身不变式相悖的行为。

LONGRUN_STOP: 任务要求的约 800 字中文分析报告已产出；6 轮共读 40+ 文件并核对 spec 与实现一致性，剩余预算不足以开展新的有效工作。