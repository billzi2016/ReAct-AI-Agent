"""
将项目根目录加入 sys.path
使得所有模块均可用 src.xxx 绝对导入，无论从哪个位置运行
"""

import sys
import os

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _root not in sys.path:
    sys.path.insert(0, _root)
