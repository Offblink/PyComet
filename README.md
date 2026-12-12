# PyComet — 带 AI 的轻量 Python IDE

PyQt5 写的编辑器：文件树、多标签编辑、Python 语法高亮与行号栏、运行输出面板，
外带一个「说一句需求、让模型写代码」的侧栏（智谱 GLM）。打包成 exe 也是这个仓的活。

## 玩法

1. 首次启动会让你填 GLM API Key（会先试着校验一次）
2. 左边文件树选工作目录，中间多标签写代码，`F5` 运行，输出在下面板
3. 右侧 AI 面板输入需求，生成的代码直接进当前标签

## 运行

```bash
pip install -r requirements.txt
python main.py          # 或 python -m pycomet
```

依赖：`PyQt5`、`requests`、`pycryptodome`。

## 结构

```
pycomet/
  crypto.py   AESHelper：口令 sha256 派生密钥，CBC + 随机 IV
  widgets.py  输入补全
  dialogs.py  API Key / 工作目录 / 打包三个对话框
  editor.py   编辑器 + 行号栏 + Python 高亮
  ui.py       主窗口：文件树、标签页、运行输出、AI 侧栏
  app.py      入口（建 QApplication、加载图标、Fusion 样式）
tests/test_crypto.py  5 个用例：加解密往返、中文、随机 IV、错口令、坏数据
```

## 测试

```bash
python -m unittest discover -s tests
```

无头冒烟（只到编辑器层）：

```bash
set QT_QPA_PLATFORM=offscreen
python -c "from PyQt5.QtWidgets import QApplication; from pycomet.editor import CodeEditor; a=QApplication([]); e=CodeEditor(); e.setPlainText('print(1)'); print(e.blockCount())"
```

**主窗口 `CometIDE` 没有自动冒烟**：它的 `__init__` 会读 `comet_config.json`、拿 Key 去请求一次校验，
没有 Key 时弹对话框、有 Key 时走网络 —— 自动化跑不起来，只能人工开。

## 打包

```bash
pip install pyinstaller
pyinstaller --noconfirm --onefile --windowed --icon icon.ico main.py
```

## 与原版的差别

- 单文件 3739 行拆成 6 个模块；**玩法未改**
- `from PyQt5.* import *` 的写法保留（原版就是它，换成显式导入要改两千多处引用）
- 配置仍在当前目录的 `comet_config.json`；Key 用 AES 加密后存 `api_key_encrypted`
- `main()` 改名 `run()`，`QApplication` 只在那里创建

## 已知问题（保留原版行为）

- **加密口令硬编码在源码里**（`AESHelper("zy142857")`）：它只防「配置被人顺手打开看见」，不防拿到源码的人。
  真要安全得改成系统钥匙串 / 环境变量 —— 会牵动配置迁移，没擅自改
- 启动时会同步请求一次接口校验 Key，网络不通就会卡在弹窗
- 配置与工作目录都写当前目录，从 Program Files 启动会失败

## License

MIT
