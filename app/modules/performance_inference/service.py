"""
设备性能推理服务 - 数据驱动+增量学习
"""

from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
import statistics
import json
import os
from copy import deepcopy

from app.modules.performance_inference.schemas import (
    PreprocessStatus, FeatureStats, ModelInfo, InferenceResult,
    InferenceReport, DataSourceType
)
from app.common.utils import generate_id
from app.core.logging import get_logger

logger = get_logger(__name__)

# 常用采集变量和控制变量（可扩展）
COLLECTION_VARS = [
    "Env_DryBulbTemp", "Env_WetBulbTemp", "Env_RelHumidity",
    "Sys_CoolingLoad", "Sys_CoolingCap", "CW_InletTemp", "CW_OutletTemp",
    "CHW_InletTemp", "CHW_OutletTemp", "Equip_L_CH1_LoadRate",
    "Equip_L_CH2_LoadRate", "Equip_M_CH1_LoadRate", "Equip_M_CH2_LoadRate",
    "Equip_L_CH1_RunStatus", "Equip_L_CH2_RunStatus",
    "Equip_M_CH1_RunStatus", "Equip_M_CH2_RunStatus",
]
CONTROL_VARS = [
    "Sys_CtrlMode", "Set_CHWSupplyTemp", "Set_CHWReturnTemp",
    "Set_CWSupplyTemp", "Set_CWReturnTemp",
]


class PerformanceInferenceService:
    """设备性能推理服务"""
    
    def __init__(self):
        self._models: Dict[str, Dict[str, Any]] = {}
        self._model_dir = os.path.join(os.path.dirname(__file__), "..", "..", "..", "data", "performance_models")
        os.makedirs(self._model_dir, exist_ok=True)
    
    def preprocess(
        self,
        data: List[Dict[str, Any]],
        cop_results: Optional[List[Dict[str, Any]]] = None,
    ) -> Tuple[List[Dict[str, Any]], PreprocessStatus]:
        """
        数据预处理：格式、缺失、异常值、特征衍生
        """
        status = PreprocessStatus(
            total_rows=len(data),
            valid_rows=0,
            missing_filled=0,
            outliers_removed=0,
            format_fixed=0,
        )
        
        if not data:
            return [], status
        
        cop_map = {}
        if cop_results:
            for r in cop_results:
                ts = r.get("timestamp") if isinstance(r, dict) else getattr(r, "timestamp", "")
                cop_map[ts] = r.get("system_cop", 0) if isinstance(r, dict) else getattr(r, "system_cop", 0)
        
        rows = []
        prev_load = None
        prev_cop = None
        run_duration = 0
        start_stop_count = 0
        prev_run_count = 0
        
        for i, row in enumerate(data):
            d = dict(row)
            ts = d.get("timestamp") or d.get("_timestamp") or ""
            
            # 格式修正
            for k, v in list(d.items()):
                if v is None or v == "" or (isinstance(v, str) and v.strip() == ""):
                    d[k] = 0 if k not in ("timestamp", "_timestamp") else ts
                    status.format_fixed += 1
                elif isinstance(v, str) and k not in ("timestamp", "_timestamp"):
                    try:
                        d[k] = float(v)
                        status.format_fixed += 1
                    except (ValueError, TypeError):
                        pass
            
            # 合并COP
            cop_val = cop_map.get(ts, d.get("system_cop", 0))
            if cop_val and cop_val > 0:
                d["system_cop"] = float(cop_val)
            
            # 缺失填充（前向填充）
            for key in COLLECTION_VARS + CONTROL_VARS:
                if key in d and d[key] is not None:
                    continue
                if rows:
                    d[key] = rows[-1].get(key, 0)
                    status.missing_filled += 1
                else:
                    d[key] = 0
            
            # 时间特征衍生
            try:
                if ts:
                    dt = datetime.fromisoformat(ts.replace("Z", "+00:00")[:19])
                else:
                    dt = datetime.now()
            except Exception:
                dt = datetime.now()
            
            d["_hour"] = dt.hour
            d["_weekday"] = dt.weekday()
            d["_month"] = dt.month
            d["_is_workday"] = 1 if dt.weekday() < 5 else 0
            
            # 运行特征衍生
            run_count = sum(
                1 for f in ["Equip_L_CH1_RunStatus", "Equip_L_CH2_RunStatus", "Equip_M_CH1_RunStatus", "Equip_M_CH2_RunStatus"]
                if d.get(f, 0) == 1
            )
            if prev_run_count != run_count:
                start_stop_count += 1
            prev_run_count = run_count
            
            run_duration = run_duration + 5 if run_count > 0 else 0
            d["_run_duration"] = run_duration
            d["_start_stop_count"] = start_stop_count
            
            load_val = d.get("Sys_CoolingLoad", 0) or d.get("Sys_CoolingCap", 0)
            if prev_load and prev_load > 0 and load_val:
                d["_load_change_rate"] = (load_val - prev_load) / prev_load
            else:
                d["_load_change_rate"] = 0
            prev_load = load_val
            
            # 能效特征衍生
            total_power = d.get("Sys_TotalPower", 0) or d.get("total_power", 0)
            cooling = d.get("Sys_CoolingLoad", 0) or d.get("Sys_CoolingCap", 0)
            if cooling and cooling > 0 and total_power and total_power > 0:
                d["_energy_per_cooling"] = total_power / cooling
            else:
                d["_energy_per_cooling"] = 0
            
            cop_val = d.get("system_cop", 0)
            if prev_cop and prev_cop > 0 and cop_val and cop_val > 0:
                d["_cop_change_rate"] = (cop_val - prev_cop) / prev_cop
            else:
                d["_cop_change_rate"] = 0
            prev_cop = cop_val
            
            # 异常值剔除：COP 0-15 外剔除
            cop_val = d.get("system_cop", 0)
            if cop_val and (cop_val < 0 or cop_val > 15):
                status.outliers_removed += 1
                continue
            
            rows.append(d)
            status.valid_rows += 1
        
        return rows, status
    
    def _build_feature_matrix(
        self,
        data: List[Dict[str, Any]],
    ) -> Tuple[List[List[float]], List[str], List[float]]:
        """构建特征矩阵"""
        feature_names = [
            "_hour", "_weekday", "_month", "_is_workday",
            "_run_duration", "_start_stop_count", "_load_change_rate",
            "_energy_per_cooling", "_cop_change_rate",
        ]
        
        for v in COLLECTION_VARS + CONTROL_VARS:
            if v in (data[0] if data else {}):
                feature_names.append(v)
        
        X = []
        y = []
        
        for row in data:
            vec = []
            for fn in feature_names:
                val = row.get(fn, 0)
                if val is None:
                    val = 0
                if isinstance(val, (int, float)) and (val != val or abs(val) > 1e10):
                    val = 0
                try:
                    vec.append(float(val))
                except (ValueError, TypeError):
                    vec.append(0)
            X.append(vec)
            y.append(float(row.get("system_cop", 0) or 0))
        
        return X, feature_names, y
    
    def train_offline(
        self,
        data: List[Dict[str, Any]],
        cop_results: Optional[List[Dict[str, Any]]] = None,
    ) -> ModelInfo:
        """离线预训练"""
        try:
            from sklearn.ensemble import RandomForestRegressor
            from sklearn.model_selection import train_test_split
            from sklearn.metrics import r2_score
        except ImportError:
            logger.warning("sklearn未安装，使用简单线性回归")
            return self._train_simple(data, cop_results)
        
        preprocessed, _ = self.preprocess(data, cop_results)
        if len(preprocessed) < 10:
            raise ValueError("有效数据不足10条，无法训练")
        
        X, feature_names, y = self._build_feature_matrix(preprocessed)
        
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
        
        model = RandomForestRegressor(n_estimators=50, max_depth=10, random_state=42)
        model.fit(X_train, y_train)
        
        y_pred = model.predict(X_test)
        r2 = r2_score(y_test, y_pred)
        
        model_id = generate_id("perf")
        model_info = ModelInfo(
            model_id=model_id,
            version="1.0",
            trained_at=datetime.now().isoformat(),
            sample_count=len(preprocessed),
            feature_count=len(feature_names),
            target="system_cop",
            r2_score=round(r2, 4),
        )
        
        self._models[model_id] = {
            "model": model,
            "feature_names": feature_names,
            "model_info": model_info,
            "preprocessed_sample": preprocessed[:100],
        }
        
        return model_info
    
    def _train_simple(
        self,
        data: List[Dict[str, Any]],
        cop_results: Optional[List[Dict[str, Any]]] = None,
    ) -> ModelInfo:
        """简单加权平均模型（无sklearn时）"""
        preprocessed, _ = self.preprocess(data, cop_results)
        if not preprocessed:
            raise ValueError("无有效数据")
        
        cop_list = [r.get("system_cop", 0) for r in preprocessed if r.get("system_cop")]
        avg_cop = statistics.mean(cop_list) if cop_list else 5.0
        
        model_id = generate_id("perf")
        model_info = ModelInfo(
            model_id=model_id,
            version="1.0-simple",
            trained_at=datetime.now().isoformat(),
            sample_count=len(preprocessed),
            feature_count=0,
            target="system_cop",
            r2_score=0,
        )
        
        self._models[model_id] = {
            "model": {"type": "mean", "value": avg_cop},
            "feature_names": [],
            "model_info": model_info,
            "preprocessed_sample": preprocessed[:100],
        }
        return model_info
    
    def incremental_update(
        self,
        model_id: str,
        incremental_data: List[Dict[str, Any]],
        cop_results: Optional[List[Dict[str, Any]]] = None,
    ) -> ModelInfo:
        """在线增量更新"""
        stored = self._models.get(model_id)
        if not stored:
            raise ValueError("模型不存在")
        
        preprocessed, _ = self.preprocess(incremental_data, cop_results)
        if not preprocessed:
            return stored["model_info"]
        
        old_data = stored.get("preprocessed_sample", [])
        combined = old_data + preprocessed
        
        return self.train_offline(combined, None)
    
    def infer(
        self,
        model_id: str,
        data: List[Dict[str, Any]],
        cop_results: Optional[List[Dict[str, Any]]] = None,
        high_efficiency_threshold_percentile: float = 75,
    ) -> List[InferenceResult]:
        """推理并标记高能效区间"""
        stored = self._models.get(model_id)
        if not stored:
            raise ValueError("模型不存在")
        
        preprocessed, _ = self.preprocess(data, cop_results)
        if not preprocessed:
            return []
        
        model = stored["model"]
        feature_names = stored["feature_names"]
        
        results = []
        for row in preprocessed:
            ts = row.get("timestamp") or row.get("_timestamp", "")
            actual = float(row.get("system_cop", 0) or 0)
            
            if isinstance(model, dict) and model.get("type") == "mean":
                pred = model.get("value", 5.0)
            else:
                vec = []
                for fn in feature_names:
                    vec.append(float(row.get(fn, 0) or 0))
                pred = float(model.predict([vec])[0])
            
            results.append(InferenceResult(
                timestamp=ts,
                predicted_cop=round(pred, 4),
                actual_cop=round(actual, 4) if actual else None,
                is_high_efficiency=False,
                feature_values={fn: row.get(fn, 0) for fn in feature_names[:5]},
            ))
        
        cop_values = [r.predicted_cop for r in results]
        if len(cop_values) >= 2:
            sorted_cops = sorted(cop_values)
            idx = int(len(sorted_cops) * high_efficiency_threshold_percentile / 100)
            idx = min(idx, len(sorted_cops) - 1)
            threshold = sorted_cops[idx]
            
            for r in results:
                r.is_high_efficiency = r.predicted_cop >= threshold
        
        return results
    
    def find_high_efficiency_ranges(
        self,
        results: List[InferenceResult],
        min_consecutive: int = 3,
    ) -> List[Dict[str, Any]]:
        """找出高能效连续区间"""
        ranges = []
        start_idx = None
        
        for i, r in enumerate(results):
            if r.is_high_efficiency:
                if start_idx is None:
                    start_idx = i
            else:
                if start_idx is not None and (i - start_idx) >= min_consecutive:
                    ranges.append({
                        "start_index": start_idx,
                        "end_index": i - 1,
                        "start_time": results[start_idx].timestamp,
                        "end_time": results[i - 1].timestamp,
                        "avg_predicted_cop": statistics.mean(
                            results[j].predicted_cop for j in range(start_idx, i)
                        ),
                        "count": i - start_idx,
                    })
                start_idx = None
        
        if start_idx is not None and (len(results) - start_idx) >= min_consecutive:
            ranges.append({
                "start_index": start_idx,
                "end_index": len(results) - 1,
                "start_time": results[start_idx].timestamp,
                "end_time": results[-1].timestamp,
                "avg_predicted_cop": statistics.mean(
                    results[j].predicted_cop for j in range(start_idx, len(results))
                ),
                "count": len(results) - start_idx,
            })
        
        return ranges
    
    def _pick_field(self, row: Dict, keys: list) -> Optional[float]:
        """从行中选取第一个存在的字段值"""
        for k in keys:
            if k in row and row[k] is not None:
                try:
                    return float(row[k])
                except (ValueError, TypeError):
                    pass
        return None
    
    def _compute_performance_surfaces(
        self,
        preprocessed: List[Dict[str, Any]],
        n_bins: int = 8,
    ) -> Dict[str, Any]:
        """
        工况 = 冷负荷 + 干球 + 湿球 + 相对湿度（外部条件）
        控制变量影响COP
        3D: X=冷负荷(外) Y=控制变量 Z=COP
        仅使用冷负荷>0的数据，负荷率不使用
        """
        # 冷负荷字段（外部条件，必须>0）
        LOAD_KEYS = ["Sys_CoolingLoad", "Sys_CoolingCap"]
        # 工况环境字段：干球、湿球、相对湿度
        ENV_KEYS = ["Env_DryBulbTemp", "Env_WetBulbTemp", "Env_RelHumidity"]
        # 控制变量: (候选字段列表, 名称, 单位)
        CONTROL_VARS = [
            (["Ctrl_L_CHP_PressDiffSet", "Ctrl_M_CHP_PressDiffSet", "Setpt_L_CHP_DeltaP", "Setpt_M_CHP_DeltaP"], "冷冻水压差", "bar"),
            (["Setpt_L_CH1_LWT", "Setpt_L_CH2_LWT", "Ctrl_CH1_OutletTempSet", "Ctrl_CH2_OutletTempSet", "CHW_OutletTemp", "CHW_InletTemp"], "主机出水温度", "°C"),
            (["Sys_CW_TempDiff", "Ctrl_CW_DeltaTSet", "Setpt_CT_Approach"], "冷却水温差", "°C"),
            (["Sys_CW_InletTemp", "Setpt_CW_EWT"], "冷却水塔出水温度", "°C"),
        ]
        
        sample = preprocessed[0] if preprocessed else {}
        load_key = next((k for k in LOAD_KEYS if k in sample), None)
        if not load_key:
            load_key = "Sys_CoolingLoad"
        
        # 仅保留 system_cop>0 且 冷负荷>0 的数据
        rows = []
        for r in preprocessed:
            cop = r.get("system_cop", 0) or 0
            load = self._pick_field(r, LOAD_KEYS)
            if cop > 0 and load is not None and load > 0:
                rows.append(r)
        
        if len(rows) < 10:
            return {"surfaces": [], "high_efficiency_intervals": []}
        
        load_vals = [float(self._pick_field(r, LOAD_KEYS) or 0) for r in rows]
        # 工况：干球、湿球、相对湿度
        dry_vals = [float(self._pick_field(r, ["Env_DryBulbTemp"]) or 0) for r in rows]
        wet_vals = [float(self._pick_field(r, ["Env_WetBulbTemp"]) or 0) for r in rows]
        hum_vals = [float(self._pick_field(r, ["Env_RelHumidity"]) or 0) for r in rows]
        
        surfaces = []
        high_efficiency_intervals = []
        
        for ctrl_keys, ctrl_label, unit in CONTROL_VARS:
            ctrl_vals = []
            for r in rows:
                v = self._pick_field(r, ctrl_keys)
                ctrl_vals.append(v if v is not None else 0)
            
            # 冷负荷>0 已保证，控制变量可有值
            valid = [(l, c, p, d, w, h) for l, c, p, d, w, h in zip(
                load_vals, ctrl_vals, [float(r.get("system_cop", 0) or 0) for r in rows],
                dry_vals, wet_vals, hum_vals
            ) if l > 0]
            if len(valid) < 10:
                continue
            
            loads = [v[0] for v in valid]
            ctrls = [v[1] for v in valid]
            cops = [v[2] for v in valid]
            load_min, load_max = min(loads), max(loads) or 1
            ctrl_min, ctrl_max = min(ctrls), max(ctrls) or 1
            if load_max <= load_min:
                load_max = load_min + 1
            if ctrl_max <= ctrl_min:
                ctrl_max = ctrl_min + 1
            
            bins_x = [load_min + (load_max - load_min) * i / n_bins for i in range(n_bins + 1)]
            bins_y = [ctrl_min + (ctrl_max - ctrl_min) * i / n_bins for i in range(n_bins + 1)]
            heatmap = [[0.0] * n_bins for _ in range(n_bins)]
            counts = [[0] * n_bins for _ in range(n_bins)]
            
            for v in valid:
                l, c, cop = v[0], v[1], v[2]
                ix = min(int((l - load_min) / (load_max - load_min) * n_bins) if load_max > load_min else 0, n_bins - 1)
                iy = min(int((c - ctrl_min) / (ctrl_max - ctrl_min) * n_bins) if ctrl_max > ctrl_min else 0, n_bins - 1)
                ix, iy = max(0, ix), max(0, iy)
                heatmap[iy][ix] += cop
                counts[iy][ix] += 1
            
            for iy in range(n_bins):
                for ix in range(n_bins):
                    heatmap[iy][ix] = round(heatmap[iy][ix] / counts[iy][ix], 3) if counts[iy][ix] > 0 else None
            
            scatter3d = [
                [round(l, 2), round(c, 2), round(p, 3)]
                for l, c, p, d, w, h in list(valid)[:500]
            ]
            scatter3d_env = [
                {"dry": round(d, 1), "wet": round(w, 1), "hum": round(h, 1)}
                for l, c, p, d, w, h in list(valid)[:500]
            ]
            
            # 高能效区间：按控制变量分箱，找COP最高的区间
            n_ctrl_bins = 10
            ctrl_bins = [ctrl_min + (ctrl_max - ctrl_min) * i / n_ctrl_bins for i in range(n_ctrl_bins + 1)]
            bin_cop_sum = [0.0] * n_ctrl_bins
            bin_count = [0] * n_ctrl_bins
            for v in valid:
                l, c, cop = v[0], v[1], v[2]
                ib = min(int((c - ctrl_min) / (ctrl_max - ctrl_min) * n_ctrl_bins) if ctrl_max > ctrl_min else 0, n_ctrl_bins - 1)
                ib = max(0, ib)
                bin_cop_sum[ib] += cop
                bin_count[ib] += 1
            bin_avg = [bin_cop_sum[i] / bin_count[i] if bin_count[i] > 0 else 0 for i in range(n_ctrl_bins)]
            best_idx = max(range(n_ctrl_bins), key=lambda i: bin_avg[i]) if bin_avg else 0
            best_range = [round(ctrl_bins[best_idx], 2), round(ctrl_bins[best_idx + 1], 2)]
            best_cop = round(bin_avg[best_idx], 3) if bin_count[best_idx] > 0 else 0
            
            high_efficiency_intervals.append({
                "control_var": ctrl_label,
                "unit": unit,
                "high_efficiency_range": best_range,
                "avg_cop_in_range": best_cop,
                "sample_count": bin_count[best_idx],
            })
            
            surfaces.append({
                "chiller_name": "系统",
                "x_axis": "冷负荷(外部条件)",
                "condition_note": "工况: 干球+湿球+相对湿度",
                "y_axis": ctrl_label + "(" + unit + ")",
                "z_label": "COP",
                "heatmap_data": heatmap,
                "x_labels": [f"{bins_x[i]:.0f}~{bins_x[i+1]:.0f}" for i in range(n_bins)],
                "y_labels": [f"{bins_y[i]:.1f}~{bins_y[i+1]:.1f}" for i in range(n_bins)],
                "scatter3d": scatter3d,
                "scatter3d_env": scatter3d_env,
                "load_range": [load_min, load_max],
                "y_range": [ctrl_min, ctrl_max],
                "high_efficiency_range": best_range,
            })
        
        return {"surfaces": surfaces, "high_efficiency_intervals": high_efficiency_intervals}
    
    def run_full_pipeline(
        self,
        data: List[Dict[str, Any]],
        cop_results: Optional[List[Dict[str, Any]]] = None,
        data_source: str = "converted",
        record_id: Optional[str] = None,
    ) -> InferenceReport:
        """完整流程：预处理 -> 训练 -> 推理 -> 高能效区间"""
        report_id = generate_id("inf")
        
        preprocessed, preprocess_status = self.preprocess(data, cop_results)
        if len(preprocessed) < 5:
            raise ValueError("有效数据不足，无法进行推理")
        
        model_info = self.train_offline(preprocessed, None)
        
        results = self.infer(model_info.model_id, preprocessed, None, 75)
        high_ranges = self.find_high_efficiency_ranges(results, 3)
        
        X, feature_names, y = self._build_feature_matrix(preprocessed)
        feature_stats = []
        for j, fn in enumerate(feature_names):
            vals = [row[j] for row in X]
            if vals:
                feature_stats.append(FeatureStats(
                    feature_name=fn,
                    feature_id=fn,
                    min_value=round(min(vals), 4),
                    max_value=round(max(vals), 4),
                    mean_value=round(statistics.mean(vals), 4),
                    std_value=round(statistics.stdev(vals), 4) if len(vals) > 1 else 0,
                ))
        
        collection_vars = [v for v in COLLECTION_VARS if v in (preprocessed[0] if preprocessed else {})]
        control_vars = [v for v in CONTROL_VARS if v in (preprocessed[0] if preprocessed else {})]
        
        timestamps = [r.timestamp for r in results]
        cop_series = [r.predicted_cop for r in results]
        is_high = [1 if r.is_high_efficiency else 0 for r in results]
        
        performance_surfaces = self._compute_performance_surfaces(preprocessed)
        
        chart_data = {
            "timestamps": timestamps,
            "cop_series": cop_series,
            "is_high_efficiency": is_high,
            "actual_cop": [r.actual_cop or 0 for r in results],
            "high_efficiency_ranges": high_ranges,
            **performance_surfaces,
        }
        
        report = InferenceReport(
            report_id=report_id,
            data_source=data_source,
            record_id=record_id,
            preprocess_status=preprocess_status,
            feature_stats=feature_stats,
            model_info=model_info,
            collection_vars=collection_vars,
            control_vars=control_vars,
            inference_results=results[:500],
            high_efficiency_ranges=high_ranges,
            chart_data=chart_data,
        )
        
        return report


performance_inference_service = PerformanceInferenceService()
