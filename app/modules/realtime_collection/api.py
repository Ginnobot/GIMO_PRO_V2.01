"""
实时数据采集模块 - API路由
"""

from typing import Optional
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

from app.modules.realtime_collection.service import realtime_collection_service
from app.modules.topology.service import topology_service
from app.common.schemas import BaseResponse

router = APIRouter(prefix="/realtime-collection", tags=["实时数据采集"])


@router.get("/", response_class=HTMLResponse)
async def realtime_page():
    """实时数据采集Web界面"""
    return get_realtime_html()


@router.post("/connect")
async def connect_mqtt(
    broker_host: Optional[str] = None,
    broker_port: Optional[int] = None,
    topic: Optional[str] = None,
):
    """
    连接MQTT服务器
    
    默认配置:
    - 地址: 47.115.76.139:6015
    - 主题: report/nsdata
    """
    success = await realtime_collection_service.connect(
        broker_host=broker_host,
        broker_port=broker_port,
        topic=topic,
    )
    
    if success:
        return BaseResponse.success(
            realtime_collection_service.statistics,
            "MQTT连接成功"
        )
    else:
        raise HTTPException(status_code=500, detail="MQTT连接失败")


@router.post("/disconnect")
async def disconnect_mqtt():
    """断开MQTT连接"""
    await realtime_collection_service.disconnect()
    return BaseResponse.success(None, "已断开连接")


@router.post("/auto-connect")
async def set_auto_connect(enabled: bool = True):
    """
    设置是否在服务重启时自动连接MQTT
    
    - enabled: True=启用自动连接, False=禁用自动连接
    """
    result = realtime_collection_service.set_auto_connect(enabled)
    return BaseResponse.success(
        {"auto_connect": result},
        f"自动连接已{'启用' if result else '禁用'}"
    )


@router.get("/auto-connect")
async def get_auto_connect():
    """获取自动连接设置状态"""
    enabled = realtime_collection_service.get_auto_connect()
    return BaseResponse.success({"auto_connect": enabled})


@router.get("/status")
async def get_status():
    """获取连接状态和统计信息"""
    stats = await realtime_collection_service.get_statistics()
    return BaseResponse.success(stats)


@router.get("/records")
async def get_records(
    limit: int = 100,
    offset: int = 0,
):
    """获取采集记录"""
    records = await realtime_collection_service.get_records(limit=limit, offset=offset)
    columns = await realtime_collection_service.get_columns()
    total = await realtime_collection_service.get_record_count()
    
    column_names = _get_column_name_map(columns)
    
    return BaseResponse.success({
        "records": records,
        "columns": columns,
        "column_names": column_names,
        "total": total,
        "limit": limit,
        "offset": offset,
    })


@router.get("/records/all")
async def get_all_records():
    """获取所有采集记录"""
    records = await realtime_collection_service.get_all_records()
    columns = await realtime_collection_service.get_columns()
    
    column_names = _get_column_name_map(columns)
    
    return BaseResponse.success({
        "records": records,
        "columns": columns,
        "column_names": column_names,
        "total": len(records),
    })


@router.delete("/records")
async def clear_records():
    """
    清空采集记录（手动清除）
    
    此操作将删除数据库中所有采集记录
    """
    await realtime_collection_service.clear_records()
    return BaseResponse.success(None, "已清空所有记录")


@router.post("/save")
async def save_records():
    """数据库模式下记录已实时落库，此接口保留用于兼容"""
    stats = await realtime_collection_service.get_statistics()
    return BaseResponse.success({
        "record_count": stats["record_count"],
        "total_records_ever": stats.get("total_records_ever", 0),
    }, "记录已保存")


def _get_column_name_map(columns: list) -> dict:
    """
    获取列名的中文映射
    
    内置列名映射 + topology配置中的参数名称
    """
    # 内置列名中文映射
    builtin_names = {
        "_row_index": "序号",
        "_receive_time": "接收时间",
        "_topic": "主题",
        "site_id": "站点ID",
        "timestamp": "数据时间",
        "data_version": "数据版本",
    }
    
    # 获取topology配置的参数名称映射
    param_names = topology_service.get_all_param_names()
    
    # 合并映射
    name_map = {}
    for col in columns:
        if col in builtin_names:
            name_map[col] = builtin_names[col]
        elif col in param_names:
            name_map[col] = param_names[col]
        else:
            name_map[col] = col
    
    return name_map


def get_realtime_html() -> str:
    """返回实时数据采集Web界面"""
    return '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>实时数据采集 - MQTT订阅</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            background: linear-gradient(135deg, #1a5276 0%, #2980b9 100%);
            min-height: 100vh;
            padding: 20px;
        }
        .container { max-width: 1600px; margin: 0 auto; }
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
        .card h2 { color: #1a5276; margin-bottom: 20px; font-size: 1.3rem; border-bottom: 2px solid #eee; padding-bottom: 10px; }
        
        .config-form { display: grid; grid-template-columns: 1fr 100px 1fr auto auto; gap: 15px; align-items: end; }
        .form-group { display: flex; flex-direction: column; }
        .form-group label { font-size: 13px; color: #666; margin-bottom: 5px; }
        .form-group input {
            padding: 10px 15px; border: 1px solid #ddd; border-radius: 6px;
            font-size: 14px;
        }
        .form-group input:focus { outline: none; border-color: #1a5276; }
        
        .btn {
            padding: 10px 20px; border: none; border-radius: 6px;
            font-size: 14px; font-weight: 600; cursor: pointer; transition: all 0.3s;
        }
        .btn-primary { background: linear-gradient(135deg, #1a5276, #2980b9); color: white; }
        .btn-primary:hover { transform: translateY(-2px); box-shadow: 0 5px 20px rgba(26,82,118,0.4); }
        .btn-danger { background: #dc3545; color: white; }
        .btn-secondary { background: #6c757d; color: white; }
        
        .status-bar {
            display: flex; justify-content: space-between; align-items: center;
            padding: 15px 20px; background: #f8f9fa; border-radius: 8px; margin-bottom: 20px;
        }
        .status-indicator {
            display: flex; align-items: center; gap: 10px;
        }
        .status-dot {
            width: 12px; height: 12px; border-radius: 50%;
            animation: pulse 2s infinite;
        }
        .status-dot.connected { background: #28a745; }
        .status-dot.disconnected { background: #dc3545; }
        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.5; }
        }
        .stats { display: flex; gap: 30px; }
        .stat-item { text-align: center; }
        .stat-value { font-size: 1.5rem; font-weight: bold; color: #1a5276; }
        .stat-label { font-size: 12px; color: #888; }
        
        .table-container { overflow-x: auto; max-height: 600px; }
        table { width: 100%; border-collapse: collapse; font-size: 13px; }
        th, td { padding: 10px 12px; text-align: left; border-bottom: 1px solid #eee; white-space: nowrap; }
        th { background: #f8f9fa; font-weight: 600; color: #333; position: sticky; top: 0; z-index: 10; }
        tr:hover { background: #f5f9fc; }
        .new-row { animation: highlight 2s ease-out; }
        @keyframes highlight {
            0% { background: #d4edda; }
            100% { background: transparent; }
        }
        
        .empty-state { text-align: center; padding: 60px 20px; color: #888; }
        .empty-state svg { width: 80px; height: 80px; opacity: 0.3; margin-bottom: 20px; }
        
        .toolbar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px; }
        .record-count { font-size: 14px; color: #666; }
        .auto-refresh {
            display: flex; align-items: center; gap: 8px; font-size: 13px; color: #666;
        }
        .auto-refresh input { width: 16px; height: 16px; }
        
        .pagination { display: flex; justify-content: center; gap: 10px; margin-top: 20px; }
        .pagination button {
            padding: 8px 16px; border: 1px solid #ddd; border-radius: 4px;
            background: white; cursor: pointer; font-size: 13px;
        }
        .pagination button:hover { background: #f5f5f5; }
        .pagination button:disabled { opacity: 0.5; cursor: not-allowed; }
        .pagination .current { background: #1a5276; color: white; border-color: #1a5276; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>实时数据采集</h1>
            <p>通过MQTT协议实时订阅能源数据</p>
        </div>
        
        <div class="card">
            <h2>MQTT连接配置</h2>
            <div class="config-form">
                <div class="form-group">
                    <label>Broker地址</label>
                    <input type="text" id="brokerHost" value="47.115.76.139" placeholder="MQTT服务器地址">
                </div>
                <div class="form-group">
                    <label>端口</label>
                    <input type="number" id="brokerPort" value="6015" placeholder="端口">
                </div>
                <div class="form-group">
                    <label>订阅主题</label>
                    <input type="text" id="topic" value="report/nsdata" placeholder="订阅主题">
                </div>
                <button class="btn btn-primary" id="connectBtn" onclick="toggleConnection()">连接</button>
                <button class="btn btn-secondary" onclick="saveRecords()">保存记录</button>
                <button class="btn btn-danger" onclick="clearRecords()">清空记录</button>
            </div>
            <div style="margin-top:15px;padding:12px 15px;background:#e3f2fd;border-radius:8px;display:flex;align-items:center;gap:15px;">
                <label style="display:flex;align-items:center;gap:8px;cursor:pointer;font-size:14px;">
                    <input type="checkbox" id="autoConnectCheckbox" onchange="toggleAutoConnect()" style="width:18px;height:18px;cursor:pointer;">
                    <span style="color:#1976d2;font-weight:500;">下次启动服务时自动连接</span>
                </label>
                <span id="autoConnectStatus" style="font-size:12px;color:#666;"></span>
            </div>
        </div>
        
        <div class="card">
            <div class="status-bar">
                <div class="status-indicator" style="flex-wrap: wrap; gap: 12px;">
                    <div style="display: flex; align-items: center; gap: 10px;">
                        <div class="status-dot disconnected" id="statusDot"></div>
                        <span id="statusText">未连接</span>
                    </div>
                    <span id="dbStatus" style="flex-shrink: 0; padding: 4px 10px; border-radius: 4px; font-size: 12px; background: #e0e0e0; color: #666; font-weight: 500;">数据库: 检测中</span>
                </div>
                <div class="stats">
                    <div class="stat-item">
                        <div class="stat-value" id="messageCount">0</div>
                        <div class="stat-label">本次消息</div>
                    </div>
                    <div class="stat-item">
                        <div class="stat-value" id="bytesReceived">0</div>
                        <div class="stat-label">接收字节</div>
                    </div>
                    <div class="stat-item">
                        <div class="stat-value" id="recordCount">0</div>
                        <div class="stat-label">当前记录</div>
                    </div>
                    <div class="stat-item">
                        <div class="stat-value" id="totalRecords">0</div>
                        <div class="stat-label">历史总计</div>
                    </div>
                    <div class="stat-item">
                        <div class="stat-value" id="lastMessageTime">--</div>
                        <div class="stat-label">最后消息</div>
                    </div>
                </div>
            </div>
            
            <div class="toolbar">
                <div class="record-count">
                    显示 <span id="showingCount">0</span> 条记录
                    <span id="storageInfo" style="margin-left: 15px; font-size: 12px;"></span>
                </div>
                <div class="auto-refresh">
                    <input type="checkbox" id="autoRefresh" checked>
                    <label for="autoRefresh">自动刷新 (2秒)</label>
                </div>
            </div>
            
            <div class="table-container" id="tableContainer">
                <div class="empty-state">
                    <svg viewBox="0 0 24 24" fill="#1a5276"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-1 17.93c-3.95-.49-7-3.85-7-7.93 0-.62.08-1.21.21-1.79L9 15v1c0 1.1.9 2 2 2v1.93zm6.9-2.54c-.26-.81-1-1.39-1.9-1.39h-1v-3c0-.55-.45-1-1-1H8v-2h2c.55 0 1-.45 1-1V7h2c1.1 0 2-.9 2-2v-.41c2.93 1.19 5 4.06 5 7.41 0 2.08-.8 3.97-2.1 5.39z"/></svg>
                    <h3>等待数据...</h3>
                    <p>连接MQTT服务器后，接收到的数据将在此显示</p>
                </div>
            </div>
            
            <div class="pagination" id="pagination" style="display:none;">
                <button onclick="changePage(-1)" id="prevBtn">上一页</button>
                <button class="current" id="pageInfo">1</button>
                <button onclick="changePage(1)" id="nextBtn">下一页</button>
            </div>
        </div>
    </div>

    <script>
        let isConnected = false;
        let refreshInterval = null;
        let currentPage = 1;
        const pageSize = 50;
        let totalRecords = 0;
        let lastRecordCount = 0;
        
        async function toggleConnection() {
            const btn = document.getElementById('connectBtn');
            
            if (isConnected) {
                await fetch('/api/v1/realtime-collection/disconnect', { method: 'POST' });
                isConnected = false;
                updateConnectionUI();
                stopAutoRefresh();
            } else {
                btn.disabled = true;
                btn.textContent = '连接中...';
                
                const host = document.getElementById('brokerHost').value;
                const port = document.getElementById('brokerPort').value;
                const topic = document.getElementById('topic').value;
                
                try {
                    const response = await fetch(
                        `/api/v1/realtime-collection/connect?broker_host=${host}&broker_port=${port}&topic=${encodeURIComponent(topic)}`,
                        { method: 'POST' }
                    );
                    const result = await response.json();
                    
                    if (result.code === 0) {
                        isConnected = true;
                        startAutoRefresh();
                    } else {
                        alert('连接失败: ' + result.message);
                    }
                } catch (error) {
                    alert('连接失败: ' + error.message);
                }
                
                updateConnectionUI();
            }
        }
        
        function updateConnectionUI() {
            const btn = document.getElementById('connectBtn');
            const dot = document.getElementById('statusDot');
            const text = document.getElementById('statusText');
            
            btn.disabled = false;
            
            if (isConnected) {
                btn.textContent = '断开';
                btn.className = 'btn btn-danger';
                dot.className = 'status-dot connected';
                text.textContent = '已连接';
            } else {
                btn.textContent = '连接';
                btn.className = 'btn btn-primary';
                dot.className = 'status-dot disconnected';
                text.textContent = '未连接';
            }
        }
        
        async function fetchStatus() {
            try {
                const response = await fetch('/api/v1/realtime-collection/status');
                const result = await response.json();
                
                if (result.code === 0) {
                    const stats = result.data;
                    isConnected = stats.is_connected;
                    updateConnectionUI();
                    if (isConnected && document.getElementById('autoRefresh').checked) {
                        startAutoRefresh();
                    }
                    
                    document.getElementById('messageCount').textContent = stats.messages_received || 0;
                    document.getElementById('bytesReceived').textContent = formatBytes(stats.bytes_received || 0);
                    document.getElementById('recordCount').textContent = stats.record_count || 0;
                    document.getElementById('totalRecords').textContent = stats.total_records_ever || stats.record_count || 0;
                    
                    const dbEl = document.getElementById('dbStatus');
                    const storageEl = document.getElementById('storageInfo');
                    if (dbEl && storageEl) {
                        if (stats.db_connected === true) {
                            dbEl.textContent = '数据库: 已连接';
                            dbEl.style.background = '#d4edda';
                            dbEl.style.color = '#155724';
                            storageEl.textContent = '存储: 数据库';
                            storageEl.style.color = '#28a745';
                        } else {
                            dbEl.textContent = '数据库: 未连接 (文件存储)';
                            dbEl.style.background = '#fff3cd';
                            dbEl.style.color = '#856404';
                            storageEl.textContent = '存储: 文件 (mqtt_records.json)';
                            storageEl.style.color = '#856404';
                        }
                    }
                    
                    if (stats.last_message_time) {
                        const time = new Date(stats.last_message_time);
                        document.getElementById('lastMessageTime').textContent = 
                            time.toLocaleTimeString('zh-CN');
                    }
                    
                    // 检查是否有新记录
                    if (stats.record_count > lastRecordCount) {
                        fetchRecords();
                    }
                    lastRecordCount = stats.record_count;
                }
            } catch (error) {
                console.error('获取状态失败:', error);
            }
        }
        
        let columnNameMap = {};
        
        async function fetchRecords() {
            try {
                const offset = (currentPage - 1) * pageSize;
                const response = await fetch(`/api/v1/realtime-collection/records?limit=${pageSize}&offset=${offset}`);
                const result = await response.json();
                
                if (result.code === 0) {
                    columnNameMap = result.data.column_names || {};
                    renderTable(result.data.records, result.data.columns);
                    totalRecords = result.data.total;
                    updatePagination();
                }
            } catch (error) {
                console.error('获取记录失败:', error);
            }
        }
        
        function renderTable(records, columns) {
            const container = document.getElementById('tableContainer');
            document.getElementById('showingCount').textContent = records.length;
            
            if (!records || records.length === 0) {
                container.innerHTML = `
                    <div class="empty-state">
                        <svg viewBox="0 0 24 24" fill="#1a5276"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-1 17.93c-3.95-.49-7-3.85-7-7.93 0-.62.08-1.21.21-1.79L9 15v1c0 1.1.9 2 2 2v1.93zm6.9-2.54c-.26-.81-1-1.39-1.9-1.39h-1v-3c0-.55-.45-1-1-1H8v-2h2c.55 0 1-.45 1-1V7h2c1.1 0 2-.9 2-2v-.41c2.93 1.19 5 4.06 5 7.41 0 2.08-.8 3.97-2.1 5.39z"/></svg>
                        <h3>等待数据...</h3>
                        <p>连接MQTT服务器后，接收到的数据将在此显示</p>
                    </div>
                `;
                return;
            }
            
            // 过滤掉内部字段用于显示
            const displayColumns = columns.filter(c => !c.startsWith('_') || c === '_receive_time');
            
            let html = '<table><thead><tr>';
            html += '<th>#</th>';
            for (const col of displayColumns) {
                const displayName = columnNameMap[col] || col;
                html += '<th title="' + col + '">' + displayName + '</th>';
            }
            html += '</tr></thead><tbody>';
            
            for (const record of records) {
                html += `<tr class="${record._row_index === lastRecordCount ? 'new-row' : ''}">`;
                html += `<td>${record._row_index || ''}</td>`;
                for (const col of displayColumns) {
                    let value = record[col];
                    if (value === undefined || value === null) {
                        value = '';
                    } else if (typeof value === 'number') {
                        value = Number.isInteger(value) ? value : value.toFixed(4);
                    }
                    html += `<td>${value}</td>`;
                }
                html += '</tr>';
            }
            
            html += '</tbody></table>';
            container.innerHTML = html;
        }
        
        function updatePagination() {
            const totalPages = Math.ceil(totalRecords / pageSize);
            const pagination = document.getElementById('pagination');
            
            if (totalPages > 1) {
                pagination.style.display = 'flex';
                document.getElementById('pageInfo').textContent = `${currentPage} / ${totalPages}`;
                document.getElementById('prevBtn').disabled = currentPage <= 1;
                document.getElementById('nextBtn').disabled = currentPage >= totalPages;
            } else {
                pagination.style.display = 'none';
            }
        }
        
        function changePage(delta) {
            const totalPages = Math.ceil(totalRecords / pageSize);
            const newPage = currentPage + delta;
            if (newPage >= 1 && newPage <= totalPages) {
                currentPage = newPage;
                fetchRecords();
            }
        }
        
        async function clearRecords() {
            const recordCount = document.getElementById('recordCount').textContent;
            if (confirm(`确定要永久删除所有 ${recordCount} 条采集记录吗？\n\n⚠️ 此操作不可恢复！`)) {
                try {
                    await fetch('/api/v1/realtime-collection/records', { method: 'DELETE' });
                    lastRecordCount = 0;
                    currentPage = 1;
                    document.getElementById('storageInfo').textContent = '';
                    fetchRecords();
                    fetchStatus();
                    alert('已清空所有记录');
                } catch (error) {
                    alert('清空失败: ' + error.message);
                }
            }
        }
        
        async function saveRecords() {
            try {
                const response = await fetch('/api/v1/realtime-collection/save', { method: 'POST' });
                const result = await response.json();
                if (result.code === 0) {
                    alert(`已保存 ${result.data.record_count || 0} 条记录`);
                } else {
                    alert('保存失败: ' + result.message);
                }
            } catch (error) {
                alert('保存失败: ' + error.message);
            }
        }
        
        function formatBytes(bytes) {
            if (bytes === 0) return '0';
            if (bytes < 1024) return bytes + 'B';
            if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + 'KB';
            return (bytes / (1024 * 1024)).toFixed(1) + 'MB';
        }
        
        function startAutoRefresh() {
            if (refreshInterval) clearInterval(refreshInterval);
            
            const autoRefresh = document.getElementById('autoRefresh');
            if (autoRefresh.checked) {
                refreshInterval = setInterval(() => {
                    fetchStatus();
                }, 2000);
            }
        }
        
        function stopAutoRefresh() {
            if (refreshInterval) {
                clearInterval(refreshInterval);
                refreshInterval = null;
            }
        }
        
        document.getElementById('autoRefresh').addEventListener('change', (e) => {
            if (e.target.checked && isConnected) {
                startAutoRefresh();
            } else {
                stopAutoRefresh();
            }
        });
        
        // 初始化：从服务端同步连接状态，刷新页面后保持已连接显示
        fetchStatus().then(() => {
            const recordCount = parseInt(document.getElementById('recordCount').textContent) || 0;
            if (recordCount > 0 && !isConnected) {
                const storageEl = document.getElementById('storageInfo');
                if (storageEl && !storageEl.textContent) {
                    storageEl.textContent = '(已加载 ' + recordCount + ' 条历史记录)';
                    storageEl.style.color = '#666';
                }
            }
        });
        // 自动连接设置
        async function loadAutoConnectStatus() {
            try {
                const response = await fetch('/api/v1/realtime-collection/auto-connect');
                const result = await response.json();
                if (result.code === 0) {
                    const enabled = result.data.auto_connect;
                    document.getElementById('autoConnectCheckbox').checked = enabled;
                    document.getElementById('autoConnectStatus').textContent = enabled ? '(已启用)' : '';
                }
            } catch (error) {
                console.error('加载自动连接设置失败:', error);
            }
        }
        
        async function toggleAutoConnect() {
            const checkbox = document.getElementById('autoConnectCheckbox');
            const enabled = checkbox.checked;
            
            try {
                const response = await fetch(`/api/v1/realtime-collection/auto-connect?enabled=${enabled}`, {
                    method: 'POST'
                });
                const result = await response.json();
                
                if (result.code === 0) {
                    document.getElementById('autoConnectStatus').textContent = enabled ? '(已启用)' : '';
                    const msg = enabled 
                        ? '已启用自动连接，下次服务重启时将自动尝试连接MQTT' 
                        : '已禁用自动连接';
                    console.log(msg);
                } else {
                    checkbox.checked = !enabled;
                    alert('设置失败: ' + result.message);
                }
            } catch (error) {
                checkbox.checked = !enabled;
                alert('设置失败: ' + error.message);
            }
        }
        
        // 初始化
        loadAutoConnectStatus();
        fetchRecords();
    </script>
</body>
</html>'''
