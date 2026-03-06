"""
COP能效诊断分析服务
"""

from typing import List, Dict, Any, Optional
from datetime import datetime
import json
import csv
from io import StringIO

from app.modules.cop_analysis.schemas import (
    PowerConfig,
    CopResult,
    FeatureAnalysisResult,
    CleanedDataOutput,
    AnalysisConfig,
)
from app.modules.cop_analysis.analyzer import (
    CopCalculator,
    FeatureAnalyzer,
    DataCleaner,
)
from app.common.utils import generate_id
from app.core.logging import get_logger

logger = get_logger(__name__)

_topology_service = None

def _get_topology_service():
    """延迟加载拓扑服务"""
    global _topology_service
    if _topology_service is None:
        try:
            from app.modules.topology.service import topology_service
            _topology_service = topology_service
        except ImportError:
            _topology_service = None
    return _topology_service


def _translate_key(key: str) -> str:
    """翻译字段名为中文"""
    builtin_names = {
        "timestamp": "时间",
        "system_cop": "系统COP",
        "chiller_cop": "冷机COP",
        "cooling_power": "制冷功率(kW)",
        "cooling_energy_kwh": "制冷量(kWh)",
        "total_power": "总功率(kW)",
        "energy_consumption_kwh": "用电量(kWh)",
    }
    if key in builtin_names:
        return builtin_names[key]
    
    topo = _get_topology_service()
    if topo:
        name = topo.get_param_name(key)
        if name != key:
            return name
    return key


class AnalysisTask:
    """分析任务"""
    
    def __init__(self, task_id: str, config: AnalysisConfig):
        self.task_id = task_id
        self.config = config
        self.created_at = datetime.now()
        
        self.raw_data: List[Dict[str, Any]] = []
        self.cop_results: List[CopResult] = []
        self.feature_analysis: Optional[FeatureAnalysisResult] = None
        self.cleaned_data: List[Dict[str, Any]] = []
        self.cleaned_columns: List[str] = []


class CopAnalysisService:
    """COP分析服务"""
    
    def __init__(self):
        self._tasks: Dict[str, AnalysisTask] = {}
    
    async def analyze_data(
        self,
        data: List[Dict[str, Any]],
        config: Optional[AnalysisConfig] = None,
    ) -> Dict[str, Any]:
        """
        分析数据并计算COP及特征权重
        
        Args:
            data: 转换后的表格数据
            config: 分析配置
        
        Returns:
            包含COP结果、特征分析和清洗数据的完整结果
        """
        config = config or AnalysisConfig()
        task_id = generate_id("cop")
        
        task = AnalysisTask(task_id, config)
        task.raw_data = data
        
        calculator = CopCalculator(config.power_config)
        task.cop_results = calculator.calculate_batch(
            data,
            min_cop=config.min_cop,
            max_cop=config.max_cop,
            min_cooling=config.min_cooling_cap,
        )
        
        if not task.cop_results:
            return {
                "task_id": task_id,
                "status": "error",
                "message": "无法计算有效的COP数据，请检查数据字段配置",
                "cop_results": [],
                "feature_analysis": None,
                "cleaned_data": [],
            }
        
        cop_values = [r.system_cop for r in task.cop_results]
        
        analyzer = FeatureAnalyzer(config)
        task.feature_analysis = analyzer.analyze(data, cop_values)
        
        cleaner = DataCleaner(config)
        task.cleaned_data, task.cleaned_columns = cleaner.clean_for_optimization(
            data,
            task.cop_results,
            task.feature_analysis.selected_features,
        )
        
        self._tasks[task_id] = task
        
        logger.info(f"COP分析完成: {task_id}, 有效数据: {len(task.cop_results)}条")
        
        return {
            "task_id": task_id,
            "status": "success",
            "cop_results": [r.model_dump() for r in task.cop_results],
            "cop_stats": task.feature_analysis.cop_stats,
            "feature_analysis": task.feature_analysis.model_dump(),
            "cleaned_data_count": len(task.cleaned_data),
            "cleaned_columns": task.cleaned_columns,
        }
    
    async def get_task(self, task_id: str) -> Optional[AnalysisTask]:
        """获取分析任务"""
        return self._tasks.get(task_id)
    
    async def get_cop_results(
        self, 
        task_id: str,
        page: int = 1,
        page_size: int = 100,
    ) -> Dict[str, Any]:
        """获取COP计算结果"""
        task = self._tasks.get(task_id)
        if not task:
            return {"error": "任务不存在"}
        
        start = (page - 1) * page_size
        end = start + page_size
        
        return {
            "total": len(task.cop_results),
            "page": page,
            "page_size": page_size,
            "results": [r.model_dump() for r in task.cop_results[start:end]],
        }
    
    async def get_feature_weights(self, task_id: str) -> Optional[FeatureAnalysisResult]:
        """获取特征权重分析结果"""
        task = self._tasks.get(task_id)
        if not task:
            return None
        return task.feature_analysis
    
    async def get_cleaned_data(
        self,
        task_id: str,
        page: int = 1,
        page_size: int = 100,
        use_chinese: bool = False,
    ) -> Dict[str, Any]:
        """获取清洗后的数据"""
        task = self._tasks.get(task_id)
        if not task:
            return {"error": "任务不存在"}
        
        start = (page - 1) * page_size
        end = start + page_size
        
        columns = task.cleaned_columns
        data = task.cleaned_data[start:end]
        
        if use_chinese:
            columns = [_translate_key(col) for col in task.cleaned_columns]
            data = [{_translate_key(k): v for k, v in row.items()} for row in data]
        
        return {
            "total": len(task.cleaned_data),
            "page": page,
            "page_size": page_size,
            "columns": columns,
            "data": data,
        }
    
    async def export_cleaned_csv(self, task_id: str, use_chinese: bool = True) -> Optional[str]:
        """导出清洗后的数据为CSV"""
        task = self._tasks.get(task_id)
        if not task or not task.cleaned_data:
            return None
        
        if use_chinese:
            translated_columns = [_translate_key(col) for col in task.cleaned_columns]
            translated_data = []
            for row in task.cleaned_data:
                translated_row = {_translate_key(k): v for k, v in row.items()}
                translated_data.append(translated_row)
            
            output = StringIO()
            writer = csv.DictWriter(output, fieldnames=translated_columns)
            writer.writeheader()
            writer.writerows(translated_data)
        else:
            output = StringIO()
            writer = csv.DictWriter(output, fieldnames=task.cleaned_columns)
            writer.writeheader()
            writer.writerows(task.cleaned_data)
        
        return output.getvalue()
    
    async def export_feature_weights_json(self, task_id: str, use_chinese: bool = True) -> Optional[str]:
        """导出特征权重为JSON"""
        task = self._tasks.get(task_id)
        if not task or not task.feature_analysis:
            return None
        
        data = task.feature_analysis.model_dump()
        
        if use_chinese:
            if "selected_features" in data:
                data["selected_features"] = [_translate_key(f) for f in data["selected_features"]]
            
            if "feature_weights" in data:
                for weight in data["feature_weights"]:
                    original_name = weight["feature_name"]
                    weight["feature_id"] = original_name
                    weight["feature_name"] = _translate_key(original_name)
        
        return json.dumps(data, ensure_ascii=False, indent=2, default=str)


cop_analysis_service = CopAnalysisService()
