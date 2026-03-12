"""
冻水机组 COP 推理模块 - FastAPI 路由
"""

from typing import List, Optional, Dict, Any
import json
from fastapi import APIRouter, HTTPException, UploadFile, File, Body, Form, Query
from fastapi.responses import HTMLResponse

from app.modules.chiller_cop_inference.service import (
    chiller_cop_inference_service,
    filter_data_by_param_mapping,
)
from app.modules.data_converter.service import data_converter_service
from app.modules.cop_analysis.service import cop_analysis_service
from app.modules.realtime_collection.service import realtime_collection_service
from app.modules.config_manager.service import config_manager_service
from app.modules.topology.service import topology_service
from app.common.schemas import BaseResponse
from app.core.logging import get_logger

logger = get_logger(__name__)

# tagid -> 标准字段名（设备参数）
CHILLER_DEVICE_TAGID_MAP = {
    "chiller_D_LOAD": "LoadRate",
    "chiller_D_POWER": "Power",
    "chiller_D_CWD_TEMP": "Approach",
    "chiller_D_CHI_TEMP": "T_chw_in",      # 机组冷冻水进水温度
    "chiller_D_CHO_TEMP": "T_chw_out",     # 机组冷冻水出水温度
    "chiller_D_RunStatus": "RunStatus",    # 启停状态，需==1才为有效
    "chiller_D_AvailStatus": "AvailStatus",  # 可用状态，需==1才为有效
}
# 站点参数 tagid
SITE_TAGID_DRY_BULB = "SITE_P_D_TEMP"   # 干球温度
SITE_TAGID_WET_BULB = "SITE_P_W_TEMP"   # 湿球温度
# 冷却水进水温度：系统级参数 tagid
TAGID_CW_INLET_TEMP = "CoolingWater_System_S_CWR_TEMP"
# 冷冻水主管路流量：冷冻水系统参数 tagid
TAGID_CHW_ML_FLOAT = "ChilledWater_System_S_ML_FLOAT"

router = APIRouter(prefix="/chiller-cop-inference", tags=["冻水机组COP推理"])


@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
async def chiller_cop_page():
    """冻水机组 COP 推理 Web 界面"""
    return _get_chiller_cop_html()


@router.get("/converted-records")
async def get_converted_records():
    """获取转换记录列表"""
    records = data_converter_service.get_saved_records()
    return BaseResponse.success(records)


def _collect_chillers_from_config(config: dict) -> list:
    """从 config dict 提取 type=chiller 的设备（大小写不敏感）"""
    devices = config.get("devices", [])
    return [
        d
        for d in devices
        if str(d.get("type", "")).strip().lower() == "chiller"
        and d.get("enabled", True) is not False
    ]


@router.get("/topology-chillers")
async def get_topology_chillers():
    """从拓扑配置获取冻水机组列表及参数映射、额定制冷量。优先用 config_manager，空则回退到 topology(tolopy.jsonc)。"""
    config = config_manager_service.get_config()
    chiller_devices = _collect_chillers_from_config(config)

    if not chiller_devices:
        topology_service.load_config()
        cfg = topology_service.get_config()
        chiller_devices = _collect_chillers_from_config(cfg)
        if chiller_devices:
            config = cfg
            logger.info("topology-chillers: 从 tolopy.jsonc 回退加载到 %d 台冻水机组", len(chiller_devices))

    devices = chiller_devices
    params = config.get("param", [])

    chillers = []
    for dev in devices:
        dev_id = dev.get("id", "")
        dev_name = dev.get("name", dev_id)
        rated_cap = dev.get("ratedCoolingCap") or dev.get("rated_cooling_cap")
        if rated_cap is not None:
            try:
                rated_cap = float(rated_cap)
            except (ValueError, TypeError):
                rated_cap = None

        # 从 param 中找 belongto=dev_id 的设备参数
        param_map = {}
        for p in params:
            if p.get("belongto") != dev_id:
                continue
            tagid = p.get("tagid", "")
            std_key = CHILLER_DEVICE_TAGID_MAP.get(tagid)
            if std_key:
                param_map[std_key] = p.get("id", "")

        chillers.append({
            "id": dev_id,
            "name": dev_name,
            "ratedCoolingCap": rated_cap,
            "paramIds": param_map,
        })
    return BaseResponse.success({"chillers": chillers})


@router.get("/topology-scenarios")
async def get_topology_scenarios():
    """从拓扑配置获取场景列表，用于选择冻水机组时确定归属冷冻水系统"""
    config = config_manager_service.get_config()
    if not config:
        topology_service.load_config()
        config = topology_service.get_config()
    scenarios = config.get("scenarios", [])
    items = [{"id": s.get("id", i), "name": f"场景{s.get('id', i)}"} for i, s in enumerate(scenarios)]
    return BaseResponse.success({"scenarios": items})


def _get_chiller_system_by_scenario(config: dict, device_id: str, scenario_id: Optional[int]) -> Optional[str]:
    """根据场景与设备ID，返回设备归属的冷冻水系统ID"""
    scenarios = config.get("scenarios", [])
    sid = scenario_id if scenario_id is not None else config.get("current_scenario", 0)
    for s in scenarios:
        if s.get("id") == sid:
            for sd in s.get("system_devices", []):
                if device_id in (sd.get("devices") or []):
                    return sd.get("system_id")
            break
    return None


@router.post("/save-chiller-rated-cap")
async def save_chiller_rated_cap(
    device_id: str = Query(..., description="设备ID"),
    rated_cooling_cap: float = Query(..., description="额定制冷量 kW"),
):
    """保存指定冻水机组的额定制冷量到拓扑配置"""
    config = config_manager_service.get_config()
    devices = config.get("devices", [])
    for i, d in enumerate(devices):
        if d.get("id") == device_id and d.get("type") == "chiller":
            data = dict(d)
            data["ratedCoolingCap"] = float(rated_cooling_cap)
            await config_manager_service.update_item("devices", i, data)
            return BaseResponse.success(None, "已保存")
    return BaseResponse.error("未找到该冻水机组", code=404)


def _resolve_device_params(
    device_id: Optional[str],
    chiller_rated_caps: Dict[str, float],
    scenario_id: Optional[int] = None,
):
    """
    拓扑参数映射逻辑：
    - 干球/湿球：site 级；负载率/功率/小温差：设备级
    - 冷却水进水温度：tagid=CoolingWater_System_S_CWR_TEMP
    - 流量：根据拓扑场景确定机组归属冷冻水系统，取 tagid=ChilledWater_System_S_ML_FLOAT 的参数
    """
    device_param_map = None
    rated_cap_override = None
    config = config_manager_service.get_config()
    params = config.get("param", [])
    site_id = config.get("site_id", "")

    if device_id:
        devices = [d for d in config.get("devices", []) if d.get("type") == "chiller"]
        for dev in devices:
            if dev.get("id") == device_id:
                rated_cap_override = chiller_rated_caps.get(device_id)
                if rated_cap_override is None:
                    rc = dev.get("ratedCoolingCap") or dev.get("rated_cooling_cap")
                    if rc is not None:
                        try:
                            rated_cap_override = float(rc)
                        except (ValueError, TypeError):
                            pass
                break

    # 构建参数映射（含站点级、设备级、系统级）
    param_map = {}

    # 干球温度：归属站点的 SITE_P_D_TEMP
    t_db_ids = [p["id"] for p in params if p.get("belongto") == site_id and p.get("tagid") == SITE_TAGID_DRY_BULB]
    if t_db_ids:
        param_map["T_db"] = t_db_ids

    # 湿球温度：归属站点的 SITE_P_W_TEMP
    t_wb_ids = [p["id"] for p in params if p.get("belongto") == site_id and p.get("tagid") == SITE_TAGID_WET_BULB]
    if t_wb_ids:
        param_map["T_wb"] = t_wb_ids

    # 负载率、功耗、冷凝器小温差：设备参数
    if device_id:
        for p in params:
            if p.get("belongto") != device_id:
                continue
            tagid = p.get("tagid", "")
            std_key = CHILLER_DEVICE_TAGID_MAP.get(tagid)
            if std_key:
                param_map[std_key] = [p["id"]]  # 单设备单参数，用列表统一处理

    # 冷却水进水温度：tagid=CoolingWater_System_S_CWR_TEMP
    t_cw_ids = [p["id"] for p in params if p.get("tagid") == TAGID_CW_INLET_TEMP]
    if not t_cw_ids:
        t_cw_ids = [p["id"] for p in params if p.get("tagid") == "CoolingWater_System_S_CWR_PRESS"]
    if t_cw_ids:
        param_map["T_cw_in"] = t_cw_ids

    # 流量：选定机组 + 拓扑场景 -> 归属冷冻水系统 -> tagid=ChilledWater_System_S_ML_FLOAT
    if device_id:
        system_id = _get_chiller_system_by_scenario(config, device_id, scenario_id)
        if system_id:
            flow_ids = [p["id"] for p in params if p.get("belongto") == system_id and p.get("tagid") == TAGID_CHW_ML_FLOAT]
            if flow_ids:
                param_map["Flow"] = flow_ids

    if param_map:
        device_param_map = param_map

    return device_param_map, rated_cap_override


def _flatten_nsdata_records(records: list) -> list:
    """
    实时采集 nsdata 常见格式为 {site_id,timestamp,data_version,param:{...}}。
    推理模块需要将 param 内的动态字段扁平化到顶层，才能被参数映射/字段别名提取。
    """
    if not records:
        return records
    flattened = []
    for r in records:
        if not isinstance(r, dict):
            continue
        param = r.get("param")
        if isinstance(param, dict) and param:
            row = dict(r)
            # param 字段扁平化；同名键以顶层为准
            for k, v in param.items():
                if k not in row:
                    row[k] = v
            flattened.append(row)
        else:
            flattened.append(r)
    return flattened


@router.post("/run-from-converted/{record_id}")
async def run_from_converted(
    record_id: str,
    body: Optional[Dict[str, Any]] = Body(None),
):
    """从转换记录运行推理。body: {device_id?, scenario_id?, chiller_rated_caps?, inference_method?}"""
    try:
        body = body or {}
        device_id = body.get("device_id")
        scenario_id = body.get("scenario_id")
        chiller_rated_caps = body.get("chiller_rated_caps") or {}
        inference_method = body.get("inference_method") or "interpolation"
        device_param_map, rated_cap_override = _resolve_device_params(device_id, chiller_rated_caps, scenario_id)

        record = data_converter_service.get_record_by_id(record_id)
        if not record:
            return BaseResponse.error("记录不存在", code=404)

        rows = record.get("rows", [])
        if not rows:
            return BaseResponse.error("记录无数据", code=400)

        cop_result = await cop_analysis_service.analyze_data(rows)
        cop_results = cop_result.get("cop_results", [])

        rows = filter_data_by_param_mapping(rows, device_param_map)

        report = chiller_cop_inference_service.run_full_pipeline(
            rows, cop_results, "converted", record_id,
            device_param_map=device_param_map,
            rated_cap_override=rated_cap_override,
            inference_method=inference_method,
        )
        return BaseResponse.success(report.model_dump(), "推理完成")
    except ValueError as e:
        return BaseResponse.error(str(e), code=400)
    except Exception as e:
        logger.exception("冻水机组COP推理失败(converted)")
        return BaseResponse.error(f"推理失败: {str(e)}", code=500)


@router.post("/run-from-upload")
async def run_from_upload(
    files: List[UploadFile] = File(...),
    device_id: Optional[str] = Form(None),
    scenario_id: Optional[str] = Form(None),
    chiller_rated_caps_json: Optional[str] = Form(None),
    inference_method: Optional[str] = Form("interpolation"),
):
    """从上传文件运行推理。Form: device_id?, chiller_rated_caps_json? (JSON string)"""
    try:
        chiller_rated_caps = {}
        if chiller_rated_caps_json:
            try:
                chiller_rated_caps = json.loads(chiller_rated_caps_json)
            except json.JSONDecodeError:
                pass
        if not files:
            return BaseResponse.error("请上传数据文件", code=400)

        try:
            sid = int(scenario_id) if scenario_id is not None and str(scenario_id).strip() else None
        except (ValueError, TypeError):
            sid = None
        device_param_map, rated_cap_override = _resolve_device_params(device_id, chiller_rated_caps, sid)

        all_data = []
        for f in files:
            content = await f.read()
            try:
                text = content.decode("utf-8")
            except UnicodeDecodeError:
                text = content.decode("gbk", errors="ignore")

            convert_result = await data_converter_service.convert_json_file(f.filename, text)
            all_data.extend(convert_result.rows)

        if not all_data:
            return BaseResponse.error("无法解析数据", code=400)

        cop_result = await cop_analysis_service.analyze_data(all_data)
        cop_results = cop_result.get("cop_results", [])

        all_data = filter_data_by_param_mapping(all_data, device_param_map)

        report = chiller_cop_inference_service.run_full_pipeline(
            all_data, cop_results, "upload",
            device_param_map=device_param_map,
            rated_cap_override=rated_cap_override,
            inference_method=inference_method or "interpolation",
        )
        return BaseResponse.success(report.model_dump(), "推理完成")
    except ValueError as e:
        return BaseResponse.error(str(e), code=400)
    except Exception as e:
        logger.exception("冻水机组COP推理失败(upload)")
        return BaseResponse.error(f"推理失败: {str(e)}", code=500)


@router.post("/run-from-realtime")
async def run_from_realtime(    body: Optional[Dict[str, Any]] = Body(None)):
    """从实时采集运行推理。body: {device_id?, scenario_id?, chiller_rated_caps?: {}}"""
    try:
        body = body or {}
        device_id = body.get("device_id")
        scenario_id = body.get("scenario_id")
        chiller_rated_caps = body.get("chiller_rated_caps") or {}
        device_param_map, rated_cap_override = _resolve_device_params(device_id, chiller_rated_caps, scenario_id)

        records = await realtime_collection_service.get_all_records()
        if not records:
            return BaseResponse.error("暂无实时采集数据", code=400)

        # 实时数据常为 nsdata 格式：param 字段需扁平化
        records = _flatten_nsdata_records(records)

        cop_result = await cop_analysis_service.analyze_data(records)
        cop_results = cop_result.get("cop_results", [])

        records = filter_data_by_param_mapping(records, device_param_map)

        inference_method = body.get("inference_method") or "interpolation"
        report = chiller_cop_inference_service.run_full_pipeline(
            records, cop_results, "realtime",
            device_param_map=device_param_map,
            rated_cap_override=rated_cap_override,
            inference_method=inference_method,
        )
        return BaseResponse.success(report.model_dump(), "推理完成")
    except ValueError as e:
        return BaseResponse.error(str(e), code=400)
    except Exception as e:
        logger.exception("冻水机组COP推理失败(realtime)")
        return BaseResponse.error(f"推理失败: {str(e)}", code=500)


def _get_chiller_cop_html() -> str:
    """返回冻水机组 COP 推理 Web 界面"""
    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>冻水机组 COP 推理 - 高效区间识别</title>
    <script src="https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js"></script>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            background: linear-gradient(135deg, #0d47a1 0%, #1565c0 100%); min-height: 100vh; padding: 20px; }
        .container { max-width: 1200px; margin: 0 auto; }
        .header { text-align: center; color: white; margin-bottom: 24px; }
        .header h1 { font-size: 1.8rem; margin-bottom: 6px; }
        .header p { opacity: 0.9; font-size: 13px; }
        .card { background: white; border-radius: 12px; box-shadow: 0 8px 32px rgba(0,0,0,0.15);
            padding: 24px; margin-bottom: 20px; }
        .card h2 { color: #1565c0; margin-bottom: 16px; font-size: 1.1rem;
            border-bottom: 2px solid #e3f2fd; padding-bottom: 8px; }
        .source-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
        .source-card { padding: 20px; border: 2px solid #e0e0e0; border-radius: 10px;
            cursor: pointer; transition: all 0.3s; background: #fafafa; text-align: center; }
        .source-card:hover, .source-card.active { border-color: #1565c0; background: #e3f2fd; }
        .source-card.active { box-shadow: 0 4px 12px rgba(21,101,192,0.3); }
        .source-card h4 { font-size: 15px; color: #0d47a1; margin-bottom: 6px; }
        .source-card p { font-size: 12px; color: #666; }
        .upload-zone { border: 3px dashed #ccc; border-radius: 10px; padding: 32px;
            text-align: center; cursor: pointer; background: #f9f9f9; margin-top: 12px; }
        .upload-zone:hover { border-color: #1565c0; background: #e3f2fd; }
        .file-input { display: none; }
        .btn { padding: 10px 24px; border: none; border-radius: 6px; font-size: 14px;
            font-weight: 600; cursor: pointer; margin: 4px; }
        .btn-primary { background: linear-gradient(135deg, #0d47a1, #1565c0); color: white; }
        .btn-primary:hover:not(:disabled) { transform: translateY(-1px); box-shadow: 0 4px 16px rgba(13,71,161,0.4); }
        .btn-primary:disabled { opacity: 0.5; cursor: not-allowed; transform: none; }
        .loading { display: none; text-align: center; padding: 32px; }
        .loading.show { display: block; }
        .spinner { width: 40px; height: 40px; border: 4px solid #f3f3f3; border-top: 4px solid #1565c0;
            border-radius: 50%; animation: spin 1s linear infinite; margin: 0 auto 16px; }
        @keyframes spin { to { transform: rotate(360deg); } }
        .result-section { display: none; }
        .result-section.show { display: block; }
        .stats-row { display: flex; gap: 16px; flex-wrap: wrap; margin-bottom: 16px; }
        .stat-card { padding: 16px 24px; border-radius: 8px; background: #e3f2fd;
            flex: 1; min-width: 120px; text-align: center; }
        .stat-card .value { font-size: 1.5rem; font-weight: bold; color: #0d47a1; }
        .stat-card .label { font-size: 12px; color: #666; margin-top: 4px; }
        .zone-item { padding: 14px 18px; margin-bottom: 10px; border-radius: 8px;
            background: linear-gradient(135deg, #e8f5e9, #c8e6c9); border-left: 4px solid #2e7d32; }
        .zone-item .desc { font-size: 13px; color: #1b5e20; line-height: 1.5; }
        .zone-item .params { font-size: 12px; color: #555; margin-top: 6px; }
        .chart-wrapper { width: 100%; height: 420px; min-height: 350px; }
        .charts-row { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
        @media (max-width: 900px) { .charts-row { grid-template-columns: 1fr; } }
        .converted-list { max-height: 220px; overflow-y: auto; }
        .converted-item { padding: 10px 14px; margin-bottom: 6px; border: 1px solid #e0e0e0;
            border-radius: 8px; cursor: pointer; }
        .converted-item:hover, .converted-item.selected { background: #e3f2fd; border-color: #1565c0; }
        .nav-link { display: inline-block; margin-bottom: 12px; color: #e3f2fd;
            text-decoration: none; font-size: 14px; }
        .nav-link:hover { text-decoration: underline; }
        .config-row { margin-bottom: 16px; }
        .config-row label { display: inline-block; min-width: 120px; font-size: 13px; }
        .config-row select, .config-row input { padding: 6px 10px; border: 1px solid #ddd; border-radius: 4px; font-size: 13px; }
        .chiller-rated-list { margin-top: 12px; }
        .chiller-rated-item { display: flex; align-items: center; gap: 12px; margin-bottom: 8px; }
        .chiller-rated-item label { min-width: 140px; }
        #validDataTable td, #validDataTable th { padding: 6px 10px; border: 1px solid #e0e0e0; }
        #validDataTable tbody tr:nth-child(even) { background: #f9f9f9; }
    </style>
</head>
<body>
    <div class="container">
        <a href="/" class="nav-link">← 返回首页</a>
        <div class="header">
            <h1>冻水机组 COP 推理</h1>
            <p>输入: T_db, T_wb, PLR, T_cw_in | 输出: COP 热力图 + 高效区间</p>
        </div>

        <div class="card" id="inputCard">
            <h2>高效区间分析 - 选择设备</h2>
            <div class="config-row">
                <label>冻水机组：</label>
                <select id="deviceSelect" style="min-width:200px;">
                    <option value="">系统聚合（不指定单台）</option>
                </select>
            </div>
            <div class="config-row" style="margin-top:12px;">
                <label>拓扑场景：</label>
                <select id="scenarioSelect" style="min-width:200px;">
                    <option value="">使用默认</option>
                </select>
                <span style="font-size:12px;color:#666;margin-left:8px;">选定单台机组时确定归属冷冻水系统及流量参数</span>
            </div>
            <div class="config-row" style="margin-top:12px;">
                <label>推理方式：</label>
                <select id="inferenceMethod" style="min-width:200px;">
                    <option value="interpolation" selected>当前数据插值 (scipy)</option>
                    <option value="xgboost">XGBoost</option>
                    <option value="lightgbm">LightGBM</option>
                    <option value="neural_net">神经网络 (MLP)</option>
                </select>
                <span style="font-size:12px;color:#666;margin-left:8px;">热力图/等高线及高效区间的生成方式</span>
            </div>
            <div id="chillerRatedSection" class="chiller-rated-list">
                <p style="font-size:13px;color:#666;">冻水机组类型需设定额定制冷量(kW)，用于 COP=额定制冷量×负载率/功率</p>
            </div>

            <h2 style="margin-top:20px;">选择数据源</h2>
            <div class="source-grid">
                <div class="source-card active" data-source="converted" onclick="selectSource('converted')">
                    <h4>📊 转换记录</h4>
                    <p>JSON 转换工具保存的积累数据</p>
                </div>
                <div class="source-card" data-source="upload" onclick="selectSource('upload')">
                    <h4>📁 文件上传</h4>
                    <p>上传 JSON 数据文件</p>
                </div>
                <div class="source-card" data-source="realtime" onclick="selectSource('realtime')">
                    <h4>📡 实时采集</h4>
                    <p>MQTT 采集的实时数据</p>
                </div>
            </div>

            <div id="convertedSection">
                <div style="margin-top:16px;padding:16px;background:#f5f5f5;border-radius:10px;">
                    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
                        <h4 style="color:#333;">选择转换记录</h4>
                        <button onclick="loadConvertedRecords()" class="btn btn-primary" style="padding:6px 14px;font-size:13px;">刷新</button>
                    </div>
                    <div id="convertedRecordsList" class="converted-list"></div>
                    <div id="selectedConvertedInfo" style="margin-top:10px;display:none;padding:10px;background:#e3f2fd;border-radius:8px;font-size:13px;">
                        已选: <strong id="selectedConvertedName"></strong> | 共 <span id="selectedConvertedRows">0</span> 条
                    </div>
                </div>
            </div>

            <div id="uploadSection" style="display:none;">
                <div class="upload-zone" id="dropZone" onclick="document.getElementById('fileInput').click()">
                    <p style="font-size:14px;color:#666;">点击或拖拽 JSON 文件到此处</p>
                    <input type="file" class="file-input" id="fileInput" multiple accept=".json">
                </div>
                <div id="fileList" style="margin-top:8px;font-size:13px;"></div>
            </div>

            <div id="realtimeSection" style="display:none;">
                <div style="padding:20px;background:#f5f5f5;border-radius:10px;text-align:center;">
                    <p style="color:#666;margin-bottom:12px;">使用当前 MQTT 采集的实时数据进行推理</p>
                    <div id="realtimeStatus" style="font-size:13px;color:#888;">采集记录: 检查中...</div>
                </div>
            </div>

            <div style="margin-top:20px;">
                <button class="btn btn-primary" id="runBtn" onclick="runInference()">开始推理</button>
            </div>
        </div>

        <div class="loading" id="loading">
            <div class="spinner"></div>
            <p>正在训练模型、网格扫描、识别高效区间...</p>
        </div>

        <div class="result-section" id="resultSection">
            <div class="card">
                <h2>模型与评估</h2>
                <div style="font-size:13px;color:#666;margin-bottom:12px;">推理方式: <strong id="statInferenceMethod">-</strong></div>
                <div class="stats-row">
                    <div class="stat-card"><div class="value" id="statSamples">0</div><div class="label">有效样本</div></div>
                    <div class="stat-card"><div class="value" id="statR2">0</div><div class="label">R²</div></div>
                    <div class="stat-card"><div class="value" id="statMAE">0</div><div class="label">MAE</div></div>
                </div>
                <div style="margin-top:12px;padding:12px;background:#f5f5f5;border-radius:8px;">
                    <div style="font-size:13px;color:#333;margin-bottom:8px;">采集数据 COP 统计：</div>
                    <div class="stats-row" id="copStatsRow">
                        <div class="stat-card"><div class="value" id="statCopMax">-</div><div class="label">COP 最大值</div></div>
                        <div class="stat-card"><div class="value" id="statCopMin">-</div><div class="label">COP 最小值</div></div>
                        <div class="stat-card"><div class="value" id="statCopAvg">-</div><div class="label">COP 平均值</div></div>
                        <div class="stat-card"><div class="value" id="statCopVol">-</div><div class="label">波动率(%)</div></div>
                    </div>
                </div>
            </div>

            <div class="card">
                <h2>映射过滤后的有效数据</h2>
                <p style="font-size:13px;color:#666;margin-bottom:8px;">COP 公式：<strong>COP = (额定制冷量 × 负载率) / 机组功率</strong>（制冷量、功率单位需一致，如均为 kW）</p>
                <p style="font-size:13px;color:#666;margin-bottom:12px;">根据拓扑参数映射提取的标准化数据（含冷凝器小温差）；选定单台机组时仅保留 启停状态=1 且 可用状态=1 的记录 <span id="validDataCount" style="font-weight:bold;color:#1565c0;"></span></p>
                <div style="margin-bottom:10px;display:flex;align-items:center;gap:16px;flex-wrap:wrap;">
                    <span style="font-size:13px;color:#666;">每页</span>
                    <select id="validDataPageSize" style="padding:4px 8px;font-size:13px;">
                        <option value="20">20 条</option>
                        <option value="50" selected>50 条</option>
                        <option value="100">100 条</option>
                        <option value="200">200 条</option>
                        <option value="500">500 条</option>
                    <option value="9999">全部</option>
                    </select>
                    <span id="validDataPageInfo" style="font-size:13px;color:#666;"></span>
                    <button type="button" class="btn" id="validDataPrev" style="padding:4px 12px;font-size:12px;background:#e3f2fd;">上一页</button>
                    <button type="button" class="btn" id="validDataNext" style="padding:4px 12px;font-size:12px;background:#e3f2fd;">下一页</button>
                </div>
                <div style="max-height:400px;overflow:auto;min-height:80px;">
                    <table id="validDataTable" style="width:100%;border-collapse:collapse;font-size:13px;">
                        <thead><tr style="background:#e3f2fd;"><th>时间戳</th><th>干球温度</th><th>湿球温度</th><th>负载率</th><th>冷却水进水温度</th><th>冷冻水进水温度</th><th>冷冻水出水温度</th><th>流量</th><th>冷凝器小温差</th><th>机组功率(kW)</th><th>COP</th></tr></thead>
                        <tbody></tbody>
                    </table>
                </div>
            </div>

            <div class="card">
                <h2>PLR × T_cw_in 热力图 (COP)</h2>
                <p style="font-size:12px;color:#666;margin-bottom:8px;">热力图由采集数据 COP 插值生成，与列表 COP 同源，仅展示形式不同。</p>
                <div id="fixedParamsBox" style="font-size:13px;color:#555;margin-bottom:10px;padding:8px 12px;background:#f8f9fa;border-radius:6px;">固定特征: <span id="fixedParamsText">-</span></div>
                <div id="heatmapChart" class="chart-wrapper"></div>
            </div>

            <div class="card">
                <h2>等高线图</h2>
                <p style="font-size:12px;color:#666;margin-bottom:8px;">与热力图同源，基于采集数据 COP 的插值等高线。</p>
                <div id="contourChart" class="chart-wrapper"></div>
            </div>

            <div class="card">
                <h2>高效区间 (COP ≥ 最高 95%)</h2>
                <p style="font-size:13px;color:#666;margin-bottom:8px;">基于当前采集数据最新工况下的环境参数（干球/湿球）推荐高效区间，而非历史最高效区间。</p>
                <div id="currentOpPoint" style="font-size:13px;color:#1565c0;margin-bottom:8px;"></div>
                <div id="highEffZones"></div>
            </div>
        </div>
    </div>

    <script>
        let currentSource = 'converted';
        let selectedRecordId = null;
        let selectedFiles = [];
        let topologyChillers = [];
        let validDataAll = [];
        let validDataCurrentPage = 1;
        var API_BASE = (function(){ var p = window.location.pathname; var idx = p.indexOf('/chiller-cop-inference'); if (idx >= 0) return p.substring(0, idx) + '/chiller-cop-inference'; return '/api/v1/chiller-cop-inference'; })();

        function renderValidDataPage() {
            var pageSize = parseInt(document.getElementById('validDataPageSize').value, 10) || 50;
            var total = validDataAll.length;
            var totalPages = Math.max(1, Math.ceil(total / pageSize));
            var page = Math.min(validDataCurrentPage, totalPages);
            validDataCurrentPage = page;
            var start = (page - 1) * pageSize;
            var end = Math.min(start + pageSize, total);
            var pageData = validDataAll.slice(start, end);
            var tbody = document.querySelector('#validDataTable tbody');
            var infoEl = document.getElementById('validDataPageInfo');
            if (tbody) {
                tbody.innerHTML = pageData.length > 0 ? pageData.map(function(r) {
                    var copVal = r.COP_actual != null ? (r.COP_actual > 100 ? r.COP_actual.toFixed(2) + ' <span style="color:red;" title="COP异常偏高">!</span>' : r.COP_actual.toFixed(3)) : '-';
                    var pwr = r.Power != null ? (typeof r.Power === 'number' ? r.Power.toFixed(2) : r.Power) : '-';
                    var appr = r.Approach != null ? (typeof r.Approach === 'number' ? r.Approach.toFixed(2) : r.Approach) : '-';
                    var flowVal = r.Flow != null ? (typeof r.Flow === 'number' ? r.Flow.toFixed(2) : r.Flow) : '-';
                    var tchi = r.T_chw_in != null ? (typeof r.T_chw_in === 'number' ? r.T_chw_in.toFixed(2) : r.T_chw_in) : '-';
                    var tcho = r.T_chw_out != null ? (typeof r.T_chw_out === 'number' ? r.T_chw_out.toFixed(2) : r.T_chw_out) : '-';
                    return '<tr><td>' + (r.timestamp || '-') + '</td><td>' + (r.T_db != null ? r.T_db : '-') + '</td><td>' + (r.T_wb != null ? r.T_wb : '-') + '</td><td>' + (r.PLR != null ? r.PLR : '-') + '</td><td>' + (r.T_cw_in != null ? r.T_cw_in : '-') + '</td><td>' + tchi + '</td><td>' + tcho + '</td><td>' + flowVal + '</td><td>' + appr + '</td><td>' + pwr + '</td><td>' + copVal + '</td></tr>';
                }).join('') : '<tr><td colspan="11" style="text-align:center;color:#888;">无有效数据</td></tr>';
            }
            if (infoEl) infoEl.textContent = total > 0 ? '第 ' + (start + 1) + '-' + end + ' 条，共 ' + total + ' 条 | 第 ' + page + '/' + totalPages + ' 页' : '';
            var pb = document.getElementById('validDataPrev'), nb = document.getElementById('validDataNext');
            if (pb) pb.disabled = page <= 1;
            if (nb) nb.disabled = page >= totalPages || total === 0;
        }

        async function loadTopologyChillers() {
            try {
                const [chResp, scResp] = await Promise.all([
                    fetch(API_BASE + '/topology-chillers'),
                    fetch(API_BASE + '/topology-scenarios')
                ]);
                const chJson = await chResp.json();
                topologyChillers = (chJson.data && chJson.data.chillers) || [];
                const sel = document.getElementById('deviceSelect');
                sel.innerHTML = '<option value="">系统聚合（不指定单台）</option>';
                topologyChillers.forEach(c => {
                    sel.innerHTML += '<option value="' + c.id + '">' + (c.name || c.id) + '</option>';
                });
                renderChillerRatedInputs();
                const scJson = await scResp.json();
                const scenarios = (scJson.data && scJson.data.scenarios) || [];
                const scSel = document.getElementById('scenarioSelect');
                if (scSel) {
                    scSel.innerHTML = '<option value="">使用默认</option>';
                    scenarios.forEach(s => {
                        scSel.innerHTML += '<option value="' + s.id + '">' + (s.name || ('场景' + s.id)) + '</option>';
                    });
                }
            } catch (e) {
                console.warn('加载拓扑配置失败', e);
            }
        }

        function renderChillerRatedInputs() {
            const wrap = document.getElementById('chillerRatedSection');
            wrap.innerHTML = '<p style="font-size:13px;color:#666;">冻水机组类型需设定额定制冷量(kW)，用于 COP=额定制冷量×负载率/功率</p>';
            topologyChillers.forEach((c, idx) => {
                const div = document.createElement('div');
                div.className = 'chiller-rated-item';
                const inpId = 'rated_' + idx;
                div.innerHTML = '<label>' + (c.name || c.id) + ' (kW)：</label>' +
                    '<input type="number" id="' + inpId + '" placeholder="额定制冷量" min="0" step="100" value="' + (c.ratedCoolingCap || '') + '" style="width:120px;">' +
                    '<button type="button" class="btn btn-save-rated" style="padding:4px 12px;font-size:12px;">保存到拓扑</button>';
                wrap.appendChild(div);
                const btn = div.querySelector('.btn-save-rated');
                if (btn) btn.addEventListener('click', function() { saveRatedCap(c.id, inpId); });
            });
        }

        async function saveRatedCap(deviceId, inpId) {
            const inp = document.getElementById(inpId || ('rated_' + deviceId));
            const val = parseFloat(inp && inp.value);
            if (isNaN(val) || val <= 0) {
                alert('请输入有效的额定制冷量');
                return;
            }
            try {
                const resp = await fetch(API_BASE + '/save-chiller-rated-cap?device_id=' + encodeURIComponent(deviceId) + '&rated_cooling_cap=' + val, { method: 'POST' });
                const json = await resp.json();
                if (json.code === 0) alert('已保存');
                else alert(json.message || '保存失败');
            } catch (e) {
                alert('保存失败: ' + (e.message || e));
            }
        }

        function getRequestBody() {
            const deviceId = document.getElementById('deviceSelect').value || null;
            const scenarioEl = document.getElementById('scenarioSelect');
            let scenarioId = null;
            if (scenarioEl && scenarioEl.value) { const v = parseInt(scenarioEl.value, 10); if (!isNaN(v)) scenarioId = v; }
            const caps = {};
            topologyChillers.forEach((c, idx) => {
                const inp = document.getElementById('rated_' + idx);
                const val = inp && parseFloat(inp.value);
                if (!isNaN(val) && val > 0) caps[c.id] = val;
            });
            const infEl = document.getElementById('inferenceMethod');
            const inferenceMethod = (infEl && infEl.value) || 'interpolation';
            return { device_id: deviceId, scenario_id: scenarioId, chiller_rated_caps: caps, inference_method: inferenceMethod };
        }

        function selectSource(s) {
            currentSource = s;
            document.querySelectorAll('.source-card').forEach(c => c.classList.remove('active'));
            document.querySelector('.source-card[data-source="' + s + '"]').classList.add('active');
            document.getElementById('convertedSection').style.display = s === 'converted' ? 'block' : 'none';
            document.getElementById('uploadSection').style.display = s === 'upload' ? 'block' : 'none';
            document.getElementById('realtimeSection').style.display = s === 'realtime' ? 'block' : 'none';
            if (s === 'converted') loadConvertedRecords();
            if (s === 'realtime') checkRealtime();
        }

        document.addEventListener('DOMContentLoaded', function() {
            loadTopologyChillers();
            var prevBtn = document.getElementById('validDataPrev');
            var nextBtn = document.getElementById('validDataNext');
            var sizeSel = document.getElementById('validDataPageSize');
            if (prevBtn) prevBtn.addEventListener('click', function() { if (validDataCurrentPage > 1) { validDataCurrentPage--; renderValidDataPage(); } });
            if (nextBtn) nextBtn.addEventListener('click', function() { var ps = parseInt(sizeSel.value, 10) || 50; if (validDataCurrentPage < Math.ceil(validDataAll.length / ps)) { validDataCurrentPage++; renderValidDataPage(); } });
            if (sizeSel) sizeSel.addEventListener('change', function() { validDataCurrentPage = 1; renderValidDataPage(); });
        });

        async function loadConvertedRecords() {
            const resp = await fetch(API_BASE + '/converted-records');
            const json = await resp.json();
            const list = document.getElementById('convertedRecordsList');
            list.innerHTML = '';
            (json.data || []).forEach(r => {
                const el = document.createElement('div');
                el.className = 'converted-item' + (selectedRecordId === r.record_id ? ' selected' : '');
                el.innerHTML = '<div><strong>' + (r.name || r.record_id) + '</strong><br><span style="font-size:11px;color:#888;">' + r.total_rows + ' 条</span></div>';
                el.onclick = () => {
                    selectedRecordId = r.record_id;
                    document.querySelectorAll('.converted-item').forEach(c => c.classList.remove('selected'));
                    el.classList.add('selected');
                    document.getElementById('selectedConvertedInfo').style.display = 'block';
                    document.getElementById('selectedConvertedName').textContent = r.name || r.record_id;
                    document.getElementById('selectedConvertedRows').textContent = r.total_rows;
                };
                list.appendChild(el);
            });
        }

        async function checkRealtime() {
            try {
                const resp = await fetch('/api/v1/realtime-collection/status');
                const json = await resp.json();
                const c = json.data?.record_count ?? json.data?.total_records ?? 0;
                document.getElementById('realtimeStatus').textContent = '采集记录: ' + c + ' 条';
            } catch (e) {
                document.getElementById('realtimeStatus').textContent = '无法获取状态';
            }
        }

        document.getElementById('fileInput').addEventListener('change', function() {
            selectedFiles = Array.from(this.files || []);
            document.getElementById('fileList').textContent = selectedFiles.map(f => f.name).join(', ');
        });

        async function runInference() {
            document.getElementById('loading').classList.add('show');
            document.getElementById('inputCard').style.opacity = '0.6';
            document.getElementById('runBtn').disabled = true;
            const body = getRequestBody();
            try {
                let resp;
                if (currentSource === 'converted') {
                    if (!selectedRecordId) { alert('请选择一条转换记录'); return; }
                    resp = await fetch(API_BASE + '/run-from-converted/' + selectedRecordId, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(body)
                    });
                } else if (currentSource === 'upload') {
                    if (!selectedFiles.length) { alert('请选择文件'); return; }
                    const fd = new FormData();
                    selectedFiles.forEach(f => fd.append('files', f));
                    fd.append('device_id', body.device_id || '');
                    fd.append('scenario_id', (body.scenario_id != null ? String(body.scenario_id) : ''));
                    fd.append('chiller_rated_caps_json', JSON.stringify(body.chiller_rated_caps || {}));
                    fd.append('inference_method', body.inference_method || 'interpolation');
                    resp = await fetch(API_BASE + '/run-from-upload', { method: 'POST', body: fd });
                } else {
                    resp = await fetch(API_BASE + '/run-from-realtime', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(body)
                    });
                }
                const json = await resp.json();
                if (json.code !== 0) throw new Error(json.message || '推理失败');
                renderResult(json.data);
            } catch (e) {
                alert('推理失败: ' + (e.message || e));
            } finally {
                document.getElementById('loading').classList.remove('show');
                document.getElementById('inputCard').style.opacity = '1';
                document.getElementById('runBtn').disabled = false;
            }
        }

        function renderResult(data) {
            var methodNames = { interpolation: '当前数据插值', xgboost: 'XGBoost', lightgbm: 'LightGBM', neural_net: '神经网络(MLP)' };
            var m = data.model_info?.inference_method || data.eval_metrics?.inference_method || data.model_info?.model_type || 'interpolation';
            document.getElementById('statInferenceMethod').textContent = methodNames[m] || m;
            document.getElementById('statSamples').textContent = data.sample_count || 0;
            document.getElementById('statR2').textContent = (data.eval_metrics?.r2 ?? data.model_info?.r2 ?? 0).toFixed(3);
            document.getElementById('statMAE').textContent = (data.eval_metrics?.mae ?? data.model_info?.mae ?? 0).toFixed(3);
            var cs = data.cop_stats || {};
            document.getElementById('statCopMax').textContent = cs.cop_max != null ? Number(cs.cop_max).toFixed(3) : '-';
            document.getElementById('statCopMin').textContent = cs.cop_min != null ? Number(cs.cop_min).toFixed(3) : '-';
            document.getElementById('statCopAvg').textContent = cs.cop_avg != null ? Number(cs.cop_avg).toFixed(3) : '-';
            document.getElementById('statCopVol').textContent = cs.cop_volatility != null ? Number(cs.cop_volatility).toFixed(2) + '%' : '-';
            var op = data.current_operating_point || {};
            var opEl = document.getElementById('currentOpPoint');
            if (opEl && op.T_db != null) {
                var fmt = function(v) { return v != null ? (typeof v === 'number' ? v.toFixed(2) : v) : '-'; };
                var parts = ['最新工况: 干球 ' + fmt(op.T_db) + '°C', '湿球 ' + fmt(op.T_wb) + '°C', '负载率 ' + fmt(op.PLR), '冷却水进水 ' + fmt(op.T_cw_in) + '°C'];
                if (op.Flow != null) parts.push('流量 ' + fmt(op.Flow));
                if (op.T_chw_in != null) parts.push('冷冻水进水 ' + fmt(op.T_chw_in) + '°C');
                if (op.T_chw_out != null) parts.push('冷冻水出水 ' + fmt(op.T_chw_out) + '°C');
                parts.push('COP ' + fmt(op.COP_actual));
                opEl.innerHTML = parts.join(', ');
            } else {
                opEl.innerHTML = '';
            }

            validDataAll = data.valid_data || data.validData || [];
            var countEl = document.getElementById('validDataCount');
            if (countEl) countEl.textContent = validDataAll.length > 0 ? '(' + validDataAll.length + ' 条)' : '';
            validDataCurrentPage = 1;
            renderValidDataPage();

            const hm = data.heatmap_data || {};
            const heatmap = hm.heatmap || [];
            const plrAxis = hm.plr_axis || [];
            const tAxis = hm.t_cw_axis || [];
            var fixedParts = [];
            if (hm.t_db != null) fixedParts.push('干球 ' + hm.t_db.toFixed(1) + '°C');
            if (hm.t_wb != null) fixedParts.push('湿球 ' + hm.t_wb.toFixed(1) + '°C');
            if (hm.flow != null) fixedParts.push('流量 ' + hm.flow.toFixed(2));
            if (hm.t_chw_in != null) fixedParts.push('冷冻水进水 ' + hm.t_chw_in.toFixed(2) + '°C');
            if (hm.t_chw_out != null) fixedParts.push('冷冻水出水 ' + hm.t_chw_out.toFixed(2) + '°C');
            var fixedTextEl = document.getElementById('fixedParamsText');
            if (fixedTextEl) fixedTextEl.textContent = fixedParts.length ? fixedParts.join(' | ') : '-';
            const minC = hm.min_cop || 0;
            const maxC = hm.max_cop || 1;

            document.getElementById('resultSection').classList.add('show');

            const heatmapData = [];
            for (let iy = 0; iy < heatmap.length; iy++) {
                for (let ix = 0; ix < (heatmap[iy] || []).length; ix++) {
                    const v = heatmap[iy][ix];
                    if (v != null) heatmapData.push([ix, iy, v]);
                }
            }

            setTimeout(function() {
                const heatmapChart = echarts.init(document.getElementById('heatmapChart'));
                heatmapChart.setOption({
                    title: { text: '负载率 × 冷却水进水温度 → COP 热力图', left: 'center', textStyle: { fontSize: 14 } },
                    tooltip: { position: 'top', formatter: function(p) { return '负载率: ' + (plrAxis[p.data[0]] != null ? plrAxis[p.data[0]].toFixed(3) : '') + '<br/>冷却水进水温度: ' + (tAxis[p.data[1]] != null ? tAxis[p.data[1]].toFixed(1) : '') + '°C<br/>能效比COP: ' + (typeof p.data[2] === 'number' ? p.data[2].toFixed(3) : p.data[2]); } },
                    grid: { left: 60, right: 120, top: 50, bottom: 60, containLabel: true },
                    xAxis: { type: 'category', name: '负载率', nameLocation: 'middle', nameGap: 35, data: plrAxis.map(function(v) { return v.toFixed(2); }) },
                    yAxis: { type: 'category', name: '冷却水进水温度(°C)', nameLocation: 'middle', nameGap: 50, data: tAxis.map(function(v) { return v.toFixed(1); }) },
                    visualMap: { min: minC, max: maxC, text: ['高', '低'], textStyle: { fontSize: 12 }, orient: 'vertical', right: 15, top: 'center', inRange: { color: ['#e3f2fd','#1976d2','#0d47a1'] } },
                    series: [{ type: 'heatmap', data: heatmapData }]
                });
                heatmapChart.resize();

                const contourChart = echarts.init(document.getElementById('contourChart'));
                contourChart.setOption({
                    title: { text: 'COP 等高线', left: 'center', textStyle: { fontSize: 14 } },
                    tooltip: { formatter: function(p) { return '负载率: ' + p.value[0].toFixed(3) + '<br/>冷却水进水温度: ' + p.value[1].toFixed(1) + '°C<br/>能效比COP: ' + p.value[2].toFixed(3); } },
                    grid: { left: 60, right: 120, top: 50, bottom: 60, containLabel: true },
                    xAxis: { type: 'value', name: '负载率', nameLocation: 'middle', nameGap: 35 },
                    yAxis: { type: 'value', name: '冷却水进水温度(°C)', nameLocation: 'middle', nameGap: 50 },
                    visualMap: { min: minC, max: maxC, text: ['高', '低'], textStyle: { fontSize: 12 }, orient: 'vertical', right: 15, top: 'center', inRange: { color: ['#e3f2fd','#1976d2','#0d47a1'] } },
                    series: [{
                        type: 'scatter',
                        symbolSize: 8,
                        data: heatmapData.map(function(d) { return [plrAxis[d[0]], tAxis[d[1]], d[2]]; }),
                        itemStyle: { opacity: 0.7 }
                    }]
                });
                contourChart.resize();

                window.addEventListener('resize', function() { heatmapChart.resize(); contourChart.resize(); });
            }, 100);

            const zones = data.high_efficiency_zones || [];
            document.getElementById('highEffZones').innerHTML = zones.length ? zones.map(z =>
                '<div class="zone-item"><div class="desc">' + (z.description || '') + '</div>' +
                '<div class="params">PLR: [' + z.plr_min + ', ' + z.plr_max + '] | T_cw_in: [' + z.t_cw_in_min + ', ' + z.t_cw_in_max + ']°C | 阈值COP: ' + z.threshold_cop + '</div></div>'
            ).join('') : '<p style="color:#888;">暂无高效区间数据</p>';

            document.getElementById('resultSection').scrollIntoView({ behavior: 'smooth' });
        }
    </script>
</body>
</html>"""
