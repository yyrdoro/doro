from pydantic import BaseModel, ConfigDict, Field


#分类的返回输出模型
class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="分类ID")
    name: str = Field(description="分类名称")
    parent_id: int | None = Field(default=None, description="父分类ID，顶级分类为None")
    icon: str | None = Field(default=None, description="分类图标链接")
    sort_order: int = Field(description="排序序号，数值越小展示越靠前")