"""API Key、工作目录、打包三个对话框。"""

from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from PyQt5.QtGui import *
import os
import json
import threading
import requests


class ApiKeyDialog(QDialog):
    """API密钥设置对话框"""
    def __init__(self, parent=None, current_key=""):
        super().__init__(parent)
        self.setWindowTitle("设置API密钥")
        self.setModal(True)
        self.setFixedSize(400, 200)
        
        # 创建布局
        layout = QVBoxLayout(self)
        
        # 说明标签
        self.info_label = QLabel("请输入智谱AI API密钥:")
        layout.addWidget(self.info_label)
        
        # 创建API密钥输入框的布局
        api_key_layout = QHBoxLayout()
        
        # API密钥输入框
        self.api_key_input = QLineEdit()
        self.api_key_input.setPlaceholderText("在此输入您的API密钥")
        self.api_key_input.setText(current_key)
        self.api_key_input.setEchoMode(QLineEdit.Password)  # 设置为密码模式
        
        # 创建🙈按钮
        self.show_password_button = QPushButton("🙈")
        self.show_password_button.setFixedSize(30, 30)
        self.show_password_button.setToolTip("显示/隐藏密码")
        self.show_password_button.clicked.connect(self.toggle_password_visibility)
        
        api_key_layout.addWidget(self.api_key_input)
        api_key_layout.addWidget(self.show_password_button)
        
        layout.addLayout(api_key_layout)
        
        # 获取API密钥的链接
        link_label = QLabel('还没有API密钥？<a href="https://open.bigmodel.cn/usercenter/apikeys">点击这里获取</a>')
        link_label.setOpenExternalLinks(True)
        layout.addWidget(link_label)
        
        # 状态标签
        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color: red;")
        layout.addWidget(self.status_label)
        
        # 按钮布局
        button_layout = QHBoxLayout()
        
        self.test_button = QPushButton("测试连接")
        self.test_button.clicked.connect(self.test_api_key)
        button_layout.addWidget(self.test_button)
        
        button_layout.addStretch()
        
        self.later_button = QPushButton("稍后设置")
        self.later_button.clicked.connect(lambda: self.done(1))
        button_layout.addWidget(self.later_button)
        
        self.ok_button = QPushButton("完成")
        self.ok_button.clicked.connect(lambda: self.done(0))
        button_layout.addWidget(self.ok_button)
        
        layout.addLayout(button_layout)
        
        # 设置焦点
        if not current_key:
            self.api_key_input.setFocus()
        
        # 标记当前密码可见性状态
        self.password_visible = False

    def toggle_password_visibility(self):
        """切换密码可见性"""
        if self.password_visible:
            self.api_key_input.setEchoMode(QLineEdit.Password)
            self.show_password_button.setText("🙈")
            self.password_visible = False
        else:
            self.api_key_input.setEchoMode(QLineEdit.Normal)
            self.show_password_button.setText("👀")
            self.password_visible = True
        
    def get_api_key(self):
        """获取API密钥"""
        return self.api_key_input.text().strip()
    
    def test_api_key(self):
        """测试API密钥是否有效"""
        api_key = self.get_api_key()
        if not api_key:
            self.status_label.setText("请输入API密钥")
            return
        
        self.status_label.setText("测试连接中...")
        self.test_button.setEnabled(False)
        self.repaint()  # 强制重绘以显示状态
        
        # 在新线程中测试连接
        def test_connection():
            try:
                headers = {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}"
                }
                
                data = {
                    "model": "glm-4-flash",
                    "messages": [{"role": "user", "content": "测试连接，请回复'连接成功'"}],
                    "stream": False
                }
                
                response = requests.post(
                    "https://open.bigmodel.cn/api/paas/v4/chat/completions",
                    headers=headers,
                    json=data,
                    timeout=10
                )
                
                if response.status_code == 200:
                    self.status_label.setText("连接成功！")
                    self.status_label.setStyleSheet("color: green;")
                else:
                    self.status_label.setText(f"连接失败: {response.status_code}")
                    self.status_label.setStyleSheet("color: red;")
                    
            except Exception as e:
                self.status_label.setText(f"连接错误: {str(e)}")
                self.status_label.setStyleSheet("color: red;")
            
            self.test_button.setEnabled(True)
        
        # 在新线程中执行测试
        thread = threading.Thread(target=test_connection)
        thread.daemon = True
        thread.start()

class WorkingDirectoryDialog(QDialog):
    """工作目录设置对话框"""
    def __init__(self, parent=None, current_dir=""):
        super().__init__(parent)
        self.setWindowTitle("设置工作目录")
        self.setModal(True)
        self.setFixedSize(450, 150)
        
        self.selected_dir = current_dir
        
        layout = QVBoxLayout(self)
        
        # 说明标签
        info_label = QLabel("请选择代码运行时的工作目录：")
        layout.addWidget(info_label)
        
        # 目录选择布局
        dir_layout = QHBoxLayout()
        self.dir_input = QLineEdit()
        self.dir_input.setPlaceholderText("选择工作目录...")
        self.dir_input.setText(current_dir)
        dir_layout.addWidget(self.dir_input, 1)
        
        browse_button = QPushButton("浏览...")
        browse_button.clicked.connect(self.browse_directory)
        dir_layout.addWidget(browse_button)
        
        layout.addLayout(dir_layout)
        
        # 提示标签
        tip_label = QLabel("提示：代码运行时将在此目录下创建临时文件并执行")
        tip_label.setStyleSheet("color: #666; font-size: 10px;")
        layout.addWidget(tip_label)
        
        # 按钮布局
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        
        cancel_button = QPushButton("取消")
        cancel_button.clicked.connect(self.reject)
        button_layout.addWidget(cancel_button)
        
        ok_button = QPushButton("确定")
        ok_button.setDefault(True)
        ok_button.clicked.connect(self.accept)
        button_layout.addWidget(ok_button)
        
        layout.addLayout(button_layout)
    
    def browse_directory(self):
        """浏览并选择目录"""
        dir_path = QFileDialog.getExistingDirectory(
            self, "选择工作目录", "", QFileDialog.ShowDirsOnly
        )
        if dir_path:
            self.dir_input.setText(dir_path)
            self.selected_dir = dir_path
    
    def get_directory(self):
        """获取用户选择的目录"""
        return self.dir_input.text().strip()

class PackageDialog(QDialog):
    """打包配置对话框"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("打包应用")
        self.setModal(True)
        self.setFixedSize(450, 200)
        
        # 创建布局
        layout = QVBoxLayout(self)
        
        # 应用名称输入
        name_layout = QHBoxLayout()
        name_label = QLabel("应用名称:")
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("例如: PyComet")
        self.name_input.setText("PyComet")  # 默认值
        name_layout.addWidget(name_label)
        name_layout.addWidget(self.name_input)
        layout.addLayout(name_layout)
        
        # 图标文件选择
        icon_layout = QHBoxLayout()
        icon_label = QLabel("图标文件:")
        self.icon_path_input = QLineEdit()
        self.icon_path_input.setPlaceholderText("选择.ico图标文件 (可选)")
        self.icon_browse_button = QPushButton("浏览...")
        self.icon_browse_button.clicked.connect(self.browse_icon)
        icon_layout.addWidget(icon_label)
        icon_layout.addWidget(self.icon_path_input, 1)  # 可伸缩
        icon_layout.addWidget(self.icon_browse_button)
        layout.addLayout(icon_layout)
        
        # 提示标签
        tip_label = QLabel("提示: 程序将使用当前编辑器代码打包，如无pyinstaller将自动安装。")
        tip_label.setStyleSheet("color: #666; font-size: 10px;")
        layout.addWidget(tip_label)
        
        # 按钮布局
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        self.cancel_button = QPushButton("取消")
        self.cancel_button.clicked.connect(self.reject)
        self.package_button = QPushButton("开始打包")
        self.package_button.setDefault(True)
        self.package_button.clicked.connect(self.accept)
        button_layout.addWidget(self.cancel_button)
        button_layout.addWidget(self.package_button)
        layout.addLayout(button_layout)
        
    def browse_icon(self):
        """浏览并选择图标文件"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择图标文件", "", "图标文件 (*.ico);;所有文件 (*)"
        )
        if file_path:
            self.icon_path_input.setText(file_path)
    
    def get_package_info(self):
        """获取用户输入的打包信息"""
        name = self.name_input.text().strip()
        icon_path = self.icon_path_input.text().strip()
        # 如果图标路径为空，返回 None
        icon = icon_path if icon_path and os.path.exists(icon_path) else None
        return name, icon
