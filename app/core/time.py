from datetime import datetime, timezone


def utcnow() -> datetime:
    """当前 UTC 时间（naive）。

    为什么不是 timezone-aware：数据库列是 DATETIME（无时区），
    存 aware 对象会被驱动丢掉 tzinfo；统一存 naive UTC，读出来也当 UTC 解释。
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)
