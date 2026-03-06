"""
离线数据转换工具 - 数据模型
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class ConvertedRow(BaseModel):
    """转换后的数据行"""
    row_index: int = Field(..., description="行索引")
    site_id: str = Field(..., description="站点ID")
    timestamp: str = Field(..., description="时间戳")
    data: Dict[str, Any] = Field(..., description="参数数据")


class ConversionResult(BaseModel):
    """转换结果"""
    file_name: str = Field(..., description="文件名")
    total_rows: int = Field(..., description="总行数")
    columns: List[str] = Field(..., description="列名(表头)")
    rows: List[Dict[str, Any]] = Field(..., description="行数据")
    errors: List[str] = Field(default_factory=list, description="错误信息")
    converted_at: datetime = Field(default_factory=datetime.now, description="转换时间")


class ConversionTask(BaseModel):
    """转换任务"""
    task_id: str = Field(..., description="任务ID")
    file_names: List[str] = Field(..., description="文件列表")
    status: str = Field(default="pending", description="状态")
    results: List[ConversionResult] = Field(default_factory=list, description="转换结果")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")


class ConversionSummary(BaseModel):
    """转换摘要"""
    task_id: str = Field(..., description="任务ID")
    total_files: int = Field(..., description="文件数")
    total_rows: int = Field(..., description="总行数")
    columns: List[str] = Field(..., description="所有列名")
    file_summaries: List[Dict[str, Any]] = Field(..., description="各文件摘要")
