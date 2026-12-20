#!/bin/bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
image=agno-starter:latest
archive=agno-starter.tar
output=${1:-.}
if (( $# > 1 )); then
    echo "Usage: bash build_.sh [output-directory]" >&2
    exit 2
fi

if [[ -n ${PYTHON:-} ]]; then
    runner=("$PYTHON")
elif command -v uv >/dev/null; then
    runner=(uv run --python 3.13 python)
else
    runner=(python3)
fi
packer=("${runner[@]}" scripts/docker_archive.py)

"${runner[@]}" scripts/check_boundaries.py --action docker
server=$(docker version --format '{{.Server.Version}}')
"${packer[@]}" check-engine "$server"
mkdir -p -- "$output"
for suffix in "" .sha256 .verification.json; do
    target="$output/$archive$suffix"
    if [[ -L "$target" || ( -e "$target" && ! -f "$target" ) ]]; then
        echo "Not a regular output file: $target" >&2
        exit 1
    fi
done

docker build --platform linux/amd64 -t "$image" .
id=$(docker image inspect --format '{{.Id}}' "$image")

# docker save 在新版引擎上可能同时带有 OCI 目录。仅发布已校验、可回灌的 legacy 归档。
stage=$(mktemp -d -- "$output/.$archive.XXXXXX")
publishing=0
cleanup() {
    local suffix failed=0
    trap '' HUP INT TERM
    # TAR 最后替换。若它仍在暂存目录，只撤销已经移出的配套文件。
    if (( publishing )) && [[ -f "$stage/$archive" ]]; then
        for suffix in .sha256 .verification.json; do
            [[ -f "$stage/$archive$suffix" ]] && continue
            if [[ -f "$stage/previous$suffix" ]]; then
                mv -f -- "$stage/previous$suffix" "$output/$archive$suffix" || failed=1
            else
                rm -f -- "$output/$archive$suffix" || failed=1
            fi
        done
    fi
    if (( failed )); then
        echo "Rollback failed. Do not upload. Recovery files: $stage" >&2
        return 1
    fi
    rm -f -- "$stage/previous.sha256" "$stage/previous.verification.json"
    rm -f -- "$stage/source.tar" "$stage/$archive" "$stage/$archive.sha256" "$stage/$archive.verification.json"
    rmdir -- "$stage"
}
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM
docker save -o "$stage/source.tar" "$image"
"${packer[@]}" convert "$stage/source.tar" "$stage/$archive" \
    --engine-version "$server" --tag "$image" --image-id "$id"
docker load -i "$stage/$archive"
loaded=$(docker image inspect --format '{{.Id}}' "$image")
if [[ "$loaded" != "$id" ]]; then
    echo "Loaded image ID does not match the built image" >&2
    exit 1
fi

for suffix in .sha256 .verification.json; do
    if [[ -f "$output/$archive$suffix" ]]; then
        cp -p -- "$output/$archive$suffix" "$stage/previous$suffix"
    fi
done
publishing=1
for suffix in .sha256 .verification.json ""; do
    mv -f -- "$stage/$archive$suffix" "$output/$archive$suffix"
done
echo "Docker legacy archive: $output/$archive"
