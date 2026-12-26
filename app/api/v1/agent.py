from fastapi import APIRouter, HTTPException, Request
from langchain_core.messages import HumanMessage

from app.api.deps import CurrentUser, DbSession
from app.core.responses import ok
from app.schemas.agent import ChatRequest, UserIdContext

router = APIRouter(prefix="/ai",tags=["agent"])

#chat
@router.post("/chat",summary="AI对话")
async def ai_chat(payload:ChatRequest,db:DbSession,user: CurrentUser,request:Request):
    agent=request.app.state.ai_agent
    if agent is None:
        raise HTTPException(status_code=503, detail="AI未启用")
    result=await agent.ainvoke(
        {"messages":[HumanMessage(content=payload.message)],},
        context=UserIdContext(user_id=user.id,db=db),
        config={"configurable": {"thread_id": f"user:{user.id}"}},
    )
    last = result["messages"][-1]
    return ok({"reply": last.content})

