"""
离线数据转换工具 - FastAPI路由
"""

from typing import List, Optional
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from fastapi.responses import HTMLResponse, StreamingResponse
import io

from app.modules.data_converter.schemas import (
    ConversionResult,
    ConversionTask,
    ConversionSummary,
)
from app.modules.data_converter.service import data_converter_service
from app.common.schemas import BaseResponse

router = APIRouter(prefix="/data-converter", tags=["离线数据转换"])


@router.get("/", response_class=HTMLResponse)
async def converter_page():
    """数据转换工具Web界面"""
    return get_converter_html()


@router.post("/upload", response_model=BaseResponse[ConversionTask])
async def upload_and_convert(
    files: List[UploadFile] = File(..., description="JSON文件列表"),
):
    """
    上传JSON文件并转换
    
    - 支持多文件上传
    - 支持JSONL格式(每行一个JSON)
    - 自动提取param字段作为数据列
    """
    if not files:
        raise HTTPException(status_code=400, detail="请上传至少一个文件")
    
    file_data = []
    for f in files:
        content = await f.read()
        try:
            text = content.decode('utf-8')
        except UnicodeDecodeError:
            text = content.decode('gbk', errors='ignore')
        
        file_data.append({
            "name": f.filename,
            "content": text,
        })
    
    result = await data_converter_service.convert_multiple_files(file_data)
    
    return BaseResponse.success(result, "转换完成")


@router.get("/tasks/{task_id}", response_model=BaseResponse[ConversionTask])
async def get_conversion_task(task_id: str):
    """获取转换任务详情"""
    result = await data_converter_service.get_task(task_id)
    if not result:
        raise HTTPException(status_code=404, detail="任务不存在")
    return BaseResponse.success(result)


@router.get("/tasks/{task_id}/summary", response_model=BaseResponse[ConversionSummary])
async def get_conversion_summary(task_id: str):
    """获取转换摘要"""
    result = await data_converter_service.get_summary(task_id)
    if not result:
        raise HTTPException(status_code=404, detail="任务不存在")
    return BaseResponse.success(result)


@router.get("/tasks/{task_id}/export/csv")
async def export_csv(task_id: str):
    """导出为CSV文件"""
    csv_content = await data_converter_service.export_to_csv(task_id)
    if not csv_content:
        raise HTTPException(status_code=404, detail="任务不存在")
    
    return StreamingResponse(
        io.StringIO(csv_content),
        media_type="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=converted_{task_id}.csv"
        }
    )


@router.post("/convert-local", response_model=BaseResponse[ConversionResult])
async def convert_local_file(file_path: str = Form(...)):
    """转换本地文件"""
    result = await data_converter_service.convert_local_file(file_path)
    return BaseResponse.success(result)


@router.post("/tasks/{task_id}/save")
async def save_conversion_record(
    task_id: str,
    name: str = None,
):
    """
    保存转换结果为持久化记录
    
    - task_id: 转换任务ID
    - name: 记录名称（可选，默认自动生成）
    """
    task = await data_converter_service.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    
    record_id = data_converter_service.save_conversion_result(task, name)
    
    return BaseResponse.success(
        {"record_id": record_id},
        "转换记录已保存"
    )


@router.get("/records")
async def get_saved_records():
    """获取所有保存的转换记录列表"""
    records = data_converter_service.get_saved_records()
    return BaseResponse.success({
        "records": records,
        "total": len(records),
    })


@router.get("/records/{record_id}")
async def get_record_detail(record_id: str):
    """获取转换记录详情（含数据行）"""
    record = data_converter_service.get_record_by_id(record_id)
    if not record:
        raise HTTPException(status_code=404, detail="记录不存在")
    return BaseResponse.success(record)


@router.get("/records/{record_id}/data")
async def get_record_data(record_id: str):
    """获取转换记录的数据行"""
    data = data_converter_service.get_record_data(record_id)
    if data is None:
        raise HTTPException(status_code=404, detail="记录不存在")
    
    record = data_converter_service.get_record_by_id(record_id)
    return BaseResponse.success({
        "record_id": record_id,
        "columns": record.get("columns", []),
        "rows": data,
        "total": len(data),
    })


@router.delete("/records/{record_id}")
async def delete_record(record_id: str):
    """删除转换记录"""
    success = data_converter_service.delete_record(record_id)
    if not success:
        raise HTTPException(status_code=404, detail="记录不存在")
    return BaseResponse.success(None, "记录已删除")


def get_converter_html() -> str:
    """返回转换工具HTML页面"""
    return '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>JSON数据转换工具</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }
        .container {
            max-width: 1400px;
            margin: 0 auto;
        }
        .header {
            text-align: center;
            color: white;
            margin-bottom: 30px;
        }
        .header h1 { font-size: 2.5rem; margin-bottom: 10px; }
        .header p { opacity: 0.9; }
        .card {
            background: white;
            border-radius: 16px;
            box-shadow: 0 20px 60px rgba(0,0,0,0.15);
            padding: 30px;
            margin-bottom: 20px;
        }
        .upload-zone {
            border: 3px dashed #ddd;
            border-radius: 12px;
            padding: 60px 20px;
            text-align: center;
            cursor: pointer;
            transition: all 0.3s;
            background: #fafafa;
        }
        .upload-zone:hover, .upload-zone.dragover {
            border-color: #667eea;
            background: #f0f4ff;
        }
        .upload-zone svg { width: 64px; height: 64px; color: #667eea; margin-bottom: 20px; }
        .upload-zone h3 { color: #333; margin-bottom: 10px; }
        .upload-zone p { color: #666; font-size: 14px; }
        .file-input { display: none; }
        .file-list {
            margin-top: 20px;
            max-height: 200px;
            overflow-y: auto;
        }
        .file-item {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 12px 16px;
            background: #f8f9fa;
            border-radius: 8px;
            margin-bottom: 8px;
        }
        .file-item .name { font-weight: 500; }
        .file-item .size { color: #666; font-size: 13px; }
        .file-item .remove {
            color: #dc3545;
            cursor: pointer;
            padding: 4px 8px;
        }
        .btn {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            padding: 14px 32px;
            border: none;
            border-radius: 8px;
            font-size: 16px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s;
        }
        .btn-primary {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
        }
        .btn-primary:hover { transform: translateY(-2px); box-shadow: 0 8px 25px rgba(102, 126, 234, 0.4); }
        .btn-primary:disabled { opacity: 0.5; cursor: not-allowed; transform: none; }
        .btn-secondary {
            background: #6c757d;
            color: white;
        }
        .btn-success {
            background: #28a745;
            color: white;
        }
        .actions { margin-top: 25px; display: flex; gap: 15px; justify-content: center; }
        .result-section { display: none; }
        .result-section.show { display: block; }
        .summary {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
            gap: 20px;
            margin-bottom: 25px;
        }
        .summary-item {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 20px;
            border-radius: 12px;
            text-align: center;
        }
        .summary-item .value { font-size: 2rem; font-weight: bold; }
        .summary-item .label { font-size: 13px; opacity: 0.9; margin-top: 5px; }
        .table-container {
            overflow-x: auto;
            max-height: 500px;
            border: 1px solid #dee2e6;
            border-radius: 8px;
        }
        table {
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
        }
        th, td {
            padding: 10px 12px;
            text-align: left;
            border-bottom: 1px solid #dee2e6;
            white-space: nowrap;
        }
        th {
            background: #f8f9fa;
            font-weight: 600;
            position: sticky;
            top: 0;
            z-index: 10;
        }
        tr:hover { background: #f8f9fa; }
        .tabs {
            display: flex;
            gap: 5px;
            margin-bottom: 20px;
            border-bottom: 2px solid #dee2e6;
            padding-bottom: 0;
        }
        .tab {
            padding: 12px 24px;
            cursor: pointer;
            border: none;
            background: none;
            font-size: 14px;
            font-weight: 500;
            color: #666;
            border-bottom: 3px solid transparent;
            margin-bottom: -2px;
            transition: all 0.3s;
        }
        .tab.active { color: #667eea; border-bottom-color: #667eea; }
        .tab:hover { color: #667eea; }
        .tab-content { display: none; }
        .tab-content.active { display: block; }
        .loading {
            display: none;
            text-align: center;
            padding: 40px;
        }
        .loading.show { display: block; }
        .spinner {
            width: 50px;
            height: 50px;
            border: 4px solid #f3f3f3;
            border-top: 4px solid #667eea;
            border-radius: 50%;
            animation: spin 1s linear infinite;
            margin: 0 auto 20px;
        }
        @keyframes spin { to { transform: rotate(360deg); } }
        .pagination {
            display: flex;
            justify-content: center;
            align-items: center;
            gap: 10px;
            margin-top: 20px;
        }
        .pagination button {
            padding: 8px 16px;
            border: 1px solid #dee2e6;
            background: white;
            border-radius: 6px;
            cursor: pointer;
        }
        .pagination button:disabled { opacity: 0.5; cursor: not-allowed; }
        .pagination span { color: #666; }
        .column-filter {
            margin-bottom: 15px;
            padding: 10px;
            background: #f8f9fa;
            border-radius: 8px;
            display: flex;
            gap: 15px;
            align-items: center;
            flex-wrap: wrap;
        }
        .column-filter input {
            padding: 8px 12px;
            border: 1px solid #dee2e6;
            border-radius: 6px;
            width: 300px;
        }
        .toggle-label {
            display: flex;
            align-items: center;
            gap: 8px;
            cursor: pointer;
            font-size: 14px;
        }
        .toggle-switch {
            width: 44px;
            height: 24px;
            background: #ccc;
            border-radius: 12px;
            position: relative;
            transition: 0.3s;
        }
        .toggle-switch.active { background: #667eea; }
        .toggle-switch::after {
            content: '';
            position: absolute;
            width: 20px;
            height: 20px;
            background: white;
            border-radius: 50%;
            top: 2px;
            left: 2px;
            transition: 0.3s;
        }
        .toggle-switch.active::after { left: 22px; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>JSON数据转换工具</h1>
            <p>上传JSON文件，自动转换为表格格式</p>
        </div>
        
        <!-- 历史转换记录 -->
        <div class="card" id="savedRecordsCard">
            <h2 style="display:flex;justify-content:space-between;align-items:center;">
                <span>已保存的数据记录</span>
                <button class="btn btn-secondary" onclick="loadSavedRecords()" style="padding:8px 16px;font-size:13px;">刷新</button>
            </h2>
            <div id="savedRecordsList"></div>
        </div>
        
        <div class="card" id="uploadCard">
            <div class="upload-zone" id="dropZone">
                <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
                </svg>
                <h3>拖拽文件到此处上传</h3>
                <p>或点击选择文件 (支持多个JSON文件)</p>
                <input type="file" class="file-input" id="fileInput" multiple accept=".json">
            </div>
            
            <div class="file-list" id="fileList"></div>
            
            <div class="actions">
                <button class="btn btn-primary" id="convertBtn" disabled>开始转换</button>
            </div>
        </div>
        
        <div class="loading" id="loading">
            <div class="spinner"></div>
            <p>正在转换数据...</p>
        </div>
        
        <div class="card result-section" id="resultSection">
            <div class="summary" id="summary"></div>
            
            <div class="actions" style="margin-bottom: 25px;">
                <button class="btn btn-success" id="exportBtn">导出CSV</button>
                <button class="btn btn-primary" id="saveRecordBtn" onclick="saveAsRecord()">保存为数据记录</button>
                <button class="btn btn-secondary" id="resetBtn">重新上传</button>
            </div>
            
            <div class="tabs" id="fileTabs"></div>
            
            <div id="tabContents"></div>
        </div>
    </div>

    <script>
        const dropZone = document.getElementById('dropZone');
        const fileInput = document.getElementById('fileInput');
        const fileList = document.getElementById('fileList');
        const convertBtn = document.getElementById('convertBtn');
        const loading = document.getElementById('loading');
        const uploadCard = document.getElementById('uploadCard');
        const resultSection = document.getElementById('resultSection');
        
        let selectedFiles = [];
        let currentTaskId = null;
        let currentResults = null;
        let filteredResults = {};  // 存储筛选后的数据
        let pageSize = 100;  // 每页行数（可变）
        let currentPages = {};
        let paramNameMap = {};
        let useChineseNames = true;
        let activeFilters = {};  // 存储当前激活的筛选条件 { index: [{col, op, val, id}, ...] }
        let sortConfig = {};  // 排序配置 { index: { column: '', direction: 'asc'|'desc' } }
        
        // 加载参数名称映射
        async function loadParamNames() {
            try {
                const response = await fetch('/api/v1/topology/param-names');
                const result = await response.json();
                if (result.code === 0) {
                    paramNameMap = result.data;
                }
            } catch (e) {
                console.log('无法加载参数名称映射');
            }
        }
        loadParamNames();
        
        function getDisplayName(col) {
            if (useChineseNames && paramNameMap[col]) {
                return paramNameMap[col];
            }
            return col;
        }

        dropZone.addEventListener('click', () => fileInput.click());
        
        dropZone.addEventListener('dragover', (e) => {
            e.preventDefault();
            dropZone.classList.add('dragover');
        });
        
        dropZone.addEventListener('dragleave', () => {
            dropZone.classList.remove('dragover');
        });
        
        dropZone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropZone.classList.remove('dragover');
            handleFiles(e.dataTransfer.files);
        });
        
        fileInput.addEventListener('change', (e) => {
            handleFiles(e.target.files);
        });
        
        function handleFiles(files) {
            for (let f of files) {
                if (f.name.endsWith('.json')) {
                    selectedFiles.push(f);
                }
            }
            renderFileList();
        }
        
        function renderFileList() {
            fileList.innerHTML = selectedFiles.map((f, i) => `
                <div class="file-item">
                    <span class="name">${f.name}</span>
                    <span class="size">${formatSize(f.size)}</span>
                    <span class="remove" onclick="removeFile(${i})">✕</span>
                </div>
            `).join('');
            convertBtn.disabled = selectedFiles.length === 0;
        }
        
        function removeFile(index) {
            selectedFiles.splice(index, 1);
            renderFileList();
        }
        
        function formatSize(bytes) {
            if (bytes < 1024) return bytes + ' B';
            if (bytes < 1024*1024) return (bytes/1024).toFixed(1) + ' KB';
            return (bytes/1024/1024).toFixed(1) + ' MB';
        }
        
        convertBtn.addEventListener('click', async () => {
            if (selectedFiles.length === 0) return;
            
            uploadCard.style.display = 'none';
            loading.classList.add('show');
            
            const formData = new FormData();
            selectedFiles.forEach(f => formData.append('files', f));
            
            try {
                const response = await fetch('/api/v1/data-converter/upload', {
                    method: 'POST',
                    body: formData
                });
                
                const result = await response.json();
                
                if (result.code === 0) {
                    currentTaskId = result.data.task_id;
                    currentResults = result.data.results;
                    showResults(result.data);
                } else {
                    alert('转换失败: ' + result.message);
                    resetUpload();
                }
            } catch (error) {
                alert('请求失败: ' + error.message);
                resetUpload();
            }
        });
        
        function showResults(task) {
            loading.classList.remove('show');
            resultSection.classList.add('show');
            
            let totalRows = 0;
            let allColumns = new Set();
            
            task.results.forEach(r => {
                totalRows += r.total_rows;
                r.columns.forEach(c => allColumns.add(c));
            });
            
            document.getElementById('summary').innerHTML = `
                <div class="summary-item">
                    <div class="value">${task.results.length}</div>
                    <div class="label">文件数</div>
                </div>
                <div class="summary-item">
                    <div class="value">${totalRows.toLocaleString()}</div>
                    <div class="label">总行数</div>
                </div>
                <div class="summary-item">
                    <div class="value">${allColumns.size}</div>
                    <div class="label">总列数</div>
                </div>
            `;
            
            const tabs = document.getElementById('fileTabs');
            const contents = document.getElementById('tabContents');
            
            tabs.innerHTML = task.results.map((r, i) => `
                <button class="tab ${i === 0 ? 'active' : ''}" data-index="${i}">
                    ${r.file_name} (${r.total_rows})
                </button>
            `).join('');
            
            contents.innerHTML = task.results.map((r, i) => `
                <div class="tab-content ${i === 0 ? 'active' : ''}" id="content-${i}">
                    <div class="column-filter">
                        <input type="text" placeholder="搜索列名..." onkeyup="filterColumns(${i}, this.value)" style="width:200px;">
                        <label class="toggle-label" onclick="toggleChineseNames(${i})">
                            <span>中文名称</span>
                            <div class="toggle-switch ${useChineseNames ? 'active' : ''}" id="toggle-${i}"></div>
                        </label>
                    </div>
                    <div class="column-filter" style="background:#e3f2fd;flex-direction:column;align-items:flex-start;gap:10px;">
                        <div style="display:flex;gap:10px;align-items:center;width:100%;">
                            <span style="font-weight:600;color:#1976d2;">数据筛选:</span>
                            <select id="filterCol-${i}" style="padding:8px 12px;border:1px solid #1976d2;border-radius:6px;min-width:180px;">
                                <option value="">选择筛选列...</option>
                            </select>
                            <select id="filterOp-${i}" style="padding:8px 12px;border:1px solid #1976d2;border-radius:6px;">
                                <option value="eq">等于</option>
                                <option value="ne">不等于</option>
                                <option value="gt">大于</option>
                                <option value="lt">小于</option>
                                <option value="gte">大于等于</option>
                                <option value="lte">小于等于</option>
                                <option value="contains">包含</option>
                            </select>
                            <input type="text" id="filterVal-${i}" placeholder="输入筛选值..." style="padding:8px 12px;border:1px solid #1976d2;border-radius:6px;width:150px;">
                            <button onclick="addFilterCondition(${i})" style="padding:8px 16px;background:#4caf50;color:#fff;border:none;border-radius:6px;cursor:pointer;">+ 添加条件</button>
                            <button onclick="applyFilters(${i})" style="padding:8px 16px;background:#1976d2;color:#fff;border:none;border-radius:6px;cursor:pointer;">应用筛选</button>
                            <button onclick="clearAllFilters(${i})" style="padding:8px 16px;background:#9e9e9e;color:#fff;border:none;border-radius:6px;cursor:pointer;">清除全部</button>
                        </div>
                        <div id="filterConditions-${i}" style="display:flex;flex-wrap:wrap;gap:8px;"></div>
                        <div id="filterInfo-${i}" style="font-size:12px;color:#666;"></div>
                    </div>
                    <div class="table-container" id="table-${i}"></div>
                    <div class="pagination" id="pagination-${i}"></div>
                </div>
            `).join('');
            
        function toggleChineseNames(index) {
            useChineseNames = !useChineseNames;
            document.querySelectorAll('.toggle-switch').forEach(el => {
                el.classList.toggle('active', useChineseNames);
            });
            task.results.forEach((r, i) => renderTable(i, r));
        }
            
            task.results.forEach((r, i) => {
                currentPages[i] = 1;
                filteredResults[i] = null;
                populateFilterColumns(i, r.columns);
                renderTable(i, r);
            });
            
            tabs.querySelectorAll('.tab').forEach(tab => {
                tab.addEventListener('click', () => {
                    tabs.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
                    contents.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
                    tab.classList.add('active');
                    document.getElementById(`content-${tab.dataset.index}`).classList.add('active');
                });
            });
        }
        
        function renderTable(index, result, filterText = '') {
            const container = document.getElementById(`table-${index}`);
            const page = currentPages[index];
            const start = (page - 1) * pageSize;
            const end = start + pageSize;
            
            // 应用排序
            let sortedRows = [...result.rows];
            const sort = sortConfig[index];
            if (sort && sort.column) {
                sortedRows.sort((a, b) => {
                    let valA = a[sort.column];
                    let valB = b[sort.column];
                    
                    // 处理 null/undefined
                    if (valA === null || valA === undefined) valA = '';
                    if (valB === null || valB === undefined) valB = '';
                    
                    // 数值比较
                    const numA = parseFloat(valA);
                    const numB = parseFloat(valB);
                    if (!isNaN(numA) && !isNaN(numB)) {
                        return sort.direction === 'asc' ? numA - numB : numB - numA;
                    }
                    
                    // 字符串比较
                    const strA = String(valA).toLowerCase();
                    const strB = String(valB).toLowerCase();
                    if (sort.direction === 'asc') {
                        return strA.localeCompare(strB);
                    } else {
                        return strB.localeCompare(strA);
                    }
                });
            }
            
            const pageRows = sortedRows.slice(start, end);
            
            let columns = result.columns;
            if (filterText) {
                columns = columns.filter(c => c.toLowerCase().includes(filterText.toLowerCase()));
            }
            
            let html = '<table><thead><tr>';
            columns.forEach(col => {
                const displayName = getDisplayName(col);
                const title = col !== displayName ? `title="${col}"` : '';
                const isSorted = sort && sort.column === col;
                const sortIcon = isSorted ? (sort.direction === 'asc' ? ' ↑' : ' ↓') : '';
                const sortStyle = isSorted ? 'background:#e8f4fd;' : '';
                html += `<th ${title} onclick="sortByColumn(${index}, '${col}')" style="cursor:pointer;user-select:none;${sortStyle}">${displayName}${sortIcon}</th>`;
            });
            html += '</tr></thead><tbody>';
            
            pageRows.forEach(row => {
                html += '<tr>';
                columns.forEach(col => {
                    let val = row[col];
                    if (val === undefined || val === null) val = '';
                    if (typeof val === 'boolean') val = val ? '是' : '否';
                    html += `<td>${val}</td>`;
                });
                html += '</tr>';
            });
            
            html += '</tbody></table>';
            container.innerHTML = html;
            
            const totalPages = Math.ceil(result.rows.length / pageSize);
            const paginationEl = document.getElementById(`pagination-${index}`);
            paginationEl.innerHTML = `
                <div style="display:flex;align-items:center;gap:8px;">
                    <span style="font-size:13px;color:#666;">每页</span>
                    <select onchange="changePageSize(${index}, this.value)" style="padding:6px 10px;border:1px solid #ddd;border-radius:4px;">
                        <option value="50" ${pageSize === 50 ? 'selected' : ''}>50</option>
                        <option value="100" ${pageSize === 100 ? 'selected' : ''}>100</option>
                        <option value="200" ${pageSize === 200 ? 'selected' : ''}>200</option>
                        <option value="500" ${pageSize === 500 ? 'selected' : ''}>500</option>
                    </select>
                    <span style="font-size:13px;color:#666;">行</span>
                </div>
                <button onclick="changePage(${index}, ${page - 1})" ${page <= 1 ? 'disabled' : ''}>上一页</button>
                <span style="display:flex;align-items:center;gap:6px;">
                    第 <input type="number" value="${page}" min="1" max="${totalPages}" 
                        onchange="goToPage(${index}, this.value, ${totalPages})" 
                        style="width:60px;padding:5px 8px;border:1px solid #ddd;border-radius:4px;text-align:center;"> 
                    / ${totalPages} 页 (共 ${result.rows.length} 行)
                </span>
                <button onclick="changePage(${index}, ${page + 1})" ${page >= totalPages ? 'disabled' : ''}>下一页</button>
            `;
        }
        
        function changePage(index, newPage) {
            currentPages[index] = newPage;
            const data = filteredResults[index] || currentResults[index];
            renderTable(index, data);
        }
        
        function changePageSize(index, size) {
            pageSize = parseInt(size);
            currentPages[index] = 1;  // 重置到第一页
            const data = filteredResults[index] || currentResults[index];
            renderTable(index, data);
        }
        
        function goToPage(index, pageNum, totalPages) {
            let page = parseInt(pageNum);
            if (isNaN(page) || page < 1) page = 1;
            if (page > totalPages) page = totalPages;
            changePage(index, page);
        }
        
        function sortByColumn(index, column) {
            const current = sortConfig[index];
            if (current && current.column === column) {
                // 切换排序方向或取消排序
                if (current.direction === 'asc') {
                    sortConfig[index] = { column: column, direction: 'desc' };
                } else {
                    sortConfig[index] = null;  // 取消排序
                }
            } else {
                // 新列，默认升序
                sortConfig[index] = { column: column, direction: 'asc' };
            }
            currentPages[index] = 1;  // 重置到第一页
            const data = filteredResults[index] || currentResults[index];
            renderTable(index, data);
        }
        
        function filterColumns(index, text) {
            const data = filteredResults[index] || currentResults[index];
            renderTable(index, data, text);
        }
        
        function populateFilterColumns(index, columns) {
            const select = document.getElementById(`filterCol-${index}`);
            if (!select) return;
            select.innerHTML = '<option value="">选择筛选列...</option>' + 
                columns.map(c => `<option value="${c}">${getDisplayName(c)}</option>`).join('');
            activeFilters[index] = [];
        }
        
        const opLabels = { eq: '=', ne: '≠', gt: '>', lt: '<', gte: '≥', lte: '≤', contains: '包含' };
        let filterIdCounter = 0;
        
        function addFilterCondition(index) {
            const col = document.getElementById(`filterCol-${index}`).value;
            const op = document.getElementById(`filterOp-${index}`).value;
            const val = document.getElementById(`filterVal-${index}`).value;
            
            if (!col) {
                alert('请选择筛选列');
                return;
            }
            if (val === '') {
                alert('请输入筛选值');
                return;
            }
            
            const filterId = ++filterIdCounter;
            if (!activeFilters[index]) activeFilters[index] = [];
            activeFilters[index].push({ col, op, val, id: filterId });
            
            renderFilterConditions(index);
            
            // 清空输入
            document.getElementById(`filterCol-${index}`).value = '';
            document.getElementById(`filterVal-${index}`).value = '';
        }
        
        function removeFilterCondition(index, filterId) {
            activeFilters[index] = activeFilters[index].filter(f => f.id !== filterId);
            renderFilterConditions(index);
            // 自动重新应用筛选
            if (activeFilters[index].length > 0) {
                applyFilters(index);
            } else {
                clearAllFilters(index);
            }
        }
        
        function renderFilterConditions(index) {
            const container = document.getElementById(`filterConditions-${index}`);
            if (!container) return;
            
            const conditions = activeFilters[index] || [];
            container.innerHTML = conditions.map(f => 
                `<div style="display:inline-flex;align-items:center;gap:6px;padding:6px 10px;background:#fff;border:1px solid #1976d2;border-radius:20px;font-size:12px;">
                    <span style="color:#1976d2;font-weight:500;">${getDisplayName(f.col)}</span>
                    <span style="color:#666;">${opLabels[f.op]}</span>
                    <span style="color:#333;font-weight:600;">${f.val}</span>
                    <span onclick="removeFilterCondition(${index}, ${f.id})" style="cursor:pointer;color:#f44336;font-weight:bold;margin-left:4px;">×</span>
                </div>`
            ).join('');
        }
        
        function applyFilters(index) {
            const conditions = activeFilters[index] || [];
            if (conditions.length === 0) {
                clearAllFilters(index);
                return;
            }
            
            const originalData = currentResults[index];
            let filteredRows = originalData.rows;
            
            // 应用所有筛选条件（AND逻辑）
            filteredRows = filteredRows.filter(row => {
                return conditions.every(cond => {
                    const cellVal = row[cond.col];
                    if (cellVal === undefined || cellVal === null) return false;
                    
                    const numVal = parseFloat(cond.val);
                    const cellNum = parseFloat(cellVal);
                    const isNumeric = !isNaN(numVal) && !isNaN(cellNum);
                    
                    switch(cond.op) {
                        case 'eq':
                            return isNumeric ? cellNum === numVal : String(cellVal) === cond.val;
                        case 'ne':
                            return isNumeric ? cellNum !== numVal : String(cellVal) !== cond.val;
                        case 'gt':
                            return isNumeric && cellNum > numVal;
                        case 'lt':
                            return isNumeric && cellNum < numVal;
                        case 'gte':
                            return isNumeric && cellNum >= numVal;
                        case 'lte':
                            return isNumeric && cellNum <= numVal;
                        case 'contains':
                            return String(cellVal).toLowerCase().includes(cond.val.toLowerCase());
                        default:
                            return true;
                    }
                });
            });
            
            filteredResults[index] = {
                ...originalData,
                rows: filteredRows,
                total_rows: filteredRows.length
            };
            
            currentPages[index] = 1;
            
            const condDesc = conditions.map(c => `${getDisplayName(c.col)} ${opLabels[c.op]} ${c.val}`).join(' AND ');
            document.getElementById(`filterInfo-${index}`).innerHTML = 
                `<strong>筛选结果:</strong> ${filteredRows.length} / ${originalData.rows.length} 条记录`;
            
            renderTable(index, filteredResults[index]);
        }
        
        function clearAllFilters(index) {
            activeFilters[index] = [];
            delete filteredResults[index];
            currentPages[index] = 1;
            
            document.getElementById(`filterCol-${index}`).value = '';
            document.getElementById(`filterVal-${index}`).value = '';
            document.getElementById(`filterConditions-${index}`).innerHTML = '';
            document.getElementById(`filterInfo-${index}`).innerHTML = '';
            
            renderTable(index, currentResults[index]);
        }
        
        document.getElementById('exportBtn').addEventListener('click', () => {
            if (currentTaskId) {
                window.location.href = `/api/v1/data-converter/tasks/${currentTaskId}/export/csv`;
            }
        });
        
        document.getElementById('resetBtn').addEventListener('click', resetUpload);
        
        // 保存为数据记录
        async function saveAsRecord() {
            if (!currentTaskId) {
                alert('没有可保存的转换数据');
                return;
            }
            
            const name = prompt('请输入记录名称（可选）:', `数据记录_${new Date().toISOString().slice(0,10)}`);
            if (name === null) return;  // 取消
            
            try {
                const response = await fetch(`/api/v1/data-converter/tasks/${currentTaskId}/save?name=${encodeURIComponent(name)}`, {
                    method: 'POST'
                });
                const result = await response.json();
                
                if (result.code === 0) {
                    alert('记录已保存！可在能效诊断的采集数据中使用。');
                    loadSavedRecords();
                } else {
                    alert('保存失败: ' + result.message);
                }
            } catch (error) {
                alert('保存失败: ' + error.message);
            }
        }
        
        // 加载已保存的记录
        async function loadSavedRecords() {
            try {
                const response = await fetch('/api/v1/data-converter/records');
                const result = await response.json();
                
                if (result.code === 0) {
                    renderSavedRecords(result.data.records);
                }
            } catch (error) {
                console.error('加载记录失败:', error);
            }
        }
        
        // 渲染已保存的记录列表
        function renderSavedRecords(records) {
            const container = document.getElementById('savedRecordsList');
            
            if (!records || records.length === 0) {
                container.innerHTML = '<div style="text-align:center;padding:30px;color:#888;">暂无保存的数据记录<br><small>转换数据后点击"保存为数据记录"</small></div>';
                return;
            }
            
            container.innerHTML = `
                <div style="display:grid;grid-template-columns:repeat(auto-fill, minmax(300px, 1fr));gap:15px;">
                    ${records.map(r => `
                        <div style="padding:15px;background:#f8f9fa;border-radius:10px;border-left:4px solid #667eea;">
                            <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:10px;">
                                <div>
                                    <div style="font-weight:600;color:#333;margin-bottom:5px;">${r.name}</div>
                                    <div style="font-size:11px;color:#888;">${r.created_at ? r.created_at.replace('T', ' ').slice(0, 19) : ''}</div>
                                </div>
                                <button onclick="deleteRecord('${r.record_id}')" style="background:#dc3545;color:#fff;border:none;padding:4px 10px;border-radius:4px;cursor:pointer;font-size:12px;">删除</button>
                            </div>
                            <div style="display:flex;gap:20px;font-size:13px;">
                                <div><span style="color:#888;">文件:</span> <strong>${(r.file_names || []).length}</strong></div>
                                <div><span style="color:#888;">行数:</span> <strong>${r.total_rows}</strong></div>
                                <div><span style="color:#888;">列数:</span> <strong>${r.total_columns}</strong></div>
                            </div>
                            <div style="margin-top:10px;font-size:11px;color:#666;">
                                ${(r.file_names || []).slice(0, 3).join(', ')}${(r.file_names || []).length > 3 ? '...' : ''}
                            </div>
                            <div style="margin-top:10px;">
                                <button onclick="viewRecord('${r.record_id}')" style="background:#667eea;color:#fff;border:none;padding:6px 12px;border-radius:4px;cursor:pointer;font-size:12px;margin-right:8px;">查看数据</button>
                                <span style="font-size:11px;color:#667eea;">ID: ${r.record_id}</span>
                            </div>
                        </div>
                    `).join('')}
                </div>
            `;
        }
        
        // 删除记录
        async function deleteRecord(recordId) {
            if (!confirm('确定要删除这条记录吗？此操作不可恢复。')) return;
            
            try {
                const response = await fetch(`/api/v1/data-converter/records/${recordId}`, {
                    method: 'DELETE'
                });
                const result = await response.json();
                
                if (result.code === 0) {
                    loadSavedRecords();
                } else {
                    alert('删除失败: ' + result.message);
                }
            } catch (error) {
                alert('删除失败: ' + error.message);
            }
        }
        
        // 查看记录数据
        async function viewRecord(recordId) {
            try {
                const response = await fetch(`/api/v1/data-converter/records/${recordId}`);
                const result = await response.json();
                
                if (result.code === 0) {
                    const record = result.data;
                    // 模拟显示为转换结果
                    currentTaskId = null;  // 清除taskId，因为这是已保存的记录
                    currentResults = [{
                        file_name: record.name,
                        total_rows: record.total_rows,
                        columns: record.columns,
                        rows: record.rows,
                        errors: []
                    }];
                    
                    // 显示结果
                    uploadCard.style.display = 'none';
                    resultSection.classList.add('show');
                    
                    document.getElementById('summary').innerHTML = `
                        <div class="summary-item">
                            <div class="value">1</div>
                            <div class="label">记录</div>
                        </div>
                        <div class="summary-item">
                            <div class="value">${record.total_rows.toLocaleString()}</div>
                            <div class="label">总行数</div>
                        </div>
                        <div class="summary-item">
                            <div class="value">${record.total_columns}</div>
                            <div class="label">总列数</div>
                        </div>
                    `;
                    
                    document.getElementById('fileTabs').innerHTML = `
                        <button class="tab active" data-index="0">${record.name} (${record.total_rows})</button>
                    `;
                    
                    document.getElementById('tabContents').innerHTML = `
                        <div class="tab-content active" id="content-0">
                            <div class="column-filter">
                                <input type="text" placeholder="搜索列名..." onkeyup="filterColumns(0, this.value)" style="width:200px;">
                            </div>
                            <div class="table-container" id="table-0"></div>
                            <div class="pagination" id="pagination-0"></div>
                        </div>
                    `;
                    
                    currentPages[0] = 1;
                    filteredResults = {};
                    renderTable(0, currentResults[0]);
                    
                    // 隐藏保存按钮（已经是保存的记录）
                    document.getElementById('saveRecordBtn').style.display = 'none';
                }
            } catch (error) {
                alert('加载失败: ' + error.message);
            }
        }
        
        // 页面加载时加载已保存的记录
        loadSavedRecords();
        
        function resetUpload() {
            selectedFiles = [];
            currentTaskId = null;
            currentResults = null;
            filteredResults = {};
            activeFilters = {};
            currentPages = {};
            fileList.innerHTML = '';
            fileInput.value = '';
            convertBtn.disabled = true;
            loading.classList.remove('show');
            resultSection.classList.remove('show');
            uploadCard.style.display = 'block';
            document.getElementById('saveRecordBtn').style.display = 'inline-flex';
            loadSavedRecords();
        }
    </script>
</body>
</html>'''
