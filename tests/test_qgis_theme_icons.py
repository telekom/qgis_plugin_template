# -*- coding: utf-8 -*-
# SPDX-FileCopyrightText: 2026 felixvons
# SPDX-License-Identifier: GPL-3.0-only
""" Regression tests for the QGIS theme icon preview. """

import os
import sys

from pathlib import Path
from typing import Dict, Iterator, List, Tuple
from unittest.mock import Mock

import pytest

pytest.importorskip("qgis.core", reason="PyQGIS is required for the theme icon preview")

import qgis.utils

from qgis.core import QgsApplication
from qgis.gui import QgisInterface
from qgis.PyQt.QtCore import QCoreApplication, QDir, QDirIterator, QEvent, QFile, QIODevice
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QMainWindow

from ..modules.dev import example_dockwidget as dockwidget
from ..modules.dev.example_qgis_theme_icons import QgisDefaultThemeTable
from ..submodules.base.ui.base_plugin import Plugin


class PreviewPlugin(Plugin):
    """ Provide a minimal real plugin host for the preview. """

    def __init__(self, path: Path):
        """ Initialize plugin settings in a temporary directory.

            :param path: temporary plugin settings directory
        """
        self.plugin_name = "Icon preview test"
        self.plugin_menu_name = "Icon preview test"
        self.plugin_dir = str(path)
        self.icons_dir = str(Path(__file__).resolve().parents[1] / "templates" / "icons")
        self.accessibility_config_path = str(path / "accessibility.ini")
        self.log_file_path = ""
        self.logging_level_debug = False
        super().__init__()


@pytest.fixture(scope="module")
def qgis_application() -> Iterator[QgsApplication]:
    """ Provide a QGIS application for rendering the preview icons. """
    app = QgsApplication.instance()
    if app is None:
        if sys.platform.startswith("linux") and not any(
            os.environ.get(name) for name in ("DISPLAY", "WAYLAND_DISPLAY", "QT_QPA_PLATFORM")
        ):
            pytest.skip("A display or QT_QPA_PLATFORM is required for Qt widgets")
        app = QgsApplication([], False)
    yield app


@pytest.fixture
def plugin_host(qgis_application: QgsApplication, monkeypatch: pytest.MonkeyPatch,
                tmp_path: Path) -> Iterator[Plugin]:
    """ Create a plugin host with a mock QGIS interface and a real main window.

        :param qgis_application: application used by the plugin
        :param monkeypatch: temporary QGIS interface replacement
        :param tmp_path: temporary plugin settings directory
    """
    main_window = QMainWindow()
    iface = Mock(spec=QgisInterface)
    iface.mainWindow.return_value = main_window
    monkeypatch.setattr(qgis.utils, "iface", iface)

    plugin = PreviewPlugin(tmp_path)
    yield plugin
    if not plugin.unloaded:
        plugin.unload()
    main_window.close()


def test_preview_action_replaces_and_unloads_window(plugin_host: Plugin, monkeypatch: pytest.MonkeyPatch):
    """ Replace the existing preview on each action and clean up through the host.

        :param plugin_host: plugin managing the preview windows
        :param monkeypatch: temporary discovery replacement
    """
    monkeypatch.setattr(QgisDefaultThemeTable, "_discover_icons", lambda self: ["mActionShowAllLayers.svg"])
    dockwidget.init(plugin_host)
    action = next(action for action in plugin_host._actions if action.text() == "QgsApplication.getThemePixmap")
    main_window = plugin_host.mainWindow()

    for _cycle in range(3):
        action.trigger()
        assert len(plugin_host._modules) == 1
        first = next(iter(plugin_host._modules.values()))
        first_key = first.module_name
        object_name = first.objectName()
        first.slider_size.setValue(72)
        assert first.TableWidget_Icons.cellWidget(0, 0).iconSize().width() == int(72 * 0.9)

        action.trigger()
        assert len(plugin_host._modules) == 1
        second = next(iter(plugin_host._modules.values()))
        assert first is not second
        assert first.unloaded and not first.isVisible()
        assert second.isVisible()
        assert first_key in plugin_host
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        assert len(main_window.findChildren(QMainWindow, object_name)) == 1

        second.close()
        assert not plugin_host._modules
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        assert not main_window.findChildren(QMainWindow, object_name)

    action.trigger()
    window = next(iter(plugin_host._modules.values()))
    object_name = window.objectName()
    plugin_host.unload()
    assert window.unloaded and not window.isVisible()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not main_window.findChildren(QMainWindow, object_name)


def test_preview_ignores_reentrant_open_while_loading(plugin_host: Plugin, monkeypatch: pytest.MonkeyPatch):
    """ Avoid creating another preview when event processing reenters the opener.

        :param plugin_host: plugin managing the preview
        :param monkeypatch: temporary discovery replacement
    """
    calls = []

    def discover(_window: QgisDefaultThemeTable) -> List[str]:
        """ Trigger an additional request while the first preview is loading.

            :param _window: preview being initialized
        """
        calls.append(True)
        if len(calls) == 1:
            dockwidget.show_icon(plugin_host)
        return ["mActionShowAllLayers.svg"]

    monkeypatch.setattr(QgisDefaultThemeTable, "_discover_icons", discover)
    dockwidget.show_icon(plugin_host)
    assert len(calls) == 1
    assert len(plugin_host._modules) == 1
    assert not hasattr(plugin_host, "_qgis_theme_icons_opening")
    assert len(plugin_host.mainWindow().findChildren(QMainWindow, "MainWindowQgisThemeIcons")) == 1


def test_missing_theme_does_not_leave_a_window(plugin_host: Plugin, monkeypatch: pytest.MonkeyPatch):
    """ Clean up a failed preview initialization without registering a module.

        :param plugin_host: plugin managing the preview windows
        :param monkeypatch: temporary theme path replacement
    """
    monkeypatch.setattr(QgsApplication, "activeThemePath", staticmethod(lambda: ""))
    monkeypatch.setattr(QgsApplication, "defaultThemePath", staticmethod(lambda: ""))
    with pytest.raises(FileNotFoundError, match="QGIS theme directory"):
        dockwidget.show_icon(plugin_host)
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not plugin_host._modules
    assert not plugin_host.mainWindow().findChildren(QMainWindow, "MainWindowQgisThemeIcons")


def test_failed_replacement_unloads_old_window_and_allows_retry(plugin_host: Plugin, monkeypatch: pytest.MonkeyPatch):
    """ Unload the old preview and allow a retry if replacement initialization fails.

        :param plugin_host: plugin managing the preview
        :param monkeypatch: temporary discovery replacement
    """
    monkeypatch.setattr(QgisDefaultThemeTable, "_discover_icons", lambda self: ["mActionShowAllLayers.svg"])
    dockwidget.show_icon(plugin_host)
    previous = next(iter(plugin_host._modules.values()))

    def fail_discovery(_window: QgisDefaultThemeTable) -> List[str]:
        """ Raise the error produced when theme directories are unavailable.

            :param _window: preview being initialized

            :raises FileNotFoundError: theme directories are unavailable
        """
        raise FileNotFoundError("QGIS theme directory unavailable")

    monkeypatch.setattr(QgisDefaultThemeTable, "_discover_icons", fail_discovery)
    with pytest.raises(FileNotFoundError, match="QGIS theme directory"):
        dockwidget.show_icon(plugin_host)
    assert previous.unloaded and not previous.isVisible()
    assert not plugin_host._modules
    assert not hasattr(plugin_host, "_qgis_theme_icons_opening")
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not plugin_host.mainWindow().findChildren(QMainWindow, "MainWindowQgisThemeIcons")

    monkeypatch.setattr(QgisDefaultThemeTable, "_discover_icons", lambda self: ["mActionShowAllLayers.svg"])
    dockwidget.show_icon(plugin_host)
    assert len(plugin_host._modules) == 1
    assert next(iter(plugin_host._modules.values())).isVisible()


def test_preview_action_loads_installed_qgis_theme(plugin_host: Plugin):
    """ Open and interact with installed QGIS theme icons through the plugin action.

        :param plugin_host: plugin managing the preview window
    """
    if not QDir(QgsApplication.defaultThemePath()).exists():
        pytest.skip("The QGIS default theme resources are required")

    dockwidget.init(plugin_host)
    action = next(action for action in plugin_host._actions if action.text() == "QgsApplication.getThemePixmap")
    action.trigger()
    window = next(iter(plugin_host._modules.values()))
    assert window.isVisible()
    assert window.files
    window.search.setText("mActionShowAllLayers.svg")
    window.search.editingFinished.emit()
    assert "mActionShowAllLayers.svg" in window.files
    window.TableWidget_Icons.cellWidget(0, 0).click()
    assert "QgsApplication.getThemeIcon" in window.PlainEdit_Code.toPlainText()


@pytest.fixture
def theme_preview(plugin_host: Plugin, monkeypatch: pytest.MonkeyPatch,
                  tmp_path: Path) -> Iterator[Tuple[QgisDefaultThemeTable, Dict[str, int]]]:
    """ Provide a preview with filesystem and Qt-resource theme icons.

        :param plugin_host: plugin managing the preview
        :param monkeypatch: temporary QGIS API replacements
        :param tmp_path: temporary filesystem theme directory
    """
    resource_root = ":/images/themes/default"
    resource_theme = f"{resource_root}/mesh"
    if not all(QFile.exists(f"{resource_theme}/{name}") for name in ("MultiTop.svg", "Depth.svg")):
        pytest.skip("QGIS default MultiTop and Depth mesh theme resources are required")

    iterator = QDirIterator(resource_root, QDir.Files, QDirIterator.Subdirectories)
    examples = {}
    while iterator.hasNext() and len(examples) < 3:
        path = iterator.next()
        extension = path.rsplit(".", 1)[-1].lower()
        if extension in {"svg", "png", "gif"} and extension not in examples and not QIcon(path).pixmap(32, 32).isNull():
            examples[extension] = path
    if len(examples) != 3:
        pytest.skip("QGIS resources with renderable SVG, PNG and GIF icons are required")

    for extension, path in examples.items():
        source = QFile(path)
        assert source.open(QIODevice.ReadOnly)
        (tmp_path / f"custom.{extension}").write_bytes(bytes(source.readAll()))
        source.close()

    duplicate = QFile(f"{resource_theme}/MultiTop.svg")
    assert duplicate.open(QIODevice.ReadOnly)
    (tmp_path / "MultiTop.svg").write_bytes(bytes(duplicate.readAll()))
    duplicate.close()
    for index in range(60):
        (tmp_path / f"invalid-{index}.txt").write_text("not an image", encoding="utf-8")

    def theme_icon(name: str) -> QIcon:
        """ Return the active theme icon, or the default theme fallback.

            :param name: relative theme icon path
        """
        active = tmp_path / name
        return QIcon(str(active) if active.is_file() else f"{resource_theme}/{name}")

    calls = {"process_events": 0}

    def process_events(*_args: object):
        """ Count event processing calls during preview construction.

            :param _args: optional Qt event-processing arguments
        """
        calls["process_events"] += 1

    monkeypatch.setattr(QgsApplication, "activeThemePath", staticmethod(lambda: str(tmp_path)))
    monkeypatch.setattr(QgsApplication, "defaultThemePath", staticmethod(lambda: resource_theme))
    monkeypatch.setattr(QgsApplication, "getThemeIcon", staticmethod(theme_icon))
    monkeypatch.setattr(QgsApplication, "processEvents", staticmethod(process_events))
    window = plugin_host.add_module("preview", QgisDefaultThemeTable, parent=plugin_host.mainWindow())
    window.show()
    yield window, calls
    window.close()


def test_theme_discovery_filters_unrenderable_files(theme_preview: Tuple[QgisDefaultThemeTable, Dict[str, int]]):
    """ Show renderable icons from both theme sources without duplicates.

        :param theme_preview: preview and recorded event-processing calls
    """
    window, _calls = theme_preview
    assert {"custom.svg", "custom.png", "custom.gif", "MultiTop.svg", "Depth.svg"} <= set(window.files)
    assert window.files.count("MultiTop.svg") == 1
    assert not any(name.startswith("invalid-") for name in window.files)
    assert window.progress.value() == window.progress.maximum()


def test_discovery_batches_progress_updates(theme_preview: Tuple[QgisDefaultThemeTable, Dict[str, int]]):
    """ Limit event processing while retaining progress updates.

        :param theme_preview: preview and recorded event-processing calls
    """
    _window, calls = theme_preview
    assert 1 < calls["process_events"] <= 50


def test_filter_and_selection_labels_source_reference(theme_preview: Tuple[QgisDefaultThemeTable, Dict[str, int]]):
    """ Filter icons and label the generated default-theme source reference.

        :param theme_preview: preview and recorded event-processing calls
    """
    window, _calls = theme_preview
    window.search.setText("custom.png")
    window.search.editingFinished.emit()
    assert window.files == ["custom.png"]
    button = window.TableWidget_Icons.cellWidget(0, 0)
    assert button.toolTip() == "custom.png"
    button.click()
    text = window.PlainEdit_Code.toPlainText()
    assert 'QgsApplication.getThemeIcon("custom.png")' in text
    assert "Default theme source reference" in text
