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

    install_pre_commit_hook "$repo" true
    [[ ! -e "$hook" ]]

    printf '#!/bin/bash\r\n' > "$hook"
    printf 'existing backup\n' > "$backup"
    install_pre_commit_hook "$repo" true
    [[ ! -e "$hook" && "$(cat "$backup")" == 'existing backup' ]]
    install_pre_commit_hook "$repo" true

    printf '#!/bin/bash\nexit 1\n' > "$hook"
    install_pre_commit_hook "$repo" true
    [[ "$(cat "$hook")" == $'#!/bin/bash\nexit 1' ]]
    rm -- "$hook"

    printf '#!/bin/bash\n' > "$temp_dir/target"
    if MSYS=winsymlinks:nativestrict ln -s "$temp_dir/target" "$hook" 2>/dev/null && [[ -L "$hook" ]]; then
        install_pre_commit_hook "$repo" true
        [[ -L "$hook" && -f "$temp_dir/target" ]]
        rm -- "$hook"
    else
        printf 'Symlink test unavailable for %s.\n' "$repo" >&2
        rm -f -- "$hook"
    fi

    printf '#!/bin/bash\n' > "$hook"
    platform=linux
    install_pre_commit_hook "$repo" true
    [[ -f "$hook" ]]
    platform=windows
done

printf '%s\n' 'Legacy hook tests passed.'
