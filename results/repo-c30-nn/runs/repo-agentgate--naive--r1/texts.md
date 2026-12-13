

<!-- round 1: first, 585 s, cut=False -->
已读完 README、CI 配置与全部核心包源码（guard/policy/gateway/service/history/collect/verify 及 bin CLI）。以下是分析报告。

---

# agentgate 仓库分析报告

## 一、它解决什么问题

`@zhiliangtech/agentgate`（v0.6.0，AGPL-3.0，Node ≥20，**零第三方依赖**）把自己定位为「agent 所运行工具的控制平面」。它针对的痛点是 MCP 生态的供应链不可审计：注册表里上万条 server 记录，真正能被静态审计的只是少数，而安全扫描器最常见的失效模式是「没人做的事让构建变绿」。

因此项目立了一条贯穿全库的不变式：**只有在所有检查都真的跑过时才允许输出 `clean`；任何测不到的部分是 `unmeasured`，带未测部分的产物是 `incomplete`，绝不能伪装成通过**。退出码固定为 0=clean / 1=findings / 2=incomplete，且 2 不受 `--fail-on` 影响（`packages/guard/src/engine.mjs:exitCodeFor`）。

## 二、整体架构

单一 CLI 入口 `bin/agentgate.mjs`（653 行）用顶层 if/else 分发 13 个命令（serve / refresh / check / audit / inventory / discover / framework / pack / watch / diff / mcp / proxy / version），向下串起六条流水线：

**采集 → 证据索引 → 策略评估 → 运行时强制 → 历史留痕 → 对外服务**。数据面是 `data/index.json`（每条记录带 `scan-execution/v1` 块，字段刻意对齐 modelcontextprotocol/registry#1404）；CI 侧有 4 个 job（Ubuntu 全量测试+M1~M5 验收+20k 基准+自扫、Windows、Docker、Node 20 下限），并用 `scripts/check-zero-deps.mjs` 反向证明没有裸 import。

## 三、核心模块职责

| 包 | 职责 |
|---|---|
| `guard` | 扫描器：`engine.mjs` 收集 9 个 check（mcp-config、install-hooks、content-injection、transport、tool-description、supply-chain、agent-settings、a2a、source-injection），`fs-scan.mjs` 提供 16MB 上限读取器（超大文件抛错而非静默跳过，从而把扫描标为 incomplete）；`corpus/` 有正/负样例与 `regression.mjs` |
| `collect` | 从 `registry.modelcontextprotocol.io` 分页取 census、抓 npm manifest、分类 GitHub 仓库，`src/execution.mjs` 用 `componentComplete()` 判定「扫描是否真的完成」，`build-index.mjs` 合成索引 |
| `policy` | `policy.mjs` 定义 `agentgate.policy/v1`（刻意不用正则、只支持精确名与 `a/*` glob）；`evaluate.mjs` 把 scan + index 记录合成三值结论，未测证据会「传染」整个结果；另有 SARIF、中英 HTML 报告、AI-CAIQ 58 条映射 |
| `gateway` | stdio 代理：`decide.mjs` 按 `forbiddenTools` 判定，`proxy.mjs` 本地拒答被禁调用、从 `tools/list` 摘掉禁用工具，并把每个决策写 jsonl |
| `service` | 只读 HTTP API：`server.mjs` 按 mtime+size 缓存索引、SVG badge 做 XML 转义；`start.mjs` 对请求体一律 413、`/metrics` 仅回环地址可读 |
| `history` | `ledger.mjs` 追加式哈希链账本（`prev` 指向前一行 hash，快照按内容寻址），`diff.mjs` 检测「版本没变但证据变了」的静默变更 |
| `verify` | 三值声明核查（supported / contradicted / unchecked），刻意不给置信度分数 |

## 四、代码质量问题与风险

1. **workspaces 名不副实**：根 `package.json` 声明 `workspaces: ["packages/*"]`，但 12 个包目录里只有 `guard` 与 `verify` 有 `package.json`。其余包靠相对路径互相 import（如 `policy/evaluate.mjs` 里 `import "../../collect/src/execution.mjs"`），既无法独立发布，也让包边界形同虚设。
2. **重复实现**：`severityRank`/`RANK` 在 5 处各写一份（guard/engine、policy/policy、collect/mcp-audit、build-index、scan-repos），severity 词表一旦扩展要改 5 处；HTML 转义在 `service` 的 `xml()` 与 `policy/html-report.mjs` 的 `esc()` 又各一份。
3. **一个真实缺陷**：`bin/agentgate.mjs` 末尾 `framework(args.flags).catch(...)`，而 `framework()`（468 行）是同步函数、返回 `undefined`，`.catch` 永不生效——只因函数内部先 `process.exit(0)` 才没抛 TypeError。此外退出码风格不统一：`check` 用 `process.exit`，`inventory`/`discover` 用 `process.exitCode`。
4. **CLI 参数解析过弱**：`parse()` 只支持 `--flag value`，`--port=8080` 会被解析成名为 `port=8080` 的布尔 flag；布尔与字符串靠「下一个 token 是否以 `--` 开头」猜测。
5. **gateway 健壮性**：`proxy.mjs` 只监听 `child.on("exit")`，没有 `error` 处理器——spawn 失败（命令不存在）会以未捕获异常崩掉进程，且日志里一条决策都没有。`chunk.toString()` 逐块转换会拆坏跨块的多字节 UTF-8；写 `stdin`/`stdout` 未处理背压。批量拒绝时回写 `id: null` 的单个对象，而 JSON-RPC 要求 batch 应答为数组。
6. **用文件名而非字段判定样本**：`mcp`/`pack` 靠 `path.indexOf("sample-index.json")` 判断是否演示索引，重命名文件即误判。
7. **Dockerfile 偏胖且以 root 运行**：`COPY . /app` 把 docs/site/tests 一并进镜像，无 `USER`、无 `HEALTHCHECK`。
8. **可维护性**：HTML/SVG 全靠字符串拼接生成；`site/*.html` 静态页被 `test/site.test.mjs` 之类测试绑定，文档改动会连带测试失败；注释密度极高且常以叙事口吻解释历史事故，噪声偏大。

**总体判断**：设计意图清晰、一致性很强（三值判据、fail-closed、验收脚本成体系），测试面（82 个 test 文件 + 多平台 CI）也扎实；主要风险集中在**工程化外壳**——workspaces 未真正建立、CLI 解析与进程异常处理偏弱、少量重复与一处死代码。这些不影响核心逻辑正确性，但会在多人协作与独立发布时开始付出代价。