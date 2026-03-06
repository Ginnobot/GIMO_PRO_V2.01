"""
控制策略日志模块 - API路由
"""

from typing import Optional
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse, Response

from app.modules.strategy_log.service import strategy_log_service
from app.common.schemas import BaseResponse

router = APIRouter(prefix="/strategy-log", tags=["控制策略日志"])

# 列名中文映射（符合 modlresult.json 控制策略输出格式）
COLUMN_NAMES = {
    "_row_index": "序号",
    "_receive_time": "接收时间",
    "_topic": "主题",
    "input_site_id": "输入站点",
    "input_timestamp": "输入时间",
    "optimizer_name": "优化器",
    "rank": "排名",
    "predicted_cop": "预测COP",
    "current_cop": "当前COP",
    "cop_improvement": "COP提升",
    "cop_improvement_percent": "COP提升(%)",
    "capacity_constraint_note": "容量约束说明",
    "predicted_cooling_capacity": "预测冷量",
    "opt_timestamp": "优化时间",
    "site": "站点",
    "scenario": "场景",
    "system_control": "系统控制",
    "start_stop_strategy": "启停策略",
}


@router.get("/", response_class=HTMLResponse)
async def strategy_log_page():
    """控制策略日志Web界面"""
    return Response(
        content=get_strategy_log_html(),
        media_type="text/html; charset=utf-8",
        headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"},
    )


@router.post("/connect")
async def connect_mqtt(
    broker_host: Optional[str] = None,
    broker_port: Optional[int] = None,
    topic: Optional[str] = None,
):
    """
    连接MQTT服务器
    默认: 47.115.76.139:6015, 主题 test/innobot/results
    """
    success = await strategy_log_service.connect(
        broker_host=broker_host,
        broker_port=broker_port,
        topic=topic,
    )
    if success:
        return BaseResponse.success(strategy_log_service.statistics, "MQTT连接成功")
    err = strategy_log_service.statistics.get("last_connect_error", "")
    raise HTTPException(
        status_code=500,
        detail=err or "MQTT连接失败，请检查 Broker 地址、端口及网络可达性",
    )


@router.post("/disconnect")
async def disconnect_mqtt():
    """断开MQTT连接"""
    await strategy_log_service.disconnect()
    return BaseResponse.success(None, "已断开连接")


@router.post("/auto-connect")
async def set_auto_connect(enabled: bool = True):
    """设置是否在服务重启时自动连接"""
    result = strategy_log_service.set_auto_connect(enabled)
    return BaseResponse.success(
        {"auto_connect": result},
        f"自动连接已{'启用' if result else '禁用'}",
    )


@router.get("/auto-connect")
async def get_auto_connect():
    """获取自动连接设置"""
    enabled = strategy_log_service.get_auto_connect()
    return BaseResponse.success({"auto_connect": enabled})


@router.get("/status")
async def get_status():
    """获取连接状态和统计信息"""
    return BaseResponse.success(strategy_log_service.statistics)


@router.get("/records")
async def get_records(limit: int = 100, offset: int = 0):
    """获取策略日志记录"""
    records = strategy_log_service.get_records(limit=limit, offset=offset)
    columns = strategy_log_service.get_columns()
    total = strategy_log_service.get_record_count()
    column_names = {c: COLUMN_NAMES.get(c, c) for c in columns}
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
    """获取所有记录"""
    records = strategy_log_service.get_all_records()
    columns = strategy_log_service.get_columns()
    column_names = {c: COLUMN_NAMES.get(c, c) for c in columns}
    return BaseResponse.success({
        "records": records,
        "columns": columns,
        "column_names": column_names,
        "total": len(records),
    })


@router.delete("/records")
async def clear_records():
    """清空策略日志记录"""
    strategy_log_service.clear_records()
    return BaseResponse.success(None, "已清空所有记录")


@router.post("/save")
async def save_records():
    """手动保存当前记录到文件"""
    strategy_log_service.save_now()
    stats = strategy_log_service.statistics
    return BaseResponse.success({
        "record_count": stats["record_count"],
        "total_records_ever": stats.get("total_records_ever", 0),
    }, "记录已保存")


def get_strategy_log_html() -> str:
    """控制策略日志Web界面 HTML"""
    return '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>控制策略日志 - parameter_only 记录</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            background: linear-gradient(135deg, #0d47a1 0%, #1565c0 100%);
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
        .card h2 { color: #0d47a1; margin-bottom: 20px; font-size: 1.3rem; border-bottom: 2px solid #eee; padding-bottom: 10px; }
        .config-form { display: grid; grid-template-columns: 1fr 100px 1fr auto auto; gap: 15px; align-items: end; }
        .form-group { display: flex; flex-direction: column; }
        .form-group label { font-size: 13px; color: #666; margin-bottom: 5px; }
        .form-group input { padding: 10px 15px; border: 1px solid #ddd; border-radius: 6px; font-size: 14px; }
        .form-group input:focus { outline: none; border-color: #0d47a1; }
        .btn { padding: 10px 20px; border: none; border-radius: 6px; font-size: 14px; font-weight: 600; cursor: pointer; transition: all 0.3s; }
        .btn-primary { background: linear-gradient(135deg, #0d47a1, #1565c0); color: white; }
        .btn-primary:hover { transform: translateY(-2px); box-shadow: 0 5px 20px rgba(13,71,161,0.4); }
        .btn-danger { background: #dc3545; color: white; }
        .btn-secondary { background: #6c757d; color: white; }
        .status-bar { display: flex; justify-content: space-between; align-items: center; padding: 15px 20px; background: #f8f9fa; border-radius: 8px; margin-bottom: 20px; }
        .status-indicator { display: flex; align-items: center; gap: 10px; }
        .status-dot { width: 12px; height: 12px; border-radius: 50%; animation: pulse 2s infinite; }
        .status-dot.connected { background: #28a745; }
        .status-dot.disconnected { background: #dc3545; }
        @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.5; } }
        .stats { display: flex; gap: 30px; flex-wrap: wrap; }
        .stat-item { text-align: center; }
        .stat-value { font-size: 1.5rem; font-weight: bold; color: #0d47a1; }
        .stat-label { font-size: 12px; color: #888; }
        .table-container { overflow-x: auto; max-height: 600px; }
        table { width: 100%; border-collapse: collapse; font-size: 13px; }
        th, td { padding: 10px 12px; text-align: left; border-bottom: 1px solid #eee; }
        th { background: #f8f9fa; font-weight: 600; color: #333; position: sticky; top: 0; z-index: 10; }
        tr:hover { background: #f5f9fc; }
        .new-row { animation: highlight 2s ease-out; }
        @keyframes highlight { 0% { background: #d4edda; } 100% { background: transparent; } }
        .empty-state { text-align: center; padding: 60px 20px; color: #888; }
        .empty-state svg { width: 80px; height: 80px; opacity: 0.3; margin-bottom: 20px; }
        .toolbar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px; }
        .record-count { font-size: 14px; color: #666; }
        .auto-refresh { display: flex; align-items: center; gap: 8px; font-size: 13px; color: #666; }
        .auto-refresh input { width: 16px; height: 16px; }
        .pagination { display: flex; justify-content: center; gap: 10px; margin-top: 20px; }
        .pagination button { padding: 8px 16px; border: 1px solid #ddd; border-radius: 4px; background: white; cursor: pointer; font-size: 13px; }
        .pagination button:hover { background: #f5f5f5; }
        .pagination button:disabled { opacity: 0.5; cursor: not-allowed; }
        .pagination .current { background: #0d47a1; color: white; border-color: #0d47a1; }
        .system-control-cell { max-width: 200px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .tree-list { list-style: none; padding-left: 0; }
        .tree-node { margin: 4px 0; }
        .tree-node-header { display: flex; align-items: center; gap: 8px; padding: 8px 12px; background: #f8f9fa; border-radius: 6px; cursor: pointer; font-size: 13px; }
        .tree-node-header:hover { background: #e9ecef; }
        .tree-node-header .expand-icon { width: 18px; text-align: center; font-size: 12px; color: #666; }
        .tree-node-header .node-key { font-weight: 600; color: #0d47a1; min-width: 140px; }
        .tree-node-header .node-value { color: #333; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .tree-node-children { padding-left: 24px; margin-top: 4px; border-left: 2px solid #e0e0e0; }
        .tree-record { margin-bottom: 16px; border: 1px solid #e0e0e0; border-radius: 8px; overflow: hidden; }
        .tree-record-header { display: flex; align-items: center; justify-content: space-between; padding: 12px 16px; background: linear-gradient(135deg, #e3f2fd, #bbdefb); font-weight: 600; }
        .btn-view-raw { padding: 4px 12px; font-size: 12px; background: #0d47a1; color: white; border: none; border-radius: 4px; cursor: pointer; }
        .btn-view-raw:hover { background: #1565c0; }
        .modal-raw { display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.5); z-index: 1000; align-items: center; justify-content: center; padding: 20px; }
        .modal-raw.show { display: flex; }
        .modal-raw-content { background: white; border-radius: 8px; padding: 20px; max-width: 90%; max-height: 85vh; overflow: auto; }
        .modal-raw pre { font-size: 12px; white-space: pre-wrap; word-break: break-all; max-height: 70vh; overflow: auto; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>控制策略日志</h1>
            <p>订阅 MQTT test/innobot/results，记录 parameter_only 控制策略数据</p>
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
                    <input type="text" id="topic" value="test/innobot/results" placeholder="订阅主题">
                </div>
                <button class="btn btn-primary" id="connectBtn" type="button" onclick="toggleConnection()" style="cursor:pointer;">连接</button>
                <button class="btn btn-secondary" type="button" onclick="saveRecords()">保存记录</button>
                <button class="btn btn-danger" type="button" onclick="clearRecords()">清空记录</button>
            </div>
            <div style="margin-top:15px;padding:12px 15px;background:#e3f2fd;border-radius:8px;display:flex;align-items:center;gap:15px;">
                <label style="display:flex;align-items:center;gap:8px;cursor:pointer;font-size:14px;">
                    <input type="checkbox" id="autoConnectCheckbox" style="width:18px;height:18px;cursor:pointer;">
                    <span style="color:#1565c0;font-weight:500;">下次启动服务时自动连接</span>
                </label>
                <span id="autoConnectStatus" style="font-size:12px;color:#666;"></span>
            </div>
        </div>

        <div class="card">
            <div class="status-bar">
                <div class="status-indicator">
                    <div class="status-dot disconnected" id="statusDot"></div>
                    <span id="statusText">未连接</span>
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
                    <div class="stat-item">
                        <div class="stat-value" id="duplicatesSkipped">0</div>
                        <div class="stat-label">去重跳过</div>
                    </div>
                </div>
            </div>

            <div class="toolbar">
                <div class="record-count">
                    显示 <span id="showingCount">0</span> 条记录
                    <span id="persistInfo" style="margin-left: 15px; color: #28a745; font-size: 12px;"></span>
                </div>
                <div class="auto-refresh">
                    <input type="checkbox" id="autoRefresh" checked>
                    <label for="autoRefresh">自动刷新 (2秒)</label>
                </div>
            </div>

            <div class="table-container" id="tableContainer">
                <div class="empty-state">
                    <svg viewBox="0 0 24 24" fill="#0d47a1"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-1 17.93c-3.95-.49-7-3.85-7-7.93 0-.62.08-1.21.21-1.79L9 15v1c0 1.1.9 2 2 2v1.93zm6.9-2.54c-.26-.81-1-1.39-1.9-1.39h-1v-3c0-.55-.45-1-1-1H8v-2h2c.55 0 1-.45 1-1V7h2c1.1 0 2-.9 2-2v-.41c2.93 1.19 5 4.06 5 7.41 0 2.08-.8 3.97-2.1 5.39z"/></svg>
                    <h3>等待数据...</h3>
                    <p>连接MQTT并订阅 test/innobot/results 后，parameter_only 数据将在此显示</p>
                </div>
            </div>

            <div class="pagination" id="pagination" style="display:none;">
                <button type="button" onclick="changePage(-1)" id="prevBtn">上一页</button>
                <button class="current" id="pageInfo">1</button>
                <button type="button" onclick="changePage(1)" id="nextBtn">下一页</button>
            </div>
        </div>
    </div>

    <div class="modal-raw" id="modalRaw">
        <div class="modal-raw-content">
            <h3 style="margin-bottom:12px;">原数据 JSON</h3>
            <pre id="modalRawContent"></pre>
            <button class="btn btn-secondary" style="margin-top:12px;" id="modalCloseBtn">关闭</button>
        </div>
    </div>

    <script src="/static/strategy-log.js"></script>
</body>
</html>'''
