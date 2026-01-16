"""数据库初始化和基础配置"""

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from pathlib import Path

Base = declarative_base()

# 默认数据库路径
DEFAULT_DB_PATH = Path.home() / ".pdd_proxy_platform" / "data.db"


def get_engine(db_path: Path = None):
    """获取数据库引擎"""
    if db_path is None:
        db_path = DEFAULT_DB_PATH
    
    # 确保目录存在
    db_path.parent.mkdir(parents=True, exist_ok=True)
    
    return create_engine(f"sqlite:///{db_path}", echo=False)


def get_session_factory(engine=None):
    """获取会话工厂"""
    if engine is None:
        engine = get_engine()
    return sessionmaker(bind=engine)


def init_database(engine=None):
    """初始化数据库，创建所有表"""
    if engine is None:
        engine = get_engine()
    Base.metadata.create_all(engine)
    return engine
