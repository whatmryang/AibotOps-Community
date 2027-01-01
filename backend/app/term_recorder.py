"""Web 终端会话录制器：JSONL 逐事件记录输入/输出，供回放与审计下载。

格式：每行 {"t": 相对开始的毫秒, "d": "o"输出/"i"输入, "x": 文本}
- 文本按 utf-8 replace 解码（终端流可能截断多字节字符，容错优先）
- 单会话录制上限 MAX_RECORD_BYTES（默认 10MB），超限停止写入并标记 truncated，
  会话本身不受影响（防止 cat 大文件/yes 刷屏撑爆磁盘）
- 写入用行缓冲追加，进程崩溃也不丢已录内容
"""
from __future__ import annotations
import json
import logging
import time
from pathlib import Path
log = logging.getLogger('aibotops.termrec')
RECORD_DIR = Path(__file__).resolve().parent.parent / 'data' / 'term_recordings'
MAX_RECORD_BYTES = 10 * 1024 * 1024
MAX_LINE = 64 * 1024
PLAYBACK_MAX_EVENTS = 50000
PLAYBACK_MAX_BYTES = 8 * 1024 * 1024

class NullRecorder:
    """社区版占位录制器：同 TermRecorder 接口但全部 no-op，不写文件不占磁盘。
    下游 rec.record/close/bytes_out 等调用无需改动。"""
