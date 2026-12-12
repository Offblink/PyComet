"""补全控件。"""

from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from PyQt5.QtGui import *
import re


class AutoCompleter(QObject):
    """关键词自动补全管理器"""
    trigger_completion = pyqtSignal(str, int, list)  # 搜索字段, 光标位置, 候选词列表
    
    def __init__(self, parent=None):
        super().__init__(parent)
        # 静态关键词集合：Python关键字和常用内置函数/类型
        self.static_keywords = set([
            'and', 'as', 'assert', 'async', 'await', 'break', 'class', 'continue', 'def',
            'del', 'elif', 'else', 'except', 'False', 'finally', 'for', 'from', 'global',
            'if', 'import', 'in', 'is', 'lambda', 'None', 'nonlocal', 'not', 'or', 'pass',
            'raise', 'return', 'True', 'try', 'while', 'with', 'yield',
            'abs', 'all', 'any', 'ascii', 'bin', 'bool', 'bytearray', 'bytes', 'callable',
            'chr', 'classmethod', 'compile', 'complex', 'delattr', 'dict', 'dir', 'divmod',
            'enumerate', 'eval', 'exec', 'filter', 'float', 'format', 'frozenset', 'getattr',
            'hasattr', 'hash', 'help', 'hex', 'id', 'input', 'int', 'isinstance', 'issubclass',
            'iter', 'len', 'list', 'locals', 'map', 'max', 'memoryview', 'min', 'next',
            'object', 'oct', 'open', 'ord', 'pow', 'print', 'property', 'range', 'repr',
            'reversed', 'round', 'set', 'setattr', 'slice', 'sorted', 'staticmethod', 'str',
            'sum', 'super', 'tuple', 'type', 'vars', 'zip', '__import__',
            'ArithmeticError', 'AssertionError', 'AttributeError', 'BaseException',
            'BlockingIOError', 'BrokenPipeError', 'BufferError', 'BytesWarning',
            'ChildProcessError', 'ConnectionAbortedError', 'ConnectionError',
            'ConnectionRefusedError', 'ConnectionResetError', 'DeprecationWarning',
            'EOFError', 'Ellipsis', 'EnvironmentError', 'Exception', 'FileExistsError',
            'FileNotFoundError', 'FloatingPointError', 'FutureWarning', 'GeneratorExit',
            'IOError', 'ImportError', 'ImportWarning', 'IndentationError', 'IndexError',
            'InterruptedError', 'IsADirectoryError', 'KeyError', 'KeyboardInterrupt',
            'LookupError', 'MemoryError', 'ModuleNotFoundError', 'NameError', 'NotImplemented',
            'NotImplementedError', 'OSError', 'OverflowError', 'PendingDeprecationWarning',
            'PermissionError', 'ProcessLookupError', 'RecursionError', 'ReferenceError',
            'ResourceWarning', 'RuntimeError', 'RuntimeWarning', 'StopAsyncIteration',
            'StopIteration', 'SyntaxError', 'SyntaxWarning', 'SystemError', 'SystemExit',
            'TabError', 'TimeoutError', 'TypeError', 'UnboundLocalError', 'UnicodeDecodeError',
            'UnicodeEncodeError', 'UnicodeError', 'UnicodeTranslateError', 'UnicodeWarning',
            'UserWarning', 'ValueError', 'Warning', 'ZeroDivisionError',
            'BaseExceptionGroup', 'ExceptionGroup',
        ])
        # 动态关键词集合（从当前文档上下文提取）
        self.dynamic_keywords = set()
        # 代码分隔符（用于分词） - 注意：下划线是标识符的一部分
        self.word_delimiters = set(' \t\n\r\f\v!@#$%^&*()-=+[]{}|;:\'",.<>/?`~')
        # Python关键字列表，用于过滤
        self.python_keywords = {
            'and', 'as', 'assert', 'async', 'await', 'break', 'class', 'continue', 
            'def', 'del', 'elif', 'else', 'except', 'False', 'finally', 'for', 
            'from', 'global', 'if', 'import', 'in', 'is', 'lambda', 'None', 
            'nonlocal', 'not', 'or', 'pass', 'raise', 'return', 'True', 'try', 
            'while', 'with', 'yield'
        }
        # 合并的关键词集合（用于查询）
        self.all_keywords = set(self.static_keywords)
        
    def update_from_text(self, text):
        """从给定文本中提取关键词，更新动态集合 - 改进版"""
        # 清空动态集合，重新构建
        self.dynamic_keywords.clear()
        
        # 使用正则表达式匹配完整的Python标识符
        import re
        # Python标识符正则：以字母或下划线开头，后跟字母、数字、下划线
        identifier_pattern = r'\b[a-zA-Z_][a-zA-Z0-9_]*\b'
        
        # 找到所有标识符
        identifiers = re.findall(identifier_pattern, text)
        
        # 过滤：只保留长度>=3的标识符，排除Python关键字和静态关键词
        new_words = {w for w in identifiers 
                     if len(w) >= 3  # 只收录长度>=3的标识符
                     and w not in self.python_keywords
                     and w not in self.static_keywords}
        
        self.dynamic_keywords.update(new_words)
        # 更新总集合
        self.all_keywords = set(self.static_keywords) | self.dynamic_keywords
        
    def get_completions(self, search_field):
        """根据搜索字段获取补全候选词列表 - 改进版，解决s,sa问题"""
        if not search_field:
            return []
            
        search_field_lower = search_field.lower()
        completions = []
        
        for word in self.all_keywords:
            word_lower = word.lower()
            
            # 1. 精确前缀匹配（最高优先级）
            if word_lower.startswith(search_field_lower):
                # 计算匹配度：搜索字段长度/单词长度
                match_ratio = len(search_field) / len(word)
                completions.append((word, 0, match_ratio, len(word)))
        
        # 如果没有精确前缀匹配，再进行子序列模糊匹配
        if not completions:
            for word in self.all_keywords:
                word_lower = word.lower()
                
                # 2. 子序列模糊匹配（低优先级）
                if self._is_subsequence(search_field_lower, word_lower):
                    match_ratio = len(search_field_lower) / len(word_lower)
                    completions.append((word, 1, match_ratio, len(word)))
        
        # 排序：先按优先级，再按匹配度（降序），再按单词长度（升序），最后按字母顺序
        completions.sort(key=lambda x: (x[1], -x[2], x[3], x[0].lower()))
        
        # 返回去重后的单词列表
        seen = set()
        result = []
        for word, _, _, _ in completions:
            if word not in seen:
                seen.add(word)
                result.append(word)
        return result[:15]  # 最多返回15个
    
    def _is_subsequence(self, needle, haystack):
        """检查needle是否是haystack的子序列（模糊匹配）"""
        it = iter(haystack)
        return all(ch in it for ch in needle)
        
    def clear_dynamic(self):
        """清空动态关键词集合"""
        self.dynamic_keywords.clear()
        self.all_keywords = set(self.static_keywords)
