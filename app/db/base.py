from datetime import datetime  # 导入datetime时间类型，用来定义时间字段

from sqlalchemy import (  # DateTime：数据库datetime类型；MetaData：元数据（表、索引、约束的容器）；func：调用数据库内置函数（now()）
    DateTime,
    MetaData,
    func,
)
from sqlalchemy.orm import (  # DeclarativeBase：ORM模型基类；Mapped：类型注解；mapped_column：定义数据表字段
    DeclarativeBase,
    Mapped,
    mapped_column,
)

NAMING_CONVENTION = {  # 数据库约束命名规范字典，统一索引、主键、外键等名字格式，避免数据库自动生成乱名字
    "ix": "ix_%(column_0_label)s",        # ix：索引，前缀 ix_
    "uq": "uq_%(table_name)s_%(column_0_name)s",  # uq：唯一约束
    "ck": "ck_%(table_name)s_%(constraint_name)s",# ck：检查约束
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s", # fk：外键
    "pk": "pk_%(table_name)s",            # pk：主键约束
}

class Base(DeclarativeBase):  # 所有数据表模型的父基类，继承它才能成为ORM表模型
    metadata = MetaData(naming_convention=NAMING_CONVENTION)  # 绑定元数据，并且启用上面这套命名规则

class TimestampMixin:  # 时间混入类（Mixin），不是独立表，用来给其他模型复用字段
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False, comment="创建时间"
        # server_default=func.now()：【数据库层面】插入数据时自动填数据库当前时间，不是python代码时间
        # nullable=False：不允许为空
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False, comment="更新时间"
        # onupdate=func.now()：【数据库层面】这条记录被update修改的时候，自动刷新为当前时间
    )

class SoftDeleteMixin:  # 软删除混入类，复用软删除字段
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, default=None, comment="软删除时间"
        # 软删除：不真的DELETE删掉数据库行，只给deleted_at打上时间；查询的时候过滤掉deleted_at不为null的数据
        # default=None：默认是空，代表未删除
    )
