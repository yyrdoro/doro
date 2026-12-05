"""基础设施层的回归测试。"""


def test_db_dependency_finishes_before_response():
    """回归：get_db 必须用 scope="function"。

    默认的 "request" scope 会在响应发出之后才执行依赖收尾（commit），
    客户端拿到 201 立刻发下一个请求时可能读不到刚写的数据
    （表现为：下单成功 → 立即支付返回 404 订单不存在）。
    """
    from app.api import deps

    dep = deps.DbSession.__metadata__[0]
    assert dep.scope == "function", (
        'get_db 必须写成 Depends(get_db, scope="function")，'
        "否则 commit 会晚于响应，产生读己之写竞态"
    )
