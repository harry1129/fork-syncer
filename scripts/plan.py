#!/usr/bin/env python3
"""发现上游新仓库 -> 自动 fork -> 生成分片同步计划。"""
import json
import os
import subprocess
import time

ME = os.environ.get("ME", "harry1129")
SHARDS = 8


def gh(*args):
    r = subprocess.run(["gh", "api", *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"gh api {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout


def paged(path):
    pages = json.loads(gh("--paginate", "--slurp", path))
    return [r for page in pages for r in page]


# 上游清单:pingcap 仅源仓库(跳过组织自己的 fork),tikv 全部
upstream = []
for r in paged("orgs/pingcap/repos"):
    if not r["fork"]:
        upstream.append(f"pingcap/{r['name']}")
for r in paged("orgs/tikv/repos"):
    upstream.append(f"tikv/{r['name']}")

# 我的仓库: name -> {fork, parent, size}
mine = {}
for r in paged("user/repos?affiliation=owner&visibility=all"):
    mine[r["name"]] = {
        "fork": r["fork"],
        "parent": r["parent"]["full_name"] if r.get("parent") else None,
        "size": r.get("size", 0),
    }

to_fork, conflicts, sync = [], [], []
for full in upstream:
    name = full.split("/", 1)[1]
    m = mine.get(name)
    if m is None:
        to_fork.append(full)
    elif m["fork"] and m["parent"] == full:
        sync.append({"full": full, "size": m["size"]})
    else:
        conflicts.append(
            f"harry1129/{name} 已存在(parent={m['parent'] or '非fork'}),跳过 {full}"
        )

for full in to_fork:
    for attempt in range(6):
        try:
            gh("-X", "POST", f"repos/{full}/forks", "--silent")
            print(f"forked: {full}")
            sync.append({"full": full, "size": 100000})
            time.sleep(5)  # 避免触发创建仓库的二次限流
            break
        except RuntimeError as e:
            if "too quickly" in str(e).lower() and attempt < 5:
                print(f"被限流,等 60s 重试: {full}")
                time.sleep(60)
            else:
                print(f"::warning::fork 失败 {full}: {e}")
                break

for c in conflicts:
    print(f"::warning::名字冲突 {c}")

# 按仓库大小均衡分片:大的分散到不同 shard
sync.sort(key=lambda x: -x["size"])
shards = [[] for _ in range(SHARDS)]
for i, item in enumerate(sync):
    shards[i % SHARDS].append(item["full"])
shards_json = json.dumps([",".join(s) for s in shards])

out = os.environ.get("GITHUB_OUTPUT", "/dev/stdout")
with open(out, "a") as f:
    f.write(f"shards={shards_json}\n")
    f.write(f"total={len(sync)}\n")
print(f"共 {len(sync)} 个仓库待同步,分 {SHARDS} 片;新 fork {len(to_fork)} 个,冲突跳过 {len(conflicts)} 个")
