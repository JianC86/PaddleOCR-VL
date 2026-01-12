from typing import List, Optional, Dict
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_
from models.word import Word  # 替换为你实际的模型导入路径
from core.logger import logger  # 替换为你实际的日志模块
from db.session import get_db  # 替换为你实际的数据库会话获取方法

def get_highest_sensitive_grade(
        pattern_list: List[str],  # 图案列表（对应数据库target_image字段）
        text_list: List[str],  # 文本列表（对应数据库sensitive_word字段）
        db: Session = None  # 数据库会话（可选，默认自动获取）
) -> int:
    """
    遍历图案/文本列表查询数据库，返回最高敏感等级及详情
    :param pattern_list: 敏感图案列表（target_image值）
    :param text_list: 敏感文本列表（sensitive_word值）
    :param db: 数据库会话对象
    :return: 包含最高等级的结果字典
    """
    # 初始化数据库会话（如果未传入）
    db_local = db or next(get_db())
    try:
        # 1. 参数校验
        if not isinstance(pattern_list, list) or not isinstance(text_list, list):
            raise ValueError("pattern_list和text_list必须为列表类型")

        # 去重并过滤空值（避免无效查询）
        valid_patterns = [p.strip() for p in pattern_list if p and isinstance(p, str) and p.strip()]
        valid_texts = [t.strip() for t in text_list if t and isinstance(t, str) and t.strip()]

        # 无有效查询项时返回默认结果
        if not valid_patterns and not valid_texts:
            logger.info("无有效敏感图案/文本，默认返回低风险")
            return {
                "highest_grade": 1
            }

        # 2. 构建查询条件
        query_conditions = []
        # 仅查询启用状态的敏感项
        base_condition = and_(Word.status == "running")

        # 添加图案查询条件
        if valid_patterns:
            query_conditions.append(
                and_(Word.media_type == "image", Word.target_image.in_(valid_patterns))
            )

        # 添加文本查询条件
        if valid_texts:
            query_conditions.append(
                and_(Word.media_type == "text", Word.sensitive_word.in_(valid_texts))
            )

        # 3. 执行数据库查询
        matched_items = db_local.query(Word).filter(
            base_condition,
            or_(*query_conditions)
        ).all()

        # 4. 处理查询结果
        matched_details = []
        highest_grade = 1  # 默认最低等级
        for item in matched_items:
            # 收集匹配项详情
            # item_detail = {
            #     "sensitive_id": item.sensitive_id,
            #     "media_type": item.media_type,
            #     "content": item.target_image if item.media_type == "image" else item.sensitive_word,
            #     "category": item.category,
            #     "sensitive_grade": item.sensitive_grade,
            #     "sensitive_grade_text": SENSITIVE_GRADE_MAP.get(item.sensitive_grade, "未知风险"),
            #     "status": item.status
            # }
            # matched_details.append(item_detail)

            # 更新最高等级
            if item.sensitive_grade > highest_grade:
                highest_grade = item.sensitive_grade

        # 5. 构造返回结果
        # result = {
        #     "highest_grade": highest_grade,
        #     "highest_grade_text": SENSITIVE_GRADE_MAP.get(highest_grade, "未知风险"),
        #     "matched_items": matched_details,
        #     "total_matched": len(matched_details)
        # }
        result = highest_grade
        # logger.info(
        #     f"敏感等级查询完成 | 匹配项数：{len(matched_details)} | 最高等级：{highest_grade}({result['highest_grade_text']})"
        # )
        return result

    except Exception as e:
        logger.error(f"查询敏感等级异常：{e}", exc_info=True)
        # 异常时返回默认低风险，避免业务中断
        # return {
        #     "highest_grade": 1,
        #     "highest_grade_text": SENSITIVE_GRADE_MAP.get(1, "未知风险"),
        #     "matched_items": [],
        #     "total_matched": 0,
        #     "error": str(e)
        # }
        return -1
    finally:
        # 关闭本地创建的数据库会话（避免连接泄露）
        if not db and db_local:
            db_local.close()