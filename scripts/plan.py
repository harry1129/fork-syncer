#!/usr/bin/env python3
"""发现上游新仓库 -> 自动 fork -> 生成分片同步计划。"""
import json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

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

# 我的仓库: name -> 是否 fork(列表接口不带 parent,需单独查)
mine = {}
sizes = {}
for r in paged("user/repos?affiliation=owner&visibility=all"):
    mine[r["name"]] = r["fork"]
    sizes[r["name"]] = r.get("size", 0)

fork_names = [n for n, is_fork in mine.items() if is_fork]


def parent_of(name):
    try:
        return gh(f"repos/{ME}/{name}", "--jq", ".parent.full_name").strip() or None
    except RuntimeError:
        return None


def disable_actions(name):
    """fork 继承的 CI workflow 会在同步推送时失败并发邮件,禁用 fork 的 Actions。"""
    try:
        gh("-X", "PUT", f"repos/{ME}/{name}/actions/permissions", "-F", "enabled=false", "--silent")
    except RuntimeError as e:
        print(f"::warning::禁用 Actions 失败 {name}: {e}")


with ThreadPoolExecutor(8) as ex:
    parents = dict(zip(fork_names, ex.map(parent_of, fork_names)))

to_fork, conflicts, sync = [], [], []
for full in upstream:
    name = full.split("/", 1)[1]
    is_fork = mine.get(name)
    if is_fork is None:
        to_fork.append(full)
    elif is_fork and parents.get(name) == full:
        sync.append({"full": full, "size": sizes.get(name, 1000)})
    elif is_fork and parents.get(name) is None:
        # parent 查询失败(如 .project 偶发):幂等地再 fork 一次确认归属
        try:
            gh("-X", "POST", f"repos/{full}/forks", "--silent")
            sync.append({"full": full, "size": sizes.get(name, 1000)})
            disable_actions(name)
        except RuntimeError:
            conflicts.append(f"harry1129/{name} 已存在但 parent 未知,跳过 {full}")
    else:
        conflicts.append(
            f"harry1129/{name} 已存在(parent={parents.get(name) or '非fork'}),跳过 {full}"
        )

for full in to_fork:
    for attempt in range(6):
        try:
            gh("-X", "POST", f"repos/{full}/forks", "--silent")
            print(f"forked: {full}")
            disable_actions(full.split("/", 1)[1])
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
