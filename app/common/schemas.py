"""
公共数据模型定义
统一的请求/响应格式
"""

from typing import TypeVar, Generic, Optional, List, Any
from datetime import datetime
from pydantic import BaseModel, Field

DataT = TypeVar("DataT")


class BaseResponse(BaseModel, Generic[DataT]):
    """统一响应格式"""
    
    code: int = Field(default=0, description="响应码，0表示成功")
    message: str = Field(default="success", description="响应消息")
    data: Optional[DataT] = Field(default=None, description="响应数据")
    timestamp: datetime = Field(default_factory=datetime.now, description="响应时间")
    
    @classmethod
    def success(cls, data: DataT = None, message: str = "success") -> "BaseResponse[DataT]":
        return cls(code=0, message=message, data=data)
    
    @classmethod
    def error(cls, message: str, code: int = -1, data: DataT = None) -> "BaseResponse[DataT]":
        return cls(code=code, message=message, data=data)


class PaginationParams(BaseModel):
    """分页参数"""
    
    page: int = Field(default=1, ge=1, description="页码")
    page_size: int = Field(default=20, ge=1, le=100, description="每页数量")
    
    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class PagedData(BaseModel, Generic[DataT]):
    """分页数据"""
    
    items: List[DataT] = Field(default_factory=list, description="数据列表")
    total: int = Field(default=0, description="总数量")
    page: int = Field(default=1, description="当前页码")
    page_size: int = Field(default=20, description="每页数量")
    total_pages: int = Field(default=0, description="总页数")


class PagedResponse(BaseResponse[PagedData[DataT]], Generic[DataT]):
    """分页响应格式"""
    
    @classmethod
    def from_items(
        cls,
        items: List[DataT],
        total: int,
        page: int,
        page_size: int,
    ) -> "PagedResponse[DataT]":
        total_pages = (total + page_size - 1) // page_size if page_size > 0 else 0
        paged_data = PagedData(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )
        return cls(code=0, message="success", data=paged_data)


class TimeRange(BaseModel):
    """时间范围"""
    
    start_time: datetime = Field(..., description="开始时间")
    end_time: datetime = Field(..., description="结束时间")
    
    def validate_range(self) -> bool:
        return self.end_time > self.start_time


class TaskResult(BaseModel):
    """任务执行结果"""
    
    task_id: str = Field(..., description="任务ID")
    status: str = Field(..., description="任务状态")
    start_time: datetime = Field(..., description="开始时间")
    end_time: Optional[datetime] = Field(None, description="结束时间")
    duration_seconds: Optional[float] = Field(None, description="执行时长(秒)")
    error_message: Optional[str] = Field(None, description="错误信息")
    result_data: Optional[Any] = Field(None, description="结果数据")


class EvaluationMetrics(BaseModel):
    """评估指标"""
    
    metric_name: str = Field(..., description="指标名称")
    metric_value: float = Field(..., description="指标值")
    unit: Optional[str] = Field(None, description="单位")
    description: Optional[str] = Field(None, description="描述")
    threshold: Optional[float] = Field(None, description="阈值")
    is_passed: Optional[bool] = Field(None, description="是否达标")
