# 开发人员：SRX
# 开发时间：2026/1/6 11:20
# core/constants.py 【项目全局状态码常量类】
class HttpStatus:
    """
    HTTP标准状态码常量类
    对应 fastapi.status 中的所有状态码，语义一致、全局复用
    """
    # ✅ 成功类状态码
    OK = 200  # 通用成功（查询/修改/删除）
    CREATED = 201  # 创建成功（新增用户/注册）

    # ✅ 客户端错误类状态码
    BAD_REQUEST = 400  # 参数错误/业务校验失败（账号重复、参数非法）
    NOT_FOUND = 404  # 资源不存在（用户不存在）
    UNAUTHORIZED = 401  # 未授权（未登录、token过期）
    FORBIDDEN = 403  # 权限不足（非管理员操作）

    # ✅ 服务端错误类状态码
    INTERNAL_SERVER_ERROR = 500  # 服务器内部错误