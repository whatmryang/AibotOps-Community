"""AibotOps 配置"""
import os
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv('AIBOTOPS_DATA_DIR', str(BASE_DIR / 'data')))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATABASE_URL = os.getenv('AIBOTOPS_DB', f"sqlite:///{DATA_DIR / 'aibotops.db'}")
KEY_FILE = DATA_DIR / 'master.key'
EXEC_TIMEOUT = int(os.getenv('AIBOTOPS_EXEC_TIMEOUT', '300'))
EXEC_MAX_OUTPUT = int(os.getenv('AIBOTOPS_EXEC_MAX_OUTPUT', '200000'))
APP_NAME = 'AibotOps'
VERSION = '0.1.0'
