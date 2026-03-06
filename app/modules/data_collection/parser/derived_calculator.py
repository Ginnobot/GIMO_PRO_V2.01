"""
衍生参数计算器

负责:
- 根据公式计算衍生参数
- 支持数学运算
- 支持内置函数
"""

import math
import re
from typing import Dict, Any, List, Optional, Callable
from datetime import datetime

from app.modules.data_collection.schemas import DerivedParameter
from app.core.logging import get_logger

logger = get_logger(__name__)


class DerivedCalculator:
    """
    衍生参数计算器
    
    支持:
    - 基础运算: +, -, *, /, %, **
    - 比较运算: >, <, >=, <=, ==, !=
    - 数学函数: abs, sqrt, pow, log, exp, sin, cos, tan, min, max
    - 条件表达式: if(condition, true_value, false_value)
    - 聚合函数: sum, avg, count (需要历史数据)
    """
    
    def __init__(self):
        self._custom_functions: Dict[str, Callable] = {}
        self._history_buffer: Dict[str, List[Dict]] = {}
        self._buffer_size = 100
        
        self._safe_builtins = {
            "abs": abs,
            "min": min,
            "max": max,
            "sum": sum,
            "len": len,
            "round": round,
            "int": int,
            "float": float,
            "bool": bool,
            "sqrt": math.sqrt,
            "pow": pow,
            "log": math.log,
            "log10": math.log10,
            "exp": math.exp,
            "sin": math.sin,
            "cos": math.cos,
            "tan": math.tan,
            "pi": math.pi,
            "e": math.e,
        }
    
    def register_function(self, name: str, func: Callable):
        """注册自定义函数"""
        self._custom_functions[name] = func
    
    def calculate(
        self,
        parsed_data: Dict[str, Any],
        derived_params: List[DerivedParameter],
        device_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        计算衍生参数
        
        Args:
            parsed_data: 解析后的原始数据
            derived_params: 衍生参数定义列表
            device_id: 设备ID(用于历史数据缓存)
        
        Returns:
            衍生参数结果字典
        """
        results = {}
        
        context = {**parsed_data}
        context.update(self._safe_builtins)
        context.update(self._custom_functions)
        
        context["history"] = self._get_history(device_id) if device_id else []
        context["avg"] = self._create_avg_func(device_id)
        context["sum_hist"] = self._create_sum_func(device_id)
        context["delta"] = self._create_delta_func(device_id)
        context["rate"] = self._create_rate_func(device_id)
        context["if_else"] = lambda cond, t, f: t if cond else f
        
        for param in derived_params:
            try:
                value = self._evaluate_expression(param.expression, context)
                results[param.name] = value
                
                context[param.name] = value
                
            except Exception as e:
                logger.warning(f"衍生参数计算失败 {param.name}: {e}")
                results[param.name] = None
        
        if device_id:
            self._update_history(device_id, {**parsed_data, **results})
        
        return results
    
    def _evaluate_expression(self, expression: str, context: Dict[str, Any]) -> Any:
        """安全地计算表达式"""
        expression = self._preprocess_expression(expression)
        
        try:
            result = eval(expression, {"__builtins__": {}}, context)
            return result
        except ZeroDivisionError:
            return None
        except Exception as e:
            raise ValueError(f"表达式计算错误: {expression} -> {e}")
    
    def _preprocess_expression(self, expression: str) -> str:
        """预处理表达式"""
        expression = re.sub(
            r'if\s*\(\s*(.+?)\s*,\s*(.+?)\s*,\s*(.+?)\s*\)',
            r'if_else(\1, \2, \3)',
            expression
        )
        return expression
    
    def _get_history(self, device_id: str) -> List[Dict]:
        """获取历史数据"""
        return self._history_buffer.get(device_id, [])
    
    def _update_history(self, device_id: str, data: Dict[str, Any]):
        """更新历史缓存"""
        if device_id not in self._history_buffer:
            self._history_buffer[device_id] = []
        
        self._history_buffer[device_id].append({
            **data,
            "_time": datetime.now()
        })
        
        if len(self._history_buffer[device_id]) > self._buffer_size:
            self._history_buffer[device_id] = \
                self._history_buffer[device_id][-self._buffer_size:]
    
    def _create_avg_func(self, device_id: Optional[str]) -> Callable:
        """创建平均值函数"""
        def avg_func(field: str, window: int = 10) -> Optional[float]:
            if not device_id:
                return None
            history = self._history_buffer.get(device_id, [])
            values = [h.get(field) for h in history[-window:] if h.get(field) is not None]
            if values:
                return sum(values) / len(values)
            return None
        return avg_func
    
    def _create_sum_func(self, device_id: Optional[str]) -> Callable:
        """创建求和函数"""
        def sum_func(field: str, window: int = 10) -> Optional[float]:
            if not device_id:
                return None
            history = self._history_buffer.get(device_id, [])
            values = [h.get(field) for h in history[-window:] if h.get(field) is not None]
            if values:
                return sum(values)
            return None
        return sum_func
    
    def _create_delta_func(self, device_id: Optional[str]) -> Callable:
        """创建变化量函数"""
        def delta_func(field: str) -> Optional[float]:
            if not device_id:
                return None
            history = self._history_buffer.get(device_id, [])
            if len(history) < 1:
                return None
            current = history[-1].get(field)
            if len(history) < 2:
                return 0
            previous = history[-2].get(field)
            if current is not None and previous is not None:
                return current - previous
            return None
        return delta_func
    
    def _create_rate_func(self, device_id: Optional[str]) -> Callable:
        """创建变化率函数"""
        def rate_func(field: str) -> Optional[float]:
            if not device_id:
                return None
            history = self._history_buffer.get(device_id, [])
            if len(history) < 2:
                return None
            current = history[-1].get(field)
            previous = history[-2].get(field)
            if current is not None and previous is not None and previous != 0:
                return (current - previous) / previous
            return None
        return rate_func
    
    def clear_history(self, device_id: Optional[str] = None):
        """清除历史缓存"""
        if device_id:
            self._history_buffer.pop(device_id, None)
        else:
            self._history_buffer.clear()
