import ftplib
import json
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from os import listdir as ldr
from os.path import exists as ext
from shutil import copy2
from sys import exit, argv
from time import perf_counter as pfc
from typing import Optional

from PySide6.QtCore import QRunnable, QThreadPool, QPoint, Signal, QObject, QThread, QTimer
from PySide6.QtWidgets import QApplication, QMainWindow, QFileDialog, QMessageBox
from typing_extensions import Literal

from BySide import WidgetGrid, cached_pixmap
from book_struct import BankedBook
from bookbank import (read_bank_file, get_all_info, order_bw as odb, filter_bw as ftb, search_bw as srb,
                      filter_liked_bw as flb, generate_book_bank, read_hmz_par, update_hmzfiles,
                      compare_banks, save_as_bank, delete_book_files, remove_from_bank,
                      save_as_rmz, read_from_rmz)
from config import modify_global_settings as mgs, TProgressBar, CONFIG, LANG, succeeded, find_hmz, confirm_name
from downloadprocess import DownloadTask, get_img
from netwk import get_alllist
from txtprocess import HFolder as HFd, convert_to_epub, NotAHFolderError, get_cover_from, convert2epub_pandoc
from ui import (Ui_MainWindow, BookWidget as BkWt, Ui_Config, DetailedWindow, get_default_name,
                restore_from_default_name, MissionWindow, EditableTableWindow, UpdateWindow, RmzImportWindow)

ALLDOCX, SEPDOCX, ALLEPUB, SEPEPUB, ALLAZW3, SEPAZW3 = 0, 1, 2, 3, 4, 5
ORDER_BB, FILTER_BB = 0, 1

ENABLE_PANDOC = CONFIG['ENABLE_PANDOC']
ENABLE_BANK = CONFIG['ENABLE_BANK']
ENABLE_ISF = CONFIG['ENABLE_ISF']
FORCE_DOCX = CONFIG['FORCE_DOCX']
AFCI = CONFIG['AUTO_FILL_CONVERTER_INFO']
AWW = CONFIG['ALLOW_WARNING_WINDOWS']
BANK_PATH = CONFIG['BANK_PATH']
RMZ_EXPORT_PATH = CONFIG['RMZ_EXPORT_PATH']
RMZ_FILENAME_FORMAT = CONFIG['RMZ_FILENAME_FORMAT']
LANGUAGE = CONFIG['LANGUAGE']
AUTO_UNLOCK_TEXTER = CONFIG['AUTO_UNLOCK_TEXTER']
SHOW_FORMATED_FILE = CONFIG['SHOW_FORMATED_FILE']
ENABLE_CLOUD_SYNC = CONFIG['ENABLE_CLOUD_SYNC']
BANK_RESOLUTION = CONFIG['BANK_RESOLUTION']
SCROLL_POSTION_KEEPER = CONFIG['SCROLL_POSTION_KEEPER']
RESIZE_DELAY = CONFIG['RESIZE_DELAY']
RENDER_RANGE = CONFIG['RENDER_RANGE']

BANK_X, BANK_Y = BANK_RESOLUTION
RENDER_X, RENDER_Y = BANK_X // 347, BANK_Y // 170 + 1

if ENABLE_ISF:
    from netwk import search_for as searchimg
if not FORCE_DOCX:
    from txtprocess import HFolderMD as HFd


# ================================================================================================
# from ftpsync.py (FTP cloud sync)
# ================================================================================================

class FtpSyncManager:
    def __init__(self):
        self.ftp: Optional[ftplib.FTP] = None

    def _connect(self, host: str, port: int, username: str, password: str) -> tuple[bool, str]:
        try:
            self.ftp = ftplib.FTP()
            self.ftp.connect(host, port, timeout=10)
            self.ftp.login(username, password)
            return True, "ok"
        except ftplib.all_errors as e:
            self.ftp = None
            return False, str(e)
        except OSError as e:
            self.ftp = None
            return False, str(e)

    def _disconnect(self):
        if self.ftp is None:
            return
        try:
            self.ftp.quit()
        except ftplib.all_errors:
            try:
                self.ftp.close()
            except ftplib.all_errors:
                pass
        finally:
            self.ftp = None

    def _ensure_remote_dir(self, remote_dir: str) -> tuple[bool, str]:
        if self.ftp is None:
            return False, LANG['FTP_ERR_NOT_CONNECTED']
        parts = [p for p in remote_dir.strip('/').split('/') if p]
        try:
            self.ftp.cwd('/')
            for part in parts:
                try:
                    self.ftp.cwd(part)
                except ftplib.all_errors:
                    self.ftp.mkd(part)
                    self.ftp.cwd(part)
            return True, "ok"
        except ftplib.all_errors as e:
            return False, str(e)

    def test_connection(self, host: str, port: int, username: str, password: str) -> tuple[bool, str]:
        ok, msg = self._connect(host, port, username, password)
        self._disconnect()
        return ok, msg

    def upload_bank(self, host: str, port: int, username: str, password: str,
                    local_path: str = "bank.json",
                    remote_dir: str = "/lightnd/",
                    remote_file: str = "bank.json") -> tuple[bool, str]:
        if not ext(local_path):
            return False, LANG['FTP_ERR_NO_LOCAL_BANK']

        ok, msg = self._connect(host, port, username, password)
        if not ok:
            return False, msg

        try:
            ok, msg = self._ensure_remote_dir(remote_dir)
            if not ok:
                return False, msg

            with open(local_path, 'rb') as fh:
                self.ftp.storbinary(f'STOR {remote_file}', fh)
            return True, LANG['FTP_UPLOAD_DONE']
        except ftplib.all_errors as e:
            return False, str(e)
        finally:
            self._disconnect()

    def download_bank(self, host: str, port: int, username: str, password: str,
                      remote_dir: str = "/lightnd/",
                      remote_file: str = "bank.json") -> tuple[bool, str, Optional[bytes]]:
        ok, msg = self._connect(host, port, username, password)
        if not ok:
            return False, msg, None

        try:
            try:
                self.ftp.cwd(remote_dir)
            except ftplib.all_errors:
                return False, LANG['FTP_ERR_REMOTE_DIR'].format(remote_dir), None

            try:
                self.ftp.size(remote_file)
            except ftplib.all_errors:
                return False, LANG['FTP_ERR_REMOTE_FILE'].format(remote_file), None

            buffer = BytesIO()
            self.ftp.retrbinary(f'RETR {remote_file}', buffer.write)
            return True, LANG['FTP_DOWNLOAD_DONE'], buffer.getvalue()
        except ftplib.all_errors as e:
            return False, str(e), None
        finally:
            self._disconnect()


class WorkerRunnable(QRunnable):
    def __init__(self, task, callback, *args, **kwargs):
        super().__init__()
        self.callback = callback
        self.task = task
        self.args = args
        self.kw = kwargs

    def run(self):
        self.task(*self.args, **self.kw)
        self.callback()


class FtpWorker(QObject):
    finished = Signal(str)
    error = Signal(str)
    bank_downloaded = Signal(bytes)

    def __init__(self, manager: FtpSyncManager, operation: str, args: tuple):
        super().__init__()
        self.manager = manager
        self.operation = operation
        self.args = args

    def run(self):
        operation = self.operation
        if operation not in ('test', 'upload', 'download'):
            return
        host, port, username, password = self.args
        if operation == 'download':
            ok, msg, data = self.manager.download_bank(host, port, username, password)
            if ok and data is not None:
                self.bank_downloaded.emit(data)
            else:
                self.error.emit(msg)
            return
        if operation == 'upload':
            ok, msg = self.manager.upload_bank(host, port, username, password)
        else:
            ok, msg = self.manager.test_connection(host, port, username, password)
        if ok:
            self.finished.emit(msg)
        else:
            self.error.emit(msg)


# ``Downloader.set_param`` type codes -> attribute names.
DOWNLOADER_PARAM_ATTRS = {0: 'numname', 1: 'content', 2: 'mode', 3: 'merging', 4: 'global_directory',
                          5: 'docx_control'}


class Downloader:
    def __init__(self):
        self.numname = ''
        self.content = 0
        self.mode = 0
        self.merging = 0
        self.global_directory = BANK_PATH
        self.docx_control = 1

    def export_param(self):
        return self.numname, self.content, self.mode, self.merging, self.global_directory, self.docx_control

    def set_param(self, data, _type: Literal[0, 1, 2, 3, 4, 5]):
        """

        :param data:
        :param _type: NUMNAME, CONTENT, MODE, MERGING, GLOBAL_DIRECTORY, DOCX_CONTROL = 0, 1, 2, 3, 4, 5
        :return: returns the data inputed.
        """
        try:
            attribute = DOWNLOADER_PARAM_ATTRS.get(_type)
        except TypeError:
            attribute = None
        if attribute is not None:
            setattr(self, attribute, data)
        return data

    def select_global_directory(self):
        directory = QFileDialog.getExistingDirectory(
            None,
            LANG['SELECT_DIRECTORY'],
            BANK_PATH,
        )

        if directory:
            self.global_directory = directory


class Texter:
    def __init__(self):
        self.target: HFd = HFd(None)
        self.formets = [0, 0, 0, 0, 0, 0]
        self.indicator = [0, 0, 0, 0, 0, 0]
        self.child_detail = None

    def set_target(self, target: HFd):
        self.target = target

    def textformer(self):
        if self.indicator[0]:
            self.target.formfd()
        if self.indicator[1]:
            self.target.formfd(0)
        if self.indicator[2]:
            self.target.formepub()
        if self.indicator[3]:
            self.target.formepub(0)
        if self.indicator[4]:
            self.target.formazw3()
        if self.indicator[5]:
            self.target.formazw3(0)
        succeeded()

    def formslice(self):
        slice_ind = self.child_detail.get_novel_state()
        goalname = confirm_name(self.child_detail.get_goal_filename())
        if goalname == '112':
            goalname = f'[{get_default_name([index + 1 for index, value in enumerate(slice_ind) if value == 1])}]'

        goalname = confirm_name(goalname)
        self.target.formslice(slice_ind, goalname)
        succeeded()


class Converter:
    pass


class ISFer:
    def __init__(self):
        self.goal = ''
        self.numname = ''
        self.html_num = ''
        self.target_hf = HFd(None)
        self.child = None

    def select_goal_directory(self, drct: bool | str = False):
        directory = QFileDialog.getExistingDirectory(
            None,
            LANG['SELECT_DIRECTORY'],
            BANK_PATH,
        ) if not drct else drct

        if not directory:
            return

        self.goal = directory + '/插图'
        vol_name = directory.split('/')[-1]
        rname = '/'.join(directory.split('/')[:-1])
        hmz = find_hmz(rname)
        if not hmz:
            print('Address invaild!')
            return
        hmzfile = f'{rname}/{hmz}'
        hmzbook = read_hmz_par(hmzfile)
        self.numname = hmzbook.numname
        for i in hmzbook.allname:
            if i[0] != vol_name:
                continue
            if '插图' not in i:
                print('No illustration available!')
                return
            self.html_num = hmzbook.allnet[hmzbook.allname.index(i)][i.index('插图')][:-4]
            print(f'Auto filling in {self.html_num} and {self.numname}.')
            return

    def select_dl_directory(self, drct=False):
        directory = QFileDialog.getExistingDirectory(
            None,
            LANG['SELECT_DIRECTORY'],
            BANK_PATH,
        ) if not drct else drct

        if not directory:
            return
        self.goal = directory

    def set_target(self, hfd: HFd):
        self.target_hf = hfd

    def setchild(self, child: DetailedWindow):
        self.child = child

    def isf_hmzvol_selectr(self):
        isftarget = self.target_hf
        if not hasattr(isftarget, 'name'):
            return
        vol = [isftarget.name, f'images/thumbnails/{isftarget.numname}.jpg'] + [i[0] for i in isftarget.allname]
        isfchild = DetailedWindow(volume_details=vol, bankinfo=None, isf=True)
        isfchild.SelectAll.setHidden(True)
        isfchild.text1.setHidden(True)
        isfchild.nameIP.setHidden(True)
        self.setchild(isfchild)

    def show_child(self):
        self.child.show()
        self.child.startFBT.clicked.connect(self.child.close)


class Todolist(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.window = None
        self.todolist_str = []

    def start(self):
        self.window = EditableTableWindow()
        self.window.show()
        self.window.dataConfirmed.connect(self.receive_todolist)

    def receive_todolist(self, data):
        print(f'Todolist: {' '.join(data)}')
        self.todolist_str = data
        self.changed.emit()


class MainWindow(QMainWindow):
    showWarning = Signal(str)
    resetBank = Signal()

    def __init__(self, test=0):
        super().__init__()
        if test:
            return

        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)
        self.thread_pool = QThreadPool()

        self.lang = self.ui.lang
        self.format = 0
        self.formats = [0, 0, 0]
        self.converter_goal = ''

        self.child_detail = None
        self.downloader = Downloader()
        self.texter = Texter()
        self.todolist = Todolist()
        self.todolist.changed.connect(lambda: self.ui.NumnameInput.setText('#Todo-List#'))
        self.buttonGroup = (self.ui.DOCX1, self.ui.DOCX2, self.ui.EPUB1, self.ui.EPUB2, self.ui.AZW1, self.ui.AZW2)

        if ENABLE_BANK:
            # One persistent grid: filtering only repositions the visible rows.
            self.bank_grid = WidgetGrid(self.ui.BBScroll)
            self.bank_grid.setChildSize((347, 170))
            self.ui.BBScroll.setMainWidget(self.bank_grid)

            self.g_opt = [self.ui.g_menu.addAction(self.lang['BB_MenuAll'])]
            self.b_opt = [self.ui.b_menu.addAction(self.lang['BB_MenuAll'])]

            self.UAR = cached_pixmap("images/dorder.png", (26, 26))
            self.DAR = cached_pixmap("images/uorder.png", (26, 26))

            bank = read_bank_file()
            bll = [BkWt(bankinfo=i) for i in bank]

            bb_info = get_all_info()
            self.g_opt += [self.ui.g_menu.addAction(i) for i in bb_info[0]]
            self.b_opt += [self.ui.b_menu.addAction(i) for i in bb_info[1]]

            self.export_mode = False

            self.bw_list: list[BkWt] = odb((1, 1), bll)

            self.bb_param = ['', '', [1, 1], '']
            self.bb_liked: int = 0  # 0 for Nono, 1 for liked, 2 for not liked
            self._delete_pending = False

            self.banktimer = QTimer()
            self.banktimer.setSingleShot(True)
            self.banktimer.timeout.connect(self.render_bank_page)

        if ENABLE_ISF:
            self.isfer = ISFer()

        self.warningWindow = QMessageBox()
        self.uiConfig = Ui_Config()

        self.task_list = []
        self.task_window = MissionWindow()

        self.import_window = RmzImportWindow()

        self.ftp_sync = FtpSyncManager()
        self._sync_thread = None
        self._sync_worker = None

        self.current_bank = False

    def start_task(self, task, *args, **kwargs):
        self.thread_pool.start(WorkerRunnable(task, lambda: None, *args, **kwargs))

    def render_bank_page(self):
        scr_value = self.ui.BBScroll.verticalScrollBar().value()
        old_rx = RENDER_X
        total_bws = len(self.bw_list)

        self.render_book_bank(self.process_bw_list(),
                              render_param=((self.width() - 20) // 347, self.height() // 170 + 1))
        self.ui.tabWidget.resize(self.width(), self.height())
        self.ui.BBScroll.resize(self.width() - 6, self.height() - 58)

        if SCROLL_POSTION_KEEPER == 1:
            vl = ((scr_value // 170 * old_rx + RENDER_X) // RENDER_X) * 170 - 170
        elif SCROLL_POSTION_KEEPER == 2:
            vl = int(scr_value * old_rx / RENDER_X)
        else:
            vl = int(scr_value * (total_bws // RENDER_X) / min((total_bws // old_rx), 1))
        self.ui.BBScroll.verticalScrollBar().setValue(vl)
        self.init_bwlist(self.ui.BBScroll.verticalScrollBar().value())

    def DownloadContentControl(self):
        self.downloader.set_param(4 + self.ui.DC.id(self.ui.DC.checkedButton()), 1)

    def DownloadModeControl(self):
        self.downloader.set_param(3 + self.ui.DM.id(self.ui.DM.checkedButton()), 2)

    def TextFormulaControl(self):
        self.downloader.set_param(-2 - self.ui.TF.id(self.ui.TF.checkedButton()), 3)

    def OutputRDControl(self):
        self.downloader.set_param(-2 - self.ui.OU_R.id(self.ui.OU_R.checkedButton()), 5)
        self.Enabling()

    def OutputCKControl(self):
        checked_buttons = '0b'
        for button in self.ui.OU_CK:
            if button.isChecked():
                checked_buttons += '1'
            else:
                checked_buttons += '0'
        self.format = int(checked_buttons, 2)
        self.formats = [self.format // 4, (self.format % 4) // 2, self.format % 2]
        self.Enabling()

    def AllButtonControl(self):
        self.DownloadContentControl()
        self.DownloadModeControl()
        self.TextFormulaControl()
        self.OutputRDControl()
        self.OutputCKControl()

    def GoptionControl(self, idx: str | int):
        if idx == 0:
            self.ui.flt_genre.setText(self.lang["BB_selectgenre"])
        else:
            self.ui.flt_genre.setText(idx)
        # noinspection PyTypeChecker
        self.bb_param[0] = idx
        self.render_book_bank(self.process_bw_list())

    def BoptionControl(self, idx):
        if idx == 0:
            self.ui.flt_bunko.setText(self.lang["BB_selectbunko"])
        else:
            self.ui.flt_bunko.setText(idx)
        # noinspection PyTypeChecker
        self.bb_param[1] = idx
        self.render_book_bank(self.process_bw_list())

    def convert_start(self):
        UI = self.ui
        converter_paras = [UI.COutput.text(), UI.CTitle.text(), UI.CWriter.text(), UI.CCover.text()]
        if ENABLE_PANDOC:
            convert2epub_pandoc(self.converter_goal,
                                UI.COutput.text(),
                                UI.CTitle.text(),
                                UI.CWriter.text(),
                                numname=-1,
                                cover=UI.CCover.text(),
                                description='')
            succeeded()
            return 
        convert_to_epub(self.converter_goal, *converter_paras)
        succeeded()

    def textformer(self, taskname):
        target = HFd(self.downloader.global_directory + '/' + taskname, force_update=True)
        if not self.downloader.docx_control:
            return 0

        if self.formats[1]:
            target.formfd(0)
            target.formepub(0)
        else:
            target.formfd()

        if self.formats[0]:
            target.formepub()

        if self.formats[2]:
            target.formazw3()

        return 0

    def select_directory_t(self, ask=True, directory=''):
        directory = QFileDialog.getExistingDirectory(
            self,
            self.lang['SELECT_DIRECTORY'],
            BANK_PATH,
        ) if ask else directory
        if directory:
            self.ui.unlock_button.setEnabled(not AUTO_UNLOCK_TEXTER)
            self.texter.formats = [0, 0, 0, 0, 0, 0]
            self.texter.set_target(HFd(directory))
            self.ui.HFolderInput.setText(directory)
            self.check_format(directory)

    def select_file_c(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            self.lang['SELECT_FILE'],
            "",
            self.lang['CV_filter_md']
        )

        if not file_path:
            return
        else:
            self.converter_goal = file_path
            self.ui.CInput.setText(file_path)
        if not AFCI:
            return
        auto_info = MainWindow.auto_fill(file_path)
        self.ui.COutput.setText(auto_info[0])
        self.ui.CTitle.setText(auto_info[1])
        self.ui.CWriter.setText(auto_info[2])
        self.ui.CCover.setText(auto_info[3])

    @staticmethod
    def auto_fill(path):
        paras = ['', '', '', '']
        outp = path.split('.')
        outp[-1] = 'epub'
        paras[0] = '.'.join(outp)

        dirs = path.split('/')
        filename = dirs[-1][:-5]
        paras[1] = filename
        if dirs[-2] == 'Slices' and (hmzfile := find_hmz('/'.join(dirs[:-2]))):
            vol = restore_from_default_name(path)
            hmzbook = read_hmz_par('/'.join(dirs[:-2]) + '/' + hmzfile)
            writer, allname = hmzbook.writer, hmzbook.allname
            paras[2] = writer
            if vol == 0:
                return paras
            else:
                vol -= 1
            paras[3] = get_cover_from('/'.join(dirs[:-2]) + '/' + allname[vol][0])
            if paras[3] == '':
                numname = hmzfile.split('.')[0]
                paras[3] = f'images/thumbnails/{numname}.jpg'
            return paras
        if filename != dirs[-2]:
            return paras
        if hmzfile := find_hmz('/'.join(dirs[:-1])):
            hmzbook = read_hmz_par('/'.join(dirs[:-1]) + '/' + hmzfile)
            writer, allname = hmzbook.writer, hmzbook.allname
            paras[2] = writer
            paras[3] = get_cover_from('/'.join(dirs[:-1]) + '/' + allname[0][0])
            if paras[3] == '':
                numname = hmzfile.split('.')[0]
                paras[3] = f'images/thumbnails/{numname}.jpg'
            return paras

        return paras

    def select_cover_c(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            self.lang['SELECT_FILE'],
            "",
            self.lang['CV_filter_image']
        )

        if file_path:
            self.ui.CCover.setText(file_path)

    def check_format(self, directory):
        hmz = find_hmz(directory)
        if not hmz:
            raise NotAHFolderError

        if not SHOW_FORMATED_FILE:
            return

        hmzfile = read_hmz_par(f'{directory}/{hmz}')
        name, allnet = hmzfile.name, hmzfile.allnet

        if ext(f'{directory}/{name}.docx'):
            self.texter.formets[ALLDOCX] = 1
        if ext(f'{directory}/{name}.epub'):
            self.texter.formets[ALLEPUB] = 1
        if ext(f'{directory}/{name}.azw3'):
            self.texter.formets[ALLAZW3] = 1
        if ext((vd := f'{directory}/Volume_docx')) and len(ldr(vd)) >= len(allnet):
            self.texter.formets[SEPDOCX] = 1
        if ext((ve := f'{directory}/Volume_epub')) and len(ldr(ve)) >= len(allnet):
            self.texter.formets[SEPEPUB] = 1
        if ext((va := f'{directory}/Volume_azw3')) and len(ldr(va)) >= len(allnet):
            self.texter.formets[SEPAZW3] = 1

        self.upd_button()

    def upd_button(self):
        for y, i in enumerate(self.buttonGroup):
            if self.texter.formets[y]:
                i.setEnabled(AUTO_UNLOCK_TEXTER or False)
                i.setChecked(True)
                continue
            i.setEnabled(True)
            i.setChecked(False)
        if AUTO_UNLOCK_TEXTER:
            self.ref_button()

    def ref_button(self):
        indicator = [i.isEnabled() and i.isChecked() for i in self.buttonGroup]
        if indicator[5]:
            self.buttonGroup[3].setChecked(True)
        if indicator[3]:
            self.buttonGroup[1].setChecked(True)
        if indicator[4]:
            self.buttonGroup[2].setChecked(True)
        if indicator[2]:
            self.buttonGroup[0].setChecked(True)
        indicator = [i.isEnabled() and i.isChecked() for i in self.buttonGroup]
        self.texter.indicator = indicator
        print(f'Formats for {self.texter.target.name if self.texter.target else 'Unknown'}')
        print('Docx: Series[{}], Volumes[{}];\n'
              'Epub: Series[{}], Volumes[{}];\n'
              'Azw3: Series[{}], Volumes[{}];'.format(*indicator), end='\n')

    def unlock_Texter_options(self):
        for i in self.buttonGroup:
            i.setEnabled(True)
        self.ref_button()
        self.ui.unlock_button.setEnabled(False)

    def resizeEvent(self, event):
        if not self.current_bank:
            return
        self.banktimer.start(RESIZE_DELAY)

    def tab_change_event(self, index):
        self.current_bank = False
        if self.ui.tabList[index] != 'BookBank' and self.ui.tabList[index] != 'NovelSearcher':
            self.ui.MainWindow.setMinimumSize(660, 380)
            self.ui.MainWindow.resize(660, 380)
            self.ui.tabWidget.resize(660, 380)
            self.ui.Exit.setHidden(False)
            self.ui.GLB_setting.setHidden(False)
            return
        self.ui.Exit.setHidden(True)
        self.ui.GLB_setting.setHidden(True)
        if self.ui.tabList[index] == 'NovelSearcher':
            self.ui.MainWindow.resize(1068, 640)
            self.ui.tabWidget.resize(1068, 640)
            return
        if self.ui.tabList[index] == 'BookBank':
            self.ui.MainWindow.setMinimumSize(1068, 640)
            self.ui.MainWindow.resize(*BANK_RESOLUTION)
            self.ui.tabWidget.resize(*BANK_RESOLUTION)
            self.render_bank_page()
            self.current_bank = True
            return

    def sr_edit_update(self):
        self.bb_param[3] = self.ui.flt_search.text()
        self.render_book_bank(self.process_bw_list())

    def downloadSingle(self, num=None):
        task = DownloadTask(num, *self.downloader.export_param()[1:-1])
        self.task_list.append((task.numname, task.hmzbook.name, 'DNLDER'))
        task.download()
        self.handleWarning(task.getWarning())
        self.textformer(task.hmzbook.name)
        succeeded()
        return 0

    def downloadMuti(self):
        with ThreadPoolExecutor(max_workers=1) as executor:
            futures = []
            for numnam in self.todolist.todolist_str:
                futures.append(executor.submit(self.start_task, self.downloadSingle, numnam))
            for i in futures:
                i.result()
        # print(self.lang['ALL_SUCCEED'])

    def downloadStart(self):
        numname = self.downloader.set_param(self.ui.NumnameInput.text(), 0)
        if not (numname or self.todolist.todolist_str):
            print('请输入数字编码或选择任务清单')
            return
        self.AllButtonControl()
        if numname and numname != '#Todo-List#':
            self.start_task(self.downloadSingle, numname)
        elif self.todolist.todolist_str:
            self.downloadMuti()

    def Enabling(self):
        if self.downloader.docx_control:
            self.ui.OU_3.setEnabled(True)
            self.ui.OU_4.setEnabled(True)
        else:
            self.ui.OU_3.setEnabled(False)
            self.ui.OU_3.setChecked(False)
            self.ui.OU_4.setEnabled(False)
            self.ui.OU_4.setChecked(False)
            self.format = 0
            self.formats = [0, 0, 0]

        if self.ui.OU_3.isChecked():
            self.ui.OU_5.setEnabled(True)
        else:
            self.ui.OU_5.setEnabled(False)
            self.ui.OU_5.setChecked(False)
            self.formats[2] = 0

    def set_connection(self):
        ui = self.ui
        ui.DC.buttonClicked.connect(self.DownloadContentControl)
        ui.DM.buttonClicked.connect(self.DownloadModeControl)
        ui.TF.buttonClicked.connect(self.TextFormulaControl)
        ui.OU_R.buttonClicked.connect(self.OutputRDControl)
        ui.OU_CK.buttonClicked.connect(self.OutputCKControl)
        ui.DirectoryCh.clicked.connect(self.downloader.select_global_directory)
        ui.TDList.clicked.connect(self.todolist.start)
        ui.StartB.clicked.connect(self.downloadStart)

        # ui.CheckUPD.clicked.connect(self.child_check.show)
        ui.TaskUPD.clicked.connect(self.render_task_list)

        ui.Exit.clicked.connect(exit)

        ui.StartB_2.clicked.connect(lambda: self.start_task(self.texter.textformer))
        for i in self.buttonGroup:
            i.clicked.connect(self.ref_button)
        ui.DirectoryChoose.clicked.connect(lambda: self.select_directory_t())

        ui.detailBT.clicked.connect(self.gnrt_ctask_d)
        ui.detailBT_t.clicked.connect(self.gnrt_ctask_t)

        ui.CoverChoose_c.clicked.connect(self.select_cover_c)
        ui.FileChoose_c.clicked.connect(self.select_file_c)
        ui.startbutton_c.clicked.connect(lambda: self.start_task(self.convert_start))

        ui.tabWidget.currentChanged.connect(self.tab_change_event)
        if ENABLE_BANK:
            self.set_bw_connection()

            ui.od_bank.lclicked.connect(
                lambda: ui.o_menu.exec(ui.od_bank.mapToGlobal(QPoint(0, ui.od_bank.height()))))
            ui.flt_bunko.lclicked.connect(
                lambda: ui.b_menu.exec(ui.flt_bunko.mapToGlobal(QPoint(0, ui.flt_bunko.height()))))
            ui.flt_genre.lclicked.connect(
                lambda: ui.g_menu.exec(ui.flt_genre.mapToGlobal(QPoint(0, ui.flt_genre.height()))))
            ui.flt_search.textChanged.connect(self.sr_edit_update)
            ui.refresh_bank.lclicked.connect(self.refresh_bw_list)

            ui.flt_liked.lclicked.connect(lambda: self.handleFltLiked(0))
            ui.flt_liked.rclicked.connect(lambda: self.handleFltLiked(1))

            scr_bar = ui.BBScroll.verticalScrollBar()
            scr_bar.valueChanged.connect(lambda: self.init_bwlist(scr_bar.value()))

        if ENABLE_ISF:
            ui.sr_start.clicked.connect(
                lambda: self.start_task(searchimg, ui.sr_numname_input.text(), goal_folder=self.isfer.goal,
                                        html_num=int(ui.sr_hm_input.text())))
            ui.get_goal.clicked.connect(self.auto_fill_isfer)
            ui.get_dir.clicked.connect(lambda: self.auto_fill_isfer(True))
            ui.sr_select_book.clicked.connect(self.isf_book_select)
            ui.sr_hmzvol.clicked.connect(self.isfer.show_child)

        if AWW:
            self.showWarning.connect(lambda warning: self.showWarningWindow(warning))

        ui.none_sr.lclicked.connect(self.init_bankFrame)
        ui.GLB_setting.clicked.connect(self.uiConfig.show)

        ui.export_btn.clicked.connect(self.setExportMode)
        ui.start_export.lclicked.connect(self.handleExport)
        ui.start_delete.lclicked.connect(self.handleDelete)

        ui.regenerate_bank.lclicked.connect(lambda: self.handleWarning('RESETBANK'))
        self.resetBank.connect(generate_book_bank)
        ui.import_btn.clicked.connect(self.handleImport)

        ui.unlock_button.clicked.connect(self.unlock_Texter_options)

        if ENABLE_CLOUD_SYNC:
            self.set_cloud_cnct()

    def set_bw_connection(self, init=True, new_bw: list = None):
        if not ENABLE_BANK:
            return
        for i in self.g_opt[1:]:
            i.triggered.connect(lambda checked, action=i: self.GoptionControl(action.text()))
        for i in self.b_opt[1:]:
            i.triggered.connect(lambda checked, action=i: self.BoptionControl(action.text()))

        self.g_opt[0].triggered.connect(lambda: self.GoptionControl(0))
        self.b_opt[0].triggered.connect(lambda: self.BoptionControl(0))
        for i in self.bw_list if new_bw is None else new_bw:
            i.detailmd.lclicked.connect(lambda bookwidget=i: self.jump_to_texter(bookwidget))
            i.updatebt.lclicked.connect(lambda bk=i: self.check_update_as(bk))
        if init:
            self.ui.order_arrow.clicked.connect(self.handleODArrow)
            for i in self.ui.o_actions:
                i.triggered.connect(lambda checked, action=i: self.OoptionControl(action.text()))

    def set_cloud_cnct(self):
        ui = self.ui
        ui.cs_test_btn.clicked.connect(self._test_cloud_sync)
        ui.cs_upload_btn.clicked.connect(self._on_cloud_sync_upload)
        ui.cs_download_btn.clicked.connect(self._on_cloud_sync_download)

    def _test_cloud_sync(self):
        host = self.ui.cs_host_input.text().strip()
        port_str = self.ui.cs_port_input.text().strip()
        username = self.ui.cs_user_input.text().strip()
        password = self.ui.cs_pass_input.text()

        if not host:
            QMessageBox.warning(self, self.lang['CLOUD_STATUS_ERROR'],
                                self.lang['CLOUD_ERR_EMPTY_HOST'])
            return

        try:
            port = int(port_str) if port_str else 21
        except ValueError:
            port = 21

        self.ui.cs_status.setText(self.lang['CLOUD_STATUS_CONNECTING'])
        self.ui.cs_test_btn.setEnabled(False)
        self.ui.cs_upload_btn.setEnabled(False)
        self.ui.cs_download_btn.setEnabled(False)

        self._sync_worker = FtpWorker(self.ftp_sync, 'test', (host, port, username, password))
        self._sync_thread = QThread()
        self._sync_worker.moveToThread(self._sync_thread)
        self._sync_thread.started.connect(self._sync_worker.run)
        self._sync_worker.finished.connect(lambda msg: self._done_ftp_test(True, msg, host, port, username, password))
        self._sync_worker.error.connect(lambda msg: self._done_ftp_test(False, msg, host, port, username, password))
        self._sync_worker.finished.connect(self._sync_thread.quit)
        self._sync_worker.error.connect(self._sync_thread.quit)
        self._sync_worker.finished.connect(self._sync_worker.deleteLater)
        self._sync_worker.error.connect(self._sync_worker.deleteLater)
        self._sync_thread.finished.connect(self._sync_thread.deleteLater)
        self._sync_thread.start()

    def _done_ftp_test(self, success: bool, message: str,
                       host: str, port: int, username: str, password: str):
        self.ui.cs_test_btn.setEnabled(True)
        self.ui.cs_upload_btn.setEnabled(True)
        self.ui.cs_download_btn.setEnabled(True)

        if success:
            self.ui.cs_status.setText(self.lang['CLOUD_STATUS_CONNECTED'])
            cfg = CONFIG
            cfg['FTP_HOST'] = host
            cfg['FTP_PORT'] = port
            cfg['FTP_USERNAME'] = username
            cfg['FTP_PASSWORD'] = password
            cfg['ENABLE_CLOUD_SYNC'] = True
            mgs(cfg)
        else:
            self.ui.cs_status.setText(
                f"{self.lang['CLOUD_STATUS_FAILED']}: {message}")
            QMessageBox.critical(self, self.lang['CLOUD_STATUS_ERROR'], message)

    def _on_cloud_sync_upload(self):
        if not ENABLE_CLOUD_SYNC:
            return

        if not ext('bank.json'):
            QMessageBox.warning(self, self.lang['CLOUD_STATUS_ERROR'],
                                self.lang['CLOUD_ERR_BANK_NOT_FOUND'])
            return

        host = self.ui.cs_host_input.text().strip()
        port = int(self.ui.cs_port_input.text().strip() or '21')
        username = self.ui.cs_user_input.text().strip()
        password = self.ui.cs_pass_input.text()

        self.ui.cs_status.setText(self.lang['CLOUD_STATUS_UPLOADING'])
        self.ui.cs_upload_btn.setEnabled(False)
        self.ui.cs_download_btn.setEnabled(False)

        self._sync_worker = FtpWorker(self.ftp_sync, 'upload', (host, port, username, password))
        self._sync_thread = QThread()
        self._sync_worker.moveToThread(self._sync_thread)
        self._sync_thread.started.connect(self._sync_worker.run)
        self._sync_worker.finished.connect(self._on_ftp_upload_done)
        self._sync_worker.error.connect(lambda msg: self._on_ftp_generic_error(msg))
        self._sync_worker.finished.connect(self._sync_thread.quit)
        self._sync_worker.error.connect(self._sync_thread.quit)
        self._sync_worker.finished.connect(self._sync_worker.deleteLater)
        self._sync_worker.error.connect(self._sync_worker.deleteLater)
        self._sync_thread.finished.connect(self._sync_thread.deleteLater)
        self._sync_thread.start()

    def _on_ftp_upload_done(self):
        self.ui.cs_status.setText(self.lang['CLOUD_STATUS_UPLOADED'])
        self.ui.cs_upload_btn.setEnabled(True)
        self.ui.cs_download_btn.setEnabled(True)

    def _on_cloud_sync_download(self):
        if not ENABLE_CLOUD_SYNC:
            return

        host = self.ui.cs_host_input.text().strip()
        port = int(self.ui.cs_port_input.text().strip() or '21')
        username = self.ui.cs_user_input.text().strip()
        password = self.ui.cs_pass_input.text()

        self.ui.cs_status.setText(self.lang['CLOUD_STATUS_DOWNLOADING'])
        self.ui.cs_upload_btn.setEnabled(False)
        self.ui.cs_download_btn.setEnabled(False)

        self._sync_worker = FtpWorker(self.ftp_sync, 'download', (host, port, username, password))
        self._sync_thread = QThread()
        self._sync_worker.moveToThread(self._sync_thread)
        self._sync_thread.started.connect(self._sync_worker.run)
        self._sync_worker.bank_downloaded.connect(self._done_ftp_download)
        self._sync_worker.error.connect(lambda msg: self._on_ftp_generic_error(msg))
        self._sync_worker.bank_downloaded.connect(self._sync_thread.quit)
        self._sync_worker.error.connect(self._sync_thread.quit)
        self._sync_worker.bank_downloaded.connect(self._sync_worker.deleteLater)
        self._sync_worker.error.connect(self._sync_worker.deleteLater)
        self._sync_thread.finished.connect(self._sync_thread.deleteLater)
        self._sync_thread.start()

    def _on_ftp_generic_error(self, msg: str):
        self.ui.cs_status.setText(f"{self.lang['CLOUD_STATUS_ERROR']}: {msg}")
        self.ui.cs_upload_btn.setEnabled(True)
        self.ui.cs_download_btn.setEnabled(True)
        QMessageBox.critical(self, self.lang['CLOUD_STATUS_ERROR'], msg)

    def _done_ftp_download(self, data: bytes):
        try:
            new_bank_data = json.loads(data)
        except json.JSONDecodeError:
            self.ui.cs_status.setText(self.lang['CLOUD_ERR_INVALID_JSON'])
            self.ui.cs_upload_btn.setEnabled(True)
            self.ui.cs_download_btn.setEnabled(True)
            QMessageBox.critical(self, self.lang['CLOUD_STATUS_ERROR'], self.lang['CLOUD_ERR_INVALID_JSON'])
            return

        new_bank_data = [BankedBook(**i) for i in new_bank_data]
        old_bank = []
        if ext('bank.json'):
            old_bank = read_bank_file()
            if self.ui.cs_backup_cb.isChecked():
                copy2('bank.json', f'bank.backup')
                self.ui.cs_status.setText(f"{self.lang['CLOUD_BACKUP_CREATED']}: bank.backup")

        added, removed = compare_banks(old_bank, new_bank_data)

        if removed:
            if self.ui.cs_delete_cb.isChecked():
                self.ui.cs_status.setText(self.lang['CLOUD_N_BOOKS_REMOVED'].format(len(removed)))
                for book in removed:
                    delete_book_files(book)
                    remove_from_bank(book.numname)
            else:
                new_bank_data += removed
                self.ui.cs_status.setText(self.lang['CLOUD_BOOKS_MERGED'].format(len(removed)))

        save_as_bank(new_bank_data)

        if added:
            self.ui.cs_status.setText(self.lang['CLOUD_N_BOOKS_ADDED'].format(len(added)))
            for book_dict in added:
                self.start_task(self.downloadSingle, book_dict['numname'])

        if ENABLE_BANK:
            self.refresh_bw_list()

        self.ui.cs_upload_btn.setEnabled(True)
        self.ui.cs_download_btn.setEnabled(True)
        self.ui.cs_status.setText(self.lang['CLOUD_STATUS_DOWNLOADED'])

    @staticmethod
    def check_update(bankinfo: BankedBook):
        """
        :param bankinfo:
        :return:
        """
        current_hmz = read_hmz_par(f'{bankinfo.directory}/{bankinfo.name}/{bankinfo.numname}.hmz')
        current_allnet = current_hmz.allnet
        updated_alllist = get_alllist(bankinfo.numname, 'all')
        updated_allnet = updated_alllist[0]
        current_dict = {i[0]: i[1:] for i in current_allnet}
        updated_dict = {i[0]: i[1:] for i in updated_allnet}
        additions = []
        modifications = []
        for i in updated_dict.keys():
            if current_dict.get(i) is None:
                additions.append(i)
                continue
            if current_dict.get(i) != updated_dict.get(i):
                modifications.append(i)
                continue
        if not additions and not modifications:
            return False
        return additions, modifications, updated_alllist

    def gnrt_ctask_d(self):
        numname = self.downloader.set_param(self.ui.NumnameInput.text(), 0)
        if not numname:
            return

        task = DownloadTask(numname=numname)
        cpnames = [i[0] for i in task.hmzbook.allname]

        chapter = [task.hmzbook.name, get_img(numname, iis=True)] + cpnames
        self.child_detail = DetailedWindow(chapter, bankinfo=None)  # No Bankinfo needed.
        self.child_detail.startFBT.setText(self.lang['DL_deatiled_download'])
        self.child_detail.nameIP.setHidden(True)
        self.child_detail.text1.setHidden(True)
        self.child_detail.startFBT.clicked.connect(lambda: self.start_task(self.dlslice_d, numname))
        self.child_detail.show()

    def gnrt_ctask_t(self):
        path = self.ui.HFolderInput.text()
        if not path:
            print('Empty Path! Please Enter a Path.')
            return 112
        hmz = find_hmz(path)

        if hmz == 0:
            print('Not A HFolder! Please Enter a Available Path.')
            return 113

        numname = hmz.split('.')[0] if hmz else ''
        hmzbook = read_hmz_par(f'{path}/{hmz}')
        name, writer, allnet = hmzbook.name, hmzbook.writer, hmzbook.allnet
        cpnames = [i[0] for i in allnet]

        chapter = [name, get_img(numname)] + cpnames
        self.texter.child_detail = DetailedWindow(chapter, bankinfo=None)  # No Bankinfo needed.
        self.texter.child_detail.startFBT.clicked.connect(lambda: self.start_task(self.texter.formslice))
        self.texter.child_detail.show()
        return 0

    def dlslice_d(self, num):
        slice_ind = self.child_detail.get_novel_state()
        self.AllButtonControl()
        task = DownloadTask(num, *self.downloader.export_param()[1:-1])
        task.downloadslice(slice_ind)
        self.handleWarning(task.getWarning())
        succeeded()

    def render_book_bank(self, bw_list=None, render_param=None):
        if not ENABLE_BANK:
            return
        global RENDER_X, RENDER_Y

        self.ui.none_sr.setHidden(True)

        if bw_list is None:
            bw_list = self.bw_list
        elif not bw_list:
            self.ui.none_sr.setHidden(False)

        if render_param is None:
            rx, ry = RENDER_X, RENDER_Y
        else:
            rx, ry = render_param
            RENDER_X = rx
            RENDER_Y = ry

        height = (len(bw_list) + rx - 1) // rx
        self.bank_grid.widgetList = bw_list
        self.bank_grid.setFixedSize(347 * rx, 170 * height)

        for i in self.bw_list:
            i.hide()

        first_row = max(0, self.ui.BBScroll.verticalScrollBar().value() // 170)
        self.place_bank_widgets(bw_list, first_row, first_row + ry + RENDER_RANGE, rx)

    def place_bank_widgets(self, bw_list, first_row: int, last_row: int, rx: int = None):
        """Parent, position and initialise the rows that can currently be seen."""
        if rx is None:
            rx = RENDER_X
        start = max(0, first_row) * rx
        end = min(len(bw_list), max(0, last_row) * rx)
        for index in range(start, end):
            widget = bw_list[index]
            if widget.parent() is not self.bank_grid:
                widget.setParent(self.bank_grid)
            widget.move((index % rx) * 347, (index // rx) * 170)
            widget.show()
            widget.Initialize()

    def process_bw_list(self) -> list:
        bw_list = self.bw_list
        genre, bunko, cons, srkey = self.bb_param
        liked = self.bb_liked

        if liked > 0:
            bw_list = flb(liked, bw_list)
        bw_list = ftb((3, bunko), bw_list)
        bw_list = ftb((4, genre), bw_list)

        bw_list = srb(srkey, bw_list)

        cons = tuple(cons)
        return odb(cons, bw_list)

    def init_bankFrame(self):
        if not ENABLE_BANK:
            return
        self.bb_param = ['', '', [1, 1], '']
        self.bb_liked = 0
        self.ui.flt_liked.setPixmap(cached_pixmap("images/heart_h.png", (28, 28)))
        self.ui.order_arrow.setPixmap(self.DAR)
        self.ui.flt_search.setText('')
        self.ui.od_bank.setFocus()
        self.ui.od_bank.setText(self.lang['BB_od_bank_init'])
        self.ui.flt_genre.setText(self.lang["BB_selectgenre"])
        self.ui.flt_bunko.setText(self.lang["BB_selectbunko"])
        self.render_book_bank()

    def init_bwlist(self, y_pos: int):
        if not ENABLE_BANK:
            return
        bw_list = self.bank_grid.widgetList
        if not bw_list:
            return
        first_row = max(0, y_pos // 170)
        self.place_bank_widgets(bw_list, first_row, first_row + RENDER_Y + RENDER_RANGE)

    def refresh_bw_list(self):
        bb_info = get_all_info()
        bank = read_bank_file()
        curr_bank = [i.bankinfo for i in self.bw_list]
        # Membership in a list of books is O(n); hash sets keep the refreshes linear.
        bank_set = set(bank)
        curr_set = set(curr_bank)
        update_hmzfiles()

        self.ui.g_menu.clear()
        self.ui.b_menu.clear()
        self.g_opt = [self.ui.g_menu.addAction('全部')]
        self.b_opt = [self.ui.b_menu.addAction('全部')]
        self.g_opt += [self.ui.g_menu.addAction(i) for i in bb_info[0]]
        self.b_opt += [self.ui.b_menu.addAction(i) for i in bb_info[1]]

        stale_indices = [y for y, i in enumerate(curr_bank) if i not in bank_set]
        for y in reversed(stale_indices):
            self.bw_list[y].setHidden(True)
            self.bw_list[y].deleteLater()
            self.bw_list.pop(y)

        new_bw = []
        for i in bank:
            if i not in curr_set:
                bw_new = BkWt(bankinfo=i)
                new_bw.append(bw_new)
                self.bw_list.append(bw_new)
        for bw in self.bw_list:
            if bw.bankinfo in bank_set:
                path = f'{bw.bankinfo.directory}/{bw.bankinfo.name}/{bw.bankinfo.numname}.hmz'
                hmzfi = read_hmz_par(path)
                bw.update_hmzinfo(hmzfi)
        self.render_book_bank(self.process_bw_list())
        self.set_bw_connection(init=False, new_bw=new_bw)

    def jump_to_texter(self, bookWidget: BkWt):
        self.select_directory_t(ask=False, directory=bookWidget.getAddress())
        self.ui.tabWidget.setCurrentIndex(1)

    # noinspection PyUnresolvedReferences
    def check_update_as(self, bookWidget: BkWt):
        num_name = bookWidget.bankinfo.numname, bookWidget.bankinfo.name
        result = self.check_update(bookWidget.bankinfo)
        output = bookWidget.update_result
        if not result:
            output.setText(self.lang['BW_no'])
            output.setStyleSheet('color: red')
            bookWidget.setLastCheck()
            return
        output.setText(self.lang['BW_yes'])
        output.setStyleSheet('color: green')
        bookWidget.update_info.setHidden(True)
        simup = bookWidget.simple_update
        showup = bookWidget.show_update_window
        simup.setHidden(False)
        showup.setHidden(False)
        update_window = UpdateWindow(num_name=num_name, parent=None, additions=result[0], modifications=result[1])
        showup.clicked.connect(update_window.show)
        update_window.bt.clicked.connect(
            lambda: self.start_task(
                DownloadTask(numname='-1', update=num_name).download_volumes_from_allnet,
                *MainWindow.getAllLists(update_window.getAllDownloads(), result[2])
            )
        )
        simup.clicked.connect(
            lambda: self.start_task(
                DownloadTask(numname='-1', update=num_name).download_volumes_from_allnet,
                *MainWindow.getAllLists(result[0] + result[1], result[2])
            )
        )
        bookWidget.setLastCheck()

    @staticmethod
    def getAllLists(vols, alllists):
        return [i for i in alllists[0] if i[0] in vols], [i for i in alllists[1] if i[0] in vols]

    def handleWarning(self, warning):
        if not AWW:
            return None
        if not warning:
            return 0
        self.showWarning.emit(warning)
        return None

    def showWarningWindow(self, warning):
        if warning == 'ADDBANK':
            self.warningWindow = QMessageBox()
            self.warningWindow.setModal(True)
            self.warningWindow.setWindowTitle(self.lang['WARN_ADDBANK_TITLE'])
            self.warningWindow.setIcon(QMessageBox.Icon.Warning)
            self.warningWindow.setText(self.lang['WARN_ADDBANK_TEXT'])
            self.warningWindow.setInformativeText(self.lang['WARN_ADDBANK_INFO'])
            btn_clean = self.warningWindow.addButton(self.lang['WARN_OK'], QMessageBox.ButtonRole.AcceptRole)

            self.warningWindow.show()
            clicked_button = self.warningWindow.clickedButton()
            return 0 if clicked_button == btn_clean else 1

        if warning == 'COPYRIGHT':
            self.warningWindow = QMessageBox()
            self.warningWindow.setParent(self)
            self.warningWindow.setModal(False)
            self.warningWindow.setWindowTitle(self.lang['WARN_COPYRIGHT_TITLE'])
            self.warningWindow.setIcon(QMessageBox.Icon.Warning)
            self.warningWindow.setText(self.lang['WARN_COPYRIGHT_TEXT'])
            self.warningWindow.setInformativeText(self.lang['WARN_COPYRIGHT_INFO'])
            btn_clean = self.warningWindow.addButton(self.lang['WARN_OK'], QMessageBox.ButtonRole.AcceptRole)

            self.warningWindow.show()
            clicked_button = self.warningWindow.clickedButton()
            return 0 if clicked_button == btn_clean else 1

        if warning == 'RESETBANK':
            self.warningWindow = QMessageBox()
            # self.warningWindow.setParent(self)
            self.warningWindow.setModal(True)
            self.warningWindow.setWindowTitle(self.lang['WARN_RESET_TITLE'])
            self.warningWindow.setIcon(QMessageBox.Icon.Warning)
            self.warningWindow.setText(self.lang['WARN_RESET_TEXT'])
            self.warningWindow.setInformativeText(self.lang['WARN_RESET_INFO'])
            btn_clean = self.warningWindow.addButton(self.lang['WARN_YES'], QMessageBox.ButtonRole.AcceptRole)
            self.warningWindow.addButton(self.lang['WARN_NO'], QMessageBox.ButtonRole.RejectRole)

            self.warningWindow.exec()
            clicked_button = self.warningWindow.clickedButton()
            if clicked_button == btn_clean:
                print(1)
                self.resetBank.emit()
                return 1
            else:
                return 0

        return 0

    def handleFltLiked(self, neg: bool | int):
        flt_l = self.ui.flt_liked
        if neg:
            self.bb_liked -= 1
        else:
            self.bb_liked += 1
        if self.bb_liked > 2:
            self.bb_liked = 0
        if self.bb_liked < 0:
            self.bb_liked = 2

        if self.bb_liked == 0:
            flt_l.setPixmap(cached_pixmap("images/heart_h.png", (28, 28)))
        if self.bb_liked == 1:
            flt_l.setPixmap(cached_pixmap("images/heart_f.png", (28, 28)))
        if self.bb_liked == 2:
            flt_l.setPixmap(cached_pixmap("images/heart_e.png", (28, 28)))

        self.render_book_bank(self.process_bw_list())

    def setExportMode(self):
        checked = self.ui.export_btn.isChecked()
        self.ui.start_export.setHidden(not checked)
        self.ui.start_delete.setHidden(not checked)
        self.ui.start_delete.resize(self.ui.start_delete.sizeHint())
        if not checked:
            self._delete_pending = False
            self.ui.start_delete.setText(self.lang['BB_Delete'])
            self.ui.start_delete.setStyleSheet("QLabel { color: black; } QLabel:hover { color: blue; }")
        for i in self.bw_list:
            i.setExport(checked)

    def handleExport(self):
        for i in self.bw_list:
            if i.set_to_exported:
                save_as_rmz(1, i.bankinfo, RMZ_EXPORT_PATH, RMZ_FILENAME_FORMAT)
        succeeded('All RMZ exported!')

    def handleDelete(self):
        if not self._delete_pending:
            self._delete_pending = True
            self.ui.start_delete.setText(self.lang['BB_ConfirmDelete'])
            self.ui.start_delete.setStyleSheet("QLabel { color: magenta; } QLabel:hover { color: red; }")
            self.ui.start_delete.resize(self.ui.start_delete.sizeHint())
            return

        for i in self.bw_list:
            if i.set_to_exported:
                delete_book_files(i.bankinfo)
                remove_from_bank(i.bankinfo.numname)
        self._delete_pending = False
        self.refresh_bw_list()
        self.ui.export_btn.setChecked(False)
        self.setExportMode()

    # noinspection PyUnresolvedReferences
    def handleSingleImport(self, filename):
        rmzfile, _type = read_from_rmz(filename)
        if _type == 1:
            rmzfile: dict
            bankfile = BankedBook(**rmzfile)
            for i in self.bw_list:
                if i.bankinfo == bankfile:
                    thisbw = i
                    break
            else:
                print(f'Book(number: {rmzfile[0]}; name: {rmzfile[1]}) not found. Please download first.')
                return
            resultp = thisbw.checkPRG(bankfile.lux.prg)
            resultr = thisbw.checkRTG(bankfile.lux.rtg)
            if (resultp != 1 and resultp != 0) or (resultr != 1 and resultr != 0):
                old_info = thisbw.bankinfo
                self.import_window.initData(rmz=[bankfile.numname, bankfile.name, bankfile.lux],
                                            hmzinfo=read_hmz_par(f'{old_info.directory}/'
                                                                 f'{old_info.name}/{old_info.numname}.hmz'))
                self.import_window.exec()
                self.import_window.rtg_save.connect(thisbw.checkRTG)
                self.import_window.prg_save.connect(thisbw.checkPRG)

    def handleImport(self):
        files, _ = QFileDialog.getOpenFileNames(
            self,
            self.lang['choose_RMZ'],
            f"{RMZ_EXPORT_PATH}",
            self.lang['RMZ_filter']
        )

        if files:
            prg = TProgressBar(len(files), 30, 'FM')
            for y, filename in enumerate(files, 1):
                prg.next()
                self.import_window = RmzImportWindow()
                self.handleSingleImport(filename)

    def handleODArrow(self):
        arrow = self.ui.order_arrow
        self.bb_param[2][1] = 1 - self.bb_param[2][1]
        arrow.setPixmap(self.DAR if self.bb_param[2][1] else self.UAR)

        self.render_book_bank(self.process_bw_list())

    def OoptionControl(self, text):
        cons = self.bb_param[2]
        self.ui.od_bank.setText(text)
        if text == self.lang['BB_od_name']:
            cons[0] = 1
        if text == self.lang['BB_od_numname']:
            cons[0] = 0
        if text == self.lang['BB_od_rating']:
            cons[0] = -1
        if text == self.lang['BB_od_addtime']:
            cons[0] = 2

        self.bb_param[2] = cons

        self.render_book_bank(self.process_bw_list())

    def render_task_list(self):
        self.task_window.form_task_widget(self.task_list)
        self.task_window.refresh_list()
        self.task_window.show()

    def auto_fill_isfer(self, only_dir=False, offer_path: str | bool = False):
        if not ENABLE_ISF:
            return
        if only_dir:
            self.isfer.select_dl_directory()
            self.ui.sr_dir_input.setText(self.isfer.goal)
        self.isfer.select_goal_directory(offer_path)
        self.ui.sr_hm_input.setText(self.isfer.html_num)
        self.ui.sr_numname_input.setText(self.isfer.numname)
        self.ui.sr_dir_input.setText(self.isfer.goal)

    def isf_book_select(self):
        directory = QFileDialog.getExistingDirectory(
            self,
            self.lang['SELECT_DIRECTORY'],
            BANK_PATH,
        )
        if directory:
            self.isfer.set_target(HFd(directory))
        self.ui.sr_hmzvol.setHidden(not bool(self.isfer.target_hf))
        self.isfer.isf_hmzvol_selectr()
        isftarget = self.isfer.target_hf
        self.isfer.child.startFBT.clicked.connect(lambda: self.auto_fill_isfer(
            offer_path=f'{isftarget.folder}/{isftarget.allname[self.isfer.child.int_emission][0]}'))


def timetest(func, *args, **kwargs):
    app = QApplication(argv)
    a = pfc()
    func(*args, **kwargs)
    b = pfc()
    print(f'{b - a:2f} seconds used to activate.')
    exit(app.exec())


def activate():
    window = MainWindow()
    window.show()
    window.set_connection()


if __name__ == "__main__":
    timetest(activate)
