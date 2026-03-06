"""
COP能效诊断分析器
"""

import math
from typing import List, Dict, Any, Tuple, Optional
from datetime import datetime
import statistics

from app.modules.cop_analysis.schemas import (
    PowerConfig,
    CopResult,
    FeatureWeight,
    FeatureAnalysisResult,
    AnalysisConfig,
)
from app.common.utils import generate_id
from app.core.logging import get_logger

logger = get_logger(__name__)

_topology_service = None

def _get_topology_service():
    """延迟加载拓扑服务，避免循环导入"""
    global _topology_service
    if _topology_service is None:
        try:
            from app.modules.topology.service import topology_service
            _topology_service = topology_service
        except ImportError:
            _topology_service = None
    return _topology_service


class CopCalculator:
    """COP计算器"""
    
    def __init__(self, config: PowerConfig):
        self.config = config
    
    def calculate_row(self, row: Dict[str, Any]) -> Optional[CopResult]:
        """计算单行数据的COP"""
        chiller_power = self._sum_fields(row, self.config.chiller_power_fields)
        chilled_pump_power = self._sum_fields(row, self.config.chilled_pump_power_fields)
        cooling_pump_power = self._sum_fields(row, self.config.cooling_pump_power_fields)
        tower_power = self._sum_fields(row, self.config.tower_power_fields)
        cooling_power = self._sum_fields(row, self.config.cooling_cap_fields)
        
        total_power = chiller_power + chilled_pump_power + cooling_pump_power + tower_power
        
        if total_power <= 0 or cooling_power <= 0:
            return None
        
        system_cop = cooling_power / total_power
        chiller_cop = cooling_power / chiller_power if chiller_power > 0 else 0
        
        time_hours = self.config.time_interval_minutes / 60.0
        energy_kwh = total_power * time_hours
        cooling_energy_kwh = cooling_power * time_hours
        
        timestamp = row.get("timestamp", "")
        if isinstance(timestamp, datetime):
            timestamp = timestamp.isoformat()
        
        return CopResult(
            timestamp=str(timestamp),
            cooling_power=round(cooling_power, 2),
            cooling_energy_kwh=round(cooling_energy_kwh, 4),
            total_power=round(total_power, 2),
            chiller_power=round(chiller_power, 2),
            chilled_pump_power=round(chilled_pump_power, 2),
            cooling_pump_power=round(cooling_pump_power, 2),
            tower_power=round(tower_power, 2),
            system_cop=round(system_cop, 4),
            chiller_cop=round(chiller_cop, 4),
            energy_consumption_kwh=round(energy_kwh, 4),
        )
    
    def calculate_batch(
        self, 
        data: List[Dict[str, Any]],
        min_cop: float = 1.0,
        max_cop: float = 10.0,
        min_cooling: float = 10.0,
    ) -> List[CopResult]:
        """批量计算COP"""
        results = []
        
        for row in data:
            cop_result = self.calculate_row(row)
            
            if cop_result is None:
                continue
            
            if cop_result.cooling_power < min_cooling:
                continue
            
            if not (min_cop <= cop_result.system_cop <= max_cop):
                continue
            
            results.append(cop_result)
        
        return results
    
    def _sum_fields(self, row: Dict, fields: List[str]) -> float:
        """求和指定字段"""
        total = 0.0
        for field in fields:
            value = row.get(field, 0)
            if value is not None and isinstance(value, (int, float)):
                total += float(value)
        return total


class FeatureAnalyzer:
    """特征分析器"""
    
    def __init__(self, config: AnalysisConfig):
        self.config = config
    
    def analyze(
        self,
        data: List[Dict[str, Any]],
        cop_values: List[float],
    ) -> FeatureAnalysisResult:
        """分析特征与COP的关系"""
        if len(data) == 0 or len(cop_values) == 0:
            return FeatureAnalysisResult(
                analysis_id=generate_id("ana"),
                total_features=0,
                selected_features=[],
                feature_weights=[],
                cop_stats={},
            )
        
        exclude_fields = {
            "_row_index", "site_id", "timestamp", "data_version",
            "system_cop", "chiller_cop", "total_power", "cooling_power", "cooling_energy_kwh",
        }
        exclude_fields.update(self.config.power_config.chiller_power_fields)
        exclude_fields.update(self.config.power_config.chilled_pump_power_fields)
        exclude_fields.update(self.config.power_config.cooling_pump_power_fields)
        exclude_fields.update(self.config.power_config.tower_power_fields)
        exclude_fields.update(self.config.power_config.cooling_cap_fields)
        
        all_features = set()
        for row in data:
            for key, value in row.items():
                if key not in exclude_fields and isinstance(value, (int, float)):
                    all_features.add(key)
        
        feature_correlations = []
        
        for feature in all_features:
            feature_values = []
            valid_cops = []
            
            for i, row in enumerate(data):
                value = row.get(feature)
                if value is not None and isinstance(value, (int, float)) and i < len(cop_values):
                    feature_values.append(float(value))
                    valid_cops.append(cop_values[i])
            
            if len(feature_values) >= 10:
                corr = self._pearson_correlation(feature_values, valid_cops)
                if not math.isnan(corr):
                    feature_correlations.append((feature, corr))
        
        feature_correlations.sort(key=lambda x: abs(x[1]), reverse=True)
        
        selected = [
            f for f, c in feature_correlations 
            if abs(c) >= self.config.correlation_threshold
        ][:self.config.top_features]
        
        total_weight = sum(abs(c) for _, c in feature_correlations[:len(selected)])
        
        feature_weights = []
        for rank, (feature, corr) in enumerate(feature_correlations[:len(selected)], 1):
            weight = abs(corr) / total_weight if total_weight > 0 else 0
            feature_weights.append(FeatureWeight(
                feature_name=feature,
                weight=round(weight, 4),
                correlation=round(corr, 4),
                importance_rank=rank,
                description=self._get_feature_description(feature),
            ))
        
        cop_stats = {
            "mean": round(statistics.mean(cop_values), 4),
            "std": round(statistics.stdev(cop_values), 4) if len(cop_values) > 1 else 0,
            "min": round(min(cop_values), 4),
            "max": round(max(cop_values), 4),
            "median": round(statistics.median(cop_values), 4),
            "count": len(cop_values),
        }
        
        return FeatureAnalysisResult(
            analysis_id=generate_id("ana"),
            total_features=len(all_features),
            selected_features=selected,
            feature_weights=feature_weights,
            cop_stats=cop_stats,
        )
    
    def _pearson_correlation(self, x: List[float], y: List[float]) -> float:
        """计算皮尔逊相关系数"""
        n = len(x)
        if n < 2:
            return 0.0
        
        mean_x = sum(x) / n
        mean_y = sum(y) / n
        
        numerator = sum((xi - mean_x) * (yi - mean_y) for xi, yi in zip(x, y))
        
        sum_sq_x = sum((xi - mean_x) ** 2 for xi in x)
        sum_sq_y = sum((yi - mean_y) ** 2 for yi in y)
        
        denominator = math.sqrt(sum_sq_x * sum_sq_y)
        
        if denominator == 0:
            return 0.0
        
        return numerator / denominator
    
    def _get_feature_description(self, feature: str) -> str:
        """获取特征描述 - 从拓扑配置中获取中文名称"""
        topo_svc = _get_topology_service()
        if topo_svc:
            name = topo_svc.get_param_name(feature)
            if name != feature:
                return name
        return ""


class DataCleaner:
    """数据清洗器"""
    
    def __init__(self, config: AnalysisConfig):
        self.config = config
    
    def clean_for_optimization(
        self,
        data: List[Dict[str, Any]],
        cop_results: List[CopResult],
        selected_features: List[str],
    ) -> Tuple[List[Dict[str, Any]], List[str]]:
        """清洗数据用于优化模型输入"""
        cleaned_data = []
        
        output_columns = ["timestamp", "system_cop", "chiller_cop", 
                         "cooling_power", "cooling_energy_kwh", "total_power", "energy_consumption_kwh"]
        output_columns.extend(selected_features)
        
        cop_map = {r.timestamp: r for r in cop_results}
        
        for row in data:
            timestamp = row.get("timestamp", "")
            if isinstance(timestamp, datetime):
                timestamp = timestamp.isoformat()
            
            cop_result = cop_map.get(str(timestamp))
            if cop_result is None:
                continue
            
            cleaned_row = {
                "timestamp": timestamp,
                "system_cop": cop_result.system_cop,
                "chiller_cop": cop_result.chiller_cop,
                "cooling_power": cop_result.cooling_power,
                "cooling_energy_kwh": cop_result.cooling_energy_kwh,
                "total_power": cop_result.total_power,
                "energy_consumption_kwh": cop_result.energy_consumption_kwh,
            }
            
            for feature in selected_features:
                value = row.get(feature)
                if value is not None and isinstance(value, (int, float)):
                    cleaned_row[feature] = round(float(value), 4)
                else:
                    cleaned_row[feature] = None
            
            has_all_features = all(
                cleaned_row.get(f) is not None for f in selected_features
            )
            
            if has_all_features:
                cleaned_data.append(cleaned_row)
        
        return cleaned_data, output_columns
