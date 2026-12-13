

<!-- round 1: first, 753 s, cut=False -->
我已经读完 README、CLI 入口、guard/policy/gateway/service/collect/history/mcp/verify 各包，以及 CI、Dockerfile、action.yml 和 docs 中的能力/验证文档。下面是分析报告。

---

# agentgate 仓库分析报告

## 一、项目要解决的问题

agentgate（`@zhiliangtech/agentgate` v0.6.0，AGPL-3.0-only，零第三方依赖）面向的是 **AI Agent 所使用工具（主要是 MCP server）的供应链治理与合规取证**。它针对的核心痛点是"扫描器最常见的作弊：活儿没干完却报绿"。整个项目围绕一条不变式建立：

> `clean` 只有在**所有检查都真的跑过**时才允许输出；任何测不到的部分是 `unmeasured`，带未测部分的结果只能是 `incomplete`，绝不能是 `clean`。

因此它把"清单（inventory）→ 证据（evidence）→ 策略（policy）→ 执行（enforcement）"四件事拆开，并刻意提供**三值判据**（0 clean / 1 findings / 2 incomplete），且 `incomplete` 优先级高于 `findings`，降低 `--fail-on` 也无法把部分结果变成通过。`docs/capabilities.md` 还专门列出"外面提过但我们没做"的能力（Merkle 证明、Ed25519 签名、行为序列检测、4D 信任评分、SSO/RBAC/多租户），并明确"还没有第一个外部用户"——这种自我约束是该项目最有特色的部分。

## 二、整体架构

单入口 CLI `bin/agentgate.mjs`（653 行）扇出到 10 个内部目录，全部通过**相对路径 import** 串联，而非 npm workspace 解析：

```
bin/agentgate.mjs  →  serve / refresh / check / audit / inventory / discover
                      pack / watch / framework / diff / history / mcp / proxy
packages/guard     静态扫描器（9 个 check + 引擎 + corpus + GitHub Action）
packages/collect   MCP 注册表普查、包/仓库扫描、构建证据索引
packages/policy    策略解析与评估、SARIF、HTML 报告、AI-CAIQ 映射
packages/gateway   stdio 运行时策略拦截
packages/history   索引快照、差异比较、哈希链账本
packages/service   只读证据 HTTP API
packages/verify    跨模型结论核验（supported / contradicted / unchecked）
packages/inventory, pack, watch, release
```

数据流是清晰的**批处理管道**：`mcp-audit.mjs`（census）→ `guard-scan.mjs` → `build-index.mjs` → `data/index.json`，再由 service / inventory / pack / diff 消费同一份索引。运行时则是一条 stdio 中间人链路：`proxy.mjs` spawn 真实 server，双向按行解析 JSON-RPC。

## 三、核心模块职责

- **guard/src/engine.mjs**：`runScan` 逐个跑 check，**catch 后记入 `checksFailed` 并把 verdict 强制为 `incomplete`**——这条不变式是整个项目的地基，`invariant.mjs` 在 CI 单独断言。
- **guard/src/fs-scan.mjs**：`makeReader` 对 >16MB 文件**抛错而非静默跳过**，理由写得很好（静默跳过等于对没读过的东西报 clean）。
- **policy/src/policy.mjs + evaluate.mjs**：声明式策略（threshold / required.pinnedPackages / required.measuredEvidence / forbidden.*），`matchesServer` 故意只支持单个 `*` 通配，"不让策略文件变成一门程序"。
- **collect/src/execution.mjs**：`scanner_execution` 块刻意对齐 `modelcontextprotocol/registry#1404` 的 snake_case 字段名，`componentComplete` 要求 status/output_present/output_parseable/semantic_consistency 四项齐备才允许 `clean`。
- **history/src/ledger.mjs**：append-only JSONL，每行 `prev` 指向上一行 hash，快照按内容寻址（`snapshots/<sha256>.json`）；裁剪旧快照会被报为"not retained"而不是假装没发生过。
- **gateway/src/proxy.mjs + decide.mjs**：拒绝的调用本地应答 `-32001` 且不下发；`tools/list` 响应里过滤掉禁用工具；所有决策写 JSONL 日志。
- **service/src/server.mjs**：索引缺失返 503 而非返回空的安慰性答案；SVG badge 走 `xml()` 转义，避免注册表内容注入标记。

## 四、代码质量问题与潜在风险

1. **`bin/agentgate.mjs:622` 存在潜伏 TypeError**：`framework(args.flags).catch(...)`，但 `framework`（第 468 行）是**同步函数返回 `undefined`**。目前所有分支都以 `process.exit()` 收尾，才没暴露；一旦某条路径不再 exit，就会抛 `Cannot read properties of undefined`。
2. **workspaces 声明形同虚设**：`package.json` 声明 `workspaces: ["packages/*"]`，但 10 个目录里只有 `guard` 和 `verify` 有 `package.json`，且版本停在 **0.1.0 / 而根包 0.6.0**、许可证写成 **MIT 而根包 AGPL-3.0-only**——许可证与版本双重不一致，会随 `files: ["packages/"]` 一起发布出去。
3. **`exitCodeFor` 有两个不同签名**（`guard/src/engine.mjs` 带 `failOn`，`policy/src/evaluate.mjs` 不带），`severityRank`/`RANK`/`ORDER` 也在两处重复定义，是收敛点。
4. **proxy 健壮性缺口**：`spawn` 未注册 `child.on("error")`，命令不存在时进程会因未捕获 error 事件崩溃；`chunk.toString()` 逐块解码，多字节 UTF-8 跨 chunk 会被替换字符破坏（`mcp/protocol.mjs` 有 `MAX_LINE_BYTES` 上限，proxy 的 buffer 无上限）；批量请求被拒时回一条 `id: null` 的单响应，不符合 JSON-RPC 批处理约定。
5. **`check` 写 `--out` 未用 `wx` 标志**，而 `inventory`/`discover` 都刻意用 `{flag:"wx", mode:0o600}` 防止覆盖，行为不一致（报告可能含私有工具清单）。
6. **`loadPolicy` 不校验 `version` 字符串**，写成 `agentgate.policy/v2` 也会被静默接受，削弱了 `docs/spec/compatibility.md` 承诺的版本契约。
7. **`data/index.json` 未入库**（只有 `sample-index.json`），新克隆直接 `check` 会命中样本索引；`runCheck` 对显式 `--index` 指向样本会 exit 3，但 `serve` 会静默用样本，需在部署时用 `--expect-min` 才防呆。
8. **Dockerfile 以 root 运行、无 HEALTHCHECK**，`COPY . /app` 把 tests/docs 一并打入镜像；`action.yml` 中 `gh pr comment` 失败会让"Fail when the check says so"之前的步骤连带失败（`set -e` 语义），值得复核。
9. **`packages/inventory` 无自身 test 目录**（测试放在根 `test/`），与其他 9 个包的布局不一致。

## 五、总体评价

工程纪律明显强于同类脚本项目：零依赖被 CI 断言（`check-zero-deps.mjs`）、Node 20 下限有专门 job、Windows 平台差异显式 skip 而非假绿、`docs/verification.md` 用"由同一批人写的测试不算证据"来区分自证与外证。主要风险不在算法，而在**范围与一致性**：企业面（SSO/RBAC/多租户）尚未实现却被定价页先行定价，加上子包元数据（版本/许可证）与 workspaces 声明的漂移，是最该先修的两处。