"""数据库引擎与会话

支持 SQLite（单机/开发）与 PostgreSQL（生产，推荐）。
切库只改 AIBOTOPS_DB 环境变量，无需改代码：
  sqlite:///D:/aibotops/backend/data/aibotops.db
  postgresql+psycopg2://aibotops:PASSWORD@127.0.0.1:5432/aibotops

PostgreSQL 连接池要点：
- pool_pre_ping：取连接前先探活，避免服务端/防火墙掐掉空闲连接后拿到死连接
- pool_recycle=1800：连接最长存活 30 分钟，早于常见 idle 超时
- pool_size/max_overflow：监控采集+服务拨测+调度器+WS 终端多线程并发，给足连接

SQLite 并发要点（多进程共用同一库时必须）：
- journal_mode=WAL：读写不互斥（默认 rollback journal 下写会阻塞所有读）
- busy_timeout=30000：遇锁等待 30s 而非立即抛 database is locked
  —— 曾因 WAF 数据面(8100)与主服务(8000)共用 SQLite 且无 WAL/timeout 互相锁死，
     表现为登录 500（UPDATE users.last_login_at 失败）。
"""
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base
from .config import DATABASE_URL
IS_SQLITE = DATABASE_URL.startswith('sqlite')
IS_POSTGRES = DATABASE_URL.startswith('postgres')
if IS_SQLITE:
    engine = create_engine(DATABASE_URL, connect_args={'check_same_thread': False, 'timeout': 30}, pool_pre_ping=True)

    @event.listens_for(engine, 'connect')
    def _set_sqlite_pragma(dbapi_conn, _record):
        """每个新连接都调优（必须在任何建表/查询之前注册监听器）"""
        cur = dbapi_conn.cursor()
        cur.execute('PRAGMA journal_mode=WAL')
        cur.execute('PRAGMA busy_timeout=30000')
        cur.execute('PRAGMA synchronous=NORMAL')
        cur.execute('PRAGMA foreign_keys=ON')
        cur.close()
else:
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_recycle=1800, pool_size=10, max_overflow=20)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def db_dialect() -> str:
    """当前数据库方言名（sqlite / postgresql），健康检查与界面展示用"""
    return engine.dialect.name
