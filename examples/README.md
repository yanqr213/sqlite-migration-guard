# Examples

中文：这个目录提供一组可直接运行的 SQLite migration 示例。你可以用下面的命令生成计划、应用迁移并保存 schema snapshot。

English: This directory contains runnable SQLite migration examples. Use the commands below to plan, apply, and snapshot the schema.

```powershell
sqlite-migration-guard --db .\demo.sqlite --migrations .\examples\migrations plan --format markdown
sqlite-migration-guard --db .\demo.sqlite --migrations .\examples\migrations apply
sqlite-migration-guard --db .\demo.sqlite --migrations .\examples\migrations snapshot --output .\schema-snapshot.json
sqlite-migration-guard --db .\demo.sqlite --migrations .\examples\migrations drift --baseline .\schema-snapshot.json
```
