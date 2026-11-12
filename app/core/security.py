# 导入sha256哈希算法模块，用于refresh_token哈希存储
import hashlib

# 导入密码学安全随机数生成器，用来生成refresh_token原始串
import secrets

# 导入时间相关类，用于JWT签发、过期时间计算，使用UTC时区避免时区问题
from datetime import datetime, timedelta, timezone

# 通用任意类型注解
from typing import Any

# bcrypt库，专门做密码哈希，自带盐，适合存储用户密码
import bcrypt

# PyJWT库，用于签发和解析JWT access_token
import jwt

# 导入项目配置文件，读取密钥、过期时长、加密算法等配置
from app.core.config import settings

# bcrypt硬限制：只处理前72字节，超过会静默截断，这里定义常量用来做前置校验
BCRYPT_MAX_BYTES = 72


def hash_password(raw: str) -> str:
    """对明文密码进行bcrypt哈希"""
    # 将明文字符串编码为utf-8字节，bcrypt接收字节类型
    data = raw.encode("utf-8")
    # bcrypt 只取前 72 字节，超长部分被静默截断；宁可报错也不要悄悄截断，防止安全漏洞
    if len(data) > BCRYPT_MAX_BYTES:
        raise ValueError("密码过长（最多 72 字节）")
    # 生成随机盐 + 哈希，返回字节串，再decode转为字符串存入数据库
    return bcrypt.hashpw(data, bcrypt.gensalt()).decode("utf-8")


def verify_password(raw: str, hashed: str) -> bool:
    """校验明文密码和数据库里的bcrypt哈希是否匹配"""
    try:
        # 明文编码、哈希串编码，交给bcrypt比对；内部会自动校验盐
        return bcrypt.checkpw(raw.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        # 哈希串格式损坏、参数类型不对时捕获异常，统一返回False，不抛异常给上层
        return False


def create_access_token(user_id: int) -> tuple[str, int]:
    """生成JWT access_token，返回token字符串 + 剩余有效秒数（给前端）"""
    # 获取当前UTC标准时间，不要用本地时间，避免时区错乱
    now = datetime.now(timezone.utc)
    # 计算过期时刻：当前时间 + 配置里的access_token有效期（分钟）
    expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    # JWT载荷（payload），存放业务信息，不要放敏感数据
    payload = {
        "sub": str(user_id),   # JWT规范中sub代表主题，规范要求是字符串，存用户ID
        "typ": "access",       # 标记令牌类型，区分access_token和refresh_token，防止混用
        "iat": now,            # iat = issued at，令牌签发时间
        "exp": expire,         # exp = expire time，令牌过期时间，jwt.decode自动校验这个字段
    }
    # 使用配置的密钥和算法，把载荷加密签名，生成JWT字符串
    token = jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    # 返回token，以及剩余多少秒过期，前端可以用来提前刷新token
    return token, int((expire - now).total_seconds())
    #.total_seconds():把一个 `timedelta`（时间差对象）换算成**总秒数，返回 float。


def decode_token(token: str) -> dict[str, Any]:
    """解析并校验JWT，校验签名和exp过期时间
    异常：过期抛ExpiredSignatureError、签名篡改抛InvalidSignatureError、格式错误抛DecodeError
    """
    # 传入token、密钥、算法；自动校验exp过期时间、校验签名是否合法
    return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])


def sha256(raw: str) -> str:
    """对输入字符串做sha256哈希，用于refresh_token哈希（数据库只存哈希，不存明文）"""
    # 字符串编码后计算sha256，hexdigest转为十六进制字符串方便入库
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def new_refresh_token() -> tuple[str, str]:
    """生成一组refresh_token：原始明文（返回前端） + sha256哈希（存入数据库）
    设计目的：就算数据库泄露，攻击者拿到哈希也无法直接使用refresh_token
    """
    # 生成密码学安全的48字节随机url安全字符串，作为refresh明文，交给前端保存
    raw = secrets.token_urlsafe(48)
    # 返回二元组：明文raw给前端，哈希值入库
    return raw, sha256(raw)
    #SHA256 是*单向哈希摘要算法*：给一段数据，算出一个固定 64 位十六进制指纹；不能反向还原原文，核心用途是【校验一致】，不是加密。


