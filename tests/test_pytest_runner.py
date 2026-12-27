# SPDX-FileCopyrightText: 2026 felixvons
# SPDX-License-Identifier: GPL-3.0-only

""" Tests for the console pytest runner. """

import os
import shutil
import subprocess
import sys

from pathlib import Path

import pytest


@pytest.mark.parametrize("succeeds", [True, False])
def test_console_runner_cleans_before_tests(tmp_path: Path, succeeds: bool):
    """ Remove previous results before pytest and retain results from this run.

        :param tmp_path: temporary directory for the isolated runner
        :param succeeds: whether the inner test succeeds
    """
    source = Path(__file__).resolve().parent.parent
    root = tmp_path / source.name
    root.mkdir()
    for name in ("test.py", "pytest.ini"):
        shutil.copy(source / name, root / name)
    shutil.copytree(source / "utilities", root / "utilities", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(source / "submodules" / "base", root / "submodules" / "base",
                    ignore=shutil.ignore_patterns(".git", ".pytest_cache", ".ruff_cache", "__pycache__", "tests"))

    tests = root / "tests"
    tests.mkdir()
    old_result = tests / ".test-results-old"
    old_result.mkdir()
    (old_result / "old.txt").write_text("old", encoding="utf-8")
    new_result = tests / "temp-plugin-test-new.txt"
    (tests / "test_probe.py").write_text(
        "from pathlib import Path\n"
        "def test_results():\n"
        "    root = Path(__file__).parent\n"
        "    assert not (root / '.test-results-old').exists()\n"
        "    (root / 'temp-plugin-test-new.txt').write_text('new', encoding='utf-8')\n"
        f"    assert {succeeds}\n",
        encoding="utf-8",
    )

    env = os.environ.copy()
    env.pop("QGIS_PYTEST_AUTHENTICATION_CONFIG_DIR", None)
    env.update(HOME=str(tmp_path), QT_QPA_PLATFORM="offscreen", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    result = subprocess.run([sys.executable, str(root / "test.py")], cwd=root, env=env,
                            capture_output=True, text=True, timeout=60, check=False)

    assert result.returncode == (0 if succeeds else 1), result.stdout + result.stderr
    assert not old_result.exists()
    assert new_result.read_text(encoding="utf-8") == "new"
