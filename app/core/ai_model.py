import os

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

load_dotenv()
model = init_chat_model(
    model="qwen3.5-plus",
    model_provider="openai",
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    base_url=os.getenv("DASHSCOPE_BASE_URL"),
    temperature=0.3,          # 新增：降低发散
    max_tokens=1024,          # 新增：限制输出长度
    timeout=60,               # 新增：单次超时
    max_retries=2,            # 新增：限制的是「单次 HTTP 请求」的重试次数
    streaming=True,           # 新增：流式
    extra_body={"enable_thinking": False},  # 新增：关思考模式
)

