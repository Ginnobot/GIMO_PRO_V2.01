"""
能效诊断模块 - FastAPI路由
"""

from typing import List, Dict, Any
from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse
import json

from app.modules.efficiency_diagnosis.schemas import (
    DiagnosisReport, AnalysisMode, AIComparisonResult, 
    PreSalesAnalysis, OperationAnalysis
)
from app.modules.efficiency_diagnosis.service import efficiency_diagnosis_service
from app.modules.data_converter.service import data_converter_service
from app.modules.cop_analysis.service import cop_analysis_service
from app.modules.realtime_collection.service import realtime_collection_service
from app.common.schemas import BaseResponse

router = APIRouter(prefix="/efficiency-diagnosis", tags=["能效诊断"])


@router.get("/", response_class=HTMLResponse)
async def diagnosis_page():
    """能效诊断Web界面"""
    return get_diagnosis_html()


@router.post("/diagnose", response_model=BaseResponse[Dict[str, Any]])
async def diagnose_from_upload(
    files: List[UploadFile] = File(..., description="JSON数据文件"),
):
    """
    上传数据文件进行能效诊断分析
    
    - 识别能耗问题
    - 分析不合理情况及持续时间
    - 推荐优化策略
    - 评估COP提升空间
    """
    if not files:
        raise HTTPException(status_code=400, detail="请上传数据文件")
    
    all_data = []
    
    for f in files:
        content = await f.read()
        try:
            text = content.decode('utf-8')
        except UnicodeDecodeError:
            text = content.decode('gbk', errors='ignore')
        
        convert_result = await data_converter_service.convert_json_file(
            f.filename, text
        )
        all_data.extend(convert_result.rows)
    
    if not all_data:
        raise HTTPException(status_code=400, detail="无法解析数据文件")
    
    # 先计算COP
    cop_result = await cop_analysis_service.analyze_data(all_data)
    cop_results = cop_result.get("cop_results", [])
    
    # 执行诊断
    report = await efficiency_diagnosis_service.diagnose(all_data, cop_results)
    
    return BaseResponse.success(report.model_dump(), "诊断完成")


@router.post("/diagnose-from-cop/{cop_task_id}")
async def diagnose_from_cop_task(cop_task_id: str):
    """从COP分析任务获取数据进行诊断"""
    task = await cop_analysis_service.get_task(cop_task_id)
    if not task:
        raise HTTPException(status_code=404, detail="COP分析任务不存在")
    
    cop_results = [r.model_dump() for r in task.cop_results]
    
    report = await efficiency_diagnosis_service.diagnose(task.raw_data, cop_results)
    
    return BaseResponse.success(report.model_dump(), "诊断完成")


@router.post("/diagnose-from-realtime")
async def diagnose_from_realtime(analysis_mode: str = "diagnosis"):
    """
    从实时采集数据进行诊断分析
    
    analysis_mode: diagnosis | ai_comparison | pre_sales | operation
    """
    records = realtime_collection_service.get_all_records()
    
    if not records:
        raise HTTPException(status_code=400, detail="暂无实时采集数据，请先连接MQTT并等待数据")
    
    # 计算COP
    cop_result = await cop_analysis_service.analyze_data(records)
    cop_results = cop_result.get("cop_results", [])
    
    if analysis_mode == "ai_comparison":
        result = await efficiency_diagnosis_service.analyze_ai_comparison(records, cop_results)
        return BaseResponse.success(result.model_dump(), "AI对比分析完成")
    
    elif analysis_mode == "pre_sales":
        result = await efficiency_diagnosis_service.analyze_pre_sales(records, cop_results)
        return BaseResponse.success(result.model_dump(), "售前预测分析完成")
    
    elif analysis_mode == "operation":
        result = await efficiency_diagnosis_service.analyze_operation(records, cop_results)
        return BaseResponse.success(result.model_dump(), "运维分析完成")
    
    else:
        report = await efficiency_diagnosis_service.diagnose(records, cop_results)
        return BaseResponse.success(report.model_dump(), "诊断完成")


@router.get("/realtime-status")
async def get_realtime_status():
    """获取采集数据状态"""
    return BaseResponse.success({
        "is_connected": realtime_collection_service.is_connected,
        "record_count": realtime_collection_service.get_record_count(),
        "statistics": realtime_collection_service.statistics,
    })


@router.post("/diagnose-from-converted/{record_id}")
async def diagnose_from_converted(
    record_id: str,
    analysis_mode: str = "pre_sales",
    enable_condition_match: bool = True,
    require_same_topology: bool = True,
    require_same_chiller_status: bool = True,
    similarity_threshold: int = 70,
):
    """
    从转换数据记录进行诊断分析
    
    - record_id: 转换记录ID
    - analysis_mode: diagnosis | ai_comparison | pre_sales | operation
    """
    from app.modules.data_converter.service import data_converter_service
    
    record = data_converter_service.get_record_by_id(record_id)
    if not record:
        raise HTTPException(status_code=404, detail="记录不存在")
    
    records = record.get("rows", [])
    if not records:
        raise HTTPException(status_code=400, detail="记录中没有数据")
    
    # 计算COP
    cop_result = await cop_analysis_service.analyze_data(records)
    cop_results = cop_result.get("cop_results", [])
    
    if analysis_mode == "ai_comparison":
        filter_options = {
            "enable_condition_match": enable_condition_match,
            "require_same_topology": require_same_topology,
            "require_same_chiller_status": require_same_chiller_status,
            "similarity_threshold": similarity_threshold,
        }
        result = await efficiency_diagnosis_service.analyze_ai_comparison(
            records, cop_results, filter_options
        )
        return BaseResponse.success(result.model_dump(), "AI对比分析完成")
    
    elif analysis_mode == "pre_sales":
        result = await efficiency_diagnosis_service.analyze_pre_sales(records, cop_results)
        return BaseResponse.success(result.model_dump(), "售前预测分析完成")
    
    elif analysis_mode == "operation":
        result = await efficiency_diagnosis_service.analyze_operation(records, cop_results)
        return BaseResponse.success(result.model_dump(), "运维分析完成")
    
    else:
        result = await efficiency_diagnosis_service.diagnose(records, cop_results)
        return BaseResponse.success(result.model_dump(), "诊断完成")


@router.get("/collection-data")
async def get_collection_data(
    start_date: str = None, 
    end_date: str = None, 
    limit: int = 1000
):
    """
    获取采集数据列表，支持日期筛选
    
    - start_date: 开始日期（YYYY-MM-DD格式）
    - end_date: 结束日期（YYYY-MM-DD格式）
    - limit: 最大返回记录数
    """
    from datetime import datetime
    
    all_records = realtime_collection_service.get_all_records()
    total_count = len(all_records)
    
    if not all_records:
        return BaseResponse.success({
            "total_count": 0,
            "filtered_count": 0,
            "date_range": "--",
            "records": [],
            "columns": []
        })
    
    # 解析日期范围
    start_dt = None
    end_dt = None
    
    if start_date:
        try:
            start_dt = datetime.strptime(start_date, "%Y-%m-%d")
        except ValueError:
            pass
    
    if end_date:
        try:
            end_dt = datetime.strptime(end_date, "%Y-%m-%d")
            end_dt = end_dt.replace(hour=23, minute=59, second=59)
        except ValueError:
            pass
    
    # 筛选记录
    filtered_records = []
    for idx, record in enumerate(all_records):
        record_with_index = {**record, "_row_index": idx + 1}
        
        # 如果有日期筛选
        if start_dt or end_dt:
            ts = record.get("timestamp") or record.get("_timestamp")
            if ts:
                try:
                    if isinstance(ts, str):
                        record_dt = datetime.fromisoformat(ts.replace("Z", "+00:00").replace("+00:00", ""))
                    else:
                        record_dt = ts
                    
                    if start_dt and record_dt < start_dt:
                        continue
                    if end_dt and record_dt > end_dt:
                        continue
                except (ValueError, TypeError):
                    continue
        
        filtered_records.append(record_with_index)
    
    # 计算时间范围
    date_range_str = "--"
    if filtered_records:
        timestamps = []
        for r in filtered_records:
            ts = r.get("timestamp") or r.get("_timestamp")
            if ts:
                timestamps.append(str(ts)[:10])
        if timestamps:
            date_range_str = f"{min(timestamps)} ~ {max(timestamps)}"
    
    # 获取列名
    columns = list(all_records[0].keys()) if all_records else []
    
    return BaseResponse.success({
        "total_count": total_count,
        "filtered_count": len(filtered_records),
        "date_range": date_range_str,
        "records": filtered_records[:limit],
        "columns": columns
    })


@router.post("/diagnose-from-collection")
async def diagnose_from_collection(
    analysis_mode: str = "diagnosis",
    start_date: str = None,
    end_date: str = None,
    enable_condition_match: bool = True,
    require_same_topology: bool = True,
    require_same_chiller_status: bool = True,
    similarity_threshold: int = 70
):
    """
    从采集数据进行诊断分析（支持日期筛选）
    
    - analysis_mode: diagnosis | ai_comparison | pre_sales | operation
    - start_date: 开始日期（YYYY-MM-DD格式）
    - end_date: 结束日期（YYYY-MM-DD格式）
    - enable_condition_match: 是否启用同工况匹配
    - require_same_topology: 是否要求拓扑方案一致
    - require_same_chiller_status: 是否要求主机启停状态一致
    - similarity_threshold: 相似度阈值（50-95）
    """
    from datetime import datetime
    
    all_records = realtime_collection_service.get_all_records()
    
    if not all_records:
        raise HTTPException(status_code=400, detail="暂无采集数据，请先通过MQTT采集数据")
    
    # 日期筛选
    records = all_records
    if start_date or end_date:
        start_dt = None
        end_dt = None
        
        if start_date:
            try:
                start_dt = datetime.strptime(start_date, "%Y-%m-%d")
            except ValueError:
                pass
        
        if end_date:
            try:
                end_dt = datetime.strptime(end_date, "%Y-%m-%d")
                end_dt = end_dt.replace(hour=23, minute=59, second=59)
            except ValueError:
                pass
        
        filtered_records = []
        for record in all_records:
            ts = record.get("timestamp") or record.get("_timestamp")
            if ts:
                try:
                    if isinstance(ts, str):
                        record_dt = datetime.fromisoformat(ts.replace("Z", "+00:00").replace("+00:00", ""))
                    else:
                        record_dt = ts
                    
                    if start_dt and record_dt < start_dt:
                        continue
                    if end_dt and record_dt > end_dt:
                        continue
                except (ValueError, TypeError):
                    continue
            filtered_records.append(record)
        
        records = filtered_records
        
        if not records:
            raise HTTPException(status_code=400, detail="所选日期范围内暂无数据")
    
    # 计算COP
    cop_result = await cop_analysis_service.analyze_data(records)
    cop_results = cop_result.get("cop_results", [])
    
    if analysis_mode == "ai_comparison":
        # 构建筛选选项
        filter_options = {
            "enable_condition_match": enable_condition_match,
            "require_same_topology": require_same_topology,
            "require_same_chiller_status": require_same_chiller_status,
            "similarity_threshold": similarity_threshold,
        }
        result = await efficiency_diagnosis_service.analyze_ai_comparison(
            records, cop_results, filter_options=filter_options
        )
        return BaseResponse.success(result.model_dump(), "AI对比分析完成")
    
    elif analysis_mode == "pre_sales":
        result = await efficiency_diagnosis_service.analyze_pre_sales(records, cop_results)
        return BaseResponse.success(result.model_dump(), "售前预测分析完成")
    
    elif analysis_mode == "operation":
        result = await efficiency_diagnosis_service.analyze_operation(records, cop_results)
        return BaseResponse.success(result.model_dump(), "运维分析完成")
    
    else:
        report = await efficiency_diagnosis_service.diagnose(records, cop_results)
        return BaseResponse.success(report.model_dump(), "诊断完成")


@router.get("/reports/{report_id}", response_model=BaseResponse[DiagnosisReport])
async def get_report(report_id: str):
    """获取诊断报告"""
    report = await efficiency_diagnosis_service.get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="报告不存在")
    return BaseResponse.success(report)


@router.get("/reports")
async def list_reports():
    """列出所有诊断报告"""
    reports = await efficiency_diagnosis_service.list_reports()
    return BaseResponse.success(reports)


@router.post("/ai-comparison", response_model=BaseResponse[Dict[str, Any]])
async def analyze_ai_comparison(
    files: List[UploadFile] = File(..., description="JSON数据文件"),
    enable_condition_match: bool = True,
    require_same_topology: bool = True,
    require_same_chiller_status: bool = True,
    similarity_threshold: int = 70
):
    """
    AI控制效果对比分析
    
    根据控制模式(Sys_CtrlMode)对比:
    - 0: 未启用AI控制
    - 1: 已启用AI控制
    
    分析对比两种模式下的COP、能耗、稳定性等指标
    
    筛选参数:
    - enable_condition_match: 是否启用同工况匹配
    - require_same_topology: 是否要求拓扑方案一致
    - require_same_chiller_status: 是否要求主机启停状态一致
    - similarity_threshold: 相似度阈值（50-95）
    """
    if not files:
        raise HTTPException(status_code=400, detail="请上传数据文件")
    
    all_data = []
    
    for f in files:
        content = await f.read()
        try:
            text = content.decode('utf-8')
        except UnicodeDecodeError:
            text = content.decode('gbk', errors='ignore')
        
        convert_result = await data_converter_service.convert_json_file(
            f.filename, text
        )
        all_data.extend(convert_result.rows)
    
    if not all_data:
        raise HTTPException(status_code=400, detail="无法解析数据文件")
    
    # 计算COP
    cop_result = await cop_analysis_service.analyze_data(all_data)
    cop_results = cop_result.get("cop_results", [])
    
    # 构建筛选选项
    filter_options = {
        "enable_condition_match": enable_condition_match,
        "require_same_topology": require_same_topology,
        "require_same_chiller_status": require_same_chiller_status,
        "similarity_threshold": similarity_threshold,
    }
    
    # 执行AI对比分析
    comparison = await efficiency_diagnosis_service.analyze_ai_comparison(
        all_data, cop_results, filter_options=filter_options
    )
    
    return BaseResponse.success(comparison.model_dump(), "AI控制对比分析完成")


@router.post("/pre-sales", response_model=BaseResponse[Dict[str, Any]])
async def analyze_pre_sales(
    files: List[UploadFile] = File(..., description="JSON数据文件"),
    electricity_price: float = 0.8,
):
    """
    售前预测分析
    
    基于历史数据预测AI优化后的效果:
    - 预测COP提升
    - 预测年节能量和节省费用
    - 分析优化潜力
    """
    if not files:
        raise HTTPException(status_code=400, detail="请上传数据文件")
    
    all_data = []
    
    for f in files:
        content = await f.read()
        try:
            text = content.decode('utf-8')
        except UnicodeDecodeError:
            text = content.decode('gbk', errors='ignore')
        
        convert_result = await data_converter_service.convert_json_file(
            f.filename, text
        )
        all_data.extend(convert_result.rows)
    
    if not all_data:
        raise HTTPException(status_code=400, detail="无法解析数据文件")
    
    # 计算COP
    cop_result = await cop_analysis_service.analyze_data(all_data)
    cop_results = cop_result.get("cop_results", [])
    
    # 执行售前分析
    analysis = await efficiency_diagnosis_service.analyze_pre_sales(
        all_data, cop_results, electricity_price
    )
    
    return BaseResponse.success(analysis.model_dump(), "售前预测分析完成")


@router.post("/operation", response_model=BaseResponse[Dict[str, Any]])
async def analyze_operation(
    files: List[UploadFile] = File(..., description="JSON数据文件"),
):
    """
    过程运维分析
    
    实时运行状态分析:
    - 设备运行状态统计
    - COP趋势分析
    - 异常检测
    - 运维建议
    """
    if not files:
        raise HTTPException(status_code=400, detail="请上传数据文件")
    
    all_data = []
    
    for f in files:
        content = await f.read()
        try:
            text = content.decode('utf-8')
        except UnicodeDecodeError:
            text = content.decode('gbk', errors='ignore')
        
        convert_result = await data_converter_service.convert_json_file(
            f.filename, text
        )
        all_data.extend(convert_result.rows)
    
    if not all_data:
        raise HTTPException(status_code=400, detail="无法解析数据文件")
    
    # 计算COP
    cop_result = await cop_analysis_service.analyze_data(all_data)
    cop_results = cop_result.get("cop_results", [])
    
    # 执行运维分析
    analysis = await efficiency_diagnosis_service.analyze_operation(all_data, cop_results)
    
    return BaseResponse.success(analysis.model_dump(), "过程运维分析完成")


def get_diagnosis_html() -> str:
    """返回能效诊断Web界面"""
    return '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>能效诊断分析</title>
    <script src="https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js"></script>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            background: linear-gradient(135deg, #0f4c75 0%, #3282b8 100%);
            min-height: 100vh;
            padding: 20px;
        }
        .container { max-width: 1400px; margin: 0 auto; }
        .header { text-align: center; color: white; margin-bottom: 30px; }
        .header h1 { font-size: 2.2rem; margin-bottom: 10px; }
        .header p { opacity: 0.9; }
        .card {
            background: white;
            border-radius: 12px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.2);
            padding: 25px;
            margin-bottom: 20px;
        }
        .card h2 { color: #0f4c75; margin-bottom: 20px; font-size: 1.3rem; border-bottom: 2px solid #eee; padding-bottom: 10px; }
        .upload-zone {
            border: 3px dashed #ccc;
            border-radius: 10px;
            padding: 50px 20px;
            text-align: center;
            cursor: pointer;
            transition: all 0.3s;
            background: #f9f9f9;
        }
        .upload-zone:hover { border-color: #0f4c75; background: #f0f7ff; }
        .file-input { display: none; }
        .btn {
            padding: 12px 28px;
            border: none;
            border-radius: 6px;
            font-size: 15px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s;
            margin: 5px;
        }
        .btn-primary { background: linear-gradient(135deg, #0f4c75, #3282b8); color: white; }
        .btn-primary:hover { transform: translateY(-2px); box-shadow: 0 5px 20px rgba(15,76,117,0.4); }
        .btn-primary:disabled { opacity: 0.5; cursor: not-allowed; transform: none; }
        .file-list { margin-top: 15px; }
        .file-item {
            display: flex; justify-content: space-between; align-items: center;
            padding: 10px 15px; background: #f5f5f5; border-radius: 6px; margin-bottom: 8px;
        }
        .file-item .remove { color: #dc3545; cursor: pointer; }
        .loading { display: none; text-align: center; padding: 40px; }
        .loading.show { display: block; }
        .spinner {
            width: 50px; height: 50px;
            border: 4px solid #f3f3f3; border-top: 4px solid #0f4c75;
            border-radius: 50%; animation: spin 1s linear infinite; margin: 0 auto 20px;
        }
        @keyframes spin { to { transform: rotate(360deg); } }
        .result-section { display: none; }
        .result-section.show { display: block; }
        
        /* 分析模式选择 */
        .mode-selector {
            display: grid; grid-template-columns: repeat(3, 1fr); gap: 15px; margin-bottom: 20px;
        }
        .mode-card {
            padding: 20px; border: 2px solid #e0e0e0; border-radius: 10px;
            cursor: pointer; transition: all 0.3s; background: #fafafa;
        }
        .mode-card:hover { border-color: #0f4c75; background: #f0f7ff; }
        .mode-card.active { border-color: #0f4c75; background: #e8f4fd; box-shadow: 0 4px 12px rgba(15,76,117,0.2); }
        .mode-card h3 { font-size: 16px; color: #0f4c75; margin-bottom: 8px; }
        .mode-card p { font-size: 13px; color: #666; line-height: 1.4; }
        .mode-card .mode-icon { font-size: 28px; margin-bottom: 10px; }
        
        /* 评分区域 */
        .score-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 15px; margin-bottom: 25px; }
        .score-card {
            text-align: center; padding: 25px 15px; border-radius: 12px;
            background: linear-gradient(135deg, #0f4c75, #3282b8); color: white;
        }
        .score-card.overall { grid-column: span 1; background: linear-gradient(135deg, #28a745, #20c997); }
        .score-card .score { font-size: 2.5rem; font-weight: bold; }
        .score-card .label { font-size: 13px; opacity: 0.9; margin-top: 5px; }
        
        /* 问题列表 */
        .problem-list { max-height: 500px; overflow-y: auto; }
        .problem-item {
            padding: 15px; margin-bottom: 10px; border-radius: 8px;
            border-left: 4px solid #ccc; background: #f8f9fa;
        }
        .problem-item.critical { border-left-color: #dc3545; background: #fff5f5; }
        .problem-item.warning { border-left-color: #ffc107; background: #fffbf0; }
        .problem-item.info { border-left-color: #17a2b8; background: #f0f9ff; }
        .problem-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
        .problem-title { font-weight: 600; font-size: 15px; }
        .problem-badge {
            padding: 3px 10px; border-radius: 12px; font-size: 11px; font-weight: 600;
        }
        .badge-critical { background: #dc3545; color: white; }
        .badge-warning { background: #ffc107; color: #333; }
        .badge-info { background: #17a2b8; color: white; }
        .problem-desc { color: #666; font-size: 13px; line-height: 1.5; }
        .problem-meta { margin-top: 10px; display: flex; flex-wrap: wrap; gap: 15px; font-size: 12px; color: #888; }
        .problem-meta span { display: flex; align-items: center; gap: 4px; }
        
        /* 策略列表 */
        .strategy-item {
            padding: 20px; margin-bottom: 15px; border-radius: 10px;
            border: 1px solid #e0e0e0; background: white;
        }
        .strategy-header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 12px; }
        .strategy-title { font-weight: 600; font-size: 16px; color: #0f4c75; }
        .strategy-priority {
            padding: 4px 12px; border-radius: 12px; font-size: 11px;
            background: #e8f4fd; color: #0f4c75;
        }
        .strategy-desc { color: #555; font-size: 14px; margin-bottom: 15px; }
        .strategy-steps { background: #f8f9fa; padding: 15px; border-radius: 6px; }
        .strategy-steps h4 { font-size: 13px; color: #666; margin-bottom: 10px; }
        .strategy-steps ol { margin-left: 20px; font-size: 13px; color: #555; }
        .strategy-steps li { margin-bottom: 5px; }
        .strategy-metrics { display: flex; gap: 20px; margin-top: 15px; }
        .strategy-metric {
            padding: 10px 15px; background: #e8f5e9; border-radius: 6px;
            font-size: 13px; color: #2e7d32;
        }
        
        /* COP提升空间 */
        .cop-improvement { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
        .cop-current, .cop-potential {
            padding: 20px; border-radius: 10px; text-align: center;
        }
        .cop-current { background: #f8f9fa; }
        .cop-potential { background: linear-gradient(135deg, #e8f5e9, #c8e6c9); }
        .cop-value { font-size: 2.5rem; font-weight: bold; }
        .cop-current .cop-value { color: #666; }
        .cop-potential .cop-value { color: #2e7d32; }
        .cop-label { font-size: 14px; color: #888; margin-top: 5px; }
        .cop-arrow { display: flex; align-items: center; justify-content: center; font-size: 24px; color: #28a745; }
        .improvement-details { margin-top: 20px; }
        .improvement-details h4 { font-size: 14px; color: #666; margin-bottom: 10px; }
        .improvement-details ul { list-style: none; }
        .improvement-details li { padding: 8px 0; border-bottom: 1px solid #eee; font-size: 13px; color: #555; }
        .improvement-details li:before { content: "✓"; color: #28a745; margin-right: 8px; }
        
        .tabs { display: flex; gap: 5px; margin-bottom: 15px; border-bottom: 2px solid #eee; }
        .tab {
            padding: 10px 20px; cursor: pointer; border: none; background: none;
            font-size: 14px; font-weight: 500; color: #666;
            border-bottom: 3px solid transparent; margin-bottom: -2px;
        }
        .tab.active { color: #0f4c75; border-bottom-color: #0f4c75; }
        .tab-content { display: none; }
        .tab-content.active { display: block; }
        
        .actions { margin-top: 20px; display: flex; gap: 10px; flex-wrap: wrap; }
        .btn-secondary { background: #6c757d; color: white; }
        
        /* AI对比结果样式 */
        .comparison-grid { display: grid; grid-template-columns: 1fr auto 1fr; gap: 20px; align-items: stretch; }
        .comparison-card {
            padding: 25px; border-radius: 12px; text-align: center;
        }
        .comparison-card.without-ai { background: linear-gradient(135deg, #f8f9fa, #e9ecef); }
        .comparison-card.with-ai { background: linear-gradient(135deg, #e8f5e9, #c8e6c9); }
        .comparison-card h3 { font-size: 18px; margin-bottom: 15px; }
        .comparison-card.without-ai h3 { color: #666; }
        .comparison-card.with-ai h3 { color: #2e7d32; }
        .comparison-stats { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 15px; }
        .comparison-stat { padding: 12px; background: rgba(255,255,255,0.7); border-radius: 8px; }
        .comparison-stat .value { font-size: 1.5rem; font-weight: bold; }
        .comparison-stat .label { font-size: 12px; color: #888; }
        .comparison-vs { display: flex; flex-direction: column; justify-content: center; align-items: center; }
        .vs-icon { font-size: 32px; color: #0f4c75; font-weight: bold; }
        .improvement-badge {
            margin-top: 10px; padding: 8px 15px; border-radius: 20px;
            font-size: 14px; font-weight: 600;
        }
        .improvement-badge.positive { background: #28a745; color: white; }
        .improvement-badge.negative { background: #dc3545; color: white; }
        .improvement-badge.neutral { background: #6c757d; color: white; }
        
        .conclusion-box {
            margin-top: 20px; padding: 20px; background: #f8f9fa;
            border-radius: 10px; border-left: 4px solid #0f4c75;
        }
        .conclusion-box h4 { font-size: 14px; color: #0f4c75; margin-bottom: 10px; }
        .conclusion-box p { font-size: 14px; color: #555; line-height: 1.6; }
        
        .recommendation-list { margin-top: 15px; }
        .recommendation-list li {
            padding: 8px 0; font-size: 13px; color: #555;
            border-bottom: 1px solid #eee;
        }
        
        /* 售前分析样式 */
        .presales-highlight {
            display: grid; grid-template-columns: repeat(4, 1fr); gap: 15px; margin-bottom: 20px;
        }
        .presales-card {
            padding: 20px; border-radius: 12px; text-align: center;
            background: linear-gradient(135deg, #fff, #f8f9fa);
            border: 1px solid #e0e0e0;
        }
        .presales-card .value { font-size: 2rem; font-weight: bold; color: #0f4c75; }
        .presales-card .label { font-size: 13px; color: #888; margin-top: 5px; }
        .presales-card.highlight { background: linear-gradient(135deg, #e8f5e9, #c8e6c9); border-color: #28a745; }
        .presales-card.highlight .value { color: #2e7d32; }
        
        /* 运维分析样式 */
        .operation-grid { display: grid; grid-template-columns: 2fr 1fr; gap: 20px; }
        .equipment-status { padding: 15px; background: #f8f9fa; border-radius: 8px; margin-bottom: 15px; }
        .equipment-status h4 { font-size: 14px; color: #666; margin-bottom: 10px; }
        .status-item {
            display: flex; justify-content: space-between; align-items: center;
            padding: 8px 0; border-bottom: 1px solid #eee;
        }
        .status-item:last-child { border-bottom: none; }
        .status-bar { width: 100px; height: 8px; background: #e0e0e0; border-radius: 4px; overflow: hidden; }
        .status-bar-fill { height: 100%; background: linear-gradient(90deg, #28a745, #20c997); }
        .anomaly-item {
            padding: 10px 15px; margin-bottom: 8px; border-radius: 6px;
            background: #fff5f5; border-left: 3px solid #dc3545;
        }
        .anomaly-item .type { font-weight: 600; font-size: 13px; color: #dc3545; }
        .anomaly-item .desc { font-size: 12px; color: #666; margin-top: 4px; }
        .trend-indicator { display: inline-flex; align-items: center; gap: 5px; }
        .trend-indicator.up { color: #28a745; }
        .trend-indicator.down { color: #dc3545; }
        .trend-indicator.stable { color: #6c757d; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>能效诊断分析</h1>
            <p>智能识别能耗问题，推荐优化策略，评估COP提升空间</p>
        </div>
        
        <div class="card" id="uploadCard">
            <h2>选择分析模式</h2>
            <div class="mode-selector" style="grid-template-columns: repeat(4, 1fr);">
                <div class="mode-card active" data-mode="pre_sales" onclick="selectMode('pre_sales')">
                    <div class="mode-icon">📊</div>
                    <h3>售前预测分析</h3>
                    <p>预测AI优化后效果，评估年节能量和投资回报</p>
                </div>
                <div class="mode-card" data-mode="operation" onclick="selectMode('operation')">
                    <div class="mode-icon">🔧</div>
                    <h3>过程运维分析</h3>
                    <p>实时运行状态、设备状态统计、异常检测和运维建议</p>
                </div>
                <div class="mode-card" data-mode="ai_comparison" onclick="selectMode('ai_comparison')">
                    <div class="mode-icon">🤖</div>
                    <h3>AI控制对比</h3>
                    <p>对比开启(1)/未开启(0)AI控制效果，分析COP和能耗差异</p>
                </div>
                <div class="mode-card" data-mode="diagnosis" onclick="selectMode('diagnosis')">
                    <div class="mode-icon">🔍</div>
                    <h3>综合诊断分析</h3>
                    <p>全面识别能耗问题，推荐优化策略，评估COP提升空间</p>
                </div>
            </div>
            
            <h2>选择数据源</h2>
            <div class="data-source-selector" style="display:flex;gap:15px;margin-bottom:20px;">
                <div class="source-card active" data-source="file" onclick="selectDataSource('file')" style="flex:1;padding:20px;border:2px solid #0f4c75;border-radius:10px;cursor:pointer;background:#e8f4fd;">
                    <div style="font-size:24px;margin-bottom:10px;">📁</div>
                    <h4 style="color:#0f4c75;margin-bottom:5px;">文件上传</h4>
                    <p style="font-size:12px;color:#666;">上传JSON数据文件进行分析</p>
                </div>
                <div class="source-card" data-source="collection" onclick="selectDataSource('collection')" style="flex:1;padding:20px;border:2px solid #ddd;border-radius:10px;cursor:pointer;background:#fafafa;">
                    <div style="font-size:24px;margin-bottom:10px;">🗄️</div>
                    <h4 style="color:#666;margin-bottom:5px;">采集数据</h4>
                    <p style="font-size:12px;color:#888;">MQTT采集的实时数据</p>
                    <div id="collectionStatus" style="font-size:11px;margin-top:8px;color:#888;">
                        状态: 检查中...
                    </div>
                </div>
                <div class="source-card" data-source="converted" onclick="selectDataSource('converted')" style="flex:1;padding:20px;border:2px solid #ddd;border-radius:10px;cursor:pointer;background:#fafafa;">
                    <div style="font-size:24px;margin-bottom:10px;">📊</div>
                    <h4 style="color:#666;margin-bottom:5px;">转换数据</h4>
                    <p style="font-size:12px;color:#888;">JSON转换工具保存的数据记录</p>
                    <div id="convertedStatus" style="font-size:11px;margin-top:8px;color:#888;">
                        状态: 检查中...
                    </div>
                </div>
            </div>
            
            <!-- 文件上传区 -->
            <div id="fileUploadSection">
                <div class="upload-zone" id="dropZone">
                    <svg width="48" height="48" fill="#0f4c75" viewBox="0 0 24 24"><path d="M19.35 10.04C18.67 6.59 15.64 4 12 4 9.11 4 6.6 5.64 5.35 8.04 2.34 8.36 0 10.91 0 14c0 3.31 2.69 6 6 6h13c2.76 0 5-2.24 5-5 0-2.64-2.05-4.78-4.65-4.96zM14 13v4h-4v-4H7l5-5 5 5h-3z"/></svg>
                    <h3 style="margin-top:15px;">拖拽JSON文件到此处</h3>
                    <p style="color:#666;margin-top:5px;">支持nsdata.json格式的能源数据（包含Sys_CtrlMode字段用于AI对比）</p>
                    <input type="file" class="file-input" id="fileInput" multiple accept=".json">
                </div>
                <div class="file-list" id="fileList"></div>
            </div>
            
            <!-- 转换数据区 -->
            <div id="convertedSection" style="display:none;">
                <div style="padding:25px;background:#f8f9fa;border-radius:10px;">
                    <div style="margin-bottom:15px;display:flex;justify-content:space-between;align-items:center;">
                        <h4 style="color:#333;margin:0;">选择转换数据记录</h4>
                        <button onclick="loadConvertedRecords()" style="padding:6px 12px;background:#667eea;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:12px;">刷新列表</button>
                    </div>
                    <div id="convertedRecordsList" style="max-height:300px;overflow-y:auto;"></div>
                    <div id="selectedConvertedInfo" style="margin-top:15px;display:none;padding:15px;background:#e8f4fd;border-radius:8px;">
                        <strong style="color:#0f4c75;">已选择:</strong> <span id="selectedConvertedName"></span>
                        <span style="margin-left:15px;color:#666;">共 <span id="selectedConvertedRows">0</span> 条数据</span>
                    </div>
                </div>
            </div>
            
            <!-- 采集数据区 -->
            <div id="collectionSection" style="display:none;">
                <div style="padding:25px;background:#f8f9fa;border-radius:10px;">
                    <!-- 日期筛选器 -->
                    <div style="display:flex;align-items:center;gap:15px;margin-bottom:20px;flex-wrap:wrap;">
                        <div style="display:flex;align-items:center;gap:8px;">
                            <label style="font-size:13px;color:#666;">时间范围:</label>
                            <select id="dateRangeType" onchange="onDateRangeTypeChange()" style="padding:6px 12px;border:1px solid #ddd;border-radius:4px;font-size:13px;">
                                <option value="all">全部数据</option>
                                <option value="today">今日</option>
                                <option value="week">最近7天</option>
                                <option value="month">最近30天</option>
                                <option value="custom">自定义</option>
                            </select>
                        </div>
                        <div id="customDateRange" style="display:none;align-items:center;gap:8px;">
                            <input type="date" id="startDate" style="padding:6px 10px;border:1px solid #ddd;border-radius:4px;font-size:13px;">
                            <span style="color:#888;">至</span>
                            <input type="date" id="endDate" style="padding:6px 10px;border:1px solid #ddd;border-radius:4px;font-size:13px;">
                        </div>
                        <button onclick="loadCollectionData()" style="padding:6px 15px;background:#0f4c75;color:white;border:none;border-radius:4px;cursor:pointer;font-size:13px;">
                            查询数据
                        </button>
                    </div>
                    
                    <!-- 数据统计 -->
                    <div id="collectionStats" style="display:flex;gap:20px;margin-bottom:20px;">
                        <div style="flex:1;padding:15px;background:white;border-radius:8px;text-align:center;box-shadow:0 1px 3px rgba(0,0,0,0.1);">
                            <div style="font-size:1.8rem;font-weight:bold;color:#0f4c75;" id="colTotalRecords">0</div>
                            <div style="font-size:12px;color:#888;">总记录数</div>
                        </div>
                        <div style="flex:1;padding:15px;background:white;border-radius:8px;text-align:center;box-shadow:0 1px 3px rgba(0,0,0,0.1);">
                            <div style="font-size:1.8rem;font-weight:bold;color:#28a745;" id="colFilteredRecords">0</div>
                            <div style="font-size:12px;color:#888;">筛选结果</div>
                        </div>
                        <div style="flex:1;padding:15px;background:white;border-radius:8px;text-align:center;box-shadow:0 1px 3px rgba(0,0,0,0.1);">
                            <div style="font-size:1rem;font-weight:bold;color:#666;" id="colDateRange">--</div>
                            <div style="font-size:12px;color:#888;">数据时间范围</div>
                        </div>
                    </div>
                    
                    <!-- 数据预览表格 -->
                    <div id="collectionPreview" style="max-height:300px;overflow:auto;background:white;border-radius:8px;border:1px solid #eee;">
                        <table style="width:100%;font-size:12px;border-collapse:collapse;">
                            <thead id="colTableHead" style="position:sticky;top:0;background:#f8f9fa;">
                                <tr><th style="padding:10px;text-align:left;border-bottom:1px solid #eee;">加载中...</th></tr>
                            </thead>
                            <tbody id="colTableBody">
                            </tbody>
                        </table>
                    </div>
                    
                    <div style="margin-top:15px;display:flex;justify-content:space-between;align-items:center;">
                        <a href="/api/v1/realtime-collection/" target="_blank" style="color:#0f4c75;font-size:13px;">
                            前往数据采集管理页面 →
                        </a>
                        <div style="font-size:12px;color:#888;">
                            提示: MQTT采集的数据会自动持久化存储
                        </div>
                    </div>
                </div>
            </div>
            
            <div class="actions" style="margin-top:20px;">
                <button class="btn btn-primary" id="diagnoseBtn" disabled>开始分析</button>
            </div>
        </div>
        
        <div class="loading" id="loading">
            <div class="spinner"></div>
            <p>正在分析能效数据，识别问题并生成优化建议...</p>
        </div>
        
        <div class="result-section" id="resultSection">
            <!-- 评分概览 -->
            <div class="card">
                <h2>诊断评分</h2>
                <div class="score-grid">
                    <div class="score-card overall">
                        <div class="score" id="overallScore">--</div>
                        <div class="label">综合评分</div>
                    </div>
                    <div class="score-card">
                        <div class="score" id="copScore">--</div>
                        <div class="label">COP评分</div>
                    </div>
                    <div class="score-card">
                        <div class="score" id="stabilityScore">--</div>
                        <div class="label">稳定性评分</div>
                    </div>
                    <div class="score-card">
                        <div class="score" id="efficiencyScore">--</div>
                        <div class="label">效率评分</div>
                    </div>
                </div>
            </div>
            
            <!-- 详细分析 -->
            <div class="card">
                <h2>诊断详情</h2>
                <div class="tabs">
                    <button class="tab active" data-tab="problems">问题列表</button>
                    <button class="tab" data-tab="strategies">优化策略</button>
                    <button class="tab" data-tab="improvement">COP提升空间</button>
                </div>
                
                <div id="tab-problems" class="tab-content active">
                    <div class="problem-list" id="problemList"></div>
                </div>
                
                <div id="tab-strategies" class="tab-content">
                    <div id="strategyList"></div>
                </div>
                
                <div id="tab-improvement" class="tab-content">
                    <div id="copImprovement"></div>
                </div>
            </div>
            
            <div class="card">
                <div class="actions">
                    <button class="btn btn-secondary" id="resetBtn">重新分析</button>
                </div>
            </div>
        </div>
        
        <!-- AI对比结果 -->
        <div class="result-section" id="aiComparisonSection">
            <div class="card">
                <h2>AI控制效果对比分析</h2>
                
                <!-- 筛选条件面板（在结果页面内） -->
                <div id="aiResultFilters" style="margin-bottom:20px;padding:15px;background:#f0f7ff;border-radius:8px;border:1px solid #b3d4fc;">
                    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
                        <h4 style="color:#0f4c75;margin:0;">🎯 数据筛选条件</h4>
                        <button onclick="rerunAIComparison()" style="padding:6px 15px;background:#0f4c75;color:white;border:none;border-radius:4px;cursor:pointer;font-size:13px;">
                            重新分析
                        </button>
                    </div>
                    <div style="display:flex;flex-wrap:wrap;gap:15px;align-items:center;">
                        <label style="display:flex;align-items:center;gap:6px;font-size:13px;cursor:pointer;">
                            <input type="checkbox" id="resultEnableConditionMatch" checked style="width:16px;height:16px;">
                            <span>启用同工况匹配</span>
                        </label>
                        <label id="resultTopoLabel" style="display:flex;align-items:center;gap:6px;font-size:13px;cursor:pointer;">
                            <input type="checkbox" id="resultRequireSameTopology" checked style="width:16px;height:16px;">
                            <span>拓扑方案一致</span>
                        </label>
                        <label id="resultChillerLabel" style="display:flex;align-items:center;gap:6px;font-size:13px;cursor:pointer;">
                            <input type="checkbox" id="resultRequireSameChillerStatus" checked style="width:16px;height:16px;">
                            <span>主机状态一致</span>
                        </label>
                        <div id="resultThresholdDiv" style="display:flex;align-items:center;gap:6px;font-size:13px;">
                            <span>相似度:</span>
                            <input type="range" id="resultSimilarityThreshold" min="50" max="95" value="70" style="width:80px;">
                            <span id="resultThresholdValue">70%</span>
                        </div>
                    </div>
                    <p style="font-size:11px;color:#888;margin:8px 0 0 0;">取消"启用同工况匹配"将对比全量数据（不考虑工况差异）</p>
                </div>
                
                <div id="aiComparisonContent"></div>
            </div>
            <div class="card">
                <div class="actions">
                    <button class="btn btn-secondary" onclick="resetUpload()">返回首页</button>
                </div>
            </div>
        </div>
        
        <!-- 售前分析结果 -->
        <div class="result-section" id="preSalesSection">
            <div class="card">
                <h2>售前预测分析</h2>
                <div id="preSalesContent"></div>
            </div>
            <div class="card">
                <div class="actions">
                    <button class="btn btn-secondary" onclick="resetUpload()">重新分析</button>
                </div>
            </div>
        </div>
        
        <!-- 运维分析结果 -->
        <div class="result-section" id="operationSection">
            <div class="card">
                <h2>过程运维分析</h2>
                <div id="operationContent"></div>
            </div>
            <div class="card">
                <div class="actions">
                    <button class="btn btn-secondary" onclick="resetUpload()">重新分析</button>
                </div>
            </div>
        </div>
    </div>

    <script>
        const dropZone = document.getElementById('dropZone');
        const fileInput = document.getElementById('fileInput');
        const fileList = document.getElementById('fileList');
        const diagnoseBtn = document.getElementById('diagnoseBtn');
        const loading = document.getElementById('loading');
        const uploadCard = document.getElementById('uploadCard');
        const resultSection = document.getElementById('resultSection');
        
        let selectedFiles = [];
        let diagnosisResult = null;
        let currentMode = 'pre_sales';  // pre_sales, operation, ai_comparison, diagnosis
        let currentDataSource = 'file';  // file, collection
        let collectionRecordCount = 0;
        let collectionData = [];  // 筛选后的采集数据
        
        function selectMode(mode) {
            currentMode = mode;
            document.querySelectorAll('.mode-card').forEach(c => c.classList.remove('active'));
            document.querySelector(`.mode-card[data-mode="${mode}"]`).classList.add('active');
            updateButtonText();
        }
        
        // 结果页面筛选条件交互
        document.getElementById('resultEnableConditionMatch').addEventListener('change', function() {
            const enabled = this.checked;
            const opacity = enabled ? '1' : '0.5';
            const pointerEvents = enabled ? 'auto' : 'none';
            
            document.getElementById('resultTopoLabel').style.opacity = opacity;
            document.getElementById('resultTopoLabel').style.pointerEvents = pointerEvents;
            document.getElementById('resultChillerLabel').style.opacity = opacity;
            document.getElementById('resultChillerLabel').style.pointerEvents = pointerEvents;
            document.getElementById('resultThresholdDiv').style.opacity = opacity;
            document.getElementById('resultThresholdDiv').style.pointerEvents = pointerEvents;
        });
        
        document.getElementById('resultSimilarityThreshold').addEventListener('input', function() {
            document.getElementById('resultThresholdValue').textContent = this.value + '%';
        });
        
        // 存储当前分析的原始数据
        let lastAnalysisData = null;
        
        // 重新运行AI对比分析（使用新的筛选条件）
        async function rerunAIComparison() {
            const enableConditionMatch = document.getElementById('resultEnableConditionMatch').checked;
            const requireSameTopology = document.getElementById('resultRequireSameTopology').checked;
            const requireSameChillerStatus = document.getElementById('resultRequireSameChillerStatus').checked;
            const similarityThreshold = document.getElementById('resultSimilarityThreshold').value;
            
            // 显示加载状态
            document.getElementById('aiComparisonContent').innerHTML = '<div style="text-align:center;padding:40px;"><div class="spinner"></div><p>正在重新分析...</p></div>';
            
            try {
                let response;
                if (currentDataSource === 'file' && selectedFiles.length > 0) {
                    // 文件上传模式
                    const formData = new FormData();
                    selectedFiles.forEach(f => formData.append('files', f));
                    
                    const params = `?enable_condition_match=${enableConditionMatch}&require_same_topology=${requireSameTopology}&require_same_chiller_status=${requireSameChillerStatus}&similarity_threshold=${similarityThreshold}`;
                    
                    response = await fetch('/api/v1/efficiency-diagnosis/ai-comparison' + params, {
                        method: 'POST', body: formData
                    });
                } else if (currentDataSource === 'converted' && selectedConvertedRecordId) {
                    // 转换数据记录模式
                    const params = `analysis_mode=ai_comparison&enable_condition_match=${enableConditionMatch}&require_same_topology=${requireSameTopology}&require_same_chiller_status=${requireSameChillerStatus}&similarity_threshold=${similarityThreshold}`;
                    
                    response = await fetch(`/api/v1/efficiency-diagnosis/diagnose-from-converted/${selectedConvertedRecordId}?${params}`, {
                        method: 'POST'
                    });
                } else {
                    // 采集数据模式
                    const params = `analysis_mode=ai_comparison&enable_condition_match=${enableConditionMatch}&require_same_topology=${requireSameTopology}&require_same_chiller_status=${requireSameChillerStatus}&similarity_threshold=${similarityThreshold}`;
                    
                    response = await fetch('/api/v1/efficiency-diagnosis/diagnose-from-collection?' + params, {
                        method: 'POST'
                    });
                }
                
                const result = await response.json();
                if (result.code === 0) {
                    renderAIComparisonContent(result.data);
                } else {
                    document.getElementById('aiComparisonContent').innerHTML = '<div style="text-align:center;padding:40px;color:#dc3545;">分析失败: ' + result.message + '</div>';
                }
            } catch (error) {
                document.getElementById('aiComparisonContent').innerHTML = '<div style="text-align:center;padding:40px;color:#dc3545;">请求失败: ' + error.message + '</div>';
            }
        }
        
        let selectedConvertedRecordId = null;
        
        function selectDataSource(source) {
            currentDataSource = source;
            document.querySelectorAll('.source-card').forEach(c => {
                c.classList.remove('active');
                c.style.borderColor = '#ddd';
                c.style.background = '#fafafa';
                c.querySelector('h4').style.color = '#666';
            });
            const activeCard = document.querySelector(`.source-card[data-source="${source}"]`);
            activeCard.classList.add('active');
            activeCard.style.borderColor = '#0f4c75';
            activeCard.style.background = '#e8f4fd';
            activeCard.querySelector('h4').style.color = '#0f4c75';
            
            document.getElementById('fileUploadSection').style.display = 'none';
            document.getElementById('collectionSection').style.display = 'none';
            document.getElementById('convertedSection').style.display = 'none';
            
            if (source === 'file') {
                document.getElementById('fileUploadSection').style.display = 'block';
                updateButtonState();
            } else if (source === 'collection') {
                document.getElementById('collectionSection').style.display = 'block';
                loadCollectionData();
            } else if (source === 'converted') {
                document.getElementById('convertedSection').style.display = 'block';
                loadConvertedRecords();
            }
            updateButtonText();
        }
        
        // 加载转换数据记录
        async function loadConvertedRecords() {
            try {
                const response = await fetch('/api/v1/data-converter/records');
                const result = await response.json();
                
                if (result.code === 0) {
                    renderConvertedRecordsList(result.data.records);
                    document.getElementById('convertedStatus').innerHTML = 
                        `<span style="color:#4caf50;">${result.data.total} 组记录</span>`;
                }
            } catch (error) {
                console.error('加载转换记录失败:', error);
                document.getElementById('convertedStatus').innerHTML = '<span style="color:#dc3545;">加载失败</span>';
            }
        }
        
        // 渲染转换数据记录列表
        function renderConvertedRecordsList(records) {
            const container = document.getElementById('convertedRecordsList');
            
            if (!records || records.length === 0) {
                container.innerHTML = '<div style="text-align:center;padding:30px;color:#888;">暂无转换数据记录<br><small>请先在JSON转换工具中保存数据</small></div>';
                return;
            }
            
            container.innerHTML = records.map(r => `
                <div onclick="selectConvertedRecord('${r.record_id}', '${r.name}', ${r.total_rows})" 
                     style="padding:12px 15px;margin-bottom:8px;background:${selectedConvertedRecordId === r.record_id ? '#e8f4fd' : '#fff'};border:2px solid ${selectedConvertedRecordId === r.record_id ? '#0f4c75' : '#e0e0e0'};border-radius:8px;cursor:pointer;transition:all 0.2s;">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                        <div>
                            <div style="font-weight:600;color:#333;">${r.name}</div>
                            <div style="font-size:11px;color:#888;margin-top:3px;">${r.created_at ? r.created_at.replace('T', ' ').slice(0, 19) : ''}</div>
                        </div>
                        <div style="text-align:right;">
                            <div style="font-size:14px;font-weight:bold;color:#0f4c75;">${r.total_rows} 行</div>
                            <div style="font-size:11px;color:#888;">${r.total_columns} 列</div>
                        </div>
                    </div>
                </div>
            `).join('');
        }
        
        // 选择转换数据记录
        function selectConvertedRecord(recordId, name, rows) {
            selectedConvertedRecordId = recordId;
            document.getElementById('selectedConvertedInfo').style.display = 'block';
            document.getElementById('selectedConvertedName').textContent = name;
            document.getElementById('selectedConvertedRows').textContent = rows;
            
            // 刷新列表样式
            loadConvertedRecords();
            updateButtonState();
        }
        
        // 检查转换数据状态
        async function checkConvertedStatus() {
            try {
                const response = await fetch('/api/v1/data-converter/records');
                const result = await response.json();
                if (result.code === 0) {
                    document.getElementById('convertedStatus').innerHTML = 
                        `<span style="color:#4caf50;">${result.data.total} 组记录</span>`;
                }
            } catch (error) {
                document.getElementById('convertedStatus').innerHTML = '<span style="color:#888;">-</span>';
            }
        }
        checkConvertedStatus();
        
        function updateButtonText() {
            const modeNames = {
                'pre_sales': '开始售前预测',
                'operation': '开始运维分析',
                'ai_comparison': '开始AI对比',
                'diagnosis': '开始综合诊断'
            };
            diagnoseBtn.textContent = modeNames[currentMode] || '开始分析';
        }
        
        function updateButtonState() {
            if (currentDataSource === 'file') {
                diagnoseBtn.disabled = selectedFiles.length === 0;
            } else if (currentDataSource === 'collection') {
                diagnoseBtn.disabled = collectionRecordCount === 0;
            } else if (currentDataSource === 'converted') {
                diagnoseBtn.disabled = !selectedConvertedRecordId;
            }
        }
        
        // 日期范围类型改变
        function onDateRangeTypeChange() {
            const type = document.getElementById('dateRangeType').value;
            const customDiv = document.getElementById('customDateRange');
            customDiv.style.display = type === 'custom' ? 'flex' : 'none';
            
            // 设置默认日期
            if (type === 'custom') {
                const today = new Date();
                const startDate = new Date(today);
                startDate.setDate(today.getDate() - 7);
                document.getElementById('startDate').value = startDate.toISOString().split('T')[0];
                document.getElementById('endDate').value = today.toISOString().split('T')[0];
            }
        }
        
        // 加载采集数据
        async function loadCollectionData() {
            try {
                // 构建查询参数
                let url = '/api/v1/efficiency-diagnosis/collection-data?limit=1000';
                const rangeType = document.getElementById('dateRangeType').value;
                
                if (rangeType === 'today') {
                    const today = new Date().toISOString().split('T')[0];
                    url += `&start_date=${today}&end_date=${today}`;
                } else if (rangeType === 'week') {
                    const end = new Date();
                    const start = new Date();
                    start.setDate(end.getDate() - 7);
                    url += `&start_date=${start.toISOString().split('T')[0]}&end_date=${end.toISOString().split('T')[0]}`;
                } else if (rangeType === 'month') {
                    const end = new Date();
                    const start = new Date();
                    start.setDate(end.getDate() - 30);
                    url += `&start_date=${start.toISOString().split('T')[0]}&end_date=${end.toISOString().split('T')[0]}`;
                } else if (rangeType === 'custom') {
                    const startDate = document.getElementById('startDate').value;
                    const endDate = document.getElementById('endDate').value;
                    if (startDate && endDate) {
                        url += `&start_date=${startDate}&end_date=${endDate}`;
                    }
                }
                
                const response = await fetch(url);
                const result = await response.json();
                
                if (result.code === 0) {
                    const data = result.data;
                    collectionData = data.records || [];
                    collectionRecordCount = data.filtered_count || collectionData.length;
                    
                    // 更新统计信息
                    document.getElementById('colTotalRecords').textContent = data.total_count || 0;
                    document.getElementById('colFilteredRecords').textContent = collectionRecordCount;
                    document.getElementById('colDateRange').textContent = data.date_range || '--';
                    document.getElementById('collectionStatus').innerHTML = 
                        collectionRecordCount > 0 ? 
                        `<span style="color:#28a745;">✓ ${collectionRecordCount}条记录</span>` :
                        '<span style="color:#888;">暂无数据</span>';
                    
                    // 渲染预览表格
                    renderCollectionTable(collectionData.slice(0, 50), data.columns || []);
                    
                    updateButtonState();
                }
            } catch (error) {
                console.error('加载采集数据失败:', error);
                document.getElementById('collectionStatus').innerHTML = '<span style="color:#dc3545;">加载失败</span>';
            }
        }
        
        // 渲染采集数据预览表格
        function renderCollectionTable(records, columns) {
            const thead = document.getElementById('colTableHead');
            const tbody = document.getElementById('colTableBody');
            
            if (!records || records.length === 0) {
                thead.innerHTML = '<tr><th style="padding:10px;text-align:center;border-bottom:1px solid #eee;">暂无数据</th></tr>';
                tbody.innerHTML = '<tr><td style="padding:30px;text-align:center;color:#888;">请通过MQTT采集数据或调整筛选条件</td></tr>';
                return;
            }
            
            // 选择关键列显示
            const displayCols = ['_row_index', 'timestamp', 'Sys_CtrlMode', 'Env_DryBulbTemp', 'Env_RelHumidity'];
            const colNames = {'_row_index': '#', 'timestamp': '时间', 'Sys_CtrlMode': '控制模式', 'Env_DryBulbTemp': '室外温度', 'Env_RelHumidity': '湿度'};
            
            thead.innerHTML = '<tr>' + displayCols.map(c => 
                `<th style="padding:8px 10px;text-align:left;border-bottom:1px solid #eee;font-size:11px;white-space:nowrap;">${colNames[c] || c}</th>`
            ).join('') + '</tr>';
            
            tbody.innerHTML = records.map(r => 
                '<tr>' + displayCols.map(c => {
                    let val = r[c];
                    if (c === 'Sys_CtrlMode') val = val === 1 || val === true ? '启用AI' : '未启用';
                    else if (typeof val === 'number') val = val.toFixed(2);
                    else if (val === null || val === undefined) val = '--';
                    return `<td style="padding:6px 10px;border-bottom:1px solid #f0f0f0;font-size:11px;">${val}</td>`;
                }).join('') + '</tr>'
            ).join('');
        }
        
        // 检查采集数据状态
        async function checkCollectionStatus() {
            try {
                const response = await fetch('/api/v1/efficiency-diagnosis/realtime-status');
                const result = await response.json();
                
                if (result.code === 0) {
                    const data = result.data;
                    const totalCount = data.record_count || 0;
                    
                    document.getElementById('collectionStatus').innerHTML = 
                        totalCount > 0 ? 
                        `<span style="color:#28a745;">✓ ${totalCount}条记录</span>` :
                        '<span style="color:#888;">暂无数据</span>';
                }
            } catch (error) {
                console.error('检查采集状态失败:', error);
            }
        }

        dropZone.addEventListener('click', () => fileInput.click());
        dropZone.addEventListener('dragover', (e) => { e.preventDefault(); dropZone.classList.add('dragover'); });
        dropZone.addEventListener('dragleave', () => dropZone.classList.remove('dragover'));
        dropZone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropZone.classList.remove('dragover');
            handleFiles(e.dataTransfer.files);
        });
        fileInput.addEventListener('change', (e) => handleFiles(e.target.files));
        
        function handleFiles(files) {
            for (const file of files) {
                if (file.name.endsWith('.json')) {
                    selectedFiles.push(file);
                }
            }
            renderFileList();
        }
        
        function renderFileList() {
            fileList.innerHTML = selectedFiles.map((f, i) => `
                <div class="file-item">
                    <span>${f.name} (${(f.size/1024).toFixed(1)}KB)</span>
                    <span class="remove" onclick="removeFile(${i})">✕</span>
                </div>
            `).join('');
            updateButtonState();
        }
        
        function removeFile(i) { selectedFiles.splice(i, 1); renderFileList(); }
        
        // 初始化时检查采集数据状态
        checkCollectionStatus();
        setInterval(checkCollectionStatus, 10000);  // 每10秒检查一次
        
        diagnoseBtn.addEventListener('click', async () => {
            uploadCard.style.display = 'none';
            loading.classList.add('show');
            
            try {
                let response;
                
                if (currentDataSource === 'file') {
                    // 文件上传模式
                    if (selectedFiles.length === 0) {
                        alert('请先选择文件');
                        resetUpload();
                        return;
                    }
                    
                    const formData = new FormData();
                    selectedFiles.forEach(f => formData.append('files', f));
                    
                    let endpoints = {
                        'diagnosis': '/api/v1/efficiency-diagnosis/diagnose',
                        'ai_comparison': '/api/v1/efficiency-diagnosis/ai-comparison',
                        'pre_sales': '/api/v1/efficiency-diagnosis/pre-sales',
                        'operation': '/api/v1/efficiency-diagnosis/operation'
                    };
                    
                    // 文件上传模式下AI对比使用默认筛选参数（启用同工况匹配）
                    // 用户可在结果页面修改筛选条件后重新分析
                    let fileUploadParams = '';
                    if (currentMode === 'ai_comparison') {
                        fileUploadParams = '?enable_condition_match=true&require_same_topology=true&require_same_chiller_status=true&similarity_threshold=70';
                    }
                    
                    response = await fetch(endpoints[currentMode] + fileUploadParams, {
                        method: 'POST', body: formData
                    });
                } else if (currentDataSource === 'converted') {
                    // 转换数据记录模式
                    if (!selectedConvertedRecordId) {
                        alert('请先选择转换数据记录');
                        resetUpload();
                        return;
                    }
                    
                    let convertedParams = `analysis_mode=${currentMode}`;
                    if (currentMode === 'ai_comparison') {
                        convertedParams += '&enable_condition_match=true&require_same_topology=true&require_same_chiller_status=true&similarity_threshold=70';
                    }
                    
                    response = await fetch(
                        `/api/v1/efficiency-diagnosis/diagnose-from-converted/${selectedConvertedRecordId}?${convertedParams}`,
                        { method: 'POST' }
                    );
                } else {
                    // 采集数据模式（MQTT）
                    const rangeType = document.getElementById('dateRangeType').value;
                    let dateParams = '';
                    
                    if (rangeType === 'today') {
                        const today = new Date().toISOString().split('T')[0];
                        dateParams = `&start_date=${today}&end_date=${today}`;
                    } else if (rangeType === 'week') {
                        const end = new Date();
                        const start = new Date();
                        start.setDate(end.getDate() - 7);
                        dateParams = `&start_date=${start.toISOString().split('T')[0]}&end_date=${end.toISOString().split('T')[0]}`;
                    } else if (rangeType === 'month') {
                        const end = new Date();
                        const start = new Date();
                        start.setDate(end.getDate() - 30);
                        dateParams = `&start_date=${start.toISOString().split('T')[0]}&end_date=${end.toISOString().split('T')[0]}`;
                    } else if (rangeType === 'custom') {
                        const startDate = document.getElementById('startDate').value;
                        const endDate = document.getElementById('endDate').value;
                        if (startDate && endDate) {
                            dateParams = `&start_date=${startDate}&end_date=${endDate}`;
                        }
                    }
                    
                    // AI对比模式使用默认筛选参数（启用同工况匹配）
                    let aiFilterParams = '';
                    if (currentMode === 'ai_comparison') {
                        aiFilterParams = '&enable_condition_match=true&require_same_topology=true&require_same_chiller_status=true&similarity_threshold=70';
                    }
                    
                    response = await fetch(
                        `/api/v1/efficiency-diagnosis/diagnose-from-collection?analysis_mode=${currentMode}${dateParams}${aiFilterParams}`,
                        { method: 'POST' }
                    );
                }
                
                const result = await response.json();
                
                if (result.code === 0) {
                    diagnosisResult = result.data;
                    
                    if (currentMode === 'diagnosis') {
                        showResults(result.data);
                    } else if (currentMode === 'ai_comparison') {
                        showAIComparisonResults(result.data);
                    } else if (currentMode === 'pre_sales') {
                        showPreSalesResults(result.data);
                    } else if (currentMode === 'operation') {
                        showOperationResults(result.data);
                    }
                } else {
                    alert('分析失败: ' + result.message);
                    resetUpload();
                }
            } catch (error) {
                alert('请求失败: ' + error.message);
                resetUpload();
            }
        });
        
        function showResults(data) {
            loading.classList.remove('show');
            resultSection.classList.add('show');
            
            // 评分
            document.getElementById('overallScore').textContent = data.overall_score.toFixed(0);
            document.getElementById('copScore').textContent = data.cop_score.toFixed(0);
            document.getElementById('stabilityScore').textContent = data.stability_score.toFixed(0);
            document.getElementById('efficiencyScore').textContent = data.efficiency_score.toFixed(0);
            
            // 问题列表
            renderProblems(data.problems);
            
            // 优化策略
            renderStrategies(data.optimization_strategies);
            
            // COP提升空间
            renderCopImprovement(data.cop_improvement);
        }
        
        function renderProblems(problems) {
            if (!problems || problems.length === 0) {
                document.getElementById('problemList').innerHTML = '<p style="color:#666;text-align:center;padding:40px;">未发现明显问题，系统运行状态良好</p>';
                return;
            }
            
            const html = problems.map(p => {
                const severityClass = p.severity === 'critical' ? 'critical' : (p.severity === 'warning' ? 'warning' : 'info');
                const badgeClass = p.severity === 'critical' ? 'badge-critical' : (p.severity === 'warning' ? 'badge-warning' : 'badge-info');
                const severityText = p.severity === 'critical' ? '严重' : (p.severity === 'warning' ? '警告' : '提示');
                
                return `
                <div class="problem-item ${severityClass}">
                    <div class="problem-header">
                        <span class="problem-title">${p.title}</span>
                        <span class="problem-badge ${badgeClass}">${severityText}</span>
                    </div>
                    <div class="problem-desc">${p.description}</div>
                    <div class="problem-meta">
                        ${p.duration_minutes > 0 ? `<span>⏱ 持续 ${Math.round(p.duration_minutes)} 分钟</span>` : ''}
                        ${p.occurrence_count > 1 ? `<span>📊 发生 ${p.occurrence_count} 次</span>` : ''}
                        ${p.current_value ? `<span>📈 当前值: ${p.current_value.toFixed(2)}</span>` : ''}
                        ${p.expected_range ? `<span>📋 期望: ${p.expected_range}</span>` : ''}
                        ${p.cop_impact > 0 ? `<span>💡 COP影响: -${p.cop_impact.toFixed(2)}</span>` : ''}
                    </div>
                </div>
                `;
            }).join('');
            
            document.getElementById('problemList').innerHTML = html;
        }
        
        function renderStrategies(strategies) {
            if (!strategies || strategies.length === 0) {
                document.getElementById('strategyList').innerHTML = '<p style="color:#666;text-align:center;padding:40px;">暂无优化建议</p>';
                return;
            }
            
            const html = strategies.map(s => `
                <div class="strategy-item">
                    <div class="strategy-header">
                        <span class="strategy-title">${s.title}</span>
                        <span class="strategy-priority">优先级 ${s.priority} · ${s.difficulty === 'easy' ? '简单' : (s.difficulty === 'medium' ? '中等' : '较难')}</span>
                    </div>
                    <div class="strategy-desc">${s.description}</div>
                    <div class="strategy-steps">
                        <h4>实施步骤</h4>
                        <ol>
                            ${s.implementation_steps.map(step => `<li>${step}</li>`).join('')}
                        </ol>
                    </div>
                    <div class="strategy-metrics">
                        <div class="strategy-metric">预期COP提升: +${s.expected_cop_improvement.toFixed(2)}</div>
                        <div class="strategy-metric">预期节能: ${s.expected_energy_saving_percent}%</div>
                    </div>
                </div>
            `).join('');
            
            document.getElementById('strategyList').innerHTML = html;
        }
        
        function renderCopImprovement(improvement) {
            if (!improvement) {
                document.getElementById('copImprovement').innerHTML = '<p style="color:#666;text-align:center;padding:40px;">无COP数据</p>';
                return;
            }
            
            const html = `
                <div class="cop-improvement">
                    <div class="cop-current">
                        <div class="cop-value">${improvement.current_avg_cop.toFixed(2)}</div>
                        <div class="cop-label">当前平均COP</div>
                    </div>
                    <div class="cop-arrow">→</div>
                    <div class="cop-potential">
                        <div class="cop-value">${improvement.achievable_cop.toFixed(2)}</div>
                        <div class="cop-label">可达COP (提升${improvement.improvement_percent.toFixed(1)}%)</div>
                    </div>
                </div>
                <div style="display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-top:20px;">
                    <div class="improvement-details">
                        <h4>关键改进措施</h4>
                        <ul>
                            ${improvement.key_actions.map(a => `<li>${a}</li>`).join('')}
                        </ul>
                    </div>
                    <div class="improvement-details">
                        <h4>限制因素</h4>
                        <ul>
                            ${improvement.limiting_factors.length > 0 ? 
                                improvement.limiting_factors.map(f => `<li>${f}</li>`).join('') :
                                '<li>暂无明显限制因素</li>'
                            }
                        </ul>
                    </div>
                </div>
                <div style="margin-top:20px;padding:15px;background:#f8f9fa;border-radius:8px;">
                    <div style="display:flex;justify-content:space-around;text-align:center;">
                        <div>
                            <div style="font-size:1.5rem;font-weight:bold;color:#666;">${improvement.best_observed_cop.toFixed(2)}</div>
                            <div style="font-size:12px;color:#888;">历史最佳COP</div>
                        </div>
                        <div>
                            <div style="font-size:1.5rem;font-weight:bold;color:#2e7d32;">+${improvement.improvement_potential.toFixed(2)}</div>
                            <div style="font-size:12px;color:#888;">提升空间</div>
                        </div>
                        <div>
                            <div style="font-size:1.5rem;font-weight:bold;color:#0f4c75;">${improvement.theoretical_max_cop.toFixed(1)}</div>
                            <div style="font-size:12px;color:#888;">理论最大COP</div>
                        </div>
                    </div>
                </div>
            `;
            
            document.getElementById('copImprovement').innerHTML = html;
        }
        
        document.querySelectorAll('.tab').forEach(tab => {
            tab.addEventListener('click', () => {
                document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
                document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
                tab.classList.add('active');
                document.getElementById('tab-' + tab.dataset.tab).classList.add('active');
            });
        });
        
        document.getElementById('resetBtn').addEventListener('click', resetUpload);
        
        function resetUpload() {
            selectedFiles = [];
            diagnosisResult = null;
            fileList.innerHTML = '';
            fileInput.value = '';
            diagnoseBtn.disabled = true;
            loading.classList.remove('show');
            resultSection.classList.remove('show');
            document.getElementById('aiComparisonSection').classList.remove('show');
            document.getElementById('preSalesSection').classList.remove('show');
            document.getElementById('operationSection').classList.remove('show');
            uploadCard.style.display = 'block';
        }
        
        // AI对比分析结果展示
        function showAIComparisonResults(data) {
            loading.classList.remove('show');
            document.getElementById('aiComparisonSection').classList.add('show');
            renderAIComparisonContent(data);
        }
        
        // 渲染AI对比内容（可被重新分析调用）
        function renderAIComparisonContent(data) {
            const withoutAI = data.without_ai || {};
            const withAI = data.with_ai || {};
            const matched = data.condition_matched || {};
            
            // 优先使用同工况匹配对的结果（更准确）
            const hasMatchedData = matched.comparable_pairs > 0;
            const displayWithoutCOP = hasMatchedData ? matched.without_ai_avg_cop : withoutAI.avg_cop;
            const displayWithCOP = hasMatchedData ? matched.with_ai_avg_cop : withAI.avg_cop;
            const displayImprovement = hasMatchedData ? matched.avg_cop_improvement_percent : data.cop_improvement_percent;
            const displayPairs = hasMatchedData ? matched.comparable_pairs : (withoutAI.record_count || 0);
            
            const improvementClass = displayImprovement > 0 ? 'positive' : 
                                      (displayImprovement < 0 ? 'negative' : 'neutral');
            const improvementText = displayImprovement > 0 ? 
                                    `+${displayImprovement.toFixed(1)}%` :
                                    `${displayImprovement.toFixed(1)}%`;
            
            const html = `
                <div class="comparison-grid">
                    <div class="comparison-card without-ai">
                        <h3>🔧 未启用AI控制${hasMatchedData ? '（同工况）' : ''}</h3>
                        <div class="cop-value" style="font-size:2.5rem;font-weight:bold;color:#666;">
                            ${displayWithoutCOP ? displayWithoutCOP.toFixed(3) : '--'}
                        </div>
                        <div style="color:#888;font-size:14px;">平均COP${hasMatchedData ? '（基于'+displayPairs+'组匹配数据）' : ''}</div>
                        <div class="comparison-stats">
                            <div class="comparison-stat">
                                <div class="value">${displayPairs}</div>
                                <div class="label">${hasMatchedData ? '匹配数据对' : '数据记录数'}</div>
                            </div>
                            <div class="comparison-stat">
                                <div class="value">${hasMatchedData ? (matched.avg_similarity?.toFixed(0) || '--') + '%' : (withoutAI.duration_hours ? withoutAI.duration_hours.toFixed(1) : 0) + 'h'}</div>
                                <div class="label">${hasMatchedData ? '平均相似度' : '运行时长'}</div>
                            </div>
                            <div class="comparison-stat">
                                <div class="value">${withoutAI.total_energy_kwh ? withoutAI.total_energy_kwh.toFixed(0) : 0}</div>
                                <div class="label">总能耗(kWh)</div>
                            </div>
                            <div class="comparison-stat">
                                <div class="value">${withoutAI.cop_stability_score ? withoutAI.cop_stability_score.toFixed(0) : '--'}</div>
                                <div class="label">稳定性评分</div>
                            </div>
                        </div>
                    </div>
                    
                    <div class="comparison-vs">
                        <div class="vs-icon">VS</div>
                        <div class="improvement-badge ${improvementClass}">
                            COP ${improvementText}
                        </div>
                        ${hasMatchedData ? '<div style="font-size:11px;color:#666;margin-top:5px;">基于同工况对比</div>' : ''}
                        ${data.energy_saving_percent > 0 ? `
                        <div class="improvement-badge positive" style="margin-top:5px;">
                            节能 ${data.energy_saving_percent.toFixed(1)}%
                        </div>
                        ` : ''}
                    </div>
                    
                    <div class="comparison-card with-ai">
                        <h3>🤖 已启用AI控制${hasMatchedData ? '（同工况）' : ''}</h3>
                        <div class="cop-value" style="font-size:2.5rem;font-weight:bold;color:#2e7d32;">
                            ${displayWithCOP ? displayWithCOP.toFixed(3) : '--'}
                        </div>
                        <div style="color:#888;font-size:14px;">平均COP${hasMatchedData ? '（基于'+displayPairs+'组匹配数据）' : ''}</div>
                        <div class="comparison-stats">
                            <div class="comparison-stat">
                                <div class="value">${displayPairs}</div>
                                <div class="label">${hasMatchedData ? '匹配数据对' : '数据记录数'}</div>
                            </div>
                            <div class="comparison-stat">
                                <div class="value">${hasMatchedData ? (matched.avg_similarity?.toFixed(0) || '--') + '%' : (withAI.duration_hours ? withAI.duration_hours.toFixed(1) : 0) + 'h'}</div>
                                <div class="label">${hasMatchedData ? '平均相似度' : '运行时长'}</div>
                            </div>
                            <div class="comparison-stat">
                                <div class="value">${withAI.total_energy_kwh ? withAI.total_energy_kwh.toFixed(0) : 0}</div>
                                <div class="label">总能耗(kWh)</div>
                            </div>
                            <div class="comparison-stat">
                                <div class="value">${withAI.cop_stability_score ? withAI.cop_stability_score.toFixed(0) : '--'}</div>
                                <div class="label">稳定性评分</div>
                            </div>
                        </div>
                    </div>
                </div>
                
                <div class="conclusion-box">
                    <h4>📋 分析结论</h4>
                    <p>${data.conclusion || '数据不足，无法得出结论'}</p>
                </div>
                
                ${data.recommendations && data.recommendations.length > 0 ? `
                <div style="margin-top:20px;">
                    <h4 style="font-size:14px;color:#666;margin-bottom:10px;">💡 改进建议</h4>
                    <ul class="recommendation-list">
                        ${data.recommendations.map(r => `<li>${r}</li>`).join('')}
                    </ul>
                </div>
                ` : ''}
                
                <div style="margin-top:20px;display:grid;grid-template-columns:repeat(4,1fr);gap:15px;">
                    <div class="presales-card">
                        <div class="value">${data.cop_improvement >= 0 ? '+' : ''}${data.cop_improvement.toFixed(3)}</div>
                        <div class="label">COP提升值</div>
                    </div>
                    <div class="presales-card">
                        <div class="value">${data.energy_saving_kwh.toFixed(0)}</div>
                        <div class="label">节能量(kWh)</div>
                    </div>
                    <div class="presales-card">
                        <div class="value">${data.stability_improvement >= 0 ? '+' : ''}${data.stability_improvement.toFixed(1)}</div>
                        <div class="label">稳定性变化</div>
                    </div>
                    <div class="presales-card highlight">
                        <div class="value">${data.cop_improvement_percent >= 0 ? '+' : ''}${data.cop_improvement_percent.toFixed(1)}%</div>
                        <div class="label">总体提升</div>
                    </div>
                </div>
                
                ${renderConditionMatchedComparison(data.condition_matched)}
                
                ${renderParameterDifferenceAnalysis(data.parameter_difference)}
            `;
            
            document.getElementById('aiComparisonContent').innerHTML = html;
        }
        
        function renderParameterDifferenceAnalysis(diff) {
            if (!diff) return '';
            
            const renderParamTable = (params, title, icon) => {
                if (!params || params.length === 0) return '';
                
                const rows = params.filter(p => p.without_ai_avg !== 0 || p.with_ai_avg !== 0)
                    .map(p => {
                        const diffClass = Math.abs(p.difference_percent) > 10 ? 'color:#dc3545;font-weight:bold;' : 
                                         (Math.abs(p.difference_percent) > 5 ? 'color:#ff9800;' : 'color:#666;');
                        const arrow = p.difference > 0 ? '↑' : (p.difference < 0 ? '↓' : '-');
                        
                        // 标准差显示
                        const std1 = p.without_ai_std || 0;
                        const std2 = p.with_ai_std || 0;
                        
                        // 稳定性颜色
                        let stabilityClass = 'color:#888;';
                        if (p.stability_note) {
                            if (p.stability_note.includes('AI控制更稳定')) stabilityClass = 'color:#4caf50;';
                            else if (p.stability_note.includes('非AI控制更稳定') || p.stability_note.includes('AI控制波动较大')) stabilityClass = 'color:#ff9800;';
                            else if (p.stability_note.includes('均较大')) stabilityClass = 'color:#f44336;';
                        }
                        
                        return `
                            <tr>
                                <td style="padding:8px 10px;border-bottom:1px solid #eee;font-size:13px;">${p.parameter_name}</td>
                                <td style="padding:8px 10px;border-bottom:1px solid #eee;text-align:center;font-size:12px;">
                                    <div>${p.without_ai_avg.toFixed(2)}${p.unit}</div>
                                    <div style="font-size:10px;color:#999;">σ=${std1.toFixed(2)}</div>
                                </td>
                                <td style="padding:8px 10px;border-bottom:1px solid #eee;text-align:center;font-size:12px;">
                                    <div>${p.with_ai_avg.toFixed(2)}${p.unit}</div>
                                    <div style="font-size:10px;color:#999;">σ=${std2.toFixed(2)}</div>
                                </td>
                                <td style="padding:8px 10px;border-bottom:1px solid #eee;text-align:center;font-size:12px;${diffClass}">
                                    ${arrow} ${Math.abs(p.difference).toFixed(2)}${p.unit} (${p.difference_percent >= 0 ? '+' : ''}${p.difference_percent.toFixed(1)}%)
                                </td>
                                <td style="padding:8px 10px;border-bottom:1px solid #eee;font-size:11px;${stabilityClass}">${p.stability_note || '-'}</td>
                                <td style="padding:8px 10px;border-bottom:1px solid #eee;font-size:11px;color:#666;">${p.impact_on_cop || '-'}</td>
                            </tr>
                        `;
                    }).join('');
                
                if (!rows) return '';
                
                return `
                    <div style="margin-top:15px;">
                        <h5 style="font-size:14px;color:#333;margin-bottom:10px;">${icon} ${title}</h5>
                        <table style="width:100%;border-collapse:collapse;background:#fff;border-radius:8px;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,0.1);">
                            <thead>
                                <tr style="background:#f8f9fa;">
                                    <th style="padding:10px;text-align:left;font-size:11px;color:#666;border-bottom:2px solid #dee2e6;">参数</th>
                                    <th style="padding:10px;text-align:center;font-size:11px;color:#666;border-bottom:2px solid #dee2e6;">非AI控制<br><span style="font-weight:normal;font-size:10px;">(均值/标准差)</span></th>
                                    <th style="padding:10px;text-align:center;font-size:11px;color:#666;border-bottom:2px solid #dee2e6;">AI控制<br><span style="font-weight:normal;font-size:10px;">(均值/标准差)</span></th>
                                    <th style="padding:10px;text-align:center;font-size:11px;color:#666;border-bottom:2px solid #dee2e6;">差异</th>
                                    <th style="padding:10px;text-align:center;font-size:11px;color:#666;border-bottom:2px solid #dee2e6;">稳定性</th>
                                    <th style="padding:10px;text-align:left;font-size:11px;color:#666;border-bottom:2px solid #dee2e6;">对COP影响</th>
                                </tr>
                            </thead>
                            <tbody>${rows}</tbody>
                        </table>
                    </div>
                `;
            };
            
            // 拓扑分析
            let topoHtml = '';
            if (diff.topology_analysis) {
                const topo = diff.topology_analysis;
                const withoutDist = topo.without_ai_distribution || {};
                const withDist = topo.with_ai_distribution || {};
                
                const topoRows = Object.keys({...withoutDist, ...withDist}).map(k => `
                    <tr>
                        <td style="padding:6px 10px;border-bottom:1px solid #eee;">拓扑${k}</td>
                        <td style="padding:6px 10px;border-bottom:1px solid #eee;text-align:center;">${withoutDist[k] || 0}次</td>
                        <td style="padding:6px 10px;border-bottom:1px solid #eee;text-align:center;">${withDist[k] || 0}次</td>
                    </tr>
                `).join('');
                
                if (topoRows) {
                    topoHtml = `
                        <div style="margin-top:15px;">
                            <h5 style="font-size:14px;color:#333;margin-bottom:10px;">🔀 拓扑方案分布</h5>
                            <table style="width:100%;border-collapse:collapse;background:#fff;border-radius:8px;overflow:hidden;">
                                <thead>
                                    <tr style="background:#f8f9fa;">
                                        <th style="padding:8px;text-align:left;font-size:12px;">拓扑方案</th>
                                        <th style="padding:8px;text-align:center;font-size:12px;">非AI控制</th>
                                        <th style="padding:8px;text-align:center;font-size:12px;">AI控制</th>
                                    </tr>
                                </thead>
                                <tbody>${topoRows}</tbody>
                            </table>
                            ${topo.is_different ? '<p style="margin-top:8px;color:#ff9800;font-size:12px;">' + topo.message + '</p>' : ''}
                        </div>
                    `;
                }
            }
            
            // 主要原因总结
            let causeHtml = '';
            if (diff.primary_cause) {
                causeHtml = `
                    <div style="margin-top:20px;padding:15px;background:#fff3e0;border-radius:10px;border-left:4px solid #ff9800;">
                        <h5 style="font-size:14px;color:#e65100;margin-bottom:10px;">⚠️ COP差异主要原因分析</h5>
                        <div style="padding:10px;background:white;border-radius:6px;margin-bottom:10px;">
                            <div style="font-size:14px;color:#333;font-weight:500;">主要原因：</div>
                            <div style="font-size:13px;color:#666;margin-top:5px;">${diff.primary_cause}</div>
                        </div>
                        ${diff.secondary_causes && diff.secondary_causes.length > 0 ? `
                            <div style="font-size:13px;color:#666;">
                                <strong>次要因素：</strong>
                                <ul style="margin:5px 0 0 15px;padding:0;">
                                    ${diff.secondary_causes.map(c => '<li style="margin-bottom:4px;">' + c + '</li>').join('')}
                                </ul>
                            </div>
                        ` : ''}
                    </div>
                `;
            }
            
            return `
                <div style="margin-top:25px;padding:20px;background:#fafafa;border-radius:10px;">
                    <h4 style="color:#333;margin-bottom:15px;">📊 参数差异深度分析</h4>
                    <p style="color:#666;font-size:13px;margin-bottom:15px;">分析AI控制模式与非AI控制模式下各类参数的差异，找出导致COP变化的关键因素</p>
                    
                    ${causeHtml}
                    
                    ${renderParamTable(diff.environment_params, '环境参数', '🌡️')}
                    ${renderParamTable(diff.cooling_load_params, '冷负荷参数', '❄️')}
                    ${renderParamTable(diff.control_setpoint_params, '控制设定值参数', '⚙️')}
                    ${topoHtml}
                    ${renderParamTable(diff.equipment_status_params, '设备启停状态', '🔌')}
                </div>
            `;
        }
        
        function renderConditionMatchedComparison(matched) {
            if (!matched || matched.comparable_pairs === 0) {
                return `
                    <div style="margin-top:25px;padding:20px;background:#f8f9fa;border-radius:10px;">
                        <h4 style="color:#666;margin-bottom:10px;">🔍 同工况对比分析</h4>
                        <p style="color:#888;font-size:14px;">${matched?.message || '数据不足，无法进行同工况匹配'}</p>
                        <div style="margin-top:15px;padding:15px;background:white;border-radius:8px;">
                            <p style="color:#666;font-size:13px;margin-bottom:10px;"><strong>同工况对比说明：</strong></p>
                            <p style="color:#888;font-size:12px;">在环境温度、湿度、负荷需求等不可控参数近似的情况下，对比AI控制开启和关闭时的COP效果差异，以消除外部因素影响，更准确评估AI控制的实际效果。</p>
                        </div>
                    </div>
                `;
            }
            
            const improvementClass = matched.avg_cop_improvement_percent > 0 ? 'positive' : 
                                     (matched.avg_cop_improvement_percent < 0 ? 'negative' : 'neutral');
            
            // 工况差异统计（验证相似性）
            const conditionInfo = renderConditionDiffStats(matched.condition_diff_stats);
            
            // 匹配对详情表格
            const pairsTable = renderMatchedPairsTable(matched.matched_pairs || []);
            
            return `
                <div style="margin-top:25px;padding:20px;background:#e8f5e9;border-radius:10px;border:1px solid #c8e6c9;">
                    <h4 style="color:#2e7d32;margin-bottom:15px;">🔍 同工况对比分析（核心结果）</h4>
                    <p style="color:#666;font-size:13px;margin-bottom:15px;">${matched.message}</p>
                    
                    <div style="display:grid;grid-template-columns:repeat(5,1fr);gap:15px;margin-bottom:20px;">
                        <div style="text-align:center;padding:15px;background:white;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.05);">
                            <div style="font-size:1.8rem;font-weight:bold;color:#666;">${matched.without_ai_avg_cop?.toFixed(3) || '--'}</div>
                            <div style="font-size:11px;color:#888;">未启用AI COP</div>
                        </div>
                        <div style="text-align:center;padding:15px;background:white;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.05);">
                            <div style="font-size:1.8rem;font-weight:bold;color:#2e7d32;">${matched.with_ai_avg_cop?.toFixed(3) || '--'}</div>
                            <div style="font-size:11px;color:#888;">启用AI COP</div>
                        </div>
                        <div style="text-align:center;padding:15px;background:white;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.05);">
                            <div class="improvement-badge ${improvementClass}" style="font-size:1.5rem;padding:8px 15px;">
                                ${matched.avg_cop_improvement_percent >= 0 ? '+' : ''}${matched.avg_cop_improvement_percent?.toFixed(1) || 0}%
                            </div>
                            <div style="font-size:11px;color:#888;margin-top:8px;">COP提升效果</div>
                        </div>
                        <div style="text-align:center;padding:15px;background:white;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.05);">
                            <div style="font-size:1.8rem;font-weight:bold;color:#0f4c75;">${matched.comparable_pairs}</div>
                            <div style="font-size:11px;color:#888;">相似工况数据对</div>
                        </div>
                        <div style="text-align:center;padding:15px;background:white;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.05);">
                            <div style="font-size:1.8rem;font-weight:bold;color:#0f4c75;">${matched.avg_similarity?.toFixed(0) || 0}%</div>
                            <div style="font-size:11px;color:#888;">平均工况相似度</div>
                        </div>
                    </div>
                    
                    ${conditionInfo}
                    ${pairsTable}
                </div>
            `;
        }
        
        function renderConditionDiffStats(diffStats) {
            if (!diffStats || Object.keys(diffStats).length === 0) return '';
            
            let rows = '';
            for (const [key, stat] of Object.entries(diffStats)) {
                const name = stat.name || key;
                const thresholdVal = parseFloat(stat.threshold.replace(/[±%°CkW]/g, ''));
                const isGood = stat.avg_diff <= thresholdVal;
                const statusClass = isGood ? 'color:#2e7d32;' : 'color:#f57c00;';
                const statusIcon = isGood ? '✓' : '⚠';
                
                rows += `
                    <tr>
                        <td style="padding:10px;border-bottom:1px solid #eee;font-weight:500;">${name}</td>
                        <td style="padding:10px;text-align:center;border-bottom:1px solid #eee;font-weight:600;${statusClass}">
                            ${stat.avg_diff}${stat.unit}
                        </td>
                        <td style="padding:10px;text-align:center;border-bottom:1px solid #eee;">
                            ${stat.min_diff ?? '--'}${stat.unit}
                        </td>
                        <td style="padding:10px;text-align:center;border-bottom:1px solid #eee;">
                            ${stat.max_diff}${stat.unit}
                        </td>
                        <td style="padding:10px;text-align:center;border-bottom:1px solid #eee;color:#888;">
                            ${stat.threshold}
                        </td>
                        <td style="padding:10px;text-align:center;border-bottom:1px solid #eee;${statusClass}">
                            ${statusIcon} ${isGood ? '符合' : '略超'}
                        </td>
                    </tr>
                `;
            }
            
            return `
                <div style="margin-top:15px;padding:15px;background:white;border-radius:8px;">
                    <h5 style="color:#666;margin-bottom:10px;font-size:13px;">📊 工况相似性验证（匹配数据对的工况参数差异统计）</h5>
                    <p style="color:#888;font-size:12px;margin-bottom:10px;">以下统计显示每组匹配数据对之间的工况参数差异，差异越小说明对比越公平</p>
                    <table style="width:100%;font-size:12px;border-collapse:collapse;">
                        <thead>
                            <tr style="background:#f8f9fa;">
                                <th style="padding:10px;text-align:left;border-bottom:1px solid #eee;">工况参数</th>
                                <th style="padding:10px;text-align:center;border-bottom:1px solid #eee;">平均差异</th>
                                <th style="padding:10px;text-align:center;border-bottom:1px solid #eee;">最小差异</th>
                                <th style="padding:10px;text-align:center;border-bottom:1px solid #eee;">最大差异</th>
                                <th style="padding:10px;text-align:center;border-bottom:1px solid #eee;">相似阈值</th>
                                <th style="padding:10px;text-align:center;border-bottom:1px solid #eee;">状态</th>
                            </tr>
                        </thead>
                        <tbody>${rows}</tbody>
                    </table>
                </div>
            `;
        }
        
        function renderMatchedPairsTable(pairs) {
            if (!pairs || pairs.length === 0) return '';
            
            const rows = pairs.map((p, i) => {
                const improvementClass = p.cop_improvement_percent > 0 ? 'positive' : 
                                        (p.cop_improvement_percent < 0 ? 'negative' : 'neutral');
                const sign = p.cop_improvement_percent >= 0 ? '+' : '';
                
                // 原始数据
                const w = p.without_ai_data || {};
                const a = p.with_ai_data || {};
                const d = p.condition_diff || {};
                
                return `
                    <tr style="cursor:pointer;" onclick="togglePairDetail(${p.pair_id || i+1})">
                        <td style="padding:8px;border-bottom:1px solid #eee;text-align:center;">${p.pair_id || i+1}</td>
                        <td style="padding:8px;border-bottom:1px solid #eee;font-size:11px;text-align:center;">
                            ${w.outdoor_temp ?? '--'}°C
                            <div style="color:#888;font-size:9px;">差${d.outdoor_temp ?? '--'}°C</div>
                        </td>
                        <td style="padding:8px;border-bottom:1px solid #eee;font-size:11px;text-align:center;">
                            ${w.wet_bulb_temp ?? '--'}°C
                            <div style="color:#888;font-size:9px;">差${d.wet_bulb_temp ?? '--'}°C</div>
                        </td>
                        <td style="padding:8px;border-bottom:1px solid #eee;font-size:11px;text-align:center;">
                            ${w.outdoor_humidity ?? '--'}%
                            <div style="color:#888;font-size:9px;">差${d.outdoor_humidity ?? '--'}%</div>
                        </td>
                        <td style="padding:8px;border-bottom:1px solid #eee;font-size:11px;text-align:center;">
                            ${w.total_cooling_cap ?? '--'}kW
                            <div style="color:#888;font-size:9px;">差${d.total_cooling_cap ?? '--'}kW</div>
                        </td>
                        <td style="padding:8px;border-bottom:1px solid #eee;font-weight:600;color:#666;text-align:center;">${p.without_ai_cop?.toFixed(3) || '--'}</td>
                        <td style="padding:8px;border-bottom:1px solid #eee;font-weight:600;color:#2e7d32;text-align:center;">${p.with_ai_cop?.toFixed(3) || '--'}</td>
                        <td style="padding:8px;border-bottom:1px solid #eee;text-align:center;">
                            <span class="improvement-badge ${improvementClass}" style="font-size:11px;padding:3px 8px;">
                                ${sign}${p.cop_improvement_percent?.toFixed(1) || 0}%
                            </span>
                        </td>
                        <td style="padding:8px;border-bottom:1px solid #eee;text-align:center;font-weight:600;color:#0f4c75;">${p.similarity?.toFixed(0) || 0}%</td>
                    </tr>
                    <tr id="pair-detail-${p.pair_id || i+1}" style="display:none;background:#f8f9fa;">
                        <td colspan="9" style="padding:15px;border-bottom:1px solid #eee;">
                            <div style="display:grid;grid-template-columns:1fr 1fr;gap:20px;">
                                <div style="padding:10px;background:#fff3e0;border-radius:6px;">
                                    <h6 style="color:#e65100;margin-bottom:8px;font-size:12px;">🔧 未启用AI (CtrlMode=0)</h6>
                                    <div style="font-size:11px;color:#333;">
                                        <div><strong>时间:</strong> ${w.timestamp || '--'}</div>
                                        <div><strong>系统COP:</strong> <span style="font-weight:bold;color:#666;">${w.system_cop || '--'}</span></div>
                                        <div><strong>干球温度:</strong> ${w.outdoor_temp ?? '--'}°C</div>
                                        <div><strong>湿球温度:</strong> ${w.wet_bulb_temp ?? '--'}°C</div>
                                        <div><strong>相对湿度:</strong> ${w.outdoor_humidity ?? '--'}%</div>
                                        <div><strong>低温冷负荷:</strong> ${w.l_cooling_cap ?? '--'}kW</div>
                                        <div><strong>中温冷负荷:</strong> ${w.m_cooling_cap ?? '--'}kW</div>
                                        <div><strong>总冷负荷:</strong> ${w.total_cooling_cap ?? '--'}kW</div>
                                    </div>
                                </div>
                                <div style="padding:10px;background:#e8f5e9;border-radius:6px;">
                                    <h6 style="color:#2e7d32;margin-bottom:8px;font-size:12px;">🤖 已启用AI (CtrlMode=1)</h6>
                                    <div style="font-size:11px;color:#333;">
                                        <div><strong>时间:</strong> ${a.timestamp || '--'}</div>
                                        <div><strong>系统COP:</strong> <span style="font-weight:bold;color:#2e7d32;">${a.system_cop || '--'}</span></div>
                                        <div><strong>干球温度:</strong> ${a.outdoor_temp ?? '--'}°C</div>
                                        <div><strong>湿球温度:</strong> ${a.wet_bulb_temp ?? '--'}°C</div>
                                        <div><strong>相对湿度:</strong> ${a.outdoor_humidity ?? '--'}%</div>
                                        <div><strong>低温冷负荷:</strong> ${a.l_cooling_cap ?? '--'}kW</div>
                                        <div><strong>中温冷负荷:</strong> ${a.m_cooling_cap ?? '--'}kW</div>
                                        <div><strong>总冷负荷:</strong> ${a.total_cooling_cap ?? '--'}kW</div>
                                    </div>
                                </div>
                            </div>
                        </td>
                    </tr>
                `;
            }).join('');
            
            // 统计提升和下降数量
            const improvedCount = pairs.filter(p => p.cop_improvement_percent > 0).length;
            const decreasedCount = pairs.filter(p => p.cop_improvement_percent < 0).length;
            const unchangedCount = pairs.length - improvedCount - decreasedCount;
            
            return `
                <div style="margin-top:15px;padding:15px;background:white;border-radius:8px;">
                    <h5 style="color:#666;margin-bottom:10px;font-size:13px;">📋 相似工况匹配数据对详情（全部${pairs.length}组，点击行展开原始数据）</h5>
                    <div style="display:flex;gap:20px;margin-bottom:15px;font-size:12px;">
                        <span style="color:#2e7d32;font-weight:600;">✓ COP提升: ${improvedCount}组</span>
                        <span style="color:#dc3545;font-weight:600;">✗ COP下降: ${decreasedCount}组</span>
                        <span style="color:#888;">— 持平: ${unchangedCount}组</span>
                        <span style="color:#0f4c75;margin-left:auto;">提升率: ${(improvedCount/pairs.length*100).toFixed(1)}%</span>
                    </div>
                    <p style="color:#888;font-size:11px;margin-bottom:10px;">每行显示一对相似工况下的数据，工况参数为"未启用AI"方的值，差值为两方差异</p>
                    <div style="max-height:500px;overflow-y:auto;overflow-x:auto;border:1px solid #eee;border-radius:4px;">
                        <table style="width:100%;font-size:12px;border-collapse:collapse;">
                            <thead style="position:sticky;top:0;background:#f8f9fa;z-index:1;">
                                <tr>
                                    <th style="padding:8px;text-align:center;border-bottom:1px solid #eee;">#</th>
                                    <th style="padding:8px;text-align:center;border-bottom:1px solid #eee;">干球温度</th>
                                    <th style="padding:8px;text-align:center;border-bottom:1px solid #eee;">湿球温度</th>
                                    <th style="padding:8px;text-align:center;border-bottom:1px solid #eee;">相对湿度</th>
                                    <th style="padding:8px;text-align:center;border-bottom:1px solid #eee;">总冷负荷</th>
                                    <th style="padding:8px;text-align:center;border-bottom:1px solid #eee;">未AI COP</th>
                                    <th style="padding:8px;text-align:center;border-bottom:1px solid #eee;">已AI COP</th>
                                    <th style="padding:8px;text-align:center;border-bottom:1px solid #eee;">COP提升</th>
                                    <th style="padding:8px;text-align:center;border-bottom:1px solid #eee;">相似度</th>
                                </tr>
                            </thead>
                            <tbody>
                                ${rows}
                            </tbody>
                        </table>
                    </div>
                </div>
            `;
        }
        
        // 切换匹配对详情显示
        function togglePairDetail(id) {
            const detail = document.getElementById('pair-detail-' + id);
            if (detail) {
                detail.style.display = detail.style.display === 'none' ? 'table-row' : 'none';
            }
        }
        
        // 优化潜力渲染函数（多维度）
        function renderOptimizationPotentialAdvanced(potentials) {
            if (!potentials || potentials.length === 0) return '<div style="color:#888;">暂无优化建议</div>';
            
            return potentials.map((p, idx) => {
                const isSummary = p.category === '综合评估';
                const bgColor = isSummary ? '#e8f5e9' : '#fff';
                const borderColor = isSummary ? '#4caf50' : '#e0e0e0';
                
                // 综合评估卡片
                if (isSummary) {
                    const dims = p.details || [];
                    return '<div style="padding:15px;background:' + bgColor + ';border:2px solid ' + borderColor + ';border-radius:10px;margin-bottom:15px;">' +
                        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">' +
                            '<span style="font-size:15px;font-weight:600;color:#2e7d32;">' + p.icon + ' ' + p.category + '</span>' +
                            '<span style="font-size:20px;font-weight:bold;color:#2e7d32;">+' + p.total_improvement_percent + '%</span>' +
                        '</div>' +
                        '<div style="font-size:12px;color:#666;margin-bottom:10px;">' + p.description + '</div>' +
                        '<div style="display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin-bottom:10px;">' +
                            dims.map(d => {
                                const barWidth = Math.min(d.contribution * 5, 100);
                                return '<div style="font-size:11px;">' +
                                    '<div style="display:flex;justify-content:space-between;margin-bottom:2px;">' +
                                        '<span style="color:#666;">' + d.dimension + '</span>' +
                                        '<span style="color:#333;font-weight:500;">+' + d.contribution + '%</span>' +
                                    '</div>' +
                                    '<div style="height:4px;background:#e0e0e0;border-radius:2px;">' +
                                        '<div style="height:100%;width:' + barWidth + '%;background:#4caf50;border-radius:2px;"></div>' +
                                    '</div>' +
                                '</div>';
                            }).join('') +
                        '</div>' +
                        '<div style="font-size:11px;color:#888;padding-top:8px;border-top:1px solid #c8e6c9;">' +
                            '基线COP: ' + p.baseline_cop + ' → 预测COP: <strong style="color:#2e7d32;">' + p.predicted_cop + '</strong> (上限: ' + p.max_possible_cop + ')' +
                        '</div>' +
                    '</div>';
                }
                
                // 各维度详情卡片
                const detailsHtml = (p.details || []).slice(0, 3).map(d => {
                    if (d.parameter) {
                        return '<div style="font-size:11px;padding:6px 8px;background:#f5f5f5;border-radius:4px;margin-bottom:4px;">' +
                            '<div style="font-weight:500;">' + d.parameter + '</div>' +
                            '<div style="color:#666;">' + d.adjustment + '</div>' +
                            '<div style="color:#4caf50;">贡献: +' + (d.effective_contribution || d.cop_impact_percent) + '%</div>' +
                        '</div>';
                    } else if (d.comparison) {
                        return '<div style="font-size:11px;padding:6px 8px;background:#f5f5f5;border-radius:4px;margin-bottom:4px;">' +
                            '<div>非AI COP: ' + d.without_ai_avg_cop + ' / AI COP: ' + d.with_ai_avg_cop + '</div>' +
                            '<div style="color:#666;">' + d.status + '</div>' +
                            '<div style="color:#888;font-size:10px;">' + d.data_count + '</div>' +
                        '</div>';
                    } else if (d.anomaly_type) {
                        return '<div style="font-size:11px;padding:6px 8px;background:#f5f5f5;border-radius:4px;margin-bottom:4px;">' +
                            '<div style="font-weight:500;">' + d.anomaly_type + '</div>' +
                            '<div style="color:#666;">发生' + d.occurrence_count + '次，持续' + d.total_duration_minutes + '分钟</div>' +
                            '<div style="color:#4caf50;">修复后预期: +' + d.fix_impact_percent + '%</div>' +
                        '</div>';
                    } else if (d.equipment) {
                        return '<div style="font-size:11px;padding:6px 8px;background:#f5f5f5;border-radius:4px;margin-bottom:4px;">' +
                            '<div style="font-weight:500;">' + d.equipment + '</div>' +
                            '<div style="color:#666;">当前负载: ' + d.current_load + ' → 最佳: ' + d.optimal_load + '</div>' +
                            '<div style="color:#4caf50;">预期提升: +' + d.impact_percent + '%</div>' +
                        '</div>';
                    }
                    return '';
                }).join('');
                
                return '<div style="padding:12px;background:' + bgColor + ';border:1px solid ' + borderColor + ';border-radius:8px;margin-bottom:10px;">' +
                    '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">' +
                        '<span style="font-size:13px;font-weight:600;color:#333;">' + p.icon + ' ' + p.category + '</span>' +
                        '<span style="font-size:14px;font-weight:bold;color:#4caf50;">+' + p.total_improvement_percent + '%</span>' +
                    '</div>' +
                    '<div style="font-size:11px;color:#666;margin-bottom:8px;">' + p.description + '</div>' +
                    detailsHtml +
                    '<div style="font-size:10px;color:#999;margin-top:6px;font-style:italic;">推理方法: ' + p.inference_method + '</div>' +
                '</div>';
            }).join('');
        }
        
        // 售前预测分析结果展示（增强版）
        function showPreSalesResults(data) {
            loading.classList.remove('show');
            document.getElementById('preSalesSection').classList.add('show');
            
            // 数据摘要
            const periodInfo = data.data_period ? 
                (data.data_period.start ? data.data_period.start.substring(0, 16) + ' ~ ' + (data.data_period.end || '').substring(0, 16) : '') : '';
            
            let html = `
                <div style="margin-bottom:20px;padding:12px 20px;background:#e3f2fd;border-radius:8px;font-size:13px;color:#1565c0;">
                    分析数据: ${data.total_records || 0} 条记录 ${periodInfo ? ' | 时间范围: ' + periodInfo : ''}
                </div>
                
                <!-- 核心指标 -->
                <div class="presales-highlight">
                    <div class="presales-card">
                        <div class="value">${data.baseline_cop.toFixed(2)}</div>
                        <div class="label">基线COP</div>
                        <div style="font-size:11px;color:#888;margin-top:5px;">
                            最佳: ${(data.best_cop || 0).toFixed(2)} | 最差: ${(data.worst_cop || 0).toFixed(2)}
                        </div>
                    </div>
                    <div class="presales-card highlight">
                        <div class="value">${data.predicted_cop.toFixed(2)}</div>
                        <div class="label">预测优化后COP</div>
                    </div>
                    <div class="presales-card highlight">
                        <div class="value">${data.predicted_energy_saving_percent.toFixed(1)}%</div>
                        <div class="label">预测节能率</div>
                    </div>
                    <div class="presales-card highlight">
                        <div class="value">¥${(data.predicted_cost_saving_yuan/10000).toFixed(1)}万</div>
                        <div class="label">预测年节省费用</div>
                    </div>
                </div>
                
                <!-- 时序图表区域 -->
                <div style="margin:25px 0;">
                    <h4 style="font-size:15px;color:#333;margin-bottom:15px;display:flex;align-items:center;gap:8px;">
                        <span style="font-size:18px;">📈</span> COP时序分布与能效基准线
                    </h4>
                    <div id="copTimeSeriesChart" style="height:300px;background:#fafafa;border-radius:10px;"></div>
                </div>
                
                <!-- COP过低场景分段分析 -->
                <div id="lowCopSegmentsSection" style="margin:25px 0;display:none;">
                    <h4 style="font-size:15px;color:#333;margin-bottom:15px;display:flex;align-items:center;gap:8px;">
                        <span style="font-size:18px;">🔍</span> COP过低场景原因分析
                        <span id="segmentCount" style="font-size:12px;color:#fff;background:#f44336;padding:2px 10px;border-radius:12px;margin-left:10px;"></span>
                    </h4>
                    <div id="lowCopSegmentsContent"></div>
                </div>
                
                <!-- 分组对比图表 -->
                <div style="margin:25px 0;">
                    <h4 style="font-size:15px;color:#333;margin-bottom:15px;display:flex;align-items:center;gap:8px;">
                        <span style="font-size:18px;">📊</span> COP分组对比分析
                    </h4>
                    <div style="display:grid;grid-template-columns:repeat(auto-fill, minmax(400px, 1fr));gap:20px;">
                        <!-- 日夜对比 -->
                        <div style="background:#fff;border-radius:10px;box-shadow:0 2px 8px rgba(0,0,0,0.1);padding:15px;">
                            <div style="font-weight:600;color:#333;margin-bottom:10px;display:flex;align-items:center;gap:8px;">
                                <span>🌓</span> 日夜COP对比
                            </div>
                            <div id="dayNightChart" style="height:250px;"></div>
                            <div id="dayNightStats" style="display:flex;gap:15px;margin-top:10px;font-size:12px;"></div>
                        </div>
                        <!-- 拓扑结构对比 -->
                        <div style="background:#fff;border-radius:10px;box-shadow:0 2px 8px rgba(0,0,0,0.1);padding:15px;">
                            <div style="font-weight:600;color:#333;margin-bottom:10px;display:flex;align-items:center;gap:8px;">
                                <span>🔧</span> 拓扑结构COP对比
                            </div>
                            <div id="topologyChart" style="height:250px;"></div>
                            <div id="topologyStats" style="display:flex;gap:15px;margin-top:10px;font-size:12px;flex-wrap:wrap;"></div>
                        </div>
                        <!-- 控制模式对比 -->
                        <div style="background:#fff;border-radius:10px;box-shadow:0 2px 8px rgba(0,0,0,0.1);padding:15px;">
                            <div style="font-weight:600;color:#333;margin-bottom:10px;display:flex;align-items:center;gap:8px;">
                                <span>🤖</span> 控制模式COP对比
                            </div>
                            <div id="ctrlModeChart" style="height:250px;"></div>
                            <div id="ctrlModeStats" style="display:flex;gap:15px;margin-top:10px;font-size:12px;"></div>
                        </div>
                    </div>
                </div>
            `;
            
            // 不良现象识别
            if (data.anomalies && data.anomalies.length > 0) {
                const summary = data.anomaly_summary || {};
                
                // 存储异常数据和时序数据用于点击展示
                window.anomalyData = data.anomalies;
                window.timeSeriesData = data.time_series;
                
                html += `
                <div style="margin:25px 0;">
                    <h4 style="font-size:15px;color:#333;margin-bottom:15px;display:flex;align-items:center;gap:8px;">
                        <span style="font-size:18px;">⚠️</span> 不良现象识别
                        <span style="font-size:12px;color:#fff;background:#f44336;padding:2px 10px;border-radius:12px;margin-left:10px;">
                            ${summary.total_count || 0} 项
                        </span>
                        <span style="font-size:12px;color:#666;margin-left:auto;">
                            累计异常时长: ${(summary.total_duration_minutes || 0).toFixed(0)} 分钟
                        </span>
                    </h4>
                    <div style="max-height:350px;overflow-y:auto;">
                        <table style="width:100%;border-collapse:collapse;font-size:13px;">
                            <thead style="background:#f5f5f5;position:sticky;top:0;">
                                <tr>
                                    <th style="padding:10px;text-align:left;border-bottom:2px solid #ddd;">异常类型</th>
                                    <th style="padding:10px;text-align:left;border-bottom:2px solid #ddd;">参数</th>
                                    <th style="padding:10px;text-align:center;border-bottom:2px solid #ddd;">严重程度</th>
                                    <th style="padding:10px;text-align:center;border-bottom:2px solid #ddd;">时段数</th>
                                    <th style="padding:10px;text-align:right;border-bottom:2px solid #ddd;">持续时间</th>
                                    <th style="padding:10px;text-align:right;border-bottom:2px solid #ddd;">异常均值</th>
                                    <th style="padding:10px;text-align:left;border-bottom:2px solid #ddd;">正常范围</th>
                                </tr>
                            </thead>
                            <tbody>
                                ${data.anomalies.map((a, idx) => {
                                    const typeNames = {
                                        'pressure_abnormal': '压力异常',
                                        'temp_abnormal': '温度异常',
                                        'low_cop': 'COP过低',
                                        'high_energy': '能耗过高',
                                        'cop_volatility': 'COP波动剧烈',
                                        'oversize_operation': '大马拉小车',
                                        'undersize_operation': '小马拉大车',
                                        'large_flow_small_diff': '大流量小温差'
                                    };
                                    const sevColor = a.severity === 'critical' ? '#f44336' : '#ff9800';
                                    const sevText = a.severity === 'critical' ? '严重' : '警告';
                                    const hasSegments = a.time_segments && a.time_segments.length > 0;
                                    const segCount = a.occurrence_count || (hasSegments ? a.time_segments.length : 1);
                                    return '<tr style="border-bottom:1px solid #eee;cursor:pointer;" onclick="showAnomalyDetail(' + idx + ')" title="点击查看时间分段详情">' +
                                        '<td style="padding:10px;">' + (typeNames[a.anomaly_type] || a.anomaly_type) + '</td>' +
                                        '<td style="padding:10px;">' + a.parameter_name + '</td>' +
                                        '<td style="padding:10px;text-align:center;"><span style="color:' + sevColor + ';font-weight:600;">' + sevText + '</span></td>' +
                                        '<td style="padding:10px;text-align:center;"><span style="background:#e3f2fd;color:#1976d2;padding:2px 8px;border-radius:10px;font-size:12px;">' + segCount + ' 段</span></td>' +
                                        '<td style="padding:10px;text-align:right;color:#1976d2;text-decoration:underline;font-weight:500;">' + a.duration_minutes.toFixed(0) + ' 分钟</td>' +
                                        '<td style="padding:10px;text-align:right;font-weight:600;color:' + sevColor + ';">' + a.avg_value + '</td>' +
                                        '<td style="padding:10px;font-size:12px;">' + a.expected_range + '</td>' +
                                    '</tr>';
                                }).join('')}
                            </tbody>
                        </table>
                    </div>
                    <div style="margin-top:10px;font-size:12px;color:#888;text-align:center;">点击任意行查看详细时间分段和时间轴</div>
                </div>
                
                <!-- 时间分段详情弹窗 -->
                <div id="anomalyDetailModal" style="display:none;position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;overflow:auto;">
                    <div style="background:#fff;max-width:900px;margin:50px auto;border-radius:15px;box-shadow:0 10px 40px rgba(0,0,0,0.3);overflow:hidden;">
                        <div style="padding:20px;background:linear-gradient(135deg, #667eea 0%, #764ba2 100%);color:#fff;display:flex;justify-content:space-between;align-items:center;">
                            <h3 id="anomalyDetailTitle" style="margin:0;">时间分段详情</h3>
                            <button onclick="closeAnomalyModal()" style="background:rgba(255,255,255,0.2);border:none;color:#fff;font-size:20px;cursor:pointer;padding:5px 15px;border-radius:5px;">×</button>
                        </div>
                        <div id="anomalyDetailContent" style="padding:20px;"></div>
                    </div>
                </div>
                `;
            }
            
            // 控制参数分析
            if (data.control_analysis && data.control_analysis.length > 0) {
                html += `
                <div style="margin:25px 0;">
                    <h4 style="font-size:15px;color:#333;margin-bottom:15px;display:flex;align-items:center;gap:8px;">
                        <span style="font-size:18px;">🎛️</span> 控制参数与COP关系分析
                    </h4>
                    <div style="display:grid;grid-template-columns:repeat(auto-fill, minmax(380px, 1fr));gap:15px;">
                        ${data.control_analysis.map(c => {
                            const impactPct = (c.expected_cop_impact * 100).toFixed(1);
                            const hasImpact = c.expected_cop_impact > 0.01;
                            const impactColor = c.expected_cop_impact > 0.1 ? '#4caf50' : (c.expected_cop_impact > 0.05 ? '#ff9800' : '#2196f3');
                            const corrColor = c.cop_correlation > 0.3 ? '#4caf50' : (c.cop_correlation < -0.3 ? '#f44336' : '#888');
                            const isUp = c.adjustment_suggestion.includes('向上');
                            const isDown = c.adjustment_suggestion.includes('向下');
                            const dirColor = isUp ? '#4caf50' : (isDown ? '#f44336' : '#9e9e9e');
                            const arrowSvg = isUp 
                                ? '<svg width="24" height="24" viewBox="0 0 24 24" fill="none"><path d="M12 4L20 14H4L12 4Z" fill="' + dirColor + '"/><rect x="9" y="12" width="6" height="8" fill="' + dirColor + '"/></svg>'
                                : (isDown 
                                    ? '<svg width="24" height="24" viewBox="0 0 24 24" fill="none"><path d="M12 20L4 10H20L12 20Z" fill="' + dirColor + '"/><rect x="9" y="4" width="6" height="8" fill="' + dirColor + '"/></svg>'
                                    : '<svg width="24" height="24" viewBox="0 0 24 24" fill="none"><rect x="4" y="10" width="16" height="4" fill="' + dirColor + '"/></svg>');
                            return '<div style="padding:15px;background:#fff;border-radius:10px;box-shadow:0 2px 8px rgba(0,0,0,0.08);border-left:4px solid ' + impactColor + ';">' +
                                '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">' +
                                    '<div style="font-weight:600;color:#333;">' + c.parameter_name + '</div>' +
                                    '<div style="display:flex;gap:8px;align-items:center;">' +
                                        arrowSvg +
                                        (hasImpact ? '<span style="font-size:12px;padding:3px 8px;border-radius:12px;background:' + impactColor + ';color:#fff;">COP +' + impactPct + '%</span>' : '') +
                                    '</div>' +
                                '</div>' +
                                '<div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:8px;font-size:12px;margin-bottom:12px;">' +
                                    '<div style="padding:8px;background:#f5f5f5;border-radius:6px;text-align:center;">' +
                                        '<div style="color:#888;margin-bottom:3px;">当前值</div>' +
                                        '<div style="font-weight:bold;font-size:14px;">' + c.current_avg + '</div>' +
                                    '</div>' +
                                    '<div style="padding:8px;background:#e3f2fd;border-radius:6px;text-align:center;">' +
                                        '<div style="color:#888;margin-bottom:3px;">推荐值</div>' +
                                        '<div style="font-weight:bold;font-size:14px;color:#1976d2;">' + c.recommended_value + '</div>' +
                                    '</div>' +
                                    '<div style="padding:8px;background:#f5f5f5;border-radius:6px;text-align:center;">' +
                                        '<div style="color:#888;margin-bottom:3px;">推荐区间</div>' +
                                        '<div style="font-size:11px;">' + c.recommended_range + '</div>' +
                                    '</div>' +
                                '</div>' +
                                '<div style="font-size:12px;color:#666;margin-bottom:8px;">' +
                                    '<span style="color:#888;">COP相关性:</span> <strong style="color:' + corrColor + ';">' + c.correlation_direction + '</strong> (' + c.cop_correlation + ')' +
                                '</div>' +
                                '<div style="padding:10px;background:linear-gradient(135deg, #f8f9fa 0%, #e8f4fd 100%);border-radius:8px;font-size:12px;color:#333;">' +
                                    '<strong style="color:' + dirColor + ';">调整建议:</strong> ' + c.adjustment_suggestion +
                                '</div>' +
                            '</div>';
                        }).join('')}
                    </div>
                </div>
                `;
            }
            
            // 设备性能分析
            if (data.equipment_performance && data.equipment_performance.length > 0) {
                html += `
                <div style="margin:25px 0;">
                    <h4 style="font-size:15px;color:#333;margin-bottom:15px;display:flex;align-items:center;gap:8px;">
                        <span style="font-size:18px;">🏭</span> 设备性能分析
                    </h4>
                    <div style="display:grid;grid-template-columns:repeat(auto-fill, minmax(280px, 1fr));gap:15px;">
                        ${data.equipment_performance.map(e => {
                            const loadColor = e.load_rating === '最佳' ? '#4caf50' : (e.load_rating === '正常' ? '#2196f3' : (e.load_rating === '偏低' ? '#ff9800' : '#f44336'));
                            const effColor = e.efficiency_rating === '优秀' ? '#4caf50' : (e.efficiency_rating === '良好' ? '#2196f3' : '#ff9800');
                            return '<div style="padding:15px;background:#fff;border-radius:10px;box-shadow:0 2px 8px rgba(0,0,0,0.1);">' +
                                '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">' +
                                    '<div style="font-weight:600;color:#333;">' + e.equipment_name + '</div>' +
                                    '<span style="font-size:11px;padding:3px 8px;border-radius:4px;background:' + effColor + ';color:#fff;">' + e.efficiency_rating + '</span>' +
                                '</div>' +
                                '<div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;font-size:12px;">' +
                                    '<div style="padding:8px;background:#f5f5f5;border-radius:6px;">' +
                                        '<div style="color:#888;">运行时长</div>' +
                                        '<div style="font-weight:600;font-size:14px;">' + e.running_hours.toFixed(1) + ' h</div>' +
                                    '</div>' +
                                    '<div style="padding:8px;background:#f5f5f5;border-radius:6px;">' +
                                        '<div style="color:#888;">运行率</div>' +
                                        '<div style="font-weight:600;font-size:14px;">' + e.running_rate.toFixed(0) + '%</div>' +
                                    '</div>' +
                                    '<div style="padding:8px;background:#f5f5f5;border-radius:6px;">' +
                                        '<div style="color:#888;">平均负载</div>' +
                                        '<div style="font-weight:600;font-size:14px;color:' + loadColor + ';">' + e.avg_load_rate.toFixed(0) + '% <span style="font-size:10px;">(' + e.load_rating + ')</span></div>' +
                                    '</div>' +
                                    '<div style="padding:8px;background:#e3f2fd;border-radius:6px;grid-column:span 2;">' +
                                        '<div style="color:#888;margin-bottom:4px;">最佳负载区间</div>' +
                                        '<div style="font-size:12px;color:#1976d2;word-break:break-word;">' + e.optimal_load_range + '</div>' +
                                    '</div>' +
                                '</div>' +
                            '</div>';
                        }).join('')}
                    </div>
                </div>
                `;
            }
            
            // 优化潜力
            html += `
                <div style="display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-top:25px;">
                    <div>
                        <h4 style="font-size:14px;color:#666;margin-bottom:15px;">📊 投资回报预测</h4>
                        <div style="padding:20px;background:#f8f9fa;border-radius:10px;">
                            <div style="display:flex;justify-content:space-between;margin-bottom:15px;">
                                <span>预测年节能量</span>
                                <strong>${(data.predicted_annual_saving_kwh/10000).toFixed(1)} 万kWh</strong>
                            </div>
                            <div style="display:flex;justify-content:space-between;margin-bottom:15px;">
                                <span>电价</span>
                                <strong>¥${data.electricity_price}/kWh</strong>
                            </div>
                            <div style="display:flex;justify-content:space-between;margin-bottom:15px;">
                                <span>基线能耗</span>
                                <strong>${data.baseline_energy_kwh.toFixed(0)} kWh</strong>
                            </div>
                            <div style="display:flex;justify-content:space-between;padding-top:15px;border-top:2px solid #e0e0e0;">
                                <span style="font-weight:600;">预测年节省费用</span>
                                <strong style="color:#2e7d32;font-size:1.2rem;">¥${data.predicted_cost_saving_yuan.toFixed(0)}</strong>
                            </div>
                        </div>
                    </div>
                    
                    <div>
                        <h4 style="font-size:14px;color:#666;margin-bottom:15px;">🎯 优化潜力分析（多维度推理）</h4>
                        <div style="padding:15px;background:#f8f9fa;border-radius:10px;max-height:350px;overflow-y:auto;">
                            ${renderOptimizationPotentialAdvanced(data.optimization_potential)}
                        </div>
                    </div>
                </div>
            `;
            
            document.getElementById('preSalesContent').innerHTML = html;
            
            // 渲染COP时序图表和分组对比
            setTimeout(() => {
                renderCopTimeSeriesChart(data.time_series);
                renderLowCopSegments(data.time_series);
                renderGroupComparisonCharts(data.time_series);
            }, 100);
        }
        
        // 渲染COP时序图表
        function renderCopTimeSeriesChart(timeSeriesData) {
            if (!timeSeriesData || !timeSeriesData.cop) {
                document.getElementById('copTimeSeriesChart').innerHTML = '<div style="display:flex;align-items:center;justify-content:center;height:100%;color:#888;">暂无COP时序数据</div>';
                return;
            }
            
            const copData = timeSeriesData.cop;
            const chartDom = document.getElementById('copTimeSeriesChart');
            const myChart = echarts.init(chartDom);
            
            const timestamps = copData.data.map(d => d.timestamp ? d.timestamp.substring(11, 16) : '');
            const values = copData.data.map(d => d.value);
            const anomalyPoints = copData.data.map((d, i) => d.is_anomaly ? [i, d.value] : null).filter(x => x);
            
            const option = {
                tooltip: {
                    trigger: 'axis',
                    formatter: function(params) {
                        const idx = params[0].dataIndex;
                        const point = copData.data[idx];
                        let tip = '<strong>' + (point.timestamp || '') + '</strong><br/>';
                        tip += 'COP: <strong>' + point.value + '</strong>';
                        if (point.is_anomaly) {
                            tip += ' <span style="color:#f44336;">(低于基准)</span>';
                        }
                        return tip;
                    }
                },
                legend: {
                    data: ['系统COP', '能效基准线', '异常点'],
                    top: 10
                },
                grid: {
                    left: '3%',
                    right: '4%',
                    bottom: '3%',
                    top: 50,
                    containLabel: true
                },
                xAxis: {
                    type: 'category',
                    boundaryGap: false,
                    data: timestamps,
                    axisLabel: { fontSize: 10 }
                },
                yAxis: {
                    type: 'value',
                    name: 'COP',
                    min: function(value) { return Math.floor(value.min * 0.9 * 10) / 10; }
                },
                series: [
                    {
                        name: '系统COP',
                        type: 'line',
                        data: values,
                        smooth: true,
                        symbol: 'none',
                        lineStyle: { width: 2, color: '#1976d2' },
                        areaStyle: {
                            color: {
                                type: 'linear',
                                x: 0, y: 0, x2: 0, y2: 1,
                                colorStops: [
                                    { offset: 0, color: 'rgba(25, 118, 210, 0.3)' },
                                    { offset: 1, color: 'rgba(25, 118, 210, 0.05)' }
                                ]
                            }
                        }
                    },
                    {
                        name: '能效基准线',
                        type: 'line',
                        markLine: {
                            silent: true,
                            data: [
                                { yAxis: copData.baseline, name: '基准COP', lineStyle: { color: '#4caf50', type: 'dashed', width: 2 } },
                                { yAxis: copData.lower_limit, name: '预警线', lineStyle: { color: '#ff9800', type: 'dashed', width: 2 } }
                            ],
                            label: { formatter: '{b}: {c}' }
                        }
                    },
                    {
                        name: '异常点',
                        type: 'scatter',
                        data: anomalyPoints,
                        symbol: 'circle',
                        symbolSize: 10,
                        itemStyle: { color: '#f44336' }
                    }
                ]
            };
            
            myChart.setOption(option);
            window.addEventListener('resize', () => myChart.resize());
        }
        
        // 渲染COP过低场景分段分析
        function renderLowCopSegments(timeSeriesData) {
            const segments = timeSeriesData && timeSeriesData.low_cop_segments;
            if (!segments || segments.length === 0) {
                return;
            }
            
            document.getElementById('lowCopSegmentsSection').style.display = 'block';
            document.getElementById('segmentCount').textContent = segments.length + ' 个场景';
            
            let html = '';
            segments.forEach((seg, idx) => {
                const causeList = (seg.potential_causes || []).map(c => 
                    '<li style="margin-bottom:8px;"><strong>' + c.param + ':</strong> ' + c.description + 
                    '<div style="color:#1976d2;font-size:12px;margin-top:3px;">建议: ' + c.suggestion + '</div></li>'
                ).join('');
                
                html += '<div style="margin-bottom:20px;padding:15px;background:#fff;border-radius:10px;box-shadow:0 2px 8px rgba(0,0,0,0.1);border-left:4px solid #f44336;">' +
                    '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">' +
                        '<div style="font-weight:600;color:#333;">场景 ' + (idx + 1) + '</div>' +
                        '<div style="font-size:12px;color:#666;">' + 
                            (seg.start_time ? seg.start_time.substring(5, 16) : '') + ' ~ ' + 
                            (seg.end_time ? seg.end_time.substring(11, 16) : '') + 
                            ' (' + seg.duration_minutes + '分钟)' +
                        '</div>' +
                    '</div>' +
                    '<div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:10px;margin-bottom:15px;">' +
                        '<div style="padding:10px;background:#ffebee;border-radius:6px;text-align:center;">' +
                            '<div style="font-size:11px;color:#888;">平均COP</div>' +
                            '<div style="font-size:18px;font-weight:bold;color:#f44336;">' + seg.avg_cop + '</div>' +
                        '</div>' +
                        '<div style="padding:10px;background:#ffebee;border-radius:6px;text-align:center;">' +
                            '<div style="font-size:11px;color:#888;">最低COP</div>' +
                            '<div style="font-size:18px;font-weight:bold;color:#d32f2f;">' + seg.min_cop + '</div>' +
                        '</div>' +
                        '<div style="padding:10px;background:#fff3e0;border-radius:6px;text-align:center;">' +
                            '<div style="font-size:11px;color:#888;">持续时长</div>' +
                            '<div style="font-size:18px;font-weight:bold;color:#ff9800;">' + seg.duration_minutes + ' 分钟</div>' +
                        '</div>' +
                    '</div>' +
                    '<div style="margin-bottom:12px;">' +
                        '<div style="font-size:13px;color:#666;margin-bottom:8px;">主要原因分析:</div>' +
                        '<div style="padding:10px;background:#fafafa;border-radius:6px;font-size:13px;color:#333;">' + seg.primary_cause + '</div>' +
                    '</div>' +
                    (causeList ? '<div style="margin-bottom:12px;">' +
                        '<div style="font-size:13px;color:#666;margin-bottom:8px;">潜在影响因素:</div>' +
                        '<ul style="margin:0;padding-left:20px;font-size:13px;">' + causeList + '</ul>' +
                    '</div>' : '') +
                    '<div id="segmentChart' + idx + '" style="height:200px;background:#fafafa;border-radius:6px;"></div>' +
                '</div>';
            });
            
            document.getElementById('lowCopSegmentsContent').innerHTML = html;
            
            // 渲染每个场景的时序图
            segments.forEach((seg, idx) => {
                renderSegmentChart(seg, idx, timeSeriesData);
            });
        }
        
        // 渲染分组对比图表
        function renderGroupComparisonCharts(timeSeriesData) {
            if (!timeSeriesData) return;
            
            // 1. 日夜COP对比
            renderDayNightChart(timeSeriesData.day_night_comparison);
            
            // 2. 拓扑结构COP对比
            renderTopologyChart(timeSeriesData.topology_comparison);
            
            // 3. 控制模式COP对比
            renderCtrlModeChart(timeSeriesData.ctrl_mode_comparison);
        }
        
        // 渲染日夜COP对比图
        function renderDayNightChart(data) {
            const chartDom = document.getElementById('dayNightChart');
            const statsDom = document.getElementById('dayNightStats');
            if (!chartDom || !data) {
                if (chartDom) chartDom.innerHTML = '<div style="display:flex;align-items:center;justify-content:center;height:100%;color:#888;">暂无日夜对比数据</div>';
                return;
            }
            
            const dayData = data.day || {};
            const nightData = data.night || {};
            
            // 统计信息
            const dayBetter = dayData.avg > nightData.avg;
            const diff = Math.abs(dayData.avg - nightData.avg);
            statsDom.innerHTML = 
                '<div style="padding:8px 12px;background:#fff8e1;border-radius:6px;flex:1;text-align:center;">' +
                    '<div style="color:#888;">白天(6-18时)</div>' +
                    '<div style="font-size:18px;font-weight:bold;color:#ff9800;">' + (dayData.avg || 0) + '</div>' +
                    '<div style="font-size:10px;color:#888;">' + (dayData.count || 0) + '条</div>' +
                '</div>' +
                '<div style="padding:8px 12px;background:#e8eaf6;border-radius:6px;flex:1;text-align:center;">' +
                    '<div style="color:#888;">夜间(18-6时)</div>' +
                    '<div style="font-size:18px;font-weight:bold;color:#3f51b5;">' + (nightData.avg || 0) + '</div>' +
                    '<div style="font-size:10px;color:#888;">' + (nightData.count || 0) + '条</div>' +
                '</div>' +
                '<div style="padding:8px 12px;background:#f5f5f5;border-radius:6px;flex:1;text-align:center;">' +
                    '<div style="color:#888;">差异</div>' +
                    '<div style="font-size:14px;font-weight:bold;color:' + (dayBetter ? '#ff9800' : '#3f51b5') + ';">' + (dayBetter ? '白天' : '夜间') + '高' + diff.toFixed(3) + '</div>' +
                '</div>';
            
            const myChart = echarts.init(chartDom);
            const option = {
                tooltip: { trigger: 'axis' },
                legend: { data: ['白天COP', '夜间COP'], top: 5 },
                grid: { left: '10%', right: '5%', bottom: '15%', top: 40 },
                xAxis: { type: 'category', data: Array.from({length: Math.max((dayData.data||[]).length, (nightData.data||[]).length)}, (_, i) => i + 1), name: '序号' },
                yAxis: { type: 'value', name: 'COP', min: function(v) { return Math.floor(v.min * 0.95 * 10) / 10; } },
                series: [
                    { name: '白天COP', type: 'line', data: (dayData.data || []).map(d => d.value), smooth: true, symbol: 'none', lineStyle: { color: '#ff9800' }, areaStyle: { color: 'rgba(255,152,0,0.1)' } },
                    { name: '夜间COP', type: 'line', data: (nightData.data || []).map(d => d.value), smooth: true, symbol: 'none', lineStyle: { color: '#3f51b5' }, areaStyle: { color: 'rgba(63,81,181,0.1)' } }
                ]
            };
            myChart.setOption(option);
            window.addEventListener('resize', () => myChart.resize());
        }
        
        // 渲染拓扑结构COP对比图
        function renderTopologyChart(data) {
            const chartDom = document.getElementById('topologyChart');
            const statsDom = document.getElementById('topologyStats');
            if (!chartDom || !data || Object.keys(data).length === 0) {
                if (chartDom) chartDom.innerHTML = '<div style="display:flex;align-items:center;justify-content:center;height:100%;color:#888;">暂无拓扑结构对比数据</div>';
                return;
            }
            
            const colors = ['#1976d2', '#4caf50', '#ff9800', '#9c27b0', '#00bcd4', '#f44336'];
            const topoKeys = Object.keys(data);
            
            // 统计信息
            let statsHtml = '';
            topoKeys.forEach((topo, i) => {
                const item = data[topo];
                statsHtml += '<div style="padding:6px 10px;background:' + colors[i % colors.length] + '20;border-radius:6px;border-left:3px solid ' + colors[i % colors.length] + ';">' +
                    '<div style="font-size:11px;color:#666;">拓扑' + topo + '</div>' +
                    '<div style="font-weight:bold;">' + item.avg + ' <span style="font-size:10px;color:#888;">(' + item.count + '条)</span></div>' +
                '</div>';
            });
            statsDom.innerHTML = statsHtml;
            
            // 柱状图+折线图
            const myChart = echarts.init(chartDom);
            const option = {
                tooltip: { trigger: 'axis' },
                legend: { data: topoKeys.map(t => '拓扑' + t), top: 5, textStyle: { fontSize: 10 } },
                grid: { left: '10%', right: '5%', bottom: '15%', top: 45 },
                xAxis: { type: 'category', data: topoKeys.map(t => '拓扑' + t) },
                yAxis: { type: 'value', name: '平均COP', min: function(v) { return Math.floor(v.min * 0.9 * 10) / 10; } },
                series: [
                    {
                        name: '平均COP',
                        type: 'bar',
                        data: topoKeys.map((t, i) => ({ value: data[t].avg, itemStyle: { color: colors[i % colors.length] } })),
                        barWidth: '50%',
                        label: { show: true, position: 'top', formatter: '{c}' }
                    }
                ]
            };
            myChart.setOption(option);
            window.addEventListener('resize', () => myChart.resize());
        }
        
        // 渲染控制模式COP对比图
        function renderCtrlModeChart(data) {
            const chartDom = document.getElementById('ctrlModeChart');
            const statsDom = document.getElementById('ctrlModeStats');
            if (!chartDom || !data || Object.keys(data).length === 0) {
                if (chartDom) chartDom.innerHTML = '<div style="display:flex;align-items:center;justify-content:center;height:100%;color:#888;">暂无控制模式对比数据</div>';
                return;
            }
            
            const aiData = data['AI控制(1)'] || {};
            const nonAiData = data['非AI控制(0)'] || {};
            
            const aiAvg = aiData.avg || 0;
            const nonAiAvg = nonAiData.avg || 0;
            const improvement = nonAiAvg > 0 ? ((aiAvg - nonAiAvg) / nonAiAvg * 100) : 0;
            
            // 统计信息
            statsDom.innerHTML = 
                '<div style="padding:8px 12px;background:#e8f5e9;border-radius:6px;flex:1;text-align:center;">' +
                    '<div style="color:#888;">AI控制</div>' +
                    '<div style="font-size:18px;font-weight:bold;color:#4caf50;">' + aiAvg + '</div>' +
                    '<div style="font-size:10px;color:#888;">' + (aiData.count || 0) + '条</div>' +
                '</div>' +
                '<div style="padding:8px 12px;background:#fafafa;border-radius:6px;flex:1;text-align:center;">' +
                    '<div style="color:#888;">非AI控制</div>' +
                    '<div style="font-size:18px;font-weight:bold;color:#757575;">' + nonAiAvg + '</div>' +
                    '<div style="font-size:10px;color:#888;">' + (nonAiData.count || 0) + '条</div>' +
                '</div>' +
                '<div style="padding:8px 12px;background:' + (improvement >= 0 ? '#e8f5e9' : '#ffebee') + ';border-radius:6px;flex:1;text-align:center;">' +
                    '<div style="color:#888;">AI提升</div>' +
                    '<div style="font-size:16px;font-weight:bold;color:' + (improvement >= 0 ? '#4caf50' : '#f44336') + ';">' + (improvement >= 0 ? '+' : '') + improvement.toFixed(1) + '%</div>' +
                '</div>';
            
            const myChart = echarts.init(chartDom);
            const allData = [];
            const series = [];
            
            if (aiData.data && aiData.data.length > 0) {
                series.push({ name: 'AI控制', type: 'line', data: aiData.data.map(d => d.value), smooth: true, symbol: 'none', lineStyle: { color: '#4caf50', width: 2 }, areaStyle: { color: 'rgba(76,175,80,0.15)' } });
            }
            if (nonAiData.data && nonAiData.data.length > 0) {
                series.push({ name: '非AI控制', type: 'line', data: nonAiData.data.map(d => d.value), smooth: true, symbol: 'none', lineStyle: { color: '#9e9e9e', width: 2 }, areaStyle: { color: 'rgba(158,158,158,0.1)' } });
            }
            
            const maxLen = Math.max((aiData.data || []).length, (nonAiData.data || []).length);
            
            const option = {
                tooltip: { trigger: 'axis' },
                legend: { data: ['AI控制', '非AI控制'], top: 5 },
                grid: { left: '10%', right: '5%', bottom: '15%', top: 40 },
                xAxis: { type: 'category', data: Array.from({length: maxLen}, (_, i) => i + 1), name: '序号' },
                yAxis: { type: 'value', name: 'COP', min: function(v) { return Math.floor(v.min * 0.95 * 10) / 10; } },
                series: series
            };
            myChart.setOption(option);
            window.addEventListener('resize', () => myChart.resize());
        }
        
        // 渲染单个COP过低场景的时序图
        function renderSegmentChart(segment, idx, timeSeriesData) {
            const chartDom = document.getElementById('segmentChart' + idx);
            if (!chartDom) return;
            
            const myChart = echarts.init(chartDom);
            
            const copData = segment.cop_data || [];
            const timestamps = copData.map(d => d.timestamp ? d.timestamp.substring(11, 16) : '');
            const copValues = copData.map(d => d.value);
            
            // 收集参数数据
            const paramSeries = [];
            const yAxisConfig = [{ type: 'value', name: 'COP', position: 'left' }];
            const legendData = ['COP'];
            const colors = ['#f44336', '#1976d2', '#4caf50', '#ff9800', '#9c27b0', '#00bcd4'];
            
            (segment.param_analysis || []).slice(0, 3).forEach((param, pIdx) => {
                if (param.data && param.data.length > 0) {
                    legendData.push(param.name);
                    paramSeries.push({
                        name: param.name,
                        type: 'line',
                        yAxisIndex: pIdx + 1,
                        data: param.data.map(d => d.value),
                        smooth: true,
                        symbol: 'none',
                        lineStyle: { width: 1.5, color: colors[(pIdx + 1) % colors.length] }
                    });
                    yAxisConfig.push({
                        type: 'value',
                        name: param.name + '(' + param.unit + ')',
                        position: pIdx % 2 === 0 ? 'right' : 'right',
                        offset: pIdx * 60,
                        axisLine: { lineStyle: { color: colors[(pIdx + 1) % colors.length] } },
                        axisLabel: { fontSize: 10 },
                        splitLine: { show: false }
                    });
                }
            });
            
            const option = {
                tooltip: { trigger: 'axis' },
                legend: { data: legendData, top: 5, textStyle: { fontSize: 10 } },
                grid: { left: '8%', right: paramSeries.length > 1 ? '20%' : '10%', bottom: '15%', top: 40 },
                xAxis: { type: 'category', data: timestamps, axisLabel: { fontSize: 9 } },
                yAxis: yAxisConfig,
                series: [
                    {
                        name: 'COP',
                        type: 'line',
                        data: copValues,
                        smooth: true,
                        symbol: 'circle',
                        symbolSize: 4,
                        lineStyle: { width: 2, color: '#f44336' },
                        itemStyle: { color: '#f44336' }
                    },
                    ...paramSeries
                ]
            };
            
            myChart.setOption(option);
        }
        
        // 过程运维分析结果展示
        function showOperationResults(data) {
            loading.classList.remove('show');
            document.getElementById('operationSection').classList.add('show');
            
            const trendIcon = data.cop_trend === 'up' ? '📈' : (data.cop_trend === 'down' ? '📉' : '➡️');
            const trendClass = data.cop_trend === 'up' ? 'up' : (data.cop_trend === 'down' ? 'down' : 'stable');
            const trendText = data.cop_trend === 'up' ? '上升趋势' : (data.cop_trend === 'down' ? '下降趋势' : '保持稳定');
            
            let equipmentHtml = '';
            if (data.equipment_status) {
                for (const [category, devices] of Object.entries(data.equipment_status)) {
                    const categoryName = category === 'chillers' ? '冷机' : 
                                         (category === 'pumps' ? '水泵' : '冷却塔');
                    let deviceItems = '';
                    for (const [deviceId, status] of Object.entries(devices)) {
                        const percent = status.running_percent || 0;
                        deviceItems += `
                            <div class="status-item">
                                <span style="font-size:13px;">${deviceId}</span>
                                <div style="display:flex;align-items:center;gap:10px;">
                                    <div class="status-bar">
                                        <div class="status-bar-fill" style="width:${percent}%"></div>
                                    </div>
                                    <span style="font-size:12px;color:#666;">${percent}%</span>
                                </div>
                            </div>
                        `;
                    }
                    equipmentHtml += `
                        <div class="equipment-status">
                            <h4>${categoryName}运行率</h4>
                            ${deviceItems}
                        </div>
                    `;
                }
            }
            
            const html = `
                <div class="operation-grid">
                    <div>
                        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:15px;margin-bottom:20px;">
                            <div class="presales-card">
                                <div class="value">${data.current_cop.toFixed(2)}</div>
                                <div class="label">当前COP</div>
                            </div>
                            <div class="presales-card">
                                <div class="value trend-indicator ${trendClass}">${trendIcon} ${trendText}</div>
                                <div class="label">COP趋势</div>
                            </div>
                            <div class="presales-card">
                                <div class="value">${data.running_hours.toFixed(1)}h</div>
                                <div class="label">分析时段</div>
                            </div>
                        </div>
                        
                        <h4 style="font-size:14px;color:#666;margin-bottom:15px;">🔧 设备运行状态</h4>
                        ${equipmentHtml}
                        
                        <h4 style="font-size:14px;color:#666;margin:20px 0 15px;">💡 运维建议</h4>
                        <ul class="recommendation-list">
                            ${data.maintenance_suggestions.map(s => `<li>${s}</li>`).join('')}
                        </ul>
                    </div>
                    
                    <div>
                        <h4 style="font-size:14px;color:#666;margin-bottom:15px;">⚠️ 异常检测 (${data.anomalies.length})</h4>
                        <div style="max-height:400px;overflow-y:auto;">
                            ${data.anomalies.length > 0 ? data.anomalies.map(a => `
                                <div class="anomaly-item">
                                    <div class="type">${a.type}</div>
                                    <div class="desc">${a.description}</div>
                                    ${a.timestamp ? `<div style="font-size:11px;color:#888;margin-top:4px;">${a.timestamp}</div>` : ''}
                                </div>
                            `).join('') : '<p style="color:#666;font-size:13px;">未检测到异常</p>'}
                        </div>
                        
                        ${data.analysis_period && data.analysis_period.start ? `
                        <div style="margin-top:20px;padding:15px;background:#f8f9fa;border-radius:8px;">
                            <h4 style="font-size:13px;color:#666;margin-bottom:10px;">📅 分析周期</h4>
                            <div style="font-size:12px;color:#555;">
                                开始: ${data.analysis_period.start}<br>
                                结束: ${data.analysis_period.end}
                            </div>
                        </div>
                        ` : ''}
                    </div>
                </div>
            `;
            
            document.getElementById('operationContent').innerHTML = html;
        }
        
        // 渲染相关采集参数值
        function renderRelatedParams(params) {
            if (!params || params.length === 0) return '';
            
            return '<div style="margin-top:20px;">' +
                '<h4 style="font-size:14px;color:#333;margin-bottom:12px;">📊 相关采集参数值</h4>' +
                '<div style="display:grid;grid-template-columns:repeat(auto-fill, minmax(200px, 1fr));gap:10px;">' +
                params.map(p => {
                    return '<div style="padding:12px;background:#f0f7ff;border-radius:8px;border-left:3px solid #1976d2;">' +
                        '<div style="font-weight:600;color:#1976d2;margin-bottom:6px;">' + p.param_name + '</div>' +
                        '<div style="font-size:20px;font-weight:bold;color:#333;">' + p.avg_value + ' <span style="font-size:12px;color:#666;">' + p.unit + '</span></div>' +
                        '<div style="font-size:11px;color:#888;margin-top:4px;">范围: ' + p.min_value + ' ~ ' + p.max_value + ' ' + p.unit + '</div>' +
                    '</div>';
                }).join('') +
                '</div>' +
            '</div>';
        }
        
        // 渲染控制动作建议
        function renderControlSuggestions(suggestions) {
            if (!suggestions || suggestions.length === 0) return '';
            
            return '<div style="margin-top:20px;">' +
                '<h4 style="font-size:14px;color:#333;margin-bottom:12px;">🎯 控制动作建议</h4>' +
                '<div style="display:grid;grid-template-columns:repeat(auto-fill, minmax(320px, 1fr));gap:12px;">' +
                suggestions.map(s => {
                    const dirColor = s.adjustment_direction === '上调' ? '#4caf50' : (s.adjustment_direction === '下调' ? '#f44336' : '#9e9e9e');
                    const dirIcon = s.adjustment_direction === '上调' ? '↑' : (s.adjustment_direction === '下调' ? '↓' : '→');
                    const arrowStyle = 'display:inline-flex;align-items:center;justify-content:center;width:28px;height:28px;border-radius:50%;background:' + dirColor + ';color:#fff;font-size:16px;font-weight:bold;';
                    
                    return '<div style="padding:15px;background:#fff;border-radius:10px;box-shadow:0 2px 8px rgba(0,0,0,0.1);border-left:4px solid ' + dirColor + ';">' +
                        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">' +
                            '<span style="font-weight:600;color:#333;font-size:13px;">' + s.control_param_name + '</span>' +
                            '<span style="' + arrowStyle + '">' + dirIcon + '</span>' +
                        '</div>' +
                        '<div style="display:flex;align-items:center;gap:15px;margin-bottom:10px;">' +
                            '<div style="text-align:center;flex:1;">' +
                                '<div style="font-size:11px;color:#888;">当前值</div>' +
                                '<div style="font-size:18px;font-weight:600;color:#666;">' + s.current_value + ' ' + s.unit + '</div>' +
                            '</div>' +
                            '<div style="font-size:20px;color:' + dirColor + ';">→</div>' +
                            '<div style="text-align:center;flex:1;">' +
                                '<div style="font-size:11px;color:#888;">建议值</div>' +
                                '<div style="font-size:18px;font-weight:bold;color:' + dirColor + ';">' + s.suggested_value + ' ' + s.unit + '</div>' +
                            '</div>' +
                        '</div>' +
                        '<div style="font-size:12px;color:#666;background:#f8f9fa;padding:8px;border-radius:6px;">' +
                            '<strong style="color:' + dirColor + ';">' + s.adjustment_direction + ' ' + Math.abs(s.adjustment_amount).toFixed(2) + ' ' + s.unit + '</strong>' +
                            '<br/>' + s.reason +
                        '</div>' +
                    '</div>';
                }).join('') +
                '</div>' +
            '</div>';
        }
        
        // 渲染分段关键影响因素
        function renderSegmentFactors(segments) {
            if (!segments || segments.length === 0) return '<div style="color:#888;font-size:12px;">暂无影响因素数据</div>';
            
            // 收集所有分段的影响因素
            let allFactors = [];
            segments.forEach((seg, segIdx) => {
                if (seg.influence_factors && seg.influence_factors.length > 0) {
                    seg.influence_factors.forEach(f => {
                        allFactors.push({...f, segment_id: seg.segment_id || segIdx + 1});
                    });
                }
            });
            
            if (allFactors.length === 0) {
                return '<div style="color:#888;font-size:12px;">该异常时段内未检测到明显的影响因素变化</div>';
            }
            
            // 按变化幅度排序
            allFactors.sort((a, b) => Math.abs(b.change_percent || 0) - Math.abs(a.change_percent || 0));
            
            // 去重：同一因素只显示变化最大的
            const factorMap = {};
            allFactors.forEach(f => {
                if (!factorMap[f.factor_name] || Math.abs(f.change_percent) > Math.abs(factorMap[f.factor_name].change_percent)) {
                    factorMap[f.factor_name] = f;
                }
            });
            
            const uniqueFactors = Object.values(factorMap).slice(0, 6);
            
            if (uniqueFactors.length === 0) {
                return '<div style="color:#888;font-size:12px;">该异常时段内未检测到明显的影响因素变化</div>';
            }
            
            return '<div style="display:grid;grid-template-columns:repeat(auto-fill, minmax(280px, 1fr));gap:10px;">' +
                uniqueFactors.map(f => {
                    const dirColor = f.change_direction === '上升' ? '#f44336' : (f.change_direction === '下降' ? '#4caf50' : '#9e9e9e');
                    const dirIcon = f.change_direction === '上升' ? '↑' : (f.change_direction === '下降' ? '↓' : '→');
                    const changePct = f.change_percent || 0;
                    const barWidth = Math.min(Math.abs(changePct) * 2, 100);
                    
                    return '<div style="padding:12px;background:#f8f9fa;border-radius:8px;border-left:3px solid ' + dirColor + ';">' +
                        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">' +
                            '<span style="font-weight:600;color:#333;">' + f.factor_name + '</span>' +
                            '<span style="font-size:18px;color:' + dirColor + ';">' + dirIcon + ' ' + (changePct >= 0 ? '+' : '') + changePct.toFixed(1) + '%</span>' +
                        '</div>' +
                        '<div style="font-size:12px;color:#666;margin-bottom:6px;">' +
                            '起始值: <strong>' + f.start_value + '</strong> → 结束值: <strong>' + f.end_value + '</strong>' +
                            ' (变化: ' + (f.change_amount >= 0 ? '+' : '') + f.change_amount + ')' +
                        '</div>' +
                        '<div style="height:4px;background:#e0e0e0;border-radius:2px;margin-bottom:6px;">' +
                            '<div style="height:100%;width:' + barWidth + '%;background:' + dirColor + ';border-radius:2px;"></div>' +
                        '</div>' +
                        (f.impact_note ? '<div style="font-size:11px;color:#888;font-style:italic;">' + f.impact_note + '</div>' : '') +
                    '</div>';
                }).join('') +
            '</div>';
        }
        
        // 显示异常时间分段详情
        function showAnomalyDetail(idx) {
            const anomaly = window.anomalyData[idx];
            if (!anomaly) return;
            
            const typeNames = {
                'pressure_abnormal': '压力异常',
                'temp_abnormal': '温度异常',
                'low_cop': 'COP过低',
                'high_energy': '能耗过高',
                'cop_volatility': 'COP波动剧烈',
                'oversize_operation': '大马拉小车',
                'undersize_operation': '小马拉大车',
                'large_flow_small_diff': '大流量小温差'
            };
            
            document.getElementById('anomalyDetailTitle').textContent = 
                (typeNames[anomaly.anomaly_type] || anomaly.anomaly_type) + ' - ' + anomaly.parameter_name;
            
            const segments = anomaly.time_segments || [];
            
            let content = `
                <div style="margin-bottom:20px;padding:15px;background:#f8f9fa;border-radius:10px;">
                    <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:15px;text-align:center;">
                        <div>
                            <div style="font-size:24px;font-weight:bold;color:#1976d2;">${segments.length}</div>
                            <div style="font-size:12px;color:#666;">时间分段数</div>
                        </div>
                        <div>
                            <div style="font-size:24px;font-weight:bold;color:#f44336;">${anomaly.duration_minutes.toFixed(0)} 分钟</div>
                            <div style="font-size:12px;color:#666;">总持续时长</div>
                        </div>
                        <div>
                            <div style="font-size:24px;font-weight:bold;color:#ff9800;">${anomaly.avg_value}</div>
                            <div style="font-size:12px;color:#666;">异常期间均值</div>
                        </div>
                        <div>
                            <div style="font-size:14px;font-weight:500;color:#666;padding-top:5px;">${anomaly.expected_range}</div>
                            <div style="font-size:12px;color:#666;">正常范围</div>
                        </div>
                    </div>
                </div>
                
                <h4 style="font-size:14px;color:#333;margin-bottom:15px;">📋 时间分段队列（含COP对比）</h4>
                <div style="max-height:300px;overflow-y:auto;margin-bottom:20px;">
                    <table style="width:100%;border-collapse:collapse;font-size:12px;">
                        <thead style="background:#f5f5f5;position:sticky;top:0;">
                            <tr>
                                <th style="padding:8px;text-align:center;border-bottom:2px solid #ddd;">#</th>
                                <th style="padding:8px;text-align:left;border-bottom:2px solid #ddd;">开始时间</th>
                                <th style="padding:8px;text-align:left;border-bottom:2px solid #ddd;">结束时间</th>
                                <th style="padding:8px;text-align:right;border-bottom:2px solid #ddd;">持续</th>
                                <th style="padding:8px;text-align:right;border-bottom:2px solid #ddd;">异常均值</th>
                                <th style="padding:8px;text-align:right;border-bottom:2px solid #ddd;background:#e3f2fd;">分段COP</th>
                                <th style="padding:8px;text-align:right;border-bottom:2px solid #ddd;background:#e3f2fd;">基线COP</th>
                                <th style="padding:8px;text-align:right;border-bottom:2px solid #ddd;background:#e3f2fd;">COP偏差</th>
                            </tr>
                        </thead>
                        <tbody>
                            ${segments.map((seg, i) => {
                                const startStr = seg.start_time ? seg.start_time.replace('T', ' ').substring(0, 19) : '-';
                                const endStr = seg.end_time ? seg.end_time.replace('T', ' ').substring(0, 19) : '-';
                                const copDiff = seg.cop_diff_from_baseline || 0;
                                const copDiffColor = copDiff >= 0 ? '#4caf50' : '#f44336';
                                const copDiffSign = copDiff >= 0 ? '+' : '';
                                const segCop = seg.segment_cop_avg || 0;
                                const baseCop = seg.baseline_cop || 0;
                                return '<tr style="border-bottom:1px solid #eee;">' +
                                    '<td style="padding:6px 8px;text-align:center;color:#999;">' + (seg.segment_id || i+1) + '</td>' +
                                    '<td style="padding:6px 8px;font-family:monospace;font-size:11px;">' + startStr + '</td>' +
                                    '<td style="padding:6px 8px;font-family:monospace;font-size:11px;">' + endStr + '</td>' +
                                    '<td style="padding:6px 8px;text-align:right;">' + (seg.duration_minutes || 0).toFixed(0) + ' 分钟</td>' +
                                    '<td style="padding:6px 8px;text-align:right;font-weight:600;color:#f44336;">' + (seg.avg_value || 0).toFixed(2) + '</td>' +
                                    '<td style="padding:6px 8px;text-align:right;background:#f5faff;font-weight:600;color:#1976d2;">' + (segCop > 0 ? segCop.toFixed(3) : '-') + '</td>' +
                                    '<td style="padding:6px 8px;text-align:right;background:#f5faff;color:#666;">' + (baseCop > 0 ? baseCop.toFixed(3) : '-') + '</td>' +
                                    '<td style="padding:6px 8px;text-align:right;background:#f5faff;font-weight:600;color:' + copDiffColor + ';">' + (segCop > 0 ? copDiffSign + copDiff.toFixed(1) + '%' : '-') + '</td>' +
                                '</tr>';
                            }).join('')}
                        </tbody>
                    </table>
                </div>
                
                <div style="margin-bottom:15px;padding:12px;background:#e3f2fd;border-radius:8px;font-size:12px;">
                    <strong style="color:#1565c0;">📊 COP对比说明：</strong>
                    <span style="color:#666;">分段COP为该异常时段内的系统COP均值，基线COP为整个数据集的COP均值。COP偏差展示该异常时段相对基线的效率损失。</span>
                </div>
                
                <h4 style="font-size:14px;color:#333;margin-bottom:15px;">🔍 关键影响因素分析</h4>
                <div id="segmentFactorsContainer" style="max-height:200px;overflow-y:auto;margin-bottom:15px;">
                    ${renderSegmentFactors(segments)}
                </div>
                
                <h4 style="font-size:14px;color:#333;margin-bottom:15px;">📊 分段时间轴</h4>
                <div id="anomalyTimelineChart" style="width:100%;height:180px;"></div>
                
                <h4 style="font-size:14px;color:#333;margin:20px 0 15px 0;">📈 完整时间线COP分布（高亮异常时段）</h4>
                <div id="fullTimelineChart" style="width:100%;height:250px;"></div>
                
                ${renderRelatedParams(anomaly.related_params)}
                
                ${renderControlSuggestions(anomaly.control_suggestions)}
                
                <div style="margin-top:15px;padding:12px;background:#fff3e0;border-radius:8px;font-size:13px;color:#e65100;">
                    <strong>影响说明：</strong>${anomaly.impact_description || '-'}
                </div>
            `;
            
            document.getElementById('anomalyDetailContent').innerHTML = content;
            document.getElementById('anomalyDetailModal').style.display = 'block';
            
            // 渲染时间轴图表
            setTimeout(() => {
                renderAnomalyTimeline(segments, anomaly);
                renderFullTimelineWithHighlight(anomaly);
            }, 100);
        }
        
        function renderAnomalyTimeline(segments, anomaly) {
            const chartDom = document.getElementById('anomalyTimelineChart');
            if (!chartDom || typeof echarts === 'undefined') return;
            
            const chart = echarts.init(chartDom);
            
            // 准备数据
            const categories = segments.map((s, i) => '分段' + (i + 1));
            const startTimes = [];
            const durations = [];
            const avgValues = [];
            
            segments.forEach(seg => {
                startTimes.push(seg.start_time ? seg.start_time.replace('T', ' ').substring(11, 16) : '');
                durations.push(seg.duration_minutes || 0);
                avgValues.push(seg.avg_value || 0);
            });
            
            const option = {
                tooltip: {
                    trigger: 'axis',
                    formatter: function(params) {
                        const idx = params[0].dataIndex;
                        const seg = segments[idx];
                        return '分段 ' + (idx + 1) + '<br/>' +
                            '开始: ' + (seg.start_time || '').replace('T', ' ').substring(0, 19) + '<br/>' +
                            '结束: ' + (seg.end_time || '').replace('T', ' ').substring(0, 19) + '<br/>' +
                            '持续: ' + (seg.duration_minutes || 0).toFixed(0) + ' 分钟<br/>' +
                            '均值: ' + (seg.avg_value || 0).toFixed(2);
                    }
                },
                grid: { left: '3%', right: '4%', bottom: '3%', top: '10%', containLabel: true },
                xAxis: {
                    type: 'category',
                    data: categories,
                    axisLabel: { fontSize: 11 }
                },
                yAxis: [
                    { type: 'value', name: '持续时间(分)', position: 'left', axisLabel: { fontSize: 10 } },
                    { type: 'value', name: '异常值', position: 'right', axisLabel: { fontSize: 10 } }
                ],
                series: [
                    {
                        name: '持续时间',
                        type: 'bar',
                        data: durations,
                        itemStyle: { color: '#42a5f5' },
                        barWidth: '40%'
                    },
                    {
                        name: '异常均值',
                        type: 'line',
                        yAxisIndex: 1,
                        data: avgValues,
                        symbol: 'circle',
                        symbolSize: 8,
                        lineStyle: { color: '#f44336', width: 2 },
                        itemStyle: { color: '#f44336' }
                    }
                ]
            };
            
            chart.setOption(option);
        }
        
        // 渲染完整时间线图表（高亮异常时段）
        function renderFullTimelineWithHighlight(anomaly) {
            const chartDom = document.getElementById('fullTimelineChart');
            if (!chartDom || typeof echarts === 'undefined') return;
            
            const timeSeries = window.timeSeriesData;
            if (!timeSeries || !timeSeries.cop || !timeSeries.cop.data) {
                chartDom.innerHTML = '<div style="color:#888;text-align:center;padding:40px;">暂无完整时序数据</div>';
                return;
            }
            
            const copData = timeSeries.cop.data;
            const baselineCop = timeSeries.cop.baseline || 3;
            const segments = anomaly.time_segments || [];
            const suggestions = anomaly.control_suggestions || [];
            const relatedParams = anomaly.related_params || [];
            
            const chart = echarts.init(chartDom);
            
            // 准备数据
            const xData = copData.map(p => p.timestamp ? p.timestamp.replace('T', ' ').substring(5, 16) : '');
            const yData = copData.map(p => p.value || 0);
            const fullTimestamps = copData.map(p => p.timestamp || '');
            
            // 构建高亮区域标记
            const markAreas = [];
            segments.forEach((seg, idx) => {
                if (seg.start_time && seg.end_time) {
                    const startIdx = fullTimestamps.findIndex(t => t >= seg.start_time);
                    const endIdx = fullTimestamps.findIndex(t => t >= seg.end_time);
                    
                    if (startIdx >= 0) {
                        markAreas.push([
                            { 
                                xAxis: xData[startIdx] || '',
                                itemStyle: { color: 'rgba(244, 67, 54, 0.25)' }
                            },
                            { 
                                xAxis: xData[endIdx >= 0 ? endIdx : Math.min(startIdx + 5, xData.length - 1)] || ''
                            }
                        ]);
                    }
                }
            });
            
            // 构建异常点标记
            const markPoints = [];
            segments.forEach((seg, idx) => {
                if (seg.start_time) {
                    const startIdx = fullTimestamps.findIndex(t => t >= seg.start_time);
                    if (startIdx >= 0 && startIdx < yData.length) {
                        markPoints.push({
                            coord: [xData[startIdx], yData[startIdx]],
                            value: (idx + 1),
                            itemStyle: { color: '#f44336' },
                            label: { color: '#fff', fontSize: 10 }
                        });
                    }
                }
            });
            
            // 问题类型
            const typeNames = {
                'pressure_abnormal': '压力异常', 'temp_abnormal': '温度异常',
                'low_cop': 'COP过低', 'high_energy': '能耗过高',
                'cop_volatility': 'COP波动剧烈', 'oversize_operation': '大马拉小车',
                'undersize_operation': '小马拉大车', 'large_flow_small_diff': '大流量小温差'
            };
            const problemType = typeNames[anomaly.anomaly_type] || anomaly.anomaly_type;
            
            // 计算预估优化效果
            const avgCopDiff = segments.length > 0 ? 
                segments.reduce((sum, s) => sum + Math.abs(s.cop_diff_from_baseline || 0), 0) / segments.length : 0;
            const estimatedCopImprovement = Math.min(avgCopDiff * 0.6, 15); // 预估可改善60%的差距，最多15%
            const predictedCop = baselineCop * (1 + estimatedCopImprovement / 100);
            
            // 计算节能电量(kWh)
            // 异常时段总时长(小时)
            const totalAnomalyHours = segments.reduce((sum, s) => sum + (s.duration_minutes || 0), 0) / 60;
            // 从相关参数中获取冷负荷，如果没有则使用默认值
            let avgCoolingLoad = 500; // 默认500kW
            relatedParams.forEach(p => {
                if (p.param_id === 'total_cooling' || p.param_name.includes('冷负荷')) {
                    avgCoolingLoad = p.avg_value || 500;
                }
            });
            // 异常时段平均功率 = 冷负荷 / 异常时段COP
            const avgAnomalyCop = segments.length > 0 ? 
                segments.reduce((sum, s) => sum + (s.segment_cop_avg || baselineCop * 0.8), 0) / segments.length : baselineCop * 0.8;
            const avgPower = avgCoolingLoad / avgAnomalyCop;
            // 异常时段总能耗
            const totalAnomalyEnergy = avgPower * totalAnomalyHours;
            // COP提升后的节能量 = 原能耗 - 新能耗 = 原能耗 × (1 - 原COP/新COP)
            const newCop = avgAnomalyCop * (1 + estimatedCopImprovement / 100);
            const estimatedEnergySavingKwh = totalAnomalyEnergy * (1 - avgAnomalyCop / newCop);
            // 年化节能量（按数据周期比例推算）
            const dataHours = copData.length * 5 / 60; // 假设5分钟间隔
            const annualScale = 8760 / Math.max(dataHours, 1);
            const annualEnergySavingKwh = estimatedEnergySavingKwh * annualScale;
            
            const option = {
                tooltip: {
                    trigger: 'axis',
                    backgroundColor: 'rgba(255,255,255,0.95)',
                    borderColor: '#ddd',
                    borderWidth: 1,
                    textStyle: { color: '#333' },
                    formatter: function(params) {
                        const idx = params[0].dataIndex;
                        const ts = fullTimestamps[idx] || '';
                        const cop = yData[idx] || 0;
                        
                        // 检查是否在异常时段内
                        let inAnomaly = false;
                        let segInfo = null;
                        let segIdx = -1;
                        segments.forEach((seg, i) => {
                            if (ts >= seg.start_time && ts <= seg.end_time) {
                                inAnomaly = true;
                                segInfo = seg;
                                segIdx = i;
                            }
                        });
                        
                        let html = '<div style="font-weight:600;margin-bottom:5px;">' + ts.replace('T', ' ').substring(0, 19) + '</div>';
                        html += '<div style="display:flex;justify-content:space-between;"><span>系统COP:</span><strong style="color:#1976d2;">' + cop.toFixed(3) + '</strong></div>';
                        html += '<div style="display:flex;justify-content:space-between;"><span>基线COP:</span><span>' + baselineCop.toFixed(3) + '</span></div>';
                        
                        if (inAnomaly && segInfo) {
                            html += '<div style="margin-top:8px;padding-top:8px;border-top:1px solid #eee;">';
                            html += '<div style="color:#f44336;font-weight:600;">⚠️ 异常时段 #' + (segIdx + 1) + '</div>';
                            html += '<div style="margin-top:5px;"><strong>问题类型:</strong> ' + problemType + '</div>';
                            
                            // 显示判定的异常参数和依据
                            html += '<div style="margin-top:8px;padding:8px;background:#ffebee;border-radius:5px;border-left:3px solid #f44336;">';
                            html += '<div style="font-weight:600;color:#c62828;margin-bottom:6px;">🔍 异常判定依据</div>';
                            
                            // 判定参数
                            html += '<div style="font-size:12px;"><strong>判定参数:</strong> ' + (anomaly.parameter_name || anomaly.parameter || '-') + '</div>';
                            
                            // 根据异常类型显示不同的判定值
                            let displayValue = segInfo.avg_value || anomaly.avg_value || 0;
                            let valueUnit = '';
                            let valueDesc = '实际值';
                            
                            if (anomaly.anomaly_type === 'cop_volatility') {
                                valueDesc = '波动系数CV';
                                valueUnit = '%';
                            } else if (anomaly.anomaly_type === 'oversize_operation') {
                                valueDesc = '平均负载率';
                                valueUnit = '%';
                            } else if (anomaly.anomaly_type === 'undersize_operation') {
                                valueDesc = '平均负载率';
                                valueUnit = '%';
                            } else if (anomaly.anomaly_type === 'large_flow_small_diff') {
                                valueDesc = '冷冻水温差';
                                valueUnit = '°C';
                            } else if (anomaly.anomaly_type === 'low_cop') {
                                valueDesc = 'COP值';
                                valueUnit = '';
                            }
                            
                            html += '<div style="font-size:12px;margin-top:3px;"><strong>' + valueDesc + ':</strong> ' + 
                                    '<span style="color:#f44336;font-weight:600;font-size:14px;">' + displayValue.toFixed(2) + valueUnit + '</span></div>';
                            html += '<div style="font-size:12px;margin-top:3px;"><strong>正常范围:</strong> ' + 
                                    '<span style="color:#4caf50;">' + (anomaly.expected_range || '-') + '</span></div>';
                            
                            // 影响说明
                            if (anomaly.impact_description) {
                                html += '<div style="font-size:11px;color:#666;margin-top:6px;padding-top:6px;border-top:1px dashed #ffcdd2;font-style:italic;">💡 ' + anomaly.impact_description + '</div>';
                            }
                            html += '</div>';
                            
                            html += '<div style="margin-top:8px;"><strong>时段COP:</strong> ' + (segInfo.segment_cop_avg || 0).toFixed(3) + 
                                    ' <span style="color:' + (segInfo.cop_diff_from_baseline >= 0 ? '#4caf50' : '#f44336') + ';">(' + 
                                    (segInfo.cop_diff_from_baseline >= 0 ? '+' : '') + (segInfo.cop_diff_from_baseline || 0).toFixed(1) + '%)</span></div>';
                            
                            // 显示相关采集参数值
                            if (relatedParams.length > 0) {
                                html += '<div style="margin-top:8px;padding-top:5px;border-top:1px dashed #ddd;"><strong>相关参数:</strong></div>';
                                relatedParams.slice(0, 3).forEach(p => {
                                    html += '<div style="font-size:11px;color:#666;">• ' + p.param_name + ': ' + p.avg_value + ' ' + p.unit + 
                                            ' <span style="color:#888;">(范围: ' + p.min_value + '~' + p.max_value + ')</span></div>';
                                });
                            }
                            
                            // 显示优化建议
                            if (suggestions.length > 0) {
                                html += '<div style="margin-top:8px;padding-top:5px;border-top:1px dashed #ddd;color:#1976d2;"><strong>优化建议:</strong></div>';
                                suggestions.slice(0, 2).forEach(s => {
                                    const dirIcon = s.adjustment_direction === '上调' ? '↑' : '↓';
                                    html += '<div style="font-size:11px;">• ' + s.control_param_name + ': <strong>' + dirIcon + '</strong> ';
                                    html += s.current_value + '→' + s.suggested_value + ' ' + s.unit + '</div>';
                                });
                            }
                            
                            // 预估改善效果
                            html += '<div style="margin-top:8px;padding:8px;background:#e8f5e9;border-radius:5px;">';
                            html += '<div style="color:#2e7d32;font-weight:600;">预估优化效果:</div>';
                            html += '<div style="font-size:11px;">COP提升: +' + estimatedCopImprovement.toFixed(1) + '%</div>';
                            html += '<div style="font-size:11px;">预测COP: ' + predictedCop.toFixed(3) + '</div>';
                            html += '<div style="font-size:11px;">异常时段节能: ' + estimatedEnergySavingKwh.toFixed(1) + ' kWh</div>';
                            html += '<div style="font-size:11px;">年化节能: ' + (annualEnergySavingKwh/1000).toFixed(2) + ' MWh</div>';
                            html += '</div>';
                        }
                        
                        return html;
                    }
                },
                grid: { left: '3%', right: '4%', bottom: '18%', top: '12%', containLabel: true },
                dataZoom: [
                    { type: 'inside', start: 0, end: 100 },
                    { type: 'slider', start: 0, end: 100, height: 20, bottom: 5 }
                ],
                xAxis: {
                    type: 'category',
                    data: xData,
                    axisLabel: { fontSize: 10, rotate: 30, interval: Math.floor(xData.length / 12) }
                },
                yAxis: {
                    type: 'value',
                    name: 'COP',
                    axisLabel: { fontSize: 10 },
                    min: function(value) { return Math.max(0, value.min - 0.3); }
                },
                series: [{
                    name: '系统COP',
                    type: 'line',
                    data: yData,
                    smooth: true,
                    symbol: 'none',
                    lineStyle: { color: '#1976d2', width: 2 },
                    areaStyle: { 
                        color: {
                            type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
                            colorStops: [
                                { offset: 0, color: 'rgba(25, 118, 210, 0.3)' },
                                { offset: 1, color: 'rgba(25, 118, 210, 0.05)' }
                            ]
                        }
                    },
                    markArea: {
                        silent: false,
                        data: markAreas
                    },
                    markPoint: {
                        symbol: 'pin',
                        symbolSize: 35,
                        data: markPoints
                    },
                    markLine: {
                        silent: true,
                        symbol: 'none',
                        lineStyle: { color: '#ff9800', type: 'dashed', width: 1 },
                        data: [
                            { yAxis: baselineCop, label: { formatter: '基线COP: ' + baselineCop.toFixed(2), position: 'end', fontSize: 10 } }
                        ]
                    }
                }]
            };
            
            chart.setOption(option);
            
            // 添加信息面板
            const infoPanel = document.createElement('div');
            infoPanel.style.cssText = 'display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin-top:15px;padding:15px;background:#f8f9fa;border-radius:10px;';
            infoPanel.innerHTML = 
                '<div style="text-align:center;padding:10px;background:#fff;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1);">' +
                    '<div style="font-size:11px;color:#888;">问题类型</div>' +
                    '<div style="font-size:13px;font-weight:600;color:#f44336;">' + problemType + '</div>' +
                '</div>' +
                '<div style="text-align:center;padding:10px;background:#fff;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1);">' +
                    '<div style="font-size:11px;color:#888;">异常时长</div>' +
                    '<div style="font-size:13px;font-weight:600;color:#1976d2;">' + totalAnomalyHours.toFixed(1) + ' 小时</div>' +
                '</div>' +
                '<div style="text-align:center;padding:10px;background:#e8f5e9;border-radius:8px;">' +
                    '<div style="font-size:11px;color:#666;">预估COP提升</div>' +
                    '<div style="font-size:13px;font-weight:bold;color:#2e7d32;">+' + estimatedCopImprovement.toFixed(1) + '%</div>' +
                '</div>' +
                '<div style="text-align:center;padding:10px;background:#e8f5e9;border-radius:8px;">' +
                    '<div style="font-size:11px;color:#666;">异常时段节能</div>' +
                    '<div style="font-size:13px;font-weight:bold;color:#2e7d32;">' + estimatedEnergySavingKwh.toFixed(1) + ' kWh</div>' +
                '</div>' +
                '<div style="text-align:center;padding:10px;background:#c8e6c9;border-radius:8px;">' +
                    '<div style="font-size:11px;color:#666;">年化节能量</div>' +
                    '<div style="font-size:13px;font-weight:bold;color:#1b5e20;">' + (annualEnergySavingKwh/1000).toFixed(2) + ' MWh</div>' +
                '</div>';
            chartDom.parentNode.insertBefore(infoPanel, chartDom.nextSibling);
        }
        
        function closeAnomalyModal() {
            document.getElementById('anomalyDetailModal').style.display = 'none';
        }
        
        // 点击弹窗外部关闭
        document.addEventListener('click', function(e) {
            const modal = document.getElementById('anomalyDetailModal');
            if (modal && e.target === modal) {
                closeAnomalyModal();
            }
        });
    </script>
</body>
</html>'''
