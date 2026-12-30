#!/usr/bin/env bash

# SPDX-FileCopyrightText: 2026 Deutsche Telekom Technik GmbH
# SPDX-License-Identifier: GPL-3.0-only

set -euo pipefail

workspace_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source <(sed -n '/^install_pre_commit_hook() (/,/^)/p' "$workspace_dir/scripts/setup-qgis-dev.sh")

temp_dir="$(mktemp -d)"
trap 'rm -rf -- "$temp_dir"' EXIT
qgis_root="$temp_dir"
platform=windows

git init --quiet "$temp_dir/root"
git init --quiet --separate-git-dir "$temp_dir/submodule-git" "$temp_dir/submodule"

for repo in "$temp_dir/root" "$temp_dir/submodule"; do
    hook="$(cd "$repo" && git rev-parse --git-path hooks/pre-commit.legacy)"
    case "$hook" in
        /*|[A-Za-z]:/*) ;;
        *) hook="$repo/$hook" ;;
    esac
    backup="$hook.disabled"

    install_pre_commit_hook "$repo" true "$temp_dir/config.yaml"
    [[ ! -e "$hook" ]]

    printf '#!/bin/bash\r\n' > "$hook"
    printf 'existing backup\n' > "$backup"
    install_pre_commit_hook "$repo" true "$temp_dir/config.yaml"
    [[ ! -e "$hook" && "$(cat "$backup")" == 'existing backup' ]]
    printf '#!/bin/bash\r\n' > "$backup"
    install_pre_commit_hook "$repo" true "$temp_dir/config.yaml"
    [[ ! -e "$backup" ]]

    printf '#!/bin/bash\nexit 1\n' > "$hook"
    install_pre_commit_hook "$repo" true "$temp_dir/config.yaml"
    [[ ! -e "$hook" ]]

    printf '#!/bin/bash\n' > "$temp_dir/target"
    if MSYS=winsymlinks:nativestrict ln -s "$temp_dir/target" "$hook" 2>/dev/null && [[ -L "$hook" ]]; then
        install_pre_commit_hook "$repo" true "$temp_dir/config.yaml"
        [[ ! -L "$hook" && -f "$temp_dir/target" ]]
    else
        printf 'Symlink test unavailable for %s.\n' "$repo" >&2
        rm -f -- "$hook"
    fi

    printf 'custom\n' > "$hook"
    platform=linux
    install_pre_commit_hook "$repo" true "$temp_dir/config.yaml"
    [[ ! -e "$hook" ]]
    platform=windows
done

if [[ "$(uname -s)" == CYGWIN* || "$(uname -s)" == MINGW* || "$(uname -s)" == MSYS* ]]; then
    platform=windows
    test_python="$workspace_dir/.venv/Scripts/python.exe"
    qgis_root="$(cygpath -u "$(tr -d '\r\n' < "$workspace_dir/.venv/.qgis-dev-root")")"
else
    platform=linux
    test_python="$workspace_dir/.venv/bin/python"
    qgis_root="$(tr -d '\r\n' < "$workspace_dir/.venv/.qgis-dev-root")"
fi
export PATH="$qgis_root/bin:$PATH"
export PRE_COMMIT_HOME="$temp_dir/pre-commit-cache"
export GIT_CONFIG_NOSYSTEM=1
export GIT_CONFIG_GLOBAL="$temp_dir/gitconfig"
touch "$GIT_CONFIG_GLOBAL"

git init --quiet "$temp_dir/real-root"
git init --quiet --separate-git-dir "$temp_dir/real-submodule-git" "$temp_dir/real-submodule"
config="$temp_dir/real-root/.pre-commit-config.yaml"
cat > "$config" <<'EOF'
repos:
  - repo: local
    hooks:
      - id: root-config-check
        name: root-config-check
        entry: echo root-config-applied
        language: system
        always_run: true
        verbose: true
EOF

for repo in "$temp_dir/real-root" "$temp_dir/real-submodule"; do
    install_pre_commit_hook "$repo" "$test_python" "$config"
    printf 'test\n' > "$repo/smoke.txt"
    git -C "$repo" add smoke.txt
    output="$(git -C "$repo" hook run pre-commit 2>&1)" || {
        printf '%s\n' "$output" >&2
        exit 1
    }
    [[ "$output" == *root-config-applied* ]]
done

printf '%s\n' 'Pre-commit hook tests passed.'
