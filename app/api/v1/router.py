from fastapi import APIRouter

from app.api.v1 import address, agent, auth, category, favorite, health, item, order, user, wallet

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(item.router)
api_router.include_router(category.router)
api_router.include_router(favorite.router)
api_router.include_router(user.router)
api_router.include_router(wallet.router)
api_router.include_router(order.router)
api_router.include_router(address.router)
api_router.include_router(agent.router)