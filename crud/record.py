# 开发人员：SRX
# 开发时间：2026/1/8 20:15
import hashlib
import random
import logging
from datetime import datetime  # 新增：导入datetime，解决未定义问题
from typing import Optional, List, Tuple, Union

from sqlalchemy.orm import Session
from sqlalchemy import select, and_, between, func

from models.match_result import SensitiveMatchReference
from models.word import Word  # 保留，但本函数未使用
from schemas.word import WordCreate  # 保留，但本函数未使用

def get_record_list(
        db: Session,
        page: int = 1,
        page_size: int = 10,
        match_score: Optional[int] = None,
        start_time: Optional[datetime] = None,  # 新增：时间区间起始
        # status: Optional[str] = None,
        end_time: Optional[datetime] = None  # 新增：时间区间结束
) -> Tuple[List[SensitiveMatchReference], int]:  # 修正：返回敏感匹配结果列表，而非Word
    """
    分页查询敏感匹配结果列表（支持敏感得分筛选 + 时间区间筛选）
    说明：
    - match_score：敏感得分，精确匹配
    - start_time/end_time：创建时间区间，查询 [start_time, end_time] 范围内的数据
    - 分页逻辑：默认每页10条，最大每页100条，页码最小为1
    :return: (当前页敏感匹配结果数据, 总条数)
    """
    # 初始化查询：目标是SensitiveMatchReference表
    query = db.query(SensitiveMatchReference)
    conditions = []

    # 1. 敏感得分筛选：精确匹配（支持0作为有效条件）
    if match_score is not None:
        conditions.append(SensitiveMatchReference.match_score == match_score)

    # 2. 时间区间筛选：查询两个时间之间的数据
    if start_time is not None and end_time is not None:
        # 方式1：用between（推荐，语义更清晰）
        conditions.append(SensitiveMatchReference.create_time.between(start_time, end_time))
        # 方式2：等价写法（and_组合大于等于+小于等于）
        # conditions.append(
        #     and_(
        #         SensitiveMatchReference.create_time >= start_time,
        #         SensitiveMatchReference.create_time <= end_time
        #     )
        # )
    # if status:
    #     clean_status = status.strip().lower()
    #     if clean_status:
    #         conditions.append(func.lower(Word.status) == clean_status)

    elif start_time is not None:
        # 仅传开始时间：查询 >= 开始时间的数据
        conditions.append(SensitiveMatchReference.create_time >= start_time)
    elif end_time is not None:
        # 仅传结束时间：查询 <= 结束时间的数据
        conditions.append(SensitiveMatchReference.create_time <= end_time)

    # 组合所有筛选条件（多条件“且”逻辑）
    if conditions:
        query = query.filter(and_(*conditions))

    # 分页逻辑优化：安全校验，避免非法参数
    page = max(page, 1)  # 页码最小为1
    page_size = max(min(page_size, 100), 1)  # 每页条数限制在1-100之间

    # 调试日志：打印查询条件和SQL（方便排查问题）
    logging.info(f"敏感匹配结果查询条件：{conditions}")
    logging.info(f"敏感匹配结果查询SQL：{str(query)}")

    # 计算总条数 + 分页查询数据
    total = query.count()
    logging.info(f"敏感匹配结果查询总条数：{total}")

    offset = (page - 1) * page_size
    items = query.offset(offset).limit(page_size).all()

    return items, total


def get_word_by_match_ids(db: Session, match_id: Union[str, List[str]]) -> List[SensitiveMatchReference]:
    """根据敏感词ID列表批量查询（兼容单个ID字符串/ID列表）"""
    # 核心容错：如果传入的是单个字符串，自动转为列表（避免 in_() 报错）
    if isinstance(match_id, str):
        match_id = [match_id]  # 单个ID → 列表格式
    # 现在 sensitive_id 一定是列表，in_() 可以正常使用
    return db.query(SensitiveMatchReference).filter(SensitiveMatchReference.match_id.in_(match_id)).all()