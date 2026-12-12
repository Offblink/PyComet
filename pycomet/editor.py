"""代码编辑器 + 行号栏 + Python 语法高亮。"""

from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from PyQt5.QtGui import *
from .widgets import AutoCompleter


class CodeEditor(QPlainTextEdit):
    """自定义代码编辑器，支持Python语法高亮、行号、自动补全和字体缩放"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFont(QFont("Consolas", 10))
        self.default_font_size = 10
        self.current_font_size = 10
        
        # 自动补全相关
        self.completer = AutoCompleter(self)
        self.completion_list = QListWidget()
        self.completion_list.setWindowFlags(Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.completion_list.setStyleSheet("""
            QListWidget {
                background-color: #1e1e1e;
                color: #d4d4d4;
                border: 1px solid #3c3c3c;
                border-bottom: 1px solid #3c3c3c;
            }
            QListWidget::item {
                padding: 3px 5px;
            }
            QListWidget::item:selected {
                background-color: #264f78;
            }
            QListWidget::item:hover {
                background-color: #2a2d2e;
            }
        """)
        self.completion_list.itemClicked.connect(self.insert_completion)
        self.completion_prefix = ""
        self.completion_start_pos = 0
        
        # 行号区域
        self.line_number_area = LineNumberArea(self)
        self.blockCountChanged.connect(self.update_line_number_area_width)
        self.updateRequest.connect(self.update_line_number_area)
        self.update_line_number_area_width(0)
        
        # 初始化语法高亮
        self.highlighter = PythonHighlighter(self.document())
        
        # 文本变化时更新动态关键词
        self.textChanged.connect(self.on_text_changed)
        
    def mousePressEvent(self, event):
        """
        处理鼠标点击事件，点击非补全列表区域时隐藏补全列表。
        """
        # 首先调用父类方法，确保正常的点击行为（如移动光标）得以执行
        super().mousePressEvent(event)
        
        # 如果补全列表当前是显示的
        if self.completion_list.isVisible():
            # 获取鼠标点击的全局坐标
            click_global_pos = self.mapToGlobal(event.pos())
            # 获取补全列表的全局几何区域
            list_geometry = self.completion_list.geometry()
            
            # 如果点击位置不在补全列表的矩形区域内
            if not list_geometry.contains(click_global_pos):
                # 则隐藏补全列表
                self.hide_completion_list()
        
    def on_text_changed(self):
        """文本变化时，更新自动补全器的动态关键词集合"""
        full_text = self.toPlainText()
        self.completer.update_from_text(full_text)
    
    def apply_dark_theme(self):
        """应用深色主题"""
        self.setStyleSheet("""
            QPlainTextEdit {
                background-color: #1e1e1e;
                color: #d4d4d4;
                selection-background-color: #264f78;
                border: 1px solid #3c3c3c;
                border-bottom: 1px solid #3c3c3c;
            }
        """)
        # 设置补全列表的深色主题
        self.completion_list.setStyleSheet("""
            QListWidget {
                background-color: #1e1e1e;
                color: #d4d4d4;
                border: 1px solid #3c3c3c;
                border-bottom: 1px solid #3c3c3c;
            }
            QListWidget::item {
                padding: 3px 5px;
            }
            QListWidget::item:selected {
                background-color: #264f78;
            }
            QListWidget::item:hover {
                background-color: #2a2d2e;
            }
        """)
    
    def apply_light_theme(self):
        """应用浅色主题"""
        self.setStyleSheet("""
            QPlainTextEdit {
                background-color: #ffffff;
                color: #000000;
                selection-background-color: #a8d1ff;
                border: 1px solid #cccccc;
                border-bottom: 1px solid #cccccc;
            }
        """)
        # 设置补全列表的浅色主题
        self.completion_list.setStyleSheet("""
            QListWidget {
                background-color: #ffffff;
                color: #333333;
                border: 1px solid #cccccc;
                border-bottom: 1px solid #cccccc;
            }
            QListWidget::item {
                padding: 3px 5px;
            }
            QListWidget::item:selected {
                background-color: #a8d1ff;
            }
            QListWidget::item:hover {
                background-color: #f0f0f0;
            }
        """)
    
    def show_completion_list(self, completions):
        """显示补全列表"""
        if not completions:
            self.hide_completion_list()
            return
            
        self.completion_list.clear()
        for word in completions:
            self.completion_list.addItem(word)
        
        # 设置列表大小
        self.completion_list.setMaximumHeight(200)
        self.completion_list.setMinimumWidth(200)
        self.completion_list.setMaximumWidth(400)
        
        # 获取光标位置
        cursor_rect = self.cursorRect()
        bottom_left = self.mapToGlobal(cursor_rect.bottomLeft())
        
        # 确保补全列表不会超出屏幕
        screen_rect = QApplication.desktop().availableGeometry()
        list_width = self.completion_list.sizeHint().width()
        list_height = min(200, self.completion_list.sizeHintForRow(0) * len(completions) + 10)
        
        # 调整位置
        if bottom_left.x() + list_width > screen_rect.right():
            bottom_left.setX(screen_rect.right() - list_width)
        if bottom_left.y() + list_height > screen_rect.bottom():
            bottom_left.setY(bottom_left.y() - list_height - cursor_rect.height())
        
        # 显示列表
        self.completion_list.move(bottom_left)
        self.completion_list.resize(list_width, list_height)
        self.completion_list.show()
        self.completion_list.setCurrentRow(0)
    
    def hide_completion_list(self):
        """隐藏补全列表"""
        self.completion_list.hide()
    
    def insert_completion(self, item):
        """插入选中的补全词"""
        if not item:
            return
            
        completion = item.text()
        cursor = self.textCursor()
        cursor.beginEditBlock()
        
        # 删除已输入的部分
        cursor.setPosition(self.completion_start_pos)
        cursor.movePosition(QTextCursor.Right, QTextCursor.KeepAnchor, 
                          len(self.completion_prefix))
        cursor.removeSelectedText()
        
        # 插入完整的词
        cursor.insertText(completion)
        self.setTextCursor(cursor)
        cursor.endEditBlock()
        
        self.hide_completion_list()
    
    def get_word_under_cursor(self):
        """获取光标处的完整标识符 - 改进版"""
        cursor = self.textCursor()
        
        # 保存当前光标位置
        original_position = cursor.position()
        
        # 向前查找标识符起始位置
        cursor.movePosition(QTextCursor.WordLeft, QTextCursor.KeepAnchor)
        word_left = cursor.selectedText()
        
        # 恢复光标位置
        cursor.setPosition(original_position)
        
        # 向后查找标识符结束位置
        cursor.movePosition(QTextCursor.WordRight, QTextCursor.KeepAnchor)
        word_right = cursor.selectedText()
        
        # 恢复光标位置
        cursor.setPosition(original_position)
        
        # 合并左右两部分的单词
        if word_left and word_right and word_left[-1:] != word_right[:1]:
            # 如果有重叠部分，合并
            combined_word = word_left + word_right
        elif word_left:
            combined_word = word_left
        else:
            combined_word = word_right
        
        # 清理单词，只保留有效的标识符字符
        combined_word = combined_word.strip()
        
        # 移除可能的分隔符
        for delimiter in self.completer.word_delimiters:
            combined_word = combined_word.strip(delimiter)
        
        return combined_word, original_position - len(combined_word)
    
    def _is_identifier_char(self, char):
        """检查字符是否可以作为Python标识符的一部分"""
        return char.isalnum() or char == '_'
    
    def _is_valid_identifier(self, word):
        """检查单词是否是有效的Python标识符"""
        if not word or len(word) < 1:
            return False
        
        # Python标识符规则：以字母或下划线开头，后跟字母、数字、下划线
        if not (word[0].isalpha() or word[0] == '_'):
            return False
        
        # 检查后续字符
        for char in word[1:]:
            if not (char.isalnum() or char == '_'):
                return False
        
        return True
    
    def keyPressEvent(self, event):
        """处理键盘事件，支持自动补全和字体缩放"""
        # 处理字体缩放快捷键
        if event.modifiers() & Qt.ControlModifier:
            if event.key() == Qt.Key_Plus or event.key() == Qt.Key_Equal:
                self.zoom_in()
                event.accept()
                return
            elif event.key() == Qt.Key_Minus:
                self.zoom_out()
                event.accept()
                return
                
        # 处理自动补全引号和括号
        char = event.text()
        if char and not self.completion_list.isVisible():
            # 定义需要自动补全的字符对
            auto_pairs = {
                '\'': '\'',  # 单引号
                '\"': '\"',  # 双引号
                '(': ')',    # 圆括号
                '[': ']',    # 方括号
                '{': '}',    # 花括号
                '<': '>',    # 尖括号
            }
            
            if char in auto_pairs:
                cursor = self.textCursor()
                
                # 检查是否有选中文本
                if cursor.hasSelection():
                    # 用对应的字符对包围选中的文本
                    selected_text = cursor.selectedText()
                    cursor.insertText(char + selected_text + auto_pairs[char])
                    # 移动光标到选中文本的末尾
                    cursor.movePosition(QTextCursor.Left, QTextCursor.MoveAnchor, len(auto_pairs[char]))
                    self.setTextCursor(cursor)
                    event.accept()
                    return
                else:
                    # 没有选中文本，直接插入字符对并将光标移动到中间
                    cursor.insertText(char + auto_pairs[char])
                    # 将光标向左移动一位，使其在两个字符中间
                    cursor.movePosition(QTextCursor.Left, QTextCursor.MoveAnchor, 1)
                    self.setTextCursor(cursor)
                    event.accept()
                    return
                
        # 如果补全列表显示，处理导航键
        if self.completion_list.isVisible():
            if event.key() == Qt.Key_Up:
                current_row = self.completion_list.currentRow()
                if current_row > 0:
                    self.completion_list.setCurrentRow(current_row - 1)
                event.accept()
                return
            elif event.key() == Qt.Key_Down:
                current_row = self.completion_list.currentRow()
                if current_row < self.completion_list.count() - 1:
                    self.completion_list.setCurrentRow(current_row + 1)
                event.accept()
                return
            elif event.key() == Qt.Key_Space:
                # 空格键：插入选中的补全项
                current_item = self.completion_list.currentItem()
                if current_item:
                    self.insert_completion(current_item)
                event.accept()
                return
            elif event.key() in (Qt.Key_Return, Qt.Key_Enter):
                # 回车键：关闭补全列表但不插入补全
                self.hide_completion_list()
                event.accept()
                return
            elif event.key() == Qt.Key_Escape:
                # ESC键：关闭补全列表
                self.hide_completion_list()
                event.accept()
                return
            elif event.key() in (Qt.Key_Backspace, Qt.Key_Delete):
                self.hide_completion_list()
                # 继续处理删除操作
            elif event.key() in (Qt.Key_Tab, Qt.Key_ParenLeft, 
                               Qt.Key_ParenRight, Qt.Key_BracketLeft, Qt.Key_BracketRight,
                               Qt.Key_BraceLeft, Qt.Key_BraceRight, Qt.Key_Comma, 
                               Qt.Key_Colon, Qt.Key_Period, Qt.Key_Semicolon):
                # 输入分隔符时隐藏补全列表并插入该字符
                self.hide_completion_list()
                super().keyPressEvent(event)
                return
        
        # 处理原有快捷键
        if event.key() == Qt.Key_Tab:
            if event.modifiers() & Qt.ControlModifier:
                self.unindent_selection()
            else:
                self.indent_selection()
        elif event.key() == Qt.Key_Return and event.modifiers() & Qt.ControlModifier:
            self.parent().run_code()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter):
            # 原有自动缩进逻辑
            cursor = self.textCursor()
            current_pos = cursor.position()
            
            cursor.movePosition(QTextCursor.StartOfLine)
            cursor.movePosition(QTextCursor.EndOfLine, QTextCursor.KeepAnchor)
            current_line_text = cursor.selectedText()
            
            cursor.setPosition(current_pos)
            
            indent_count = 0
            for ch in current_line_text:
                if ch == ' ':
                    indent_count += 1
                else:
                    break
            
            cursor.movePosition(QTextCursor.StartOfLine)
            cursor.movePosition(QTextCursor.Up)
            cursor.movePosition(QTextCursor.EndOfLine, QTextCursor.KeepAnchor)
            prev_line_text = cursor.selectedText().rstrip()
            
            cursor.setPosition(current_pos)
            super().keyPressEvent(event)
            
            if prev_line_text.endswith(':'):
                cursor.insertText(' ' * (indent_count + 4))
            else:
                cursor.insertText(' ' * indent_count)
        else:
            # 先调用父类处理输入
            super().keyPressEvent(event)
            
            # 检查是否需要显示补全列表
            if not event.text():
                return
                
            # 获取当前词
            search_field, start_pos = self.get_word_under_cursor()
            if len(search_field) >= 1:  # 输入至少1个字符后触发
                # 检查是否是有效的标识符
                if not self._is_valid_identifier(search_field):
                    self.hide_completion_list()
                    return
                    
                self.completion_prefix = search_field
                self.completion_start_pos = start_pos
                completions = self.completer.get_completions(search_field)
                self.show_completion_list(completions)
            else:
                self.hide_completion_list()
    
    def zoom_in(self):
        """放大字体"""
        if self.current_font_size < 30:  # 设置最大字体大小
            self.current_font_size += 1
            font = self.font()
            font.setPointSize(self.current_font_size)
            self.setFont(font)
            self.line_number_area.update()
    
    def zoom_out(self):
        """缩小字体"""
        if self.current_font_size > 6:  # 设置最小字体大小
            self.current_font_size -= 1
            font = self.font()
            font.setPointSize(self.current_font_size)
            self.setFont(font)
            self.line_number_area.update()
    
    def reset_zoom(self):
        """重置字体大小"""
        self.current_font_size = self.default_font_size
        font = self.font()
        font.setPointSize(self.current_font_size)
        self.setFont(font)
        self.line_number_area.update()
    
    def wheelEvent(self, event):
        """处理鼠标滚轮事件，支持Ctrl+滚轮缩放"""
        if event.modifiers() & Qt.ControlModifier:
            delta = event.angleDelta().y()
            if delta > 0:
                self.zoom_in()
            else:
                self.zoom_out()
            event.accept()
        else:
            super().wheelEvent(event)
    
    def focusOutEvent(self, event):
        """失去焦点时隐藏补全列表"""
        self.hide_completion_list()
        super().focusOutEvent(event)
    
    def line_number_area_width(self):
        """计算行号区域的宽度"""
        digits = len(str(max(1, self.blockCount())))
        space = 3 + self.fontMetrics().width('9') * digits
        return space
    
    def update_line_number_area_width(self, _):
        """更新行号区域的宽度"""
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)
    
    def update_line_number_area(self, rect, dy):
        """更新行号区域"""
        if dy:
            self.line_number_area.scroll(0, dy)
        else:
            self.line_number_area.update(0, rect.y(), 
                                        self.line_number_area.width(), rect.height())
        
        if rect.contains(self.viewport().rect()):
            self.update_line_number_area_width(0)
    
    def resizeEvent(self, event):
        """重写resize事件"""
        super().resizeEvent(event)
        cr = self.contentsRect()
        self.line_number_area.setGeometry(
            QRect(cr.left(), cr.top(), 
                 self.line_number_area_width(), cr.height()))
    
    def line_number_area_paint_event(self, event, is_dark_theme=True):
        """绘制行号"""
        painter = QPainter(self.line_number_area)
        
        if is_dark_theme:
            painter.fillRect(event.rect(), QColor("#252526"))
            pen_color = QColor("#858585")
        else:
            painter.fillRect(event.rect(), QColor("#f5f5f5"))
            pen_color = QColor("#666666")
        
        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        top = self.blockBoundingGeometry(block).translated(
            self.contentOffset()).top()
        bottom = top + self.blockBoundingRect(block).height()
        
        painter.setPen(pen_color)
        painter.setFont(QFont("Consolas", 9))
        
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                number = str(block_number + 1)
                painter.drawText(0, int(top), self.line_number_area.width() - 3, 
                               self.fontMetrics().height(),
                               Qt.AlignRight, number)
            
            block = block.next()
            top = bottom
            bottom = top + self.blockBoundingRect(block).height()
            block_number += 1
    
    def indent_selection(self):
        """增加缩进：选中行或当前行前插入4个空格"""
        cursor = self.textCursor()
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
            lines = self.toPlainText().split('\n')
            
            # 在每一行前插入4个空格
            for i in range(start_block, end_block + 1):
                if i < len(lines):
                    lines[i] = '    ' + lines[i]
            
            # 更新文本
            cursor.select(QTextCursor.Document)
            cursor.insertText('\n'.join(lines))
            
            # 恢复选中状态
            cursor.setPosition(self.document().findBlockByNumber(start_block).position())
            for _ in range(end_block - start_block):
                cursor.movePosition(QTextCursor.NextBlock, QTextCursor.KeepAnchor)
            cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
            self.setTextCursor(cursor)
        else:
            # 没有选中文本，在当前行插入4个空格
            cursor.movePosition(QTextCursor.StartOfBlock)
            cursor.insertText('    ')
    
    def unindent_selection(self):
        """减少缩进：选中行或当前行去掉4个空格（或尽可能多的空格）"""
        cursor = self.textCursor()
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
            lines = self.toPlainText().split('\n')
            
            # 在每一行去掉4个空格（如果行首有4个空格）或尽可能多的空格
            for i in range(start_block, end_block + 1):
                if i < len(lines):
                    # 去掉行首的空格，最多4个
                    space_count = 0
                    for ch in lines[i][:4]:
                        if ch == ' ':
                            space_count += 1
                        else:
                            break
                    if space_count > 0:
                        lines[i] = lines[i][space_count:]
            
            # 更新文本
            cursor.select(QTextCursor.Document)
            cursor.insertText('\n'.join(lines))
            
            # 恢复选中状态
            cursor.setPosition(self.document().findBlockByNumber(start_block).position())
            for _ in range(end_block - start_block):
                cursor.movePosition(QTextCursor.NextBlock, QTextCursor.KeepAnchor)
            cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
            self.setTextCursor(cursor)
        else:
            # 没有选中文本，在当前行去掉4个空格（如果行首有4个空格）或尽可能多的空格
            cursor.movePosition(QTextCursor.StartOfBlock)
            line_text = cursor.block().text()
            # 计算行首空格数
            space_count = 0
            for ch in line_text[:4]:
                if ch == ' ':
                    space_count += 1
                else:
                    break
            if space_count > 0:
                # 删除空格
                cursor.movePosition(QTextCursor.Right, QTextCursor.KeepAnchor, space_count)
                cursor.removeSelectedText()

class LineNumberArea(QWidget):
    """行号区域部件"""
    def __init__(self, editor):
        super().__init__(editor)
        self.code_editor = editor
        self.is_dark_theme = True  # 默认深色主题
    
    def sizeHint(self):
        return QSize(self.code_editor.line_number_area_width(), 0)
    
    def paintEvent(self, event):
        self.code_editor.line_number_area_paint_event(event, self.is_dark_theme)

class PythonHighlighter(QSyntaxHighlighter):
    """Python语法高亮器"""
    def __init__(self, parent=None):
        super().__init__(parent)
        
        # 定义高亮规则
        self.highlighting_rules = []
        
        # 关键字
        keywords = [
            'and', 'as', 'assert', 'break', 'class', 'continue', 'def',
            'del', 'elif', 'else', 'except', 'False', 'finally', 'for',
            'from', 'global', 'if', 'import', 'in', 'is', 'lambda',
            'None', 'nonlocal', 'not', 'or', 'pass', 'raise', 'return',
            'True', 'try', 'while', 'with', 'yield'
        ]
        
        keyword_format = QTextCharFormat()
        keyword_format.setForeground(QColor("#569cd6"))
        keyword_format.setFontWeight(QFont.Bold)
        
        for word in keywords:
            pattern = r'\b' + word + r'\b'
            rule = (QRegExp(pattern), keyword_format)
            self.highlighting_rules.append(rule)
        
        # 字符串
        string_format = QTextCharFormat()
        string_format.setForeground(QColor("#ce9178"))
        self.highlighting_rules.append((QRegExp(r'\".*\"'), string_format))
        self.highlighting_rules.append((QRegExp(r'\'.*\''), string_format))
        
        # 数字
        number_format = QTextCharFormat()
        number_format.setForeground(QColor("#b5cea8"))
        self.highlighting_rules.append((QRegExp(r'\b[0-9]+\b'), number_format))
        
        # 注释
        comment_format = QTextCharFormat()
        comment_format.setForeground(QColor("#6a9955"))
        self.highlighting_rules.append((QRegExp(r'#.*'), comment_format))
        
        # 函数
        function_format = QTextCharFormat()
        function_format.setForeground(QColor("#dcdcaa"))
        self.highlighting_rules.append((QRegExp(r'\b[A-Za-z0-9_]+(?=\()'), function_format))
    
    def highlightBlock(self, text):
        """应用高亮规则"""
        for pattern, format in self.highlighting_rules:
            expression = QRegExp(pattern)
            index = expression.indexIn(text)
            while index >= 0:
                length = expression.matchedLength()
                self.setFormat(index, length, format)
                index = expression.indexIn(text, index + length)
        
        self.setCurrentBlockState(0)
