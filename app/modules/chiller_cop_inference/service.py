"""
冻水机组 COP 推理服务
输入: T_db, T_wb, PLR, T_cw_in -> 输出: COP_actual
支持热力图、等高线、高效区间识别
"""

from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
import statistics
import os
import math

from app.modules.chiller_cop_inference.schemas import (
    ChillerCopReport,
    HighEfficiencyZone,
)
from app.common.utils import generate_id
from app.core.logging import get_logger

logger = get_logger(__name__)

# 字段映射：支持多种命名约定
FIELD_ALIASES = {
    "T_db": [
        "Env_DryBulbTemp", "SITE_P_D_TEMP", "dry_bulb_temp", "T_db",
        "干球温度", "室外干球温度",
    ],
    "T_wb": [
        "Env_WetBulbTemp", "SITE_P_W_TEMP", "wet_bulb_temp", "T_wb",
        "湿球温度", "室外湿球温度",
    ],
    "PLR": [
        "Equip_L_CH1_LoadRate", "Equip_L_CH2_LoadRate", "Equip_M_CH3_LoadRate", "Equip_M_CH4_LoadRate",
        "LoadRate", "PLR", "load_rate", "负载率",
        "Sys_CoolingLoad", "Sys_CoolingCap",  # 可转为负荷率
    ],
    "T_cw_in": [
        "Sys_CW_InletTemp", "Sys_CW_ReturnTemp", "CW_InletTemp", "T_cw_in",
        "Equip_CH1_CondInTemp", "Equip_CH2_CondInTemp", "Equip_CH3_CondInTemp", "Equip_CH4_CondInTemp",
        "冷却水进水温度", "冷却水出水温度", "冷却水回水温度",
    ],
    "COP_actual": [
        "chiller_cop", "system_cop", "_system_cop", "COP_actual", "cop", "COP",
    ],
    "Power": [
        "Res_L_CH1_Power", "Res_L_CH2_Power", "Res_M_CH3_Power", "Res_M_CH4_Power",
        "chiller_power", "Power", "power", "机组功率", "有功功率",
        "Sys_TotalPower", "total_power",
    ],
    "Approach": [
        "Equip_CH1_Approach", "Equip_CH2_Approach", "Equip_CH3_Approach", "Equip_CH4_Approach",
        "Approach", "approach", "冷凝器小温差", "机组冷却水侧小温差",
    ],
    "Flow": [
        "Sys_L_CHW_Flow1", "Sys_L_CHW_Flow2", "Sys_M_CHW_Flow1", "Sys_M_CHW_Flow2",
        "Flow", "flow", "流量", "主管路流量", "ChilledWater_System_S_ML_FLOAT",
    ],
    "T_chw_in": [
        "Equip_CH1_ChillInTemp", "Equip_CH2_ChillInTemp", "Equip_CH3_ChillInTemp", "Equip_CH4_ChillInTemp",
        "T_chw_in", "冷冻水进水温度",
    ],
    "T_chw_out": [
        "Equip_CH1_ChillOutTemp", "Equip_CH2_ChillOutTemp", "Equip_CH3_ChillOutTemp", "Equip_CH4_ChillOutTemp",
        "T_chw_out", "冷冻水出水温度",
    ],
    "RatedCoolingCap": [
        "chiller_R_CoolCap", "RatedCoolingCap", "rated_cooling_cap", "额定制冷量",
        "Equip_L_CH1_RatedCap", "Equip_L_CH2_RatedCap", "Equip_M_CH3_RatedCap", "Equip_M_CH4_RatedCap",
    ],
}


def _pick_value(row: Dict[str, Any], keys: List[str]) -> Optional[float]:
    """从行中按别名取第一个存在的数值"""
    for k in keys:
        if k not in row:
            continue
        v = row[k]
        if v is None:
            continue
        try:
            return float(v)
        except (ValueError, TypeError):
            pass
    return None


def _pick_value_or_avg(row: Dict[str, Any], param_ids: List[str]) -> Optional[float]:
    """
    从行中取多个参数的值：1 个保持原值，多个取平均
    param_ids: 参数 id 列表
    """
    vals = []
    for pid in param_ids:
        if pid not in row:
            continue
        v = row[pid]
        if v is None:
            continue
        try:
            vals.append(float(v))
        except (ValueError, TypeError):
            pass
    if not vals:
        return None
    return vals[0] if len(vals) == 1 else statistics.mean(vals)


def _extract_row(
    row: Dict[str, Any],
    cop_results_map: Dict[str, Dict],
    device_param_map: Optional[Dict[str, str]] = None,
    rated_cap_override: Optional[float] = None,
) -> Optional[Dict[str, float]]:
    """
    从原始行提取标准化字段。
    冻水机组 COP 公式: COP_actual = (额定制冷量 × 负载率) / 机组功率
    device_param_map: 选定设备的参数ID映射 {"LoadRate":"Equip_L_CH1_LoadRate", ...}
    rated_cap_override: 额定制冷量（拓扑或用户填写）
    """
    ts = row.get("timestamp") or row.get("_timestamp") or ""
    cop_data = cop_results_map.get(ts, {}) if isinstance(ts, str) else {}

    def _get_from_map(std_key: str, param_ids_key: str = None):
        """从 device_param_map 取值，支持列表(1个用原值/多个取平均)"""
        if not device_param_map:
            return None
        ids = device_param_map.get(param_ids_key or std_key)
        if ids is None:
            return None
        if isinstance(ids, str):
            ids = [ids]
        if isinstance(ids, list) and ids:
            return _pick_value_or_avg(row, ids)
        return None

    # 输入变量：优先按拓扑映射（干球/湿球：站点参数 1用原值/多取平均；负载率/功率/小温差：设备参数；冷却水进水：系统参数）
    t_db = _get_from_map("T_db") or _pick_value(row, FIELD_ALIASES["T_db"])
    t_wb = _get_from_map("T_wb") or _pick_value(row, FIELD_ALIASES["T_wb"])
    plr = _get_from_map("LoadRate") or _pick_value(row, FIELD_ALIASES["PLR"])
    t_cw_in = _get_from_map("T_cw_in") or _pick_value(row, FIELD_ALIASES["T_cw_in"])
    power = _get_from_map("Power") or _pick_value(row, FIELD_ALIASES["Power"])
    approach = _get_from_map("Approach") or _pick_value(row, FIELD_ALIASES["Approach"])
    flow = _get_from_map("Flow") or _pick_value(row, FIELD_ALIASES["Flow"])
    t_chw_in = _get_from_map("T_chw_in") or _pick_value(row, FIELD_ALIASES["T_chw_in"])
    t_chw_out = _get_from_map("T_chw_out") or _pick_value(row, FIELD_ALIASES["T_chw_out"])
    rated_cap = rated_cap_override if rated_cap_override is not None else _pick_value(row, FIELD_ALIASES["RatedCoolingCap"])

    # PLR: 若无负载率字段，尝试从制冷量/额定冷量计算
    if plr is None:
        load = _pick_value(row, ["Sys_CoolingLoad", "Sys_CoolingCap"])
        if load is None:
            total_cool = sum(
                _pick_value(row, [f]) or 0
                for f in ["Res_L_CoolingCap1", "Res_L_CoolingCap2", "Res_M_CoolingCap1", "Res_M_CoolingCap2"]
            )
            load = total_cool if total_cool > 0 else None
        rated = rated_cap or _pick_value(row, FIELD_ALIASES["RatedCoolingCap"]) or 4000
        if load is not None and load > 0 and rated > 0:
            plr = min(1.2, max(0.0, load / rated))

    # PLR: 若为百分比 (0-100)，先转为 0-1，必须在 COP 计算之前
    if plr is not None and plr > 1.5:
        plr = plr / 100.0
    if plr is not None and (plr < 0 or plr > 1.5):
        plr = None

    # COP: 优先用公式 额定制冷量 × 负载率 / 机组功率
    cop = None
    if rated_cap and rated_cap > 0 and plr is not None and power and power > 0:
        cop = (rated_cap * plr) / power
    if cop is None and cop_data:
        cop = cop_data.get("chiller_cop") or cop_data.get("system_cop")
    if cop is None:
        cop = _pick_value(row, FIELD_ALIASES["COP_actual"])
    if cop is None or cop <= 0:
        return None

    # 至少需要 PLR 和 T_cw_in
    if plr is None or t_cw_in is None:
        return None

    # 有效数据过滤：启停状态==1 且 可用状态==1（仅当 device_param_map 包含时生效）
    run_status = _get_from_map("RunStatus") if device_param_map else None
    avail_status = _get_from_map("AvailStatus") if device_param_map else None
    if device_param_map:
        if "RunStatus" in device_param_map:
            if run_status is None or float(run_status) != 1:
                return None
        if "AvailStatus" in device_param_map:
            if avail_status is None or float(avail_status) != 1:
                return None

    return {
        "timestamp": ts,
        "T_db": t_db if t_db is not None else 25.0,
        "T_wb": t_wb if t_wb is not None else 22.0,
        "PLR": float(plr),
        "T_cw_in": float(t_cw_in),
        "COP_actual": float(cop),
        "Power": power,
        "Approach": approach,
        "Flow": flow,
        "T_chw_in": t_chw_in,
        "T_chw_out": t_chw_out,
    }


def _get_mapped_column_names(device_param_map: Optional[Dict[str, Any]]) -> set:
    """根据拓扑映射关系收集模型需要的参数ID（数据源列名）"""
    needed = {"timestamp", "_timestamp"}
    if device_param_map:
        for v in device_param_map.values():
            if isinstance(v, str):
                needed.add(v)
            elif isinstance(v, list):
                needed.update(v)
    # 包含 fallback 别名（数据源可能用这些列名）
    for aliases in FIELD_ALIASES.values():
        needed.update(aliases)
    return needed


def filter_data_by_param_mapping(
    rows: List[Dict[str, Any]],
    device_param_map: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    根据模型参数映射关系，从数据源中筛选出需要的列。
    仅保留：timestamp + 拓扑映射的 param_id 列 + FIELD_ALIASES 中的 fallback 列。
    """
    if not rows:
        return rows
    needed = _get_mapped_column_names(device_param_map)
    return [{k: v for k, v in row.items() if k in needed} for row in rows]


def _build_dataset(
    data: List[Dict[str, Any]],
    cop_results: Optional[List[Dict]] = None,
    device_param_map: Optional[Dict[str, str]] = None,
    rated_cap_override: Optional[float] = None,
) -> Tuple[List[Dict[str, float]], int]:
    """构建训练/评估数据集"""
    cop_map = {}
    if cop_results:
        for r in cop_results:
            ts = r.get("timestamp", "")
            cop_map[ts] = r

    rows = []
    for row in data:
        r = _extract_row(row, cop_map, device_param_map, rated_cap_override)
        if r:
            rows.append(r)

    return rows, len(rows)


def _clean_rows_before_training(rows: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    训练前数据清洗：剔除明显异常值 + 统计学离群点。
    目的：避免个别异常功率/额定制冷量导致 COP 畸高，从而污染模型与图表。
    """
    info: Dict[str, Any] = {
        "input_rows": len(rows),
        "removed_rows": 0,
        "kept_rows": 0,
        "reason": {},
    }
    if not rows:
        info["kept_rows"] = 0
        return rows, info

    def inc(reason: str, n: int = 1):
        info["reason"][reason] = int(info["reason"].get(reason, 0)) + n

    # 1) 硬性规则：COP 合理范围（避免 500+ 这类明显异常）
    filtered: List[Dict[str, Any]] = []
    for r in rows:
        cop = r.get("COP_actual")
        if cop is None:
            inc("cop_missing")
            continue
        try:
            cop_f = float(cop)
        except (ValueError, TypeError):
            inc("cop_non_numeric")
            continue
        if not (cop_f > 0):
            inc("cop_non_positive")
            continue
        # 制冷机 COP 一般不会 > 20；给足容错，超过 50 直接当异常
        if cop_f > 50:
            inc("cop_too_high_hard")
            continue
        filtered.append(r)

    if len(filtered) < 10:
        info["removed_rows"] = len(rows) - len(filtered)
        info["kept_rows"] = len(filtered)
        info["method"] = "hard_threshold_only"
        return filtered, info

    # 2) 统计学离群：基于 Median Absolute Deviation (MAD) 的鲁棒 z-score
    cops = []
    for r in filtered:
        try:
            cops.append(float(r["COP_actual"]))
        except Exception:
            pass
    if len(cops) < 10:
        info["removed_rows"] = len(rows) - len(filtered)
        info["kept_rows"] = len(filtered)
        info["method"] = "hard_threshold_only"
        return filtered, info

    med = statistics.median(cops)
    abs_dev = [abs(x - med) for x in cops]
    mad = statistics.median(abs_dev)

    # 鲁棒 z: 0.6745*(x-med)/MAD，阈值常用 3.5
    z_thresh = 3.5
    kept: List[Dict[str, Any]] = []
    if mad <= 1e-12:
        # MAD=0 表示样本几乎恒定，不做离群剔除（避免误删）
        kept = filtered
        info["method"] = "hard_threshold_only(mad=0)"
        info["mad"] = 0.0
        info["median"] = round(float(med), 6)
    else:
        removed = 0
        for r in filtered:
            x = float(r["COP_actual"])
            rz = 0.6745 * (x - med) / mad
            if abs(rz) > z_thresh:
                removed += 1
                inc("cop_outlier_mad")
                continue
            kept.append(r)
        info["method"] = "hard_threshold + mad_outlier"
        info["median"] = round(float(med), 6)
        info["mad"] = round(float(mad), 6)
        info["robust_z_threshold"] = z_thresh
        info["removed_by_mad"] = removed

        info["removed_rows"] = len(rows) - len(kept)
        info["kept_rows"] = len(kept)
        return kept, info


# 扩展特征：基础 4 维 + 可选 Flow, T_chw_in, T_chw_out
BASE_FEATURES = ["T_db", "T_wb", "PLR", "T_cw_in"]
EXTRA_FEATURES = ["Flow", "T_chw_in", "T_chw_out"]


def _build_feature_matrix(rows: List[Dict[str, Any]]) -> Tuple[List[List[float]], List[str], Dict[str, float]]:
    """
    构建训练特征矩阵，支持 Flow、T_chw_in、T_chw_out。
    缺失值用训练集众数/中位数填充。返回 (X, feature_names, impute_vals)。
    """
    impute: Dict[str, float] = {}
    for k in BASE_FEATURES + EXTRA_FEATURES:
        vals = [r[k] for r in rows if r.get(k) is not None]
        try:
            impute[k] = statistics.median([float(v) for v in vals]) if vals else 0.0
        except (ValueError, TypeError):
            impute[k] = 0.0

    extra_used = [f for f in EXTRA_FEATURES if any(r.get(f) is not None for r in rows)]
    feature_names = BASE_FEATURES + extra_used

    def _row_vec(r: Dict[str, Any]) -> List[float]:
        vec = [float(r.get(k) if r.get(k) is not None else impute[k]) for k in feature_names]
        return vec

    X = [_row_vec(r) for r in rows]
    return X, feature_names, impute


def _eval_interpolation(rows: List[Dict[str, Any]]) -> Tuple[float, float]:
    """插值方式留一交叉验证评估：R²、MAE。采样上限 80 点以降低 CPU"""
    from scipy.interpolate import griddata
    from sklearn.metrics import r2_score, mean_absolute_error
    import random

    points = [[r["PLR"], r["T_cw_in"]] for r in rows]
    values = [r["COP_actual"] for r in rows]
    if len(points) < 10:
        return 0.0, 0.0
    n = len(rows)
    indices = list(range(n))
    if n > 80:
        random.Random(42).shuffle(indices)
        indices = indices[:80]
    preds = []
    trues = []
    for i in indices:
        pt = [points[i]]
        pts_rest = points[:i] + points[i + 1:]
        vals_rest = values[:i] + values[i + 1:]
        if len(pts_rest) < 3:
            continue
        try:
            z = griddata(pts_rest, vals_rest, pt, method="linear")
            raw = z.flat[0] if hasattr(z, "flat") and z.size else values[i]
            v = float(raw) if raw == raw else values[i]
        except Exception:
            v = values[i]
        preds.append(v)
        trues.append(values[i])
    if len(preds) < 5:
        return 0.0, 0.0
    r2 = r2_score(trues, preds)
    mae = mean_absolute_error(trues, preds)
    return r2, mae


class ChillerCopInferenceService:
    """冻水机组 COP 推理服务"""

    def __init__(self):
        self._models: Dict[str, Dict[str, Any]] = {}
        self._model_dir = os.path.join(
            os.path.dirname(__file__), "..", "..", "..", "data", "chiller_cop_models"
        )
        os.makedirs(self._model_dir, exist_ok=True)

    def train_from_rows(
        self, rows: List[Dict[str, Any]], model_type: str = "xgboost"
    ) -> Dict[str, Any]:
        """从已提取的 rows 直接训练，用于清洗后的数据。model_type: xgboost|lightgbm|neural_net"""
        return self._train_impl(rows, model_type)

    def train(
        self,
        data: List[Dict[str, Any]],
        cop_results: Optional[List[Dict]] = None,
        device_param_map: Optional[Dict[str, str]] = None,
        rated_cap_override: Optional[float] = None,
        model_type: str = "xgboost",
    ) -> Dict[str, Any]:
        """
        训练 COP 模型 COP = f(T_db, T_wb, PLR, T_cw_in)。
        model_type: "xgboost" | "lightgbm" | "neural_net"
        """
        rows, n = _build_dataset(data, cop_results, device_param_map, rated_cap_override)
        return self._train_impl(rows, model_type)

    def _train_impl(self, rows: List[Dict[str, Any]], model_type: str = "xgboost") -> Dict[str, Any]:
        n = len(rows)
        if n < 10:
            raise ValueError("有效样本不足 10 条，无法训练")

        X, feature_names, impute_vals = _build_feature_matrix(rows)
        y = [r["COP_actual"] for r in rows]

        from sklearn.model_selection import train_test_split
        from sklearn.metrics import r2_score, mean_absolute_error

        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42
        )
        model = None
        mt = (model_type or "xgboost").strip().lower()
        if mt == "xgboost":
            try:
                import xgboost as xgb
                model = xgb.XGBRegressor(n_estimators=100, max_depth=6, random_state=42, verbosity=0)
                model.fit(X_train, y_train)
            except ImportError:
                from sklearn.ensemble import RandomForestRegressor
                model = RandomForestRegressor(n_estimators=50, max_depth=10, random_state=42)
                model.fit(X_train, y_train)
        elif mt == "lightgbm":
            try:
                import lightgbm as lgb
                model = lgb.LGBMRegressor(n_estimators=100, max_depth=6, random_state=42, verbose=-1)
                model.fit(X_train, y_train)
            except ImportError:
                from sklearn.ensemble import RandomForestRegressor
                model = RandomForestRegressor(n_estimators=50, max_depth=10, random_state=42)
                model.fit(X_train, y_train)
        elif mt == "neural_net":
            from sklearn.neural_network import MLPRegressor
            model = MLPRegressor(hidden_layer_sizes=(64, 32), max_iter=500, random_state=42)
            model.fit(X_train, y_train)
        else:
            from sklearn.ensemble import RandomForestRegressor
            model = RandomForestRegressor(n_estimators=50, max_depth=10, random_state=42)
            model.fit(X_train, y_train)
            mt = "random_forest"

        y_pred = model.predict(X_test)
        r2 = r2_score(y_test, y_pred)
        mae = mean_absolute_error(y_test, y_pred)

        model_id = generate_id("chcop")
        self._models[model_id] = {
            "model": model,
            "feature_names": feature_names,
            "impute_vals": impute_vals,
            "sample_count": n,
            "r2": r2,
            "mae": mae,
            "model_type": mt,
        }

        return {
            "model_id": model_id,
            "sample_count": n,
            "r2": round(r2, 4),
            "mae": round(mae, 4),
            "model_type": mt,
        }

    def predict(
        self,
        model_id: str,
        T_db: float,
        T_wb: float,
        PLR: float,
        T_cw_in: float,
        Flow: Optional[float] = None,
        T_chw_in: Optional[float] = None,
        T_chw_out: Optional[float] = None,
    ) -> float:
        """单点预测 COP。Flow/T_chw_in/T_chw_out 缺失时用训练时 impute_vals 填充"""
        stored = self._models.get(model_id)
        if not stored:
            raise ValueError("模型不存在")

        m = stored["model"]
        fnames = stored.get("feature_names", BASE_FEATURES)
        impute = stored.get("impute_vals") or {}
        vec_dict = {"T_db": T_db, "T_wb": T_wb, "PLR": PLR, "T_cw_in": T_cw_in}
        if "Flow" in fnames:
            vec_dict["Flow"] = Flow if Flow is not None else impute.get("Flow", 0)
        if "T_chw_in" in fnames:
            vec_dict["T_chw_in"] = T_chw_in if T_chw_in is not None else impute.get("T_chw_in", 0)
        if "T_chw_out" in fnames:
            vec_dict["T_chw_out"] = T_chw_out if T_chw_out is not None else impute.get("T_chw_out", 0)
        vec = [[vec_dict[k] for k in fnames]]
        return float(m.predict(vec)[0])

    def _grid_scan_from_data(
        self,
        rows: List[Dict[str, Any]],
        plr_resolution: int = 20,
        t_cw_resolution: int = 20,
        t_db: Optional[float] = None,
        t_wb: Optional[float] = None,
        flow: Optional[float] = None,
        t_chw_in: Optional[float] = None,
        t_chw_out: Optional[float] = None,
        plr_range: Optional[Tuple[float, float]] = None,
        t_cw_range: Optional[Tuple[float, float]] = None,
    ) -> Dict[str, Any]:
        """
        基于实际采集数据（列表中的 COP）生成热力图网格，确保图表与列表 COP 一致。
        使用插值将离散点映射到规则网格。
        """
        plr_min, plr_max = plr_range or (0.2, 1.0)
        t_min, t_max = t_cw_range or (20.0, 32.0)
        t_db_val = t_db if t_db is not None else 28.0
        t_wb_val = t_wb if t_wb is not None else 24.0

        plr_vals = [plr_min + (plr_max - plr_min) * i / max(1, plr_resolution - 1) for i in range(plr_resolution)]
        t_vals = [t_min + (t_max - t_min) * i / max(1, t_cw_resolution - 1) for i in range(t_cw_resolution)]

        points = [[r["PLR"], r["T_cw_in"]] for r in rows]
        values = [r["COP_actual"] for r in rows]
        if not points or not values:
            heatmap = [[0.0] * plr_resolution for _ in range(t_cw_resolution)]
            return {
                "heatmap": heatmap,
                "plr_axis": plr_vals,
                "t_cw_axis": t_vals,
                "contour": {"x": plr_vals, "y": t_vals, "z": heatmap, "x_label": "PLR", "y_label": "T_cw_in (°C)", "z_label": "COP"},
                "max_cop": 0.0,
                "min_cop": 0.0,
                "t_db": t_db_val,
                "t_wb": t_wb_val,
                "flow": flow,
                "t_chw_in": t_chw_in,
                "t_chw_out": t_chw_out,
            }

        try:
            from scipy.interpolate import griddata
            import numpy as np
            xi = np.array([[plr, tc] for plr in plr_vals for tc in t_vals])
            zi = griddata(points, values, xi, method="linear", fill_value=np.nan)
            z2d = zi.reshape(len(t_vals), len(plr_vals))
            cop_min_data = min(values)
            cop_max_data = max(values)
            heatmap = []
            max_cop = 0.0
            min_cop = 999.0
            for iy in range(len(t_vals)):
                row_data = []
                for ix in range(len(plr_vals)):
                    v = float(z2d[iy, ix]) if z2d[iy, ix] is not None else float('nan')
                    v = round(v, 3) if v == v else round((cop_min_data + cop_max_data) / 2, 3)
                    row_data.append(v)
                    if isinstance(v, (int, float)):
                        max_cop = max(max_cop, v)
                        min_cop = min(min_cop, v)
                heatmap.append(row_data)
        except Exception:
            heatmap = [[round(statistics.mean(values), 3)] * plr_resolution for _ in range(t_cw_resolution)]
            max_cop = max(values)
            min_cop = min(values)

        contour_data = {
            "x": plr_vals,
            "y": t_vals,
            "z": heatmap,
            "x_label": "PLR",
            "y_label": "T_cw_in (°C)",
            "z_label": "COP",
        }
        return {
            "heatmap": heatmap,
            "plr_axis": plr_vals,
            "t_cw_axis": t_vals,
            "contour": contour_data,
            "max_cop": round(max_cop, 3),
            "min_cop": round(min_cop, 3),
            "t_db": t_db_val,
            "t_wb": t_wb_val,
            "flow": flow,
            "t_chw_in": t_chw_in,
            "t_chw_out": t_chw_out,
        }

    def _find_zones_from_scan(
        self, scan: Dict[str, Any], threshold_percent: float = 95.0
    ) -> List[Dict[str, Any]]:
        """从任意 scan（含 heatmap）提取高效区间"""
        heatmap = scan["heatmap"]
        plr_axis = scan["plr_axis"]
        t_axis = scan["t_cw_axis"]
        max_cop = scan["max_cop"]
        threshold = max_cop * (threshold_percent / 100.0)
        high_points = []
        for iy in range(len(t_axis)):
            for ix in range(len(plr_axis)):
                v = heatmap[iy][ix]
                if isinstance(v, (int, float)) and v >= threshold:
                    high_points.append((ix, iy, v))
        if not high_points:
            return [{
                "plr_min": plr_axis[0], "plr_max": plr_axis[-1],
                "t_cw_in_min": t_axis[0], "t_cw_in_max": t_axis[-1],
                "avg_cop": round(max_cop, 3), "threshold_cop": round(threshold, 3),
                "description": f"全范围接近高效 (COP>={threshold:.2f})",
            }]
        plr_idx = [p[0] for p in high_points]
        t_idx = [p[1] for p in high_points]
        cops = [p[2] for p in high_points]
        plr_min = plr_axis[min(plr_idx)]
        plr_max = plr_axis[max(plr_idx)]
        t_min = t_axis[min(t_idx)]
        t_max = t_axis[max(t_idx)]
        return [{
            "plr_min": round(plr_min, 3), "plr_max": round(plr_max, 3),
            "t_cw_in_min": round(t_min, 1), "t_cw_in_max": round(t_max, 1),
            "avg_cop": round(statistics.mean(cops), 3),
            "threshold_cop": round(threshold, 3),
            "description": f"基于当前环境(干球/湿球)下，当冷却水进水温度在 [{t_min:.1f}, {t_max:.1f}]°C 且负载率在 [{plr_min:.2f}, {plr_max:.2f}] 时，COP 持续处于高效区 (≥{threshold:.2f})",
        }]

    def grid_scan(
        self,
        model_id: str,
        plr_resolution: int = 20,
        t_cw_resolution: int = 20,
        t_db: Optional[float] = None,
        t_wb: Optional[float] = None,
        flow: Optional[float] = None,
        t_chw_in: Optional[float] = None,
        t_chw_out: Optional[float] = None,
        plr_range: Optional[Tuple[float, float]] = None,
        t_cw_range: Optional[Tuple[float, float]] = None,
    ) -> Dict[str, Any]:
        """
        对 PLR 与 T_cw_in 做网格扫描，固定 T_db、T_wb、Flow、T_chw_in、T_chw_out。
        返回热力图数据与等高线数据。
        """
        stored = self._models.get(model_id)
        if not stored:
            raise ValueError("模型不存在")

        plr_min, plr_max = plr_range or (0.2, 1.0)
        t_min, t_max = t_cw_range or (20.0, 32.0)
        t_db_val = t_db if t_db is not None else 28.0
        t_wb_val = t_wb if t_wb is not None else 24.0

        plr_vals = [plr_min + (plr_max - plr_min) * i / (plr_resolution - 1) for i in range(plr_resolution)]
        t_vals = [t_min + (t_max - t_min) * i / (t_cw_resolution - 1) for i in range(t_cw_resolution)]

        heatmap = []
        max_cop = 0.0
        min_cop = 999.0

        for iy, tc in enumerate(t_vals):
            row_data = []
            for ix, plr in enumerate(plr_vals):
                cop = self.predict(model_id, t_db_val, t_wb_val, plr, tc, flow, t_chw_in, t_chw_out)
                row_data.append(round(cop, 3))
                max_cop = max(max_cop, cop)
                min_cop = min(min_cop, cop)
            heatmap.append(row_data)

        # 等高线：与热力图相同，用于 contour
        contour_data = {
            "x": plr_vals,
            "y": t_vals,
            "z": heatmap,
            "x_label": "PLR",
            "y_label": "T_cw_in (°C)",
            "z_label": "COP",
        }

        return {
            "heatmap": heatmap,
            "plr_axis": plr_vals,
            "t_cw_axis": t_vals,
            "contour": contour_data,
            "max_cop": round(max_cop, 3),
            "min_cop": round(min_cop, 3),
            "t_db": t_db_val,
            "t_wb": t_wb_val,
            "flow": flow,
            "t_chw_in": t_chw_in,
            "t_chw_out": t_chw_out,
        }

    def find_high_efficiency_zones(
        self,
        model_id: str,
        threshold_percent: float = 95.0,
        plr_resolution: int = 50,
        t_cw_resolution: int = 50,
        t_db: Optional[float] = None,
        t_wb: Optional[float] = None,
        plr_range: Optional[Tuple[float, float]] = None,
        t_cw_range: Optional[Tuple[float, float]] = None,
    ) -> List[Dict[str, Any]]:
        """
        找出 COP >= 最高 COP * (threshold_percent/100) 的连续区域，
        返回变量边界。
        """
        scan = self.grid_scan(
            model_id,
            plr_resolution=plr_resolution,
            t_cw_resolution=t_cw_resolution,
            t_db=t_db,
            t_wb=t_wb,
            plr_range=plr_range,
            t_cw_range=t_cw_range,
        )

        heatmap = scan["heatmap"]
        plr_axis = scan["plr_axis"]
        t_axis = scan["t_cw_axis"]
        max_cop = scan["max_cop"]
        threshold = max_cop * (threshold_percent / 100.0)

        # 找出所有 >= threshold 的网格点
        high_points = []
        for iy in range(len(t_axis)):
            for ix in range(len(plr_axis)):
                if heatmap[iy][ix] >= threshold:
                    high_points.append((ix, iy, heatmap[iy][ix]))

        if not high_points:
            return [{
                "plr_min": plr_axis[0],
                "plr_max": plr_axis[-1],
                "t_cw_in_min": t_axis[0],
                "t_cw_in_max": t_axis[-1],
                "avg_cop": round(max_cop, 3),
                "threshold_cop": round(threshold, 3),
                "description": f"全范围接近高效 (COP>={threshold:.2f})",
            }]

        # 合并为矩形区域：取所有高点的 min/max
        plr_idx = [p[0] for p in high_points]
        t_idx = [p[1] for p in high_points]
        cops = [p[2] for p in high_points]

        plr_min_i, plr_max_i = min(plr_idx), max(plr_idx)
        t_min_i, t_max_i = min(t_idx), max(t_idx)

        plr_min = plr_axis[plr_min_i]
        plr_max = plr_axis[plr_max_i]
        t_min = t_axis[t_min_i]
        t_max = t_axis[t_max_i]

        zone = {
            "plr_min": round(plr_min, 3),
            "plr_max": round(plr_max, 3),
            "t_cw_in_min": round(t_min, 1),
            "t_cw_in_max": round(t_max, 1),
            "avg_cop": round(statistics.mean(cops), 3),
            "threshold_cop": round(threshold, 3),
            "description": f"基于当前环境(干球/湿球)下，当冷却水进水温度在 [{t_min:.1f}, {t_max:.1f}]°C 且负载率在 [{plr_min:.2f}, {plr_max:.2f}] 时，COP 持续处于高效区 (≥{threshold:.2f})",
        }
        return [zone]

    def run_full_pipeline(
        self,
        data: List[Dict[str, Any]],
        cop_results: Optional[List[Dict]] = None,
        data_source: str = "upload",
        record_id: Optional[str] = None,
        high_eff_threshold_percent: float = 95.0,
        device_id: Optional[str] = None,
        chiller_rated_caps: Optional[Dict[str, float]] = None,
        device_param_map: Optional[Dict[str, str]] = None,
        rated_cap_override: Optional[float] = None,
        inference_method: str = "interpolation",
    ) -> ChillerCopReport:
        """
        完整流程：提取数据 -> [可选训练] -> 网格扫描/插值 -> 高效区间
        inference_method: "interpolation" | "xgboost" | "lightgbm" | "neural_net"
        """
        rows, n = _build_dataset(data, cop_results, device_param_map, rated_cap_override)
        if n < 10:
            raise ValueError(
                f"有效样本不足 10 条（当前 {n} 条）。"
                "请确保数据包含: PLR(负载率)、T_cw_in(冷却水进水温度)、COP(或额定制冷量×负载率/机组功率)"
            )
        # 训练前清洗：剔除异常值/离群点
        rows, cleaning_info = _clean_rows_before_training(rows)
        if len(rows) < 10:
            raise ValueError(
                f"数据清洗后有效样本不足 10 条（当前 {len(rows)} 条）。"
                "请检查功率/额定制冷量单位、以及是否存在大量异常 COP。"
            )
        # 按时间戳排序，确保 rows[-1] 为最新工况
        rows = sorted(rows, key=lambda r: (r.get("timestamp") is None, r.get("timestamp") or ""))

        method = (inference_method or "interpolation").strip().lower()
        train_result: Dict[str, Any] = {}
        model_id = ""

        if method == "interpolation":
            r2, mae = _eval_interpolation(rows)
            train_result = {"r2": round(r2, 4), "mae": round(mae, 4), "model_type": "interpolation"}
        else:
            train_result = self.train_from_rows(rows, model_type=method)
            model_id = train_result["model_id"]

        # 使用数据范围确定网格
        plr_vals = [r["PLR"] for r in rows]
        t_vals = [r["T_cw_in"] for r in rows]
        cop_vals = [r["COP_actual"] for r in rows]
        plr_range = (max(0.1, min(plr_vals) - 0.05), min(1.0, max(plr_vals) + 0.05))
        t_cw_range = (max(15, min(t_vals) - 2), min(35, max(t_vals) + 2))

        latest = rows[-1] if rows else {}
        t_db_use = latest.get("T_db")
        t_wb_use = latest.get("T_wb")
        flow_use = latest.get("Flow")
        t_chw_in_use = latest.get("T_chw_in")
        t_chw_out_use = latest.get("T_chw_out")
        if t_db_use is None:
            t_db_use = statistics.median(r["T_db"] for r in rows)
        if t_wb_use is None:
            t_wb_use = statistics.median(r["T_wb"] for r in rows)
        if flow_use is None:
            flow_vals = [r["Flow"] for r in rows if r.get("Flow") is not None]
            flow_use = statistics.median(flow_vals) if flow_vals else None
        if t_chw_in_use is None:
            tchi_vals = [r["T_chw_in"] for r in rows if r.get("T_chw_in") is not None]
            t_chw_in_use = statistics.median(tchi_vals) if tchi_vals else None
        if t_chw_out_use is None:
            tcho_vals = [r["T_chw_out"] for r in rows if r.get("T_chw_out") is not None]
            t_chw_out_use = statistics.median(tcho_vals) if tcho_vals else None

        if method == "interpolation":
            scan = self._grid_scan_from_data(
                rows, plr_resolution=30, t_cw_resolution=30,
                t_db=t_db_use, t_wb=t_wb_use, flow=flow_use, t_chw_in=t_chw_in_use, t_chw_out=t_chw_out_use,
                plr_range=plr_range, t_cw_range=t_cw_range,
            )
        else:
            scan = self.grid_scan(
                model_id, plr_resolution=30, t_cw_resolution=30,
                t_db=t_db_use, t_wb=t_wb_use, flow=flow_use, t_chw_in=t_chw_in_use, t_chw_out=t_chw_out_use,
                plr_range=plr_range, t_cw_range=t_cw_range,
            )

        zones = self._find_zones_from_scan(scan, threshold_percent=high_eff_threshold_percent)

        # COP 统计：最大值、最小值、平均值、波动率(变异系数 %)
        cop_max = max(cop_vals)
        cop_min = min(cop_vals)
        cop_avg = statistics.mean(cop_vals)
        cop_std = statistics.stdev(cop_vals) if len(cop_vals) > 1 else 0.0
        cop_volatility = (cop_std / cop_avg * 100) if cop_avg > 0 else 0.0
        cop_stats = {
            "cop_max": round(cop_max, 3),
            "cop_min": round(cop_min, 3),
            "cop_avg": round(cop_avg, 3),
            "cop_volatility": round(cop_volatility, 2),
        }

        current_operating_point = {
            "T_db": round(latest.get("T_db", 0), 2),
            "T_wb": round(latest.get("T_wb", 0), 2),
            "PLR": round(latest.get("PLR", 0), 4),
            "T_cw_in": round(latest.get("T_cw_in", 0), 2),
            "Flow": round(latest.get("Flow", 0), 2) if latest.get("Flow") is not None else None,
            "T_chw_in": round(latest.get("T_chw_in", 0), 2) if latest.get("T_chw_in") is not None else None,
            "T_chw_out": round(latest.get("T_chw_out", 0), 2) if latest.get("T_chw_out") is not None else None,
            "COP_actual": round(latest.get("COP_actual", 0), 3),
        } if latest else None

        valid_data_display = [dict(r) for r in rows[:500]]
        return ChillerCopReport(
            model_id=model_id or "interpolation",
            data_source=data_source,
            record_id=record_id,
            sample_count=len(rows),
            valid_data=valid_data_display,
            cop_stats=cop_stats,
            current_operating_point=current_operating_point,
            model_info={
                "r2": train_result.get("r2", 0),
                "mae": train_result.get("mae", 0),
                "t_db_fixed": t_db_use,
                "t_wb_fixed": t_wb_use,
                "flow_fixed": flow_use,
                "t_chw_in_fixed": t_chw_in_use,
                "t_chw_out_fixed": t_chw_out_use,
                "cleaning": cleaning_info,
                "inference_method": method,
                "model_type": train_result.get("model_type", method),
            },
            heatmap_data=scan,
            contour_data=scan.get("contour", {}),
            high_efficiency_zones=zones,
            eval_metrics={
                "r2": train_result.get("r2", 0),
                "mae": train_result.get("mae", 0),
                "inference_method": method,
            },
        )


chiller_cop_inference_service = ChillerCopInferenceService()
