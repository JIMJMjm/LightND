"""Qt widgets and windows of LightND (merged from the former ``ui`` package)."""
from datetime import datetime
from math import isclose
from os import getcwd, startfile
from os.path import exists as ext
from typing import Literal, overload

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt, QRect as rct, Signal
from PySide6.QtGui import QDoubleValidator, QFont, QIntValidator, QPixmap, Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QMainWindow, QProgressBar, QPushButton, QSlider,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)
from pypinyin import slug

from BySide import (AdvButtonGroup, BLayOut, ClickableLabel, DefaultFont, ExitButton, LineEditPair,
                    ScrollField, WidgetGrid, cached_icon, cached_pixmap)
from book_struct import BankedBook, BookLuxury, HmzedBook, average_rating, rating_entry
from bookbank import add_to_bank, getTimeStringFromStamp, read_hmz_par
from config import (CONFIG, CONFIG_NOTATION, ConfigInterval, confirm_name, DEFAULT_SETTING,
                    get_global_settings as ggs, LANG, modify_global_settings as mgs,
                    translate_to as tsl)


# ================================================================================================
# from ui/ui_rating.py
# ================================================================================================

class StarRatingWidget(QWidget):
    rating_changed = Signal()
    hoverMovement = Signal(tuple)

    @overload
    def __init__(self, parent=None, click=Literal[False]):
        ...

    @overload
    def __init__(self, parent=None, rating_: float = 0.0, weight: float = 1.0, click=Literal[True]):
        ...

    def __init__(self, parent=None, rating_: float = 0.0, weight: float = 1.0, click=True):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.r_rating = rating_
        self.rating = int(round(rating_, 0))
        self.star_zize = 20
        self.clickable = click
        self.weight = weight
        self.setFixedSize(5*self.star_zize+10, self.star_zize)

        self._sstate = (cached_pixmap("images/star_e_t.png", (self.star_zize, self.star_zize)),
                        cached_pixmap("images/star_h.png", (self.star_zize, self.star_zize)),
                        cached_pixmap("images/star_f.png", (self.star_zize, self.star_zize)))

        self._stars = []
        for i in range(5):
            star = QLabel(self)
            star.setGeometry(i*(self.star_zize+2), 0, self.star_zize, self.star_zize)
            self._stars.append(star)

        self.hover_widget = None

        self._update_display()

        if not click:
            self.hoverMovement.connect(lambda pos: self.hover_widget.move(pos[0] + 200, pos[1] + 60))
            return

        self.weight_count = QDialog(self)
        self.weight_count.setFixedSize(320, 120)

        self.h_slider = QSlider(Qt.Orientation.Horizontal, parent=self.weight_count,
                                tickPosition=QSlider.TickPosition.TicksBelow, tickInterval=10)
        self.h_slider.move(0, 60)
        self.h_slider.setFixedSize(320, 60)
        self.h_slider.setRange(0, 100)
        self.h_slider.setValue(self.getSliderValuefrom(self.weight))

        self.h_lineedit = QLineEdit(parent=self.weight_count, text=str(self.weight))
        self.h_lineedit.setGeometry(20, 15, 90, 35)
        self.h_lineedit.setFont(QFont('Times New Roman', 14))
        self.h_lineedit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dv = QDoubleValidator(decimals=2)
        dv.setRange(0.50, 1.50)
        self.h_lineedit.setValidator(dv)

        self.h_button = QPushButton(LANG['CTASK_confirm'], parent=self.weight_count)
        self.h_button.setGeometry(210, 15, 90, 35)

        self.h_slider.valueChanged.connect(lambda val: self.setHText(val))
        self.h_lineedit.textChanged.connect(lambda val: self.setHValue(val))
        self.h_button.clicked.connect(self.closeWeight)

    @staticmethod
    def getSliderValuefrom(trueWeight: float) -> int:
        return int((trueWeight - 1) * 100 + 50 + 0.5)

    @staticmethod
    def getTrueWeightfrom(sliderValue: int) -> float:
        return round(1 + (sliderValue - 50) / 100, 2)

    def closeWeight(self):
        self.weight = self.getTrueWeightfrom(self.h_slider.value())
        self.weight_count.close()

    def setHText(self, value: int):
        self.h_lineedit.blockSignals(True)
        self.h_lineedit.setText(str(self.getTrueWeightfrom(value)))
        self.h_lineedit.blockSignals(False)

    def setHValue(self, value):
        if not value:
            return
        value = float(value)
        self.h_slider.blockSignals(True)
        self.h_slider.setValue(self.getSliderValuefrom(value))
        self.h_slider.blockSignals(False)

    def setWeight(self, weight: float):
        self.weight = weight
        self.setHValue(weight)
        self.setHText(self.h_slider.value())

    def setHoverWidget(self, hover_widget):
        self.hover_widget = hover_widget

    def _update_display(self):
        rating = self.rating
        r_rating = self.r_rating
        if self.hover_widget is not None:
            self.hover_widget.setText(f'{r_rating:.2f}')
        for i in range(5):
            star_value = int(min(max(rating - i * 2, 0), 2))
            self._stars[i].setPixmap(self._sstate[star_value])

    def set_rating(self, Rrating: float):
        if self.r_rating == Rrating:
            return
        self.rating = int(Rrating + 0.5)
        self.r_rating = Rrating
        self._update_display()
        self.rating_changed.emit()

    def get_rating(self):
        return self.rating

    def mousePressEvent(self, event):
        if not self.clickable:
            return
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            self._handle_click(pos)
        if event.button() == Qt.MouseButton.RightButton:
            self.weight_count.show()

    def enterEvent(self, event, /):
        if self.hover_widget is None:
            return
        self.hover_widget.setHidden(False)

    def leaveEvent(self, event, /):
        if self.hover_widget is None:
            return
        self.hover_widget.setHidden(True)

    def mouseMoveEvent(self, event, /):
        self.hoverMovement.emit((event.x(), event.y()))

    def _handle_click(self, pos):
        for i in range(5):
            star_rect = self._stars[i].geometry()
            if not star_rect.contains(pos):
                continue
            relative_x = pos.x() - star_rect.x()
            half_width = self.star_zize / 2
            new_rating = i * 2 + 1 + (relative_x >= half_width)
            self.set_rating(new_rating)
            break


class FavouriteWidget(QWidget):
    clicked = Signal(bool)

    def __init__(self, parent=None, fav=False):
        super().__init__(parent)
        self._fav = fav
        self._full = cached_pixmap("images/heart_f.png")
        self._empty = cached_pixmap("images/heart_e.png")
        self.setFixedSize(20, 20)
        self.mainwidget = QLabel(parent=self)

        self.update_display()

    def setFaved(self, fav):
        self._fav = fav
        self.update_display()

    def update_display(self):
        if self._fav:
            self.mainwidget.setPixmap(self._full)
        else:
            self.mainwidget.setPixmap(self._empty)

    def mousePressEvent(self, event, /):
        if event.button() == Qt.MouseButton.LeftButton:
            self._fav = not self._fav
            self.clicked.emit(self._fav)
            self.update_display()

    def get_fav(self):
        return self._fav

# Aliases formerly provided to the sibling modules by relative imports.
Rtw = StarRatingWidget
Fvw = FavouriteWidget


# ================================================================================================
# from ui/ui_ctask.py
# ================================================================================================

EMPTY = QtCore.Qt.CheckState(0)
HALF = QtCore.Qt.CheckState(1)
FULL = QtCore.Qt.CheckState(2)

font = QtGui.QFont()
font.setFamily("Microsoft YaHei")
font.setPointSize(10)

font1 = QtGui.QFont()
font1.setFamily("宋体")
font1.setPointSize(11)


def get_default_name(selected_volumes: list):
    ind = 0
    i = selected_volumes[0]
    res = ''
    while ind < len(selected_volumes) and i <= selected_volumes[-1]:
        if i != selected_volumes[ind]:
            i += 1
            continue
        if ind + 1 == len(selected_volumes):
            res += str(selected_volumes[-1])
            break
        if i + 1 != selected_volumes[ind + 1]:
            res += str(i)
            res += '+'
        elif i - 1 != selected_volumes[ind - 1]:
            res += str(i)
            res += '~'
        i += 1
        ind += 1
    return res


def restore_from_default_name(path):
    dirs = path.split('/')
    if dirs[-2] != 'Slices':
        return 0
    filename = dirs[-1]
    if filename[0] != '[':
        return 0
    if filename[-6:] != '].docx':
        return 0
    return int(filename[1])


class TitleWidget(QWidget):
    def __init__(self, img, text: str, parent=None):
        super().__init__(parent=parent)

        self.image_path = img
        self.text = text

        self.setGeometry(0, 0, 500, 50)

        self.title_task = QFrame(self)

        self.line = QFrame(parent=self.title_task)
        self.line.setGeometry(QtCore.QRect(40, 0, 3, 51))
        self.line.setFrameShape(QFrame.Shape.VLine)
        self.line.setFrameShadow(QFrame.Shadow.Sunken)
        self.line.setObjectName("line")

        self.titletxt = QLabel(parent=self.title_task)
        self.titletxt.setGeometry(QtCore.QRect(62, 0, 431, 51))

        self.titletxt.setFont(font1)
        self.titletxt.setWordWrap(True)
        self.titletxt.setObjectName("label")
        self.titletxt.setText(self.text)

        self.Thumbnail = QLabel(parent=self.title_task)
        self.Thumbnail.setGeometry(QtCore.QRect(0, 0, 41, 51))
        if 'byte' not in str(type(self.image_path)):
            self.Thumbnail.setPixmap(QtGui.QPixmap(self.image_path).scaled(41, 51))
        else:
            pm = QtGui.QPixmap()
            pm.loadFromData(self.image_path)
            self.Thumbnail.setPixmap(pm.scaled(41, 51))
        self.Thumbnail.setObjectName("Thumbnail")


class ChapterWigdet(QWidget):
    def __init__(self, parent, chap: str):
        super().__init__(parent)

        self.checked = False

        self.setFixedSize(441, 30)
        self.label = ClickableLabel(parent=self, text=chap)
        self.label.setObjectName('MAIN')
        self.setStyleSheet(
            "#MAIN { border: 2px solid rgb(180, 180, 180); }"
            "#MAIN:hover { border: 2px solid rgba(219, 112, 147, 200);"
            " color: rgb(219, 112, 147);}"
        )
        self.label.setFont(font)
        self.label.setStyleSheet("QLabel { padding: 0px 0px 0px 5px; }")
        self.label.setGeometry(1, 0, 401, 30)

        self.checkBox = QtWidgets.QCheckBox(parent=self)
        self.checkBox.setText('')
        self.checkBox.setGeometry(410, 0, 20, 30)
        self.checkBox.clicked.connect(self.upd)
        self.label.clicked.connect(self.upd)

    def upd(self):
        if not self.checkBox.isEnabled():
            return
        self.setChecked(not self.checked)

    def setChecked(self, checked: bool):
        self.checked = checked
        self.checkBox.setChecked(checked)


class VolumeWidget(QWidget):
    delta_ex = QtCore.Signal(int)

    def __init__(self, text: str | list, parent=None, chapters: bool = False, ext_chaps: list | bool = None):
        super().__init__(parent)
        if ext_chaps is None:
            ext_chaps = []

        self.isChecked = False
        self.setGeometry(0, 0, 500, 40)

        self.volume = QFrame(self)
        self.volume.setStyleSheet("#Task { border: 2px solid rgb(80, 80, 80); }")
        self.volume.setObjectName("Task")
        self.volume.setGeometry(0, 0, 481, 41)

        self.line = QFrame(parent=self.volume)
        self.line.setGeometry(40, 0, 3, 41)
        self.line.setFrameShape(QFrame.Shape.VLine)
        self.line.setFrameShadow(QFrame.Shadow.Sunken)
        self.line.setObjectName("line")

        self.label = ClickableLabel(parent=self.volume)
        self.label.setGeometry(58, 0, 390, 40)
        self.label.setFont(font)
        self.label.setWordWrap(True)
        self.label.setObjectName("label")

        if not chapters:
            self.checkBox = QtWidgets.QCheckBox(parent=self.volume)
            self.checkBox.setText("")
            self.checkBox.setIconSize(QtCore.QSize(20, 20))
            self.checkBox.setChecked(False)
            self.checkBox.setObjectName("checkBox")
            self.checkBox.setGeometry(14, 13, 16, 16)
            self.label.setText(text)

            self.checkBox.clicked.connect(self.update_state)
            self.label.lclicked.connect(self.update_state)
            return

        self._text = text[1:]
        self.ext_chaps = self._text if ext_chaps is True else ext_chaps
        self._exp_len = len(self._text) * 29 + 2

        self._dar = cached_pixmap('images/d_arrow.png', (16, 16))
        self._rar = cached_pixmap('images/r_arrow.png', (16, 16))
        self._arrow = ClickableLabel(parent=self.volume)
        self._arrow.clicked.connect(self.handle_arrow)
        self._arrow.setGeometry(14, 13, 16, 16)
        self._arrow.setPixmap(self._rar)
        self._arrow_clicked = False

        self.line2 = QFrame(parent=self.volume)
        self.line2.setGeometry(440, 0, 3, 41)
        self.line2.setFrameShape(QFrame.Shape.VLine)
        self.line2.setFrameShadow(QFrame.Shadow.Sunken)
        self.line2.setObjectName("line")

        self.checkBox = QCheckBox(self.volume)
        self.checkBox.setTristate(True)
        self.checkBox.setCheckState(EMPTY)
        self.checkBox.setGeometry(450, 0, 20, 40)

        self.label.setText(text[0])
        self.label.lclicked.connect(self.handle_arrow)
        self.label.rclicked.connect(self.handle_volume_checkbox)

        self.chapterWidgets = WidgetGrid(self.volume)
        self.chapterWidgets.setGridSize((1, len(self._text)))
        self.chapterWidgets.setChildSize((441, 29))
        self.chapterWidgets.move(39, 41)
        self.chapterWidgets.setHidden(True)
        if ext_chaps is True:
            self.checkBox.setCheckState(FULL)
            self.checkBox.setEnabled(False)
        self.generate_chaps()
        self.checkBox.clicked.connect(self.handle_volume_checkbox)

    def update_state(self):
        self.set_state(not self.isChecked)

    def set_state(self, checked):
        self.isChecked = checked
        self.checkBox.setChecked(checked)

    def generate_chaps(self):
        for i in self._text:
            cpi = ChapterWigdet(self.chapterWidgets, i)
            self.chapterWidgets.addWidget(cpi)
            if i in self.ext_chaps:
                cpi.checkBox.setEnabled(False)
                cpi.checkBox.setChecked(True)
                continue
            cpi.checkBox.clicked.connect(self.upd_volume_checkbox)
            cpi.label.clicked.connect(self.upd_volume_checkbox)

    def expand_chaps(self):
        self.chapterWidgets.setHidden(False)
        self.volume.resize(self.volume.width(), self.volume.height() + self._exp_len)
        self.resize(self.width(), self.height() + self._exp_len)
        self._arrow.setPixmap(self._dar)
        self.delta_ex.emit(self._exp_len)

    def extract_chaps(self):
        self.chapterWidgets.setHidden(True)
        self.volume.resize(self.volume.width(), self.volume.height() - self._exp_len)
        self.resize(self.width(), self.height() - self._exp_len)
        self._arrow.setPixmap(self._rar)
        self.delta_ex.emit(-self._exp_len)

    def handle_arrow(self):
        if self._arrow_clicked:
            self.extract_chaps()
        else:
            self.expand_chaps()
        self._arrow_clicked = not self._arrow_clicked

    def upd_volume_checkbox(self):
        chaps_cb = [i.checkBox.isChecked() for i in self.chapterWidgets if i.checkBox.isEnabled()]
        if all(chaps_cb):
            self.checkBox.setCheckState(FULL)
        elif any(chaps_cb):
            self.checkBox.setCheckState(HALF)
        else:
            self.checkBox.setCheckState(EMPTY)

    def setAllChapterCB(self, state: bool):
        for i in self.chapterWidgets:
            i: ChapterWigdet
            if not i.checkBox.isEnabled():
                continue
            i.setChecked(state)

    def handle_volume_checkbox(self, do_next=None):
        if not self.checkBox.isEnabled():
            return
        if do_next is not None:
            self.checkBox.nextCheckState()
            self.checkBox.nextCheckState()
        if self.checkBox.checkState() == FULL:
            self.setAllChapterCB(False)
            self.checkBox.setCheckState(QtCore.Qt.CheckState.Unchecked)
        else:
            self.setAllChapterCB(True)
            self.checkBox.setCheckState(QtCore.Qt.CheckState.Checked)

    def handle_save_bt(self):
        if self.checkBox.checkState() == FULL:
            return self.label.text()
        if self.checkBox.checkState() == EMPTY and not self.ext_chaps:
            return None
        return [self.label.text()] + [i.label.text() for i in self.chapterWidgets if i.checkBox.isChecked()]


class VolumeWidget_R(QWidget):
    def __init__(self, text: str, parent=None, ratings: int = 0, weight: float = 1.0):
        super().__init__(parent)

        self.setGeometry(0, 0, 500, 40)
        self.rating = ratings

        self.volume = QFrame(self)
        self.volume.setStyleSheet(
            "#Task { border: 2px solid rgb(100, 100, 100); padding: 1px; }"
        )
        self.volume.setObjectName("Task")
        self.volume.setGeometry(0, 0, 481, 41)

        self.label = QLabel(parent=self.volume)
        self.label.setGeometry(18, 0, 270, 40)
        self.label.setFont(font)
        self.label.setWordWrap(True)
        self.label.setText(text)

        self.rt = Rtw(parent=self.volume, rating_=ratings, weight=weight)
        self.rt.move(365, 10)
        self.rt.rating_changed.connect(self.handle_rating_change)

        self.save_bt_vl = ClickableLabel(parent=self.volume, text=LANG['CTASK_save'])
        self.save_bt_vl.setGeometry(333, 0, 35, 40)
        self.save_bt_vl.setHidden(True)
        self.save_bt_vl.lclicked.connect(self.handle_save_bt)

        self.reset_bt_vl = ClickableLabel(parent=self.volume, text=LANG['CTASK_reset'])
        self.reset_bt_vl.setGeometry(295, 0, 35, 40)
        self.reset_bt_vl.lclicked.connect(self.handle_reset_bt)

    def handle_rating_change(self):
        self.save_bt_vl.setHidden(False)

    def handle_save_bt(self):
        self.save_bt_vl.setHidden(True)
        self.rating = self.rt.rating

    def handle_reset_bt(self):
        self.rt.set_rating(0)


class DetailedWindow(QDialog):
    Close_as_dia = Signal()

    def __init__(self, volume_details, bankinfo: BankedBook | None,
                 chapters: bool = False, ratings: bool = False, isf: bool = False):
        """

        :param volume_details: [title, img_path, *volinfo]
        :param chapters: Bool. If the Chap-Win is rendered.
        :param ratings: Bool. If the Rating-Win is rendered.
        """
        if not volume_details:
            return
        super().__init__()

        self.setWindowTitle(LANG['CTASK_window'])
        self.setWindowIcon(cached_icon("images/icon.ico"))
        self.setFixedSize(500, 700)
        self.setModal(True)
        self.renderChapters = chapters
        self.renderRatings = ratings
        self.emission: dict | list = []

        self.title_tx = volume_details[0]
        self.img_path = volume_details[1]
        self.volumes = volume_details[2:]

        self.scroll_area = ScrollField(self, None, (0, 50, 500, 600))

        self.DTtitle = TitleWidget(self.img_path, self.title_tx, parent=self)

        self.startFBT = QPushButton(parent=self)
        self.startFBT.setGeometry(410, 660, 80, 30)

        if not chapters and not ratings:
            self.SelectAll = QCheckBox(parent=self)
            self.SelectAll.setGeometry(14, 667, 100, 16)
            self.SelectAll.setText(LANG['CTASK_select_all'])
            self.SelectAll.clicked.connect(self.setAllState)

            self.text1 = QLabel(parent=self)
            self.text1.setGeometry(105, 660, 80, 30)
            self.text1.setText(LANG['CTASK_filename'])

            self.nameIP = QtWidgets.QLineEdit(parent=self)
            self.nameIP.setGeometry(170, 662, 210, 25)

            if isf:
                self.startFBT.setText(LANG['CTASK_confirm'])
                self.startFBT.clicked.connect(self.returnOnlyTrue)
                self.generate_Iwidget()
                return

            self.startFBT.setText(LANG['CTASK_form'])
            self.startFBT.clicked.connect(self.get_novel_state)

            self.generate_widget()
            return

        self.startFBT.setText(LANG['CFG_save'])
        self.startFBT.clicked.connect(self.save_quit_bt)
        self.bankinfo = bankinfo

        if chapters:
            self.generate_Cwidget()
            # Expansion Control.
            for i in range(len(self.scroll_area.widgets)):
                self.scroll_area[i].delta_ex.connect(lambda _el, idx=i: self.handle_expansion(idx, _el))
            return

        if ratings:
            self.generate_Rwidget()
            return

    def save_quit_bt(self):
        if self.renderRatings:
            rtg = dict()
            for i in self.scroll_area:
                i.handle_save_bt()
                if i.rating != 0:
                    rtg[i.label.text()] = [i.rating, i.rt.weight]
            self.emission = rtg
        if self.renderChapters:
            self.emission = [i.handle_save_bt() for i in self.scroll_area if i.handle_save_bt() is not None]
        self.Close_as_dia.emit()

    def generate_Rwidget(self):
        rts = self.bankinfo.lux.rtg
        for i in self.volumes:
            rti, wei = rating_entry(rts.get(i, 0))
            self.scroll_area.addWidget(VolumeWidget_R(i, parent=None, ratings=rti, weight=wei))

    def generate_widget(self):
        for i in self.volumes:
            cur_wid = VolumeWidget(i, None, self.renderChapters)
            cur_wid.checkBox.clicked.connect(self.setAllButton)
            cur_wid.label.lclicked.connect(self.setAllButton)
            self.scroll_area.addWidget(cur_wid)

    @staticmethod
    def _get_prgi(vol, prg):
        if prg == 0:
            return None
        if vol[0] in prg:
            return True
        for j in prg:
            if j[0] == vol[0]:
                return j[1:]
        return None

    def generate_Cwidget(self):
        prg = self.bankinfo.lux.prg
        for i in self.volumes:
            prgi = self._get_prgi(i, prg)
            self.scroll_area.addWidget(VolumeWidget(i, None, self.renderChapters, ext_chaps=prgi))

    def generate_Iwidget(self):
        for i in self.volumes:
            cur_wid = VolumeWidget(i, None, False)
            cur_wid.checkBox.clicked.disconnect(cur_wid.update_state)
            cur_wid.label.clicked.disconnect(cur_wid.update_state)
            cur_wid.checkBox.clicked.connect(self.setExclusiveButton)
            cur_wid.label.lclicked.connect(self.setExclusiveButton)
            cur_wid.checkBox.clicked.connect(cur_wid.update_state)
            cur_wid.label.clicked.connect(cur_wid.update_state)

            self.scroll_area.addWidget(cur_wid)

    def get_novel_state(self):
        return [i.isChecked for i in self.scroll_area]

    def setAllState(self, state: bool):
        for i in self.scroll_area:
            i.isChecked = not state
            i.update_state()

    def get_goal_filename(self):
        filename = self.nameIP.text()
        if not filename:
            print('Using Default Name!')
            return '112'
        return filename

    def handle_expansion(self, idx, _exp_len):
        for i in self.scroll_area[idx + 1:]:
            x, y = i.x(), i.y()
            i.move(x, y + _exp_len)
        self.scroll_area.expandMainWidget((0, _exp_len))

    def setAllButton(self):
        states = self.get_novel_state()
        if all(states):
            self.SelectAll.setChecked(True)
        else:
            self.SelectAll.setChecked(False)

    def setExclusiveButton(self):
        for i in self.scroll_area:
            if i.isChecked:
                i.update_state()

    def returnOnlyTrue(self) -> int:
        self.int_emission = [i for i in range(len(self.scroll_area.widgets)) if self.scroll_area[i].isChecked][0]
        return self.int_emission


# ================================================================================================
# from ui/ui_bookwidget.py
# ================================================================================================

DF_11 = DefaultFont(11)
DF_12 = DefaultFont(12)
DF_10_B = DefaultFont(10, True)
DF_11_B = DefaultFont(11, True)
BANK_PATH = CONFIG['BANK_PATH']
LANGUAGE = CONFIG['LANGUAGE']
LANG = tsl(LANGUAGE)


# noinspection PyAttributeOutsideInit
class BookWidget(QWidget):
    def __init__(self, bankinfo: BankedBook, parent=None):
        """
        :param parent: Parent.
        :param bankinfo: bookinfo
        """
        super().__init__(parent)
        self.bankinfo = bankinfo

        self.setFixedSize(347, 170)
        self.lux_info: BookLuxury = bankinfo.lux

        if ext(f'{bankinfo.directory}/{bankinfo.name}/{bankinfo.numname}.hmz'):
            self.hmzpath = f'{bankinfo.directory}/{bankinfo.name}/{bankinfo.numname}.hmz'
            self.hmzinfo = read_hmz_par(self.hmzpath)
        else:
            print('Hmz File not found!')
            self.hmzinfo = None

        self.set_to_exported = False
        self.is_initialized = False
        self.setMouseTracking(True)
        self.search_str = f'{bankinfo[0]}{slug(f'{bankinfo[1]}{bankinfo[2]}', separator='')}{bankinfo[1]}{bankinfo[2]}'

        self.updatebt = ClickableLabel(parent=self, text=LANG['BW_update'])
        self.detailmd = ClickableLabel(parent=self, text=LANG['BW_texter'])

    def __repr__(self):
        return self.bankinfo.__repr__() + '_BOOKWIDGET'

    def upd_bank(self, lck: bool = False):
        add_to_bank(self.bankinfo, force_cover=True)
        if not lck:
            self.favrt.setFaved(self.lux_info.fav)
            self.rating.set_rating(round(average_rating(self.lux_info.rtg), 2))
            self.progs.setValue(self.get_percentage_prg())

    def handle_fav_clicked(self):
        self.lux_info.fav = self.favrt.get_fav()
        self.upd_bank()

    def handle_open_ratings(self):
        if self.hmzinfo is None:
            print("No hmzinfo, ratings invalid!")
            return

        volinfo = [self.hmzinfo.name, f'images/thumbnails/{self.bankinfo.numname}.jpg'] + [i[0] for i in self.hmzinfo.allname]
        self.rating_ctask = DetailedWindow(volinfo, ratings=True, bankinfo=self.bankinfo)
        self.rating_ctask.setWindowTitle(LANG['RT_window'])
        self.rating_ctask.Close_as_dia.connect(self.handle_close_ratings)
        self.rating_ctask.show()

    def handle_open_progress(self):
        if self.hmzinfo is None:
            print("No hmzinfo, reading progress invalid!")
            return

        volinfo = [self.hmzinfo.name, f'images/thumbnails/{self.bankinfo.numname}.jpg'] + self.hmzinfo.allname
        self.prg_ctask = DetailedWindow(volinfo, chapters=True, bankinfo=self.bankinfo)
        self.prg_ctask.setWindowTitle(LANG['PG_window'])
        self.prg_ctask.Close_as_dia.connect(self.handle_close_prg)
        self.prg_ctask.show()

    def handle_close_ratings(self):
        self.lux_info.rtg = self.rating_ctask.emission
        self.upd_bank()
        self.rating_ctask.close()

    def handle_close_prg(self):
        self.lux_info.prg = self.prg_ctask.emission
        self.upd_bank()
        self.prg_ctask.close()

    def get_percentage_prg(self) -> int:
        if self.hmzinfo is None:
            print("No hmzinfo, progress bar invalid!")
            return 0
        allname = self.hmzinfo.allname
        all_c = sum([len(i) for i in allname]) - len(allname)
        chapter_counts = {}
        for i in allname:
            chapter_counts.setdefault(i[0], len(i) - 1)
        cur_c = 0
        for i in self.lux_info.prg:
            if isinstance(i, list):
                if allname and i[0] in chapter_counts:
                    cur_c += len(i) - 1
                continue
            try:
                count = chapter_counts.get(i)
            except TypeError:  # unhashable progress entry can not match a volume
                count = None
            if count is not None:
                cur_c += count
        return int(round((cur_c/all_c * 100), 0))

    def SpecUI(self):
        self.bookname.setText(self.bankinfo.name)
        self.search_str = (f'{self.bankinfo[0]}{slug(f'{self.bankinfo[1]}{self.bankinfo[2]}', separator='')}'
                           f'{self.bankinfo[1]}{self.bankinfo[2]}')

        self.thumb = f'images/thumbnails/{self.bankinfo.numname}.jpg'
        if not ext(self.thumb):
            self.thumb = None
        if self.thumb is not None:
            self.thumbr.setPixmap(QPixmap(self.thumb).scaled(113, 170))
        else:
            self.thumbr.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.thumbr.setText('?')

        self.progs.setValue(0 if not self.lux_info.prg else self.get_percentage_prg())

        self.update_info.setText(f'{LANG['BW_lck']} : ' + (LANG['BW_never'] if not self.lux_info.lck else
                                                           getTimeStringFromStamp(self.lux_info.lck)))
        self.hover_widget.setText(f'{self.rating.r_rating:.2f}')

    def setupUI(self):
        if len(self.bankinfo.name) > 32:
            delta_y = 48
        elif len(self.bankinfo.name) <= 13:
            delta_y = 20
        else:
            delta_y = 35

        self.bookname = ClickableLabel(parent=self)
        self.bookname.setHidden(False)
        self.bookname.setGeometry(118, 8, 225, delta_y)
        self.bookname.setAlignment(Qt.AlignmentFlag.AlignTop)
        if len(self.bankinfo.name) > 20:
            self.bookname.setFont(DF_10_B)
        else:
            self.bookname.setFont(DF_11_B)
        self.bookname.setWordWrap(True)

        self.thumbr = ClickableLabel(parent=self, pic=(219, 112, 147, 154))
        self.thumbr.setHidden(False)
        self.thumbr.setGeometry(0, 0, 113, 170)

        self.updatebt.setGeometry(195, 117, 50, 17)
        self.updatebt.setFont(DF_11)

        self.detailmd.setGeometry(130, 117, 47, 17)
        self.detailmd.setFont(DF_11)

        rrtg = self.lux_info.rtg
        self.rating = Rtw(parent=self, click=False, rating_=0 if not rrtg else average_rating(rrtg))
        self.rating.setHidden(False)
        self.rating.move(200, 60)

        self.favrt = Fvw(parent=self, fav=self.lux_info.fav)
        self.favrt.setHidden(False)
        self.favrt.move(312, 61)

        self.open_prg = ClickableLabel(text=LANG['BW_progress'], parent=self)
        self.open_prg.setHidden(False)
        self.open_prg.setFont(DF_12)
        self.open_prg.setGeometry(120, 88, 80, 18)
        self.open_prg.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.open_rts = ClickableLabel(text=LANG['BW_rating'], parent=self)
        self.open_rts.setHidden(False)
        self.open_rts.setFont(DF_12)
        self.open_rts.setGeometry(120, 61, 80, 18)
        self.open_rts.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.progs = QProgressBar(parent=self)
        self.progs.setHidden(False)
        self.progs.setTextVisible(False)
        self.progs.setRange(0, 100)
        self.progs.setGeometry(200, 89, 133, 18)

        self.update_info = QLabel(parent=self)
        self.update_info.setHidden(False)

        self.update_info.setFont(DF_11)
        self.update_info.setGeometry(120, 142, 205, 18)
        self.update_info.setStyleSheet("""
        QLabel {
            color: grey;
        }
        """)

        self.update_result = QLabel(parent=self)
        self.update_result.setHidden(False)
        self.update_result.setGeometry(252, 117, 100, 17)
        self.update_result.setFont(DF_11)

        self.show_update_window = ClickableLabel(parent=self)
        self.show_update_window.setGeometry(125, 142, 90, 18)
        self.show_update_window.setFont(DF_11)
        self.show_update_window.setText(LANG['BW_detailupd'])
        self.show_update_window.setHidden(True)

        self.simple_update = ClickableLabel(parent=self)
        self.simple_update.setGeometry(235, 142, 90, 18)
        self.simple_update.setFont(DF_11)
        self.simple_update.setText(LANG['BW_simpleupd'])
        self.simple_update.setHidden(True)

        self.export_layer = ClickableLabel(parent=self, pic=(249, 255, 86, 255))
        self.export_layer.setGeometry(0, 0, 113, 170)
        self.export_layer.setHidden(True)

        self.hover_widget = QLabel(self)
        self.hover_widget.setStyleSheet("QLabel { background-color: rgb(219, 234, 255); }")
        self.hover_widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hover_widget.setFont(QFont('Times New Roman', 12))
        self.hover_widget.setHidden(True)
        self.rating.setHoverWidget(self.hover_widget)

    def setConnection(self):
        if ext(pth := f'{BANK_PATH}/{confirm_name(self.bankinfo.name)}'):
            self.bookname.lclicked.connect(lambda: startfile(f'{getcwd()}/{pth}' if ':' not in pth else pth))
        if self.thumb is not None:
            self.thumbr.lclicked.connect(lambda: startfile(f'{getcwd()}/{self.thumb}'))
        self.open_rts.lclicked.connect(self.handle_open_ratings)
        self.open_prg.lclicked.connect(self.handle_open_progress)
        self.favrt.clicked.connect(self.handle_fav_clicked)
        self.export_layer.lclicked.connect(self.handleExportLayer)

    def Initialize(self):
        if self.is_initialized:
            return
        self.setupUI()
        self.SpecUI()
        self.setConnection()

        self.is_initialized = True

    def getAddress(self):
        if ext(addr := f'{self.bankinfo.directory}/{self.bankinfo.name}'):
            return addr
        print('Address not found, please check manually after re-downloading hmzfile.')
        return ''

    def getNum_name(self):
        return self.bankinfo.numname, confirm_name(self.bankinfo.name)

    def setLastCheck(self):
        current_time = datetime.now()
        self.update_info.setText(f'{LANG['BW_lck']} : {current_time.strftime("%Y/%m/%d %H:%M:%S")}')
        self.lux_info.lck = int(current_time.timestamp())
        self.upd_bank(lck=True)

    def handleExportLayer(self):
        self.set_to_exported = not self.set_to_exported
        if self.set_to_exported:
            self.export_layer.setPixmap(cached_pixmap('images/selected.png', (45, 45)))
        else:
            self.export_layer.setPixmap(QPixmap())

    def setExport(self, is_export_mode: bool):
        if not self.is_initialized:
            return
        self.export_layer.setHidden(not is_export_mode)

    def checkPRG(self, prg) -> int | HmzedBook:
        if self.hmzinfo is None:
            print('No hmzinfo, progress undetectable.')
            return 0
        c = 0
        for i in prg:
            for j in self.hmzinfo.allname:
                if set(i).issubset(set(j)):
                    c += 1
                    break
            else:
                break
        if c == len(prg):
            self.lux_info.prg = prg
            self.upd_bank()
            return 1
        return self.hmzinfo

    def checkRTG(self, rtg: dict) -> int | HmzedBook:
        if self.hmzinfo is None:
            print('No hmzinfo, ratings undetectable.')
            return 0
        allvols = [i[0] for i in self.hmzinfo.allname]
        for i in rtg.keys():
            if i not in allvols:
                return self.hmzinfo
        else:
            self.lux_info.rtg = rtg
            self.upd_bank()
            return 1

    def update_hmzinfo(self, info: HmzedBook):
        self.hmzinfo = info
        if not self.is_initialized:
            return
        self.SpecUI()


# ================================================================================================
# from ui/ui_config.py
# ================================================================================================

BYPASS_RENDER_CONFIG = {'FTP_HOST', 'FTP_PORT', 'FTP_USERNAME', 'VERSION', 'BANK_UPDATE', 'HMZ_UPDATE',
                        'FTP_PASSWORD', 'MAX_VOLUME_THREAD_WORKER'}

df15 = DefaultFont(15, underline=True)
df13 = DefaultFont(13)
df12 = DefaultFont(12)
df16 = DefaultFont(16)
df14 = DefaultFont(14)

LANG = tsl(CONFIG['LANGUAGE'])


class Ui_Config(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(1000, 550)
        self.setWindowTitle(LANG['CFG_window'])
        self.setWindowIcon(cached_icon('images/icon.ico'))

        self.scrollfield = ScrollField(self)
        self.scrollfield.setGeometry(0, 0, 1000, 500)

        self.save_button = ClickableLabel(parent=self)
        self.save_button.setText(LANG['CFG_save'])
        self.save_button.setFont(df15)
        self.save_button.lclicked.connect(lambda: self.handleSaveAll(q=True))

        self.apply_button = ClickableLabel(parent=self)
        self.apply_button.setText(LANG['CFG_apply'])
        self.apply_button.setFont(df15)
        self.apply_button.lclicked.connect(lambda: self.handleSaveAll(q=False))

        self.Cancel_button = ClickableLabel(parent=self)
        self.Cancel_button.setText(LANG['CFG_cancel'])
        self.Cancel_button.setFont(df15)
        self.Cancel_button.lclicked.connect(self.accept)

        self.lot = BLayOut(self)
        self.lot.setLayout(QHBoxLayout())
        self.lot.addWidget(self.save_button, self.Cancel_button, self.apply_button)
        self.lot.setGeometry(780, 500, 200, 48)
        self.lot.setSpacing(15)

        self.reset_button = ClickableLabel(parent=self)
        self.reset_button.setText(LANG['CFG_reset'])
        self.reset_button.setFont(df15)
        self.reset_button.move(22, 514)
        self.reset_button.lclicked.connect(lambda: self.handleResetAll(q=False))

        entry_number = len(CONFIG) - len(BYPASS_RENDER_CONFIG)
        self.entry_content_grid = WidgetGrid(self)
        self.entry_content_grid.move(0, 0)
        self.entry_content_grid.setGridSize((1, entry_number))
        self.entry_content_grid.setChildSize((980, 65))
        self.entry_content_grid.resize(980, 65 * entry_number - 25 * (list(CONFIG.values()).count(CONFIG['General'])))

        for i, j in zip(CONFIG.keys(), CONFIG.values()):
            if i in BYPASS_RENDER_CONFIG:
                continue
            _type = ''
            if isinstance(j, bool):
                _type = 'bool'
            elif isinstance(j, int):
                _type = 'int'
            elif isinstance(j, float):
                _type = 'float'
            elif isinstance(j, str):
                _type = 'str'
                if 'PATH' in i:
                    _type = 'directory'
            elif isinstance(j, list):
                _type = 'intpair'
            elif isinstance(j, ConfigInterval):
                interv = QLabel(i, parent=self.entry_content_grid)
                interv.setFont(df14)
                interv.setAlignment(Qt.AlignmentFlag.AlignCenter)
                interv.setFixedSize(980, 40)
                self.entry_content_grid.addWidget(interv, spec_size=40)
                continue
            # noinspection PyTypeChecker
            self.entry_content_grid.addWidget(ConfigEntry(_type=_type, entry_name=i, entry_content=j,
                                                          parent=self.entry_content_grid))
        self.scrollfield.setWidget(self.entry_content_grid)

    def handleSaveAll(self, q: bool = False):
        new_config = CONFIG
        for i in self.entry_content_grid:
            if isinstance(i, QLabel):
                continue
            i.handleSave()
            new_config[i.entry_name] = i.entry_content
        mgs(new_config)
        if q:
            self.accept()

    def handleResetAll(self, q: bool = False):
        for i in self.entry_content_grid:
            i.entry_content = DEFAULT_SETTING[i.entry_name]
            i.e_content.setText(str(DEFAULT_SETTING[i.entry_name]))
            i.handleSave()
        ggs(reset=True)
        if q:
            self.accept()


class ConfigEntry(QWidget):
    save_data = Signal(tuple)

    @overload
    def __init__(self,
                 _type: Literal['intpair'],
                 entry_name: str,
                 entry_content: tuple,
                 parent=None): ...

    @overload
    def __init__(self,
                 _type: Literal['bool', 'str', 'directory', 'float', 'int'],
                 entry_name: str,
                 entry_content: bool | str | float,
                 parent=None): ...

    def __init__(self,
                 _type,
                 entry_name: str,
                 entry_content,
                 parent=None):
        super().__init__(parent)

        self.border = QFrame(self)
        self.border.setGeometry(0, 0, 400, 65)
        self.border.setStyleSheet("border: 1px solid rgba(0, 0, 0, 120)")

        self.border_2 = QFrame(self)
        self.border_2.setStyleSheet("border: 1px solid rgba(0, 0, 0, 120)")
        self.border_2.setGeometry(400, 0, 580, 65)

        self.label = QLabel(self)
        self.label.setText(CONFIG_NOTATION.get(entry_name))
        self.label.setFont(df12)
        self.label.setGeometry(405, 5, 575, 55)
        self.label.setWordWrap(True)

        self.type = _type
        self.entry_name = entry_name
        self.entry_content = entry_content
        self.init_content = entry_content

        self.setFixedSize(980, 65)
        self.setWindowTitle(LANG['CFG_window'])

        self.e_label = QLabel(parent=self, text=entry_name + ':')
        self.e_label.setFont(df13)
        self.e_label.setGeometry(8, 0, 372, 30)

        self.save_button = ClickableLabel(parent=self, text=LANG['CFG_save'])
        self.save_button.setFont(df12)
        self.save_button.setGeometry(362, 4, 35, 22)
        self.save_button.setHidden(True)
        self.save_button.lclicked.connect(self.handleSave)

        self.reset_button = ClickableLabel(parent=self, text=LANG['CFG_reset'])
        self.reset_button.setFont(df12)
        self.reset_button.setGeometry(320, 4, 37, 22)
        self.reset_button.setHidden(True)
        self.reset_button.lclicked.connect(lambda: self.handleReset(_type=='bool', _type=='intpair'))

        if _type == 'bool':
            self.e_content = ClickableLabel(parent=self)
            self.e_content.setGeometry(15, 30, 50, 30)
            if self.entry_content:
                self.e_content.setText('True')
            if not self.entry_content:
                self.e_content.setText('False')
            self.e_content.lclicked.connect(self.handleBoolSwitch)
            self.e_content.setFont(df14)

        if _type == 'directory':
            self.e_content = QLineEdit(parent=self)
            self.e_content.setText(entry_content)
            self.e_content.textChanged.connect(self.handleStringChange)
            self.e_content.setGeometry(8, 32, 365, 30)
            self.e_content.setFont(df14)

            self.getdir = QPushButton(parent=self)
            self.getdir.setText('...')
            self.getdir.setGeometry(374, 35, 25, 24)
            self.getdir.clicked.connect(self.askDirectory)

        if _type == 'float':
            self.e_content = QLineEdit(parent=self)
            self.e_content.setText(str(entry_content))
            self.e_content.setGeometry(8, 32, 200, 30)
            self.e_content.setValidator(QDoubleValidator(decimals=3))
            self.e_content.textChanged.connect(self.handleFloatChange)
            self.e_content.setFont(df16)

        if _type == 'str':
            self.e_content = QLineEdit(parent=self)
            self.e_content.setText(entry_content)
            self.e_content.textChanged.connect(self.handleStringChange)
            self.e_content.setGeometry(8, 30, 350, 30)
            self.e_content.setFont(df14)

        if _type == 'int':
            entry_content = max(-65536, min(65536, int(entry_content)))
            self.entry_content = entry_content
            self.init_content = entry_content

            self.e_content = QLineEdit(parent=self)
            self.e_content.setText(str(entry_content))
            self.e_content.setGeometry(8, 32, 100, 30)
            self.e_content.setValidator(QIntValidator())
            self.e_content.textChanged.connect(self.handleIntChange)
            self.e_content.setFont(df16)

        if _type == 'intpair':
            entry_content = tuple([max(-65536, min(65536, int(p))) for p in entry_content])
            self.entry_content = entry_content
            self.init_content = entry_content

            self.e_content = LineEditPair(parent=self)
            self.e_content.setText(entry_content)
            self.e_content.setFont(df16)
            self.e_content.setSeparationText('x')
            self.e_content.setGeometry(8, 32, 200, 30)
            self.e_content.setValidator(QIntValidator())
            self.e_content.textChanged.connect(self.handleIntpairChange)

    def handleIntpairChange(self):
        self.entry_content = tuple([max(-65536, min(65536, int(p))) for p in self.e_content.text()])
        self.testifyChange()

    def handleBoolSwitch(self):
        self.entry_content = not self.entry_content
        if self.entry_content:
            self.e_content.setText('True')
        else:
            self.e_content.setText('False')
        self.testifyChange()

    def handleStringChange(self):
        self.entry_content = self.e_content.text()
        self.testifyChange()

    def handleFloatChange(self):
        self.entry_content = float(self.e_content.text())
        self.testifyChange(isfloat=False)

    def handleIntChange(self):
        if self.e_content.text() == '-' or self.e_content.text() == '':
            self.entry_content = 0
        else:
            self.entry_content = max(-65536, min(65536, int(self.e_content.text())))
        self.testifyChange()

    def testifyChange(self, isfloat: bool = False):
        if isfloat:
            if isclose(self.entry_content, self.init_content):
                self.save_button.setHidden(True)
                self.reset_button.setHidden(True)
                return
        if self.entry_content == self.init_content:
            self.save_button.setHidden(True)
            self.reset_button.setHidden(True)
            return
        self.save_button.setHidden(False)
        self.reset_button.setHidden(False)

    def askDirectory(self):
        directory = QFileDialog.getExistingDirectory(
            self,
            LANG['SELECT_DIRECTORY'],
        )
        if directory:
            self.entry_content = directory
            self.e_content.setText(directory)

    def handleReset(self, isBool: bool = False, isIntpair: bool = False):
        self.entry_content = self.init_content
        self.e_content.setText(str(self.entry_content) if not isIntpair else self.entry_content)
        if isBool:
            self.testifyChange()

    def handleSave(self):
        if self.type == 'directory' and not ext(self.entry_content):
            print('Directory invalid. Please enter a valid directory.')
            return
        if self.type == 'float' and not isinstance(self.entry_content, float):
            print('Float invalid. Please enter a valid float.')
            return
        if self.type == 'int' and not isinstance(self.entry_content, int):
            print('Int invalid. Please enter a valid int.')
            return
        self.save_data.emit((self.entry_name, self.entry_content))
        self.init_content = self.entry_content
        self.testifyChange()


# ================================================================================================
# from ui/ui_missions.py
# ================================================================================================

INDEX = 0


class TaskWidget(QWidget):
    def __init__(self, bankinfo: list, task_type: str, uid: int, parent=None):
        super().__init__(parent)
        self.setFixedSize(600, 150)
        self.numname, self.name = bankinfo[:2]

        self.thumb = QLabel(self)
        self.uid = uid
        self.thumb.setPixmap(QPixmap(f'images/thumbnails/{self.numname}.jpg').scaled(100, 150))

        self.task_type = task_type
        type_text = ''

        if self.task_type == 'TEXTER':
            type_text = LANG['TASK_type_TEXTER']
        elif self.task_type == 'DNLDER':
            type_text = LANG['TASK_type_DOWNLOADER']
        elif self.task_type == 'EPUBER':
            type_text = LANG['TASK_type_EPUB']
        type_text += ':'

        self.type_label = QLabel(self)
        self.type_label.setGeometry(108, 74, 115, 34)
        self.type_label.setText(type_text)
        self.type_label.setFont(DefaultFont(size=11))
        # self.type_label.setStyleSheet("QLabel { border: 3px solid rgba(255, 255, 180, 255);}")

        self.name_label = QLabel(self)
        self.name_label.setGeometry(110, 0, 480, 50)
        self.name_label.setWordWrap(True)
        self.name_label.setText(self.name)
        self.name_label.setFont(DefaultFont(size=12, bold=True))

        self.progress_bar = QProgressBar(self)
        self.progress_bar.setGeometry(220, 98, 370, 22)
        self.progress_bar.setRange(0, 100)
        # self.progress_bar.setValue(50)
        self.progress_bar.setTextVisible(False)
        # self.progress_bar.setStyleSheet("QProgressBar { border: 3px solid rgba(255, 255, 180, 255);}")

        self.state_label = QLabel(self)
        self.state_label.setGeometry(220, 65, 370, 30)
        self.state_label.setFont(DefaultFont(size=13))
        self.state_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # self.state_label.setText('12452345235463456')
        # self.state_label.setStyleSheet("QLabel { border: 3px solid rgba(255, 255, 180, 255);}")

    def setTextState(self, text: str):
        self.state_label.setText(text)

    def setProgressValue(self, value: int):
        self.progress_bar.setValue(value)

    def setCurrentState(self, state: tuple[str, int]):
        self.progress_bar.setValue(state[1])
        self.state_label.setText(state[0])


class TestWidget(QLabel):
    def __init__(self, num=0):
        super().__init__(text=str(num))

        self.setGeometry(0, 0, 600, 150)

        self.setFont(DefaultFont(size=16))
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet('QLabel { border: 1px solid black; }')


class MissionWindow(QDialog):
    def __init__(self):
        super().__init__()
        self.setFixedSize(620, 800)
        self.setWindowTitle(LANG['MIS_Window'])
        self.setWindowIcon(cached_icon('images/icon.ico'))

        self.tasklist = []

        self.scroll = ScrollField(parent=self, widgets=[], Geometry=(0, 0, 620, 800))
        self.scroll.widget_size[0] = 600

    def form_task_widget(self, task_list: list[list]):
        for i in task_list:
            self.addTask(i)

    def clearWidgets(self):
        for i in self.scroll.widgets:
            i.setParent(None)

    def refresh_list(self):
        ind = []
        for y, i in self.scroll.widgets:
            if i.progress_bar.value() == 100:
                ind.append(i.uid)
                self.scroll.removeWidget(y)

        for i in self.tasklist:
            if i[-1] in ind:
                self.tasklist.remove(i)

    def addTask(self, task: list):
        global INDEX
        self.tasklist.append(list(task) + [INDEX])
        self.scroll.addWidget(TaskWidget(bankinfo=task[:2], task_type=task[-1], uid=INDEX))
        INDEX += 1


# ================================================================================================
# from ui/ui_tdl.py
# ================================================================================================

def getTodolist(file_path):
    if not ext(file_path):
        print('Not a valid file.')
    with open(file_path, 'r') as f:
        todolist = [i.strip() for i in f.readlines()]
    return todolist


# noinspection PyAttributeOutsideInit
class EditableTableWindow(QMainWindow):
    dataConfirmed = Signal(list)

    def __init__(self):
        super().__init__()
        self.init_ui()
        self.init_table()

    def init_ui(self):
        self.setWindowTitle(LANG['TODOLIST_window'])
        self.setWindowIcon(cached_icon('images/icon.ico'))
        self.setFixedSize(500, 700)

        self.validator = QIntValidator(1, 9999)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        hlayout = QHBoxLayout()

        self.table = QTableWidget()
        self.table.setColumnCount(2)
        self.table.setHorizontalHeaderLabels([LANG['TODOLIST_index'], LANG['TODOLIST_numname']])

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)

        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setStyleSheet("""
               QTableWidget {
                   background-color: #f8f9fa;
                   alternate-background-color: #e9ecef;
                   gridline-color: #dee2e6;
                   selection-background-color: #e8fcff;
                   selection-color: #000000;
                   font-size: 12px;
               }

               QTableWidget::horizontalHeader {
                   background-color: #495057;
                   color: white;
                   font-weight: bold;
               }
               QTableWidget::horizontalHeader::section {
                   background-color: #495057;
                   padding: 8px;
                   border: none;
                   border-right: 1px solid #6c757d;
                   font-size: 13px;
               }
               QTableWidget::horizontalHeader::section:last {
                   border-right: none;
               }

               QTableWidget::verticalHeader {
                   background-color: #f1f3f5;
               }

               QTableWidget::item:hover {
                   background-color: #d3d9df;
                   border: 1px solid #828D8F;
               }

               QTableWidget::item:selected {
                   background-color: #e8fcff;
                   color: white;
                   border: none;
               }

               QTableWidget::item:editable {
                   background-color: white;
               }

               QTableWidget::item:focus {
                   border: 2px solid #228be6;
                   outline: none;
               }
           """)

        self.confirm_button = QPushButton(LANG['CTASK_confirm'])
        self.confirm_button.setFixedSize(80, 30)
        self.confirm_button.clicked.connect(self.on_confirm_clicked)

        self.cancel_button = QPushButton(LANG['CFG_cancel'])
        self.cancel_button.setFixedSize(80, 30)
        self.cancel_button.clicked.connect(self.close)

        self._import = QPushButton(LANG['TODOLIST_import'])
        self._import.setFixedSize(80, 30)
        self._import.clicked.connect(self.select_todolist)

        hlayout.addWidget(self._import)
        hlayout.addStretch()
        hlayout.addWidget(self.cancel_button)
        hlayout.addWidget(self.confirm_button)
        layout.addWidget(self.table)
        layout.addLayout(hlayout)

    def init_table(self):
        self.add_new_row(row_number=1)
        self.table.itemChanged.connect(self.on_item_changed)

    def add_new_row(self, row_number: int):
        row_position = self.table.rowCount()
        self.table.insertRow(row_position)

        index_item = QTableWidgetItem(str(row_number))
        index_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        index_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table.setItem(row_position, 0, index_item)

        data_item = QTableWidgetItem("")
        data_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table.setItem(row_position, 1, data_item)

    def setModifiable(self, state: bool) -> None:
        for row in range(self.table.rowCount()):
            if state:
                self.table.item(row, 1).setFlags(Qt.ItemFlag.ItemIsEditable)
                continue
            self.table.item(row, 0).setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.table.item(row, 1).setFlags(Qt.ItemFlag.ItemIsEnabled)

    def on_item_changed(self, item: QTableWidgetItem):
        if item.column() != 1:
            return
        if item.row() != self.table.rowCount() - 1:
            self.table.setCurrentCell(self.table.rowCount(), 0)
            return

        data = item.text().strip()
        if not data:
            self.table.setCurrentCell(self.table.rowCount()+1, 0)
            return

        self.table.itemChanged.disconnect(self.on_item_changed)

        if self.validator.validate(data, 0)[0] != self.validator.State.Acceptable:
            item.setText("")
            self.table.setCurrentCell(self.table.rowCount(), 0)
            self.table.itemChanged.connect(self.on_item_changed)
            return

        next_row_number = self.table.rowCount() + 1
        self.add_new_row(next_row_number)
        self.table.setCurrentCell(next_row_number-1, 1)

        self.table.itemChanged.connect(self.on_item_changed)

    def get_table_data(self) -> list[str]:
        return [self.table.item(row, 1).text().strip() for row in range(self.table.rowCount()-1)]

    def on_confirm_clicked(self):
        data = self.get_table_data()
        self.dataConfirmed.emit(data)
        self.close()

    def select_todolist(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            LANG['SELECT_FILE'],
            "../",
            LANG['TODOLIST_filter']
        )

        if not file_path:
            print('Not a valid file.')
            return
        todolist = getTodolist(file_path)
        table_data = self.get_table_data()
        todolist = set(todolist) - set(table_data)
        for i in todolist:
            self.table.item(self.table.rowCount()-1, 1).setText(i)


# ================================================================================================
# from ui/ui_update.py
# ================================================================================================

UPD_FONT_1 = DefaultFont(11)
UPD_FONT_1.setFamily("宋体")
UPD_FONT_2 = DefaultFont(11)
UPD_FONT_3 = DefaultFont(13)


class UpdateTitleWidget(QWidget):
    def __init__(self, num_name, width: int = 1000, parent=None):
        super().__init__(parent)
        self.setFixedSize(width, 80)
        self.numname, self.name = num_name

        path = f'images/thumbnails/{self.numname}.jpg'

        self.thumbnail = QLabel(parent=self)
        self.thumbnail.setGeometry(0, 0, 60, 80)
        self.thumbnail.setPixmap(QPixmap(path).scaled(60, 80))

        self.bookname = QLabel(parent=self)
        self.bookname.setGeometry(65, 0, width - 60, 80)
        self.bookname.setFont(UPD_FONT_1)
        self.bookname.setText(self.name)

        self.brd = QFrame(parent=self)
        self.brd.setFixedSize(width, 80)
        self.brd.move(0, 0)
        self.brd.setStyleSheet("border: 2px solid rgb(100, 100, 100); padding: 1px;")


class UpdateVolumeWidget(QWidget):
    def __init__(self, name, parent=None):
        super().__init__(parent)

        self.isChecked = False
        self.setGeometry(0, 0, 498, 40)

        self.volume = QFrame(self)
        self.volume.setStyleSheet(
            "#Task { border: 2px solid rgb(100, 100, 100); padding: 1px; }"
        )
        self.volume.setObjectName("Task")
        self.volume.setGeometry(0, 0, 481, 41)

        self.line = QFrame(parent=self.volume)
        self.line.setGeometry(40, 0, 3, 41)
        self.line.setFrameShape(QFrame.Shape.VLine)
        self.line.setFrameShadow(QFrame.Shadow.Sunken)
        self.line.setObjectName("line")

        self.label = ClickableLabel(parent=self.volume)
        self.label.setGeometry(58, 0, 390, 40)
        self.label.setText(name)
        self.label.setFont(UPD_FONT_1)
        self.label.setWordWrap(True)
        self.label.setObjectName("label")

        self.checkBox = QCheckBox(parent=self.volume)
        self.checkBox.setText("")
        self.checkBox.setChecked(False)
        self.checkBox.setObjectName("checkBox")
        self.checkBox.move(13, 14)

        self.checkBox.clicked.connect(self.switchCheckState)
        self.label.lclicked.connect(self.switchCheckState)

    def switchCheckState(self):
        self.setCheckState(not self.isChecked)

    def setCheckState(self, isChecked):
        self.isChecked = isChecked
        self.checkBox.setChecked(isChecked)


class MenuWidget(QWidget):
    def __init__(self, parent=None, vols: list = None, main=False):
        super().__init__(parent)
        if vols is None:
            vols = []
        self.vols = vols
        self.setFixedSize(500, 540)
        self.main = main

        self.widgets = [UpdateVolumeWidget(i, parent=self) for i in vols]
        self.scroll_field = ScrollField(parent=self, widgets=self.widgets, Geometry=(0, 0, 500, 500))

        self.select_all = QCheckBox(parent=self)
        self.select_all.setChecked(False)
        self.select_all.setGeometry(11, 513, 16, 16)

        self.select_all_text = ClickableLabel(parent=self)
        self.select_all_text.setText(LANG['CTASK_select_all'])
        self.select_all_text.setFont(UPD_FONT_2)
        self.select_all_text.setGeometry(31, 513, 100, 16)

        self.download_button = QPushButton(parent=self)
        self.download_button.setText(LANG['DL_deatiled_download'])
        self.download_button.setFont(UPD_FONT_3)
        self.download_button.setGeometry(385, 504, 105, 34)

        if not self.main:
            self.download_button.setHidden(True)

        self.select_all.clicked.connect(self.selectAll)
        self.select_all_text.clicked.connect(self.selectAll)
        for i in self.widgets:
            i.checkBox.clicked.connect(self.checkSelectAll)
            i.label.lclicked.connect(self.checkSelectAll)

    def selectAll(self):
        opposite = not self.select_all.isChecked()
        self.select_all.setChecked(opposite)
        for i in self.widgets:
            i.setCheckState(opposite)

    def checkSelectAll(self):
        if not all((i.isChecked for i in self.widgets)):
            self.select_all.setChecked(False)
            return
        self.select_all.setChecked(True)

    def setMain(self):
        self.main = True
        self.download_button.setHidden(False)

    def __getitem__(self, item):
        return self.vols[item]


class UpdateWindow(QDialog):
    def __init__(self, num_name, parent=None, additions: list = None, modifications: list = None):
        super().__init__(parent)
        self.setWindowTitle(LANG['UPD_window'])
        self.setWindowIcon(cached_icon("images/icon.ico"))
        width = 1000
        mode = 'all'

        self.additions = additions
        self.modifications = modifications
        if not additions:
            self.additions = []
            width -= 500
            mode = 'modifications'
        if not modifications:
            self.modifications = []
            width -= 500
            mode = 'additions'
        self.setFixedSize(width, 640)

        self.titleWidget = UpdateTitleWidget(num_name, parent=self, width=width)
        self.titleWidget.move(0, 0)

        self.i_a = None
        self.i_m = None
        self.menu_1 = []
        self.menu_2 = []

        if mode != 'modifications':
            self.menu_1 = MenuWidget(parent=self, main=False, vols=self.additions)
            self.i_a = QLabel(parent=self, text=LANG['UPD_additions'])
            self.i_a.setFixedSize(80, 20)
            self.i_a.setFont(UPD_FONT_2)

        if mode != 'additions':
            self.menu_2 = MenuWidget(parent=self, main=False, vols=self.modifications)
            self.i_m = QLabel(parent=self, text=LANG['UPD_modifications'])
            self.i_m.setFixedSize(82, 20)
            self.i_m.setFont(UPD_FONT_2)

        if mode == 'all':
            self.i_a.move(220, 81)
            self.i_m.move(718, 81)
            self.menu_1.move(0, 100)
            self.menu_2.move(501, 100)
            self.menu_2.setMain()
            self.bt = self.menu_2.download_button

            self.line = QFrame(parent=self)
            self.line.setGeometry(500, 80, 2, 1000)
            self.line.setFrameShape(QFrame.Shape.VLine)
            self.line.setFrameShadow(QFrame.Shadow.Sunken)

        if mode == 'additions':
            self.i_a.move(220, 81)
            self.menu_1.move(0, 100)
            self.menu_1.setMain()
            self.bt = self.menu_1.download_button

        if mode == 'modifications':
            self.i_m.move(218, 81)
            self.menu_2.move(0, 100)
            self.menu_2.setMain()
            self.bt = self.menu_2.download_button

    def getAllDownloads(self):
        self.close()
        return self.menu_1[:] + self.menu_2[:]


# ================================================================================================
# from prg_import.py
# ================================================================================================

DFont = DefaultFont(14)
SFont = DefaultFont()
XSFont = DefaultFont(10).setFont('Microsoft YaHei')


class BookTitle(QWidget):
    def __init__(self, numname, bookname, parent=None):
        super().__init__(parent)
        self.setFixedSize(550, 80)
        self.bknm_label = QLabel(parent=self)
        self.bknm_label.setText(bookname)
        self.bknm_label.setGeometry(68, 0, 482, 50)
        self.bknm_label.setFont(DFont)
        self.bknm_label.setWordWrap(True)

        self.thm_label = QLabel(parent=self)
        self.thm_label.setGeometry(0, 0, 52, 80)

        if ext(f'images/thumbnails/{numname}.jpg'):
            self.thm_label.setPixmap(QPixmap(f'images/thumbnails/{numname}.jpg').scaled(52, 80))
        else:
            self.thm_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.thm_label.setText('?')


class PrgChapterWidget(QWidget):
    aclick = Signal()

    def __init__(self, name, clickable: bool, parent=None):
        super().__init__(parent)
        self.fr_b = QFrame(self)
        self.fr_b.setGeometry(40, 0, 451, 30)
        self.fr_b.setStyleSheet("QFrame { border: 1px solid rgb(120, 120, 120); }")

        self.setFixedSize(530, 30)
        self.isChecked = not clickable
        self.name = name

        self.label = ClickableLabel(parent=self, pic=(219, 112, 147, 154))
        self.label.setText(name)
        self.label.setFont(XSFont)
        self.label.setGeometry(40, 0, 451, 30)

        self.checkBox = QCheckBox(self)
        self.checkBox.setGeometry(504, 8, 16, 16)
        self.checkBox.setChecked(self.isChecked)
        self.checkBox.setEnabled(clickable)

        if clickable:
            self.label.lclicked.connect(self.handleClicked)
            self.checkBox.clicked.connect(self.handleClicked)

    def setClickState(self, state: bool):
        self.isChecked = state
        self.checkBox.setChecked(state)

    def handleClicked(self):
        self.setClickState(not self.isChecked)
        self.aclick.emit()


class RtgWidget(QWidget):
    def __init__(self, name: str, clickable: bool, rating: float = 0.0, parent=None):
        super().__init__(parent)
        self.fr_b = QFrame(self)
        self.fr_b.resize(530, 40)
        self.fr_b.setStyleSheet("QFrame { border: 1px solid rgb(120, 120, 120); }")

        self.setFixedSize(530, 40)
        self.name = name

        self.label = QLabel(parent=self)
        self.label.setText(name)
        self.label.setFont(SFont)
        self.label.setGeometry(15, 0, 395, 40)

        self.ratings = StarRatingWidget(self, rating_=rating, click=clickable)
        self.ratings.move(410, 10)
        if clickable:
            self.reset_btn = ClickableLabel(self)
            self.reset_btn.setGeometry(358, 0, 45, 40)
            self.reset_btn.setFont(SFont)
            self.reset_btn.setText(LANG['CFG_reset'])
            self.reset_btn.lclicked.connect(lambda: self.ratings.set_rating(0))

    @property
    def rating(self) -> float:
        return self.ratings.rating


# noinspection PyAttributeOutsideInit
class PrgWidget(QWidget):
    stretch = Signal(tuple)

    def __init__(self, data: list | str, clickable: bool, parent=None):
        super().__init__(parent)
        self.fr_b = QFrame(self)
        self.fr_b.resize(530, 40)
        self.fr_b.setStyleSheet("QFrame { border: 1px solid rgb(120, 120, 120); }")
        self.resize(530, 40)
        self.isChecked = False
        self.isClickable = clickable
        self.data = data

        self._dar = cached_pixmap('images/d_arrow.png', (16, 16))
        self._rar = cached_pixmap('images/r_arrow.png', (16, 16))

        if isinstance(data, str):
            self.str_widget(data)
        else:
            self.list_widget(data)

    def str_widget(self, name: str):
        self.label = QLabel(parent=self)
        self.label.setGeometry(58, 0, 440, 40)
        self.label.setFont(SFont)
        self.label.setWordWrap(True)
        self.label.setText(name)

        self.checkBox = QCheckBox(self)
        self.checkBox.setEnabled(False)
        self.checkBox.setChecked(True)
        self.checkBox.setGeometry(504, 13, 16, 16)

    def list_widget(self, names: list):
        self.label = QLabel(parent=self)
        self.label.setGeometry(58, 0, 440, 40)
        self.label.setFont(SFont)
        self.label.setWordWrap(True)
        self.label.setText(names[0])

        self.line1 = QFrame(parent=self)
        self.line1.setGeometry(40, 0, 2, 40)
        self.line1.setFrameShape(QFrame.Shape.VLine)
        self.line1.setFrameShadow(QFrame.Shadow.Sunken)
        self.line1.setObjectName("line")

        self.line2 = QFrame(parent=self)
        self.line2.setGeometry(490, 0, 2, 40)
        self.line2.setFrameShape(QFrame.Shape.VLine)
        self.line2.setFrameShadow(QFrame.Shadow.Sunken)
        self.line2.setObjectName("line")

        self.checkBox = QCheckBox(self)
        self.checkBox.setEnabled(self.isClickable)
        self.checkBox.setChecked(not self.isClickable)
        self.checkBox.setGeometry(504, 13, 16, 16)
        if self.isClickable:
            self.checkBox.setTristate()
            self.checkBox.setCheckState(Qt.CheckState.Unchecked)
            self.checkBox.clicked.connect(self.handleCheckBoxClicked)

        self._arrow = ClickableLabel(parent=self)
        self._arrow.setGeometry(14, 13, 16, 16)
        self._arrow.setPixmap(self._rar)
        self._arrow_clicked = False

        self.chapter_list = []
        for y, i in enumerate(names[1:]):
            pcw = PrgChapterWidget(i, clickable=self.isClickable, parent=self)
            pcw.setHidden(True)
            pcw.move(0, 40 + y * 30)
            self.chapter_list.append(pcw)
        for i in self.chapter_list:
            i.checkBox.setEnabled(self.isClickable)
            i.checkBox.setChecked(not self.isClickable)
            i.aclick.connect(self.update_checkstate)
        self.delta_x = len(self.chapter_list) * 30

        self._arrow.lclicked.connect(lambda: self.stretch_widget(not self._arrow_clicked))

    def stretch_widget(self, t: bool):
        if t:
            self.resize(530, 40 + self.delta_x)
            self.fr_b.resize(530, 40 + self.delta_x)
            for i in self.chapter_list:
                i.setHidden(False)
        else:
            self.resize(530, 40)
            self.fr_b.resize(530, 40)
            for i in self.chapter_list:
                i.setHidden(True)

        self._arrow_clicked = not self._arrow_clicked
        self._arrow.setPixmap(self._dar if self._arrow_clicked else self._rar)
        self.stretch.emit((t, self.delta_x))

    def update_checkstate(self):
        states = [i.isChecked for i in self.chapter_list]
        if all(states):
            self.checkBox.setCheckState(Qt.CheckState.Checked)
        elif any(states):
            self.checkBox.setCheckState(Qt.CheckState.PartiallyChecked)
        else:
            self.checkBox.setCheckState(Qt.CheckState.Unchecked)

    def handleCheckBoxClicked(self):
        if not self.checkBox.isChecked():
            self.checkBox.setCheckState(QtCore.Qt.CheckState.Unchecked)
            ck = False
        else:
            self.checkBox.setCheckState(QtCore.Qt.CheckState.Checked)
            ck = True
        for i in self.chapter_list:
            if not i.checkBox.isEnabled():
                continue
            i.setClickState(ck)

    @property
    def reading(self) -> list:
        return (([self.data[0]]
                 if self.checkBox.checkState() != QtCore.Qt.CheckState.Unchecked else [])
                + ([i.name for i in self.chapter_list if i.isChecked]
                   if self.checkBox.checkState() == QtCore.Qt.CheckState.PartiallyChecked else []))


# noinspection PyAttributeOutsideInit
class RmzImportWindow(QDialog):
    prg_save = Signal(list)
    rtg_save = Signal(dict)

    def __init__(self):
        super().__init__()
        self.setupBasicUi()

    def setupBasicUi(self):
        self.setWindowTitle(LANG['RMZ_window'])
        self.setFixedSize(1100, 820)

        self.prg_scr_old = ScrollField(parent=self)
        self.prg_scr_old.widget_size = [530, 0]
        self.prg_scr_old.setGeometry(0, 80, 550, 355)

        self.rtg_scr_old = ScrollField(parent=self)
        self.rtg_scr_old.widget_size = [530, 0]
        self.rtg_scr_old.setGeometry(0, 465, 550, 355)

        self.prg_scr_new = ScrollField(parent=self)
        self.prg_scr_new.widget_size = [530, 0]
        self.prg_scr_new.setGeometry(550, 80, 550, 355)

        self.rtg_scr_new = ScrollField(parent=self)
        self.rtg_scr_new.widget_size = [530, 0]
        self.rtg_scr_new.setGeometry(550, 465, 550, 355)

        self.line1 = QFrame(parent=self)
        self.line1.setGeometry(549, 0, 2, 840)
        self.line1.setFrameShape(QFrame.Shape.VLine)
        self.line1.setFrameShadow(QFrame.Shadow.Sunken)
        self.line1.setObjectName("line1")

        self.line2 = QFrame(parent=self)
        self.line2.setGeometry(53, 50, 497, 2)
        self.line2.setFrameShape(QFrame.Shape.HLine)
        self.line2.setFrameShadow(QFrame.Shadow.Sunken)
        self.line2.setObjectName("line2")

        self.line3 = QFrame(parent=self)
        self.line3.setGeometry(603, 50, 497, 2)
        self.line3.setFrameShape(QFrame.Shape.HLine)
        self.line3.setFrameShadow(QFrame.Shadow.Sunken)
        self.line3.setObjectName("line3")

        self.label1 = QLabel(self)
        self.label1.setGeometry(55, 50, 440, 30)
        self.label1.setFont(SFont)
        self.label1.setText(LANG['RMZ_prg_current'])
        self.label1.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.label2 = QLabel(self)
        self.label2.setGeometry(550, 50, 550, 30)
        self.label2.setFont(SFont)
        self.label2.setText(LANG['RMZ_prg_imported'])
        self.label2.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.label3 = QLabel(self)
        self.label3.setGeometry(55, 425, 440, 50)
        self.label3.setFont(SFont)
        self.label3.setText(LANG['RMZ_rtg_current'])
        self.label3.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.label4 = QLabel(self)
        self.label4.setGeometry(550, 425, 550, 50)
        self.label4.setFont(SFont)
        self.label4.setText(LANG['RMZ_rtg_imported'])
        self.label4.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.save_prg = QPushButton(self)
        self.save_prg.setGeometry(498, 50, 52, 31)
        self.save_prg.setFont(SFont)
        self.save_prg.setText(LANG['CFG_save'])

        self.save_rtg = QPushButton(self)
        self.save_rtg.setGeometry(498, 434, 52, 32)
        self.save_rtg.setFont(SFont)
        self.save_rtg.setText(LANG['CFG_save'])

    def setupLuxUi(self):
        self.title_old = BookTitle(self.hmzinfo.numname, self.hmzinfo.name, parent=self)
        self.title_old.move(0, 0)

        self.title_new = BookTitle(self.rmz[0], self.rmz[1], parent=self)
        self.title_new.move(550, 0)

        prg_old = self.hmzinfo.allname
        self.generateScrollContent('prg_old', prg_old)

        rtg_old = [i[0] for i in self.hmzinfo.allname]
        self.generateScrollContent('rtg_old', rtg_old)

        prg_new = self.rmz[-1].prg
        self.generateScrollContent('prg_new', prg_new)

        rtg_new = self.rmz[-1].rtg
        self.generateScrollContent('rtg_new', rtg_new)

        self.save_rtg.raise_()
        self.save_prg.raise_()

        self.save_rtg.clicked.connect(self.handleRtgSave)
        self.save_prg.clicked.connect(self.handlePrgSave)

    def generateScrollContent(self, _type: str, data: list[str | list] | dict[str, str | int]):
        if _type == 'prg_old' or _type == 'prg_new':
            old = _type == 'prg_old'
            scroller = self.prg_scr_old if old else self.prg_scr_new
            for i in data:
                scroller.addWidget(PrgWidget(i, clickable=old))
            list_name = 'old' if old else 'new'
            for y, i in enumerate(scroller.widgets):
                i.stretch.connect(lambda indicator, list_=list_name, index=y:
                                  self.prg_widget_connection(index, list_, indicator))
            return

        if _type == 'rtg_old':
            for i in data:
                self.rtg_scr_old.addWidget(RtgWidget(name=i, clickable=True))
            return

        if _type == 'rtg_new':
            for i, j in zip(data.keys(), data.values()):
                self.rtg_scr_new.addWidget(RtgWidget(name=i, clickable=False, rating=rating_entry(j)[0]))

    def prg_widget_connection(self, y: int, _t: Literal['old', 'new'], indicator: tuple):
        prg_widget = self.prg_scr_new
        if _t == 'old':
            prg_widget = self.prg_scr_old
        x_1, y_1 = prg_widget.mainwidget.size().toTuple()
        for i in prg_widget[y + 1:]:
            x_c, y_c = i.pos().toTuple()
            if indicator[0]:
                i.move(x_c, y_c + indicator[1])
            else:
                i.move(x_c, y_c - indicator[1])
        if indicator[0]:
            prg_widget.mainwidget.resize(x_1, y_1 + indicator[1])
        else:
            prg_widget.mainwidget.resize(x_1, y_1 - indicator[1])

    def initData(self, rmz: list[str | BookLuxury], hmzinfo: HmzedBook):
        """
        :param rmz: Requires at least empty Luxury data. Input as [numname, name, BookLuxury]. New.
        :param hmzinfo: Old Fileinfo.
        :return:
        """
        self.hmzinfo: HmzedBook = hmzinfo
        self.rmz = rmz

        self.setupLuxUi()

    def handlePrgSave(self):
        prg = []
        for i in self.prg_scr_old.widgets:
            if p1 := i.reading:
                prg.append(p1)
        self.prg_save.emit(prg)

    def handleRtgSave(self):
        rtg = {}
        for i in self.rtg_scr_old.widgets:
            if r1 := i.rating:
                rtg[i.name] = r1
        self.rtg_save.emit(rtg)


# ================================================================================================
# from ui/ui_LightNV.py
# ================================================================================================

ENABLE_BANK = CONFIG['ENABLE_BANK']
ENABLE_ISF = CONFIG['ENABLE_ISF']
LANGUAGE = CONFIG['LANGUAGE']
AUTO_UNLOCK_TEXTER = CONFIG['AUTO_UNLOCK_TEXTER']
ENABLE_CLOUD_SYNC = CONFIG['ENABLE_CLOUD_SYNC']
BANK_RESOLUTION = CONFIG['BANK_RESOLUTION']
BANK_X, BANK_Y = BANK_RESOLUTION


# noinspection PyAttributeOutsideInit
class Ui_MainWindow(object):
    def setupUi(self, MainWindow):
        self.lang = tsl(LANGUAGE)
        self.MainWindow = MainWindow
        MainWindow.resize(660, 380)
        icon = cached_icon("images/icon.ico")
        MainWindow.setWindowIcon(icon)
        self.centralwidget = QtWidgets.QWidget(parent=MainWindow)

        Dfont = DefaultFont()
        Sfont = DefaultFont(11)
        SSfont = DefaultFont(10)

        self.Exit = ExitButton(parent=MainWindow)
        self.Exit.setGeometry(52, 312, 90, 28)

        self.GLB_setting = QtWidgets.QPushButton(parent=self.MainWindow)
        self.GLB_setting.setGeometry(636, 23, 23, 23)
        self.GLB_setting.setFont(Sfont)
        self.GLB_setting.setText('△')

        self.tabList: list[str] = []
        self.tabWidget = QtWidgets.QTabWidget(parent=self.centralwidget)
        self.tabWidget.setGeometry(rct(0, 0, 661, 381))

        self.Downloader = QtWidgets.QWidget()
        self.DirectoryCh = QtWidgets.QPushButton(parent=self.Downloader)
        self.DirectoryCh.setGeometry(rct(222, 288, 130, 28))
        self.DirectoryCh.setFont(Dfont)

        self.NumnameInput = QtWidgets.QLineEdit(parent=self.Downloader)
        self.NumnameInput.setGeometry(rct(100, 30, 171, 21))

        self.dc_vL = BLayOut(parent=self.Downloader)
        self.dc_vL.setGeometry(30, 88, 75, 91)
        self.dc_vL.setLayout(QVBoxLayout())
        self.dc_vL.setContentsMargins(0, 0, 0, 0)
        self.DC_1 = QtWidgets.QRadioButton(parent=self.dc_vL)
        self.DC_2 = QtWidgets.QRadioButton(parent=self.dc_vL)
        self.DC_3 = QtWidgets.QRadioButton(parent=self.dc_vL)
        self.dc_vL.addWidget(self.DC_1, self.DC_2, self.DC_3)

        self.dl_vL = BLayOut(parent=self.Downloader)
        self.dl_vL.setGeometry(133, 88, 75, 60)
        self.dl_vL.setLayout(QVBoxLayout())
        self.dl_vL.setContentsMargins(0, 0, 0, 0)
        self.DM_1 = QtWidgets.QRadioButton(parent=self.dl_vL)
        self.DM_2 = QtWidgets.QRadioButton(parent=self.dl_vL)
        self.dl_vL.addWidget(self.DM_1, self.DM_2)

        self.tf_vL = BLayOut(parent=self.Downloader)
        self.tf_vL.setGeometry(237, 88, 97, 90)
        self.tf_vL.setLayout(QVBoxLayout())
        self.tf_vL.setContentsMargins(0, 0, 0, 0)
        self.TF_1 = QtWidgets.QRadioButton(parent=self.tf_vL)
        self.TF_2 = QtWidgets.QRadioButton(parent=self.tf_vL)
        self.TF_3 = QtWidgets.QRadioButton(parent=self.tf_vL)
        self.tf_vL.addWidget(self.TF_1, self.TF_2, self.TF_3)

        self.ou_vL = BLayOut(parent=self.Downloader)
        self.ou_vL.setGeometry(350, 88, 131, 151)
        self.ou_vL.setLayout(QVBoxLayout())
        self.ou_vL.setContentsMargins(0, 0, 0, 0)
        self.OU_1 = QtWidgets.QRadioButton(parent=self.ou_vL)
        self.OU_2 = QtWidgets.QRadioButton(parent=self.ou_vL)
        self.OU_3 = QtWidgets.QCheckBox(parent=self.ou_vL)
        self.OU_4 = QtWidgets.QCheckBox(parent=self.ou_vL)
        self.OU_5 = QtWidgets.QCheckBox(parent=self.ou_vL)
        self.ou_vL.addWidget(self.OU_1, self.OU_2, self.OU_3, self.OU_4, self.OU_5)

        self.StartB = QtWidgets.QPushButton(parent=self.Downloader)
        self.StartB.setGeometry(rct(500, 288, 120, 28))
        self.StartB.setFont(Dfont)

        self.TDList = QtWidgets.QPushButton(parent=self.Downloader)
        self.TDList.setGeometry(rct(505, 26, 110, 28))
        self.TDList.setFont(Dfont)

        self.label = QtWidgets.QLabel(parent=self.Downloader)
        self.label.setGeometry(rct(30, 30, 71, 21))

        self.TaskUPD = QtWidgets.QPushButton(parent=self.Downloader)
        self.TaskUPD.setGeometry(rct(505, 178, 110, 28))
        self.TaskUPD.setFont(Dfont)
        self.TaskUPD.setText(self.lang['MIS_button'])

        self.detailBT = QtWidgets.QPushButton(parent=self.Downloader)
        self.detailBT.setGeometry(rct(505, 78, 110, 28))
        self.detailBT.setFont(Dfont)
        self.detailBT.setText(self.lang['DL_DetailMode'])

        self.DC_3.setChecked(True)
        self.DM_2.setChecked(True)
        self.TF_1.setChecked(True)
        self.OU_2.setChecked(True)
        self.OU_5.setEnabled(False)

        self.tabWidget.addTab(self.Downloader, "")
        self.tabList.append('Downloader')

        self.Texter = QtWidgets.QWidget()

        self.DirectoryChoose = QtWidgets.QPushButton(parent=self.Texter)
        self.DirectoryChoose.setGeometry(rct(480, 26, 140, 28))
        self.DirectoryChoose.setFont(Dfont)

        self.AZW2 = QtWidgets.QCheckBox(parent=self.Texter)
        self.AZW2.setGeometry(rct(330, 170, 105, 19))

        self.DOCX1 = QtWidgets.QCheckBox(parent=self.Texter)
        self.DOCX1.setGeometry(rct(100, 100, 106, 19))

        self.HFolderInput = QtWidgets.QLineEdit(parent=self.Texter)
        self.HFolderInput.setGeometry(rct(100, 30, 291, 21))

        self.StartB_2 = QtWidgets.QPushButton(parent=self.Texter)
        self.StartB_2.setGeometry(500, 288, 120, 28)
        self.StartB_2.setFont(Dfont)

        self.EPUB2 = QtWidgets.QCheckBox(parent=self.Texter)
        self.EPUB2.setGeometry(rct(220, 170, 102, 19))

        self.AZW1 = QtWidgets.QCheckBox(parent=self.Texter)
        self.AZW1.setGeometry(rct(330, 100, 105, 19))

        self.EPUB1 = QtWidgets.QCheckBox(parent=self.Texter)
        self.EPUB1.setGeometry(rct(220, 100, 102, 19))

        self.label_2 = QtWidgets.QLabel(parent=self.Texter)
        self.label_2.setGeometry(rct(30, 30, 51, 21))

        self.DOCX2 = QtWidgets.QCheckBox(parent=self.Texter)
        self.DOCX2.setGeometry(rct(100, 170, 106, 19))

        self.NumnameInput.setValidator(QtGui.QIntValidator(1, 9999))
        self.NumnameInput.setPlaceholderText('3057')
        self.HFolderInput.setPlaceholderText('D:/fakepath/HFolder')

        self.detailBT_t = QtWidgets.QPushButton(parent=self.Texter)
        self.detailBT_t.setGeometry(505, 78, 110, 28)
        self.detailBT_t.setFont(Dfont)
        self.detailBT_t.setText(self.lang['TX_DetailMode'])

        self.unlock_button = ClickableLabel(parent=self.Texter)
        self.unlock_button.setText(self.lang['TX_Unlock'])
        self.unlock_button.move(30, 102)
        self.unlock_button.setEnabled(not AUTO_UNLOCK_TEXTER)

        self.tabWidget.addTab(self.Texter, "")
        self.tabList.append('Texter')

        self.Converter = QtWidgets.QWidget()

        self.FileChoose_c = QtWidgets.QPushButton(parent=self.Converter)
        self.FileChoose_c.setGeometry(rct(500, 26, 120, 28))
        self.FileChoose_c.setFont(Dfont)

        self.CInput = QtWidgets.QLineEdit(parent=self.Converter)
        self.CInput.setGeometry(132, 30, 320, 21)

        self.label_3 = QtWidgets.QLabel(parent=self.Converter)
        self.label_3.setGeometry(rct(30, 30, 90, 21))

        self.COutput = QtWidgets.QLineEdit(parent=self.Converter)
        self.COutput.setGeometry(rct(132, 75, 320, 21))

        self.label_4 = QtWidgets.QLabel(parent=self.Converter)
        self.label_4.setGeometry(rct(30, 75, 90, 21))

        self.CCover = QtWidgets.QLineEdit(parent=self.Converter)
        self.CCover.setGeometry(rct(132, 120, 320, 21))

        self.label_5 = QtWidgets.QLabel(parent=self.Converter)
        self.label_5.setGeometry(rct(30, 120, 95, 21))

        self.CoverChoose_c = QtWidgets.QPushButton(parent=self.Converter)
        self.CoverChoose_c.setGeometry(rct(500, 116, 120, 28))
        self.CoverChoose_c.setFont(Dfont)

        self.label_6 = QtWidgets.QLabel(parent=self.Converter)
        self.label_6.setGeometry(30, 165, 95, 21)

        self.label_7 = QtWidgets.QLabel(parent=self.Converter)
        self.label_7.setGeometry(30, 210, 96, 21)

        self.CTitle = QtWidgets.QLineEdit(parent=self.Converter)
        self.CTitle.setGeometry(132, 165, 320, 21)

        self.CWriter = QtWidgets.QLineEdit(parent=self.Converter)
        self.CWriter.setGeometry(132, 210, 320, 21)

        self.startbutton_c = QtWidgets.QPushButton(parent=self.Converter)
        self.startbutton_c.setGeometry(500, 288, 120, 28)
        self.startbutton_c.setFont(Dfont)

        self.tabWidget.addTab(self.Converter, '')
        self.tabList.append('Converter')

        self.BookBank = QtWidgets.QWidget()
        self.BBScroll = ScrollField(self.BookBank, None, (0, 30, BANK_X-6, BANK_Y-58))
        self.BBScroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.od_bank = ClickableLabel(parent=self.BookBank)
        self.od_bank.setFixedSize(70, 30)
        self.od_bank.move(5, 0)
        self.od_bank.setFont(Sfont)
        self.od_bank.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.o_menu = QtWidgets.QMenu(self.MainWindow)
        self.o_actions = (self.o_menu.addAction(self.lang['BB_od_name']),
                          self.o_menu.addAction(self.lang['BB_od_numname']),
                          self.o_menu.addAction(self.lang['BB_od_rating']),
                          self.o_menu.addAction(self.lang['BB_od_addtime']))

        self.order_arrow = ClickableLabel(parent=self.BookBank, pic=(50, 50, 50, 150))
        self.order_arrow.setFixedSize(30, 30)
        self.order_arrow.move(80, 0)
        self.order_arrow.setPixmap(cached_pixmap("images/uorder.png", (26, 26)))

        self.flt_bunko = ClickableLabel(parent=self.BookBank)
        self.flt_bunko.setGeometry(138, 0, 80, 30)
        self.flt_bunko.setFont(Sfont)
        self.b_menu = QtWidgets.QMenu(parent=self.MainWindow)

        self.flt_genre = ClickableLabel(parent=self.BookBank)
        self.flt_genre.setGeometry(228, 0, 80, 30)
        self.flt_genre.setFont(Sfont)

        self.g_menu = QtWidgets.QMenu(parent=self.MainWindow)

        self.flt_search = QtWidgets.QLineEdit(parent=self.BookBank)
        self.flt_search.setGeometry(320, 1, 250, 28)
        self.flt_search.setFont(Sfont)
        self.flt_search.setPlaceholderText(self.lang['BB_TextPlaceholder'])

        self.none_sr = ClickableLabel(parent=self.BookBank)
        self.none_sr.setText(self.lang['BB_nonesr'])
        self.none_sr.setFont(SSfont)
        self.none_sr.setGeometry(0, 100, BANK_X - 6, 30)
        self.none_sr.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.icon_buttons_layout = QHBoxLayout()
        self.icon_buttons_layout.setContentsMargins(0, 0, 0, 0)
        self.icon_buttons_layout.setSpacing(1)
        self.icon_buttons_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.refresh_bank = ClickableLabel(parent=self.BookBank)
        self.refresh_bank.setFixedSize(28, 28)
        self.refresh_bank.setPixmap(cached_pixmap("images/refresh.png", (28, 28)))
        self.refresh_bank.setStyleSheet("""
            QLabel {
                background-color: #FFFFFF;  
            }

            QLabel:hover {
                background-color: #FFECF4; 
            }
        """)

        self.flt_liked = ClickableLabel(parent=self.BookBank)
        self.flt_liked.setPixmap(cached_pixmap("images/heart_h.png", (28, 28)))
        self.flt_liked.setFixedSize(28, 28)
        self.flt_liked.setStyleSheet("""
            QLabel {
                background-color: #FFFFFF;  
            }

            QLabel:hover {
                background-color: #FFECF4; 
            }
        """)

        self.regenerate_bank = ClickableLabel(parent=self.BookBank)
        self.regenerate_bank.setPixmap(cached_pixmap("images/reset.png", (28, 28)))
        self.regenerate_bank.setFixedSize(28, 28)
        self.regenerate_bank.setStyleSheet("""
            QLabel {
                background-color: #FFFFFF;  
            }

            QLabel:hover {
                background-color: #FFECF4; 
            }
        """)
        self.icon_buttons_layout.addStretch()
        self.icon_buttons_layout.addWidget(self.refresh_bank)
        self.icon_buttons_layout.addWidget(self.flt_liked)
        self.icon_buttons_layout.addWidget(self.regenerate_bank)
        self.BookBank.setLayout(self.icon_buttons_layout)

        self.export_btn = QtWidgets.QCheckBox(parent=self.BookBank)
        self.export_btn.setGeometry(690, 0, 160, 30)
        self.export_btn.setFont(Sfont)
        self.export_btn.setText(self.lang['BB_ExportMode'])

        self.import_btn = ClickableLabel(parent=self.BookBank)
        self.import_btn.setGeometry(590, 0, 80, 30)
        self.import_btn.setFont(Sfont)
        self.import_btn.setText(self.lang['BB_ImportRMZ'])

        self.start_export = ClickableLabel(parent=self.BookBank)
        self.start_export.setGeometry(775, 0, 70, 30)
        self.start_export.setFont(Dfont)
        self.start_export.setText(self.lang['BB_Export'])
        self.start_export.setHidden(True)

        self.start_delete = ClickableLabel(parent=self.BookBank)
        self.start_delete.move(860, 5)
        self.start_delete.setFont(Dfont)
        self.start_delete.setText(self.lang['BB_Delete'])
        self.start_delete.setHidden(True)

        if ENABLE_BANK:
            self.tabWidget.addTab(self.BookBank, '')
            self.tabList.append('BookBank')

        self.ImageSearcher = QtWidgets.QWidget()

        self.sr_hm_input = QtWidgets.QLineEdit(parent=self.ImageSearcher)
        self.sr_hm_input.setGeometry(50, 30, 300, 24)
        self.sr_hm_input.setPlaceholderText(self.lang['SR_htmlname'])

        self.get_goal = QtWidgets.QPushButton(self.lang['SR_select_volume'], parent=self.ImageSearcher)
        self.get_goal.setGeometry(390, 26, 100, 28)

        self.sr_numname_input = QtWidgets.QLineEdit(parent=self.ImageSearcher)
        self.sr_numname_input.setGeometry(50, 80, 300, 24)
        self.sr_numname_input.setPlaceholderText(self.lang['SR_numname'])

        self.sr_dir_input = QtWidgets.QLineEdit(parent=self.ImageSearcher)
        self.sr_dir_input.setGeometry(50, 130, 300, 24)
        self.sr_dir_input.setPlaceholderText(self.lang['SR_DIRECTORY'])

        self.get_dir = QtWidgets.QPushButton('...', parent=self.ImageSearcher)
        self.get_dir.setGeometry(325, 130, 25, 25)

        self.sr_start = QtWidgets.QPushButton(parent=self.ImageSearcher)
        self.sr_start.setGeometry(500, 288, 120, 28)
        self.sr_start.setText(self.lang['SR_Start'])

        self.sr_hmzvol = QtWidgets.QPushButton(parent=self.ImageSearcher)
        self.sr_hmzvol.setGeometry(500, 80, 120, 28)
        self.sr_hmzvol.setText(LANG['SR_select_hmzvol'])
        self.sr_hmzvol.setHidden(True)

        self.sr_select_book = QtWidgets.QPushButton(LANG['SR_select_hmzbook'], parent=self.ImageSearcher)
        self.sr_select_book.setGeometry(500, 26, 120, 28)

        if ENABLE_ISF:
            self.ImageSearcher.setFont(Sfont)
            self.sr_hm_input.setFont(SSfont)
            self.sr_numname_input.setFont(SSfont)
            self.sr_dir_input.setFont(SSfont)
            self.sr_start.setFont(Dfont)
            self.tabWidget.addTab(self.ImageSearcher, 'ISF')
            self.tabList.append('ImageSearcher')

        self.NovelSearcher = QtWidgets.QWidget()

        self.CloudSync = QtWidgets.QWidget()

        self.cs_host_label = QtWidgets.QLabel(parent=self.CloudSync)
        self.cs_host_label.setGeometry(rct(30, 20, 80, 21))

        self.cs_host_input = QtWidgets.QLineEdit(parent=self.CloudSync)
        self.cs_host_input.setGeometry(rct(120, 18, 250, 24))
        self.cs_host_input.setPlaceholderText("ftp.example.com")

        self.cs_port_label = QtWidgets.QLabel(parent=self.CloudSync)
        self.cs_port_label.setGeometry(rct(390, 20, 40, 21))

        self.cs_port_input = QtWidgets.QLineEdit(parent=self.CloudSync)
        self.cs_port_input.setGeometry(rct(435, 18, 60, 24))
        self.cs_port_input.setText("21")
        self.cs_port_input.setValidator(QtGui.QIntValidator(1, 65535))

        self.cs_user_label = QtWidgets.QLabel(parent=self.CloudSync)
        self.cs_user_label.setGeometry(rct(30, 55, 80, 21))

        self.cs_user_input = QtWidgets.QLineEdit(parent=self.CloudSync)
        self.cs_user_input.setGeometry(rct(120, 53, 250, 24))
        self.cs_user_input.setPlaceholderText(LANG['CLOUD_PH_USER'])

        self.cs_pass_label = QtWidgets.QLabel(parent=self.CloudSync)
        self.cs_pass_label.setGeometry(rct(30, 90, 80, 21))

        self.cs_pass_input = QtWidgets.QLineEdit(parent=self.CloudSync)
        self.cs_pass_input.setGeometry(rct(120, 88, 250, 24))
        self.cs_pass_input.setPlaceholderText(LANG['CLOUD_PH_PASS'])
        self.cs_pass_input.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)

        self.cs_test_btn = QtWidgets.QPushButton(parent=self.CloudSync)
        self.cs_test_btn.setGeometry(rct(200, 130, 200, 28))
        self.cs_test_btn.setFont(Dfont)

        self.cs_separator = QtWidgets.QFrame(parent=self.CloudSync)
        self.cs_separator.setGeometry(rct(30, 175, 600, 2))
        self.cs_separator.setFrameShape(QtWidgets.QFrame.Shape.HLine)
        self.cs_separator.setFrameShadow(QtWidgets.QFrame.Shadow.Sunken)

        self.cs_upload_btn = QtWidgets.QPushButton(parent=self.CloudSync)
        self.cs_upload_btn.setGeometry(rct(100, 195, 180, 28))
        self.cs_upload_btn.setFont(Dfont)

        self.cs_download_btn = QtWidgets.QPushButton(parent=self.CloudSync)
        self.cs_download_btn.setGeometry(rct(350, 195, 180, 28))
        self.cs_download_btn.setFont(Dfont)

        self.cs_status = QtWidgets.QLabel(parent=self.CloudSync)
        self.cs_status.setGeometry(rct(30, 240, 600, 60))
        self.cs_status.setWordWrap(True)

        self.cs_backup_cb = QtWidgets.QCheckBox(parent=self.CloudSync)
        self.cs_backup_cb.setGeometry(rct(30, 230, 250, 24))
        self.cs_backup_cb.setChecked(True)

        self.cs_delete_cb = QtWidgets.QCheckBox(parent=self.CloudSync)
        self.cs_delete_cb.setGeometry(rct(220, 230, 250, 24))
        self.cs_delete_cb.setChecked(False)

        self.cs_host_input.setText(CONFIG.get('FTP_HOST', ''))
        self.cs_port_input.setText(str(CONFIG.get('FTP_PORT', 21)))
        self.cs_user_input.setText(CONFIG.get('FTP_USERNAME', ''))
        self.cs_pass_input.setText(CONFIG.get('FTP_PASSWORD', ''))

        if ENABLE_CLOUD_SYNC:
            self.tabWidget.addTab(self.CloudSync, "")
            self.tabList.append('CloudSync')

        self.OU_CK = AdvButtonGroup(MainWindow, False, [self.OU_3, self.OU_4, self.OU_5])
        self.OU_R = AdvButtonGroup(MainWindow, True, [self.OU_1, self.OU_2])
        self.TF = AdvButtonGroup(MainWindow, True, [self.TF_1, self.TF_2, self.TF_3])
        self.DM = AdvButtonGroup(MainWindow, True, [self.DM_1, self.DM_2])
        self.DC = AdvButtonGroup(MainWindow, True, [self.DC_1, self.DC_2, self.DC_3])

        MainWindow.setCentralWidget(self.centralwidget)

        self.retranslateUi(MainWindow)
        self.tabWidget.setCurrentIndex(0)
        QtCore.QMetaObject.connectSlotsByName(MainWindow)

    def retranslateUi(self, MainWindow):
        _translate = QtCore.QCoreApplication.translate
        MainWindow.setWindowTitle(_translate("MainWindow", self.lang['VERSION']))
        self.Exit.setText(_translate("MainWindow", self.lang['exit']))
        self.DirectoryCh.setText(_translate("MainWindow", self.lang['DL_Directory']))
        self.TF_1.setText(_translate("MainWindow", self.lang['DL_TF_1']))
        self.TF_2.setText(_translate("MainWindow", self.lang['DL_TF_2']))
        self.TF_3.setText(_translate("MainWindow", self.lang['DL_TF_3']))
        self.DM_1.setText(_translate("MainWindow", self.lang['DL_DM_1']))
        self.DM_2.setText(_translate("MainWindow", self.lang['DL_DM_2']))
        self.OU_1.setText(_translate("MainWindow", self.lang['DL_OU_1']))
        self.OU_2.setText(_translate("MainWindow", self.lang['DL_OU_2']))
        self.OU_3.setText(_translate("MainWindow", self.lang['DL_OU_3']))
        self.OU_4.setText(_translate("MainWindow", self.lang['DL_OU_4']))
        self.OU_5.setText(_translate("MainWindow", self.lang['DL_OU_5']))
        self.DC_1.setText(_translate("MainWindow", self.lang['DL_DC_1']))
        self.DC_2.setText(_translate("MainWindow", self.lang['DL_DC_2']))
        self.DC_3.setText(_translate("MainWindow", self.lang['DL_DC_3']))
        self.StartB.setText(_translate("MainWindow", self.lang['DL_StartB']))
        self.TDList.setText(_translate("MainWindow", self.lang['DL_TDList']))
        self.label.setText(_translate("MainWindow", self.lang['DL_Numname']))
        # self.CheckUPD.setText(_translate("MainWindow", "CheckList"))
        # self.TaskUPD.setText(_translate("MainWindow", "Task-List"))
        self.tabWidget.setTabText(self.tabWidget.indexOf(self.Downloader),
                                  _translate("MainWindow", self.lang['DL_TABNAME']))
        self.DirectoryChoose.setText(_translate("MainWindow", self.lang['TX_DirectoryChoose']))
        self.AZW2.setText(_translate("MainWindow", self.lang['TX_AZW2']))
        self.DOCX1.setText(_translate("MainWindow", self.lang['TX_DOCX1']))
        self.StartB_2.setText(_translate("MainWindow", self.lang['TX_StartB_2']))
        self.EPUB2.setText(_translate("MainWindow", self.lang['TX_EPUB2']))
        self.AZW1.setText(_translate("MainWindow", self.lang['TX_AZW1']))
        self.EPUB1.setText(_translate("MainWindow", self.lang['TX_EPUB1']))
        self.label_2.setText(_translate("MainWindow", self.lang['TX_HFolder']))
        self.DOCX2.setText(_translate("MainWindow", self.lang['TX_DOCX2']))
        self.tabWidget.setTabText(self.tabWidget.indexOf(self.Texter),
                                  _translate("MainWindow", self.lang['TX_TABNAME']))
        self.FileChoose_c.setText(_translate("MainWindow", self.lang['CV_FileChoose_c']))
        self.CoverChoose_c.setText(_translate("MainWindow", self.lang['CV_CoverChoose_c']))
        self.startbutton_c.setText(_translate("MainWindow", self.lang['CV_Start_c']))
        self.tabWidget.setTabText(self.tabWidget.indexOf(self.Converter),
                                  _translate("MainWindow", self.lang['CV_Tab_Converter']))
        self.label_3.setText(_translate("MainWindow", self.lang['CV_DOCX_input']))
        self.label_4.setText(_translate("MainWindow", self.lang['CV_EPUB_output']))
        self.label_5.setText(_translate("MainWindow", self.lang['CV_Cover_optional']))
        self.label_6.setText(_translate("MainWindow", self.lang['CV_Title_optional']))
        self.label_7.setText(_translate("MainWindow", self.lang['CV_Writer_optional']))
        self.tabWidget.setTabText(self.tabWidget.indexOf(self.BookBank),
                                  _translate("MainWindow", self.lang['BB_TABNAME']))
        self.od_bank.setText(_translate("MainWindow", self.lang['BB_od_name']))
        self.flt_bunko.setText(_translate("MainWindow", self.lang['BB_flt_bunko']))
        self.flt_genre.setText(_translate("MainWindow", self.lang['BB_flt_genre']))
        self.cs_host_label.setText(_translate("MainWindow", self.lang['CLOUD_HOST']))
        self.cs_port_label.setText(_translate("MainWindow", self.lang['CLOUD_PORT']))
        self.cs_user_label.setText(_translate("MainWindow", self.lang['CLOUD_USERNAME']))
        self.cs_pass_label.setText(_translate("MainWindow", self.lang['CLOUD_PASSWORD']))
        self.cs_test_btn.setText(_translate("MainWindow", self.lang['CLOUD_TEST']))
        self.cs_upload_btn.setText(_translate("MainWindow", self.lang['CLOUD_UPLOAD']))
        self.cs_download_btn.setText(_translate("MainWindow", self.lang['CLOUD_DOWNLOAD']))
        self.cs_status.setText(_translate("MainWindow", self.lang['CLOUD_STATUS_IDLE']))
        self.cs_backup_cb.setText(_translate("MainWindow", self.lang['CLOUD_BACKUP_CB']))
        self.cs_delete_cb.setText(_translate("MainWindow", self.lang['CLOUD_DELETE_CB']))
        self.tabWidget.setTabText(self.tabWidget.indexOf(self.CloudSync),
                                  _translate("MainWindow", self.lang['CLOUD_TABNAME']))
