

<!-- round 1: first, 298 s, cut=False -->
## agentgate 仓库分析报告

### 一、项目定位：它解决什么问题

`@zhiliangtech/agentgate`（v0.6.0，AGPL-3.0，Node ≥20，零第三方运行时依赖）把自己定义为**"agent 所运行工具的控制面"（control plane）**，面向 MCP server / agent 工具链的供应链与配置安全。它要解决的核心痛点是安全扫描器最典型的失效模式：**"没人干活却构建通过"**。因此整个项目围绕一条不变式（invariant）设计：

> `clean` 只有在**所有检查都真正跑完**时才能给出；任何测不到的部分是 `unmeasured`，带未测部分的产物只能是 `incomplete`，绝不降级冒充 `clean`。

这条不变式在代码里被硬编码：`packages/guard/src/engine.mjs` 中 `runScan` 一旦有 check 抛异常，verdict 直接判为 `incomplete`，`exitCodeFor` 对 `incomplete` 恒返回 2 且**故意忽略 `--fail-on`**（防止"把标准调低"变成通过）。CI 里还专门用 `node packages/guard/test/invariant.mjs` 断言这一行为。

### 二、整体架构

仓库是 npm workspaces 单体仓库（`packages/*`），但对外只有**一个入口** `bin/agentgate.mjs`（653 行），按子命令分发：`serve / refresh / check / audit / inventory / pack / discover / watch / mcp / backup / release` 等。运行形态有三种：

1. **采集层（collect）**：`mcp-audit.mjs`、`github-census.mjs`、`fetch-manifests.mjs`、`classify-repositories.mjs`、`guard-scan.mjs`、`build-index.mjs` 串成离线流水线，`refresh` 用 `spawnSync` 依次调用，产出 `data/index.json`（带 provenance、coverage、cache）。
2. **服务层（service）**：`server.mjs` 纯 `node:http`，只暴露 `/health`、`/metrics`、`/v1/index/summary`、`/v1/servers[/:name]`、`/v1/history[/diff]`、`/badge/:name.svg`。索引按 mtime+size 做进程内缓存（注释明确记录了 Windows 15.6ms 时间戳精度这个坑）。
3. **策略/网关层**：`policy`（声明式策略 v1 + evaluate + SARIF/HTML 报告）与 `gateway`（`decide.mjs` 运行时工具调用裁决，复用同一策略词汇）。

### 三、核心模块职责

- **collect**：枚举 MCP registry 与 GitHub topic → 解析包/仓库 → 生成每 server 一条记录并附带证据字节（provenance）。
- **guard**：静态扫描引擎，10 个 check（transport、tool-description、supply-chain、source-injection、mcp-config、install-hooks、content-injection、agent-settings、a2a）。`supply-chain.mjs` 区分 runtime/dev-only 依赖并给出不同 severity，是设计较细的一处。
- **policy**：`loadPolicy/normalizePolicy/matchesServer`，刻意只支持单个 `*` 通配而非正则（注释理由：不让策略文件变成程序）。
- **verify**：把"声明"对"外部事实"，三态 supported/contradicted/unchecked，刻意不给置信度分数。
- **history / watch**：JSONL 账本 + 链式校验 + 日 diff；watch 归档先写后推 webhook。
- **mcp / pack / inventory / backup / release**：MCP server、证据包（带 sha256 封条）、工具清单报告、备份、发布。

### 四、代码质量问题与风险

1. **workspaces 名不副实**：`package.json` 声明 `workspaces: ["packages/*"]`，但只有 `guard`、`verify` 两个子包有 `package.json`，其余 11 个包全靠**相对路径 import** 耦合。这使"包边界"形同虚设，重构与单包发布困难。
2. **入口巨型文件**：`bin/agentgate.mjs` 653 行 if/else 链，命令逻辑（含 `pack`、`watch` 大段内联）难以单测，且大量在命令函数里直接 `process.exit()`，库/CLI 职责未分离。
3. **verify 的证据强度弱**：`citationProblems`/`dateProblem` 用简单正则启发式；`defaultHead` 名为 HEAD 实际发 `GET`，且把任意 3xx 当作 `supported`——"链接返回 200"远不等于"声明为真"，与项目反复强调的"反对虚假声明"立场有张力。
4. **同步 I/O**：服务层与 `recordsFor` 均 `readFileSync` 整个 index（注释称 9MB、30ms/查），无流式、无分页持久层；单文件 JSON 是明显的扩展性天花板。
5. **字符串解析脆弱**：`parse()` 自实现 CLI 参数解析（不支持 `-v`、`--flag=x` 等形式）；`refresh` 通过字符串拼参数 `spawnSync` 调脚本，契约无类型校验。
6. **Dockerfile 粗糙**：`COPY . /app` 无多阶段、无 `USER`（root 运行）、无 `HEALTHCHECK`，与 compose 的部署链路在 CI 之外几乎没有真实验证。
7. **中英混杂**：`check`/`serve` 输出英文，`watch`/`pack` 输出中文，`--lang` 仅 `check` 支持，UX 与文档（README 双语）不一致。
8. **小重复**：`severityRank` 在 `engine.mjs`（ORDER）与 `policy.mjs`（RANK）各写一份，应统一。
9. **`matchesServer` 静默失败**：含多个 `*` 的模式返回 false 而非报错，与项目"宁报错不静默"哲学相悖。

**总评**：工程纪律很强（多 OS CI、零依赖断言、SBOM、self-scan、验收脚本 M1–M5），注释质量高且多解释"为什么"；主要风险集中在**单文件 CLI + 缺 package.json 的包结构**、**verify 证据语义偏弱**与**单 JSON 索引的扩展性**。