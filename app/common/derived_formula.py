"""
衍生状态公式计算器

支持:
- 四则运算: +, -, *, /, %
- 比较: ==, !=, >, <, >=, <=
- 逻辑: and, or, not
- 条件: if_else(条件, 真值, 假值)
  例: if_else(直采状态1==1 and 直采状态2==25, 10, 0)
  表示: 当直采状态1等于1 且 直采状态2等于25 时结果为10，否则为0
"""

import math
import re
from typing import Dict, Any, Optional

from app.core.logging import get_logger

logger = get_logger(__name__)

_SAFE_BUILTINS = {
    "abs": abs,
    "min": min,
    "max": max,
    "sum": sum,
    "round": round,
    "int": int,
    "float": float,
    "bool": bool,
    "sqrt": math.sqrt,
    "pow": pow,
}


def _preprocess_expression(expr: str) -> str:
    """将 if(cond, t, f) 转为 if_else(cond, t, f)"""
    return re.sub(
        r"if\s*\(\s*(.+?)\s*,\s*(.+?)\s*,\s*(.+?)\s*\)",
        r"if_else(\1, \2, \3)",
        expr,
        flags=re.DOTALL,
    )


def evaluate_formula(formula: str, context: Dict[str, Any]) -> Optional[float]:
    """
    安全计算衍生状态公式

    Args:
        formula: 公式字符串，如 "param_a + param_b" 或
                 "if_else(Sys_CtrlMode==1 and Env_DryBulbTemp==25, 10, 0)"
        context: 上下文，key 为参数 id，value 为当前值

    Returns:
        计算结果，失败返回 None
    """
    if not formula or not formula.strip():
        return None
    formula = formula.strip()
    ctx = dict(_SAFE_BUILTINS)
    ctx["if_else"] = lambda c, t, f: t if c else f
    # 将 context 的 key 转为合法标识符（替换 - 为 _）
    for k, v in context.items():
        safe_key = str(k).replace("-", "_").replace(".", "_")
        if safe_key and safe_key[0].isalpha() or safe_key[0] == "_":
            ctx[safe_key] = v
        ctx[k] = v
    try:
        expr = _preprocess_expression(formula)
        result = eval(expr, {"__builtins__": {}}, ctx)
        if result is None:
            return None
        return float(result) if isinstance(result, (int, float)) else result
    except ZeroDivisionError:
        return None
    except Exception as e:
        logger.warning("衍生公式计算失败 %r: %s", formula[:80], e)
        return None
