# -*- coding: utf-8 -*-
# SPDX-FileCopyrightText: 2025 Deutsche Telekom Technik GmbH <f.vonstudsinske@telekom.de>
# SPDX-License-Identifier: GPL-3.0-only
""" Preview available QGIS theme icons and their loading code. """

from math import ceil
from typing import Any, List

from qgis.PyQt.QtCore import QDir, QDirIterator, QSize, Qt
from qgis.PyQt.QtGui import QCloseEvent, QIcon
from qgis.PyQt.QtWidgets import (QApplication, QLineEdit, QMainWindow, QPlainTextEdit,
                                 QProgressBar, QSlider, QStatusBar, QTableWidget,
                                 QToolButton)
from qgis.core import QgsApplication

from ...submodules.base.ui.base_class import UiModuleBase


FORM_CLASS, _ = UiModuleBase.get_uic_classes(__file__)


class QgisDefaultThemeTable(UiModuleBase, QMainWindow, FORM_CLASS):
    """ Preview renderable icons from the active and default QGIS themes. """

    PlainEdit_Code: QPlainTextEdit
    slider_columns: QSlider
    slider_size: QSlider

    def __init__(self, **kwargs: Any):
        """ Create the theme icon preview.

            :param kwargs: module arguments including the plugin, module name and optional parent

            :raises FileNotFoundError: neither theme directory is available
        """
        UiModuleBase.__init__(self, **kwargs)
        QMainWindow.__init__(self, kwargs.get("parent"))
        self.setupUi(self)

        self._files: List[str] = []

        self.setStatusBar(QStatusBar())
        self.search = QLineEdit()
        self.search.setPlaceholderText("type to search for name")
        self.search.setClearButtonEnabled(True)
        self.statusBar().addWidget(self.search)
        self.progress = QProgressBar()
        self.connect(self.progress.valueChanged, lambda *_: QgsApplication.processEvents())
        self.statusBar().addWidget(self.progress)

        # define the column count
        self.c = self.slider_columns.value()
        self.r = ceil(len(self.files) / self.c)

        try:
            self._files = self._discover_icons()
        except FileNotFoundError:
            self.unload()
            raise

        # resize connections
        self.connect(self.slider_columns.sliderReleased, self.reset_table)
        self.connect(self.slider_size.sliderReleased, self.reset_table)
        self.connect(self.slider_columns.valueChanged, lambda *_: self.set_slider_label_text())
        self.connect(self.slider_columns.valueChanged, lambda *_: self.reset_table())
        self.connect(self.slider_size.valueChanged, lambda *_: self.set_slider_label_text())
        self.connect(self.slider_size.valueChanged, lambda *_: self.reset_table())
        self.connect(self.search.editingFinished, self.reset_table)
        self.connect(self.search.returnPressed, self.reset_table)
        self.set_slider_label_text()

        self.setWindowTitle(f"{len(self.files)} icon(s)")
        self.setWindowIcon(QgsApplication.getThemeIcon("mActionShowAllLayers.svg"))

        # load table
        self.reset_table()

    def _discover_icons(self) -> List[str]:
        """ Return sorted, renderable icon paths from the available QGIS themes.

            :raises FileNotFoundError: neither theme directory is available
        """
        theme_dirs = []
        for theme_path in (QgsApplication.activeThemePath(),
                           QgsApplication.defaultThemePath()):
            if theme_path and QDir(theme_path).exists() and theme_path not in theme_dirs:
                theme_dirs.append(theme_path)

        if not theme_dirs:
            raise FileNotFoundError("Could not find the active or default QGIS theme directory.")

        self.progress.setToolTip(
            "Theme directories:\n" + "\n".join(str(path) for path in theme_dirs)
        )
        files = set()
        for theme_dir in theme_dirs:
            iterator = QDirIterator(theme_dir, QDir.Files, QDirIterator.Subdirectories)
            directory = QDir(theme_dir)
            while iterator.hasNext():
                files.add(directory.relativeFilePath(iterator.next()).replace("\\", "/"))
        files = sorted(files)
        self.progress.setValue(0)
        self.progress.setFormat("Discovering theme icons")
        self.progress.setMaximum(len(files))

        icons = []
        progress_step = max(1, ceil(len(files) / 20))
        for index, file in enumerate(files, start=1):
            icon: QIcon = QgsApplication.getThemeIcon(file)
            if not icon.isNull() and not icon.pixmap(32, 32).isNull():
                icons.append(file)
            if index % progress_step == 0 or index == len(files):
                self.progress.setValue(index)
        return icons

    def button_clicked(self, icon: str):
        """ Display code to load the selected icon and a default-theme source reference.

            :param icon: relative theme icon path
        """
        code = f'#   "{icon}"\n'
        code += f'icon: QIcon = QgsApplication.getThemeIcon("{icon}")\n'
        code += f'pix: QPixmap = QgsApplication.getThemePixmap("{icon}", ' \
                f'QColor(0, 0, 0, 0), QColor(0, 0, 0, 0), size=64)'

        # create url to Github
        base_url = "https://github.com/qgis/QGIS/tree/master/images/themes/default/"
        base_url += icon

        code += f"\n\nDefault theme source reference (QGIS master; may not match the active theme):\n{base_url}\n"

        self.PlainEdit_Code.setPlainText(code)

    def set_slider_label_text(self):
        """ Update the slider labels with their current and maximum values. """
        self.Label_Columns.setText(f"Columns ({self.slider_columns.value()} / {self.slider_columns.maximum()}):")
        self.Label_Size.setText(f"Icon Size ({self.slider_size.value()} / {self.slider_size.maximum()}):")

    def reset_table(self):
        """ Rebuild the icon table for the current search and slider settings.

            Leave the existing table unchanged while a slider is pressed or when no icons match.
        """
        self.search.setStyleSheet("")

        if self.slider_size.isSliderDown() or self.slider_columns.isSliderDown():
            # still moving...
            return

        files = self.files
        if not files:
            self.search.setStyleSheet("QLineEdit { background: rgb(255, 0, 0, 60);}")
            return

        QApplication.setOverrideCursor(Qt.BusyCursor)
        self.setEnabled(False)
        self.TableWidget_Icons.clear()
        self.c = self.slider_columns.value()
        self.r = ceil(len(files) / self.c)
        self.TableWidget_Icons.setColumnCount(self.c)
        self.TableWidget_Icons.setRowCount(self.r)
        self.resize_cells()
        # extra width is the size of everything around the table
        extra_width = self.width() - self.TableWidget_Icons.viewport().width()
        # new width is the width around the table + the width of the table with all icons
        new_width = extra_width + self.TableWidget_Icons.horizontalHeader().length()
        screen = self.screen() if hasattr(self, "screen") else None
        screen = screen or QApplication.primaryScreen()
        if screen is not None:
            new_width = min(new_width, screen.availableGeometry().width())
        self.resize(int(new_width), self.height())
        self.setEnabled(True)
        QApplication.restoreOverrideCursor()

    @property
    def files(self) -> List[str]:
        """ Return icon paths matching the case-insensitive search text. """
        search = self.search.text()
        if search:
            files = [f for f in self._files if search.lower() in f.lower()]
        else:
            files = self._files

        return files

    def resize_cells(self):
        """ Populate and size the icon table for the current filter and sliders. """

        size = self.slider_size.value()

        # Headereinstellungen setzen, damit Header eine feste Breite & Höhe haben
        self.TableWidget_Icons.horizontalHeader().setMinimumSectionSize(size)
        self.TableWidget_Icons.verticalHeader().setMinimumSectionSize(size)
        self.TableWidget_Icons.horizontalHeader().setMaximumSectionSize(size)
        self.TableWidget_Icons.verticalHeader().setMaximumSectionSize(size)

        files = self.files

        # progressbar
        self.progress.setValue(0)
        self.progress.setMaximum(len(files))
        self.progress.setFormat("Lade Tabelle")

        for col in range(self.c):
            self.TableWidget_Icons.setColumnWidth(col, size)
        for row in range(self.r):
            self.TableWidget_Icons.setRowHeight(row, size)

        progress_step = max(1, len(files) // 20)
        for index, file in enumerate(files, start=1):
            row, col = divmod(index - 1, self.c)
            button = QToolButton()
            button.setText("")
            button.setToolTip(file)
            button.clicked.connect(lambda *_, icon_file=file: self.button_clicked(icon_file))
            button.setIcon(QgsApplication.getThemeIcon(file))
            button.setIconSize(QSize(int(size * 0.9), int(size * 0.9)))
            self.TableWidget_Icons.setCellWidget(row, col, button)

            if index % progress_step == 0 or index == len(files):
                self.progress.setValue(index)

        self.progress.setFormat(f"Tabelle geladen mit {len(files)} Icons.")

    def closeEvent(self, event: QCloseEvent):
        """ Unregister the preview when its window is closed.

            :param event: close event from Qt
        """
        self.TableWidget_Icons.clear()
        if not self.unloaded:
            self.unload(self_unload=True)
        event.accept()
