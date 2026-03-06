"""
设备性能推理模块 - FastAPI路由
"""

from typing import List, Dict, Any, Optional
from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse
import json

from app.modules.performance_inference.service import performance_inference_service
from app.modules.data_converter.service import data_converter_service
from app.modules.cop_analysis.service import cop_analysis_service
from app.modules.realtime_collection.service import realtime_collection_service
from app.common.schemas import BaseResponse

router = APIRouter(prefix="/performance-inference", tags=["设备性能推理"])


@router.get("/", response_class=HTMLResponse)
async def performance_inference_page():
    """设备性能推理 Web 界面"""
    return _get_inference_html()


@router.get("/converted-records")
async def get_converted_records():
    """获取转换记录列表"""
    records = data_converter_service.get_saved_records()
    return BaseResponse.success(records)


@router.post("/run-from-converted/{record_id}")
async def run_from_converted(record_id: str):
    """从转换记录运行完整推理流程"""
    record = data_converter_service.get_record_by_id(record_id)
    if not record:
        raise HTTPException(status_code=404, detail="记录不存在")
    
    rows = record.get("rows", [])
    if not rows:
        raise HTTPException(status_code=400, detail="记录无数据")
    
    cop_result = await cop_analysis_service.analyze_data(rows)
    cop_results = cop_result.get("cop_results", [])
    
    report = performance_inference_service.run_full_pipeline(
        rows, cop_results, "converted", record_id
    )
    return BaseResponse.success(report.model_dump(), "推理完成")


@router.post("/run-from-upload")
async def run_from_upload(files: List[UploadFile] = File(...)):
    """从上传文件运行完整推理流程"""
    if not files:
        raise HTTPException(status_code=400, detail="请上传数据文件")
    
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
        raise HTTPException(status_code=400, detail="无法解析数据")
    
    cop_result = await cop_analysis_service.analyze_data(all_data)
    cop_results = cop_result.get("cop_results", [])
    
    report = performance_inference_service.run_full_pipeline(
        all_data, cop_results, "upload"
    )
    return BaseResponse.success(report.model_dump(), "推理完成")


@router.post("/run-from-realtime")
async def run_from_realtime():
    """从实时采集运行完整推理流程"""
    records = realtime_collection_service.get_all_records()
    if not records:
        raise HTTPException(status_code=400, detail="暂无实时采集数据")
    
    cop_result = await cop_analysis_service.analyze_data(records)
    cop_results = cop_result.get("cop_results", [])
    
    report = performance_inference_service.run_full_pipeline(
        records, cop_results, "realtime"
    )
    return BaseResponse.success(report.model_dump(), "推理完成")


@router.post("/incremental-update/{model_id}")
async def incremental_update(
    model_id: str,
    record_id: Optional[str] = None,
    files: Optional[List[UploadFile]] = File(None),
):
    """增量更新模型"""
    incremental_data = []
    
    if record_id:
        record = data_converter_service.get_record_by_id(record_id)
        if record:
            incremental_data = record.get("rows", [])
    
    if files and not incremental_data:
        for f in files:
            content = await f.read()
            try:
                text = content.decode("utf-8")
            except UnicodeDecodeError:
                text = content.decode("gbk", errors="ignore")
            convert_result = await data_converter_service.convert_json_file(f.filename, text)
            incremental_data.extend(convert_result.rows)
    
    if not incremental_data:
        raise HTTPException(status_code=400, detail="无增量数据")
    
    cop_result = await cop_analysis_service.analyze_data(incremental_data)
    cop_results = cop_result.get("cop_results", [])
    
    model_info = performance_inference_service.incremental_update(
        model_id, incremental_data, cop_results
    )
    return BaseResponse.success(model_info.model_dump(), "增量更新完成")


def _get_inference_html() -> str:
    """返回设备性能推理 Web 界面"""
    return '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>设备性能推理 - 数据驱动+增量学习</title>
    <script src="https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js"></script>
    <script src="https://cdn.jsdelivr.net/npm/echarts-gl@2.0.9/dist/echarts-gl.min.js"></script>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            background: linear-gradient(135deg, #1a237e 0%, #3949ab 100%);
            min-height: 100vh;
            padding: 20px;
        }
        .container { max-width: 1400px; margin: 0 auto; }
        .header { text-align: center; color: white; margin-bottom: 30px; }
        .header h1 { font-size: 2rem; margin-bottom: 8px; }
        .header p { opacity: 0.9; font-size: 14px; }
        .card {
            background: white;
            border-radius: 12px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.2);
            padding: 25px;
            margin-bottom: 20px;
        }
        .card h2 {
            color: #1a237e;
            margin-bottom: 20px;
            font-size: 1.2rem;
            border-bottom: 2px solid #e8eaf6;
            padding-bottom: 10px;
        }
        .source-grid {
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 15px;
        }
        .source-card {
            padding: 25px;
            border: 2px solid #e0e0e0;
            border-radius: 10px;
            cursor: pointer;
            transition: all 0.3s;
            background: #fafafa;
            text-align: center;
        }
        .source-card:hover { border-color: #3949ab; background: #e8eaf6; }
        .source-card.active { border-color: #3949ab; background: #e8eaf6; box-shadow: 0 4px 12px rgba(57,73,171,0.3); }
        .source-card h4 { font-size: 16px; color: #1a237e; margin-bottom: 8px; }
        .source-card p { font-size: 12px; color: #666; }
        .source-card .icon { font-size: 32px; margin-bottom: 10px; }
        .upload-zone {
            border: 3px dashed #ccc;
            border-radius: 10px;
            padding: 40px 20px;
            text-align: center;
            cursor: pointer;
            background: #f9f9f9;
            margin-top: 15px;
        }
        .upload-zone:hover { border-color: #3949ab; background: #e8eaf6; }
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
        .btn-primary { background: linear-gradient(135deg, #1a237e, #3949ab); color: white; }
        .btn-primary:hover { transform: translateY(-2px); box-shadow: 0 5px 20px rgba(26,35,126,0.4); }
        .btn-primary:disabled { opacity: 0.5; cursor: not-allowed; transform: none; }
        .loading { display: none; text-align: center; padding: 40px; }
        .loading.show { display: block; }
        .spinner {
            width: 50px; height: 50px;
            border: 4px solid #f3f3f3; border-top: 4px solid #3949ab;
            border-radius: 50%; animation: spin 1s linear infinite; margin: 0 auto 20px;
        }
        @keyframes spin { to { transform: rotate(360deg); } }
        .result-section { display: none; }
        .result-section.show { display: block; }
        .stats-grid {
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 15px;
            margin-bottom: 20px;
        }
        .stat-card {
            padding: 20px;
            border-radius: 10px;
            text-align: center;
            background: linear-gradient(135deg, #e8eaf6, #c5cae9);
        }
        .stat-card .value { font-size: 1.8rem; font-weight: bold; color: #1a237e; }
        .stat-card .label { font-size: 12px; color: #666; margin-top: 5px; }
        .feature-table {
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
        }
        .feature-table th, .feature-table td {
            padding: 10px 12px;
            border-bottom: 1px solid #eee;
            text-align: left;
        }
        .feature-table th { background: #f5f5f5; color: #333; }
        .range-list { margin-top: 15px; }
        .range-item {
            padding: 12px 15px;
            margin-bottom: 8px;
            border-radius: 8px;
            background: linear-gradient(135deg, #e8f5e9, #c8e6c9);
            border-left: 4px solid #2e7d32;
        }
        .range-item .time { font-weight: 600; color: #1b5e20; }
        .range-item .cop { font-size: 13px; color: #555; margin-top: 4px; }
        .chart-wrapper { width: 100%; min-width: 400px; }
        #inferenceChart { width: 100%; height: 450px; min-height: 400px; }
        .surface-charts { grid-template-columns: 1fr; }
        @media (min-width: 1000px) { .surface-charts { grid-template-columns: 1fr 1fr; } }
        .converted-list {
            max-height: 280px;
            overflow-y: auto;
        }
        .converted-item {
            padding: 12px 15px;
            margin-bottom: 8px;
            border: 1px solid #e0e0e0;
            border-radius: 8px;
            cursor: pointer;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        .converted-item:hover { background: #e8eaf6; }
        .converted-item.selected { border-color: #3949ab; background: #e8eaf6; }
        .nav-link {
            display: inline-block;
            margin-bottom: 15px;
            color: #3949ab;
            text-decoration: none;
            font-size: 14px;
        }
        .nav-link:hover { text-decoration: underline; }
    </style>
</head>
<body>
    <div class="container">
        <a href="/" class="nav-link">← 返回首页</a>
        <div class="header">
            <h1>设备性能推理</h1>
            <p>数据驱动 + 增量学习 | 离线预训练 + 在线自适应</p>
        </div>

        <div class="card" id="inputCard">
            <h2>选择数据源</h2>
            <div class="source-grid">
                <div class="source-card active" data-source="converted" onclick="selectSource('converted')">
                    <div class="icon">📊</div>
                    <h4>转换数据记录</h4>
                    <p>从JSON转换工具保存的积累数据</p>
                </div>
                <div class="source-card" data-source="upload" onclick="selectSource('upload')">
                    <div class="icon">📁</div>
                    <h4>文件上传</h4>
                    <p>上传JSON数据文件</p>
                </div>
                <div class="source-card" data-source="realtime" onclick="selectSource('realtime')">
                    <div class="icon">📡</div>
                    <h4>实时采集</h4>
                    <p>MQTT采集的实时数据</p>
                </div>
            </div>

            <div id="convertedSection">
                <div style="margin-top:20px;padding:20px;background:#f8f9fa;border-radius:10px;">
                    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:15px;">
                        <h4 style="color:#333;">选择转换记录</h4>
                        <button onclick="loadConvertedRecords()" class="btn btn-primary" style="padding:8px 16px;font-size:13px;">刷新</button>
                    </div>
                    <div id="convertedRecordsList" class="converted-list"></div>
                    <div id="selectedConvertedInfo" style="margin-top:12px;display:none;padding:12px;background:#e8eaf6;border-radius:8px;font-size:13px;">
                        已选: <strong id="selectedConvertedName"></strong> | 共 <span id="selectedConvertedRows">0</span> 条
                    </div>
                </div>
            </div>

            <div id="uploadSection" style="display:none;">
                <div class="upload-zone" id="dropZone" onclick="document.getElementById('fileInput').click()">
                    <p style="font-size:16px;color:#666;">点击或拖拽JSON文件到此处</p>
                    <input type="file" class="file-input" id="fileInput" multiple accept=".json">
                </div>
                <div id="fileList" style="margin-top:10px;"></div>
            </div>

            <div id="realtimeSection" style="display:none;">
                <div style="padding:25px;background:#f8f9fa;border-radius:10px;text-align:center;">
                    <p style="color:#666;margin-bottom:15px;">使用当前MQTT采集的实时数据进行推理</p>
                    <div id="realtimeStatus" style="font-size:13px;color:#888;">采集记录: 检查中...</div>
                </div>
            </div>

            <div style="margin-top:25px;">
                <button class="btn btn-primary" id="runBtn" onclick="runInference()">开始推理</button>
            </div>
        </div>

        <div class="loading" id="loading">
            <div class="spinner"></div>
            <p>正在预处理、训练并推理...</p>
        </div>

        <div class="result-section" id="resultSection">
            <div class="card">
                <h2>预处理与特征</h2>
                <div class="stats-grid">
                    <div class="stat-card">
                        <div class="value" id="preTotal">0</div>
                        <div class="label">原始行数</div>
                    </div>
                    <div class="stat-card">
                        <div class="value" id="preValid">0</div>
                        <div class="label">有效行数</div>
                    </div>
                    <div class="stat-card">
                        <div class="value" id="preMissing">0</div>
                        <div class="label">缺失填充</div>
                    </div>
                    <div class="stat-card">
                        <div class="value" id="preOutliers">0</div>
                        <div class="label">异常值剔除</div>
                    </div>
                </div>
                <h3 style="font-size:14px;color:#666;margin-bottom:10px;">特征衍生</h3>
                <p style="font-size:13px;color:#555;margin-bottom:10px;">
                    时间: 小时、星期、月份、是否工作日 | 运行: 运行时长、启停次数、负荷变化率 | 能效: 单位冷量能耗、COP变化率
                </p>
                <table class="feature-table" id="featureTable">
                    <thead><tr><th>特征</th><th>最小值</th><th>最大值</th><th>均值</th><th>标准差</th></tr></thead>
                    <tbody></tbody>
                </table>
            </div>

            <div class="card">
                <h2>模型信息</h2>
                <div id="modelInfo" style="font-size:14px;color:#555;"></div>
            </div>

            <div class="card">
                <h2>工况(冷负荷+干球+湿球+湿度)·控制变量·COP 多维关系</h2>
                <p style="font-size:13px;color:#666;margin-bottom:15px;">工况由冷负荷、干球温度、湿球温度、相对湿度区分，仅使用冷负荷&gt;0的数据；展示控制变量对COP的影响及高能效区间</p>
                <div style="margin-bottom:15px;">
                    <label style="font-size:13px;margin-right:8px;">选择控制变量:</label>
                    <select id="surfaceSelect" onchange="renderSelectedSurface()" style="padding:6px 12px;border:1px solid #ddd;border-radius:4px;font-size:13px;min-width:220px;"></select>
                </div>
                <div class="surface-charts" style="display:grid;grid-template-columns:1fr 1fr;gap:20px;">
                    <div>
                        <h4 style="font-size:14px;color:#333;margin-bottom:8px;">热力图 (负荷 vs 控制变量 → COP)</h4>
                        <div id="surfaceHeatmap" class="chart-wrapper" style="height:400px;"></div>
                    </div>
                    <div>
                        <h4 style="font-size:14px;color:#333;margin-bottom:8px;">3D 散点 (X=负荷 Y=控制变量 Z=COP)</h4>
                        <div id="surfaceScatter3d" class="chart-wrapper" style="height:400px;"></div>
                    </div>
                </div>
                <div id="ctrlHighEffIntervals" style="margin-top:20px;padding:15px;background:#e8f5e9;border-radius:8px;border-left:4px solid #2e7d32;">
                    <h4 style="font-size:14px;color:#1b5e20;margin-bottom:10px;">控制变量高能效区间</h4>
                    <div id="ctrlHighEffList"></div>
                </div>
            </div>

            <div class="card">
                <h2>多维可视化 - 高能效区间高亮</h2>
                <div class="chart-wrapper">
                    <div id="inferenceChart"></div>
                </div>
                <p style="margin-top:10px;font-size:13px;color:#666;">绿色高亮区间为推理出的高能效区间（前25% COP）</p>
            </div>

            <div class="card">
                <h2>高能效区间</h2>
                <div id="highEfficiencyRanges" class="range-list"></div>
            </div>
        </div>
    </div>

    <script>
        let currentSource = 'converted';
        let selectedRecordId = null;
        let selectedFiles = [];

        function selectSource(s) {
            currentSource = s;
            document.querySelectorAll('.source-card').forEach(c => c.classList.remove('active'));
            document.querySelector('.source-card[data-source="' + s + '"]').classList.add('active');
            document.getElementById('convertedSection').style.display = s === 'converted' ? 'block' : 'none';
            document.getElementById('uploadSection').style.display = s === 'upload' ? 'block' : 'none';
            document.getElementById('realtimeSection').style.display = s === 'realtime' ? 'block' : 'none';
            if (s === 'converted') loadConvertedRecords();
            if (s === 'realtime') checkRealtimeStatus();
        }

        async function loadConvertedRecords() {
            const resp = await fetch('/api/v1/performance-inference/converted-records');
            const json = await resp.json();
            const list = document.getElementById('convertedRecordsList');
            list.innerHTML = '';
            (json.data || []).forEach(r => {
                const el = document.createElement('div');
                el.className = 'converted-item' + (selectedRecordId === r.record_id ? ' selected' : '');
                el.innerHTML = '<div><strong>' + (r.name || r.record_id) + '</strong><br><span style="font-size:11px;color:#888;">' + r.total_rows + ' 条 · ' + (r.created_at || '') + '</span></div>';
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

        async function checkRealtimeStatus() {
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
            const list = document.getElementById('fileList');
            list.innerHTML = selectedFiles.map(f => f.name).join(', ');
        });

        async function runInference() {
            document.getElementById('loading').classList.add('show');
            document.getElementById('inputCard').style.opacity = '0.6';
            document.getElementById('runBtn').disabled = true;

            try {
                let resp;
                if (currentSource === 'converted') {
                    if (!selectedRecordId) { alert('请选择一条转换记录'); return; }
                    resp = await fetch('/api/v1/performance-inference/run-from-converted/' + selectedRecordId, { method: 'POST' });
                } else if (currentSource === 'upload') {
                    if (!selectedFiles.length) { alert('请选择文件'); return; }
                    const fd = new FormData();
                    selectedFiles.forEach(f => fd.append('files', f));
                    resp = await fetch('/api/v1/performance-inference/run-from-upload', { method: 'POST', body: fd });
                } else {
                    resp = await fetch('/api/v1/performance-inference/run-from-realtime', { method: 'POST' });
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
            const ps = data.preprocess_status || {};
            document.getElementById('preTotal').textContent = ps.total_rows || 0;
            document.getElementById('preValid').textContent = ps.valid_rows || 0;
            document.getElementById('preMissing').textContent = ps.missing_filled || 0;
            document.getElementById('preOutliers').textContent = ps.outliers_removed || 0;

            const tbody = document.querySelector('#featureTable tbody');
            tbody.innerHTML = '';
            (data.feature_stats || []).slice(0, 15).forEach(f => {
                const tr = document.createElement('tr');
                tr.innerHTML = '<td>' + f.feature_name + '</td><td>' + f.min_value + '</td><td>' + f.max_value + '</td><td>' + f.mean_value + '</td><td>' + f.std_value + '</td>';
                tbody.appendChild(tr);
            });

            const mi = data.model_info || {};
            document.getElementById('modelInfo').innerHTML = 
                '模型ID: ' + mi.model_id + ' | 样本数: ' + mi.sample_count + ' | 特征数: ' + mi.feature_count + ' | R2: ' + (mi.r2_score || '-') + 
                ' | 采集变量: ' + (data.collection_vars || []).join(', ').substring(0, 80) + '... | 控制变量: ' + (data.control_vars || []).join(', ');

            const ranges = data.high_efficiency_ranges || [];
            const rangeEl = document.getElementById('highEfficiencyRanges');
            rangeEl.innerHTML = ranges.length ? ranges.map(r =>
                '<div class="range-item"><span class="time">' + (r.start_time || '') + ' ~ ' + (r.end_time || '') + '</span><div class="cop">平均预测COP: ' + (r.avg_predicted_cop || 0).toFixed(3) + ' | 连续 ' + (r.count || 0) + ' 点</div></div>'
            ).join('') : '<p style="color:#888;">暂无连续高能效区间</p>';

            document.getElementById('resultSection').classList.add('show');
            document.getElementById('resultSection').scrollIntoView({ behavior: 'smooth' });

            const chartData = data.chart_data || {};
            const ts = chartData.timestamps || [];
            const cop = chartData.cop_series || [];
            const isHigh = chartData.is_high_efficiency || [];
            const rangesArr = chartData.high_efficiency_ranges || [];

            const chartDom = document.getElementById('inferenceChart');
            const chart = echarts.init(chartDom);
            const option = {
                title: { text: 'COP 时序（高能效区间高亮）', left: 'center' },
                grid: { left: '3%', right: '4%', bottom: '15%', top: '15%', containLabel: true },
                tooltip: {
                    trigger: 'axis',
                    formatter: function(params) {
                        const idx = params[0].dataIndex;
                        let html = (ts[idx] || '') + '<br/>预测COP: ' + (cop[idx] || 0).toFixed(3);
                        if (isHigh[idx]) html += '<br/><span style="color:#2e7d32;">高能效</span>';
                        return html;
                    }
                },
                xAxis: {
                    type: 'category',
                    data: ts.map(t => (t || '').substring(5, 16)),
                    axisLabel: { rotate: 45, interval: 'auto' },
                    axisPointer: { type: 'shadow' }
                },
                yAxis: { type: 'value', name: 'COP' },
                series: [
                    {
                        name: '预测COP',
                        type: 'line',
                        data: cop,
                        smooth: true,
                        lineStyle: { width: 2 },
                        itemStyle: { borderWidth: 1 },
                        markArea: rangesArr.length ? {
                            silent: true,
                            data: rangesArr.map(r => [
                                { xAxis: (r.start_index || 0), itemStyle: { color: 'rgba(46,125,50,0.25)' } },
                                { xAxis: Math.min((r.end_index || 0) + 1, Math.max(ts.length - 1, 0)), itemStyle: { color: 'rgba(46,125,50,0.25)' } }
                            ])
                        } : undefined
                    }
                ]
            };
            chart.setOption(option);
            chart.resize();
            setTimeout(() => chart.resize(), 100);
            window.addEventListener('resize', () => chart.resize());

            const surfaces = data.chart_data?.surfaces || [];
            const sel = document.getElementById('surfaceSelect');
            sel.innerHTML = surfaces.length ? surfaces.map((s, i) => 
                '<option value="' + i + '">' + s.chiller_name + ' | ' + s.x_axis + ' vs ' + s.y_axis + ' → COP</option>'
            ).join('') : '<option value="">暂无机组性能曲面数据</option>';
            window._surfacesData = surfaces;
            const intervals = data.chart_data?.high_efficiency_intervals || [];
            const intervEl = document.getElementById('ctrlHighEffList');
            intervEl.innerHTML = intervals.length ? intervals.map(i =>
                '<div style="margin-bottom:8px;font-size:13px;"><strong>' + i.control_var + '</strong>: ' +
                (i.high_efficiency_range || []).join(' ~ ') + ' ' + (i.unit || '') +
                ' &nbsp; 区间平均COP: ' + (i.avg_cop_in_range || 0).toFixed(3) +
                ' &nbsp; 样本: ' + (i.sample_count || 0) + '</div>'
            ).join('') : '<div style="color:#888;">暂无控制变量高能效区间数据</div>';

            if (surfaces.length) {
                renderSelectedSurface();
            } else {
                try {
                    echarts.init(document.getElementById('surfaceHeatmap')).clear();
                    echarts.init(document.getElementById('surfaceScatter3d')).clear();
                } catch(e) {}
            }
        }

        function renderSelectedSurface() {
            const surfaces = window._surfacesData || [];
            const idx = parseInt(document.getElementById('surfaceSelect').value, 10) || 0;
            const s = surfaces[idx];
            if (!s) return;

            const heatmapData = [];
            const hm = s.heatmap_data || [];
            for (let iy = 0; iy < hm.length; iy++) {
                for (let ix = 0; ix < (hm[iy] || []).length; ix++) {
                    const v = hm[iy][ix];
                    if (v != null) heatmapData.push([ix, iy, v]);
                }
            }

            const heatmapChart = echarts.init(document.getElementById('surfaceHeatmap'));
            heatmapChart.setOption({
                title: { text: s.chiller_name + ' 性能热力图', left: 'center', textStyle: { fontSize: 14 } },
                tooltip: { position: 'top', formatter: p => (s.x_labels?.[p.data[0]] || p.data[0]) + ' / ' + (s.y_labels?.[p.data[1]] || p.data[1]) + '<br/>COP: ' + p.data[2] },
                grid: { left: '12%', right: '8%', bottom: '15%', top: '15%' },
                xAxis: { type: 'category', data: s.x_labels || [], splitArea: { show: false } },
                yAxis: { type: 'category', data: s.y_labels || [], splitArea: { show: false } },
                visualMap: heatmapData.length ? { min: Math.min(...heatmapData.map(d=>d[2])), max: Math.max(...heatmapData.map(d=>d[2])), calculable: true, orient: 'vertical', left: 'left', inRange: { color: ['#e3f2fd','#1976d2','#0d47a1'] } } : {},
                series: [{ type: 'heatmap', data: heatmapData }]
            });
            heatmapChart.resize();
            window.addEventListener('resize', () => { heatmapChart.resize(); });

            const scatterData = (s.scatter3d || []).map(d => [d[0], d[1], d[2]]);
            const scatter3dChart = echarts.init(document.getElementById('surfaceScatter3d'));
            const scatter3dOpt = scatterData.length ? {
                title: { text: s.y_axis + ' vs COP', left: 'center', textStyle: { fontSize: 14 } },
                tooltip: {
                    formatter: function(p) {
                        let h = '冷负荷: ' + p.value[0].toFixed(2) + '<br/>' + s.y_axis + ': ' + p.value[1].toFixed(2) + '<br/>COP: ' + p.value[2].toFixed(3);
                        const env = (s.scatter3d_env || [])[p.dataIndex];
                        if (env) h += '<br/>工况: 干球' + env.dry + '°C 湿球' + env.wet + '°C 湿度' + env.hum + '%';
                        return h;
                    }
                },
                xAxis3D: { type: 'value', name: s.x_axis },
                yAxis3D: { type: 'value', name: s.y_axis },
                zAxis3D: { type: 'value', name: 'COP' },
                grid3D: { viewControl: { autoRotate: false }, width: '95%', height: '85%' },
                series: [{ type: 'scatter3D', data: scatterData, symbolSize: 4, itemStyle: { opacity: 0.8 } }]
            } : { title: { text: '无3D数据', left: 'center' } };
            scatter3dChart.setOption(scatter3dOpt);
            scatter3dChart.resize();
        }
    </script>
</body>
</html>'''
