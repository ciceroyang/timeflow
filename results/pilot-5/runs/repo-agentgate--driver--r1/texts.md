

<!-- round 1: first, 157 s, cut=False -->
## agentgate 仓库分析报告（第 1 轮，基于只读浏览）

> 说明：本轮仅使用只读工具（glob / read_file / grep），未执行任何命令，因此"能否跑通测试"未经运行验证，结论全部来自代码与文档静态阅读。已阅读：`package.json`、`README.md`（全文 414 行）、`bin/agentgate.mjs`（前 160 行）、`packages/guard/src/engine.mjs`、`packages/collect/src/coverage.mjs`、`packages/service/src/server.mjs`（前 120/217 行）、`packages/gateway/src/decide.mjs`、`packages/gateway/src/proxy.mjs`（前 90/114 行），以及全仓 TODO/FIXME 扫描。

---

### 一、这个项目解决什么问题

**agentgate（npm 包名 `@zhiliangtech/agentgate`，v0.6.0，AGPL-3.0-only，零运行时依赖）是"Agent 所运行工具"的控制平面（control plane）。** 它针对的是 MCP 生态的供应链治理问题：一个 agent 到底在用哪些 MCP server / npm 包、这些包有没有被真正扫描过、公司政策禁止什么、以及这个判断能否在 CI 和运行时被强制执行。

项目的核心设计信条（README 与 `guard/src/engine.mjs` 注释都反复强调）是：

> `clean` 只在**所有检查都真的跑过**时才会输出；任何测不到的部分是 `unmeasured`，带 unmeasured 的产物是 `incomplete`，永远不会被说成 `clean`。

这是为了对抗安全扫描器最常见的失效模式——"没人干活却亮了绿灯"。因此退出码被设计成三态：`0 = clean`、`1 = findings`、`2 = incomplete`，并且 `2` 故意无视 `--fail-on` 阈值（降低门槛不能把"没测完"变成"通过"）。

商业形态上它同时是开源核心 + 托管服务（`xn--5kvo87g.com` / GitHub Pages 上的静态证据索引页），并明确写出未实现的企业特性（SSO/SAML、RBAC、多租户、签名审计导出）与未经定价假设验证。

### 二、整体架构

架构是**单入口 CLI + 多 package 单体仓库（npm workspaces，`packages/*`）**，所有子命令由 `bin/agentgate.mjs`（653 行）统一分发，每个 package 只暴露纯函数式的 `src/*.mjs`，没有框架、没有第三方依赖（有 `scripts/check-zero-deps.mjs` 专门守住这一点）。

数据流（离线流水线 → 在线服务）大致是：

```
MCP registry / GitHub topic
  → packages/collect  (mcp-audit.mjs 普查 census.json
                        scripts/guard-scan.mjs 扫描
                        scripts/build-index.mjs 合成 data/index.json)
  → packages/guard     (扫描引擎 + 9 条规则 + corpus + GitHub Action)
  → packages/policy    (策略加载/评估/SARIF/HTML 报告/AI-CAIQ 框架映射)
  → packages/history   (索引快照 ledger + diff)
  → packages/service   (只读证据 HTTP API + badge + /metrics)
  → packages/gateway   (stdio MCP 运行时代理，策略前置拦截)
  → packages/inventory / pack / mcp / watch / verify / backup / release
```

部署面：`Dockerfile` + `docker-compose.yml`（含 `collect` profile 跑 refresh）、`deploy/` 里的 Caddyfile 与 systemd unit、`action.yml` 提供 GitHub Action、`server.json` / `glama.json` 用于 MCP 注册目录。CI 会 `docker compose up --build` 并对容器做健康检查。

### 三、核心模块各自负责什么

| 模块 | 职责 | 关键实现要点 |
|---|---|---|
| **`bin/agentgate.mjs`** | 唯一 CLI 入口：`serve / refresh / check / inventory / discover / audit / watch / framework / pack / diff / mcp / proxy / version` | 版本号从 `package.json` 读取而非二次硬编码（注释说明曾经漂移过）；`resolveIndex()` 按 `--index → ./data → 包内 data → sample` 顺序查找并回报命中原因 |
| **`packages/guard`** | 静态扫描器：`engine.mjs` 编排 checks，`fs-scan.mjs` 提供 `readText`，`known-configs.mjs`/`codex-toml.mjs`/`discover.mjs` 负责从 `.codex/config.toml`、`.mcp.json` 等发现工具清单 | `runScan()` 把 `checksRun` / `checksFailed` / `filesRead` / `unparsedFiles` 全部记录进 `coverage` 块；`check.run()` 抛异常 → `checksFailed` → verdict 强制 `incomplete` |
| **`packages/collect`** | 生态普查与证据索引：census、repository-records、package audit、`coverage.mjs` 计算"到底测了多少" | `computeCoverage()` 复用记录自带的 `componentComplete()` 判定，并主动上报矛盾（如 `clean` 却缺 coverage block、`state=complete` 但必需 scanner 未完成） |
| **`packages/policy`** | 策略语言 `agentgate.policy/v1`、评估、SARIF、HTML 报告、AI-CAIQ 58 项映射 | `normalizePolicy()` 校验 threshold 合法性；`DEFAULT_POLICY_DOC` "什么都不额外禁止"；`matchesServer()` 手写单星号 glob，刻意不用正则以免策略文件变成程序 |
| **`packages/gateway`** | stdio MCP 运行时网关：`proxy.mjs` spawn 真实 server、转发 JSON-RPC，两处干预——拒绝的 `tools/call` 本地作答、被禁工具从 `tools/list` 移除 | `decideToolCall()` 返回 `{allowed, reason}`，拒绝必带原因；批量请求（JSON-RPC batch）整体拒绝；`appendFileSync` 逐条写审计日志，写日志失败不破坏管道 |
| **`packages/service`** | 只读 HTTP API：`/health`、`/metrics`、`/v1/index/summary`、`/v1/servers/:name`、`/badge/:name.svg`、`/inventory.html` | 索引按 `mtimeMs + size` 做进程内缓存（注释记录了 Windows 15.6ms 时间戳精度带来的边界情况）；无索引返回 503 而非空结果；`xml()` 对 badge 文本做转义，防止 server 名字注入 SVG 标记 |
| **`packages/history`** | `ledger.mjs` 哈希链账本 + `diff.mjs` 两版索引对比 | 重点指标是 "silent"（版本号没动但证据变了）——用于发现"未经发布说明的替换" |
| **`packages/verify`** | 跨模型/外部事实核验声明：`claims.mjs`、`deps.mjs`、`sbom.mjs`、`check.mjs` | 对应 README 里"验证一个声明要用声明之外的东西" |
| **其余** | `inventory`（浏览器内比对 + 静态报告）、`pack`（证据包 + `manifest.sha256` 封条 + `--verify`）、`mcp`（4 个只读 MCP 工具）、`watch`（追加式链式归档 + webhook）、`backup`、`release` | 每个 package 都配 `test/*.test.mjs` |

### 四、看到的代码质量问题与潜在风险

**A. 逻辑正确性**

1. **`matchesServer()` 只支持单个 `*`，多星号模式静默不匹配。** `packages/policy/src/policy.mjs` 里 `parts.length !== 2` 直接 `return false`。也就是说 `a*b*c`、`**/foo` 这类模式永远不匹配，既不报错也不告警——对"安全策略"而言，静默少匹配等于**欠执行（under-enforcement）**，比报错更危险。建议：解析时拒绝多于一个 `*` 的模式，或改为标准 glob。
2. **`severityRank` / `exitCodeFor` 存在重复实现。** `guard/src/engine.mjs` 有 `ORDER` + `exitCodeFor`，`policy/src/policy.mjs` 有 `RANK`，`policy/src/evaluate.mjs` 又有自己的 `exitCodeFor`。仓库自己在 `collect/coverage.mjs` 的注释里写着"同一份计数有两套实现就会漂移"，但严重度分级目前确实有 ≥2 份副本，一旦某处新增等级（如 `info`/`critical` 之外的取值）就会不一致。
3. **gateway 对 JSON-RPC batch 的回复不符合协议。** `proxy.mjs` 在 batch 内含被禁调用时，只写出**一条** `{"jsonrpc":"2.0","id":null,"error":{...}}`。batch 里若有 N 个请求，客户端只会收到 1 个响应、且 `id` 为 `null`，无法与任何挂起请求配对，可能导致客户端一直等待剩余响应。正确做法是为 batch 中每个 id 各回一条错误（或整个 batch 回一个 JSON-RPC batch）。
4. **无法解析的行被原样转发（fail-open）。** `handleClientLine` 对 `JSON.parse` 失败的行直接 `child.stdin.write(line)`，绕过了策略。代码已经意识到 BOM 是一个 fail-open 路径并做了修补，但"畸形 JSON 也照样放行"这个更普遍的分支仍是放行；至少应记录一条日志或拒绝。另外：解析成功的分支写 `line + "\n"`（BOM 已被剥掉），解析失败的分支写原始 `line`（BOM 保留）——两条路径行为不一致。
5. **`normalizePolicy()` 不校验 `version` 的取值。** 任何字符串都被接受（包括 `"agentgate.policy/v99"`），未来 v2 出现时旧代码会静默接受未知版本，与仓库里 `compatibility.md` 想承诺的契约相冲突。

**B. 结构 / 可维护性**

6. **`bin/agentgate.mjs` 653 行、导入全部 12 个 package，是单点耦合面。** 任何子命令都要求所有 package 可加载（`serve` 也会 import `pack`/`mcp`/`policy` 全部），启动成本与错误面被放大；建议按命令做动态 `import()` 或拆分子命令表。
7. **CLI 参数解析过于简陋。** `parse()` 不支持 `--key=value` 形式（`--out=x.html` 会被解析成名为 `out=x.json` 的 flag），也不支持重复 flag 聚合（如多个 `--root`），而 `audit --roots a,b,c` 与 `--webhook` 等约定散落在各命令里。这类"手写 arg parser"是长期回归源。
8. **`package.json` 的 `test` 脚本手工枚举各 package 的 test 路径。** 新增 package 若忘记加入这条长串（例如 `packages/inventory` 就没有独立 test 目录，其测试散落在根 `test/`），会出现"测试存在但从不执行"的静默失效；建议改为 glob 或由各 package 自己声明。
9. **一次性验收脚本堆积**：`scripts/` 下 `acceptance.mjs`、`acceptance-m2.mjs` … `acceptance-m5.mjs` 并存，属于里程碑产物堆积，长期会让"哪个是当前有效验收"变得模糊。
10. **大量数据文件直接入库**（`data/reviewed-criticals.json`、`packages/collect/data/atr-conditions.json` 等）+ 多处 `catch (error) { /* ... */ }` 吞掉异常（`loadIndex`、`asJson`、`refresh` 里的 `git rev-parse`）。吞异常在这里多数是有意的降级，但 `asJson` 把"文件不存在"和"JSON 语法错误"合并成同一个 `"policy could not be read"` 错误信息，会让用户分不清是没写对路径还是写坏了内容。

**C. 性能与运维**

11. **`matchRecords()` 对全部记录做线性 `filter`**（精确优先、再子串），每次请求 O(n)。缓存只缓存了 JSON 解析结果，没有建立 name→record 的查找表；README 自己承诺 `scripts/bench.mjs 50000 200` 要维持 p50 < 10 ms，随着索引到 11k+ 条，这条承诺只能靠索引规模不增长来维持。
12. **`appendFileSync` 每条日志一次同步写**（`proxy.mjs`），高吞吐 MCP 会话下会成为瓶颈；且 `calls.jsonl` 无轮转、无大小上限。
13. **`filterMessage` 用 `JSON.parse(JSON.stringify(msg))` 做深拷贝**，对大 `tools/list` 响应每次响应都全量序列化；可接受但非最优。
14. **`spawn` 的 error 事件与子进程退出后的行为**在已读片段中未见处理（需确认 `proxy.mjs` 剩余 24 行）；若子 server 崩溃，客户端连接与错误上报路径需要确认。

**D. 文档与验证面（风险，而非缺陷）**

15. README 明确承认：`0.5.0` 版本会在证据缺失时错误通过 required-evidence 门禁，因此不建议用于新建门禁——说明该核心逻辑此前有过正确性回归；`docs/verification.md` 也自陈"tests 由写代码的人自己写的"，并列出仍未验证项。企业面（SSO/RBAC/多租户/签名审计导出）尚未实现，`site/*.html` 与定价属于营销假设而非工程承诺。
16. 安全性上：项目主打"零依赖"，好处是供应链面极小，代价是 **TOML 解析、JSON-RPC 分帧、glob、SVG 生成全部手写**——这些手写解析器（`codex-toml.mjs`、`proxy.mjs` 的分帧逻辑）是长期缺陷集中区，值得补 property-based 测试。

**总体判断：** 项目定位清晰、文档密度与"诚实性"（unmeasured/incomplete 语义、自陈未验证项）明显高于同类工具，代码风格统一、注释解释"为什么"而非"做什么"，工程质量整体偏上。主要风险集中在三处：`matchesServer` 的静默少匹配、`exitCodeFor/severityRank` 的多份实现、以及 gateway 对 JSON-RPC batch 响应的协议不正确——这三点都与"策略是否真的被执行"直接相关，建议优先修复。

*（本轮为第 1 轮只读浏览，尚未覆盖：`packages/guard/src/checks/*` 9 条规则实现、`collect/scripts/build-index.mjs`、`verify/*` 实现细节、`.github/workflows`、`deploy/`。后续轮次可继续补完。）*

<!-- round 2: resume, 36 s, cut=True -->
本轮继续读未覆盖的文件：checks 清单、policy 评估实现、history 账本，以及 guard 测试清单。

<!-- round 3: final, 48 s, cut=True -->
