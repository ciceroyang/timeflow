

<!-- round 1: first, 382 s, cut=False -->
# agentgate 仓库分析报告

## 一、项目解决的问题

agentgate（npm 包 `@zhiliangtech/agentgate` v0.6.0，AGPL-3.0，Node ≥20，**零运行时依赖**）做的是 **AI Agent 工具（主要是 MCP server）的供应链治理控制面**：清点机器上/注册表里有哪些工具、为每个 server 建立带哈希与来源的**证据记录**、用声明式 policy 表达企业禁令，并在 CI 和运行时强制执行。其核心设计哲学贯穿全库一条不变式：**只有全部检查真实跑完才允许输出 `clean`；任何测不到的部分标记 `unmeasured`，产物降级为 `incomplete`（退出码 2），杜绝"绿build 其实是没干活"**。这条规则在 `engine.mjs`（check 抛异常→`checksFailed`→verdict 必为 incomplete）和 `evaluate.mjs` 中被一致贯彻。

## 二、整体架构

单一 CLI 入口 `bin/agentgate.mjs`（653 行）以命令分发到 `packages/*` 各子模块；`data/index.json`（证据索引）是所有命令共享的数据底座，由 collect 管道离线生产。交付形态有四种：CLI、HTTP 只读服务（serve）、GitHub Action（action.yml，产 SARIF+PR 评论）、MCP server（stdio 只读查询）。

## 三、核心模块职责

- **collect**：注册表 census、GitHub census、guard-scan、build-index，生产 `data/index.json`；`provenance.mjs`/`coverage.mjs` 负责证据出处与覆盖率统计。
- **guard**：扫描器本体。`engine.mjs` 统一调度 9 个 check（mcp-config、install-hooks、content-injection、transport、tool-description、supply-chain、agent-settings、a2a、source-injection），`corpus/` 内有 positive fixture + `expect.json` 回归。
- **policy**：policy v1 的加载/规范化（`policy.mjs`）、三态评估（`evaluate.mjs`：clean/findings/incomplete，incomplete 无视 `--fail-on`）、SARIF、HTML 报告和 AI-CAIQ 58 条框架映射。
- **gateway**：stdio MCP 代理，拒绝的 `tools/call` 本地应答、`tools/list` 过滤禁用工具、全量 jsonl 审计日志。
- **service**：零依赖 HTTP 只读 API（/health、/v1/servers、SVG badge），带 mtime+size 缓存失效策略。
- **history / watch / pack**：哈希链式归档（每行 `prev` 指向前行哈希）、索引 diff（重点报"无版本变更但证据变化"的 silent 项）、可交付证据包（manifest.txt + 封条 sha256）。
- **mcp**：自研极简 MCP 协议层（initialize/ping/tools/list/tools/call），不依赖官方 SDK。

## 四、代码质量问题与风险

1. **CLI 参数解析过于朴素**：`parse()` 只支持 `--flag value`，不支持 `--port=8080` 等号形式（会被解析成名为 `port=8080` 的布尔 flag）。
2. **疑似死代码/潜在 TypeError**：`framework(args.flags).catch(...)`——`framework()` 是同步函数恒返回 undefined，`.catch` 会抛 TypeError，只因函数体内先 `process.exit` 才未暴露。
3. **版本与许可证漂移**：根包 0.6.0/AGPL-3.0，而 `packages/guard/package.json` 仍是 0.1.0/**MIT**（历史独立产品 agent-guard 的残留）；README 自己承认版本号曾漂移过一次。若 guard 单独发布，MIT 与 AGPL 的冲突是真实合规风险。
4. **workspaces 名不副实**：`package.json` 声明 `workspaces: ["packages/*"]`，但 12 个目录中只有 guard 和 verify 有 package.json，其余全是裸目录，发布完全靠根 `files` 白名单，文件与清单漂移缺少结构保障。
5. **JSON-RPC 批响应不合规**：proxy 拒绝 batch 时写回单个 `id: null` 对象而非响应数组，严格客户端可能判为协议错误；且 `mcp/protocol.mjs` 直接拒绝 batch，两处策略不一致。
6. **UTF-8 分块损坏**：proxy 与 `createLineReader` 都用 `chunk.toString()` 拼缓冲，多字节字符跨 chunk 会损坏（应使用 `StringDecoder`）。
7. **静默截断**：`fs-scan.walk` 的 `maxFiles=2000` 上限超出即静默停止，与项目"未测量必须大声报告"的自身哲学相矛盾。
8. **输出语言混杂**：check 输出英文，watch/discover/pack 大量中文，面向外部产品一致性欠佳。

**总体评价**：工程纪律相当好——零依赖、每包有测试、corpus 回归、缓存与 BOM 等边界都有注释说明权衡；主要风险集中在文档承诺与实现面的差距（SSO/RBAC 等企业能力明确未实现）以及上述多包一致性细节。