#!/bin/bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
image=agent-aaa-service:latest
archive=agent-aaa-service.tar

docker build -t "$image" .

# 在同一目录导出，成功后再替换旧归档。
tmp=$(mktemp "./.$archive.XXXXXX")
trap 'rm -f -- "$tmp"' EXIT
docker save -o "$tmp" "$image"
mv -f -- "$tmp" "$archive"
