# 开发人员：SRX
# 开发时间：2026/1/6 18:11
import hashlib
import random

from sqlalchemy.orm import Session
from typing import Optional, List, Tuple, Union
from models.word import Word
from sqlalchemy import select, bindparam, func, and_

from schemas.word import WordCreate


def get_word_list(
        db: Session,
        page: int = 1,
        page_size: int = 10,
        media_type: Optional[str] = None,
        sensitive_word: Optional[str] = None,
        category: Optional[int] = None,
        status: Optional[str] = None,
        sensitive_grade: Optional[int] = None
) -> Tuple[List[Word], int]:
    """
    分页查询敏感词列表（支持多字段“且”逻辑查询，和 get_user_list 逻辑一致）
    说明：
    - 字符串类型字段（media_type/sensitive_word）：模糊匹配、去除首尾空格、大小写不敏感
    - status：精确匹配、去除首尾空格、大小写不敏感（和 get_user_list 一致）
    - category：精确匹配（数值类型），支持 0 作为有效查询条件
    - 无查询参数时返回全量数据（分页）
    :return: (当前页数据, 总条数)
    """
    query = db.query(Word)
    conditions = []

    # 媒体类型：模糊查询、去空格、大小写不敏感
    if media_type:
        clean_media = media_type.strip()
        if clean_media:
            conditions.append(func.lower(Word.media_type).like(f"%{clean_media.lower()}%"))

    # 敏感词：模糊查询、去空格、大小写不敏感
    if sensitive_word:
        clean_word = sensitive_word.strip()
        if clean_word:
            conditions.append(func.lower(Word.sensitive_word).like(f"%{clean_word.lower()}%"))

    # 敏感词类型：精确匹配（数值类型），支持 0 作为有效条件
    if category is not None:
        conditions.append(Word.category == category)

    # 状态：精确匹配、去空格、大小写不敏感（和 get_user_list 的 status 逻辑完全一致）
    if status:
        clean_status = status.strip().lower()
        if clean_status:
            conditions.append(func.lower(Word.status) == clean_status)
    if sensitive_grade is not None:
        conditions.append(Word.sensitive_grade == sensitive_grade)

    # 用 and_ 组合所有条件（所有传入的参数必须同时满足，和 get_user_list 一致）
    if conditions:
        query = query.filter(and_(*conditions))

    # 分页逻辑（和 get_user_list 一致，确保安全性）
    page = max(page, 1)
    page_size = max(page_size, 1)
    page_size = min(page_size, 100)  # 限制最大每页条数，避免性能问题

    # 打印查询 SQL（方便排查，和 get_user_list 调试逻辑一致）
    import logging
    logging.info(f"敏感词查询 SQL：{str(query)}")
    logging.info(f"敏感词查询条件：{conditions}")

    total = query.count()
    logging.info(f"敏感词查询总条数：{total}")

    offset = (page - 1) * page_size
    items = query.offset(offset).limit(page_size).all()

    return items, total


def get_word_by_sensitive_word(db: Session, sensitive_word: str, category:str) -> Optional[Word]:
    # 显式绑定参数，避免解析歧义
    stmt = select(Word).where(
        Word.sensitive_word == bindparam("target_word", sensitive_word),
        Word.category == bindparam("category", category),
    )
    result = db.execute(stmt)
    return result.scalar_one_or_none()

def get_word_by_sensitive_image(db: Session, target_image: str, category:str) -> Optional[Word]:
    # 显式绑定参数，避免解析歧义
    stmt = select(Word).where(
        Word.sensitive_word == bindparam("target_image", target_image),
        Word.category == bindparam("category", category),
    )
    result = db.execute(stmt)
    return result.scalar_one_or_none()

def get_word_by_sensitive_id(db: Session, sensitive_id: str) -> Optional[Word]:
    stmt = select(Word).where(
        Word.sensitive_id == bindparam("target_id", sensitive_id)
    )
    result = db.execute(stmt)
    return result.scalar_one_or_none()


def get_word_by_sensitive_ids(db: Session, sensitive_id: Union[str, List[str]]) -> List[Word]:
    """根据敏感词ID列表批量查询（兼容单个ID字符串/ID列表）"""
    # 核心容错：如果传入的是单个字符串，自动转为列表（避免 in_() 报错）
    if isinstance(sensitive_id, str):
        sensitive_id = [sensitive_id]  # 单个ID → 列表格式
    # 现在 sensitive_id 一定是列表，in_() 可以正常使用
    return db.query(Word).filter(Word.sensitive_id.in_(sensitive_id)).all()


def create_sensitive_word(db: Session, word_in: WordCreate) -> Word:
    """创建敏感项（生成sensitive_id + 入库）"""
    # 1. 提取核心原始值（文本取敏感词，图片取target_image，已通过Pydantic校验非空）
    if word_in.media_type == "text":
        core_original = word_in.sensitive_word.strip()  # 文本类型核心：敏感词原文
    else:  # image
        # 图片类型核心：图片URL（替换"/"为"_"避免特殊字符影响Hash）
        core_original = word_in.target_image.strip().replace("/", "_")

    # 2. 计算核心原始值的MD5 Hash（转16进制，取前8位，确保唯一性和固定长度）
    # 注意：hashlib需要传入字节串，故用encode('utf-8')；忽略大小写可加 .lower()
    hash_obj = hashlib.md5(core_original.encode("utf-8"))
    core_hash = hash_obj.hexdigest()[:8]  # 取前8位十六进制字符串（如2e3dbe63）

    # 3. 生成6位随机数字后缀（保持原有逻辑，模拟自增）
    random_suffix = ''.join(str(random.randint(0, 9)) for _ in range(6))

    # 4. 拼接敏感项ID（Hash值+下划线+6位后缀，总长度15位，远≤50位限制）
    sensitive_id = f"{core_hash}_{random_suffix}"  # 最终格式：2e3dbe63_001218

    # -------------------------- 组装数据库对象 --------------------------
    db_word = Word(
        sensitive_id=sensitive_id,  # 传入Hash版主键
        media_type=word_in.media_type,
        sensitive_word=word_in.sensitive_word,
        target_image=word_in.target_image,
        category=word_in.category,
        sensitive_grade=word_in.sensitive_grade,
        status=word_in.status,
        # remark=word_in.remark
    )

    # -------------------------- 入库操作 --------------------------
    db.add(db_word)
    db.commit()
    db.refresh(db_word)  # 刷新获取完整的数据库对象（含生成的主键）
    return db_word
