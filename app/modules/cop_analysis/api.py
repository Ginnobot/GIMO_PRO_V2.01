"""
COP能效诊断分析模块 - FastAPI路由
"""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse, StreamingResponse
import json
import io

from app.modules.cop_analysis.schemas import (
    AnalysisConfig,
    FeatureAnalysisResult,
)
from app.modules.cop_analysis.service import cop_analysis_service
from app.modules.data_converter.service import data_converter_service
from app.common.schemas import BaseResponse

router = APIRouter(prefix="/cop-analysis", tags=["COP能效诊断"])


@router.get("/", response_class=HTMLResponse)
async def cop_analysis_page():
    """COP能效诊断Web界面"""
    return get_cop_analysis_html()


@router.post("/analyze", response_model=BaseResponse[Dict[str, Any]])
async def analyze_cop(
    files: List[UploadFile] = File(..., description="JSON数据文件"),
):
    """
    上传数据文件并进行COP能效诊断分析
    
    - 计算系统COP和冷机COP
    - 分析特征与COP的相关性
    - 输出权重系数
    - 生成清洗后的优化模型输入数据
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
    
    result = await cop_analysis_service.analyze_data(all_data)
    
    return BaseResponse.success(result, "COP分析完成")


@router.post("/analyze-from-converter/{converter_task_id}")
async def analyze_from_converter(converter_task_id: str):
    """从数据转换任务获取数据并分析COP"""
    task = await data_converter_service.get_task(converter_task_id)
    if not task:
        raise HTTPException(status_code=404, detail="转换任务不存在")
    
    all_data = []
    for result in task.results:
        all_data.extend(result.rows)
    
    if not all_data:
        raise HTTPException(status_code=400, detail="转换任务中无数据")
    
    result = await cop_analysis_service.analyze_data(all_data)
    
    return BaseResponse.success(result, "COP分析完成")


@router.get("/tasks/{task_id}/cop-results")
async def get_cop_results(
    task_id: str,
    page: int = 1,
    page_size: int = 100,
):
    """获取COP计算结果"""
    result = await cop_analysis_service.get_cop_results(task_id, page, page_size)
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return BaseResponse.success(result)


@router.get("/tasks/{task_id}/feature-weights", response_model=BaseResponse[FeatureAnalysisResult])
async def get_feature_weights(task_id: str):
    """获取特征权重分析结果"""
    result = await cop_analysis_service.get_feature_weights(task_id)
    if not result:
        raise HTTPException(status_code=404, detail="任务不存在")
    return BaseResponse.success(result)


@router.get("/tasks/{task_id}/cleaned-data")
async def get_cleaned_data(
    task_id: str,
    page: int = 1,
    page_size: int = 100,
    use_chinese: bool = False,
):
    """获取清洗后的数据"""
    result = await cop_analysis_service.get_cleaned_data(task_id, page, page_size, use_chinese)
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return BaseResponse.success(result)


@router.get("/tasks/{task_id}/export/cleaned-csv")
async def export_cleaned_csv(task_id: str, use_chinese: bool = True):
    """导出清洗后的数据为CSV (默认使用中文列名)"""
    csv_content = await cop_analysis_service.export_cleaned_csv(task_id, use_chinese)
    if not csv_content:
        raise HTTPException(status_code=404, detail="任务不存在或无数据")
    
    return StreamingResponse(
        io.StringIO(csv_content),
        media_type="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=cleaned_data_{task_id}.csv"
        }
    )


@router.get("/tasks/{task_id}/export/feature-weights")
async def export_feature_weights(task_id: str, use_chinese: bool = True):
    """导出特征权重为JSON (默认使用中文名称)"""
    json_content = await cop_analysis_service.export_feature_weights_json(task_id, use_chinese)
    if not json_content:
        raise HTTPException(status_code=404, detail="任务不存在")
    
    return StreamingResponse(
        io.StringIO(json_content),
        media_type="application/json",
        headers={
            "Content-Disposition": f"attachment; filename=feature_weights_{task_id}.json"
        }
    )


def get_cop_analysis_html() -> str:
    """返回COP分析Web界面"""
    return '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>COP能效诊断分析</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            background: linear-gradient(135deg, #1e3c72 0%, #2a5298 100%);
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
        .card h2 { color: #1e3c72; margin-bottom: 20px; font-size: 1.3rem; border-bottom: 2px solid #eee; padding-bottom: 10px; }
        .upload-zone {
            border: 3px dashed #ccc;
            border-radius: 10px;
            padding: 50px 20px;
            text-align: center;
            cursor: pointer;
            transition: all 0.3s;
            background: #f9f9f9;
        }
        .upload-zone:hover { border-color: #1e3c72; background: #f0f4ff; }
        .upload-zone.dragover { border-color: #2a5298; background: #e8f0ff; }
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
        .btn-primary { background: linear-gradient(135deg, #1e3c72, #2a5298); color: white; }
        .btn-primary:hover { transform: translateY(-2px); box-shadow: 0 5px 20px rgba(30,60,114,0.4); }
        .btn-primary:disabled { opacity: 0.5; cursor: not-allowed; transform: none; }
        .btn-success { background: #28a745; color: white; }
        .btn-secondary { background: #6c757d; color: white; }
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
            border: 4px solid #f3f3f3; border-top: 4px solid #1e3c72;
            border-radius: 50%; animation: spin 1s linear infinite; margin: 0 auto 20px;
        }
        @keyframes spin { to { transform: rotate(360deg); } }
        .result-section { display: none; }
        .result-section.show { display: block; }
        .stats-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 15px; margin-bottom: 20px; }
        .stat-item {
            background: linear-gradient(135deg, #1e3c72, #2a5298);
            color: white; padding: 20px; border-radius: 10px; text-align: center;
        }
        .stat-item .value { font-size: 1.8rem; font-weight: bold; }
        .stat-item .label { font-size: 12px; opacity: 0.9; margin-top: 5px; }
        .table-container { overflow-x: auto; max-height: 400px; border: 1px solid #ddd; border-radius: 6px; }
        table { width: 100%; border-collapse: collapse; font-size: 13px; }
        th, td { padding: 10px 12px; text-align: left; border-bottom: 1px solid #eee; white-space: nowrap; }
        th { background: #f8f9fa; font-weight: 600; position: sticky; top: 0; z-index: 10; }
        tr:hover { background: #f8f9fa; }
        .weight-bar { display: flex; align-items: center; gap: 10px; }
        .weight-bar-fill { height: 20px; background: linear-gradient(90deg, #1e3c72, #2a5298); border-radius: 4px; }
        .tabs { display: flex; gap: 5px; margin-bottom: 15px; border-bottom: 2px solid #eee; }
        .tab {
            padding: 10px 20px; cursor: pointer; border: none; background: none;
            font-size: 14px; font-weight: 500; color: #666;
            border-bottom: 3px solid transparent; margin-bottom: -2px;
        }
        .tab.active { color: #1e3c72; border-bottom-color: #1e3c72; }
        .tab-content { display: none; }
        .tab-content.active { display: block; }
        .actions { margin-top: 20px; display: flex; gap: 10px; flex-wrap: wrap; }
        .correlation-positive { color: #28a745; }
        .correlation-negative { color: #dc3545; }
        .pagination { display: flex; justify-content: center; gap: 10px; margin-top: 15px; }
        .pagination button { padding: 8px 16px; border: 1px solid #ddd; background: white; border-radius: 4px; cursor: pointer; }
        .pagination button:disabled { opacity: 0.5; cursor: not-allowed; }
        .toolbar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px; flex-wrap: wrap; gap: 10px; }
        .filter-bar { display: flex; gap: 10px; margin-bottom: 15px; flex-wrap: wrap; align-items: center; padding: 10px; background: #f8f9fa; border-radius: 8px; }
        .filter-bar input { padding: 8px 12px; border: 1px solid #ddd; border-radius: 6px; width: 250px; }
        .filter-bar select { padding: 8px 12px; border: 1px solid #ddd; border-radius: 6px; background: white; }
        .toggle-label { display: flex; align-items: center; gap: 8px; cursor: pointer; font-size: 14px; }
        .toggle-switch { width: 44px; height: 24px; background: #ccc; border-radius: 12px; position: relative; transition: 0.3s; }
        .toggle-switch.active { background: #1e3c72; }
        .toggle-switch::after { content: ''; position: absolute; width: 20px; height: 20px; background: white; border-radius: 50%; top: 2px; left: 2px; transition: 0.3s; }
        .toggle-switch.active::after { left: 22px; }
        .modal { display: none; position: fixed; z-index: 1000; left: 0; top: 0; width: 100%; height: 100%; background: rgba(0,0,0,0.6); }
        .modal.show { display: flex; align-items: center; justify-content: center; }
        .modal-content { background: white; border-radius: 12px; width: 90%; max-width: 1000px; max-height: 90vh; overflow: hidden; }
        .modal-header { display: flex; justify-content: space-between; align-items: center; padding: 20px; border-bottom: 1px solid #eee; }
        .modal-header h3 { margin: 0; color: #1e3c72; }
        .modal-close { font-size: 28px; cursor: pointer; color: #666; }
        .modal-close:hover { color: #333; }
        .chart-tabs { display: flex; gap: 5px; padding: 15px 20px; background: #f8f9fa; flex-wrap: wrap; }
        .chart-tab { padding: 8px 16px; border: none; background: white; border-radius: 6px; cursor: pointer; font-size: 13px; }
        .chart-tab.active { background: #1e3c72; color: white; }
        .chart-desc { padding: 15px 20px; background: #f8f9fa; font-size: 13px; color: #666; border-top: 1px solid #eee; }
        .btn-chart { padding: 4px 10px; font-size: 12px; background: #17a2b8; color: white; border: none; border-radius: 4px; cursor: pointer; }
        .btn-chart:hover { background: #138496; }
    </style>
    <script src="https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js"></script>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>COP能效诊断分析</h1>
            <p>上传能源数据，分析系统COP、特征权重，生成优化模型输入数据</p>
        </div>
        
        <div class="card" id="uploadCard">
            <h2>上传数据文件</h2>
            <div class="upload-zone" id="dropZone">
                <svg width="48" height="48" fill="#1e3c72" viewBox="0 0 24 24"><path d="M19.35 10.04C18.67 6.59 15.64 4 12 4 9.11 4 6.6 5.64 5.35 8.04 2.34 8.36 0 10.91 0 14c0 3.31 2.69 6 6 6h13c2.76 0 5-2.24 5-5 0-2.64-2.05-4.78-4.65-4.96zM14 13v4h-4v-4H7l5-5 5 5h-3z"/></svg>
                <h3 style="margin-top:15px;">拖拽JSON文件到此处</h3>
                <p style="color:#666;margin-top:5px;">支持nsdata.json格式的能源数据</p>
                <input type="file" class="file-input" id="fileInput" multiple accept=".json">
            </div>
            <div class="file-list" id="fileList"></div>
            <div class="actions">
                <button class="btn btn-primary" id="analyzeBtn" disabled>开始分析</button>
            </div>
        </div>
        
        <div class="loading" id="loading">
            <div class="spinner"></div>
            <p>正在分析数据，计算COP和特征权重...</p>
        </div>
        
        <div class="result-section" id="resultSection">
            <div class="card">
                <h2>COP统计摘要</h2>
                <div class="stats-grid" id="copStats"></div>
            </div>
            
            <div class="card">
                <h2>分析结果</h2>
                <div class="tabs">
                    <button class="tab active" data-tab="cop">COP计算结果</button>
                    <button class="tab" data-tab="features">特征权重</button>
                    <button class="tab" data-tab="cleaned">清洗后数据</button>
                </div>
                
                <div class="toolbar">
                    <div style="color:#666;font-size:13px;">表头显示中文名称（鼠标悬停可查看原始字段ID）</div>
                </div>
                
                <div id="tab-cop" class="tab-content active">
                    <div class="filter-bar">
                        <input type="text" id="copSearch" placeholder="搜索时间、COP值..." onkeyup="filterCopTable()">
                        <select id="copRangeFilter" onchange="filterCopTable()">
                            <option value="">全部COP范围</option>
                            <option value="low">COP < 3 (低效)</option>
                            <option value="mid">3 ≤ COP < 5 (中等)</option>
                            <option value="high">COP ≥ 5 (高效)</option>
                        </select>
                    </div>
                    <div class="table-container" id="copTable"></div>
                    <div class="pagination" id="copPagination"></div>
                </div>
                
                <div id="tab-features" class="tab-content">
                    <div class="filter-bar">
                        <input type="text" id="featureSearch" placeholder="搜索特征名称..." onkeyup="filterFeatureTable()">
                        <select id="correlationFilter" onchange="filterFeatureTable()">
                            <option value="">全部相关性</option>
                            <option value="positive">正相关</option>
                            <option value="negative">负相关</option>
                        </select>
                    </div>
                    <p style="margin-bottom:15px;color:#666;">以下特征与系统COP具有显著相关性，点击"查看图表"可查看特征分析可视化：</p>
                    <div class="table-container" id="featureTable"></div>
                    
                    <div id="chartModal" class="modal">
                        <div class="modal-content">
                            <div class="modal-header">
                                <h3 id="chartTitle">特征分析图表</h3>
                                <span class="modal-close" onclick="closeChartModal()">&times;</span>
                            </div>
                            <div class="chart-tabs">
                                <button class="chart-tab active" data-chart="scatter">散点图</button>
                                <button class="chart-tab" data-chart="timeseries">时序图</button>
                                <button class="chart-tab" data-chart="boxplot">箱线图</button>
                                <button class="chart-tab" data-chart="heatmap">热力图</button>
                                <button class="chart-tab" data-chart="bar">柱状图</button>
                            </div>
                            <div id="chartContainer" style="width:100%;height:450px;"></div>
                            <div id="chartDescription" class="chart-desc"></div>
                        </div>
                    </div>
                </div>
                
                <div id="tab-cleaned" class="tab-content">
                    <div class="filter-bar">
                        <input type="text" id="cleanedSearch" placeholder="搜索数据..." onkeyup="filterCleanedTable()">
                    </div>
                    <p style="margin-bottom:15px;color:#666;">清洗后的数据可直接用于优化模型训练：</p>
                    <div class="table-container" id="cleanedTable"></div>
                    <div class="pagination" id="cleanedPagination"></div>
                </div>
            </div>
            
            <div class="card">
                <h2>数据导出</h2>
                <div class="actions">
                    <button class="btn btn-success" id="exportCleaned">导出清洗数据(CSV)</button>
                    <button class="btn btn-success" id="exportWeights">导出特征权重(JSON)</button>
                    <button class="btn btn-secondary" id="resetBtn">重新分析</button>
                </div>
            </div>
        </div>
    </div>

    <script>
        const dropZone = document.getElementById('dropZone');
        const fileInput = document.getElementById('fileInput');
        const fileList = document.getElementById('fileList');
        const analyzeBtn = document.getElementById('analyzeBtn');
        const loading = document.getElementById('loading');
        const uploadCard = document.getElementById('uploadCard');
        const resultSection = document.getElementById('resultSection');
        
        let selectedFiles = [];
        let currentTaskId = null;
        let analysisResult = null;
        const PAGE_SIZE = 50;
        let copPage = 1, cleanedPage = 1;
        let paramNameMap = {};
        let paramNamesLoaded = false;
        let filteredCopResults = [];
        let filteredFeatures = [];
        let cleanedDataCache = null;
        
        async function loadParamNames() {
            try {
                const resp = await fetch('/api/v1/topology/param-names');
                const data = await resp.json();
                if (data.code === 0) {
                    paramNameMap = data.data;
                    paramNamesLoaded = true;
                    console.log('参数名称映射已加载:', Object.keys(paramNameMap).length, '项');
                }
            } catch(e) { 
                console.log('无法加载参数名称映射:', e);
                paramNamesLoaded = true;
            }
        }
        
        // 页面加载时立即获取参数映射
        const paramNamesPromise = loadParamNames();
        
        function getDisplayName(col) {
            // 内置字段的中文名称
            const builtinNames = {
                'timestamp': '时间',
                'system_cop': '系统COP',
                'chiller_cop': '冷机COP',
                'cooling_power': '制冷功率(kW)',
                'cooling_energy_kwh': '制冷量(kWh)',
                'total_power': '总功率(kW)',
                'energy_consumption_kwh': '用电量(kWh)'
            };
            if (builtinNames[col]) return builtinNames[col];
            
            // 从拓扑配置获取中文名称
            if (paramNameMap[col]) return paramNameMap[col];
            
            return col;
        }
        
        function filterCopTable() {
            const search = document.getElementById('copSearch').value.toLowerCase();
            const range = document.getElementById('copRangeFilter').value;
            
            filteredCopResults = analysisResult.cop_results.filter(r => {
                let matchSearch = true;
                let matchRange = true;
                
                if (search) {
                    matchSearch = r.timestamp.toLowerCase().includes(search) ||
                                  r.system_cop.toString().includes(search) ||
                                  r.chiller_cop.toString().includes(search);
                }
                
                if (range === 'low') matchRange = r.system_cop < 3;
                else if (range === 'mid') matchRange = r.system_cop >= 3 && r.system_cop < 5;
                else if (range === 'high') matchRange = r.system_cop >= 5;
                
                return matchSearch && matchRange;
            });
            
            copPage = 1;
            renderCopTable(filteredCopResults);
        }
        
        function filterFeatureTable() {
            const search = document.getElementById('featureSearch').value.toLowerCase();
            const corrFilter = document.getElementById('correlationFilter').value;
            
            filteredFeatures = analysisResult.feature_analysis.feature_weights.filter(w => {
                let matchSearch = true;
                let matchCorr = true;
                
                const displayName = getDisplayName(w.feature_name);
                if (search) {
                    matchSearch = w.feature_name.toLowerCase().includes(search) ||
                                  displayName.toLowerCase().includes(search) ||
                                  (w.description && w.description.toLowerCase().includes(search));
                }
                
                if (corrFilter === 'positive') matchCorr = w.correlation > 0;
                else if (corrFilter === 'negative') matchCorr = w.correlation < 0;
                
                return matchSearch && matchCorr;
            });
            
            renderFeatureTable(filteredFeatures);
        }
        
        function filterCleanedTable() {
            if (!cleanedDataCache) return;
            const search = document.getElementById('cleanedSearch').value.toLowerCase();
            
            if (!search) {
                renderCleanedTable(cleanedDataCache);
                return;
            }
            
            const filtered = {
                ...cleanedDataCache,
                data: cleanedDataCache.data.filter(row => {
                    return Object.values(row).some(v => 
                        v !== null && v.toString().toLowerCase().includes(search)
                    );
                })
            };
            filtered.total = filtered.data.length;
            renderCleanedTable(filtered);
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
            for (let f of files) {
                if (f.name.endsWith('.json')) selectedFiles.push(f);
            }
            renderFileList();
        }
        
        function renderFileList() {
            fileList.innerHTML = selectedFiles.map((f, i) => `
                <div class="file-item">
                    <span>${f.name} (${(f.size/1024/1024).toFixed(2)} MB)</span>
                    <span class="remove" onclick="removeFile(${i})">✕</span>
                </div>
            `).join('');
            analyzeBtn.disabled = selectedFiles.length === 0;
        }
        
        function removeFile(i) { selectedFiles.splice(i, 1); renderFileList(); }
        
        analyzeBtn.addEventListener('click', async () => {
            if (selectedFiles.length === 0) return;
            uploadCard.style.display = 'none';
            loading.classList.add('show');
            
            const formData = new FormData();
            selectedFiles.forEach(f => formData.append('files', f));
            
            try {
                const response = await fetch('/api/v1/cop-analysis/analyze', {
                    method: 'POST', body: formData
                });
                const result = await response.json();
                
                if (result.code === 0 && result.data.status === 'success') {
                    currentTaskId = result.data.task_id;
                    analysisResult = result.data;
                    // 确保参数名称映射已加载
                    await paramNamesPromise;
                    showResults(result.data);
                } else {
                    alert('分析失败: ' + (result.data.message || result.message));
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
            
            const stats = data.cop_stats;
            document.getElementById('copStats').innerHTML = `
                <div class="stat-item"><div class="value">${stats.count}</div><div class="label">有效数据条数</div></div>
                <div class="stat-item"><div class="value">${stats.mean.toFixed(2)}</div><div class="label">平均COP</div></div>
                <div class="stat-item"><div class="value">${stats.max.toFixed(2)}</div><div class="label">最高COP</div></div>
                <div class="stat-item"><div class="value">${stats.min.toFixed(2)}</div><div class="label">最低COP</div></div>
                <div class="stat-item"><div class="value">${stats.std.toFixed(2)}</div><div class="label">标准差</div></div>
                <div class="stat-item"><div class="value">${data.feature_analysis.selected_features.length}</div><div class="label">筛选特征数</div></div>
            `;
            
            copPage = cleanedPage = 1;
            filteredCopResults = data.cop_results;
            filteredFeatures = data.feature_analysis.feature_weights;
            renderCopTable(filteredCopResults);
            renderFeatureTable(filteredFeatures);
            loadCleanedData();
        }
        
        function renderCopTable(results) {
            const start = (copPage - 1) * PAGE_SIZE;
            const pageData = results.slice(start, start + PAGE_SIZE);
            
            let html = `<table><thead><tr>
                <th>时间</th><th>制冷功率(kW)</th><th>制冷量(kWh)</th><th>总功率(kW)</th><th>用电量(kWh)</th>
                <th>冷机功率</th><th>冷冻泵</th><th>冷却泵</th><th>冷却塔</th>
                <th>系统COP</th><th>冷机COP</th>
            </tr></thead><tbody>`;
            
            pageData.forEach(r => {
                const copClass = r.system_cop < 3 ? 'correlation-negative' : (r.system_cop >= 5 ? 'correlation-positive' : '');
                html += `<tr>
                    <td>${r.timestamp}</td>
                    <td>${r.cooling_power}</td>
                    <td>${r.cooling_energy_kwh}</td>
                    <td>${r.total_power}</td>
                    <td>${r.energy_consumption_kwh}</td>
                    <td>${r.chiller_power}</td>
                    <td>${r.chilled_pump_power || 0}</td>
                    <td>${r.cooling_pump_power || 0}</td>
                    <td>${r.tower_power || 0}</td>
                    <td class="${copClass}"><strong>${r.system_cop}</strong></td>
                    <td>${r.chiller_cop}</td>
                </tr>`;
            });
            html += '</tbody></table>';
            document.getElementById('copTable').innerHTML = html;
            
            const totalPages = Math.ceil(results.length / PAGE_SIZE) || 1;
            document.getElementById('copPagination').innerHTML = `
                <button onclick="copPage--;renderCopTable(filteredCopResults)" ${copPage<=1?'disabled':''}>上一页</button>
                <span>第 ${copPage} / ${totalPages} 页 (共 ${results.length} 条)</span>
                <button onclick="copPage++;renderCopTable(filteredCopResults)" ${copPage>=totalPages?'disabled':''}>下一页</button>
            `;
        }
        
        function renderFeatureTable(weights) {
            if (!weights) weights = analysisResult.feature_analysis.feature_weights;
            const maxWeight = Math.max(...weights.map(w => w.weight));
            
            let html = `<table><thead><tr>
                <th>排名</th><th>特征ID</th><th>特征名称</th><th>相关系数</th><th>权重</th><th>权重可视化</th><th>分析</th>
            </tr></thead><tbody>`;
            
            weights.forEach(w => {
                const corrClass = w.correlation >= 0 ? 'correlation-positive' : 'correlation-negative';
                const barWidth = (w.weight / maxWeight * 100).toFixed(0);
                const displayName = getDisplayName(w.feature_name);
                html += `<tr>
                    <td>${w.importance_rank}</td>
                    <td style="font-family:monospace;font-size:12px;">${w.feature_name}</td>
                    <td><strong>${displayName}</strong></td>
                    <td class="${corrClass}">${w.correlation > 0 ? '+' : ''}${w.correlation}</td>
                    <td>${(w.weight * 100).toFixed(2)}%</td>
                    <td><div class="weight-bar"><div class="weight-bar-fill" style="width:${barWidth}%"></div></div></td>
                    <td><button class="btn-chart" onclick="showFeatureChart('${w.feature_name}')">查看图表</button></td>
                </tr>`;
            });
            html += '</tbody></table>';
            document.getElementById('featureTable').innerHTML = html;
        }
        
        async function loadCleanedData() {
            const response = await fetch(`/api/v1/cop-analysis/tasks/${currentTaskId}/cleaned-data?page=1&page_size=10000`);
            const result = await response.json();
            if (result.code === 0) {
                cleanedDataCache = result.data;
                renderCleanedTable(cleanedDataCache);
            }
        }
        
        function renderCleanedTable(data) {
            if (!data || !data.columns) return;
            
            const columns = data.columns.slice(0, 15);
            const start = (cleanedPage - 1) * PAGE_SIZE;
            const pageData = data.data.slice(start, start + PAGE_SIZE);
            
            let html = '<table><thead><tr>';
            columns.forEach(c => {
                const displayName = getDisplayName(c);
                const titleAttr = displayName !== c ? `title="${c}"` : '';
                html += `<th ${titleAttr}>${displayName}</th>`;
            });
            html += '</tr></thead><tbody>';
            
            pageData.forEach(row => {
                html += '<tr>';
                columns.forEach(c => {
                    let v = row[c];
                    if (typeof v === 'number') v = v.toFixed(4);
                    html += `<td>${v ?? ''}</td>`;
                });
                html += '</tr>';
            });
            html += '</tbody></table>';
            document.getElementById('cleanedTable').innerHTML = html;
            
            const totalPages = Math.ceil(data.data.length / PAGE_SIZE) || 1;
            document.getElementById('cleanedPagination').innerHTML = `
                <button onclick="cleanedPage--;renderCleanedTable(cleanedDataCache)" ${cleanedPage<=1?'disabled':''}>上一页</button>
                <span>第 ${cleanedPage} / ${totalPages} 页 (共 ${data.data.length} 行)</span>
                <button onclick="cleanedPage++;renderCleanedTable(cleanedDataCache)" ${cleanedPage>=totalPages?'disabled':''}>下一页</button>
            `;
        }
        
        document.querySelectorAll('.tab').forEach(tab => {
            tab.addEventListener('click', () => {
                document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
                document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
                tab.classList.add('active');
                document.getElementById('tab-' + tab.dataset.tab).classList.add('active');
            });
        });
        
        document.getElementById('exportCleaned').addEventListener('click', () => {
            if (currentTaskId) window.location.href = `/api/v1/cop-analysis/tasks/${currentTaskId}/export/cleaned-csv`;
        });
        
        document.getElementById('exportWeights').addEventListener('click', () => {
            if (currentTaskId) window.location.href = `/api/v1/cop-analysis/tasks/${currentTaskId}/export/feature-weights`;
        });
        
        document.getElementById('resetBtn').addEventListener('click', resetUpload);
        
        function resetUpload() {
            selectedFiles = [];
            currentTaskId = null;
            analysisResult = null;
            copPage = cleanedPage = 1;
            fileList.innerHTML = '';
            fileInput.value = '';
            analyzeBtn.disabled = true;
            loading.classList.remove('show');
            resultSection.classList.remove('show');
            uploadCard.style.display = 'block';
        }
        
        // ========== 图表分析功能 ==========
        let chartInstance = null;
        let currentFeature = null;
        let currentChartType = 'scatter';
        
        const chartDescriptions = {
            scatter: '散点图：X轴为特征值，Y轴为系统COP。直观展示特征与COP的相关关系，识别最优工况区间和异常点。',
            timeseries: '时序图：展示COP和特征值随时间的变化趋势，用于识别周期性规律和异常波动。',
            boxplot: '箱线图：按特征值分组统计COP分布，展示中位数、四分位数和异常值，比较不同区间的COP表现。',
            heatmap: '热力图：双维度分析（特征值×负荷率），颜色深浅表示COP高低，定位系统最优运行区间。',
            bar: '柱状图：按特征值区间统计平均COP，直观对比不同区间的能效差异。'
        };
        
        function showFeatureChart(featureName) {
            currentFeature = featureName;
            currentChartType = 'scatter';
            
            const displayName = getDisplayName(featureName);
            document.getElementById('chartTitle').textContent = `特征分析: ${displayName} (${featureName})`;
            document.getElementById('chartModal').classList.add('show');
            
            document.querySelectorAll('.chart-tab').forEach(t => t.classList.remove('active'));
            document.querySelector('.chart-tab[data-chart="scatter"]').classList.add('active');
            
            renderChart();
        }
        
        function closeChartModal() {
            document.getElementById('chartModal').classList.remove('show');
            if (chartInstance) {
                chartInstance.dispose();
                chartInstance = null;
            }
        }
        
        document.querySelectorAll('.chart-tab').forEach(tab => {
            tab.addEventListener('click', () => {
                document.querySelectorAll('.chart-tab').forEach(t => t.classList.remove('active'));
                tab.classList.add('active');
                currentChartType = tab.dataset.chart;
                renderChart();
            });
        });
        
        function getFeatureData() {
            if (!cleanedDataCache || !currentFeature) return { x: [], y: [], timestamps: [], loads: [] };
            
            const x = [], y = [], timestamps = [], loads = [];
            cleanedDataCache.data.forEach(row => {
                const featureVal = row[currentFeature];
                const cop = row.system_cop;
                const load = row.cooling_power || 0;
                if (featureVal != null && cop != null) {
                    x.push(featureVal);
                    y.push(cop);
                    timestamps.push(row.timestamp || '');
                    loads.push(load);
                }
            });
            return { x, y, timestamps, loads };
        }
        
        function renderChart() {
            const container = document.getElementById('chartContainer');
            if (chartInstance) chartInstance.dispose();
            chartInstance = echarts.init(container);
            
            const data = getFeatureData();
            const displayName = getDisplayName(currentFeature);
            let option = {};
            
            document.getElementById('chartDescription').textContent = chartDescriptions[currentChartType] || '';
            
            switch(currentChartType) {
                case 'scatter':
                    option = getScatterOption(data, displayName);
                    break;
                case 'timeseries':
                    option = getTimeseriesOption(data, displayName);
                    break;
                case 'boxplot':
                    option = getBoxplotOption(data, displayName);
                    break;
                case 'heatmap':
                    option = getHeatmapOption(data, displayName);
                    break;
                case 'bar':
                    option = getBarOption(data, displayName);
                    break;
            }
            
            chartInstance.setOption(option);
        }
        
        function getScatterOption(data, featureName) {
            const scatterData = data.x.map((x, i) => [x, data.y[i], data.loads[i]]);
            const maxLoad = Math.max(...data.loads) || 1;
            
            return {
                title: { text: `${featureName} vs 系统COP`, left: 'center' },
                tooltip: {
                    formatter: p => `${featureName}: ${p.data[0].toFixed(2)}<br/>COP: ${p.data[1].toFixed(3)}<br/>制冷负荷: ${p.data[2].toFixed(1)}kW`
                },
                xAxis: { name: featureName, type: 'value', nameLocation: 'middle', nameGap: 30 },
                yAxis: { name: '系统COP', type: 'value' },
                visualMap: {
                    show: true, dimension: 2, min: 0, max: maxLoad,
                    text: ['高负荷', '低负荷'], inRange: { color: ['#50a3ba', '#eac736', '#d94e5d'] },
                    right: 10, top: 'center'
                },
                series: [{
                    type: 'scatter', data: scatterData,
                    symbolSize: d => Math.max(5, Math.min(20, d[2] / maxLoad * 20))
                }]
            };
        }
        
        function getTimeseriesOption(data, featureName) {
            return {
                title: { text: 'COP与特征时序变化', left: 'center' },
                tooltip: { trigger: 'axis' },
                legend: { data: ['系统COP', featureName], top: 30 },
                xAxis: { type: 'category', data: data.timestamps.slice(0, 500), axisLabel: { rotate: 45 } },
                yAxis: [
                    { type: 'value', name: '系统COP', position: 'left' },
                    { type: 'value', name: featureName, position: 'right' }
                ],
                dataZoom: [{ type: 'slider', start: 0, end: 100 }],
                series: [
                    { name: '系统COP', type: 'line', data: data.y.slice(0, 500), smooth: true },
                    { name: featureName, type: 'line', yAxisIndex: 1, data: data.x.slice(0, 500), smooth: true, lineStyle: { type: 'dashed' } }
                ]
            };
        }
        
        function getBoxplotOption(data, featureName) {
            const bins = 5;
            const min = Math.min(...data.x), max = Math.max(...data.x);
            const step = (max - min) / bins || 1;
            const groups = Array.from({length: bins}, () => []);
            const labels = [];
            
            for (let i = 0; i < bins; i++) {
                const low = min + i * step, high = min + (i + 1) * step;
                labels.push(`${low.toFixed(1)}-${high.toFixed(1)}`);
            }
            
            data.x.forEach((x, i) => {
                const idx = Math.min(Math.floor((x - min) / step), bins - 1);
                if (idx >= 0) groups[idx].push(data.y[i]);
            });
            
            const boxData = groups.map(g => {
                if (g.length === 0) return [0, 0, 0, 0, 0];
                g.sort((a, b) => a - b);
                const q1 = g[Math.floor(g.length * 0.25)] || g[0];
                const q2 = g[Math.floor(g.length * 0.5)] || g[0];
                const q3 = g[Math.floor(g.length * 0.75)] || g[0];
                return [g[0], q1, q2, q3, g[g.length - 1]];
            });
            
            return {
                title: { text: `不同${featureName}区间的COP分布`, left: 'center' },
                tooltip: { trigger: 'item' },
                xAxis: { type: 'category', data: labels, name: featureName },
                yAxis: { type: 'value', name: '系统COP' },
                series: [{ type: 'boxplot', data: boxData }]
            };
        }
        
        function getHeatmapOption(data, featureName) {
            const xBins = 5, yBins = 5;
            const xMin = Math.min(...data.x), xMax = Math.max(...data.x);
            const yMin = Math.min(...data.loads), yMax = Math.max(...data.loads);
            const xStep = (xMax - xMin) / xBins || 1;
            const yStep = (yMax - yMin) / yBins || 1;
            
            const grid = Array.from({length: xBins}, () => Array.from({length: yBins}, () => []));
            const xLabels = [], yLabels = [];
            
            for (let i = 0; i < xBins; i++) xLabels.push((xMin + (i + 0.5) * xStep).toFixed(1));
            for (let i = 0; i < yBins; i++) yLabels.push((yMin + (i + 0.5) * yStep).toFixed(0));
            
            data.x.forEach((x, i) => {
                const xi = Math.min(Math.floor((x - xMin) / xStep), xBins - 1);
                const yi = Math.min(Math.floor((data.loads[i] - yMin) / yStep), yBins - 1);
                if (xi >= 0 && yi >= 0) grid[xi][yi].push(data.y[i]);
            });
            
            const heatData = [];
            let maxCop = 0;
            grid.forEach((row, xi) => {
                row.forEach((cops, yi) => {
                    const avg = cops.length ? cops.reduce((a, b) => a + b, 0) / cops.length : 0;
                    heatData.push([xi, yi, avg.toFixed(3)]);
                    maxCop = Math.max(maxCop, avg);
                });
            });
            
            return {
                title: { text: `${featureName} × 制冷负荷 的COP热力图`, left: 'center' },
                tooltip: { formatter: p => `${featureName}: ${xLabels[p.data[0]]}<br/>负荷: ${yLabels[p.data[1]]}kW<br/>平均COP: ${p.data[2]}` },
                xAxis: { type: 'category', data: xLabels, name: featureName },
                yAxis: { type: 'category', data: yLabels, name: '制冷负荷(kW)' },
                visualMap: { min: 0, max: maxCop || 5, calculable: true, orient: 'horizontal', left: 'center', bottom: 10 },
                series: [{ type: 'heatmap', data: heatData, label: { show: true } }]
            };
        }
        
        function getBarOption(data, featureName) {
            const bins = 8;
            const min = Math.min(...data.x), max = Math.max(...data.x);
            const step = (max - min) / bins || 1;
            const groups = Array.from({length: bins}, () => []);
            const labels = [];
            
            for (let i = 0; i < bins; i++) {
                const low = min + i * step;
                labels.push(low.toFixed(1));
            }
            
            data.x.forEach((x, i) => {
                const idx = Math.min(Math.floor((x - min) / step), bins - 1);
                if (idx >= 0) groups[idx].push(data.y[i]);
            });
            
            const avgCops = groups.map(g => g.length ? (g.reduce((a, b) => a + b, 0) / g.length).toFixed(3) : 0);
            const counts = groups.map(g => g.length);
            
            return {
                title: { text: `不同${featureName}区间的平均COP`, left: 'center' },
                tooltip: { formatter: p => `${featureName}: ${labels[p.dataIndex]}<br/>平均COP: ${p.value}<br/>样本数: ${counts[p.dataIndex]}` },
                xAxis: { type: 'category', data: labels, name: featureName, axisLabel: { rotate: 45 } },
                yAxis: { type: 'value', name: '平均COP' },
                series: [{
                    type: 'bar', data: avgCops,
                    itemStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{offset: 0, color: '#1e3c72'}, {offset: 1, color: '#2a5298'}]) }
                }]
            };
        }
        
        // 窗口大小变化时重绘图表
        window.addEventListener('resize', () => { if (chartInstance) chartInstance.resize(); });
    </script>
</body>
</html>'''
