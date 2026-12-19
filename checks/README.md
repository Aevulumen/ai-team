# AI Team 输入验证

## 独立 CLI 探针

限隔离的仓库副本和原生 Codex CLI 0.179.0。运行 `python -B checks/probe.py <codex原生可执行文件绝对路径>`。仅用标准库，传入已有可执行文件，勿安装依赖或把夹具复制到实际配置。子进程以本目录为独立 `CODEX_HOME` 和临时目录。只调用版本、`features list` 和 `debug prompt-input`，只打印特性、长度与合成标记计数。本目录的日志、安装标识和 CLI 自动生成的内置技能不提交。禁止在这里登录。

本机隔离测试中，仅 `--profile worker` 出现指定的合成配置标记。开关记忆均未出现合成记忆标记。禁用 apps、plugins、multi_agent 后，调试输入文本长度也与对照相同。该环境的 incremental_tools 和 mcp_lazy_stdio_startup 已开启，tool_search 标记为 removed。参数可识别只证明这一层生效，调试输入缺少完整工具定义，不能据此认定减少了工具或记忆开销。

## 监督兼容性

同机检查 `orca orchestration worker-start --help`、`orca agent launch --help`、`orca terminal create --help` 及 `codex exec --help`。Orca 1.4.314 的受监督启动没有每 Worker 的 profile 或进程环境参数，`--environment` 选择服务器。已有 `--terminal` 不能与显式模型、Effort 同传。终端可执行命令、独立 Codex 可选 profile，均不足以保证相同的启动参数、Task/Dispatch 监督与 `worker_done`。保持结构化原生派发。未开启新终端或模型。
