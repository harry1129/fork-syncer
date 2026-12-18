# fork-syncer

自动把 `harry1129` 账号下所有 fork 自 pingcap / tikv 组织的仓库,与上游强制同步(每天一次)。

## 功能

- **自动发现**:每次运行时检查 pingcap(pingcap 组织自己的 fork 除外)和 tikv 的全部公开仓库,发现没有 fork 的会自动补 fork
- **强制同步**:所有分支 + 所有 tag 强推覆盖同名分支,上游新增分支自动出现;你 fork 里自己独有的分支不会被删除
- **分片并行**:按仓库大小均衡分成 8 片并行跑,大仓库(tidb、tiflash、docs 等)分散到不同 runner
- **保活**:每次运行后提交 `last-sync.txt`,避免 60 天无活动被 GitHub 禁用定时任务
- **冲突保护**:如果账号下已有同名仓库但不是对应上游的 fork(如 `rocksdb`),自动跳过并在日志中告警,不会删除你的仓库

## 配置

仓库 Secret 中需要 `SYNC_PAT`(classic PAT,勾选 `repo` + `workflow` 两个 scope):

```
Settings → Secrets and variables → Actions → SYNC_PAT
```

`workflow` scope 必选:上游分支里包含 `.github/workflows` 文件,没有该 scope 的 token 推送会被 GitHub 拒绝。

## 手动触发

Actions → sync-forks → Run workflow,或:

```bash
gh workflow run sync.yml -R harry1129/fork-syncer
```

## 已知事项

- `pingcap/community` 与 `tikv/community`、`pingcap/website` 与 `tikv/website` 是跨组织同 fork 网络仓库,GitHub 不允许同一网络 fork 两次。你的 `community` 从 `tikv/community` 同步、`website` 从 `pingcap/website` 同步,每天日志会各有一条冲突告警,属正常
- 同步只覆盖同名分支 + 新增上游分支,不会删除 fork 中你自建的分支
