# Contributing

感谢你想改进 SQLite Migration Guard。这个项目的目标是保持小、透明、可靠，因此贡献时请优先考虑标准库实现、稳定 CLI 输出和可读测试。

## 开发流程

```powershell
python -m pip install -e .
python -m unittest discover -s tests -v
```

## 贡献原则

- 保持零运行时依赖，除非新依赖能明显降低复杂度且有长期维护价值。
- CLI JSON 输出字段要稳定，新增字段可以，删除或改名要谨慎。
- 数据库相关行为必须有测试覆盖，包括错误路径。
- 文档先写中文，再补 English section。
- 不提交真实数据库、缓存、虚拟环境、token 或机器本地文件。

## 测试建议

- 核心算法放在 `tests/test_core.py`。
- CLI 行为放在 `tests/test_cli.py`。
- 报告渲染放在 `tests/test_reports.py`。
- 新增命令时同时覆盖 JSON、Markdown 和退出码。

# English

Thanks for improving SQLite Migration Guard. The project should stay small, transparent, and reliable. Prefer standard library code, stable CLI output, and readable tests.

## Development

```powershell
python -m pip install -e .
python -m unittest discover -s tests -v
```

## Guidelines

- Keep runtime dependencies at zero unless a dependency clearly reduces complexity and is worth maintaining.
- Treat CLI JSON fields as stable.
- Cover database behavior, including error paths.
- Write Chinese documentation first and include an English section.
- Do not commit real databases, caches, virtual environments, tokens, or machine-local files.
