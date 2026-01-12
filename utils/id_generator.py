import time
from sqlalchemy.orm import Session
from sqlalchemy import text
from db.session import get_db  # 你的数据库会话获取函数


def generate_match_id_with_seq(timestamp_str: str, db: Session = None) -> str:
    """
    生成匹配ID：时间戳（毫秒） + 数据库6位自增序列
    格式示例：1741643677890_000001
    """
    # 1. 自动获取数据库会话（如果未传入）
    if db is None:
        db = next(get_db())

    # 2. 获取序列的下一个值（6位，补零）
    try:
        # 执行SQL获取序列值
        seq_sql = "SELECT nextval('match_id_seq')"
        seq_query = text(seq_sql)
        seq_value = db.execute(seq_query).scalar()
        seq_6digit = str(seq_value).zfill(6)  # 补零到6位（如1→000001）
    finally:
        if db is not None:
            db.close()

    # 3. 拼接ID
    match_id = f"{timestamp_str}{seq_6digit}"
    return match_id