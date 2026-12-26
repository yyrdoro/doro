from dataclasses import dataclass

from pydantic import BaseModel, Field

from app.api.deps import DbSession


@dataclass(frozen=True)
class UserIdContext:
    db:DbSession
    user_id: int=Field(description="用户id")




class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)
