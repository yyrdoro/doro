"""扫描超时未支付的订单并自动取消。
用法：
    python -m scripts.auto_cancel_expired
部署：Windows 任务计划程序 / cron 每 5 分钟执行一次。
"""
import asyncio
import logging
from datetime import datetime

from sqlalchemy import select

from app.crud import item as item_crud
from app.crud import order as order_crud
from app.db.session import SessionLocal, engine
from app.models.enums import OrderStatus
from app.models.order import Order

logger = logging.getLogger("auto_cancel")
BATCH = 200  # 每批最多扫200条，防止一次性加载太多数据

async def run_once() -> int:
    """扫一批过期订单，返回成功取消的条数。"""
    cancelled = 0
    async with SessionLocal() as db:    #`SessionLocal()` 创建一个全新的数据库会话 `db`
        # 查询一批待支付、已超时的订单，只拿 order_id、item_id，不查全字段
        rows = (
            await db.execute(
                select(Order.id, Order.item_id)
                .where(
                    Order.status == OrderStatus.PENDING_PAYMENT,
                    Order.expire_at.is_not(None),
                    Order.expire_at < datetime.now(),
                )
                .order_by(Order.id)
                .limit(BATCH)
            )
        ).all()

        # 循环逐个处理订单
        for order_id, item_id in rows:
            try:
                # ① CAS修改订单：只有当前状态还是待支付，才能取消
                # 防止：在脚本查到之后、处理之前，用户刚好支付 / 手动取消
                if not await order_crud.mark_cancelled(
                    db, order_id, OrderStatus.PENDING_PAYMENT, "超时未支付，系统自动取消"
                ):
                    await db.rollback()   # CAS失败，说明状态已经变了，回滚跳过这条
                    continue

                # ② 释放商品：LOCKED → ON_SALE（单件二手）
                await item_crud.unlock(db, item_id)

                # ③ 写入状态变更日志，系统自动操作，operator_id=None
                await order_crud.log_status(
                    db,
                    order_id=order_id,
                    from_status=OrderStatus.PENDING_PAYMENT,
                    to_status=OrderStatus.CANCELLED,
                    operator_id=None,
                    remark="超时未支付自动取消",
                )
                await db.commit()
                cancelled += 1
            except Exception:
                await db.rollback()
                logger.exception("自动取消失败 order_id=%s", order_id)

        # 判断：是否还有剩下的超时订单没处理完（用来打日志提示还有数据）
        remaining = (
            await db.execute(
                select(Order.id).where(
                    Order.status == OrderStatus.PENDING_PAYMENT,
                    Order.expire_at.is_not(None),
                    Order.expire_at < datetime.now(),
                ).limit(1)
            )
        ).first()
    return cancelled, remaining is not None

async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    #Python 标准库 `logging` 的基础配置，用来设置全局日志输出。
    """
    1. `level=logging.INFO`
    - 日志等级：**只输出 INFO 及更高级别的日志**
    - 等级从小到大：`DEBUG < INFO < WARNING < ERROR < CRITICAL`
    - 效果：`logger.info()` / `logger.warning()` / `logger.exception()` 会打印；`logger.debug()` 会被忽略
    2. `format="%(asctime)s %(levelname)s %(message)s"`
    输出模板：
    - `%(asctime)s`：日志打印时间
    - `%(levelname)s`：日志级别（INFO / ERROR 等）
    - `%(message)s`：你传入的日志内容
    """
    cancelled, has_more = await run_once()
    logger.info("本轮取消 %s 单%s", cancelled, "（还有剩余，下一轮继续）" if has_more else "")
    await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())  #同步入口启动异步代码的标准写法


"""
#创建任务
schtasks /create /tn "SecondhandAutoCancel" ^
  /tr "D:\python\sencondhand_market\.venv\Scripts\python.exe -m scripts.auto_cancel_expired" ^
  /sc minute /mo 5 /f

#`schtasks`: 是 Windows 自带命令，用来创建、管理计划任务
#`/create`动作：新建一个计划任务
#`/tn "SecondhandAutoCancel"`||`/tn` = task name，任务名字叫 `SecondhandAutoCancel`，后面查询 / 删除都靠这个名字
#`^`:PowerShell 换行符，只是把长命令分成多行好看，没有实际功能
#`/tr "xxx"`||`/tr` = task run，要执行的命令
#`/sc minute`||`/sc` = schedule type，调度类型：按分钟循环
#`/mo 5`||`/mo` = modifier，配合 minute：每 5 分钟执行一次
#`/f`force，强制创建；如果同名任务已经存在，直接覆盖，不弹窗询问
  
# 暂停（禁用）
schtasks /change /tn "SecondhandAutoCancel" /disable

# 恢复启用
schtasks /change /tn "SecondhandAutoCancel" /enable

# 停止当下正在跑的脚本（只杀这一次进程）
schtasks /end /tn "SecondhandAutoCancel"

# 彻底删除任务
schtasks /delete /tn "SecondhandAutoCancel" /f
"""

