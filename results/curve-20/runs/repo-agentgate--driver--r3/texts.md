

<!-- round 1: first, 146 s, cut=False, new conversation=False, refused=False -->
**Round note（本轮小结）：** 本轮通过 README、package.json 与 bin/agentgate.mjs 确认了项目定位——agentgate 是面向 AI Agent/MCP 工具供应链的"控制平面"，核心信条是 `clean` 只在全量检查运行时才允许输出，否则降级为 `incomplete`（退出码 2）。随后梳理了 13 个 package 的分工（guard 扫描器 / collect 采集 / policy 评估 / gateway 运行时代理 / service 只读 API / history 哈希链 / verify、watch、pack 等），并精读了 guard 的 engine、policy 的 evaluate、gateway 的 decide 与 service 的 server 缓存逻辑，整体代码风格统一（零依赖、Node 20 ESM）、防御性校验充分。下一步计划抽查 guard 各 check 规则实现与测试覆盖情况，核实是否存在 README 与实现不符之处，然后撰写最终中文报告。

<!-- round 2: resume, 163 s, cut=False, new conversation=False, refused=False -->
**Round note（本轮小结）：** 本轮读了 `packages/guard/src/checks/mcp-config.mjs`、`supply-chain.mjs`、`gateway/src/proxy.mjs`、`bin/agentgate.mjs` 剩余部分、`guard/test/invariant.mjs`、`verify/src/claims.mjs` 与 `policy/src/policy.mjs`。确认了具体规则 ID（AG-MCP-001~016、AG-SUPPLY-001~003）与实现细节，并发现两处实质问题：`bin/agentgate.mjs` 末尾 `else if (args.command === "framework") framework(args.flags).catch(...)` 对同步函数调用 `.catch`，运行 `agentgate framework` 会抛 TypeError（且错误前缀误写为 `watch:`）；另外 `severityRank` 在 engine.mjs 与 policy.mjs 中重复实现。proxy 侧确认了对 BOM 与 JSON-RPC batch 的 fail-open 修补，但 batch 拒绝时回包 `id: null` 不符合 JSON-RPC 批处理逐条应答的惯例。下一步抽查 `collect/mcp-audit.mjs`、`service/src/start.mjs` 与测试目录覆盖情况，随后产出最终报告。

<!-- round 3: resume, 192 s, cut=False, new conversation=False, refused=False -->
**Round note（本轮小结）：** 本轮读了 `packages/collect/mcp-audit.mjs`（registry 分页 + `newestPerServer`/`repoKey` 去重、`stripStringsAndComments` 后再跑正则）、`packages/service/src/start.mjs`（HEAD 走 GET、`/metrics` 仅回环、限流与 413 拒 body）、`packages/guard/src/fs-scan.mjs`（16 MB 上限、超限抛错而非静默跳过）以及 `packages/inventory/src/inventory.mjs`。关键更正：上一轮我判断 `bin/agentgate.mjs` 里 `framework(args.flags).catch(...)` 会抛 TypeError，核对 `test/framework-cli.test.mjs` 后确认它其实不会崩——因为 `framework()` 内部两条路径都以 `process.exit()` 结束，`.catch` 永远不会被求值，属于死代码/复制粘贴残留（错误前缀误写 `watch:`），而非运行时缺陷。另外确认测试分布：13 个 package 里只有 `packages/inventory` 没有自己的 test 目录（其正确性只靠根目录 `test/inventory*.test.mjs` 覆盖）。下一步可查 `docs/` 与 `.github/workflows` 以补全 CI 与文档层面的评价。

<!-- round 4: fresh, 140 s, cut=False, new conversation=True, refused=False -->
**Round note（本轮小结）：** 本轮把 CI 与文档层补齐：`.github/workflows/test.yml` 有 4 个 job（ubuntu 全链：YAML 解析断言 → `npm test` → release-check → M1–M5 验收 → `bench.mjs 20000 100` → 语料回归 → `check-zero-deps.mjs` → 自身 SBOM → 部署彩排 → 自扫描 → invariant 测试；另有 windows / docker / minimum-node 三个平台矩阵 job），`docs/verification.md` 记录了实测证据（缓存修复把 p50 从 29.6 ms 降到 1.1 ms，并承认原 50 ms 预算“宽松到能容忍 30 倍退化”；claim extractor 精度 100%/召回 89%，但样本只有 12 条且标签出自作者本人）。同时读了 `watch.mjs`、`history/ledger.mjs`、`scripts/check-zero-deps.mjs`、`pack/pack.mjs`（前 120 行）：账本/归档采用同一 `hashOfLine` 复用的是 history 的实现，设计上一致；但发现 `watch.mjs` 的 `canonical()` 用 `JSON.stringify(...).localeCompare(...)` 排序，`localeCompare` 依赖 ICU locale，跨机器可能算出不同摘要，与“内容寻址、可核对”的目标相冲突；另外 `readWatch`/`readLedger` 对单行 `JSON.parse` 无容错，任何一行损坏会让整个账本读不出来。下一轮据此撰写最终中文报告。

<!-- round 5: resume, 183 s, cut=False, new conversation=False, refused=False -->
**Round note（本轮小结）：** 本轮先把测试分布核实到底：`packages/` 下共 12 个包有自己的 test 目录（backup/mcp/verify/service/guard/policy/watch/gateway/release/pack/history/collect），唯一没有的是 `packages/inventory`，其正确性只由根目录 `test/inventory.test.mjs`、`test/inventory-report.test.mjs`、`test/inventory-page.test.mjs`、`test/collection-review.test.mjs` 提供——这与上一轮的推断一致，现已确认。随后读了 `policy/src/sarif.mjs`、`policy/src/audit.mjs`、`mcp/src/server.mjs`、`mcp/src/tools.mjs`、`guard/src/discover.mjs`、`service/src/observability.mjs`，新增两处具体缺陷：① `toSarif` 把 `coverage.evidenceMissing/malformed/checksFailed` 同时写进 `results` 和 `toolExecutionNotifications`，但 `coverage.executionIncomplete` 只进 notifications、不进 results，因此只看 results 的代码扫描消费方看不到"必需扫描器没跑完"这一类不完整；② `aggregateAudit` 里 `counts` 把未知 verdict 归一为 `incomplete`，但返回的 `incomplete` 数组用 `e.verdict === "incomplete"` 严格匹配，未知 verdict 会被计数却不列名，同一文件内两套判定口径不一致。另外 `mcp/src/server.mjs` 解析 stdio 行时未去 BOM（`gateway/proxy.mjs` 有去），属实现不一致。下一轮起可据此写最终报告。

<!-- round 6: resume, 143 s, cut=False, new conversation=False, refused=False -->
**Round note（本轮小结）：** 本轮读了 `packages/policy/src/framework.mjs`（CSA CCAF 四域 STA/CCC/LOG/A&A 的归属对照表：`OWNERS` 分 `we/customer/third-party` 三类，`EVIDENCE_CLASS_IDS` 共 9 个证据类 id，注释明确说这组 id 与 `packages/pack/src/classes.mjs` 之间靠测试比对一致性）与 `action.yml`（composite action，`check --root/--policy/--index/--format sarif`，输出 `exit-code` 并显式把 2 映射成 `::error`「incomplete 不算通过」，PR 评论用 `--edit-last --create-if-none` 且带 HTML 标记注释）。两处都与 README 声称的"部分扫描不能通过"一致，未发现新缺陷。已读完 20+ 个源文件与全部 CI/文档，材料充分，下一轮起撰写最终中文分析报告。

<!-- round 7: fresh, 66 s, cut=True, new conversation=True, refused=False -->


<!-- round 8: closing, 152 s, cut=False, new conversation=False, refused=False -->
# agentgate 代码分析报告

## 一、项目解决的问题

agentgate 是一个面向 **AI Agent / MCP 工具供应链治理**的"控制平面"（control plane）。它要回答的核心问题是：一个仓库或一台机器上到底装了哪些 MCP server / Agent 工具、配置是否安全、依赖链是否可信，以及**能否给出一个可核对、可审计的结论**。

项目的设计信条非常明确：`clean`（干净）这个结论只有在**全量检查真正跑完**时才允许输出；任何一次扫描缺失、失败或证据不全，结论一律降级为 `incomplete`，并以退出码 2 退出。`action.yml` 显式把退出码 2 映射成 `::error`，正是这条信条的落地——"部分扫描不算通过"。

工程形态上它是**零第三方依赖**的纯 Node 20 ESM 项目（`scripts/check-zero-deps.mjs` 在 CI 中强制约束），同时以四种形态对外交付：CLI（`bin/agentgate.mjs`）、GitHub Action（`action.yml`）、Docker 服务（`Dockerfile` / `docker-compose.yml`）与 MCP server（`packages/mcp`）。

## 二、整体架构

架构可分三层：

- **采集层**：`guard`（静态扫描器）、`collect`（外部数据采集）、`inventory`（资产清单）。
- **判定层**：`policy`（策略评估、SARIF 导出、CCAF 框架映射）、`verify`（声明核验）、`guard/src/engine.mjs`（规则调度）。
- **服务与运行时层**：`gateway`（运行时 JSON-RPC 代理 + 决策）、`service`（只读 HTTP API + 指标）、`history`（哈希链账本）、`watch`（变更监控）、`pack`（证据归档）、`release`。

三层之间靠统一的 finding 结构与统一的哈希约定串联：`history/ledger.mjs` 的 `hashOfLine` 既被账本使用，也被 `pack/pack.mjs` 的归档复用，保证"内容寻址、可复核"这一目标在实现上只有一份实现。

## 三、核心模块职责

- **`guard`**：扫描引擎与规则库。`discover.mjs` 定位待扫描对象，`fs-scan.mjs` 负责读文件（单文件 16 MB 上限，超限抛错而非静默跳过），`checks/index.mjs` 注册全部规则，其中 `mcp-config.mjs` 实现 AG-MCP-001~016，`supply-chain.mjs` 实现 AG-SUPPLY-001~003；`engine.mjs` 汇总结果并计算覆盖率（`evidenceMissing` / `malformed` / `checksFailed`）。
- **`collect`**：`mcp-audit.mjs` 分页拉取 MCP registry，用 `newestPerServer` / `repoKey` 去重，并对源码先执行 `stripStringsAndComments` 再跑正则匹配，避免字符串误命中。
- **`policy`**：`policy.mjs` 定义策略，`evaluate.mjs` 执行判定，`sarif.mjs` 输出 SARIF，`audit.mjs` 做聚合裁决，`framework.mjs` 把结果映射到 CSA CCAF 的四个域（STA / CCC / LOG / A&A），`OWNERS` 分 `we/customer/third-party` 三类归属，9 个 `EVIDENCE_CLASS_IDS` 与 `pack/src/classes.mjs` 之间靠测试比对一致性。
- **`gateway`**：`proxy.mjs` 做 JSON-RPC 转发（含 BOM 剥离与 batch 拒绝的 fail-open 修补），`decide.mjs` 给出 allow/deny 决策。
- **`service`**：`start.mjs` 提供 HEAD 走 GET、`/metrics` 仅回环监听、限流与 413 拒 body；`server.mjs` 带缓存；`observability.mjs` 提供指标。
- **`history` / `watch` / `pack` / `inventory` / `mcp` / `verify` / `release` / `backup`**：分别承担哈希链账本、变更监控、证据打包、资产清单、MCP 协议服务、声明核验与发布检查。

## 四、代码质量问题与潜在风险

1. **`bin/agentgate.mjs`**：`else if (args.command === "framework") framework(args.flags).catch(...)` 对同步函数调用 `.catch`。实际不会崩（`framework()` 两条路径都以 `process.exit()` 结束，`.catch` 永不被求值），但属复制粘贴残留，且错误前缀误写成 `watch:`。
2. **`policy/src/audit.mjs`**：`counts` 把未知 verdict 归一为 `incomplete`，而返回的 `incomplete` 数组用 `e.verdict === "incomplete"` 严格匹配——同一文件内两套判定口径，未知 verdict 会被计数却不列名。
3. **`policy/src/sarif.mjs`**：`evidenceMissing/malformed/checksFailed` 同时写入 `results` 和 `toolExecutionNotifications`，但 `coverage.executionIncomplete` 只进 notifications。只看 `results` 的 SARIF 消费方会漏掉"必需扫描器没跑完"这一关键不完整信号。
4. **`watch/src/watch.mjs`**：`canonical()` 用 `JSON.stringify(...).localeCompare(...)` 排序，`localeCompare` 依赖 ICU locale，跨机器可能算出不同摘要，与"内容寻址、可核对"的目标直接冲突（应改用码点比较）。
5. **`watch`/`history` 读取无容错**：`readWatch` / `readLedger` 对单行 `JSON.parse` 无 try/catch，账本中任意一行损坏会让整本账本读不出来。
6. **实现不一致**：`gateway/proxy.mjs` 解析时剥离 BOM，`packages/mcp/src/server.mjs` 解析 stdio 行时未剥离。
7. **重复实现**：`severityRank` 在 `guard/src/engine.mjs` 与 `policy/src/policy.mjs` 各写一份，存在漂移风险。
8. **测试覆盖不均**：13 个 package 中 12 个有自己的 test 目录，唯 `packages/inventory` 没有，其正确性只靠根目录 `test/inventory.test.mjs`、`inventory-report.test.mjs`、`inventory-page.test.mjs`、`collection-review.test.mjs` 覆盖。
9. **验证证据偏薄**：`docs/verification.md` 记录缓存优化把 p50 从 29.6 ms 降到 1.1 ms（并坦率承认原 50 ms 预算"宽松到能容忍 30 倍退化"），但 claim extractor 的 100% 精度 / 89% 召回只基于 12 条样本、且标签出自作者本人，主观性风险较高。

**总体评价**：架构分层清晰、命名与风格统一、防御性校验扎实（零依赖约束、体积上限、回环绑定、限流），CI 覆盖 ubuntu/windows/docker/minimum-node 四平台矩阵并含基准测试与自扫描，工程质量高于同类项目平均水平。主要风险集中在**一致性细节**（SARIF 口径、verdict 归一、BOM 处理）与**可复现性**（locale 依赖排序）两处，建议优先修复第 2–4 项。