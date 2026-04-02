import sys
import os
import json
import winreg
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QTextBrowser,
                             QSystemTrayIcon, QMenu, QStyle, QWidgetAction, QSlider, QLabel, QHBoxLayout)
from PyQt6.QtCore import Qt, QPoint, QRect
from PyQt6.QtGui import QAction, QIcon, QCursor

# 数据和配置保存路径
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "todo_data.md")
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
APP_NAME = "FloatingTodoWidget"

class FloatingTodo(QWidget):
    def __init__(self):
        super().__init__()
        self.is_editing = False
        self.raw_markdown = ""
        
        # 边缘调整大小相关的变量
        self._margin = 8  # 边缘触发缩放的宽度
        self._resize_dir = None
        self._drag_pos = None

        self.initUI()
        self.load_config()
        self.load_data()

    def initUI(self):
        # FramelessWindowHint: 无边框
        # WindowStaysOnBottomHint: 保持在最底层（不挡住其他窗口）
        # Tool: 不在任务栏显示
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | 
                            Qt.WindowType.WindowStaysOnBottomHint | 
                            Qt.WindowType.Tool)
        
        self.setMouseTracking(True) # 开启鼠标追踪，用于边缘变形
        
        # 布局
        layout = QVBoxLayout(self)
        layout.setContentsMargins(self._margin, self._margin, self._margin, self._margin)

        # 文本编辑器/浏览器（使用 QTextBrowser 支持 Markdown 渲染和链接点击）
        self.editor = QTextBrowser(self)
        self.editor.setOpenExternalLinks(True)
        self.editor.setStyleSheet("""
            QTextBrowser {
                background-color: #2b2b2b;
                color: #e0e0e0;
                border: 1px solid #555555;
                border-radius: 8px;
                font-family: 'Microsoft YaHei', Consolas;
                font-size: 14px;
                padding: 8px;
            }
        """)
        # 覆盖编辑器的鼠标双击事件，用于切换模式
        self.editor.mouseDoubleClickEvent = self.toggle_edit_mode
        self.editor.textChanged.connect(self.save_data)
        
        layout.addWidget(self.editor)

    # --- Markdown 切换逻辑 ---
    def toggle_edit_mode(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.is_editing = not self.is_editing
            if self.is_editing:
                self.editor.setReadOnly(False)
                self.editor.setPlainText(self.raw_markdown)
                self.editor.setStyleSheet(self.editor.styleSheet().replace("border: 1px solid #555555;", "border: 1px solid #4a90e2;")) # 编辑时边框变蓝高亮
            else:
                self.editor.setReadOnly(True)
                self.raw_markdown = self.editor.toPlainText()
                self.editor.setMarkdown(self.raw_markdown)
                self.editor.setStyleSheet(self.editor.styleSheet().replace("border: 1px solid #4a90e2;", "border: 1px solid #555555;"))
                self.save_data()

    # --- 数据存取 ---
    def load_data(self):
        if os.path.exists(DATA_FILE):
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                self.raw_markdown = f.read()
        else:
            self.raw_markdown = "# 我的代办\n\n*双击此处* 进入编辑模式，支持 **Markdown** 语法。\n再次双击退出并渲染。"
        
        self.editor.setMarkdown(self.raw_markdown)
        self.editor.setReadOnly(True)

    def save_data(self):
        if self.is_editing:
            self.raw_markdown = self.editor.toPlainText()
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            f.write(self.raw_markdown)

    # --- 配置存取 (记忆位置、大小、透明度) ---
    def load_config(self):
        default_config = {"x": 100, "y": 100, "w": 300, "h": 400, "opacity": 0.8}
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r") as f:
                    config = json.load(f)
            except:
                config = default_config
        else:
            config = default_config
        
        self.setGeometry(config.get("x", 100), config.get("y", 100), 
                         config.get("w", 300), config.get("h", 400))
        self.setWindowOpacity(config.get("opacity", 0.8))

    def save_config(self):
        config = {
            "x": self.x(), "y": self.y(),
            "w": self.width(), "h": self.height(),
            "opacity": self.windowOpacity()
        }
        with open(CONFIG_FILE, "w") as f:
            json.dump(config, f)

    # --- 窗口移动与边缘缩放逻辑 ---
    def get_resize_dir(self, pos):
        x, y = pos.x(), pos.y()
        w, h = self.width(), self.height()
        m = self._margin
        
        # 判定鼠标在哪个边缘
        dir_map = ""
        if y < m: dir_map += "top"
        elif y > h - m: dir_map += "bottom"
        
        if x < m: dir_map += "left"
        elif x > w - m: dir_map += "right"
        
        return dir_map if dir_map else None

    def update_cursor(self, pos):
        resize_dir = self.get_resize_dir(pos)
        if resize_dir in ["topleft", "bottomright"]:
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif resize_dir in ["topright", "bottomleft"]:
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif resize_dir in ["left", "right"]:
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif resize_dir in ["top", "bottom"]:
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._resize_dir = self.get_resize_dir(event.pos())
            self._drag_pos = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event):
        pos = event.pos()
        global_pos = event.globalPosition().toPoint()

        # 如果没有按下鼠标，仅更新鼠标指针形状
        if event.buttons() != Qt.MouseButton.LeftButton:
            self.update_cursor(pos)
            return

        # 如果按下了鼠标且在边缘，处理缩放
        if self._resize_dir and self._drag_pos is not None:
            rect = self.geometry()
            dx = global_pos.x() - self._drag_pos.x()
            dy = global_pos.y() - self._drag_pos.y()
            
            if "left" in self._resize_dir:
                rect.setLeft(rect.left() + dx)
            elif "right" in self._resize_dir:
                rect.setRight(rect.right() + dx)
                
            if "top" in self._resize_dir:
                rect.setTop(rect.top() + dy)
            elif "bottom" in self._resize_dir:
                rect.setBottom(rect.bottom() + dy)

            # 限制最小尺寸
            if rect.width() > 100 and rect.height() > 100:
                self.setGeometry(rect)
                self._drag_pos = global_pos
            return

        # 如果不在边缘，处理窗口移动
        if self._drag_pos is not None:
            self.move(self.pos() + global_pos - self._drag_pos)
            self._drag_pos = global_pos

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        self._resize_dir = None
        self.update_cursor(event.pos())
        self.save_config() # 松开鼠标时保存位置和大小


class TrayApp:
    def __init__(self, window):
        self.window = window
        self.app = QApplication.instance()

        self.tray_icon = QSystemTrayIcon()
        icon = self.app.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogDetailedView)
        self.tray_icon.setIcon(icon)

        self.init_menu()
        self.tray_icon.show()

    def init_menu(self):
        self.menu = QMenu()

        # 显示/隐藏 切换
        self.toggle_action = QAction("显示 / 隐藏面板")
        self.toggle_action.triggered.connect(self.toggle_window)
        self.menu.addAction(self.toggle_action)
        
        self.menu.addSeparator()

        # --- 滑动条调整透明度 ---
        opacity_label = QAction("透明度调节:", self.menu)
        opacity_label.setDisabled(True)
        self.menu.addAction(opacity_label)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(20, 100) # 20% 到 100%
        self.slider.setValue(int(self.window.windowOpacity() * 100))
        self.slider.setSingleStep(5)
        self.slider.setMinimumWidth(120)
        self.slider.setStyleSheet("margin: 2px 15px 10px 15px;")
        self.slider.valueChanged.connect(self.change_opacity)

        slider_action = QWidgetAction(self.menu)
        slider_action.setDefaultWidget(self.slider)
        self.menu.addAction(slider_action)

        self.menu.addSeparator()

        # 开机自启开关 (仅限 Windows)
        self.autostart_action = QAction("开机自启", checkable=True)
        self.autostart_action.setChecked(self.check_autostart())
        self.autostart_action.triggered.connect(self.toggle_autostart)
        self.menu.addAction(self.autostart_action)

        self.menu.addSeparator()

        self.quit_action = QAction("完全退出")
        self.quit_action.triggered.connect(self.app.quit)
        self.menu.addAction(self.quit_action)

        self.tray_icon.setContextMenu(self.menu)

    def toggle_window(self):
        if self.window.isVisible():
            self.window.hide()
        else:
            self.window.show()

    def change_opacity(self, value):
        opacity = value / 100.0
        self.window.setWindowOpacity(opacity)
        self.window.save_config()

    # --- Windows 注册表开机自启逻辑 ---
    def get_reg_key(self):
        return winreg.OpenKey(winreg.HKEY_CURRENT_USER, 
                              r"Software\Microsoft\Windows\CurrentVersion\Run", 
                              0, winreg.KEY_ALL_ACCESS)

    def check_autostart(self):
        try:
            key = self.get_reg_key()
            winreg.QueryValueEx(key, APP_NAME)
            winreg.CloseKey(key)
            return True
        except FileNotFoundError:
            return False

    def toggle_autostart(self, checked):
        try:
            key = self.get_reg_key()
            if checked:
                if getattr(sys, 'frozen', False):
                    path = f'"{sys.executable}"'
                else:
                    path = f'"{sys.executable}" "{os.path.abspath(sys.argv[0])}"'
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, path)
            else:
                winreg.DeleteValue(key, APP_NAME)
            winreg.CloseKey(key)
        except Exception as e:
            print(f"设置开机自启失败: {e}")

def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    window = FloatingTodo()
    window.show()

    tray = TrayApp(window)

    sys.exit(app.exec())

if __name__ == '__main__':
    main()