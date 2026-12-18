#!/usr/bin/env bash
# 引导脚本:1) 等限流冷却后创建控制仓库 2) 预过滤已 fork 的 3) 限速补 fork
set -u
DIR="/private/var/folders/jz/zhg80vt56dv1f92yzt94xq900000gn/T/opencode/fork-syncer"
log(){ echo "[$(date +%H:%M:%S)] $*"; }

sleep 90   # 先冷却一下创建仓库的限流

cd "$DIR" || exit 1
created=0
for i in $(seq 1 20); do
  if gh repo create fork-syncer --public --source . --push >/tmp/create_out.txt 2>/tmp/create_err.txt; then
    log "REPO_CREATED harry1129/fork-syncer"; created=1; break
  fi
  log "create retry $i: $(tail -1 /tmp/create_err.txt)"; sleep 90
done
[ "$created" = 1 ] || { log "GIVE UP: 控制仓库创建失败"; exit 1; }

# 预过滤:上游已正确 fork 的跳过
> /tmp/missing.txt
while read -r r; do
  name="${r#*/}"
  if gh api "repos/harry1129/$name" --jq '.parent.full_name' 2>/dev/null | grep -qx "$r"; then
    :
  else
    echo "$r" >> /tmp/missing.txt
  fi
done < /tmp/to_fork.txt
log "missing=$(wc -l < /tmp/missing.txt | tr -d ' ')"

ok=0; fail=0
while read -r r; do
  done_flag=0
  for t in $(seq 1 10); do
    if gh api -X POST "repos/$r/forks" --silent 2>/tmp/fe.txt; then
      ok=$((ok+1)); done_flag=1; break
    fi
    if grep -qi "too quickly\|abuse\|secondary" /tmp/fe.txt; then
      sleep 60; continue
    fi
    log "FAIL $r: $(tail -1 /tmp/fe.txt)"; fail=$((fail+1)); done_flag=1; break
  done
  [ "$done_flag" = 0 ] && { log "GIVEUP $r"; fail=$((fail+1)); }
  sleep 8
done < /tmp/missing.txt
log "ALL DONE ok=$ok fail=$fail"
