

<!-- round 1: first, 493 s, cut=False -->
我已经浏览完仓库的主要结构、CLI 入口、各核心包源码、CI 配置与 Docker 配置，信息足够了。以下是分析报告。

---

# agentgate 仓库分析报告

## 一、项目解决什么问题

agentgate（npm 包名 `@zhiliangtech/agentgate`，v0.6.0，AGPL-3.0）是面向 **AI Agent 工具供应链的控制面**：清点 Agent 正在使用的 MCP 工具、为每条结论记录证据、用声明式策略表达企业禁令，并在 CI 与运行时强制执行。它针对的核心痛点是安全扫描器的经典失效——"活没干完却报绿"。因此全项目贯彻一条铁律：**`clean` 只有在所有检查都真实执行后才允许输出**；任何没测到的部分标记为 `unmeasured`，产物降级为 `incomplete`（退出码 2），永远不会伪装成通过。README 还坦承 0.5.0 曾错误放行缺失证据的门禁，体现了对"可信"的高度自觉。

## 二、整体架构

项目是 **零第三方依赖的纯 Node 20+ ESM monorepo**，一个统一 CLI 入口 `bin/agentgate.mjs`（约 650 行）分发 13 个子命令，下挂 12 个 packages：

| 层 | 包 | 职责 |
|---|---|---|
| 采集 | `packages/collect` | 从 MCP 注册表/GitHub 抓取普查（census）、抓 manifest、构建带证据的 `data/index.json` |
| 扫描 | `packages/guard` | 本地静态扫描器：9 条规则检查（MCP 配置、安装钩子、供应链、注入类、传输安全、A2A 等），附 corpus 正负例语料 |
| 策略 | `packages/policy` | `agentgate.policy/v1` 策略语言解析、评估、SARIF/HTML/文本报告、AI-CAIQ 58 项映射 |
| 验证 | `packages/verify` | "crosscheck"：用外部事实（URL 可达性、日期合法性等）核对 AI 声明，三态输出 supported/contradicted/unchecked |
| 运行时 | `packages/gateway` | stdio 代理：拦截 MCP 子进程的 `tools/call`，被禁调用本地拒绝、`tools/list` 过滤，全程写 JSONL 审计日志 |
| 历史 | `packages/history` | 哈希链式记账（ledger.jsonl，每行 prev 指向前行 hash）+ 索引快照与 diff |
| 服务 | `packages/service` | 只读证据 HTTP API（/health、/v1/servers、SVG badge），带 mtime+size 缓存 |
| 其余 | `mcp`/`inventory`/`pack`/`watch`/`backup`/`release` | MCP server、工具清单报告、证据包、变更观察、备份、发布 |

CI（test.yml）在 Ubuntu/Windows/最低 Node 三套矩阵跑同一套测试，外加打包验收（acceptance M1–M5）、20k 记录查表基准、Docker 冒烟和"自我扫描"。

## 三、核心模块要点

- **guard/engine.mjs**：核心不变量所在——某检查抛异常则整次扫描判 `incomplete` 而非 `clean`；`exitCodeFor` 规定 2（incomplete）不受 `--fail-on` 影响。
- **policy/evaluate.mjs**：把本地扫描与索引证据合并评估，三态裁决，`incomplete` 优先级最高；策略显式声明却读不到会报错（视为拼写错误）。
- **gateway/proxy.mjs**：明确处理了 BOM 行、JSON-RPC batch（整批拒绝）等 fail-open 路径。
- **history/ledger.mjs**：append-only 哈希链，快照按内容寻址（`snapshots/<sha256>.json`），防"回填日期"造假。

## 四、代码质量问题与风险

1. **workspaces 名不副实**：根 `package.json` 声明 `workspaces: ["packages/*"]`，但 12 个包中只有 `guard` 和 `verify` 有 package.json，其余 10 个只是源码目录，npm workspaces 形同虚设。
2. **版本与许可证漂移**：子包 `agent-guard`、`crosscheck` 都停在 0.1.0 且标注 MIT，而根包是 0.6.0、AGPL-3.0-only——同一代码树两种许可证声明，法务与发布一致性都有隐患（尽管有 release-check 把关）。
3. **severity 排名逻辑五处重复**（guard/engine、policy/policy、collect/mcp-audit、collect/build-index、collect/scan-repos），无共享 util，改动易漏改。
4. **gateway 协议瑕疵**：拒绝 batch 时写出的是单个对象且 `id: null`，而 JSON-RPC 规范要求对 batch 回复也是数组，严格客户端可能报错；另外无法解析的行直接转发给子进程且**不写审计日志**，与"每次决定都记录"的承诺相悖。
5. **CLI 参数解析过于朴素**：`--flag value` 式解析会把 `--flag=true` 的值取成字符串 `"true"`，布尔开关与 `--flag --other` 组合处理粗糙，无校验。
6. **Dockerfile 以 root 运行、无 HEALTHCHECK**，`COPY . /app` 无分层缓存（CI 注释也承认 compose 路径此前从未真正运行过）。
7. **验证能力偏弱**：`verify/check.mjs` 的日期正则只取年月、月份名前缀匹配过宽（"Januarian 5"也算合法）；整个 verify 实质只验 URL 和日期，覆盖面与包名暗示的"跨模型核查"有差距。
8. **维护性风险**：全部手写字符串拼接（SVG、HTML、SARIF、TOML 解析）在无 lint/typecheck 的情况下靠 33+ 测试文件兜底；CI 的 test/windows 两个 job 步骤大量复制粘贴，改一处易漏另一处。
9. **业务成熟度**：README 自己声明这是"early open-source core"，SSO/RBAC/多租户等企业特性未实现、定价是未验证假设——作为产品文档很诚实，但意味着外部依赖者为零，重构自由度与风险都高。

**总评**：架构分层清晰、"clean 必须诚实"这一不变量贯穿代码、测试与文档，工程质量意识和文档质量明显高于一般早期项目；主要短板在包管理一致性（workspaces/版本/许可证）、若干协议细节（JSON-RPC batch 回复、审计遗漏）和大量手工字符串处理的长期维护成本。