"""pytest 根配置：确保 app.* 可导入，并设定工作目录。

本地运行：
    pytest -q
"""

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

os.environ.setdefault("WORKSPACE_PATH", os.path.join(ROOT, "work_space"))
