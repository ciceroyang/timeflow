

<!-- round 1: first, 214 s, cut=False, new conversation=False, refused=False -->
本轮进展：已通读 README（414 行，含中英双语、docs/spec 索引）与 package.json，确认这是一个 npm 工作区单体仓库（`@zhiliangtech/agentgate` v0.6.0，AGPL-3.0，Node ≥20，零运行时依赖），并确认 packages 下 13 个模块（guard / collect / policy / gateway / history / service / verify / inventory / watch / pack / release / backup / mcp）与 `bin/agentgate.mjs`（653 行单文件 CLI 入口）的真实构成。

已深入阅读四段核心实现，验证了 README 宣称与代码一致：`guard/src/engine.mjs` 用 `checksFailed → verdict:"incomplete"`（退出码 2 且刻意忽略 `--fail-on`）来落实「clean 只在全部检查运行时才产出」这一核心不变量；`policy/src/evaluate.mjs` 把 scan 结果、index 记录、`scanExecution` 完整性三路合并成同样的三态判定；`service/src/server.mjs` 用 mtime+size 缓存索引、并在 index 缺失时返回 503 而非空结果；`gateway/src/proxy.mjs` 处理了 BOM、JSON-RPC batch 整体拒绝等真实 fail-open 场景。

注意到若干可写入报告的质量线索：`evaluate.mjs` 读取 `policy.pinPackages` 而 README 示例写的是 `pinnedPackages`（字段命名疑有不一致，待下一轮核对 `policy.mjs` 的解析逻辑）；`loadIndex` 在 `statSync`/`JSON.parse` 失败时静默 `continue`，可能掩盖损坏索引；`verify/src/check.mjs` 中 `citationProblems` 返回的 `"pending"` 状态不在其声明的 supported/contradicted/unchecked 三态内。

下一轮计划：核对 `policy/src/policy.mjs` 的字段校验、`collect` 侧的 index 构建与 `execution.mjs` 完整性校验，以及 guard 的 checks 实现，以补全「核心模块职责」与「风险」两节，随后产出 800 字中文报告。

<!-- round 2: resume, 213 s, cut=False, new conversation=False, refused=False -->
本轮沿调用链向下核对了 policy 层与 collect 的执行凭证层，并抽查了 guard 的检查实现与测试。

核对结果修正/补充了上一轮的疑问：`packages/policy/src/policy.mjs:22` 的 `normalizePolicy` 确实把字段读作 `pinPackages: required.pinnedPackages === true`，即**外部 JSON 用 `pinnedPackages`、内部对象用 `pinPackages`**，是有意的映射而非 bug；但 `normalizePolicy` 只白名单读取固定键、不做未知键校验，所以 `threshold` 写错（如 `threshhold`）会被静默降级为默认值——这与 README 承诺的「显式指定的策略读不出来就是错误，因为那是个拼写错误」只覆盖了文件不可读，没覆盖字段拼错，是文档与实现的一个真实缝隙。另一处不一致：`normalizePolicy` 缺省 `threshold` 时取 `"high"`，而 `DEFAULT_POLICY_DOC`（无策略文件时用的内置默认）写的是 `"medium"`，同一「默认」语义在两处取值不同。

`packages/collect/src/execution.mjs` 是整套「clean 必须有据」主张的落地核心：`componentComplete()` 要求 `status==="completed" && output_present && output_parseable && semantic_consistency==="ok"` 四条件同时成立，`validateScanExecution()` 还会重算 `required/completed/failed` 三个计数并与声明值对账（不一致即 `ok:false`），字段命名刻意对齐上游 modelcontextprotocol/registry#1404 的 snake_case 而其余代码用 camelCase——这种「外部契约保留原名、内部统一风格」的做法值得在报告里点出。

代码质量方面新发现：`severityRank` 在 `guard/src/engine.mjs`（`ORDER` + `hasOwnProperty`）与 `policy/src/policy.mjs`（`RANK` + `=== undefined`）重复实现，两份真值表需人工同步；`guard/src/fs-scan.mjs` 的 `walk()` 在 `maxFiles`（默认 2000）处直接 `return` 截断且不回报截断事实，与项目「未测量必须显式暴露」的核心不变量存在张力（`makeReader` 对超大文件反而正确地抛错并让 scan 变 incomplete，处理不对称）。

本轮还确认了 `.github/workflows` 有 test/publish/pages/action-verify 四条流水线，以及 `packages/mcp/src/server.mjs` 明确把日志全部走 stderr、对超大消息与非法 JSON 都有显式错误分支。下一轮计划读 `.github/workflows/test.yml` 与 `packages/watch/src/watch.mjs`，核对 CI 实际执行的测试范围与链式归档的实现，然后开始撰写 800 字中文报告。

<!-- round 3: resume, 147 s, cut=False, new conversation=False, refused=False -->
本轮读了 CI 配置、`packages/watch`、`packages/history/ledger.mjs`、`collect/scripts/build-index.mjs` 与 `inventory/src/inventory.mjs`。

`.github/workflows/test.yml` 有 4 个 job（ubuntu test / windows / docker / minimum-node），覆盖面比常见项目宽：除了 `npm test`，还跑 M1–M5 五个 acceptance 脚本、`bench.mjs 20000 100` 性能门槛、`check-zero-deps.mjs`、SBOM 生成校验、`rehearse-deploy.mjs` 和对自己仓库的 `agent-guard` 自扫。windows job 的注释直接记录了一次真实事故（"The suite was green here and had 39 failing cases on Windows"），并把平台相关用例改为在对应平台上断言而非静默跳过——这是我目前看到的、最能说明工程成熟度的证据。

`watch.mjs` 与 `history/ledger.mjs` 共用同一个 `hashOfLine`（避免两套哈希规则漂移），`appendWatch` 先写 `snapshots/<sha256>.json` 再追加 jsonl 行，`verifyWatch` 把 `pruned`（快照被清理）与 `chain`/`snapshot` 不一致区分开、只有后者判定失败——设计是对的。但两处 `readWatch` / `readLedger` 都是 `JSON.parse(raw[i])` 且**没有 try/catch**：单行损坏会让整个归档读取抛出异常，`--verify` 无法区分"链断了"和"文件读坏"；且 `appendFileSync` 无文件锁，并发调用可能写出分叉的 `prev`。

`collect/scripts/build-index.mjs` 里 `deriveVerdict` 显式把 `unknown` 与任何不在 `RANK` 中的 severity 归为 unmeasured，注释里写明这是修掉真实历史缺陷（"thirty-two records whose only finding was 'could not determine' were published as clean"，以及 871 条被误标 incomplete）；`aggregateVerdict` 明确只对 `clean` 施加 scanner 完整性门槛、`findings` 不受门槛——这一层修正了我上一轮的印象：项目并非只有 `guard/engine.mjs` 一处实现三态，`policy/src/policy.mjs`、`guard/src/engine.mjs`、`collect/scripts/build-index.mjs` 各有一份 `RANK` 真值表，共三处需人工同步。

另外发现一处 i18n 不一致：`inventory/src/inventory.mjs` 通过 `options.locale` 双语产出错误文案，而 `watch.mjs:126` 的 `throw new Error("不认识的推送格式：…")` 与 `guard` 的英文文案没有统一策略。下一轮计划读 `bin/agentgate.mjs` 剩余部分（160–653 行，命令分发与参数校验），核对 CLI 命令表与 README 声明是否一致，然后开始写报告。

<!-- round 4: fresh, 317 s, cut=True, new conversation=True, refused=False -->
Now I'll get the complete test inventory and read a core file not yet examined.

<!-- round 5: closing, 167 s, cut=False, new conversation=False, refused=False -->
# agentgate 代码分析报告

**（仓库：`C:\Users\1\Desktop\github\timeflow\_ref\repos\agentgate`，`@zhiliangtech/agentgate` v0.6.0，AGPL-3.0，Node ≥20，零运行时依赖）**

## 一、这个项目解决什么问题

它针对的是「AI Agent 供应链与配置可信性」问题：一台机器/一个仓库里到底装了哪些 MCP server、它们的配置与依赖是否安全，以及**这些结论有没有依据**。项目最核心的主张是拒绝二值结论，改用三态判定 `clean / findings / incomplete`，并把「没测到的东西必须显式暴露」写成硬约束——例如 `guard/src/engine.mjs` 在 `checksFailed` 时强制返回 `verdict:"incomplete"`、退出码 2，且刻意忽略用户传入的 `--fail-on`，使「clean」只能在全部检查真实运行时才产出。`collect/src/execution.mjs` 的 `componentComplete()` 进一步要求 `status==="completed" && output_present && output_parseable && semantic_consistency==="ok"` 四条件同时成立，`validateScanExecution()` 还会重算 `required/completed/failed` 与声明值对账。

## 二、整体架构

npm workspace 单体仓库：`bin/agentgate.mjs`（653 行单文件 CLI）作为统一入口，向下分发到 13 个 package（guard / collect / policy / gateway / history / service / verify / inventory / watch / pack / release / backup / mcp）。数据流大致是：`guard` 扫描产出结果 → `collect` 汇总并构建索引 → `policy` 依据策略文件判定 → `service` 以 HTTP 暴露 → `history`/`watch` 沉淀链式归档 → `mcp` 把只读查询能力交给 Agent 客户端。CI 有 4 条流水线（ubuntu test / windows / docker / minimum-node），除 `npm test` 外还跑 M1–M5 acceptance 脚本、`bench.mjs 20000 100` 性能门槛、`check-zero-deps.mjs`、SBOM 校验、`rehearse-deploy.mjs`，以及对自身仓库的 `agent-guard` 自扫；windows job 的注释直接记录了一次真实跨平台事故（"The suite was green here and had 39 failing cases on Windows"），并把平台相关用例改为在对应平台断言而非静默跳过。

## 三、核心模块职责

- **guard**：配置发现与检查。`discover.mjs` 枚举各工具配置（`known-configs.mjs` 定义候选路径，`codex-toml.mjs` 解析 TOML），把「读不到/解析失败」的文件保留在 `sources` 里带 reason，并据此把 `incomplete` 置真；`urlOf/hostOf` 刻意丢弃 path 与 query，因为里面常带 token。`checks/` 下按主题分工（mcp-config、transport、tool-description、agent-settings、install-hooks、supply-chain、source-injection、content-injection、a2a），`engine.mjs` 聚合，`report.mjs`/`api.mjs` 输出。
- **collect**：`build-index.mjs` 建索引（`deriveVerdict` 显式把 `unknown` 与不在 `RANK` 内的 severity 归为 unmeasured，注释写明这是修掉历史缺陷——32 条唯一结论是"could not determine"的记录曾被发布为 clean）、`coverage.mjs` 算覆盖率、`execution.mjs` 管执行凭证。
- **policy**：`policy.mjs` 归一化策略文档，`evaluate.mjs` 三路合并（scan 结果 + index 记录 + scanExecution 完整性）。
- **gateway**：`proxy.mjs` 处理 JSON-RPC（BOM、batch 整体拒绝），`decide.mjs` 做放行决策。
- **service**：`server.mjs` 用 mtime+size 缓存索引、index 缺失时返回 503 而非空结果；另有 `limits/healthcheck/alert/observability/start`。
- **history / watch**：链式归档，二者共用同一个 `hashOfLine` 避免哈希规则漂移，`verifyWatch` 区分 `pruned` 与链损坏。
- **verify**：`check.mjs`/`deps.mjs`/`sbom.mjs`/`claims.mjs` 做声明对账。
- **mcp**：`server.mjs` 日志全走 stderr，`tools.mjs` 为每个工具写 `readOnlyHint` 与由实际返回值反推的 `structuredContent` schema。

## 四、代码质量问题与风险

1. **真值表三处重复**：severity 排序在 `guard/src/engine.mjs`（`ORDER` + `hasOwnProperty`）、`policy/src/policy.mjs`（`RANK` + `=== undefined`）、`collect/scripts/build-index.mjs`（`deriveVerdict` 的 `RANK`）各写一份，靠人工同步，是分级判定漂移的高风险点。
2. **策略字段校验有缝隙**：`normalizePolicy`（`policy.mjs:22`）只白名单读取固定键、不校验未知键，`threshhold` 这类拼写错误会静默降级为默认值；且缺省 `threshold` 在 `normalizePolicy` 取 `"high"`，而内置 `DEFAULT_POLICY_DOC` 写 `"medium"`，同一「默认」语义两处不同。外部 JSON 用 `pinnedPackages`、内部对象用 `pinPackages`，属有意映射但增加误用面。
3. **截断不回报**：`guard/src/fs-scan.mjs` 的 `walk()` 在 `maxFiles`（默认 2000）处直接 `return` 截断且不记录该事实，与「未测量必须显式暴露」的核心不变量相冲突；而 `makeReader` 对超大文件反而正确抛错并让 scan 变 incomplete，处理不对称。
4. **归档读取无容错**：`watch.mjs` 的 `readWatch` 与 `history/ledger.mjs` 的 `readLedger` 都是 `JSON.parse(raw[i])` 且无 try/catch，单行损坏会让整个归档读取抛出，`--verify` 无法区分「链断了」与「文件读坏」；`appendFileSync` 无文件锁，并发写入可能写出分叉的 `prev`。
5. **状态集越界**：`verify/src/check.mjs` 的 `citationProblems` 会返回 `"pending"`，超出其声明的 supported/contradicted/unchecked 三态。
6. **其他**：`mcp/src/tools.mjs` 用 `../../inventory/src/inventory.mjs` 这类相对路径跨包 import，绕过了 workspace 包名解析，包边界形同虚设；`backup.mjs` 的 `walk()` 无深度/软链防护、`sha256OfFile` 用 `readFileSync` 整文件入内存；i18n 策略不统一（`inventory.mjs` 支持 `options.locale` 双语，`watch.mjs:126` 只有中文，guard 全英文）。
7. **测试覆盖缺口**：全仓 54 个测试文件，覆盖 guard(11)、collect(12)、service(8)、policy(6)、verify(4)、mcp(2)、gateway(2+fixture)、history(2)、watch/backup/pack/release(各 1)，但 **`packages/inventory` 没有 test 目录**，`inventory.mjs`/`report.mjs`/`web.mjs` 无直接单测；`guard/src/report.mjs`、`known-configs.mjs` 亦无专属测试。

**总体评价**：工程成熟度较高（零依赖、多平台 CI、性能门槛、自扫、不变量测试 `guard/test/invariant.mjs`），核心不变量在多处实现中一致落地；主要风险集中在「真值表重复」「静默降级/静默截断」这类与项目自身主张相矛盾的细节上。

<!-- round 6: polish, 102 s, cut=False, new conversation=False, refused=False -->
# agentgate 代码分析报告（最终版）

**仓库**：`C:\Users\1\Desktop\github\timeflow\_ref\repos\agentgate` — `@zhiliangtech/agentgate` v0.6.0，AGPL-3.0，Node ≥20，零运行时依赖，npm workspace 单体仓库。

## 一、解决什么问题

面向 **AI Agent 的供应链与配置可信性审计**：一台机器/一个仓库里装了哪些 MCP server、配置与依赖是否安全，以及**结论有没有凭据**。它的核心主张是拒绝「安全/不安全」二值，改用三态 `clean / findings / incomplete`，并把「没测到必须显式暴露」写成硬约束：`guard/src/engine.mjs` 在 `checksFailed` 时强制 `verdict:"incomplete"`、退出码 2 且刻意忽略 `--fail-on`；`collect/src/execution.mjs` 的 `componentComplete()` 要求 `status==="completed" && output_present && output_parseable && semantic_consistency==="ok"` 四条件同时成立，`validateScanExecution()` 还会重算 `required/completed/failed` 与声明值对账，字段命名刻意对齐上游 modelcontextprotocol/registry#1404 的 snake_case。`collect/scripts/build-index.mjs` 的 `deriveVerdict` 注释写明这是修掉真实历史缺陷（32 条唯一结论为"could not determine"的记录曾被发布为 clean，另有 871 条被误标 incomplete）。

## 二、整体架构

`bin/agentgate.mjs`（653 行单文件 CLI）为统一入口，向下分发到 13 个 package：guard / collect / policy / gateway / history / service / verify / inventory / watch / pack / release / backup / mcp。数据流：guard 扫描 → collect 建索引 → policy 判定 → service 以 HTTP 暴露 → history/watch 沉淀链式归档 → mcp 向 Agent 客户端提供只读查询。CI 有 4 条 job（ubuntu test / windows / docker / minimum-node），除 `npm test` 外还跑 M1–M5 acceptance、`bench.mjs 20000 100` 性能门槛、`check-zero-deps.mjs`、SBOM 校验、`rehearse-deploy.mjs` 与对自身仓库的 `agent-guard` 自扫；windows job 注释记录了一次真实跨平台事故（"The suite was green here and had 39 failing cases on Windows"），并把平台相关用例改为在对应平台断言而非静默跳过。

## 三、核心模块职责

- **guard**：配置发现与检查。`discover.mjs` 依 `known-configs.mjs` 枚举候选路径（TOML 由 `codex-toml.mjs` 解析），把「读不到/解析失败」的文件保留在 `sources` 中带 reason 并据此置 `incomplete`；`urlOf/hostOf` 刻意丢弃 path 与 query（常含 token）；`checks/` 按主题分工（mcp-config、transport、tool-description、agent-settings、install-hooks、supply-chain、source-injection、content-injection、a2a），`engine.mjs` 聚合、`api.mjs`/`report.mjs` 输出。
- **collect**：`build-index.mjs` 建索引、`coverage.mjs` 算覆盖率、`execution.mjs` 管执行凭证。
- **policy**：`policy.mjs` 归一化策略文档，`evaluate.mjs` 合并 scan 结果 + index 记录 + scanExecution 三路。
- **gateway**：`proxy.mjs`（处理 BOM、JSON-RPC batch 整体拒绝）、`decide.mjs` 放行决策。
- **service**：`server.mjs` 以 mtime+size 缓存索引、index 缺失时返 503 而非空结果，另有 limits/healthcheck/alert/observability/start。
- **history / watch**：链式归档，共用同一 `hashOfLine` 避免哈希规则漂移；`verifyWatch` 区分 `pruned` 与链损坏，仅后者判失败。
- **verify**：`check.mjs`/`deps.mjs`/`sbom.mjs`/`claims.mjs` 做声明对账。
- **mcp**：`server.mjs` 日志全走 stderr、对超大消息与非法 JSON 有显式错误分支；`tools.mjs` 声明 `READ_ONLY` 提示，并由实际返回值反推 `structuredContent` schema。

## 四、质量问题与风险

1. **severity 真值表三处重复**：`guard/src/engine.mjs`（`ORDER` + `hasOwnProperty`）、`policy/src/policy.mjs`（`RANK` + `=== undefined`）、`collect/scripts/build-index.mjs`（`deriveVerdict` 内 `RANK`），靠人工同步，是分级漂移的高风险点。
2. **策略字段静默降级**：`policy.mjs:22` 的 `normalizePolicy` 只白名单读固定键、不校验未知键，`threshhold` 类拼错静默取默认值——README 承诺「显式策略读不出来就是错误」只覆盖文件不可读，未覆盖字段拼错；且缺省 `threshold` 在 `normalizePolicy` 为 `"high"`、`DEFAULT_POLICY_DOC` 为 `"medium"`，同一语义两处取值不同。
3. **截断不回报**：`guard/src/fs-scan.mjs` 的 `walk()` 在 `maxFiles`（默认 2000）直接 `return` 且不记录截断，与项目自身「未测量必须暴露」的不变量冲突；`makeReader` 对超大文件反而正确抛错，处理不对称。
4. **归档读取无容错**：`watch.mjs` 的 `readWatch` 与 `history/src/ledger.mjs` 的 `readLedger` 均 `JSON.parse(raw[i])` 且无 try/catch，单行损坏即令整档读取抛异常，`--verify` 无法区分「链断」与「文件坏」；`appendFileSync` 无锁，并发可写出分叉 `prev`。
5. **状态集越界**：`verify/src/check.mjs` 的 `citationProblems` 返回 `"pending"`，超出其声明的 supported/contradicted/unchecked 三态。
6. **其他**：`mcp/src/tools.mjs` 以 `../../inventory/src/inventory.mjs` 形式跨包相对 import，绕过 workspace 包名解析，包边界形同虚设；`backup.mjs` 的 `walk()` 无深度/软链防护、`sha256OfFile` 用 `readFileSync` 整文件读入内存；i18n 不统一（`inventory.mjs` 支持 `options.locale` 双语，`watch.mjs:126` 仅中文，guard 全英文）。
7. **测试缺口**：全仓 54 个测试文件（guard 11 / collect 12 / service 8 / policy 6 / verify 4 / mcp 2 / gateway 2+fixture / history 2 / watch、backup、pack、release 各 1，另有 `guard/test/invariant.mjs` 专测不变量），但 **`packages/inventory` 无 test 目录**，`inventory.mjs`/`report.mjs`/`web.mjs` 无直接单测。

**结论**：工程成熟度较高（零依赖、多平台 CI + 性能门槛 + 自扫 + 不变量测试），核心不变量在 guard / policy / collect 多层一致落地；主要风险集中于「真值表重复」「静默降级 / 静默截断 / 静默抛错」这类与项目自身主张相矛盾的细节，以及 inventory 层缺测。