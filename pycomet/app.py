"""程序入口。"""

from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from PyQt5.QtGui import *
import sys
import os
from .ui import CometIDE


def run() -> None:
    app = QApplication(sys.argv)
    
    # 设置应用图标
    if os.path.exists("icon.ico"):
        app.setWindowIcon(QIcon("icon.ico"))
    
    # 设置应用样式
    app.setStyle("Fusion")
    
    # 创建并显示主窗口
    ide = CometIDE()
    ide.show()
    
    sys.exit(app.exec_())
