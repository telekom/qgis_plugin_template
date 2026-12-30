#!/usr/bin/env bash

# SPDX-FileCopyrightText: 2026 Deutsche Telekom IT GmbH <leonard.buhl@telekom.de>
# SPDX-License-Identifier: GPL-3.0-only

set -euo pipefail

usage() {
    cat <<'EOF'
Usage: bash scripts/setup-qgis-dev.sh [QGIS installation directory]

Examples:
    bash scripts/setup-qgis-dev.sh
    bash scripts/setup-qgis-dev.sh 'C:\Program Files\QGIS 3.40.7'
    bash scripts/setup-qgis-dev.sh /usr/share/qgis

The argument takes precedence over QGIS_ROOT. On Windows, the newest
installation under C:\Program Files\QGIS* is selected by default. On Linux,
the installation is detected from the qgis command.
EOF
}

if [[ $# -gt 1 ]]; then
    usage >&2
    exit 2
fi

case "${1:-}" in
    -h|--help)
        usage
        exit 0
        ;;
    -*)
        printf 'Unknown option: %s\n\n' "$1" >&2
        usage >&2
        exit 2
        ;;
esac

platform="$(uname -s)"
case "$platform" in
    CYGWIN*|MINGW*|MSYS*)
        platform="windows"
        ;;
    Linux*)
        platform="linux"
        ;;
    *)
        printf '%s\n' 'This setup script supports Windows (Git Bash) and Linux.' >&2
        exit 1
        ;;
esac

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
workspace_dir="$(cd "$script_dir/.." && pwd)"
requested_root="${1:-${QGIS_ROOT:-}}"

if [[ -f "$workspace_dir/.gitmodules" ]] && git -C "$workspace_dir" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    printf 'Initializing Git submodules ...\n'
    git -C "$workspace_dir" submodule sync --recursive
    git -C "$workspace_dir" submodule update --init --recursive
fi

if [[ -n "$requested_root" ]]; then
    if [[ "$platform" == "windows" ]] && command -v cygpath >/dev/null 2>&1; then
        requested_root="$(cygpath -u "$requested_root")"
    fi
    qgis_root="$(cd "$requested_root" 2>/dev/null && pwd)" || {
        printf 'QGIS installation does not exist: %s\n' "$requested_root" >&2
        exit 1
    }
elif [[ "$platform" == "windows" ]]; then
    candidates=()
    for candidate in /c/Program\ Files/QGIS*; do
        [[ -d "$candidate/apps" ]] && candidates+=("$candidate")
    done

    if [[ ${#candidates[@]} -eq 0 ]]; then
        printf '%s\n' 'No QGIS installation found under C:\Program Files.' >&2
        printf '%s\n' 'Pass its directory as the first argument or set QGIS_ROOT.' >&2
        exit 1
    fi

    qgis_root="$(printf '%s\n' "${candidates[@]}" | sort -V | tail -n 1)"
else
    qgis_command="$(command -v qgis || true)"
    if [[ -z "$qgis_command" ]]; then
        printf '%s\n' 'Could not find the qgis command on PATH.' >&2
        printf '%s\n' 'Pass the QGIS installation directory as the first argument or set QGIS_ROOT.' >&2
        exit 1
    fi

    qgis_command="$(readlink -f "$qgis_command")"
    qgis_prefix="$(cd "$(dirname "$qgis_command")/.." && pwd)"
    if [[ -d "$qgis_prefix/share/qgis" ]]; then
        qgis_root="$qgis_prefix/share/qgis"
    else
        qgis_root="$qgis_prefix"
    fi
fi

if [[ "$platform" == "windows" ]]; then
    python_candidates=()
    for candidate in "$qgis_root"/apps/Python3*; do
        [[ -x "$candidate/python.exe" ]] && python_candidates+=("$candidate")
    done
    if [[ ${#python_candidates[@]} -eq 0 ]]; then
        printf 'Could not find apps\\Python3*\\python.exe below %s\n' "$qgis_root" >&2
        exit 1
    fi
    python_dir="$(printf '%s\n' "${python_candidates[@]}" | sort -V | tail -n 1)"

    qgis_app_dir=""
    for qgis_env_name in qgis-ltr-dev qgis-dev qgis-ltr qgis; do
        candidate="$qgis_root/apps/$qgis_env_name"
        if [[ -d "$candidate/python/qgis" ]]; then
            qgis_app_dir="$candidate"
            break
        fi
    done
    if [[ -z "$qgis_app_dir" ]]; then
        printf 'Could not find the QGIS Python package below %s\\apps.\n' "$qgis_root" >&2
        exit 1
    fi

    if command -v cygpath >/dev/null 2>&1; then
        qgis_root_env="$(cygpath -w "$qgis_root")"
        qgis_python_env="$(cygpath -w "$qgis_app_dir/python")"
    else
        qgis_root_env="$qgis_root"
        qgis_python_env="$qgis_app_dir/python"
    fi
    python_executable="$python_dir/python.exe"
    venv_python="$workspace_dir/.venv/Scripts/python.exe"
    qgis_env_name="$(basename "$qgis_app_dir")"
else
    python_executable="$(command -v python3 || true)"
    if [[ -z "$python_executable" ]]; then
        printf '%s\n' 'Could not find python3 on PATH.' >&2
        exit 1
    fi
    python_executable="$(env -u PYTHONHOME PYTHONNOUSERSITE=1 "$python_executable" -c 'import sys; print(sys._base_executable)')"
    if ! env -u PYTHONHOME PYTHONNOUSERSITE=1 "$python_executable" -c 'from qgis.core import Qgis' >/dev/null 2>&1; then
        printf 'The selected Python interpreter cannot import QGIS: %s\n' "$python_executable" >&2
        printf '%s\n' 'Install QGIS Python bindings for this Python version or select a matching interpreter.' >&2
        exit 1
    fi
    qgis_python_dir=""
    for candidate in "$qgis_root/python" "$qgis_root/share/qgis/python" "$qgis_root/apps/qgis/python"; do
        if [[ -d "$candidate/pyplugin_installer" ]]; then
            qgis_python_dir="$candidate"
            break
        fi
    done
    if [[ -z "$qgis_python_dir" ]]; then
        printf 'Could not find pyplugin_installer in the QGIS Python directories below %s.\n' "$qgis_root" >&2
        printf '%s\n' 'Pass the QGIS installation directory as the first argument or set QGIS_ROOT.' >&2
        exit 1
    fi
    qgis_root_env="$qgis_root"
    qgis_env_name="system"
    venv_python="$workspace_dir/.venv/bin/python"
fi

venv_dir="$workspace_dir/.venv"
marker_file="$venv_dir/.qgis-dev-root"
recreate=true

if [[ -x "$venv_python" && -f "$marker_file" ]]; then
    configured_root="$(tr -d '\r\n' < "$marker_file")"
    if [[ "$platform" == "windows" ]]; then
        if [[ "${configured_root,,}" == "${qgis_root_env,,}" ]]; then
            recreate=false
        fi
    else
        if [[ "$configured_root" == "$qgis_root_env" ]]; then
            recreate=false
        fi
    fi
fi

if $recreate; then
    if [[ -e "$venv_dir" ]]; then
        printf 'Replacing the existing .venv because it was not created for %s.\n' "$qgis_root_env"
        rm -rf "$venv_dir"
    fi
    printf 'Creating .venv with %s ...\n' "$python_executable"
    env -u PYTHONHOME "$python_executable" -m venv --system-site-packages "$venv_dir"
fi

if [[ "$platform" == "windows" ]]; then
    site_packages="$venv_dir/Lib/site-packages"
    printf '%s\n' "$qgis_python_env" > "$site_packages/qgis-dev.pth"
else
    site_packages="$(env -u PYTHONHOME PYTHONNOUSERSITE=1 "$venv_python" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
    printf '%s\n' "$qgis_python_dir" "$qgis_python_dir/plugins" > "$site_packages/qgis-dev.pth"
fi
printf '%s\n' "$qgis_root_env" > "$marker_file"

# QGIS installations do not consistently include development tools. Ignore the
# user's site-packages here so every checkout gets its own pinned pytest and
# type stubs instead of accidentally relying on packages installed for one user.
printf 'Installing development dependencies ...\n'
env -u PYTHONHOME PYTHONNOUSERSITE=1 "$venv_python" -m pip install \
    --disable-pip-version-check \
    --requirement "$workspace_dir/requirements-dev.txt"

cat > "$workspace_dir/.venv.env" <<EOF
# Generated by scripts/setup-qgis-dev.sh; machine-local and intentionally ignored.
QGIS_ROOT=$qgis_root_env
QGIS_ENVNAME=$qgis_env_name
PYTHONNOUSERSITE=1
EOF

printf 'Checking the environment ...\n'
env -u PYTHONHOME PYTHONNOUSERSITE=1 "$venv_python" -c 'import sys, pytest; from pyplugin_installer import installer; from qgis.core import Qgis; print(f"Python {sys.version.split()[0]}, QGIS {Qgis.version()}, pytest {pytest.__version__}")'

install_pre_commit_hook() (
    local legacy_hook disabled_hook
    cd "$1"
    if [[ "$platform" == "windows" ]]; then
        # QGIS Python needs bundled DLLs such as sqlite3.dll for pre-commit.
        export PATH="$qgis_root/bin:$PATH"
    fi
    env -u PYTHONHOME PYTHONNOUSERSITE=1 "$2" -m pre_commit install
    # pre-commit chains a previously existing hook as pre-commit.legacy; never keep it.
    legacy_hook="$(git rev-parse --git-path hooks/pre-commit.legacy)"
    if [[ -f "$legacy_hook" || -L "$legacy_hook" ]]; then
        rm -f -- "$legacy_hook"
        printf 'Removed legacy hook: %s.\n' "$legacy_hook"
    fi
    # Earlier versions of this script renamed empty legacy hooks instead of deleting them.
    disabled_hook="$legacy_hook.disabled"
    if [[ -f "$disabled_hook" && ! -L "$disabled_hook" && "$(tr -d '\r' < "$disabled_hook")" == '#!/bin/bash' ]]; then
        rm -- "$disabled_hook"
        printf 'Removed empty legacy hook backup: %s.\n' "$disabled_hook"
    fi
)

if [[ -e "$workspace_dir/.git" ]] && git -C "$workspace_dir" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    printf 'Installing the pre-commit hook ...\n'
    install_pre_commit_hook "$workspace_dir" "$venv_python"
else
    printf '%s\n' 'Skipping pre-commit hook installation: this is not a Git checkout.'
fi

setup_submodule() (
    local submodule_dir submodule_venv submodule_python submodule_marker configured_root expected_root site_packages pre_commit_available
    submodule_dir="$(cd "$1" && pwd)"
    submodule_venv="$submodule_dir/.venv"
    submodule_marker="$submodule_venv/.qgis-dev-root"

    if [[ "$platform" == "windows" ]]; then
        submodule_python="$submodule_venv/Scripts/python.exe"
        export PATH="$qgis_root/bin:$PATH"
    else
        submodule_python="$submodule_venv/bin/python"
    fi

    printf 'Setting up submodule %s ...\n' "$submodule_dir"
    if [[ -L "$submodule_venv" ]]; then
        printf 'Cannot reuse a symlinked environment: %s\n' "$submodule_venv" >&2
        return 1
    fi
    if [[ -e "$submodule_venv" ]]; then
        if [[ ! -x "$submodule_python" || ! -f "$submodule_marker" ]]; then
            printf 'Cannot reuse unmanaged or incomplete environment: %s\n' "$submodule_venv" >&2
            return 1
        fi
        configured_root="$(tr -d '\r\n' < "$submodule_marker")"
        if [[ "$platform" == "windows" ]]; then
            configured_root="${configured_root,,}"
            expected_root="${qgis_root_env,,}"
        else
            expected_root="$qgis_root_env"
        fi
        if [[ "$configured_root" != "$expected_root" ]]; then
            printf 'Environment %s was created for a different QGIS installation; it was not changed.\n' "$submodule_venv" >&2
            return 1
        fi
    else
        env -u PYTHONHOME "$python_executable" -m venv --system-site-packages "$submodule_venv"
    fi

    if [[ "$platform" == "windows" ]]; then
        site_packages="$submodule_venv/Lib/site-packages"
        printf '%s\n' "$qgis_python_env" > "$site_packages/qgis-dev.pth"
    else
        site_packages="$(env -u PYTHONHOME PYTHONNOUSERSITE=1 "$submodule_python" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
        printf '%s\n' "$qgis_python_dir" "$qgis_python_dir/plugins" > "$site_packages/qgis-dev.pth"
    fi
    printf '%s\n' "$qgis_root_env" > "$submodule_marker"
    if [[ ! -e "$submodule_venv/.gitignore" ]]; then
        printf '*\n' > "$submodule_venv/.gitignore"
    fi

    if [[ -f "$submodule_dir/requirements-dev.txt" ]]; then
        printf 'Installing development dependencies for %s ...\n' "$submodule_dir"
        env -u PYTHONHOME PYTHONNOUSERSITE=1 "$submodule_python" -m pip install \
            --disable-pip-version-check \
            --requirement "$submodule_dir/requirements-dev.txt"
    else
        printf 'No requirements-dev.txt in %s; skipping dependency installation.\n' "$submodule_dir"
    fi

    if [[ -f "$submodule_dir/.pre-commit-config.yaml" ]]; then
        pre_commit_available="$(env -u PYTHONHOME PYTHONNOUSERSITE=1 "$submodule_python" -c \
            'import importlib.util; print(importlib.util.find_spec("pre_commit") is not None)')"
        if [[ "$pre_commit_available" == "False" ]]; then
            env -u PYTHONHOME PYTHONNOUSERSITE=1 "$submodule_python" -m pip install \
                --disable-pip-version-check --constraint "$workspace_dir/requirements-dev.txt" pre-commit
        fi
        printf 'Installing the pre-commit hook for %s ...\n' "$submodule_dir"
        install_pre_commit_hook "$submodule_dir" "$submodule_python"
    else
        printf 'No pre-commit configuration in %s; skipping hook installation.\n' "$submodule_dir"
    fi
)

if [[ -f "$workspace_dir/.gitmodules" && -e "$workspace_dir/.git" ]]; then
    submodule_list="$(mktemp)"
    trap 'rm -f -- "$submodule_list"' EXIT
    git -C "$workspace_dir" submodule foreach --quiet --recursive \
        'printf "%s\0" "$toplevel/$sm_path"' > "$submodule_list"
    while IFS= read -r -d '' submodule_dir; do
        setup_submodule "$submodule_dir"
    done < "$submodule_list"
    rm -f -- "$submodule_list"
    trap - EXIT
fi

cat <<'EOF'

QGIS development environment is ready.
Reload the VS Code window. The workspace selects .venv automatically.
EOF
if [[ "$platform" == "windows" ]]; then
    printf '%s\n' 'Do not start VS Code through python-qgis*.bat and do not set PYTHONHOME.'
else
    printf '%s\n' 'The QGIS Python bindings are supplied by the system Python; do not set PYTHONHOME.'
fi
