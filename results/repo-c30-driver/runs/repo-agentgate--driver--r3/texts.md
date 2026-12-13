

<!-- round 1: first, 123 s, cut=False -->
本轮进展（第 1 轮）：已读取 `package.json`、`bin/agentgate.mjs`（前 160 行）与 `README.md` 全文（414 行），并用 glob 摸清 `packages/` 下 12 个包（guard / collect / policy / gateway / history / service / verify / inventory / watch / pack / mcp / backup / release）与 `site/`、`scripts/`、`deploy/` 的目录结构。已确认项目核心定位是「agent 所调用工具的控制面」：清单（collect）→ 证据（index）→ 策略（policy/guard）→ 执行（CI action + stdio gateway），核心不变量是 `clean` 只在所有检查都真正跑完时才允许发出，否则退化为 `incomplete`（退出码 2）。下一步计划：精读 `packages/guard/src/engine.mjs`、`packages/policy/src/evaluate.mjs`、`packages/service/src/server.mjs`、`packages/gateway/src/proxy.mjs` 与 `packages/collect/scripts/build-index.mjs`，收集具体代码质量问题（重复解析、错误处理、路径/安全处理、测试覆盖）后再产出 800 字中文报告。

<!-- round 2: resume, 249 s, cut=False -->
本轮（第 2 轮）继续顺调用链精读了 8 个源文件：`guard/src/engine.mjs`、`policy/src/evaluate.mjs`、`policy/src/policy.mjs`、`gateway/src/proxy.mjs`、`service/src/server.mjs`、`collect/src/execution.mjs`、`guard/src/fs-scan.mjs`、`guard/src/checks/index.mjs`+`mcp-config.mjs`，并核对了 `guard/test/invariant.mjs`。

关键发现（可写进报告的证据）：

- **核心不变量的实现位置已确认**：`engine.mjs:runScan()` 把 `checksFailed.length > 0` 直接判为 `incomplete`，`exitCodeFor()` 在 incomplete 时无条件返回 2、忽略 `--fail-on`；`policy/src/evaluate.mjs:evaluate()` 用 `checksFailed || evidenceMissing || executionIncomplete || malformed` 四条并集复现同一规则，与 README 描述一致。
- **发现具体重复**：严重度等级表在 4 处各自定义（`guard/src/engine.mjs:10 ORDER`、`policy/src/policy.mjs:12 RANK`、`collect/scripts/build-index.mjs:18 RANK`、`collect/scripts/scan-repos.mjs:103 rank`），没有共享模块，属于一致性风险。
- **`gateway/src/proxy.mjs` 的真实缺陷**：JSON-RPC 批量请求被整批拒绝时，回包写成 `{jsonrpc:"2.0", id:null, error:...}`，而批量请求规范要求回包是数组；且 `stats.refused += calls.length` 把整批都记为 refused；`chunk.toString()` 逐块解码 UTF-8，多字节字符跨 chunk 会损坏；未监听 `child.on("error")`。
- **`service/src/server.mjs`**：SVG badge 对文本做了 `xml()` 转义（正确），但 `/badge/:name.svg` 在匹配数 ≠1 时返回 `unknown` 而非区分"缺失/歧义"；`loadIndex` 的 mtime+size 缓存无法识别"同尺寸同 tick 内改写"（代码注释已自认）。
- **测试形态问题**：`packages/guard/test/invariant.mjs` 是手写 `if (...) process.exit(1)` 脚本，不是 `node:test` 用例，却被塞进 `npm test` 的 `node --test` 列表里，与同目录 `*.test.mjs` 混用；`mcp-config.mjs` 的 `checkConfig` 用字符串正则判 secret（`looksLiteral` + 24 字符启发式），FP/FN 面较大但无 golden 文件级测试。

下一步（第 3 轮）：读 `bin/agentgate.mjs` 剩余部分（160–653 行）与 `collect/scripts/build-index.mjs`，确认 CLI 参数解析与 index 构建路径，然后产出 800 字中文报告。

<!-- round 3: resume, 359 s, cut=False -->
本轮（第 3 轮）读完 `bin/agentgate.mjs` 剩余部分（421–653）、`packages/history/src/ledger.mjs`、`packages/mcp/src/tools.mjs`，并核对了 `packages/gateway/test/proxy.test.mjs` 与全部 `packages/*/test/*` 清单。

新增结论（含对上轮说法的修正）：

1. **CLI 与 MCP 两条评估路径不一致（新发现，较重要）**：`bin/agentgate.mjs` 的 `recordsFor(root, indexPath)` 要求 index 记录的 `packages[].name` **和** `version` 都等于本地 `package.json` 才把记录喂给 `evaluate`；而 `packages/mcp/src/tools.mjs:checkProject()` 里的 `related = records.filter(r => r.packages.some(p => p.name === name))` 只比名字不比版本。同一项目在两条入口下可能给出不同 verdict，与 README 承诺的"同一策略"有出入。
2. **`--out` 写入策略不一致**：`inventory`/`discover`/`framework` 都用 `{ flag: "wx", mode: 0o600 }` 拒绝覆盖（`bin/agentgate.mjs:447,470,513` 附近），而 `check()` 里是裸 `writeFileSync(flags.out, rendered + "\n")`，会静默覆盖已有文件。
3. **`framework(args.flags).catch(...)`（bin 末段 dispatch）**：`framework()` 是同步函数且所有分支都 `process.exit`，`.catch` 实际永不执行；若哪天有分支不退出就会抛 `TypeError`。属于脆弱写法。
4. **`ledger.mjs:readLedger()` 用裸 `JSON.parse(raw[i])`**，任何一行损坏会让 `verifyLedger`/`summarize`/`history` 整体抛异常（与 `watch.mjs` 的容错处理不同）；另外 `backfill()` 是按日期追加但链的 `prev` 取决于追加顺序，补录旧日期会让链顺序与时间顺序不一致；`verifyLedger` 也没校验 `entry.day === capturedAt.slice(0,10)`。
5. **severity 词汇表分叉（修正/补充上轮的"4 处重复"）**：除了 4 份 `{critical:4,...}` 排名表，`mcp/src/tools.mjs` 的 `SEVERITIES` 含 `"unknown"`，而 `collect/src/execution.mjs` 的 `SEVERITIES` 不含 —— 同一概念两套枚举，`countFindings` 会把非法等级归入 `unknown`，`execution.normalizeComponent` 则直接判 failed。
6. **修正上轮对 proxy 的判断**：`packages/gateway/test/proxy.test.mjs:74-106` 显示 BOM 与 batch 两个回归都有测试（含断言 `error.message` 匹配 "batch containing a forbidden call"），所以 `id: null` 是刻意写法；但 JSON-RPC 2.0 要求批量请求的应答本身是数组，这里回的是单个对象，严格客户端可能拒收 —— 这条应作为"已知设计取舍"而非疏漏提出。
7. **测试覆盖分布**：`packages/*/test/` 共 53 个文件，52 个用 `node:test`，唯一例外是 `guard/test/invariant.mjs`（纯脚本 + `process.exit`）；`packages/inventory` 没有自己的 test 目录，其测试散落在仓库根 `test/inventory*.test.mjs`，目录约定不统一。

下一步（第 4 轮）：材料已足够，将整理并输出约 800 字的中文分析报告（问题定义 / 架构 / 核心模块职责 / 代码质量与风险）。

<!-- round 4: resume, 224 s, cut=False -->
本轮（第 4 轮）读了 `gateway/src/decide.mjs`、`service/src/limits.mjs`、`service/src/start.mjs`、`inventory/src/inventory.mjs`（前 130 行）、`collect/scripts/build-index.mjs`（前 120 行）、`verify/src/claims.mjs`，并交叉验证了一个指标缺陷。

本轮新增结论：

1. **确认一个真实 bug（文档承诺 vs 代码实现）**：`service/src/start.mjs:30` 写的是 `if (typeof history.gaps === "number") gauges.history_gaps = history.gaps`，但 `history.gaps` 来自 `history/src/ledger.mjs:summarize()`，是**数组**（`service/src/healthcheck.mjs:48` 正是按 `history.gaps.length` 使用）。因此 `agentgate_history_gaps` 这个 gauge 永远不会被输出，而 `docs/operations/deployment-runbook.md:375` 却把它列为可用指标 —— 恰好违反了项目自己"不承诺没有证据的东西"的原则。
2. **`start.mjs` 的小低效**：`for (const name of Object.keys(securityHeaders())) res.setHeader(name, securityHeaders()[name])` 在循环里每次调用都重新构造一次 `securityHeaders()`；且响应头只有 `nosniff/referrer-policy/cache-control`，对同域提供的 `inventory.html` 等 HTML 页面没有设置 CSP（`server.mjs` 只对 badge 做了 XML 转义）。
3. **`decide.mjs` 复用命名**：运行时工具名匹配直接调用 `policy/src/policy.mjs:matchesServer(pattern, toolName)` —— 函数名是"server"语义、被用于 tool 名；且该 glob 只支持单个 `*`（`a*b*c` 这类模式直接返回 false，即"永不匹配"），策略写错时不会报错、只会静默不生效。`filterTools` 里 `name === ""` 的工具会被判为 refused 并从列表移除，而不是保留并标注无法判定。
4. **严重度枚举第 5 份副本**：`inventory/src/inventory.mjs:6` 又定义了一份 `SEVERITIES = ['critical','high','medium','low','info']`；`collect/scripts/build-index.mjs:18-21` 除了 `RANK` 还额外维护 `UNMEASURED = ["unknown"]`。加上前几轮记的 4 份 `RANK`，同一概念现在确认有 5 处列表 + 1 处 UNMEASURED，且 `mcp/src/tools.mjs` 的列表含 `unknown`、其余不含 —— 这是"多包各自为政"的系统性问题，不是单点疏漏。
5. **`build-index.mjs` 的判定逻辑值得肯定并值得记录**：`deriveVerdict` 显式把 `findings 为空但 status=findings`、以及任何未登记 severity 判为 `incomplete`（注释说明这是修正"32 条把 unknown 当 info 发布成 clean"和"871 条被错误降级"两次事故）；`aggregateVerdict` 只对 `clean` 施加 `canBeClean(execution)` 门禁，`findings` 不再被完成度门禁 —— 与 README 说法一致，属实现与叙事对齐的正面证据。
6. `verify/src/claims.mjs`：`splitSentences` 用 `(?<=[。!?!?\.;])` 断句，对英文缩写（"v1.0"、"e.g."）会误切；`unmask` 用 `<<u0>>` 占位符，若原文本身含该字面串会被错误还原。属正则启发式的固有脆弱面，非阻塞问题。

下一步（第 5 轮）：材料已充分（README + bin + 12 个包中 10 个的源码 + 测试分布 + 多处具体缺陷），若驱动继续，将输出约 800 字中文最终报告。

<!-- round 5: resume, 282 s, cut=False -->
本轮（第 5 轮）读了 `packages/policy/src/sarif.mjs`、`packages/guard/src/api.mjs`、`.github/workflows/test.yml`、`.github/workflows/action-verify.yml`、`action.yml`（前 60 行），并确认仓库内没有任何 lint/类型配置。

本轮新增结论：

1. **`action.yml` 存在 GitHub Actions 脚本注入面**：`run:` 块里 `--root "${{ inputs.path }}"`、`--policy "${{ inputs.policy }}"`、`--out "${{ inputs.sarif-file }}"` 都是把 `inputs` 直接插值进 bash 脚本（只有 `index` 通过 `AG_INPUT_INDEX` 环境变量传递）。对于安全产品，这属于典型 hardening 缺口——恶意 PR 把 `policy` 写成 `x"; curl evil; #` 即可在 runner 上执行命令。建议所有 input 一律走 `env:`。
2. **`action.yml` 与 CLI 的能力差异**：action 只在 `policy` 非空时才走 `check --format sarif`，否则退化为纯 scanner 运行；`action-verify.yml` 也只验证「有 policy 且应失败」这一条路径，`comment`/`report-file` 输入的实际行为没有对应断言（只断言了 `exit-code` 与 sarif 内容含 `AG-MCP-010`、`AG-MCP-014`）。
3. **`sarif.mjs` 的具体缺陷**：`toSarif()` 生成的 `runs[0].tool.driver` 只有 `name`/`version`，**没有 `rules` 数组**，GitHub code scanning 无法把 `ruleId` 链接到规则文档；同时 `results[].locations` 只写 `artifactLocation.uri`，丢弃了 `evaluate()`/`runScan()` 已经算出来的 `line` 字段（`engine.mjs` 明确保留 `line`，SARIF 里却丢了行号）。
4. **CI 结构（正面）**：`test.yml` 有 4 个 job（ubuntu / windows / minimum-node / docker），ubuntu 与 windows 各跑一遍完整 acceptance（M1–M5 + bench + corpus regression + check-zero-deps + sbom + deploy rehearsal），`minimum-node` 用 Node 20 守住 `engines` 下限；并且工作流自身用 pyyaml 校验所有 yml 可解析。这是该项目工程质量的主要证据。
5. **无静态检查**：仓库内没有 `.eslintrc*`/`eslint.config.*`/`.prettierrc*`/`tsconfig.json`（glob 返回空），`package.json` 也没有 `lint` script。12 个包、纯 JS、无类型无 lint，等于把风格与低级错误完全交给约定；结合前几轮发现的「5 份 severity 列表」「`history_gaps` 类型误判」，缺少 lint/类型检查是这类重复问题的根因之一。

下一步（第 6 轮）：证据已充分（README、bin、12 个包中 11 个源码、`.github` 工作流、`action.yml`、测试分布），将整合四轮发现输出约 800 字中文分析报告。

<!-- round 6: resume, 10 s, cut=False -->
[API Error: the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 7: resume, 10 s, cut=False -->
[API Error: the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 8: resume, 10 s, cut=False -->
[API Error: the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 9: resume, 5 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 10: resume, 5 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 11: resume, 5 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 12: resume, 5 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 13: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 14: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 15: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 16: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 17: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 18: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 19: resume, 5 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 20: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 21: resume, 6 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 22: resume, 5 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 23: resume, 4 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 24: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 25: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 26: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 27: resume, 3 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 28: resume, 3 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 29: resume, 3 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 30: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 31: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 32: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 33: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 34: resume, 3 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 35: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 36: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 37: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 38: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 39: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 40: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 41: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 42: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 43: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 44: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 45: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 46: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 47: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 48: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 49: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 50: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 51: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 52: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 53: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 54: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 55: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 56: resume, 2 s, cut=False -->
[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that the prompt fits the context; the context is shared by concurrent requests, so it may also be full right now (retry later).]

<!-- round 57: resume, 311 s, cut=True -->
