from __future__ import annotations

import configparser
import ctypes
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from PyQt5.QtCore import QRect, QSettings, QSize, Qt
from PyQt5.QtGui import QCloseEvent, QIcon, QKeySequence
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QShortcut,
    QSizePolicy,
    QSpacerItem,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

if sys.platform == "win32":
    from PyQt5 import sip
    from PyQt5.QtWinExtras import QtWin


APP_NAME = "文件夹图标修改器"


def resource_path(relative_path: str) -> Path:
    base_path = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base_path / relative_path
SUPPORTED_ICON_FILES = "图标资源 (*.ico *.exe *.dll);;图标文件 (*.ico);;程序和库 (*.exe *.dll)"
FILE_ATTRIBUTE_READONLY = 0x00000001
FILE_ATTRIBUTE_HIDDEN = 0x00000002
FILE_ATTRIBUTE_SYSTEM = 0x00000004
FILE_ATTRIBUTE_NORMAL = 0x00000080
INVALID_FILE_ATTRIBUTES = 0xFFFFFFFF
SHCNE_UPDATEITEM = 0x00002000
SHCNE_UPDATEDIR = 0x00001000
SHCNE_ATTRIBUTES = 0x00000800
SHCNE_ASSOCCHANGED = 0x08000000
SHCNF_PATHW = 0x0005
SHCNF_FLUSH = 0x1000
FCS_WRITE = 0x00000003
FCSM_ICONFILE = 0x00000010


@dataclass(frozen=True)
class IconReference:
    path: str
    index: int
    icon: QIcon

    @property
    def key(self) -> tuple[str, int]:
        return os.path.normcase(os.path.abspath(self.path)), self.index


class SHFOLDERCUSTOMSETTINGS(ctypes.Structure):
    """Structure used by the Windows Explorer folder settings API."""

    _fields_ = [
        ("dwSize", ctypes.c_uint32),
        ("dwMask", ctypes.c_uint32),
        ("pvid", ctypes.c_void_p),
        ("pszWebViewTemplate", ctypes.c_wchar_p),
        ("cchWebViewTemplate", ctypes.c_uint32),
        ("pszWebViewTemplateVersion", ctypes.c_wchar_p),
        ("pszInfoTip", ctypes.c_wchar_p),
        ("cchInfoTip", ctypes.c_uint32),
        ("pclsid", ctypes.c_void_p),
        ("dwFlags", ctypes.c_uint32),
        ("pszIconFile", ctypes.c_wchar_p),
        ("cchIconFile", ctypes.c_uint32),
        ("iIconIndex", ctypes.c_int),
        ("pszLogo", ctypes.c_wchar_p),
        ("cchLogo", ctypes.c_uint32),
    ]


def windows_path(path: str) -> str:
    return os.path.normpath(os.path.expandvars(os.path.expanduser(path.strip().strip('"'))))


class WindowsIconExtractor:
    """Read the icon groups exposed by ICO, EXE and DLL files."""

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise RuntimeError("This program can only run on Windows.")
        self._extract_icon_ex = getattr(getattr(ctypes.windll, "shell32"), "ExtractIconExW")
        self._destroy_icon = getattr(getattr(ctypes.windll, "user32"), "DestroyIcon")
        self._extract_icon_ex.argtypes = [
            ctypes.c_wchar_p,
            ctypes.c_int,
            getattr(ctypes, "POINTER")(ctypes.c_void_p),
            getattr(ctypes, "POINTER")(ctypes.c_void_p),
            ctypes.c_uint,
        ]
        self._extract_icon_ex.restype = ctypes.c_uint
        self._destroy_icon.argtypes = [ctypes.c_void_p]
        self._destroy_icon.restype = ctypes.c_bool

    def count(self, path: str) -> int:
        return int(self._extract_icon_ex(path, -1, None, None, 0))

    def extract(self, path: str, indices: Iterable[int] | None = None) -> list[IconReference]:
        path = windows_path(path)
        if not os.path.isfile(path):
            raise FileNotFoundError(f"找不到文件：\n{path}")
        if Path(path).suffix.lower() not in {".ico", ".exe", ".dll"}:
            raise ValueError("Please select an .ico, .exe, or .dll file.")

        total = self.count(path)
        if total <= 0:
            # Some standalone ICO files are opened more reliably by Qt.
            if Path(path).suffix.lower() == ".ico":
                icon = QIcon(path)
                if not icon.isNull():
                    return [IconReference(path, 0, icon)]
            return []

        requested = list(range(min(total, 1024))) if indices is None else list(indices)
        references: list[IconReference] = []
        for index in requested:
            if index < 0 or index >= total:
                continue
            large = ctypes.c_void_p()
            small = ctypes.c_void_p()
            extracted = self._extract_icon_ex(
                path, index, ctypes.byref(large), ctypes.byref(small), 1
            )
            handle = large.value or small.value
            try:
                if extracted and handle:
                    pixmap = getattr(QtWin, "fromHICON")(sip.voidptr(handle))
                    if not pixmap.isNull():
                        references.append(IconReference(path, index, QIcon(pixmap)))
            finally:
                if large.value:
                    self._destroy_icon(large)
                if small.value and small.value != large.value:
                    self._destroy_icon(small)
        return references


def read_ini(path: Path) -> configparser.RawConfigParser:
    if not path.exists():
        parser = configparser.RawConfigParser(interpolation=None, strict=False)
        parser.optionxform = str
        return parser

    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings = ("utf-16",)
    elif raw.startswith(b"\xef\xbb\xbf"):
        encodings = ("utf-8-sig",)
    else:
        encodings = ("utf-8", "mbcs")
    last_error: Exception | None = None
    for encoding in encodings:
        parser = configparser.RawConfigParser(interpolation=None, strict=False)
        parser.optionxform = str
        try:
            parser.read_string(raw.decode(encoding))
            return parser
        except (UnicodeError, configparser.Error) as error:
            last_error = error
    raise ValueError("Unable to read the existing desktop.ini file.") from last_error


def get_file_attributes(path: Path) -> int:
    get_attributes = getattr(ctypes.windll.kernel32, "GetFileAttributesW")
    get_attributes.argtypes = [ctypes.c_wchar_p]
    get_attributes.restype = ctypes.c_uint32
    return int(get_attributes(str(path)))


def set_file_attributes(path: Path, attributes: int) -> None:
    set_attributes = getattr(ctypes.windll.kernel32, "SetFileAttributesW")
    set_attributes.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32]
    set_attributes.restype = ctypes.c_bool
    if not set_attributes(str(path), attributes):
        raise ctypes.WinError()


def refresh_explorer(folder: Path) -> None:
    notify = getattr(ctypes.windll.shell32, "SHChangeNotify")
    notify.argtypes = [
        ctypes.c_long,
        ctypes.c_uint,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    notify.restype = None
    flags = SHCNF_PATHW | SHCNF_FLUSH
    folder_path = ctypes.c_wchar_p(str(folder))
    ini_path = ctypes.c_wchar_p(str(folder / "desktop.ini"))
    parent_path = ctypes.c_wchar_p(str(folder.parent))
    notify(SHCNE_UPDATEITEM, flags, ctypes.cast(ini_path, ctypes.c_void_p), None)
    notify(SHCNE_UPDATEITEM, flags, ctypes.cast(folder_path, ctypes.c_void_p), None)
    notify(SHCNE_ATTRIBUTES, flags, ctypes.cast(folder_path, ctypes.c_void_p), None)
    notify(SHCNE_UPDATEDIR, flags, ctypes.cast(folder_path, ctypes.c_void_p), None)
    notify(SHCNE_UPDATEDIR, flags, ctypes.cast(parent_path, ctypes.c_void_p), None)
    notify(SHCNE_ASSOCCHANGED, 0, None, None)


def apply_folder_icon_with_shell_api(folder: Path, reference: IconReference) -> None:
    """Apply the icon through Explorer's supported folder-customization API."""
    ini_path = folder / "desktop.ini"
    icon_path = str(Path(reference.path).resolve())
    icon_buffer = ctypes.create_unicode_buffer(icon_path)
    settings = SHFOLDERCUSTOMSETTINGS()
    settings.dwSize = ctypes.sizeof(SHFOLDERCUSTOMSETTINGS)
    settings.dwMask = FCSM_ICONFILE
    settings.pszIconFile = ctypes.cast(icon_buffer, ctypes.c_wchar_p)
    settings.cchIconFile = len(icon_path) + 1
    settings.iIconIndex = reference.index

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    set_settings = shell32.SHGetSetFolderCustomSettings
    set_settings.argtypes = [
        getattr(ctypes, "POINTER")(SHFOLDERCUSTOMSETTINGS),
        ctypes.c_wchar_p,
        ctypes.c_uint32,
    ]
    set_settings.restype = ctypes.c_long
    result = set_settings(ctypes.byref(settings), str(folder), FCS_WRITE)
    if result < 0:
        raise OSError(f"Explorer failed to update the folder icon (HRESULT 0x{result & 0xFFFFFFFF:08X}).")

    # The API creates the initial desktop.ini and applies Explorer's native
    # folder metadata. On later changes, replace only its icon fields so the
    # requested resource is never served from an old cached customization.
    if ini_path.exists():
        attributes = get_file_attributes(ini_path)
        if attributes != INVALID_FILE_ATTRIBUTES:
            set_file_attributes(ini_path, FILE_ATTRIBUTE_NORMAL)
        try:
            parser = read_ini(ini_path)
            section = ".ShellClassInfo"
            if not parser.has_section(section):
                parser.add_section(section)
            for key in ("IconResource", "IconFile", "IconIndex"):
                parser.remove_option(section, key)
            parser.set(section, "IconResource", f"{icon_path},{reference.index}")
            with ini_path.open("w", encoding="mbcs", newline="") as stream:
                parser.write(stream, space_around_delimiters=False)
        finally:
            if ini_path.exists():
                set_file_attributes(ini_path, FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM)


def apply_folder_icon_with_ini_fallback(folder: Path, reference: IconReference) -> None:
    """Fallback for Windows installations without the Shell customization API."""
    ini_path = folder / "desktop.ini"
    old_ini_attributes = get_file_attributes(ini_path) if ini_path.exists() else 0
    if old_ini_attributes != INVALID_FILE_ATTRIBUTES:
        writable_attributes = old_ini_attributes & ~(
            FILE_ATTRIBUTE_READONLY | FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM
        )
        if writable_attributes == 0:
            writable_attributes = FILE_ATTRIBUTE_NORMAL
        if ini_path.exists():
            set_file_attributes(ini_path, writable_attributes)

    try:
        parser = read_ini(ini_path)
        section = ".ShellClassInfo"
        if not parser.has_section(section):
            parser.add_section(section)
        for key in ("IconResource", "IconFile", "IconIndex"):
            parser.remove_option(section, key)
        parser.set(section, "IconResource", f"{os.path.abspath(reference.path)},{reference.index}")

        with ini_path.open("w", encoding="utf-16", newline="") as stream:
            parser.write(stream, space_around_delimiters=False)
    except Exception:
        if ini_path.exists() and old_ini_attributes not in (0, INVALID_FILE_ATTRIBUTES):
            set_file_attributes(ini_path, old_ini_attributes)
        raise

    set_file_attributes(
        ini_path,
        (old_ini_attributes if old_ini_attributes != INVALID_FILE_ATTRIBUTES else 0)
        | FILE_ATTRIBUTE_HIDDEN
        | FILE_ATTRIBUTE_SYSTEM,
    )
    folder_attributes = get_file_attributes(folder)
    if folder_attributes == INVALID_FILE_ATTRIBUTES:
        raise ctypes.WinError()
    set_file_attributes(folder, folder_attributes | FILE_ATTRIBUTE_READONLY)


def apply_folder_icon(folder_path: str, reference: IconReference) -> Path:
    if sys.platform != "win32":
        raise RuntimeError("Folder icons can only be changed on Windows.")

    folder = Path(windows_path(folder_path)).resolve()
    if not folder.is_dir():
        raise NotADirectoryError(f"目标文件夹不存在：\n{folder}")
    if not Path(reference.path).is_file():
        raise FileNotFoundError(f"图标资源文件不存在：\n{reference.path}")

    folder_attributes = get_file_attributes(folder)
    if folder_attributes == INVALID_FILE_ATTRIBUTES:
        raise ctypes.WinError()

    # Explorer does not always invalidate a folder icon when the directory is
    # already read-only. Toggling that marker mirrors the Properties dialog and
    # forces it to reload the changed desktop.ini on every later application.
    set_file_attributes(folder, folder_attributes & ~FILE_ATTRIBUTE_READONLY)
    try:
        try:
            apply_folder_icon_with_shell_api(folder, reference)
        except AttributeError:
            apply_folder_icon_with_ini_fallback(folder, reference)
    finally:
        set_file_attributes(folder, folder_attributes | FILE_ATTRIBUTE_READONLY)

    refresh_explorer(folder)
    return folder / "desktop.ini"


class StepHeader(QWidget):
    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)

        heading = QLabel(title)
        heading.setObjectName("stepTitle")
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setObjectName("headerLine")
        line.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        layout.addWidget(heading)
        layout.addWidget(line, 1)

class CenteredIconDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index) -> None:
        if painter is None:
            return
        widget = option.widget
        style = widget.style() if widget is not None else QApplication.style()
        if style is None:
            return
        style.drawPrimitive(QStyle.PrimitiveElement.PE_PanelItemViewItem, option, painter, widget)

        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if not isinstance(icon, QIcon):
            return

        mode = QIcon.Mode.Selected if option.state & QStyle.StateFlag.State_Selected else QIcon.Mode.Normal
        pixmap = icon.pixmap(option.decorationSize, mode)
        icon_rect = QRect(option.rect)
        icon_rect.setSize(option.decorationSize)
        icon_rect.moveCenter(option.rect.center())
        icon_rect.moveCenter(option.rect.center())
        painter.drawPixmap(icon_rect, pixmap)


class IconPickerDialog(QDialog):
    def __init__(self, extractor: WindowsIconExtractor, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.extractor = extractor
        self.references: list[IconReference] = []
        self.setWindowTitle("选择图标")
        self.setModal(True)
        self.resize(480, 500)
        self.setMinimumSize(400, 360)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        root.addWidget(QLabel("选择图标资源文件："))
        path_row = QHBoxLayout()
        path_row.setSpacing(8)
        self.path_edit = QLineEdit()
        self.path_edit.setClearButtonEnabled(True)
        self.path_edit.returnPressed.connect(self.load_icons)
        browse_button = QPushButton("浏览...")
        browse_button.setObjectName("primaryOutline")
        browse_button.clicked.connect(self.browse_file)
        path_row.addWidget(self.path_edit, 1)
        path_row.addWidget(browse_button)
        root.addLayout(path_row)
        self.found_label = QLabel("从下面的列表中选择多个图标（按住 Ctrl 可多选）：")
        root.addWidget(self.found_label)

        self.icon_list = QListWidget()
        self.icon_list.setObjectName("iconPickerList")
        self.icon_list.setViewMode(QListWidget.IconMode)
        self.icon_list.setMovement(QListWidget.Static)
        self.icon_list.setResizeMode(QListWidget.Adjust)
        self.icon_list.setFlow(QListWidget.LeftToRight)
        self.icon_list.setWrapping(True)
        self.icon_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.icon_list.setIconSize(QSize(32, 32))
        self.icon_list.setGridSize(QSize(40, 40))
        self.icon_list.setItemDelegate(CenteredIconDelegate(self.icon_list))
        self.icon_list.itemSelectionChanged.connect(self.update_controls)
        self.icon_list.itemDoubleClicked.connect(self.accept_single)
        root.addWidget(self.icon_list, 1)

        footer = QHBoxLayout()
        self.select_all = QCheckBox("全选")
        self.select_all.stateChanged.connect(self.toggle_select_all)
        self.status_label = QLabel()
        self.status_label.setObjectName("mutedLabel")
        self.status_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        ok_button = buttons.button(QDialogButtonBox.Ok)
        if ok_button is None:
            raise RuntimeError("Failed to create the OK button.")
        self.ok_button = ok_button
        self.ok_button.setEnabled(False)
        footer.addWidget(self.select_all)
        footer.addWidget(self.status_label, 1)
        footer.addWidget(buttons)
        root.addLayout(footer)

        shell32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "shell32.dll"
        self.path_edit.setText(str(shell32))
        self.load_icons()

    def browse_file(self) -> None:
        start = self.path_edit.text() or os.environ.get("SystemRoot", "")
        path, _ = QFileDialog.getOpenFileName(self, "选择图标资源", start, SUPPORTED_ICON_FILES)
        if path:
            self.path_edit.setText(path)
            self.load_icons()

    def load_icons(self) -> None:
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.references = self.extractor.extract(self.path_edit.text())
        except (OSError, ValueError) as error:
            QApplication.restoreOverrideCursor()
            self.references = []
            self.icon_list.clear()
            self.status_label.setText("未找到图标")
            QMessageBox.warning(self, APP_NAME, str(error))
            self.update_controls()
            return
        QApplication.restoreOverrideCursor()

        self.icon_list.clear()
        for reference in self.references:
            item = QListWidgetItem(reference.icon, "")
            item.setData(Qt.ItemDataRole.UserRole, reference.index)
            item.setSizeHint(QSize(40, 40))
            item.setToolTip(f"{Path(reference.path).name}，图标索引：{reference.index}")
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.icon_list.addItem(item)
        self.status_label.setText(f"找到 {len(self.references)} 个图标")
        self.select_all.setChecked(False)
        self.update_controls()

    def toggle_select_all(self, state: int) -> None:
        self.icon_list.blockSignals(True)
        for row in range(self.icon_list.count()):
            item = self.icon_list.item(row)
            if item is not None:
                item.setSelected(state == Qt.CheckState.Checked)
        self.icon_list.blockSignals(False)
        self.update_controls()

    def update_controls(self) -> None:
        selected = len(self.icon_list.selectedItems())
        self.ok_button.setEnabled(selected > 0)
        if selected:
            self.status_label.setText(f"已选择 {selected} / {len(self.references)} 个")
        else:
            self.status_label.setText(f"找到 {len(self.references)} 个图标")
        all_selected = bool(self.references) and selected == len(self.references)
        self.select_all.blockSignals(True)
        self.select_all.setChecked(all_selected)
        self.select_all.blockSignals(False)

    def accept_single(self, item: QListWidgetItem) -> None:
        self.icon_list.clearSelection()
        item.setSelected(True)
        self.accept()

    def selected_references(self) -> list[IconReference]:
        rows = sorted(self.icon_list.row(item) for item in self.icon_list.selectedItems())
        return [self.references[row] for row in rows]


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.extractor = WindowsIconExtractor()
        config_root = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "FolderIconChanger"
        config_root.mkdir(parents=True, exist_ok=True)
        self.settings = QSettings(str(config_root / "settings.ini"), QSettings.Format.IniFormat)
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(str(resource_path("icon.png"))))
        self.resize(460, 540)
        self.setMinimumSize(400, 460)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 14, 12, 12)
        root.setSpacing(10)

        root.addWidget(StepHeader("文件夹"))
        folder_row = QHBoxLayout()
        folder_row.setSpacing(6)
        self.folder_edit = QLineEdit()
        self.folder_edit.setPlaceholderText("请选择要修改图标的文件夹")
        self.folder_edit.setClearButtonEnabled(True)
        browse_folder_button = QPushButton()
        browse_folder_button.setObjectName("iconButton")
        window_style = self.style()
        if window_style is not None:
            browse_folder_button.setIcon(window_style.standardIcon(QStyle.StandardPixmap.SP_DirOpenIcon))
        browse_folder_button.setToolTip("浏览文件夹")
        browse_folder_button.setFixedSize(30, 28)
        browse_folder_button.clicked.connect(self.browse_folder)
        folder_row.addWidget(self.folder_edit, 1)
        folder_row.addWidget(browse_folder_button)
        root.addLayout(folder_row)

        root.addWidget(StepHeader("图标"))
        self.icon_list = QListWidget()
        self.icon_list.setObjectName("mainIconList")
        self.icon_list.setViewMode(QListWidget.IconMode)
        self.icon_list.setMovement(QListWidget.Static)
        self.icon_list.setResizeMode(QListWidget.Adjust)
        self.icon_list.setWrapping(True)
        self.icon_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.icon_list.setIconSize(QSize(32, 32))
        self.icon_list.setGridSize(QSize(40, 40))
        self.icon_list.setItemDelegate(CenteredIconDelegate(self.icon_list))
        self.icon_list.itemSelectionChanged.connect(self.update_buttons)
        root.addWidget(self.icon_list, 1)

        list_buttons = QHBoxLayout()
        list_buttons.addItem(QSpacerItem(0, 0, QSizePolicy.Expanding, QSizePolicy.Minimum))
        add_button = QPushButton("添加")
        add_button.clicked.connect(self.add_icons)
        self.delete_button = QPushButton("删除")
        self.delete_button.clicked.connect(self.delete_icon)
        self.clear_button = QPushButton("清空")
        self.clear_button.clicked.connect(self.clear_icons)
        list_buttons.addWidget(add_button)
        list_buttons.addWidget(self.delete_button)
        list_buttons.addWidget(self.clear_button)
        root.addLayout(list_buttons)

        divider = QFrame()
        divider.setFrameShape(QFrame.HLine)
        divider.setObjectName("footerLine")
        root.addWidget(divider)

        self.status_label = QLabel("请选择文件夹和图标")
        self.status_label.setObjectName("mutedLabel")
        action_row = QHBoxLayout()
        self.apply_button = QPushButton("应用")
        self.apply_button.setObjectName("primaryButton")
        self.apply_button.setDefault(True)
        self.apply_button.clicked.connect(self.apply_icon)
        exit_button = QPushButton("退出")
        exit_button.clicked.connect(self.close)
        action_row.addWidget(self.status_label, 1)
        action_row.addWidget(self.apply_button)
        action_row.addWidget(exit_button)
        root.addLayout(action_row)

        self.select_all_shortcut = QShortcut(QKeySequence.SelectAll, self.icon_list)
        self.select_all_shortcut.activated.connect(self.icon_list.selectAll)
        self.delete_shortcut = QShortcut(QKeySequence.Delete, self)
        self.delete_shortcut.activated.connect(self.delete_icon)
        self.load_saved_icons()
        self.update_buttons()

    def load_presets(self) -> None:
        shell32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "shell32.dll"
        try:
            presets = self.extractor.extract(str(shell32), [3, 4, 15, 19])
        except OSError:
            return
        for reference in presets:
            self.append_reference(reference)

    def load_saved_icons(self) -> None:
        if not self.settings.contains("iconCount"):
            self.load_presets()
            return
        count = self.settings.beginReadArray("icons")
        for position in range(count):
            self.settings.setArrayIndex(position)
            path = str(self.settings.value("path", ""))
            try:
                index = int(self.settings.value("index", 0))
                references = self.extractor.extract(path, [index])
            except (OSError, ValueError):
                continue
            if references:
                self.append_reference(references[0])
        self.settings.endArray()
        if self.icon_list.count():
            self.icon_list.setCurrentRow(0)

    def save_icons(self) -> None:
        self.settings.remove("icons")
        self.settings.setValue("iconCount", self.icon_list.count())
        self.settings.beginWriteArray("icons")
        for position in range(self.icon_list.count()):
            self.settings.setArrayIndex(position)
            item = self.icon_list.item(position)
            if item is None:
                continue
            path, index = item.data(Qt.ItemDataRole.UserRole)
            self.settings.setValue("path", path)
            self.settings.setValue("index", int(index))
        self.settings.endArray()
        self.settings.sync()

    def append_reference(self, reference: IconReference) -> None:
        item = QListWidgetItem(reference.icon, "")
        item.setData(Qt.ItemDataRole.UserRole, (reference.path, reference.index))
        item.setSizeHint(QSize(40, 40))
        item.setToolTip(f"{reference.path}\n图标索引：{reference.index}")
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_list.addItem(item)

    def browse_folder(self) -> None:
        start = self.folder_edit.text() or str(Path.home())
        folder = QFileDialog.getExistingDirectory(
            self, "选择文件夹", start, QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks
        )
        if folder:
            self.folder_edit.setText(os.path.normpath(folder))
            self.status_label.setText("请选择一个图标并应用")

    def add_icons(self) -> None:
        dialog = IconPickerDialog(self.extractor, self)
        if dialog.exec_() != QDialog.Accepted:
            return
        existing = set()
        for row in range(self.icon_list.count()):
            item = self.icon_list.item(row)
            if item is None:
                continue
            path, index = item.data(Qt.ItemDataRole.UserRole)
            existing.add((os.path.normcase(os.path.abspath(path)), index))
        first_new_row: int | None = None
        for reference in dialog.selected_references():
            if reference.key in existing:
                continue
            if first_new_row is None:
                first_new_row = self.icon_list.count()
            self.append_reference(reference)
            existing.add(reference.key)
        if first_new_row is not None:
            self.icon_list.setCurrentRow(first_new_row)
            self.icon_list.scrollToItem(self.icon_list.item(first_new_row))
        self.update_buttons()
        self.save_icons()

    def delete_icon(self) -> None:
        selected_rows = sorted(
            (self.icon_list.row(item) for item in self.icon_list.selectedItems()), reverse=True
        )
        if not selected_rows:
            return
        for row in selected_rows:
            self.icon_list.takeItem(row)
        if self.icon_list.count():
            self.icon_list.setCurrentRow(min(selected_rows[-1], self.icon_list.count() - 1))
        self.update_buttons()
        self.save_icons()

    def clear_icons(self) -> None:
        if not self.icon_list.count():
            return
        answer = QMessageBox.question(
            self, APP_NAME, "确定清空图标列表吗？", QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if answer == QMessageBox.Yes:
            self.icon_list.clear()
            self.update_buttons()
            self.save_icons()

    def selected_reference(self) -> IconReference | None:
        item = self.icon_list.currentItem()
        if item is None:
            return None
        path, index = item.data(Qt.ItemDataRole.UserRole)
        return IconReference(path, int(index), item.icon())

    def update_buttons(self) -> None:
        has_items = self.icon_list.count() > 0
        has_selection = bool(self.icon_list.selectedItems())
        self.delete_button.setEnabled(has_selection)
        self.clear_button.setEnabled(has_items)
        self.apply_button.setEnabled(has_selection)

    def apply_icon(self) -> None:
        folder = self.folder_edit.text()
        reference = self.selected_reference()
        if not folder.strip():
            self.status_label.setText("请选择要修改图标的文件夹")
            self.folder_edit.setFocus()
            return
        if reference is None:
            self.status_label.setText("请先从列表中选择一个图标")
            return

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            apply_folder_icon(folder, reference)
        except (OSError, ValueError) as error:
            self.status_label.setText(f"应用失败：{error}")
        else:
            self.status_label.setText("已应用")
        finally:
            QApplication.restoreOverrideCursor()

    def closeEvent(self, event: QCloseEvent) -> None:
        self.save_icons()
        event.accept()


STYLESHEET = """
QWidget {
    color: #1f2933;
    font-family: "Microsoft YaHei UI", "Segoe UI";
    font-size: 13px;
}
QMainWindow, QDialog {
    background: #f5f7f9;
}
QLineEdit {
    min-height: 27px;
    padding: 0 7px;
    background: white;
    border: 1px solid #aeb7c1;
    border-radius: 3px;
    selection-background-color: #1683d8;
}
QLineEdit:focus {
    border-color: #1683d8;
}
QPushButton {
    min-height: 28px;
    padding: 0 12px;
    border: 1px solid #aeb7c1;
    border-radius: 4px;
    background: #ffffff;
}
QPushButton:hover { background: #f0f6fb; border-color: #7c9fbc; }
QPushButton:pressed { background: #e3eef7; }
QPushButton:disabled { color: #9da5ad; background: #f4f5f6; border-color: #d5d9dd; }
QPushButton#primaryButton {
    color: white;
    background: #0878c9;
    border-color: #0878c9;
}
QPushButton#primaryButton:hover { background: #096bb0; }
QPushButton#primaryOutline { color: #075f9e; border-color: #1683d8; }
QPushButton#iconButton { padding: 0; }
QListWidget {
    background: white;
    border: 1px solid #aeb7c1;
    outline: none;
}
QListWidget::item { border-radius: 3px; }
QListWidget::item:selected { background: #1683d8; }
QListWidget::item:hover:!selected { background: #e9f3fa; }
QLabel#stepTitle { font-size: 13px; font-weight: 700; color: #111820; }
QLabel#mutedLabel { color: #66727d; font-size: 12px; }
QFrame#headerLine, QFrame#footerLine { color: #b9c0c7; }
QCheckBox { spacing: 6px; }
QScrollBar:vertical { background: #f2f4f6; width: 12px; margin: 0; }
QScrollBar::handle:vertical { background: #aab3bc; min-height: 28px; border-radius: 5px; margin: 2px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


def main() -> int:
    if sys.platform != "win32":
        print("This program can only run on Windows.", file=sys.stderr)
        return 1
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(QIcon(str(resource_path("icon.png"))))
    app.setStyle("Fusion")
    app.setStyleSheet(STYLESHEET)
    window = MainWindow()
    window.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())







