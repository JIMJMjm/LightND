from sys import exit
from typing import Callable, overload

from PySide6.QtCore import Signal, Qt
from PySide6.QtGui import QIcon, QMouseEvent, QFont, QIntValidator, QPixmap
from PySide6.QtWidgets import QApplication, QLabel, QButtonGroup, QScrollArea, QWidget, QPushButton, QCheckBox, \
    QLineEdit, QLayout, QVBoxLayout

from config import LANG

_PIXMAP_CACHE = {}
_ICON_CACHE = {}


def cached_pixmap(path: str, size: tuple[int, int] = None) -> QPixmap:
    """Load and optionally scale a pixmap once; QPixmap is implicitly shared."""
    key = (path, size)
    pixmap = _PIXMAP_CACHE.get(key)
    if pixmap is None:
        pixmap = QPixmap(path)
        if size is not None:
            pixmap = pixmap.scaled(*size)
        _PIXMAP_CACHE[key] = pixmap
    return pixmap


def cached_icon(path: str) -> QIcon:
    icon = _ICON_CACHE.get(path)
    if icon is None:
        icon = QIcon(path)
        _ICON_CACHE[path] = icon
    return icon


# Shared style sheet for the text variant of ``ClickableLabel``: Qt parses it
# once per application instead of once per label. Border colours vary per
# label, so the picture variant keeps its own small sheet.
_CLICKABLE_STYLE = (
    'ClickableLabel[kind="text"] { color: black; }\n'
    'ClickableLabel[kind="text"]:hover { color: blue; }'
)


def install_clickable_style() -> None:
    app = QApplication.instance()
    if app is None:
        return
    if app.styleSheet() != _CLICKABLE_STYLE:
        app.setStyleSheet(_CLICKABLE_STYLE)


def extand_list_to(lis, a, b):
    if not lis:
        return [[0] * a for _ in range(b)]
    la = len(lis[0]) if lis else 0
    lb = len(lis)
    if a > la:
        for row in lis:
            row += [0] * (a - la)
    if b > lb:
        for _ in range(b - lb):
            lis.append([0] * a)
    return lis


class ClickableLabel(QLabel):
    lclicked = Signal()
    rclicked = Signal()
    clicked = lclicked

    def __init__(self, parent=None, text="", pic: tuple | bool = False):
        super().__init__(text, parent)
        self.isEnabled = True
        self.setText(text)

        if pic:
            self.setProperty('kind', 'pic')
            super().setStyleSheet(
                'QLabel { border: 2px solid transparent; }\n'
                f'QLabel:hover {{ border: 2px solid rgba{pic}; }}'
            )
        else:
            self.setProperty('kind', 'text')
            install_clickable_style()

    def setStyleSheet(self, styleSheet):
        # A widget-level sheet replaces the shared click style, like before.
        if styleSheet and self.property('kind'):
            self.setProperty('kind', '')
        super().setStyleSheet(styleSheet)

    def mousePressEvent(self, event: QMouseEvent):
        if not self.isEnabled:
            return

        if event.button() == Qt.MouseButton.LeftButton:
            self.lclicked.emit()
        if event.button() == Qt.MouseButton.RightButton:
            self.rclicked.emit()
        super().mousePressEvent(event)

    def setEnabled(self, arg__1: bool, /):
        self.isEnabled = arg__1

    def resizeAsText(self):
        self.resize(self.sizeHint())

    def textSize(self) -> tuple[int]:
        return self.sizeHint().toTuple()


class DPushButton(QPushButton):
    rclicked = Signal(int)
    lclicked = Signal(int)

    def __init__(self, parent=None, text=""):
        super().__init__(text, parent)

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.RightButton:
            self.rclicked.emit(1)
        if event.button() == Qt.MouseButton.LeftButton:
            self.lclicked.emit(0)
        super().mousePressEvent(event)


class AdvButtonGroup(QButtonGroup):
    def __init__(self, parent=None, exclusive: bool = True, buttons=None):
        super().__init__(parent)

        if buttons is None:
            buttons = []

        self.isExclusive = exclusive
        self.buttons = buttons

        self.setExclusive(self.isExclusive)

        for i in self.buttons:
            self.addButton(i)

    def __getitem__(self, item):
        return self.buttons[item]

    def AddButtons(self, buttons: list):
        for i in buttons:
            self.addButton(i)


class ScrollField(QScrollArea):
    def __init__(self, parent=None, widgets=None, Geometry: tuple[int, int, int, int] = ()):
        super().__init__(parent)

        if widgets is None:
            widgets = []
        if not Geometry:
            Geometry = (0, 0, 0, 0)

        self.widgets = widgets
        self.mainwidget = QWidget()
        self.setGeometry(*Geometry)  # NOQA
        self.Geometry = Geometry
        self.setWidget(self.mainwidget)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.widget_size = [0, 0]
        for y, i in enumerate(self.widgets):
            i.setParent(self.mainwidget)
            size = i.size().toTuple()
            i.move(0, self.widget_size[1])
            self.widget_size[0] = size[0]
            self.widget_size[1] += size[1]

        self.mainwidget.setGeometry(*self.Geometry[:2], *self.widget_size)  # NOQA

    def addWidget(self, widget: QWidget):
        size = widget.size().toTuple()
        widget.setParent(self.mainwidget)
        widget.move(0, self.widget_size[1])
        if not self.widget_size[0]:
            self.widget_size[0] = size[0] - 18  # NOQA
        self.widget_size[1] += size[1]  # NOQA
        self.mainwidget.setGeometry(*self.Geometry[:2], *self.widget_size)  # NOQA

        self.widgets.append(widget)

    def __getitem__(self, item):
        return self.widgets[item]

    def clearself(self):
        """
        Should only be used at bookgrid.
        :return: None
        """
        if not self.widgets:
            return

    def setMainWidget(self, widget):
        self.mainwidget = widget
        self.setWidget(self.mainwidget)

    def resetMainWidget(self):
        self.mainwidget = QWidget()
        self.setWidget(self.mainwidget)

    def expandMainWidget(self, dlt: tuple[int, int]):
        w, h = self.mainwidget.width(), self.mainwidget.height()
        dw, dh = dlt
        self.mainwidget.resize(w + dw, h + dh)

    def removeWidget(self, index: int = 0):
        r_widget = self.widgets.pop(index)
        _, h = r_widget.size().toTuple()
        r_widget.setParent(None)
        for i in self.widgets[index:]:
            i.move(i.x(), i.y() - h)
        self.mainwidget.resize(self.mainwidget.width(), self.mainwidget.height() - h)

    def __repr__(self):
        return f"<{self.__class__.__name__} widgets={self.widgets}>"


class ExitButton(QPushButton):
    def __init__(self, parent=None, Geometry=None):
        super().__init__(parent)
        self.setText(LANG['exit'])
        self.setFont(DefaultFont())
        self.clicked.connect(exit)
        if Geometry:
            self.setGeometry(Geometry)


class DefaultFont(QFont):
    def __init__(self, size=13, bold=False, underline=False):
        super().__init__()
        self.setFamily("Times New Roman")
        self.setPointSize(size)
        if bold:
            self.setBold(True)
        if underline:
            self.setUnderline(True)

    def setFont(self, font):
        self.setFamily(font)
        return self


class GroupedWidgets(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.group_width = 0
        self.group_height = 0
        self.unit_size = None
        self.widgets = []

    def addWidget(self, widget: QWidget, grid_pos: tuple[int, int]):
        widget.setParent(self)
        if not self.unit_size:
            self.unit_size = widget.size().toTuple()
        cur_width = self.unit_size[0] * (grid_pos[0] + 1)
        cur_height = self.unit_size[1] * (grid_pos[1] + 1)
        if cur_width > self.group_width:
            self.group_width = cur_width
        if cur_height > self.group_height:
            self.group_height = cur_height

        widget.move(cur_width - self.unit_size[0], cur_height - self.unit_size[1])
        self.widgets.append(widget)

    def __getitem__(self, item):
        return self.widgets[item]

    def __str__(self):
        return self.widgets


class WidgetGrid(QWidget):
    def __init__(self, parent):
        super().__init__(parent)

        self.childsize = [0, 0]
        self.gridsize = [1, 1]
        self.rendersize = [0, 0]
        self.grid = [[None]]
        self.widget_list = []
        self.differ = [0, 0]

    def __getitem__(self, item):
        a = []
        for i in self.grid:
            a += i
        return a[item]

    @property
    def widgetList(self):
        if self.widget_list:
            return self.widget_list
        a = []
        lasi = 0
        for i in range(len(self.grid[-1])):
            if self.grid[-1][i] == 0:
                lasi = i
        for i in self.grid[:-1]:
            a += i
        a += self.grid[-1][:lasi]
        return a

    @widgetList.setter
    def widgetList(self, a):
        self.widget_list = a

    def setWidgetAt(self, widget, pos=(0, 0)):
        grid = self.grid
        grid = extand_list_to(grid, *pos)
        grid[pos[0]][pos[1]] = widget
        self.grid = grid
        self.gridsize = [len(grid[0]), len(grid)]
        widget.setParent(self)

    def setChildSize(self, csize=None):
        if csize is None:
            csize = [1, 1]
        self.childsize = csize
        self.rendersize = [self.gridsize[0] * csize[0], self.gridsize[1] * csize[1]]

    def addWidget(self, widget, spec_size: int = None):
        if (self.gridsize[0] != 1 and self.gridsize[1] != 1) and spec_size:
            print('SpecSize is not available if grid is not single dimension')
            return

        for i in range(self.gridsize[0] * self.gridsize[1]):
            x = i // self.gridsize[0]
            y = i % self.gridsize[0]
            if self.grid[x][y]:
                continue
            self.grid[x][y] = widget
            widget.setParent(self)
            widget.move(y * self.childsize[0] + self.differ[0], x * self.childsize[1] + self.differ[1])

            if not spec_size:
                return

            if self.gridsize[0] != 1:
                self.differ[0] += spec_size - self.childsize[0]
            else:
                self.differ[1] += spec_size - self.childsize[1]
            return

    def setGridSize(self, gsize: tuple):
        if not gsize:
            gsize = (1, 1)
        self.gridsize = gsize
        self.grid = extand_list_to(self.grid, *gsize)

    def clearself(self):
        a = []
        for i in self.grid:
            a += i
        if not a[0]:
            return
        for i in a:
            i.setParent(None)
        self.gridsize = [1, 1]
        self.rendersize = [0, 0]
        self.grid = [[0]]

    def __repr__(self):
        return f"<{self.__class__.__name__} grid={self.grid}>"


class BoundWidgetGrid(QWidget):
    def __init__(self, parent, widget_list):
        super().__init__(parent)
        self.widget_list = widget_list
        for i in self.widget_list:
            i.setParent(self)
        self.gridsize = (0, 0)
        self.childsize = (0, 0)

    def setWidgetList(self, widget_list):
        self.widget_list = widget_list

    def setGridSize(self, gsize: tuple[int, int]):
        if not all(gsize):
            print('Grid size is not valid!')
            return
        self.gridsize = gsize

    def setChildSize(self, csize: tuple[int, int]):
        if not all(csize):
            print('Child size is not valid!')
            return
        self.childsize = csize

    def render_widgetList(self):
        self.setFixedSize(self.gridsize[0] * self.childsize[0], self.gridsize[1] * self.childsize[1])
        for i in range(self.gridsize[0] * self.gridsize[1]):
            x = i // self.gridsize[0]
            y = i % self.gridsize[0]
            self.widget_list[i].move(y * self.childsize[0], x * self.childsize[1])


class BinaryCheckBox(QCheckBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTristate(True)

    def nextCheckState(self):
        if self.checkState() == Qt.CheckState.Checked:
            self.setCheckState(Qt.CheckState.Unchecked)
        else:
            self.setCheckState(Qt.CheckState.Checked)


class AbstractSignalBond:
    @overload
    def __init__(self, signals: tuple):
        ...

    @overload
    def __init__(self, *args):
        ...

    def __init__(self, signals, *args):
        self.signals = signals
        if isinstance(signals, Signal):
            self.signals = (signals, *args)
        self.__is_locked__ = False

    def setConnection(self, function: Callable):
        def exclusive_function():
            if self.__is_locked__:
                return
            self.__is_locked__ = True
            try:
                for signa in self.signals:
                    signa.emit()
                function()
            finally:
                self.__is_locked__ = False

        for i in self.signals:
            i.connect(exclusive_function)


class LineEditPair(QWidget):
    textChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)

        self.lineEdit1 = QLineEdit(self)
        self.sepText = QLabel(self)
        self.lineEdit2 = QLineEdit(self)
        self.lineEdit1.textChanged.connect(self.__emit_textChnage)
        self.lineEdit2.textChanged.connect(self.__emit_textChnage)

        self.__Lw__ = 0

    def setSeparationText(self, text):
        self.sepText.setText(text)

    def setLineEditWidth(self, width):
        self.__Lw__ = width
        self.rerender()

    def rerender(self):
        sepsize = self.sepText.sizeHint().toTuple()
        self.sepText.setGeometry(int((self.width() - sepsize[0]) / 2), int((self.height() - sepsize[1]) / 2), *sepsize)
        if not self.__Lw__:
            self.__Lw__ = int((self.width() - sepsize[0]) / 2)
        self.lineEdit1.setGeometry(0, 0, self.__Lw__, self.height())
        self.lineEdit2.setGeometry(self.__Lw__ + sepsize[0], 0, self.__Lw__, self.height())

    def __emit_textChnage(self):
        self.textChanged.emit()

    def setGeometry(self, x: int, y: int, w: int, h: int, /):
        super().setGeometry(x, y, w, h)
        self.rerender()

    def setText(self, text: tuple[int, int]):
        self.lineEdit1.setText(str(text[0]))
        self.lineEdit2.setText(str(text[1]))

    def setValidator(self, validator: QIntValidator):
        self.lineEdit1.setValidator(validator)
        self.lineEdit2.setValidator(validator)

    def text(self):
        return self.lineEdit1.text(), self.lineEdit2.text()


class BLayOut(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.layout = None
        self.widget_list = []

    def setLayout(self, layout: QLayout):
        self.layout = layout
        for i in self.widget_list:
            self.layout.addWidget(i)
        super().setLayout(layout)

    def addWidget(self, widget: QWidget, *args):
        widgets = [widget] + list(args)
        for widget in widgets[:]:
            if not isinstance(widget, QWidget):
                widgets.remove(widget)
            self.widget_list.append(widget)
        if not self.layout:
            return
        for i in widgets:
            self.layout.addWidget(i)

    def setSpacing(self, spacing: int):
        self.layout.setSpacing(spacing)

    def setContentsMargins(self, *args):
        self.layout.setContentsMargins(*args)
