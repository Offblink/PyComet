"""主窗口：文件树、编辑区、运行输出、AI 侧栏。"""

from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from PyQt5.QtGui import *
import sys
import os
import json
import subprocess
import threading
import tempfile
import time
import platform
from datetime import datetime
from collections import OrderedDict
import requests
from .crypto import AESHelper
from .dialogs import ApiKeyDialog, PackageDialog, WorkingDirectoryDialog
from .editor import CodeEditor


class CometIDE(QMainWindow):
    """彗星IDE主窗口"""
    
    # 定义信号用于线程间通信
    console_update_signal = pyqtSignal(str, str)
    comet_response_signal = pyqtSignal(str)
    comet_error_signal = pyqtSignal(str)
    request_finished_signal = pyqtSignal()
    process_finished_signal = pyqtSignal()
    
    def __init__(self):
        super().__init__()
        self.current_theme = "dark"
        self.current_running_code = ""
        self.is_fix_mode = False
        self.has_error = False
        self.input_process = None
        self.input_thread = None
        self.is_running = False
        self.is_interactive_mode = False
        self.non_interactive_process = None
        
        # 初始化AES加密器
        self.aes_helper = AESHelper("zy142857")
        
        # 加载配置（包含API密钥和工作目录）
        config = self.load_config()
        self.api_key = config.get('api_key', '')
        self.working_directory = config.get('working_directory', '')
        
        # 如果没有API密钥或密钥无效，提示用户设置
        if not self.api_key or not self.test_api_key(self.api_key):
            self.show_api_key_dialog()
        
        # 加载对话历史
        self.conversation_history = self.load_conversation_history()
        self.current_conversation_id = None
        
        # 添加对话历史浏览相关属性
        self.history_browse_index = -1  # 当前浏览的历史索引
        self.history_keys = []  # 存储对话历史键的列表，按时间排序
        self.current_input = ""  # 保存当前输入框内容
        
        # 先创建UI部件
        self.init_ui()
        
        # 然后创建共享的action
        self.create_shared_actions()
        
        # 最后创建菜单
        self.create_menu()
        
        self.init_shortcuts()
        self.init_auto_save()
        self.load_autosave()
        
        # 连接信号
        self.console_update_signal.connect(self.update_console)
        self.comet_response_signal.connect(self.update_comet_response)
        self.comet_error_signal.connect(self.update_comet_error)
        self.request_finished_signal.connect(self.enable_send_button)
        self.process_finished_signal.connect(self.on_process_finished)
      
    def load_conversation_history(self):
        """从文件加载对话历史"""
        history_file = "comet_history.json"
        if os.path.exists(history_file):
            try:
                with open(history_file, 'r', encoding='utf-8') as f:
                    # 使用OrderedDict保持插入顺序
                    data = json.load(f, object_pairs_hook=OrderedDict)
                    return data
            except:
                return OrderedDict()
        return OrderedDict()
    
    def save_conversation_history(self):
        """保存对话历史到文件"""
        history_file = "comet_history.json"
        try:
            with open(history_file, 'w', encoding='utf-8') as f:
                json.dump(self.conversation_history, f, indent=2, ensure_ascii=False)
            return True
        except Exception as e:
            print(f"保存对话历史失败: {e}")
            return False
    
    def add_to_history(self, user_input, ai_response):
        """添加对话到历史记录"""
        from datetime import datetime
        history_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # 限制历史记录数量，最多保存50条
        if len(self.conversation_history) >= 50:
            # 删除最早的一条
            oldest_id = next(iter(self.conversation_history))
            del self.conversation_history[oldest_id]
        
        self.conversation_history[history_id] = {
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "user": user_input,
            "ai": ai_response
        }
        
        # 保存到文件
        self.save_conversation_history()
        
        # 更新历史列表显示
        self.update_history_list()
        
        return history_id
    
    def update_history_list(self):
        """更新历史记录列表显示"""
        self.history_list.clear()
        self.history_keys = []  # 清空并重新填充历史键列表
        
        for history_id, conv in reversed(self.conversation_history.items()):
            # 显示时间戳和用户问题的前20个字符
            preview = conv["user"][:20] + ("..." if len(conv["user"]) > 20 else "")
            item_text = f"{conv['time']}: {preview}"
            item = QListWidgetItem(item_text)
            item.setData(Qt.UserRole, history_id)  # 存储ID
            self.history_list.addItem(item)
            # 添加到历史键列表
            self.history_keys.append(history_id)
   
    def load_history_conversation(self, history_id):
        """加载历史对话 - 改进掐头去尾逻辑"""
        if history_id in self.conversation_history:
            conv = self.conversation_history[history_id]
            
            # 对AI回复进行掐头去尾处理
            ai_response = conv["ai"]
            lines = ai_response.strip().split('\n')
            
            # 改进的掐头去尾逻辑
            if len(lines) >= 3:
                # 查找第一个非空行的索引
                first_content_line = 0
                for i, line in enumerate(lines):
                    if line.strip() and not line.strip().startswith(('```', '===', '---', '```python')):
                        first_content_line = i
                        break
                
                # 查找最后一个非空行的索引
                last_content_line = len(lines) - 1
                for i in range(len(lines)-1, -1, -1):
                    if lines[i].strip() and not lines[i].strip().startswith(('```', '===', '---')):
                        last_content_line = i
                        break
                
                # 如果找到了有效内容，取中间部分
                if first_content_line < last_content_line:
                    cleaned_text = '\n'.join(lines[first_content_line:last_content_line+1])
                else:
                    cleaned_text = ai_response
            else:
                cleaned_text = ai_response
            
            self.comet_response.setText(cleaned_text)
            # 注意：这里不自动填充用户输入到输入框，因为eventFilter已经处理了
            self.current_conversation_id = history_id
  
    def delete_history_item(self):
        """删除选中的历史记录 - 添加确认对话框"""
        current_item = self.history_list.currentItem()
        if not current_item:
            return
            
        history_id = current_item.data(Qt.UserRole)
        if history_id not in self.conversation_history:
            return
        
        # 显示确认对话框
        reply = QMessageBox.question(self, "确认删除", 
                                    "确定要删除这条对话记录吗？",
                                    QMessageBox.Yes | QMessageBox.No,
                                    QMessageBox.No)
        
        if reply == QMessageBox.Yes:
            del self.conversation_history[history_id]
            self.save_conversation_history()
            self.update_history_list()
    
    def clear_all_history(self):
        """清空所有历史记录"""
        reply = QMessageBox.question(self, "确认清空", 
                                    "确定要清空所有对话历史吗？此操作不可撤销。",
                                    QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.conversation_history.clear()
            self.save_conversation_history()
            self.update_history_list()
    
    def init_ui(self):
        """初始化用户界面 - 将历史记录侧边栏移至右侧"""
        self.setWindowTitle("PyComet")
        self.setGeometry(100, 100, 1400, 933)  # 增加宽度以容纳侧边栏
        
        # 创建中央部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 主布局
        main_layout = QHBoxLayout(central_widget)  # 改为水平布局
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # ========== 左侧：主编辑和功能区域 ==========
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        
        # 创建水平布局用于编辑器和右侧面板
        h_splitter = QSplitter(Qt.Horizontal)
        
        # 1. 编辑面板 (左侧)
        self.editor_panel = CodeEditor(self)
        h_splitter.addWidget(self.editor_panel)
        
        # 创建垂直分割器用于右侧的两个面板
        v_splitter = QSplitter(Qt.Vertical)
        
        # 2. 控制台面板 (右下)
        console_widget = QWidget()
        console_layout = QVBoxLayout(console_widget)
        console_layout.setContentsMargins(0, 0, 0, 0)
        console_layout.setSpacing(0)
        
        console_title_bar = QWidget()
        console_title_layout = QHBoxLayout(console_title_bar)
        console_title_layout.setContentsMargins(5, 5, 5, 5)
        
        console_title = QLabel("🖥️  Console")
        console_title.setStyleSheet("""
            QLabel {
                font-size: 14px;
                font-weight: bold;
                color: #4fc3f7;
            }
        """)
        console_title_layout.addWidget(console_title)
        console_title_layout.addStretch()
        
        self.stop_button = QPushButton("⏹️")
        self.stop_button.setToolTip("强制停止运行")
        self.stop_button.setFixedSize(30, 30)
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_running)
        console_title_layout.addWidget(self.stop_button)
        
        self.fix_button = QPushButton("🔧")
        self.fix_button.setToolTip("修复错误")
        self.fix_button.setFixedSize(30, 30)
        self.fix_button.setEnabled(False)
        self.fix_button.clicked.connect(self.send_fix_request)
        console_title_layout.addWidget(self.fix_button)
        
        console_layout.addWidget(console_title_bar)
        
        self.console_panel = QTextBrowser()
        self.console_panel.setReadOnly(True)
        self.console_panel.setFont(QFont("Consolas", 10))
        console_layout.addWidget(self.console_panel)

        self.console_input = QLineEdit()
        self.console_input.setFont(QFont("Consolas", 10))
        self.console_input.setPlaceholderText("在此输入内容后按回车发送...")
        self.console_input.setEnabled(False)
        self.console_input.returnPressed.connect(self.on_console_input_submit)
        console_layout.addWidget(self.console_input)

        v_splitter.addWidget(console_widget)
        
        # 3. 彗星面板 (右上)
        comet_widget = QWidget()
        comet_layout = QVBoxLayout(comet_widget)
        
        comet_title_bar = QWidget()
        comet_title_layout = QHBoxLayout(comet_title_bar)
        comet_title_layout.setContentsMargins(0, 0, 0, 0)
        
        comet_title = QLabel("☄️  Comet")
        comet_title_layout.addWidget(comet_title)
        comet_title_layout.addStretch()
        
        self.attach_code_checkbox = QCheckBox("附当前代码")
        self.attach_code_checkbox.setChecked(False)
        self.attach_code_checkbox.setToolTip("勾选后，将把当前编辑器的全部代码随请求发送给AI")
        comet_title_layout.addWidget(self.attach_code_checkbox)
        
        comet_layout.addWidget(comet_title_bar)
        
        self.comet_response = QTextEdit()
        self.comet_response.setReadOnly(True)
        self.comet_response.setFont(QFont("Consolas", 10))
        comet_layout.addWidget(self.comet_response, 3)
        
        input_layout = QHBoxLayout()
        self.comet_input = QLineEdit()
        self.comet_input.setPlaceholderText("输入您的要求...")
        self.comet_input.returnPressed.connect(self.send_to_comet)
        
        # 在comet_input部分添加事件过滤器
        self.comet_input.installEventFilter(self)
        
        self.send_button = QPushButton("发送")
        self.send_button.clicked.connect(self.send_to_comet)
        
        self.adopt_button = QPushButton("采用")
        self.adopt_button.clicked.connect(self.adopt_code)
        self.adopt_button.setEnabled(False)
        
        input_layout.addWidget(self.comet_input, 4)
        input_layout.addWidget(self.send_button, 1)
        input_layout.addWidget(self.adopt_button, 1)
        
        comet_layout.addLayout(input_layout)
        v_splitter.addWidget(comet_widget)
        v_splitter.addWidget(console_widget)
        
        h_splitter.addWidget(v_splitter)
        h_splitter.setSizes([700, 500])
        v_splitter.setSizes([350, 250])  # 从[300, 200]改为[350, 250]
        
        left_layout.addWidget(h_splitter)
        main_layout.addWidget(left_panel, 1)  # 左侧面板可伸缩
        
        # ========== 右侧：历史记录侧边栏 ==========
        self.history_panel = QWidget()
        self.history_panel.setMaximumWidth(300)
        self.history_panel.setMinimumWidth(200)
        history_layout = QVBoxLayout(self.history_panel)
        history_layout.setContentsMargins(5, 5, 5, 5)
        
        # 历史面板标题栏
        history_title_bar = QWidget()
        history_title_layout = QHBoxLayout(history_title_bar)
        history_title_layout.setContentsMargins(0, 0, 0, 0)
        
        # 折叠/展开按钮 - 放在标题栏左侧
        self.toggle_history_btn = QPushButton("▶")
        self.toggle_history_btn.setFixedSize(20, 20)
        self.toggle_history_btn.setToolTip("折叠/展开侧边栏")
        self.toggle_history_btn.clicked.connect(self.toggle_history_panel)
        history_title_layout.addWidget(self.toggle_history_btn)
        
        history_title = QLabel("💬 对话历史")
        history_title.setStyleSheet("""
            QLabel {
                font-size: 14px;
                font-weight: bold;
                color: #4fc3f7;
            }
        """)
        history_title_layout.addWidget(history_title)
        history_title_layout.addStretch()
        
        history_layout.addWidget(history_title_bar)
        
        # 历史记录列表
        self.history_list = QListWidget()
        self.history_list.itemClicked.connect(self.on_history_item_clicked)
        history_layout.addWidget(self.history_list, 1)
        
        # 历史记录操作按钮
        history_buttons_layout = QHBoxLayout()
        self.delete_history_btn = QPushButton("删除选中")
        self.delete_history_btn.clicked.connect(self.delete_history_item)
        self.clear_history_btn = QPushButton("清空全部")
        self.clear_history_btn.clicked.connect(self.clear_all_history)
        history_buttons_layout.addWidget(self.delete_history_btn)
        history_buttons_layout.addWidget(self.clear_history_btn)
        history_layout.addLayout(history_buttons_layout)
        
        # 添加到主布局
        main_layout.addWidget(self.history_panel)
        
        # 添加状态栏显示工作目录
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        
        # 工作目录显示标签
        self.working_dir_label = QLabel()
        self.update_working_dir_display()
        self.status_bar.addWidget(self.working_dir_label)
        
        # 最后应用主题
        self.apply_full_theme()
        
        # 初始化历史列表
        self.update_history_list()
        
    def eventFilter(self, obj, event):
        """事件过滤器，用于处理Comet输入框的上下键浏览对话历史"""
        if obj == self.comet_input and event.type() == QEvent.KeyPress:
            if event.key() == Qt.Key_Up:
                # 上键：向前浏览历史对话
                if not self.conversation_history:
                    return False
                    
                # 如果还没有开始浏览，保存当前输入
                if self.history_browse_index == -1:
                    self.current_input = self.comet_input.text()
                
                # 更新浏览索引
                if self.history_browse_index < len(self.history_keys) - 1:
                    self.history_browse_index += 1
                    # 获取对应的历史ID
                    history_id = self.history_keys[self.history_browse_index]
                    if history_id in self.conversation_history:
                        # 加载用户输入到输入框
                        self.comet_input.setText(self.conversation_history[history_id]["user"])
                        # 同时加载AI回复到回复框
                        self.load_history_conversation(history_id)
                
                return True
                
            elif event.key() == Qt.Key_Down:
                # 下键：向后浏览历史对话
                if not self.conversation_history or self.history_browse_index == -1:
                    return False
                    
                # 更新浏览索引
                if self.history_browse_index > 0:
                    self.history_browse_index -= 1
                    # 获取对应的历史ID
                    history_id = self.history_keys[self.history_browse_index]
                    if history_id in self.conversation_history:
                        # 加载用户输入到输入框
                        self.comet_input.setText(self.conversation_history[history_id]["user"])
                        # 同时加载AI回复到回复框
                        self.load_history_conversation(history_id)
                elif self.history_browse_index == 0:
                    # 回到当前输入
                    self.history_browse_index = -1
                    self.comet_input.setText(self.current_input)
                    # 清空AI回复框
                    self.comet_response.clear()
                
                return True
                
        return super().eventFilter(obj, event)
  
    def toggle_history_panel(self):
        """切换历史记录侧边栏的显示/隐藏 - 改进折叠逻辑"""
        if self.history_panel.width() > 60:  # 当前展开状态
            # 折叠侧边栏，保留最小宽度以便点击按钮
            self.history_panel.setMaximumWidth(30)
            self.history_panel.setMinimumWidth(30)
            self.toggle_history_btn.setText("◀")  # 折叠时显示向右箭头
            # 隐藏历史列表和按钮
            self.history_list.hide()
            self.delete_history_btn.hide()
            self.clear_history_btn.hide()
        else:  # 当前折叠状态
            # 展开侧边栏
            self.history_panel.setMaximumWidth(300)
            self.history_panel.setMinimumWidth(200)
            self.toggle_history_btn.setText("▶")  # 展开时显示向左箭头
            # 显示历史列表和按钮
            self.history_list.show()
            self.delete_history_btn.show()
            self.clear_history_btn.show()
    
    def on_history_item_clicked(self, item):
        """历史记录项被点击时的处理"""
        history_id = item.data(Qt.UserRole)
        self.load_history_conversation(history_id)
        
    def load_config(self):
        """从配置文件加载所有配置（包含API密钥和工作目录）"""
        config_file = "comet_config.json"
        result = {
            'api_key': '',
            'working_directory': ''
        }
        
        if os.path.exists(config_file):
            try:
                with open(config_file, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    
                    # 首先尝试加载加密的API密钥
                    if 'api_key_encrypted' in config:
                        encrypted_key = config.get('api_key_encrypted', '')
                        if encrypted_key:
                            decrypted_key = self.aes_helper.decrypt(encrypted_key)
                            if decrypted_key:
                                result['api_key'] = decrypted_key
                    
                    # 如果没有加密的密钥，尝试加载明文的（兼容旧版本）
                    elif 'api_key' in config:
                        plain_key = config.get('api_key', '').strip()
                        if plain_key:
                            result['api_key'] = plain_key
                    
                    # 加载工作目录配置
                    if 'working_directory' in config:
                        result['working_directory'] = config.get('working_directory', '')
                    
            except Exception as e:
                print(f"读取配置文件失败: {e}")
        
        return result
    
    def save_config(self, api_key=None, working_directory=None):
        """保存配置到文件（包含API密钥和工作目录）"""
        config_file = "comet_config.json"
        
        try:
            # 读取现有配置
            if os.path.exists(config_file):
                with open(config_file, 'r', encoding='utf-8') as f:
                    config = json.load(f)
            else:
                config = {}
            
            # 更新API密钥（如果提供）
            if api_key is not None:
                encrypted_key = self.aes_helper.encrypt(api_key)
                config['api_key_encrypted'] = encrypted_key
                # 移除可能存在的明文API密钥
                if 'api_key' in config:
                    del config['api_key']
            
            # 更新工作目录（如果提供）
            if working_directory is not None:
                config['working_directory'] = working_directory
            
            # 更新时间戳
            config['last_updated'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            
            with open(config_file, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=2, ensure_ascii=False)
            
            return True
        except Exception as e:
            print(f"保存配置文件失败: {e}")
            return False
    
    def load_api_key(self):
        """兼容旧方法：从配置文件加载API密钥"""
        config = self.load_config()
        return config.get('api_key', '')
    
    def save_api_key(self, api_key):
        """兼容旧方法：加密并保存API密钥到配置文件"""
        return self.save_config(api_key=api_key)
    
    def test_api_key(self, api_key):
        """测试API密钥是否有效"""
        if not api_key:
            return False
        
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
                timeout=5
            )
            
            return response.status_code == 200
        except:
            return False
    
    def show_api_key_dialog(self):
        """显示API密钥设置对话框"""
        while True:
            dialog = ApiKeyDialog(self, self.api_key)
            result = dialog.exec_()
            
            if result == 0:  # 用户点击"完成"
                new_api_key = dialog.get_api_key()
                
                if not new_api_key:
                    QMessageBox.warning(self, "输入为空", "请输入API密钥")
                    continue
                
                # 测试新的API密钥
                if self.test_api_key(new_api_key):
                    # 保存API密钥
                    if self.save_api_key(new_api_key):
                        self.api_key = new_api_key
                        QMessageBox.information(self, "成功", "API密钥设置成功！")
                        break
                    else:
                        QMessageBox.warning(self, "保存失败", "保存API密钥失败，请检查配置文件权限")
                else:
                    QMessageBox.warning(self, "连接失败", "API密钥无效，请重新输入")
            else:  # 用户点击"稍后设置"
                if not self.api_key:
                    QMessageBox.warning(self, "注意", "没有有效的API密钥，Comet功能将无法使用。\n您可以在菜单栏的'设置'中随时设置API密钥。")
                break
    
    def set_api_key(self):
        """设置API密钥（菜单调用）"""
        self.show_api_key_dialog()
    
    def set_working_directory(self):
        """设置工作目录（菜单调用）"""
        dialog = WorkingDirectoryDialog(self, self.working_directory)
        if dialog.exec_() == QDialog.Accepted:
            new_dir = dialog.get_directory()
            if new_dir:
                self.working_directory = new_dir
                if self.save_config(working_directory=new_dir):
                    self.console_update_signal.emit(f"工作目录已设置为: {new_dir}", "normal")
                else:
                    QMessageBox.warning(self, "保存失败", "保存工作目录配置失败")
            else:
                self.working_directory = ""
                self.save_config(working_directory="")
                self.console_update_signal.emit("工作目录已清除，将使用默认临时目录", "normal")
            # 更新状态栏显示
            self.update_working_dir_display()
    
    def update_working_dir_display(self):
        """更新状态栏中工作目录的显示"""
        if self.working_directory and os.path.isdir(self.working_directory):
            # 缩短路径显示，只显示最后两级目录
            parts = self.working_directory.replace('\\', '/').split('/')
            if len(parts) > 2:
                display_path = ".../" + "/".join(parts[-2:])
            else:
                display_path = self.working_directory
            self.working_dir_label.setText(f"📂 工作目录: {display_path}")
        else:
            self.working_dir_label.setText("📂 工作目录: 未设置（使用系统临时目录）")
    
    def apply_full_theme(self):
        """应用完整主题"""
        # 应用窗口主题
        self.apply_window_theme()
        
        # 应用编辑器主题
        if self.current_theme == "dark":
            self.editor_panel.apply_dark_theme()
            self.editor_panel.line_number_area.is_dark_theme = True
        else:
            self.editor_panel.apply_light_theme()
            self.editor_panel.line_number_area.is_dark_theme = False
        
        # 应用彗星面板标题
        comet_title = self.findChild(QLabel)
        if comet_title and comet_title.text() == "☄️  Comet":
            if self.current_theme == "dark":
                comet_title.setStyleSheet("""
                    QLabel {
                        font-size: 14px;
                        font-weight: bold;
                        color: #4fc3f7;
                        padding: 5px;
                        border-bottom: 1px solid #3c3c3c;
                    }
                """)
            else:
                comet_title.setStyleSheet("""
                    QLabel {
                        font-size: 14px;
                        font-weight: bold;
                        color: #1565C0;
                        padding: 5px;
                        border-bottom: 1px solid #cccccc;
                    }
                """)
        
        # 应用控制台标题主题
        self.apply_console_title_theme()
        
        # 应用其他部件主题
        self.apply_console_theme()
        self.apply_fix_button_theme()
        self.apply_stop_button_theme()
        self.apply_comet_response_theme()
        self.apply_comet_input_theme()
        self.apply_send_button_theme()
        self.apply_adopt_button_theme()
        self.apply_history_panel_theme()
        
        # 重绘行号区域
        self.editor_panel.line_number_area.update()
    
    def apply_history_panel_theme(self):
        """应用历史面板主题 - 改进折叠状态的样式"""
        if self.current_theme == "dark":
            self.history_panel.setStyleSheet("""
                QWidget {
                    background-color: #252526;
                    border-left: 1px solid #3c3c3c;
                }
                QListWidget {
                    background-color: #1e1e1e;
                    color: #d4d4d4;
                    border: 1px solid #3c3c3c;
                    border-bottom: 1px solid #3c3c3c;
                }
                QListWidget::item:selected {
                    background-color: #264f78;
                }
                QPushButton {
                    background-color: #0d47a1;
                    color: white;
                    padding: 5px;
                }
                QPushButton:hover {
                    background-color: #1565c0;
                }
            """)
        else:
            self.history_panel.setStyleSheet("""
                QWidget {
                    background-color: #f5f5f5;
                    border-left: 1px solid #cccccc;
                }
                QListWidget {
                    background-color: #ffffff;
                    color: #333333;
                    border: 1px solid #cccccc;
                    border-bottom: 1px solid #cccccc;
                }
                QListWidget::item:selected {
                    background-color: #a8d1ff;
                }
                QPushButton {
                    background-color: #2196F3;
                    color: white;
                    padding: 5px;
                }
                QPushButton:hover {
                    background-color: #1976D2;
                }
            """)
        
        # 折叠按钮的特殊样式
        if self.current_theme == "dark":
            self.toggle_history_btn.setStyleSheet("""
                QPushButton {
                    background-color: #424242;
                    color: white;
                    border: 1px solid #5a5a5a;
                    border-radius: 3px;
                }
                QPushButton:hover {
                    background-color: #5a5a5a;
                }
            """)
        else:
            self.toggle_history_btn.setStyleSheet("""
                QPushButton {
                    background-color: #e0e0e0;
                    color: #333333;
                    border: 1px solid #bdbdbd;
                    border-radius: 3px;
                }
                QPushButton:hover {
                    background-color: #d0d0d0;
                }
            """)
    
    def apply_console_theme(self):
        """应用控制台主题 - 添加上下边框"""
        if self.current_theme == "dark":
            self.console_panel.setStyleSheet("""
                QTextBrowser {
                    background-color: #0c0c0c;
                    color: #cccccc;
                    border: 1px solid #3c3c3c;
                    border-top: 1px solid #3c3c3c;
                    border-bottom: 1px solid #3c3c3c;
                }
            """)
            self.console_input.setStyleSheet("""
                QLineEdit {
                    background-color: #1e1e1e;
                    color: #cccccc;
                    border: 1px solid #3c3c3c;
                    border-top: none;
                    font-family: Consolas;
                    font-size: 10px;
                    padding: 2px 5px;
                }
                QLineEdit:disabled {
                    background-color: #2a2a2a;
                    color: #757575;
                    border: 1px solid #3c3c3c;
                    border-top: none;
                }
            """)
        else:
            self.console_panel.setStyleSheet("""
                QTextBrowser {
                    background-color: #f5f5f5;
                    color: #333333;
                    border: 1px solid #cccccc;
                    border-top: 1px solid #cccccc;
                    border-bottom: 1px solid #cccccc;
                }
            """)
            self.console_input.setStyleSheet("""
                QLineEdit {
                    background-color: #ffffff;
                    color: #333333;
                    border: 1px solid #cccccc;
                    border-top: none;
                    font-family: Consolas;
                    font-size: 10px;
                    padding: 2px 5px;
                }
                QLineEdit:disabled {
                    background-color: #f0f0f0;
                    color: #9e9e9e;
                    border: 1px solid #cccccc;
                    border-top: none;
                }
            """)
    
    def apply_console_title_theme(self):
        """应用控制台标题主题"""
        console_title = None
        for child in self.findChildren(QLabel):
            if child.text() == "🖥️  Console":
                console_title = child
                break
        
        if console_title:
            if self.current_theme == "dark":
                console_title.setStyleSheet("""
                    QLabel {
                        font-size: 14px;
                        font-weight: bold;
                        color: #4fc3f7;
                    }
                """)
            else:
                console_title.setStyleSheet("""
                    QLabel {
                        font-size: 14px;
                        font-weight: bold;
                        color: #1565C0;
                    }
                """)
    
    def apply_fix_button_theme(self):
        """应用修复按钮主题"""
        if self.current_theme == "dark":
            self.fix_button.setStyleSheet("""
                QPushButton {
                    background-color: #1b5e20;
                    color: white;
                    border: 1px solid #2e7d32;
                    border-radius: 4px;
                    font-size: 16px;
                }
                QPushButton:hover:enabled {
                    background-color: #2e7d32;
                }
                QPushButton:disabled {
                    background-color: #424242;
                    color: #757575;
                    border: 1px solid #424242;
                }
            """)
        else:
            self.fix_button.setStyleSheet("""
                QPushButton {
                    background-color: #4CAF50;
                    color: white;
                    border: 1px solid #45a049;
                    border-radius: 4px;
                    font-size: 16px;
                }
                QPushButton:hover:enabled {
                    background-color: #45a049;
                }
                QPushButton:disabled {
                    background-color: #e0e0e0;
                    color: #9e9e9e;
                    border: 1px solid #bdbdbd;
                }
            """)
    
    def apply_stop_button_theme(self):
        """应用停止按钮主题"""
        if self.current_theme == "dark":
            self.stop_button.setStyleSheet("""
                QPushButton {
                    background-color: #c62828;
                    color: white;
                    border: 1px solid #d32f2f;
                    border-radius: 4px;
                    font-size: 16px;
                }
                QPushButton:hover:enabled {
                    background-color: #d32f2f;
                }
                QPushButton:disabled {
                    background-color: #424242;
                    color: #757575;
                    border: 1px solid #424242;
                }
            """)
        else:
            self.stop_button.setStyleSheet("""
                QPushButton {
                    background-color: #f44336;
                    color: white;
                    border: 1px solid #e53935;
                    border-radius: 4px;
                    font-size: 16px;
                }
                QPushButton:hover:enabled {
                    background-color: #e53935;
                }
                QPushButton:disabled {
                    background-color: #e0e0e0;
                    color: #9e9e9e;
                    border: 1px solid #bdbdbd;
                }
            """)
    
    def apply_comet_response_theme(self):
        """应用彗星响应区域主题"""
        if self.current_theme == "dark":
            self.comet_response.setStyleSheet("""
                QTextEdit {
                    background-color: #252526;
                    color: #d4d4d4;
                    border: 1px solid #3c3c3c;
                    border-top: 1px solid #3c3c3c;
                    min-height: 200px;
                }
            """)
        else:
            self.comet_response.setStyleSheet("""
                QTextEdit {
                    background-color: #ffffff;
                    color: #333333;
                    border: 1px solid #cccccc;
                    border-top: 1px solid #cccccc;
                    min-height: 200px;
                }
            """)
    
    def apply_comet_input_theme(self):
        """应用彗星输入框主题"""
        if self.current_theme == "dark":
            self.comet_input.setStyleSheet("""
                QLineEdit {
                    padding: 8px;
                    border: 1px solid #3c3c3c;
                    background-color: #252526;
                    color: #d4d4d4;
                }
            """)
        else:
            self.comet_input.setStyleSheet("""
                QLineEdit {
                    padding: 8px;
                    border: 1px solid #cccccc;
                    background-color: #ffffff;
                    color: #333333;
                }
            """)
    
    def apply_send_button_theme(self):
        """应用发送按钮主题"""
        if self.current_theme == "dark":
            self.send_button.setStyleSheet("""
                QPushButton {
                    background-color: #0d47a1;
                    color: white;
                    padding: 8px 16px;
                    border: 1px solid #0d47a1;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #1565c0;
                    border: 1px solid #1565c0;
                }
                QPushButton:disabled {
                    background-color: #424242;
                    color: #757575;
                    border: 1px solid #424242;
                }
            """)
        else:
            self.send_button.setStyleSheet("""
                QPushButton {
                    background-color: #2196F3;
                    color: white;
                    padding: 8px 16px;
                    border: 1px solid #2196F3;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #1976D2;
                    border: 1px solid #1976D2;
                }
                QPushButton:disabled {
                    background-color: #e0e0e0;
                    color: #9e9e9e;
                    border: 1px solid #e0e0e0;
                }
            """)
    
    def apply_adopt_button_theme(self):
        """应用采用按钮主题"""
        if self.current_theme == "dark":
            self.adopt_button.setStyleSheet("""
                QPushButton {
                    background-color: #1b5e20;
                    color: white;
                    padding: 8px 16px;
                    border: 1px solid #1b5e20;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #2e7d32;
                    border: 1px solid #2e7d32;
                }
                QPushButton:disabled {
                    background-color: #424242;
                    color: #757575;
                    border: 1px solid #424242;
                }
            """)
        else:
            self.adopt_button.setStyleSheet("""
                QPushButton {
                    background-color: #4CAF50;
                    color: white;
                    padding: 8px 16px;
                    border: 1px solid #4CAF50;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #45a049;
                    border: 1px solid #45a049;
                }
                QPushButton:disabled {
                    background-color: #e0e0e0;
                    color: #9e9e9e;
                    border: 1px solid #e0e0e0;
                }
            """)
    
    def apply_window_theme(self):
        """应用窗口主题"""
        if self.current_theme == "dark":
            palette = QPalette()
            palette.setColor(QPalette.Window, QColor(30, 30, 30))
            palette.setColor(QPalette.WindowText, Qt.white)
            palette.setColor(QPalette.Base, QColor(25, 25, 25))
            palette.setColor(QPalette.AlternateBase, QColor(30, 30, 30))
            palette.setColor(QPalette.ToolTipBase, Qt.white)
            palette.setColor(QPalette.ToolTipText, Qt.white)
            palette.setColor(QPalette.Text, Qt.white)
            palette.setColor(QPalette.Button, QColor(30, 30, 30))
            palette.setColor(QPalette.ButtonText, Qt.white)
            palette.setColor(QPalette.BrightText, Qt.red)
            palette.setColor(QPalette.Highlight, QColor(0, 122, 204))
            palette.setColor(QPalette.HighlightedText, Qt.black)
            self.setPalette(palette)
        else:
            palette = QPalette()
            palette.setColor(QPalette.Window, QColor(240, 240, 240))
            palette.setColor(QPalette.WindowText, Qt.black)
            palette.setColor(QPalette.Base, QColor(255, 255, 255))
            palette.setColor(QPalette.AlternateBase, QColor(245, 245, 245))
            palette.setColor(QPalette.ToolTipBase, Qt.white)
            palette.setColor(QPalette.ToolTipText, Qt.black)
            self.setPalette(palette)
            
    def create_shared_actions(self):
        """创建所有共享的Action，避免快捷键冲突"""
        # 文件菜单相关的共享action
        self.new_action = QAction("新建", self)
        self.new_action.setShortcut("Ctrl+N")
        self.new_action.triggered.connect(self.new_file)
        
        self.open_action = QAction("打开", self)
        self.open_action.setShortcut("Ctrl+O")
        self.open_action.triggered.connect(self.open_file)
        
        self.save_action = QAction("保存", self)
        self.save_action.setShortcut("Ctrl+S")
        self.save_action.triggered.connect(self.save_code)
        
        self.save_as_action = QAction("另存为", self)
        self.save_as_action.setShortcut("Ctrl+Shift+S")
        self.save_as_action.triggered.connect(self.save_as_file)
        
        # 新增：打包应用action
        self.package_action = QAction("打包应用", self)
        self.package_action.triggered.connect(self.package_app)
        
        self.exit_action = QAction("退出", self)
        self.exit_action.setShortcut("Ctrl+Q")
        self.exit_action.triggered.connect(self.close)
        
        # 编辑菜单相关的共享action
        self.undo_action = QAction("撤销", self)
        self.undo_action.setShortcut("Ctrl+Z")
        self.undo_action.triggered.connect(self.editor_panel.undo)
        
        self.redo_action = QAction("重做", self)
        self.redo_action.setShortcut("Ctrl+Y")
        self.redo_action.triggered.connect(self.editor_panel.redo)
        
        self.comment_action = QAction("注释/取消注释", self)
        self.comment_action.setShortcut("Ctrl+/")
        self.comment_action.triggered.connect(self.toggle_comment)
        
        self.duplicate_action = QAction("复制行", self)
        self.duplicate_action.setShortcut("Ctrl+D")
        self.duplicate_action.triggered.connect(self.duplicate_line)
        
        # 运行相关的共享action
        self.run_action = QAction("运行代码", self)
        self.run_action.setShortcut("Ctrl+Return")
        self.run_action.triggered.connect(self.run_code)
        
        # 主题相关的共享action - 去掉选项框
        self.dark_theme_action = QAction("深色主题", self)
        self.dark_theme_action.triggered.connect(lambda: self.switch_to_dark_theme())
        
        self.light_theme_action = QAction("浅色主题", self)
        self.light_theme_action.triggered.connect(lambda: self.switch_to_light_theme())
        
        # 设置相关的共享action
        self.set_api_key_action = QAction("设置API密钥", self)
        self.set_api_key_action.triggered.connect(self.set_api_key)
        
        # 工作目录相关的共享action
        self.set_working_dir_action = QAction("设置工作目录", self)
        self.set_working_dir_action.triggered.connect(self.set_working_directory)
        
        # 帮助相关的共享action
        self.about_action = QAction("关于PyComet", self)
        self.about_action.triggered.connect(self.show_about)
        
        self.help_action = QAction("使用帮助", self)
        self.help_action.triggered.connect(self.show_help)
    
    def create_menu(self):
        """创建菜单栏"""
        menubar = self.menuBar()
        
        # 文件菜单 - 使用共享的action
        file_menu = menubar.addMenu("文件")
        file_menu.addAction(self.new_action)
        file_menu.addAction(self.open_action)
        file_menu.addAction(self.save_action)
        file_menu.addAction(self.save_as_action)
        file_menu.addSeparator()
        file_menu.addAction(self.package_action)  # 新增打包菜单项
        file_menu.addSeparator()
        file_menu.addAction(self.exit_action)
        
        # 编辑菜单 - 使用共享的action
        edit_menu = menubar.addMenu("编辑")
        edit_menu.addAction(self.undo_action)
        edit_menu.addAction(self.redo_action)
        edit_menu.addSeparator()
        edit_menu.addAction(self.comment_action)
        edit_menu.addAction(self.duplicate_action)
        
        # 运行菜单 - 使用共享的action
        run_menu = menubar.addMenu("运行")
        run_menu.addAction(self.run_action)
        
        # 主题菜单 - 使用共享的action
        theme_menu = menubar.addMenu("主题")
        theme_menu.addAction(self.dark_theme_action)
        theme_menu.addAction(self.light_theme_action)
        
        # 设置菜单 - 使用共享的action
        settings_menu = menubar.addMenu("设置")
        settings_menu.addAction(self.set_api_key_action)
        settings_menu.addAction(self.set_working_dir_action)
        
        # 帮助菜单 - 使用共享的action
        help_menu = menubar.addMenu("帮助")
        help_menu.addAction(self.about_action)
        help_menu.addAction(self.help_action)
        
    def switch_to_dark_theme(self):
        """切换到深色主题"""
        if self.current_theme != "dark":
            self.current_theme = "dark"
            self.apply_full_theme()
    
    def switch_to_light_theme(self):
        """切换到浅色主题"""
        if self.current_theme != "light":
            self.current_theme = "light"
            self.apply_full_theme()
    
    def init_shortcuts(self):
        """初始化快捷键 - 现在不需要了，因为所有快捷键都在共享action中设置了"""
        pass
    
    def init_auto_save(self):
        """初始化自动保存"""
        self.autosave_timer = QTimer()
        self.autosave_timer.timeout.connect(self.autosave)
        self.autosave_timer.start(30000)  # 30秒
        
    def autosave(self):
        """自动保存当前内容 - 将文件保存到工作目录或临时目录"""
        try:
            content = self.editor_panel.toPlainText()
            
            # 确定自动保存文件的位置
            if self.working_directory and os.path.isdir(self.working_directory):
                autosave_path = os.path.join(self.working_directory, ".comet_ide_autosave.py")
            else:
                autosave_path = os.path.join(tempfile.gettempdir(), ".comet_ide_autosave.py")
            
            with open(autosave_path, "w", encoding="utf-8") as f:
                f.write(content)
        except Exception as e:
            self.console_update_signal.emit(f"自动保存失败: {e}", "normal")
    
    def decode_output(self, data):
        """解码子进程输出，处理可能的编码问题"""
        if data is None:
            return ""
        
        # 尝试不同的编码
        encodings = ['utf-8', 'gbk', 'gb2312', 'latin-1']
        
        for encoding in encodings:
            try:
                return data.decode(encoding)
            except (UnicodeDecodeError, AttributeError):
                continue
        
        # 如果所有编码都失败，尝试用replace错误处理
        try:
            return data.decode('utf-8', errors='replace')
        except (UnicodeDecodeError, AttributeError):
            return str(data)
    
    def run_code(self):
        """运行代码"""
        code = self.editor_panel.toPlainText()
        
        if not code.strip():
            self.console_update_signal.emit("没有代码可执行", "normal")
            return
        
        # 清空控制台
        self.console_panel.clear()
        # 禁用修复按钮
        self.fix_button.setEnabled(False)
        self.has_error = False
        
        # 执行时间使用纯文本
        self.console_update_signal.emit(f"执行时间: {datetime.now().strftime('%H:%M:%S')}", "normal")
        
        # 保存当前代码用于可能的修复
        self.current_running_code = code
        
        # 启用停止按钮
        self.stop_button.setEnabled(True)
        self.is_running = True
        
        # === 检测是否需要交互式输入 - 改进版，跳过注释行 ===
        has_input_call = False
        lines = code.split('\n')
        
        for line in lines:
            # 跳过注释行
            stripped_line = line.strip()
            if stripped_line.startswith('#'):
                continue
            
            # 检查是否包含input调用
            if 'input(' in stripped_line:
                has_input_call = True
                break
        
        if has_input_call:
            # 如果检测到 input 调用，则通过自动保存的文件进行交互式执行
            self.execute_with_input(code)
        else:
            # 原有逻辑：在新线程中执行非交互式代码
            self.execute_non_interactive(code)
  
    def execute_with_input(self, code):
        """执行需要用户交互输入的代码 - 通过内置控制台交互"""
        try:
            temp_file_path = self.get_autosave_path()
            with open(temp_file_path, "w", encoding="utf-8") as f:
                f.write(code)

            is_frozen = getattr(sys, "frozen", False)
            python_cmd = sys.executable if not is_frozen else "python"

            # 在Windows打包环境中，使用CREATE_NO_WINDOW标志防止子进程打开新窗口
            creationflags = 0
            if platform.system() == "Windows" and is_frozen:
                creationflags = subprocess.CREATE_NO_WINDOW
            
            # 确定执行目录（使用工作目录）
            cwd = self.working_directory if (self.working_directory and os.path.isdir(self.working_directory)) else None

            self.input_process = subprocess.Popen(
                [python_cmd, temp_file_path],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                cwd=cwd,
                creationflags=creationflags
            )

            self.is_interactive_mode = True
            self.console_input.setEnabled(True)
            self.console_input.clear()
            self.console_input.setFocus()

            def read_stdout():
                for line in self.input_process.stdout:
                    if line:
                        self.console_update_signal.emit(line.rstrip(), "normal")

            def read_stderr():
                for line in self.input_process.stderr:
                    if line:
                        self.console_update_signal.emit(line.rstrip(), "failure")
                        self.has_error = True

            stdout_thread = threading.Thread(target=read_stdout)
            stderr_thread = threading.Thread(target=read_stderr)
            stdout_thread.daemon = True
            stderr_thread.daemon = True
            stdout_thread.start()
            stderr_thread.start()

            def wait_for_process():
                self.input_process.wait()
                stdout_thread.join(timeout=1)
                stderr_thread.join(timeout=1)
                returncode = self.input_process.returncode
                QMetaObject.invokeMethod(self.console_input, "setEnabled", Qt.QueuedConnection, Q_ARG(bool, False))
                self.is_interactive_mode = False
                if returncode == 0:
                    self.console_update_signal.emit("执行完成", "success")
                else:
                    self.console_update_signal.emit(f"执行失败，返回码: {returncode}", "failure")
                    self.has_error = True
                    QMetaObject.invokeMethod(self.fix_button, "setEnabled", Qt.QueuedConnection, Q_ARG(bool, True))
                self.is_running = False
                QMetaObject.invokeMethod(self.stop_button, "setEnabled", Qt.QueuedConnection, Q_ARG(bool, False))
                try:
                    os.unlink(temp_file_path)
                except:
                    pass

            wait_thread = threading.Thread(target=wait_for_process)
            wait_thread.daemon = True
            wait_thread.start()

        except Exception as e:
            self.console_update_signal.emit(f"处理交互式代码失败: {e}", "failure")
            self.has_error = True
            QMetaObject.invokeMethod(self.fix_button, "setEnabled", Qt.QueuedConnection, Q_ARG(bool, True))
            self.is_running = False
            QMetaObject.invokeMethod(self.stop_button, "setEnabled", Qt.QueuedConnection, Q_ARG(bool, False))
            QMetaObject.invokeMethod(self.console_input, "setEnabled", Qt.QueuedConnection, Q_ARG(bool, False))

    def on_console_input_submit(self):
        """处理控制台输入框的提交"""
        if not self.is_interactive_mode or not self.input_process:
            return
        user_input = self.console_input.text()
        if self.input_process.poll() is None:
            try:
                self.input_process.stdin.write(user_input + "\n")
                self.input_process.stdin.flush()
                self.console_update_signal.emit(f">>> {user_input}", "normal")
            except Exception as e:
                self.console_update_signal.emit(f"输入错误: {e}", "failure")
        self.console_input.clear()

    def has_input_calls(self, code):
        """检测代码中是否包含input调用 - 复用运行代码中的检测逻辑"""
        lines = code.split('\n')
        
        for line in lines:
            # 跳过注释行
            stripped_line = line.strip()
            if stripped_line.startswith('#'):
                continue
            
            # 检查是否包含input调用
            if 'input(' in stripped_line:
                return True
        
        return False

    def execute_non_interactive(self, code):
        """执行非交互式代码 - 修复打包后 stdin 丢失问题"""
        # 确定临时文件创建位置（优先使用工作目录）
        if self.working_directory and os.path.isdir(self.working_directory):
            temp_dir = self.working_directory
        else:
            temp_dir = tempfile.gettempdir()
        
        # 在指定目录创建临时文件
        fd, temp_file = tempfile.mkstemp(suffix='.py', prefix='comet_', dir=temp_dir, text=True)
        try:
            os.write(fd, code.encode('utf-8'))
        finally:
            os.close(fd)
        
        # 判断是否处于打包环境
        is_frozen = getattr(sys, 'frozen', False)
        
        # 在新线程中执行代码
        def execute():
            try:
                # 选择正确的Python解释器
                if is_frozen:
                    python_cmd = 'python'
                else:
                    python_cmd = sys.executable
                                
                # 在Windows打包环境中，使用CREATE_NO_WINDOW标志防止子进程打开新窗口
                creationflags = 0
                if platform.system() == "Windows" and is_frozen:
                    creationflags = subprocess.CREATE_NO_WINDOW

                # 确定执行目录（使用工作目录）
                cwd = self.working_directory if (self.working_directory and os.path.isdir(self.working_directory)) else None

                # 使用subprocess.Popen执行
                if is_frozen:
                    self.non_interactive_process = subprocess.Popen(
                        [python_cmd, temp_file],
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                        bufsize=1,
                        cwd=cwd,
                        creationflags=creationflags
                    )
                else:
                    self.non_interactive_process = subprocess.Popen(
                        [python_cmd, temp_file],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                        bufsize=1,
                        cwd=cwd,
                        creationflags=creationflags
                    )
                
                # 实时读取输出
                stdout_lines = []
                stderr_lines = []
                
                def read_stdout():
                    for line in self.non_interactive_process.stdout:
                        if line:
                            stdout_lines.append(line)
                            self.console_update_signal.emit(line.rstrip(), "normal")
                
                def read_stderr():
                    for line in self.non_interactive_process.stderr:
                        if line:
                            stderr_lines.append(line)
                            self.console_update_signal.emit(line.rstrip(), "failure")
                            self.has_error = True
                
                # 创建线程读取输出
                stdout_thread = threading.Thread(target=read_stdout)
                stderr_thread = threading.Thread(target=read_stderr)
                stdout_thread.daemon = True
                stderr_thread.daemon = True
                stdout_thread.start()
                stderr_thread.start()
                
                # 等待进程结束
                self.non_interactive_process.wait()
                
                # 等待输出线程结束
                stdout_thread.join(timeout=1)
                stderr_thread.join(timeout=1)
                
                returncode = self.non_interactive_process.returncode
                
                if returncode == 0:
                    self.console_update_signal.emit("执行完成", "success")
                else:
                    self.console_update_signal.emit(f"执行失败，返回码: {returncode}", "failure")
                    self.has_error = True
                
                # 如果有错误，启用修复按钮
                if self.has_error:
                    QMetaObject.invokeMethod(self.fix_button, "setEnabled", Qt.QueuedConnection, Q_ARG(bool, True))
                
            except FileNotFoundError as e:
                if is_frozen and 'python' in str(e):
                    self.console_update_signal.emit("错误: 在打包环境中未找到系统Python解释器。", "failure")
                    self.console_update_signal.emit("请确保Python已安装并添加到系统PATH中。", "failure")
                else:
                    self.console_update_signal.emit(f"执行错误: {e}", "failure")
                self.has_error = True
                QMetaObject.invokeMethod(self.fix_button, "setEnabled", Qt.QueuedConnection, Q_ARG(bool, True))
            except Exception as e:
                self.console_update_signal.emit(f"执行错误: {e}", "failure")
                self.has_error = True
                QMetaObject.invokeMethod(self.fix_button, "setEnabled", Qt.QueuedConnection, Q_ARG(bool, True))
            finally:
                # 发送进程完成信号
                self.process_finished_signal.emit()
                
                try:
                    os.unlink(temp_file)
                except:
                    pass
        
        thread = threading.Thread(target=execute)
        thread.daemon = True
        thread.start()
   
    def stop_running(self):
        """强制停止正在运行的程序"""
        if not self.is_running:
            return
        
        self.console_update_signal.emit("正在停止程序...", "normal")
        
        # 停止交互式进程
        if self.input_process and self.input_process.poll() is None:
            try:
                self.input_process.terminate()
                time.sleep(0.5)
                if self.input_process.poll() is None:
                    self.input_process.kill()
                # 修改：不显示错误信息，改为普通提示
                self.console_update_signal.emit("程序已强制停止", "normal")
            except:
                self.console_update_signal.emit("停止程序时发生异常", "normal")
        
        # 停止非交互式进程
        if self.non_interactive_process and self.non_interactive_process.poll() is None:
            try:
                self.non_interactive_process.terminate()
                time.sleep(0.5)
                if self.non_interactive_process.poll() is None:
                    self.non_interactive_process.kill()
                # 修改：不显示错误信息，改为普通提示
                self.console_update_signal.emit("程序已强制停止", "normal")
            except:
                self.console_update_signal.emit("停止程序时发生异常", "normal")
        
        # 更新状态
        self.is_running = False
        self.stop_button.setEnabled(False)
        
        # === 关键修改：注释掉以下两行，防止强制停止被误判为程序错误 ===
        # self.has_error = True
        # QMetaObject.invokeMethod(self.fix_button, "setEnabled", Qt.QueuedConnection, Q_ARG(bool, True))
    
    def on_process_finished(self):
        """进程完成后的处理"""
        self.is_running = False
        self.stop_button.setEnabled(False)
    
    def update_console(self, text, color_type="normal"):
        """更新控制台显示（线程安全）"""
        # 严格区分信息类型
        if color_type == "success":
            # 成功信息：使用带颜色的HTML
            self.console_panel.append(f'<font color="#4CAF50"><b>{text}</b></font>')
        elif color_type == "failure":
            # 错误信息：使用带颜色的HTML
            self.console_panel.append(f'<font color="#2196F3">{text}</font>')
        else:
            # 普通文本：完全使用纯文本
            self.console_panel.append(text)
        
        # 滚动到底部
        self.console_panel.verticalScrollBar().setValue(
            self.console_panel.verticalScrollBar().maximum()
        )
        
    def send_fix_request(self):
        """发送错误修复请求到AI助手"""
        if not hasattr(self, 'current_running_code') or not self.current_running_code.strip():
            QMessageBox.warning(self, "无代码", "没有可修复的代码")
            return
        
        # 检查API密钥
        if not self.api_key:
            QMessageBox.warning(self, "无API密钥", "请先在菜单栏的'设置'中设置API密钥")
            return
        
        # 获取控制台中的错误信息
        console_content = self.console_panel.toPlainText()
        error_lines = []
        for line in console_content.split('\n'):
            if "执行失败" in line or "执行错误" in line or "执行超时" in line or "Traceback" in line or "Error" in line.lower() or "Exception" in line:
                error_lines.append(line)
        
        error_info = '\n'.join(error_lines[-10:])  # 取最后10行错误信息
        
        # 禁用发送按钮，显示状态
        self.send_button.setEnabled(False)
        self.send_button.setText("修复中...")
        self.comet_response.setText("Comet正在分析错误并修复...")
        self.adopt_button.setEnabled(False)
        
        # 标记这是修复模式
        self.is_fix_mode = True
        
        # 构建修复提示词
        prompt = f"""请修复以下Python代码中的错误：

原始代码：
{self.current_running_code}

错误信息：
{error_info}

请遵循以下规则：
1. 原有无错误的代码保持不变，仅修改有错误的地方
2. 有错误的代码应保持最小改动与极简风格，且完整可执行
3. 在关键修复处添加注释说明
4. 仅提供代码与注释，不需要多余的文字说明"""
        
        # API配置
        API_KEY = self.api_key
        URL = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
        
        # 准备请求数据
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {API_KEY}"
        }
        
        data = {
            "model": "glm-4-flash",
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "stream": False
        }
        
        # 在新线程中发送请求
        def make_request():
            try:
                response = requests.post(URL, headers=headers, json=data, timeout=30)
                
                if response.status_code == 200:
                    result = response.json()
                    ai_response = result["choices"][0]["message"]["content"]
                    # 发送信号更新UI
                    self.comet_response_signal.emit(ai_response)
                else:
                    error_msg = f"API请求失败: {response.status_code}\n{response.text}"
                    self.comet_error_signal.emit(error_msg)
                    
            except Exception as e:
                error_msg = f"请求错误: {str(e)}"
                self.comet_error_signal.emit(error_msg)
            
            # 请求完成，启用发送按钮
            self.request_finished_signal.emit()
        
        thread = threading.Thread(target=make_request)
        thread.daemon = True
        thread.start()
    
    def send_to_comet(self):
        """发送请求到AI助手 - 添加自动清空输入框"""
        user_input = self.comet_input.text().strip()
        if not user_input:
            QMessageBox.warning(self, "输入为空", "请输入您的要求")
            return
        
        # 检查API密钥
        if not self.api_key:
            QMessageBox.warning(self, "无API密钥", "请先在菜单栏的'设置'中设置API密钥")
            return
        
        # 禁用发送按钮，显示状态
        self.send_button.setEnabled(False)
        self.send_button.setText("思考中...")
        self.comet_response.setText("Comet正在思考...")
        self.adopt_button.setEnabled(False)
        
        # 重置修复模式标志
        self.is_fix_mode = False
        
        # 保存当前输入框内容（用于重置浏览索引时恢复）
        self.current_input = user_input
        
        # 重置浏览索引
        self.history_browse_index = -1
        
        # 构建提示词
        base_prompt = f"""请严格遵守以下规则：要求是{user_input}。请根据要求只输出极简风格的python代码，并搭配逐行注释。"""
        
        final_prompt = base_prompt
        if hasattr(self, 'attach_code_checkbox') and self.attach_code_checkbox.isChecked():
            current_code = self.editor_panel.toPlainText()
            if current_code.strip():
                final_prompt = f"""{base_prompt}

    当前编辑器中的代码如下，可供参考：

    {current_code}

    """
        
        # 保存用户输入（用于后续添加到历史）
        self.last_user_input = user_input
        
        # API配置
        API_KEY = self.api_key
        URL = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
        
        # 准备请求数据
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {API_KEY}"
        }
        
        data = {
            "model": "glm-4-flash",
            "messages": [
                {"role": "user", "content": final_prompt}
            ],
            "stream": False
        }
        
        # 在新线程中发送请求
        def make_request():
            try:
                response = requests.post(URL, headers=headers, json=data, timeout=30)
                
                if response.status_code == 200:
                    result = response.json()
                    ai_response = result["choices"][0]["message"]["content"]
                    # 添加到历史记录
                    self.add_to_history(self.last_user_input, ai_response)
                    # 发送信号更新UI
                    self.comet_response_signal.emit(ai_response)
                else:
                    error_msg = f"API请求失败: {response.status_code}\n{response.text}"
                    self.comet_error_signal.emit(error_msg)
                    
            except Exception as e:
                error_msg = f"请求错误: {str(e)}"
                self.comet_error_signal.emit(error_msg)
            
            # 请求完成，启用发送按钮
            self.request_finished_signal.emit()
        
        thread = threading.Thread(target=make_request)
        thread.daemon = True
        thread.start()
  
    def update_comet_response(self, response_text):
        """更新AI响应显示（线程安全）"""
        # 统一处理：去掉可能存在的首尾格式说明行
        lines = response_text.strip().split('\n')
        if len(lines) > 2:
            # 去掉第一行和最后一行
            cleaned_text = '\n'.join(lines[1:-1])
        else:
            cleaned_text = response_text

        self.comet_response.setText(cleaned_text)
        self.adopt_button.setEnabled(True)
    
    def update_comet_error(self, error_text):
        """更新AI错误显示（线程安全）"""
        self.comet_response.setText(error_text)
    
    def enable_send_button(self):
        """启用发送按钮（线程安全）- 添加清空输入框"""
        self.send_button.setEnabled(True)
        self.send_button.setText("发送")
        # 新增：自动清空输入框
        self.comet_input.clear()
    
    def adopt_code(self):
        """采用AI生成的代码 - 修复模式支持撤销/重做"""
        ai_code = self.comet_response.toPlainText()
        if not ai_code.strip():
            QMessageBox.warning(self, "无内容", "没有可采用的代码")
            return
        
        # 检查是否是修复模式
        if hasattr(self, 'is_fix_mode') and self.is_fix_mode:
            # 修复模式：替换所有代码，但支持撤销/重做
            cursor = self.editor_panel.textCursor()
            
            # 开始一个编辑块，这样整个替换操作被视为一个撤销操作
            cursor.beginEditBlock()
            
            try:
                # 选中整个文档
                cursor.movePosition(QTextCursor.Start)
                cursor.movePosition(QTextCursor.End, QTextCursor.KeepAnchor)
                
                # 插入修复后的代码（这会替换选中的整个文档）
                cursor.insertText(ai_code)
                
                # 在控制台中显示提示
                self.console_update_signal.emit("已用修复后的代码替换当前所有代码", "success")
            finally:
                # 结束编辑块
                cursor.endEditBlock()
            
            # 重置修复模式标志
            self.is_fix_mode = False
        else:
            # 普通模式：在光标处插入
            cursor = self.editor_panel.textCursor()
            
            # 检查光标是否在行首
            cursor_position = cursor.position()
            cursor.movePosition(QTextCursor.StartOfLine)
            line_start_position = cursor.position()
            cursor.insertText(ai_code)
            
    def toggle_comment(self):
        """注释/取消注释当前行或选中行"""
        cursor = self.editor_panel.textCursor()
        
        if cursor.hasSelection():
            start = cursor.selectionStart()
            end = cursor.selectionEnd()
            
            # 获取选中的文本块
            cursor.setPosition(start)
            cursor.movePosition(QTextCursor.StartOfBlock)
            start_block = cursor.block().blockNumber()
            
            cursor.setPosition(end)
            cursor.movePosition(QTextCursor.StartOfBlock)
            end_block = cursor.block().blockNumber()
            
            # 获取所有行
            lines = self.editor_panel.toPlainText().split('\n')
            
            # 检查是否所有行都已注释
            all_commented = all(line.strip().startswith('#') for i, line in enumerate(lines) 
                              if start_block <= i <= end_block and line.strip())
            
            # 添加或移除注释
            for i in range(start_block, end_block + 1):
                if i < len(lines):
                    if all_commented:
                        # 移除注释
                        if lines[i].strip().startswith('#'):
                            # 找到第一个#的位置
                            for j, ch in enumerate(lines[i]):
                                if ch == '#':
                                    # 检查#后面是否有一个空格
                                    if j+1 < len(lines[i]) and lines[i][j+1] == ' ':
                                        # 去掉#和后面的一个空格
                                        lines[i] = lines[i][:j] + lines[i][j+2:]
                                    else:
                                        # 只去掉#
                                        lines[i] = lines[i][:j] + lines[i][j+1:]
                                    break
                    else:
                        # 添加注释
                        lines[i] = '# ' + lines[i] if lines[i].strip() else lines[i]
            
            # 更新文本
            cursor.select(QTextCursor.Document)
            cursor.insertText('\n'.join(lines))
            
            # 恢复选中状态
            cursor.setPosition(self.editor_panel.document().findBlockByNumber(start_block).position())
            for _ in range(end_block - start_block):
                cursor.movePosition(QTextCursor.NextBlock, QTextCursor.KeepAnchor)
            cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
            self.editor_panel.setTextCursor(cursor)
        else:
            # 没有选中文本，处理当前行
            cursor.movePosition(QTextCursor.StartOfBlock)
            cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
            line = cursor.selectedText()
            
            if line.strip().startswith('#'):
                # 移除注释
                # 找到第一个#的位置
                for j, ch in enumerate(line):
                    if ch == '#':
                        # 检查#后面是否有一个空格
                        if j+1 < len(line) and line[j+1] == ' ':
                            # 去掉#和后面的一个空格
                            new_line = line[:j] + line[j+2:]
                        else:
                            # 只去掉#
                            new_line = line[:j] + line[j+1:]
                        cursor.insertText(new_line)
                        break
            else:
                # 添加注释
                cursor.insertText('# ' + line)
    
    def duplicate_line(self):
        """复制当前行到下一行"""
        cursor = self.editor_panel.textCursor()
        cursor.select(QTextCursor.LineUnderCursor)
        line_text = cursor.selectedText()
        
        cursor.movePosition(QTextCursor.EndOfLine)
        cursor.insertText('\n' + line_text)
        
        # 移动到新行开头
        cursor.movePosition(QTextCursor.Down)
        cursor.movePosition(QTextCursor.StartOfLine)
        self.editor_panel.setTextCursor(cursor)
    
    def get_autosave_path(self):
        """获取自动保存文件的路径"""
        if self.working_directory and os.path.isdir(self.working_directory):
            return os.path.join(self.working_directory, ".comet_ide_autosave.py")
        else:
            return os.path.join(tempfile.gettempdir(), ".comet_ide_autosave.py")
    
    def save_code(self):
        """保存代码到自动保存文件"""
        try:
            content = self.editor_panel.toPlainText()
            autosave_path = self.get_autosave_path()
            with open(autosave_path, "w", encoding="utf-8") as f:
                f.write(content)
            
            self.console_update_signal.emit(f"代码已保存到自动保存文件: {autosave_path}", "normal")
        except Exception as e:
            QMessageBox.critical(self, "保存失败", f"保存文件时出错: {e}")
    
    def save_as_file(self):
        """另存为文件"""
        file_path, _ = QFileDialog.getSaveFileName(
            self, "另存为", "", "Python文件 (*.py);;所有文件 (*)"
        )
        
        if file_path:
            try:
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(self.editor_panel.toPlainText())
                self.console_update_signal.emit(f"代码已保存到: {file_path}", "normal")
            except Exception as e:
                QMessageBox.critical(self, "保存失败", f"保存文件时出错: {e}")
    
    def open_file(self):
        """打开文件 - 增加初始化自动补全词汇，设置工作目录为文件所在目录"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "打开文件", "", "Python文件 (*.py);;所有文件 (*)"
        )
        
        if file_path:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                    self.editor_panel.setPlainText(content)
                    # 初始化自动补全词汇
                    self.editor_panel.completer.clear_dynamic()
                    self.editor_panel.completer.update_from_text(content)
                
                # 将文件所在目录设置为工作目录
                file_dir = os.path.dirname(os.path.abspath(file_path))
                self.working_directory = file_dir
                self.save_config(working_directory=file_dir)
                self.update_working_dir_display()
                
                self.console_update_signal.emit(f"已打开文件: {file_path}", "normal")
                self.console_update_signal.emit(f"工作目录已设置为: {file_dir}", "normal")
            except Exception as e:
                QMessageBox.critical(self, "打开失败", f"打开文件时出错: {e}")
    
    def new_file(self):
        """新建文件 - 清除工作目录"""
        self.editor_panel.clear()
        # 清空动态关键词集合
        self.editor_panel.completer.clear_dynamic()
        # 清除工作目录设置
        self.working_directory = ""
        self.save_config(working_directory="")
        self.update_working_dir_display()
    
    def package_app(self):
        """打包应用程序 - 改进版，检测输入调用并分配不同打包指令"""
        # 1. 获取当前代码
        current_code = self.editor_panel.toPlainText()
        
        if not current_code.strip():
            QMessageBox.warning(self, "无代码", "编辑器中没有代码，无法打包")
            return
        
        # 2. 检测代码中是否包含input调用
        has_input = self.has_input_calls(current_code)
        
        # 3. 显示打包配置对话框
        dialog = PackageDialog(self)
        if dialog.exec_() != QDialog.Accepted:
            return
        
        # 4. 获取用户输入的打包信息
        app_name, icon_path = dialog.get_package_info()
        
        if not app_name:
            QMessageBox.warning(self, "输入错误", "应用名称不能为空")
            return
        
        # 5. 在控制台显示开始打包信息
        self.console_update_signal.emit("=" * 50, "normal")
        self.console_update_signal.emit(f"开始打包应用: {app_name}", "normal")
        
        # 根据检测结果显示不同提示
        if has_input:
            self.console_update_signal.emit("检测到input()调用，将使用--console模式打包", "normal")
        else:
            self.console_update_signal.emit("未检测到input()调用，将使用--windowed模式打包", "normal")
        
        self.console_update_signal.emit("=" * 50, "normal")
        
        # 6. 确保自动保存文件是最新的
        try:
            autosave_path = self.get_autosave_path()
            with open(autosave_path, 'w', encoding='utf-8') as f:
                f.write(current_code)
            self.console_update_signal.emit(f"✓ 已更新自动保存文件: {autosave_path}", "normal")
        except Exception as e:
            self.console_update_signal.emit(f"✗ 更新自动保存文件失败: {e}", "failure")
            return
        
        # 7. 处理图标文件
        icon_dest = None
        if icon_path and os.path.exists(icon_path):
            try:
                import shutil
                original_icon_name = os.path.basename(icon_path)
                icon_dest = original_icon_name
                
                shutil.copy2(icon_path, icon_dest)
                self.console_update_signal.emit(f"✓ 已复制图标文件: {icon_dest}", "normal")
            except Exception as e:
                self.console_update_signal.emit(f"✗ 复制图标文件失败: {e}", "failure")
                icon_dest = None
        
        # 8. 在新线程中执行打包，传递has_input参数
        thread = threading.Thread(target=self.execute_packaging_thread, 
                                 args=(app_name, icon_dest, has_input))
        thread.daemon = True
        thread.start()

    def execute_packaging_thread(self, app_name, icon_dest, has_input):
        """执行打包的线程函数 - 根据是否有input调用使用不同指令"""
        try:
            # 1. 检查pyinstaller是否已安装
            self.console_update_signal.emit("检查pyinstaller安装状态...", "normal")
            if not self.check_pyinstaller():
                self.console_update_signal.emit("打包失败：pyinstaller相关错误", "failure")
                return
            
            # 获取自动保存文件路径
            autosave_path = self.get_autosave_path()
            
            # 2. 构建pyinstaller命令，传递has_input参数和autosave_path
            pyinstaller_cmd = self.build_pyinstaller_command(app_name, icon_dest, has_input, autosave_path)
            
            # 3. 执行打包命令
            self.console_update_signal.emit("正在执行打包命令...", "normal")
            self.console_update_signal.emit(f"命令: {' '.join(pyinstaller_cmd)}", "normal")
            
            success = self.run_pyinstaller_command(pyinstaller_cmd)
            
            if not success:
                return
            
            # 4. 整理打包结果
            self.console_update_signal.emit("整理打包结果...", "normal")
            self.organize_package_results(app_name, icon_dest)
            
        except Exception as e:
            self.console_update_signal.emit(f"打包过程发生未预期错误: {e}", "failure")
            import traceback
            traceback_str = traceback.format_exc()
            self.console_update_signal.emit(f"详细错误信息: {traceback_str}", "failure")

    def check_pyinstaller(self):
        """检查并安装pyinstaller - 改进版，支持打包环境"""
        try:
            # 判断是否处于打包环境
            is_frozen = getattr(sys, 'frozen', False)
            
            if is_frozen:
                # 打包环境中，使用系统Python检查pyinstaller
                python_cmd = 'python'
            else:
                # 开发环境中，使用当前解释器
                python_cmd = sys.executable
            
            # 尝试检查pyinstaller是否可用
            result = subprocess.run(
                [python_cmd, "-c", "import PyInstaller; print('PyInstaller version:', PyInstaller.__version__)"],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            if result.returncode == 0:
                self.console_update_signal.emit(f"✓ pyinstaller 已安装 ({result.stdout.strip()})", "normal")
                return True
            else:
                self.console_update_signal.emit("检测到pyinstaller未安装，正在自动安装...", "normal")
                
                # 安装pyinstaller
                install_cmd = [python_cmd, "-m", "pip", "install", "pyinstaller"]
                
                process = subprocess.Popen(
                    install_cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    bufsize=1
                )
                
                # 实时显示安装进度
                for line in process.stdout:
                    if line:
                        self.console_update_signal.emit(line.strip(), "normal")
                
                process.wait()
                
                if process.returncode == 0:
                    self.console_update_signal.emit("✓ pyinstaller 安装成功", "success")
                    return True
                else:
                    error_output = process.stderr.read()
                    self.console_update_signal.emit(f"✗ pyinstaller 安装失败: {error_output}", "failure")
                    return False
                    
        except subprocess.TimeoutExpired:
            self.console_update_signal.emit("✗ 检查pyinstaller超时", "failure")
            return False
        except Exception as e:
            self.console_update_signal.emit(f"✗ 检查pyinstaller时发生错误: {e}", "failure")
            return False
   
    def build_pyinstaller_command(self, app_name, icon_dest, has_input, autosave_path):
        """构建pyinstaller命令 - 根据是否有input调用分配不同指令"""
        cmd = ["pyinstaller"]
        
        # 根据检测结果使用不同的打包指令
        if has_input:
            # 有input调用，使用--console模式
            cmd.append("--console")
        else:
            # 无input调用，使用--windowed模式
            cmd.append("--windowed")
        
        # 添加其他参数
        cmd.extend([
            "--onefile",    # 单文件
            "--clean",      # 清理缓存
            "--noconfirm",  # 不确认覆盖
        ])
        
        # 添加名称参数
        cmd.append(f'--name="{app_name}"')
        
        # 添加图标参数（如果提供了图标文件）
        if icon_dest and os.path.exists(icon_dest):
            cmd.append(f'--icon="{icon_dest}"')
            # 添加数据文件
            cmd.append(f'--add-data "{icon_dest};."')
        
        # 添加主文件（使用自动保存文件）
        cmd.append(f'"{autosave_path}"')
        
        return cmd

    def run_pyinstaller_command(self, cmd, is_frozen=False):
        """执行pyinstaller命令 - 改进版，支持打包环境"""
        import subprocess
        
        # 判断是否处于打包环境
        if is_frozen:
            # 打包环境中，需要特别注意
            self.console_update_signal.emit("注意：当前处于打包环境，正在通过系统Python执行pyinstaller", "normal")
        
        # 在Windows上需要将命令列表转换为字符串
        if platform.system() == "Windows":
            # 在Windows上，我们需要特殊处理包含空格的参数
            cmd_str = " ".join(cmd)
            process = subprocess.Popen(
                cmd_str,
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
        else:
            # 在非Windows系统上
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1
            )
        
        # 创建线程来读取输出
        def read_output(stream, output_type="stdout"):
            for line in stream:
                if line:
                    # 过滤掉一些冗长的信息
                    if "INFO:" in line and "PyInstaller" in line:
                        continue
                    if "DEBUG:" in line:
                        continue
                    
                    line = line.rstrip()
                    if output_type == "stderr" and "WARNING:" not in line:
                        self.console_update_signal.emit(f"错误: {line}", "failure")
                    elif "WARNING:" in line:
                        self.console_update_signal.emit(f"警告: {line.replace('WARNING:', '').strip()}", "normal")
                    elif "INFO:" in line:
                        self.console_update_signal.emit(f"信息: {line.replace('INFO:', '').strip()}", "normal")
                    else:
                        self.console_update_signal.emit(line, "normal")
        
        stdout_thread = threading.Thread(target=read_output, args=(process.stdout, "stdout"))
        stderr_thread = threading.Thread(target=read_output, args=(process.stderr, "stderr"))
        stdout_thread.daemon = True
        stderr_thread.daemon = True
        stdout_thread.start()
        stderr_thread.start()
        
        # 等待进程结束
        process.wait()
        
        # 等待输出线程结束
        stdout_thread.join(timeout=2)
        stderr_thread.join(timeout=2)
        
        if process.returncode == 0:
            self.console_update_signal.emit("✓ 打包命令执行成功", "success")
            return True
        else:
            self.console_update_signal.emit(f"✗ 打包命令执行失败，返回码: {process.returncode}", "failure")
            return False
   
    def organize_package_results(self, app_name, icon_dest):
        """整理打包结果"""
        try:
            import shutil
            import os
            
            # 1. 创建项目文件夹
            project_folder = app_name
            if os.path.exists(project_folder):
                # 如果文件夹已存在，先删除
                shutil.rmtree(project_folder)
            
            os.makedirs(project_folder, exist_ok=True)
            self.console_update_signal.emit(f"✓ 创建项目文件夹: {project_folder}", "normal")
            
            # 2. 检查打包生成的文件
            files_to_move = []
            
            # 检查dist文件夹
            dist_folder = "dist"
            if os.path.exists(dist_folder):
                exe_file = os.path.join(dist_folder, f"{app_name}.exe")
                if os.path.exists(exe_file):
                    # 移动整个dist文件夹
                    dest_dist = os.path.join(project_folder, "dist")
                    shutil.move(dist_folder, dest_dist)
                    files_to_move.append("dist")
                    
                    # 显示可执行文件信息
                    file_size = os.path.getsize(os.path.join(dest_dist, f"{app_name}.exe")) / (1024 * 1024)
                    self.console_update_signal.emit(f"✓ 可执行文件: {app_name}.exe ({file_size:.2f} MB)", "success")
                else:
                    # 如果没找到exe文件，但dist文件夹存在，仍然移动
                    dest_dist = os.path.join(project_folder, "dist")
                    shutil.move(dist_folder, dest_dist)
                    files_to_move.append("dist")
            else:
                self.console_update_signal.emit("✗ 未找到dist文件夹", "failure")
            
            # 3. 检查build文件夹
            build_folder = "build"
            if os.path.exists(build_folder):
                dest_build = os.path.join(project_folder, "build")
                shutil.move(build_folder, dest_build)
                files_to_move.append("build")
            
            # 4. 检查.spec文件
            spec_file = f"{app_name}.spec"
            if os.path.exists(spec_file):
                dest_spec = os.path.join(project_folder, spec_file)
                shutil.move(spec_file, dest_spec)
                files_to_move.append(spec_file)
            
            # 5. 移动图标文件到dist文件夹
            if icon_dest and os.path.exists(icon_dest):
                # 先检查dist是否已移动到项目文件夹
                project_dist = os.path.join(project_folder, "dist")
                if os.path.exists(project_dist):
                    dest_icon = os.path.join(project_dist, icon_dest)
                    shutil.move(icon_dest, dest_icon)
                    self.console_update_signal.emit(f"✓ 图标文件已移动到: {dest_icon}", "normal")
                else:
                    # 如果dist不在项目文件夹，就放在当前目录
                    self.console_update_signal.emit(f"图标文件保留在: {icon_dest}", "normal")
            
            # 6. 输出最终结果
            if files_to_move:
                self.console_update_signal.emit("=" * 50, "normal")
                self.console_update_signal.emit(f"✓ 打包完成！", "success")
                self.console_update_signal.emit(f"项目文件夹: {project_folder}", "normal")
                self.console_update_signal.emit(f"已包含: {', '.join(files_to_move)}", "normal")
                
                # 显示可执行文件路径
                exe_path = os.path.join(project_folder, "dist", f"{app_name}.exe")
                if os.path.exists(exe_path):
                    self.console_update_signal.emit(f"可执行文件: {exe_path}", "normal")
                
                self.console_update_signal.emit("=" * 50, "normal")
            else:
                self.console_update_signal.emit("✗ 未找到任何打包生成的文件", "failure")
                
        except Exception as e:
            self.console_update_signal.emit(f"✗ 整理打包结果时发生错误: {e}", "failure")
            import traceback
            traceback_str = traceback.format_exc()
            self.console_update_signal.emit(f"详细错误: {traceback_str}", "failure")

    def show_about(self):
        """显示关于对话框 - 简洁版本"""
        about_text = """
        <div style="text-align: center; padding: 20px;">
            <h2 style="color: #4CAF50;">PyComet 1.5.0</h2>
            <p><b>一个轻量级的Python集成开发环境</b></p>
            <p>© 2026 PyComet</p>
        </div>
        
        <h3>✨ 1.5.0版本新增功能：</h3>
        <ul>
            <li><b>引号和括号自动补全</b> - 输入时自动补全并定位光标</li>
            <li><b>优化的input检测</b> - 跳过注释行检测input()函数</li>
            <li><b>Comet历史对话浏览</b> - 上下键浏览历史对话</li>
        </ul>
        
        <h3>🔑 核心功能：</h3>
        <ul>
            <li>Python代码编辑与运行</li>
            <li>AI代码生成与修复（Comet助手）</li>
            <li>对话历史管理（最多50条）</li>
            <li>深色/浅色主题切换</li>
            <li>应用打包功能</li>
        </ul>
        
        <h3>⌨️ 常用快捷键：</h3>
        <ul>
            <li>运行代码：Ctrl+Enter</li>
            <li>保存文件：Ctrl+S</li>
            <li>注释/取消注释：Ctrl+/</li>
            <li>浏览历史对话：↑↓（在Comet输入框）</li>
        </ul>
        
        <div style="margin-top: 20px; text-align: center; color: #666; font-size: 12px;">
            需要Python 3.7+ 和 智谱AI API密钥
        </div>
        """
        
        QMessageBox.about(self, "关于PyComet", about_text)

    def show_help(self):
        """显示帮助对话框 - 更新包含所有新功能"""
        help_text = """
    <h2>PyComet 使用帮助</h2>
    
    <h3>基本操作:</h3>
    <ul>
        <li><b>运行代码:</b> 点击菜单栏的运行->运行代码或按Ctrl+Enter</li>
        <li><b>打开文件:</b> 点击菜单栏的文件->打开或按Ctrl+O</li>
        <li><b>保存文件:</b> 点击菜单栏的文件->保存或按Ctrl+S</li>
        <li><b>另存为文件:</b> 点击菜单栏的文件->另存为或按Ctrl+Shift+S</li>
        <li><b>打包应用:</b> 点击菜单栏的文件->打包应用</li>
    </ul>
    
    <h3>编辑快捷键:</h3>
    <ul>
        <li><b>注释/取消注释:</b> Ctrl+/</li>
        <li><b>复制行:</b> Ctrl+D</li>
        <li><b>撤销:</b> Ctrl+Z</li>
        <li><b>重做:</b> Ctrl+Y 或 Ctrl+Shift+Z</li>
        <li><b>增加缩进:</b> Tab</li>
        <li><b>减少缩进:</b> Ctrl+Tab</li>
        <li><b>放大字体:</b> Ctrl++ 或 Ctrl+滚轮向上</li>
        <li><b>缩小字体:</b> Ctrl+- 或 Ctrl+滚轮向下</li>
    </ul>
    
    <h3>AI助手(Comet):</h3>
    <ul>
        <li>在右侧Comet面板的输入框中描述您的需求</li>
        <li>点击"发送"按钮或按Enter键提交</li>
        <li>AI生成的代码会显示在响应区域</li>
        <li>点击"采用"按钮将代码插入到编辑器中</li>
        <li>勾选"附当前代码"可将编辑器代码随请求发送</li>
        <li><b>历史对话浏览:</b> 在Comet输入框中使用↑↓键浏览历史对话</li>
        <ul>
            <li>按↑键：加载最近一次的对话历史到输入框，同时显示对应的AI回复</li>
            <li>继续按↑键：浏览更早的历史对话</li>
            <li>按↓键：浏览更新的历史对话</li>
            <li>当浏览到最新的对话时，按↓键会恢复到当前输入</li>
        </ul>
    </ul>
    
    <h3>对话历史功能:</h3>
    <ul>
        <li>点击历史记录可重新加载该次对话</li>
        <li>支持删除单条记录或清空全部历史</li>
        <li>点击"◀"按钮可折叠侧边栏，点击"▶"按钮展开</li>
        <li>历史记录自动保存，最多保存50条</li>
    </ul>
    
    <h3>关键词自动补全:</h3>
    <ul>
        <li><b>功能:</b> 代码编辑器支持关键词自动补全</li>
        <li><b>触发:</b> 输入2个字符后触发补全提示</li>
        <li><b>匹配规则:</b> 支持前缀匹配和子序列模糊匹配</li>
        <li><b>交互操作:</b></li>
        <ul>
            <li>使用↑↓键选择候选词</li>
            <li>回车键确认选择</li>
            <li>Esc键取消补全列表</li>
            <li>输入分隔符自动隐藏列表</li>
        </ul>
        <li><b>关键词来源:</b></li>
        <ul>
            <li>内置Python关键字和常用函数</li>
            <li>从当前文档自动提取完整标识符</li>
            <li>只收录长度≥3的有效Python标识符</li>
        </ul>
        <li><b>主题支持:</b> 补全菜单支持深色/浅色主题切换</li>
    </ul>
    
    <h3><b>引号和括号自动补全</b></h3>
    <ul>
        <li><b>功能:</b> 自动补全引号和括号</li>
        <li><b>触发:</b> 输入左引号或左括号时自动补全右引号/右括号</li>
        <li><b>光标位置:</b> 自动将光标移动到引号/括号对中间</li>
        <li><b>选中文本:</b> 如果有选中文本，会自动用对应的字符对包围选中文本</li>
    </ul>
    
    <h3>错误修复功能:</h3>
    <ul>
        <li>当代码运行出错时，控制台标题栏右侧会显示🔧修复按钮</li>
        <li>点击按钮，AI会分析错误并提供修复后的完整代码</li>
        <li>在修复模式下，点击"采用"按钮会替换所有代码</li>
    </ul>
    
    <h3>交互式输入支持:</h3>
    <ul>
        <li>当代码中包含input()函数时，会自动启用交互式执行模式</li>
        <li>请在控制台下方的输入框输入内容</li>
    </ul>
    
    <h3>强制停止功能:</h3>
    <ul>
        <li>当程序正在运行时，控制台标题栏右侧会显示⏹️停止按钮</li>
        <li>点击按钮可强制停止正在运行的程序</li>
        <li>适用于长时间运行或陷入死循环的程序</li>
    </ul>
    
    <h3>打包功能:</h3>
    <ul>
        <li>可将当前编辑器中的代码打包为独立的可执行文件</li>
        <li>支持自定义应用名称和图标</li>
        <li>自动检测并安装pyinstaller（如未安装）</li>
        <li>生成单文件可执行程序，方便分发</li>
    </ul>
    
    <h3>API密钥设置:</h3>
    <ul>
        <li>首次运行或API密钥无效时，会弹出设置对话框</li>
        <li>您可以在"设置"菜单中随时更改API密钥</li>
        <li>密钥保存在comet_config.json配置文件中</li>
    </ul>
    
    <h3>自动保存与恢复:</h3>
    <ul>
        <li><b>自动保存:</b> 每30秒自动保存到.comet_ide_autosave.py文件</li>
        <li><b>程序启动:</b> 自动加载.comet_ide_autosave.py文件中的内容</li>
        <li><b>意外关闭:</b> 不清理自动保存文件，以便恢复上次的编辑</li>
    </ul>
    
    <h3>代码编辑器功能:</h3>
    <ul>
        <li>Python语法高亮（关键字、字符串、注释、函数等）</li>
        <li>行号显示</li>
        <li>自动缩进（在行末输入冒号后回车自动缩进）</li>
        <li>字体缩放功能（Ctrl++放大，Ctrl+-缩小，Ctrl+滚轮缩放）</li>
        <li>智能关键词自动补全（如上述）</li>
        <li>引号和括号自动补全（如上述）</li>
    </ul>
    
    <h3>控制台功能:</h3>
    <ul>
        <li>实时显示代码执行输出</li>
        <li>彩色显示成功/失败信息</li>
        <li>自动滚动到底部</li>
        <li>支持复制控制台内容</li>
    </ul>
    
    <h3>版本信息:</h3>
    <p><b>PyComet 版本: 1.5.0</b></p>
    <p>最后更新日期: 2026年4月</p>
    <p>一个轻量级、功能丰富的Python集成开发环境</p>
    """
        
        # 创建自定义对话框
        dialog = QDialog(self)
        dialog.setWindowTitle("使用帮助")
        dialog.setFixedSize(650, 550)  # 稍微增加尺寸以容纳更多内容
        
        # 创建布局
        layout = QVBoxLayout(dialog)
        
        # 创建可滚动的文本区域
        text_browser = QTextBrowser()
        text_browser.setHtml(help_text)
        text_browser.setOpenExternalLinks(True)
        
        # 添加到布局
        layout.addWidget(text_browser)
        
        # 添加关闭按钮
        close_button = QPushButton("关闭")
        close_button.clicked.connect(dialog.close)
        layout.addWidget(close_button)
        
        # 显示对话框
        dialog.exec_()
   
    def closeEvent(self, event):
        """关闭事件，不清理自动保存文件，以便恢复"""
        # 如果交互式进程仍在运行，则终止它
        if self.input_process and self.input_process.poll() is None:
            self.input_process.terminate()
            try:
                self.input_process.wait(timeout=2)
            except:
                self.input_process.kill()
        
        # 如果非交互式进程仍在运行，则终止它
        if self.non_interactive_process and self.non_interactive_process.poll() is None:
            self.non_interactive_process.terminate()
            try:
                self.non_interactive_process.wait(timeout=2)
            except:
                self.non_interactive_process.kill()
        
        # 不再删除自动保存文件，以便在意外断电等情况下恢复代码
        event.accept()

    def load_autosave(self):
        """加载自动保存的文件 - 增加初始化自动补全词汇"""
        try:
            if os.path.exists(".comet_ide_autosave.py"):
                with open(".comet_ide_autosave.py", "r", encoding="utf-8") as f:
                    content = f.read()
                    self.editor_panel.setPlainText(content)
                    # 初始化自动补全词汇
                    self.editor_panel.completer.clear_dynamic()
                    self.editor_panel.completer.update_from_text(content)
        except Exception as e:
            self.console_update_signal.emit(f"加载自动保存文件失败: {e}", "normal")
