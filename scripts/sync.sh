#!/usr/bin/env bash
# 同步一个分片。环境变量: REPOS="org/name,org/name,..."  GH_TOKEN=有 repo+workflow 权限的 PAT
set -uo pipefail
ME="${ME:-harry1129}"
IFS=',' read -ra RS <<< "$REPOS"
fail=0

sync_one() {
  local full="$1" name="${1#*/}"
  echo "=== $full ==="
  rm -rf work.git
  local attempt
  for attempt in 1 2; do
    git clone --quiet --bare "https://x-access-token:${GH_TOKEN}@github.com/${ME}/${name}.git" work.git && break
    if [ "$attempt" = 2 ]; then
      echo "::warning::clone 失败 ${full}"
      return 1
    fi
    sleep 30 # 刚 fork 的仓库可能还没就绪
  done
  (
    cd work.git || exit 1
    git remote add upstream "https://github.com/${full}.git"
    git fetch --quiet upstream --prune --force --tags || exit 1
    if [ -n "$(git for-each-ref refs/remotes/upstream | head -1)" ]; then
      git push --force origin "refs/remotes/upstream/*:refs/heads/*" || exit 1
    fi
    if [ -n "$(git tag -l | head -1)" ]; then
      git push --force origin "refs/tags/*:refs/tags/*" >/dev/null || exit 1
    fi
  ) || { echo "::warning::sync 失败 ${full}"; rm -rf work.git; return 1; }
  rm -rf work.git
  echo "OK $full"
}

for r in "${RS[@]}"; do
  sync_one "$r" || fail=1
done
echo "shard done, fail=$fail"
exit $fail
