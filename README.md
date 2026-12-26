# 二手交易平台后端

一个校园二手交易平台的完整后端：发布商品 → 浏览收藏 → 下单 → 支付 → 发货 → 确认收货，含钱包、超时取消等配套能力。

FastAPI + SQLAlchemy 2.0（全异步）+ MySQL 8 + Alembic，按真实项目的方式组织（分层、事务边界、迁移、测试、统一错误码、UTC 时间）。

| 指标 | 数量 |
|---|---|
| 接口 | 27 个 |
| 数据表 | 16 张 |
| 测试 | 56 个用例（约 36s） |

---

## 功能

- **认证**：注册（同时开户钱包）、登录、refresh token 轮换、登出、改密码（撤销全部会话）
- **用户**：查看/修改个人资料（白名单字段）、修改密码
- **商品**：发布、列表（分类/关键词/价格区间/排序）、详情（浏览量自增）、修改、软删除、分类列表
- **收藏**：收藏（幂等）、取消（幂等）、我的收藏列表（保留已删除商品并标记）
- **订单**：下单（幂等 + 乐观锁抢单）、订单列表（买家/卖家视角）、详情、支付、取消（未支付直接取消 / 已支付退款）、发货、确认收货（结算给卖家）
- **钱包**：查余额、充值（幂等 + 行锁）
- **后台任务**：超时未支付订单自动取消（随服务启动/停止，每 5 分钟一次），商品自动回到在售

---

## 技术栈

| 层 | 选型 |
|---|---|
| Web 框架 | FastAPI 0.139 / Starlette |
| ORM | SQLAlchemy 2.0（`Mapped` / `mapped_column`，async） |
| 数据库 | MySQL 8.4 + aiomysql |
| 迁移 | Alembic（2 个版本） |
| 校验 | Pydantic v2 + pydantic-settings |
| 认证 | PyJWT（HS256）+ bcrypt + 数据库存 refresh token 哈希 |
| 测试 | pytest + pytest-asyncio + httpx（ASGITransport） |
| 部署 | Docker Compose（mysql + api） |

---

## 架构

```
                ┌──────────────────────────┐
   HTTP  ──────▶│ api/v1/*  路由层          │  参数、状态码、响应壳
                └───────────┬──────────────┘
                            │
              ┌─────────────┴─────────────┐
              ▼                           ▼
    ┌──────────────────┐       ┌──────────────────┐
    │ services/*       │       │ crud/*           │
    │ 跨表业务编排      │──────▶│ 单表数据访问      │
    └──────────────────┘       └────────┬─────────┘
                                        ▼
                              ┌──────────────────┐
                              │ models/*  表结构  │
                              └────────┬─────────┘
                                       ▼
                              ┌──────────────────┐
                              │ MySQL            │
                              └──────────────────┘
```

一次请求的生命周期：

1. `RequestContextMiddleware` 分配 `request_id`，写访问日志
2. CORS → 路由匹配
3. `Depends` 解析：`get_db`（一个请求一个 session）、`get_current_user` / `optional_user`、分页参数
4. 路由调用 `services` / `crud`（**只 `flush()`，不 `commit()`**）
5. 正常结束 → `get_db` 统一 `commit`；抛异常 → 统一 `rollback`
6. 异常处理器把错误变成 `{"code", "message", "data"}`

---

## 数据模型

```
user 1─1 wallet 1─N wallet_transaction
user 1─N refresh_token
user 1─N item 1─N item_image
user 1─N favorite N─1 item
user 1─N orders(buyer)      N─1 item
user 1─N orders(seller)
orders 1─1 payment
orders 1─N order_status_log
orders 1─1 review
conversation 1─N message
user 1─N notification
category 1─N item（两级分类，自引用 parent_id）
```

订单状态机：

```mermaid
stateDiagram-v2
    [*] --> pending_payment: 下单（锁商品）
    pending_payment --> pending_shipment: 支付（扣买家余额）
    pending_payment --> cancelled: 买家取消 / 超时自动取消
    pending_shipment --> shipped: 卖家发货
    pending_shipment --> cancelled: 买家取消（退款）
    shipped --> completed: 买家确认收货（结算给卖家）
    completed --> [*]
    cancelled --> [*]
```

---

## 接口清单

统一响应：`{"code": 0, "message": "ok", "data": ...}`，`code=0` 表示成功。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/healthz` | 健康检查（真查库） |
| POST | `/api/v1/auth/register` | 注册并登录（同事务开户钱包） |
| POST | `/api/v1/auth/login` | 登录 |
| POST | `/api/v1/auth/refresh` | 刷新令牌（轮换旧 token） |
| POST | `/api/v1/auth/logout` | 登出 |
| GET | `/api/v1/auth/me` | 当前用户 |
| PUT | `/api/v1/users/me` | 修改资料（nickname/avatar/bio） |
| PUT | `/api/v1/users/me/password` | 修改密码（撤销全部 refresh token） |
| POST | `/api/v1/items` | 发布商品 |
| GET | `/api/v1/items` | 商品列表（分类/关键词/价格区间/排序/分页） |
| GET | `/api/v1/items/{id}` | 商品详情（浏览量 +1，可选登录） |
| PUT | `/api/v1/items/{id}` | 修改商品（仅卖家） |
| DELETE | `/api/v1/items/{id}` | 删除商品（软删，仅卖家） |
| POST | `/api/v1/items/{id}/favorite` | 收藏（幂等） |
| DELETE | `/api/v1/items/{id}/favorite` | 取消收藏（幂等） |
| GET | `/api/v1/favorites` | 我的收藏列表 |
| GET | `/api/v1/categories` | 分类列表 |
| POST | `/api/v1/orders` | 下单（幂等键 + 乐观锁） |
| GET | `/api/v1/orders` | 我买到的订单 |
| GET | `/api/v1/orders/sold` | 我卖出的订单 |
| GET | `/api/v1/orders/{id}` | 订单详情（买家/卖家可见） |
| POST | `/api/v1/orders/{id}/pay` | 支付（模拟） |
| POST | `/api/v1/orders/{id}/cancel` | 取消 / 退款 |
| POST | `/api/v1/orders/{id}/ship` | 卖家发货 |
| POST | `/api/v1/orders/{id}/confirm` | 确认收货（结算） |
| GET | `/api/v1/wallet` | 我的钱包 |
| POST | `/api/v1/wallet/recharge` | 充值（幂等键 + 行锁） |

错误码：

| code | HTTP | 含义 |
|---|---|---|
| 0 | 200 | 成功 |
| 40000 | 400 | 请求错误 |
| 40100 | 401 | 未认证 / 令牌失效 |
| 40300 | 403 | 无权限 |
| 40400 | 404 | 资源不存在 |
| 40900 | 409 | 冲突（重复注册、商品被抢、状态不允许） |
| 42200 | 422 | 参数校验失败 |
| 50000 | 500 | 服务器内部错误 |

---

## 快速开始

### 本地运行

前置：Python 3.12、MySQL 8（本地 3306）。

```powershell
# 0. 安装 uv（若未安装）
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# 1. 按 uv.lock 创建虚拟环境并安装依赖（默认含 dev 组）
uv sync

# 2. 配置
copy .env.example .env      # 必须填写 DATABASE_URL / JWT_SECRET
                            # 代码里不含任何口令；缺失时会启动报错并提示

# 3. 建库并执行迁移
uv run python -m scripts.init_db        # 创建 secondhand_dev / secondhand_test（幂等）
uv run alembic upgrade head

# 4. 灌基础分类（幂等）
uv run python -m scripts.seed_categories

# 5. 启动
uv run uvicorn app.main:app --reload
```

接口文档：<http://127.0.0.1:8000/docs>

### Docker

```powershell
docker compose up --build
```

会启动 MySQL 和 API（自动跑迁移 + 灌分类）。超时未支付自动取消任务随 API 进程的 lifespan 每 5 分钟执行一次，服务停止时自动取消。数据库端口不对外暴露。

### 前端（联调用）

仓库自带一个零构建的静态测试前端（`frontend/`，原生 HTML/JS，无需 npm）：

```powershell
# 1. 启动后端（8000）
uv run uvicorn app.main:app --reload

# 2. 另开一个终端，启动静态前端（5173）
cd frontend
uv run python -m http.server 5173 --bind 127.0.0.1
```

打开 <http://localhost:5173>（注意用 `localhost`，CORS 只放行了 `http://localhost:5173`）。

- 覆盖的页面：商品列表/详情/发布编辑、收藏、订单（买卖两个视角 + 支付/取消/发货/确认）、钱包、收货地址、个人中心
- 右下角"调试"按钮可以看每次 API 请求的请求体/响应（密码与 token 已脱敏）
- 后端地址默认 `http://127.0.0.1:8000/api/v1`，可在浏览器控制台用
  `localStorage.sh_api_base = "http://..."` 覆盖后刷新

### 测试

```powershell
uv run pytest -q
```

测试使用独立的 `secondhand_test` 库：会话级跑一次 Alembic 迁移建表，**每个用例后 TRUNCATE 全表**，不会碰开发库。

---

## 项目结构

```
app/
├── main.py              应用装配：中间件、异常、路由挂载、lifespan
├── core/
│   ├── config.py        pydantic-settings 配置
│   ├── exceptions.py    错误码 + AppError 家族 + 4 个 handler
│   ├── responses.py     ok() 统一响应壳
│   ├── security.py      bcrypt / JWT / refresh token 生成
│   ├── money.py         金额 Decimal -> 字符串（四舍五入）
│   ├── time.py          utcnow()（naive UTC）
│   ├── logging.py       结构化日志 + request_id
│   └── middleware.py    请求上下文 + 访问日志
├── db/
│   ├── base.py          声明式基类、命名约定、Timestamp/SoftDelete Mixin
│   └── session.py       引擎 + get_db（事务边界）
├── models/              16 张表（user / item / order / interaction）
├── schemas/             各模块出入参
├── crud/                单表数据访问（只 flush）
├── services/            跨表业务编排（认证）
└── api/v1/              路由（auth / user / item / category / favorite / order / wallet / health）
alembic/                 迁移脚本
scripts/                 运维脚本（建库、灌分类、自动取消）
tests/                   pytest 套件
docs/待办.md              已知缺口与后续计划
```

---

## 设计取舍

**1. 一个请求一个事务，且提交发生在响应之前**
`get_db` 里 `yield` 之后统一 `commit`，异常统一 `rollback`；`crud` / `services` **只 `flush()`**。这样"注册建用户 + 开钱包"、"支付扣款 + 改状态"要么全成功要么全回滚。

依赖声明为 `Depends(get_db, scope="function")`：默认的 `"request"` 作用域会在响应发出**之后**才提交，客户端拿到 `201` 立刻发下一个请求可能读不到数据（实测"下单后马上支付"约 80% 返回 404）。

**2. 下单不扣钱，确认收货才结算**
支付时只扣买家余额，钱"停在平台"；买家确认收货时才给卖家加钱。好处：取消订单只需退买家，**不需要向卖家追回资金**，也不存在卖家余额不足的情况。

**3. 订单存 `item_snapshot` 快照**
商品改价、改名、改图都不影响历史订单。订单列表和详情都读快照，**不 JOIN `item` 表**。

**4. 三种并发控制手段，按场景选**
| 场景 | 手段 |
|---|---|
| 抢商品（一物一件） | 乐观锁 `UPDATE ... WHERE status='on_sale' AND version=?` |
| 充值余额 | `SELECT ... FOR UPDATE` 行锁 |
| 幂等兜底 | 唯一约束（`(buyer_id, idempotency_key)`、`(wallet_id, idempotency_key)`） |

**5. 幂等键（Idempotency-Key）**
订单创建和充值都要求客户端传 UUID，服务端存库并加唯一约束：同一 key 只处理一次，重复请求返回原结果。

**6. 金额全程 `Decimal` + 字符串传输**
数据库 `DECIMAL(12,2)`，Python `Decimal`，JSON 里是字符串 `"1999.00"`。避免 JS `Number` 的浮点误差；输出统一走 `core/money.py`（`ROUND_HALF_UP`）。

**7. 全链路 UTC**
应用写 `utcnow()`（naive UTC），数据库会话 `SET time_zone='+00:00'`，容器 `TZ=UTC`。三处一致才不会出现"差 8 小时"。

**8. 软删除 + 收藏列表保留已删商品**
`item.deleted_at` 标记删除，所有查询过滤它；但收藏列表用 `LEFT JOIN` 并返回 `is_deleted`，避免用户"收藏莫名少了一条"。

**9. 订单号不用自增 id**
`order_no = 时间(yyyymmddHHMMSS) + 6 位随机`。自增 id 会暴露业务量、可枚举、分库后冲突，而支付渠道回调需要业务单号。

**10. 业务规则：卖家可以收藏自己的商品**
数据库不做限制，收藏接口也不校验 `seller_id`；因此商品详情对卖家返回的 `is_favorited` 可能是 `true`。

---

## 已知限制

- access token 是 JWT，改密后 15 分钟内仍有效（refresh token 已撤销）
- 关键词搜索用 `LIKE '%x%'`，数据量大时索引失效
- 浏览量用 `GET` 自增，爬虫会刷
- 没有收货地址、图片上传、聊天/通知/评价接口
- 依赖用范围声明，未锁定具体版本

完整缺口清单维护在本地开发笔记中，不随仓库发布。
