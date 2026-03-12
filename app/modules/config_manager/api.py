"""
拓扑配置管理 - API 与 Web 界面
"""

from typing import Dict, Any, Optional
from fastapi import APIRouter, HTTPException, UploadFile, File, Query, Body
from fastapi.responses import HTMLResponse

from app.modules.config_manager.service import config_manager_service
from app.common.schemas import BaseResponse

router = APIRouter(prefix="/config-manager", tags=["配置管理"])

CATEGORY_NAMES = {
    "site": "Site",
    "systems": "系统",
    "line": "管路",
    "devices": "设备",
    "param": "参数",
    "scenarios": "场景",
}


@router.get("/", response_class=HTMLResponse)
async def config_manager_page():
    """配置管理 Web 界面"""
    return _get_config_manager_html()


@router.get("/config")
async def get_config():
    """获取完整配置"""
    return BaseResponse.success(config_manager_service.get_config())


@router.get("/storage-mode")
async def get_storage_mode():
    """获取当前存储模式：db | file"""
    return BaseResponse.success({"storage_mode": config_manager_service.get_storage_mode()})


@router.get("/list/{category}")
async def get_list(category: str):
    """获取某类对象列表"""
    if category not in config_manager_service.get_config().keys() and category not in ["site", "systems", "line", "devices", "param", "scenarios"]:
        raise HTTPException(404, "无效分类")
    items = config_manager_service.get_list(category)
    return BaseResponse.success({"items": items, "category_name": CATEGORY_NAMES.get(category, category)})


@router.get("/item/{category}/{index}")
async def get_item(category: str, index: int):
    """获取单个对象"""
    item = config_manager_service.get_item(category, index)
    if not item:
        raise HTTPException(404, "对象不存在")
    return BaseResponse.success(item)


@router.post("/add/{category}")
async def add_item(category: str, enabled: bool = Query(True), body: Optional[Dict[str, Any]] = Body(default=None)):
    """添加对象 body 为对象数据"""
    if category not in ["systems", "line", "devices", "param", "scenarios"]:
        raise HTTPException(400, "无效分类")
    data = body if body is not None else {}
    idx = await config_manager_service.add_item(category, data, enabled)
    return BaseResponse.success({"index": idx}, "添加成功")


@router.put("/update/{category}/{index}")
async def update_item(category: str, index: int, body: Dict[str, Any] = Body(...)):
    """更新对象 body: {data: {...}, enabled?: bool}"""
    data = body.get("data", body)
    enabled = body.get("enabled")
    ok = await config_manager_service.update_item(category, index, data, enabled)
    if not ok:
        raise HTTPException(404, "对象不存在")
    return BaseResponse.success(None, "更新成功")


@router.delete("/delete/{category}/{index}")
async def delete_item(category: str, index: int):
    """删除对象"""
    ok = await config_manager_service.delete_item(category, index)
    if not ok:
        raise HTTPException(404, "对象不存在")
    return BaseResponse.success(None, "删除成功")


@router.post("/enable/{category}/{index}")
async def set_enabled(category: str, index: int, enabled: bool = Query(...)):
    """设置启用/停用"""
    ok = await config_manager_service.set_enabled(category, index, enabled)
    if not ok:
        raise HTTPException(404, "对象不存在")
    return BaseResponse.success({"enabled": enabled}, "操作成功")


@router.post("/batch-upload")
async def batch_upload(file: UploadFile = File(..., description="JSON 配置文件")):
    """批量上传 JSON 配置"""
    if not file.filename or not file.filename.lower().endswith((".json", ".jsonc")):
        raise HTTPException(400, "请上传 .json 或 .jsonc 文件")
    content = await file.read()
    if not content:
        raise HTTPException(400, "文件为空")
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        text = content.decode("gbk", errors="ignore")
    result = await config_manager_service.batch_upload(text)
    if not result.get("success"):
        raise HTTPException(400, result.get("error", "解析失败"))
    return BaseResponse.success(result, "上传成功")


@router.post("/batch-upload-raw")
async def batch_upload_raw(body: Dict[str, Any] = Body(default=None)):
    """批量上传（JSON body: {"content": "..."}）"""
    content = (body or {}).get("content", "") or ""
    result = await config_manager_service.batch_upload(content)
    if not result.get("success"):
        raise HTTPException(400, result.get("error", "解析失败"))
    return BaseResponse.success(result, "上传成功")


@router.get("/export")
async def export_config():
    """导出配置 JSON"""
    text = config_manager_service.export_json()
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse(text, media_type="application/json")


def _get_config_manager_html() -> str:
    return '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>拓扑配置管理</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f0f2f5; padding: 24px; }
        .container { max-width: 1200px; margin: 0 auto; }
        .page-header { margin-bottom: 24px; }
        .page-header h1 { font-size: 1.5rem; color: #1a1a1a; margin-bottom: 4px; font-weight: 600; }
        .page-header p { color: #666; font-size: 13px; }
        .card { background: #fff; border-radius: 10px; box-shadow: 0 2px 8px rgba(0,0,0,0.06); padding: 24px; margin-bottom: 0; overflow: hidden; }
        .card-header { display: flex; justify-content: space-between; align-items: center; padding-bottom: 16px; margin-bottom: 16px; border-bottom: 2px solid #e8eaed; flex-wrap: wrap; gap: 12px; }
        .card-header h2 { font-size: 1.1rem; color: #1a1a1a; margin: 0; font-weight: 600; }
        .tabs { display: flex; gap: 0; margin-bottom: 0; background: #f5f6f8; padding: 4px; border-radius: 8px; margin-bottom: 16px; }
        .tab { padding: 10px 20px; background: transparent; cursor: pointer; border-radius: 6px; font-size: 14px; color: #555; font-weight: 500; border: none; }
        .tab:hover { background: rgba(0,0,0,0.04); color: #333; }
        .tab.active { background: #fff; color: #1976d2; box-shadow: 0 1px 2px rgba(0,0,0,0.08); }
        .tab-content { display: none; }
        .tab-content.active { display: block; }
        .toolbar { margin-bottom: 15px; display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
        .btn { padding: 8px 16px; border: none; border-radius: 4px; cursor: pointer; font-size: 13px; }
        .btn-primary { background: #1976d2; color: #fff; }
        .btn-success { background: #2e7d32; color: #fff; }
        .btn-danger { background: #c62828; color: #fff; }
        .btn-secondary { background: #757575; color: #fff; }
        .file-input { display: none; }
        table { width: 100%; border-collapse: collapse; font-size: 13px; table-layout: auto; }
        th, td { padding: 10px 12px; border-bottom: 1px solid #eee; text-align: left; }
        #table-param { table-layout: auto; }
        #table-param th:nth-child(3), #table-param td:nth-child(3) { min-width: 200px; white-space: nowrap; }
        #table-param th:nth-child(5), #table-param td:nth-child(5) { min-width: 160px; }
        th { background: #f5f5f5; font-weight: 600; }
        .toggle { cursor: pointer; }
        .toggle.enabled { color: #2e7d32; }
        .toggle.disabled { color: #c62828; opacity: 0.6; }
        .actions { display: flex; gap: 8px; }
        .modal { display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.5); z-index: 1000; align-items: center; justify-content: center; padding: 20px; }
        .modal.show { display: flex; }
        .modal-content { background: #fff; border-radius: 8px; padding: 24px; max-width: 600px; width: 100%; max-height: 90vh; overflow-y: auto; }
        .modal h3 { margin-bottom: 15px; }
        .form-group { margin-bottom: 12px; }
        .form-group label { display: block; font-size: 12px; color: #666; margin-bottom: 4px; }
        .required { color: #d32f2f; }
        .form-group select { width: 100%; padding: 8px 12px; border: 1px solid #ddd; border-radius: 4px; font-size: 13px; }
        .form-group-checkbox { display: flex; align-items: center; justify-content: flex-start; width: 100%; margin-top: 12px; margin-bottom: 12px; }
        .form-group-checkbox .checkbox-label { display: inline-flex; align-items: center; gap: 8px; margin: 0 !important; cursor: pointer; white-space: nowrap; }
        .form-group-checkbox .checkbox-label input[type="checkbox"] { margin: 0; flex-shrink: 0; width: 16px; height: 16px; }
        .form-group input, .form-group textarea { width: 100%; padding: 8px 12px; border: 1px solid #ddd; border-radius: 4px; font-size: 13px; }
        .form-group textarea { min-height: 80px; font-family: inherit; }
        .json-paste { min-height: 200px; }
        .form-row { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
        .form-row.single { grid-template-columns: 1fr; }
        .edit-form-panel { display: none; }
        .edit-form-panel.active { display: block; }
        .expand-btn { cursor: pointer; padding: 2px 6px; margin-right: 6px; user-select: none; display: inline-block; width: 18px; text-align: center; }
        .expand-btn:hover { color: #1976d2; }
        .expand-detail { background: #f8fafc; }
        .expand-detail td { padding: 12px 16px; vertical-align: top; border-bottom: 1px solid #eee; }
        .expand-detail .belong-section { margin-bottom: 10px; }
        .expand-detail .belong-section:last-child { margin-bottom: 0; }
        .expand-detail .belong-title { font-weight: 600; color: #333; margin-bottom: 6px; font-size: 12px; }
        .expand-detail .belong-items { padding-left: 16px; font-size: 12px; color: #555; }
        .expand-detail .belong-items span { display: inline-block; margin: 2px 6px 2px 0; padding: 2px 8px; background: #e8ecf0; border-radius: 4px; }
        .scenario-sys-section { margin-bottom: 16px; padding: 12px; background: #f8fafc; border-radius: 6px; }
        .scenario-sys-title { font-weight: 600; margin-bottom: 8px; font-size: 13px; }
        .scenario-select-row { display: flex; gap: 12px; margin-bottom: 12px; flex-wrap: wrap; align-items: stretch; }
        .scenario-select-col { flex: 1; min-width: 160px; }
        .scenario-select-col label { display: block; font-size: 12px; color: #666; margin-bottom: 4px; }
        .scenario-select-col select { width: 100%; min-height: 120px; padding: 6px; font-size: 12px; border: 1px solid #ddd; border-radius: 4px; }
        .scenario-select-hint { font-size: 11px; color: #888; margin-top: 2px; }
        .dual-list-wrap { display: flex; gap: 8px; align-items: stretch; margin-bottom: 12px; }
        .dual-list-wrap .dual-list-col { flex: 1; min-width: 140px; }
        .dual-list-wrap .dual-list-col select { width: 100%; min-height: 100px; }
        .dual-list-btns { display: flex; flex-direction: column; justify-content: center; gap: 6px; padding: 0 4px; }
        .dual-list-btns .btn-sm { padding: 6px 10px; font-size: 12px; }
        .param-header { background: #f8fafc; border-radius: 8px; padding: 16px; margin-bottom: 16px; border: 1px solid #e8ecf0; }
        .param-space-tabs { display: flex; gap: 4px; margin-bottom: 12px; padding-bottom: 12px; border-bottom: 1px solid #e0e2e5; }
        .param-space-tabs .tab { padding: 8px 20px; cursor: pointer; border-radius: 6px; font-size: 14px; font-weight: 500; background: transparent; color: #64748b; border: 1px solid transparent; }
        .param-space-tabs .tab:hover { color: #1976d2; }
        .param-space-tabs .tab.active { background: #fff; color: #1976d2; border-color: #e2e8f0; box-shadow: 0 1px 2px rgba(0,0,0,0.05); }
        .param-space-level2 { margin-top: 12px; }
        .param-space-level2 .param-state-subtabs { display: flex; gap: 4px; align-items: center; flex-wrap: wrap; margin-bottom: 0; }
        .param-space-level2 .param-state-subtabs .sub-tab { font-size: 13px; padding: 6px 14px; }
        .param-space-level2 .param-hint { font-size: 12px; color: #64748b; margin-left: 8px; }
        .param-toolbar-row { display: flex; align-items: center; justify-content: space-between; margin: 16px 0 12px; flex-wrap: wrap; gap: 8px; }
        .param-filter-box { background: #fff; border: 1px solid #e2e8f0; border-radius: 6px; padding: 12px 16px; margin-bottom: 16px; }
        .param-filter-box .filter-label { font-size: 11px; color: #64748b; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 8px; }
        .param-filter-bar { display: flex; gap: 12px; margin-bottom: 0; flex-wrap: wrap; align-items: center; }
        .param-filter-bar input, .param-filter-bar select { padding: 6px 10px; border: 1px solid #ddd; border-radius: 4px; font-size: 13px; }
        .param-filter-bar input { min-width: 160px; }
        .param-filter-bar select { min-width: 120px; }
        .param-filter-bar label { font-size: 12px; color: #666; margin-right: 4px; }
        .scenario-add-sys { margin-bottom: 12px; display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
        .scenario-add-sys select { padding: 6px 10px; border: 1px solid #ddd; border-radius: 4px; font-size: 13px; min-width: 180px; }
        .scenario-sys-section .btn-remove-sys { padding: 4px 8px; font-size: 11px; margin-left: 8px; }
        .card-actions { display: flex; gap: 8px; align-items: center; }
        .btn-icon { padding: 8px 14px; border: 1px solid #dcdfe4; background: #fff; border-radius: 6px; cursor: pointer; font-size: 13px; color: #444; }
        .btn-icon:hover { background: #f5f6f8; border-color: #c0c4cc; }
        .panel-section { background: #fafbfc; border-radius: 8px; padding: 16px; margin-bottom: 16px; }
        .panel-section-title { font-size: 12px; color: #8c8c8c; margin-bottom: 10px; font-weight: 500; text-transform: uppercase; letter-spacing: 0.5px; }
        .resources-layout { display: flex; gap: 0; min-height: 400px; }
        .resources-nav { width: 140px; flex-shrink: 0; padding: 16px 0; border-right: 1px solid #e0e2e5; background: #fafbfc; border-radius: 8px 0 0 8px; }
        .resources-nav .panel-section-title { padding: 0 16px; margin-bottom: 12px; }
        .resources-nav .sub-tabs { flex-direction: column; margin-bottom: 0; gap: 4px; }
        .resources-nav .sub-tab { margin: 0 8px; text-align: left; width: calc(100% - 16px); box-sizing: border-box; }
        .resources-content { flex: 1; min-width: 0; padding-left: 24px; overflow: auto; }
        .sub-tabs { display: flex; gap: 6px; margin-bottom: 16px; }
        .sub-tab { padding: 8px 16px; border: 1px solid #e0e2e5; background: #fff; cursor: pointer; border-radius: 6px; font-size: 13px; color: #555; }
        .sub-tab:hover { border-color: #1976d2; color: #1976d2; }
        .sub-tab.active { background: #e3f2fd; border-color: #1976d2; color: #1976d2; font-weight: 500; }
        .tab-panel { display: none; }
        .tab-panel.active { display: block; }
    </style>
</head>
<body>
    <div class="container">
        <div class="page-header">
            <h1>拓扑配置管理</h1>
            <p>管理 topology.json 配置：增删改查、启用/停用</p>
        </div>

        <div class="card" id="configListCard">
            <div class="card-header">
                <h2>配置列表</h2>
                <div class="card-actions">
                    <input type="file" id="jsonFile" class="file-input" accept=".json,.jsonc">
                    <button type="button" class="btn-icon" id="btnSelectFile" title="选择 JSON 文件上传">上传</button>
                    <button type="button" class="btn-icon" id="btnPaste" title="粘贴 JSON 上传">粘贴</button>
                    <button type="button" class="btn-icon" id="btnExport" title="导出配置">导出</button>
                </div>
            </div>
            <div class="tabs">
                <div class="tab active" data-main="resources" style="cursor:pointer">资源列表</div>
                <div class="tab" data-main="scenarios" style="cursor:pointer">场景</div>
            </div>
            <div id="resources-panel" class="tab-panel">
                <div class="resources-layout">
                <div class="resources-nav panel-section">
                    <div class="panel-section-title">资源类型</div>
                    <div class="sub-tabs">
                        <div class="sub-tab active" data-cat="site" style="cursor:pointer">Site</div>
                        <div class="sub-tab" data-cat="systems" style="cursor:pointer">系统</div>
                        <div class="sub-tab" data-cat="line" style="cursor:pointer">管路</div>
                        <div class="sub-tab" data-cat="devices" style="cursor:pointer">设备</div>
                        <div class="sub-tab" data-cat="param" style="cursor:pointer">参数</div>
                    </div>
                </div>
                <div class="resources-content">
                <div class="tab-content active" id="tab-site">
                <div class="toolbar">
                    <span id="count-site" style="color:#666;font-size:13px;"></span>
                </div>
                <div style="overflow-x:auto;">
                    <table id="table-site"><thead><tr><th>站点ID</th><th>名称</th><th>版本</th><th>更新时间</th><th width="120">操作</th></tr></thead><tbody></tbody></table>
                </div>
            </div>
                <div class="tab-content" id="tab-systems">
                <div class="toolbar">
                    <button type="button" class="btn btn-primary btn-add" data-cat="systems">新增</button>
                    <span id="count-systems" style="color:#666;font-size:13px;"></span>
                </div>
                <div style="overflow-x:auto;">
                    <table id="table-systems"><thead><tr><th width="80">启用</th><th>ID</th><th>类型</th><th>名称</th><th width="120">操作</th></tr></thead><tbody></tbody></table>
                </div>
            </div>
            <div class="tab-content" id="tab-line">
                <div class="toolbar">
                    <button type="button" class="btn btn-primary btn-add" data-cat="line">新增</button>
                    <span id="count-line"></span>
                </div>
                <div style="overflow-x:auto;">
                    <table id="table-line"><thead><tr><th width="80">启用</th><th>ID</th><th>类型</th><th>名称</th><th width="120">操作</th></tr></thead><tbody></tbody></table>
                </div>
            </div>
            <div class="tab-content" id="tab-devices">
                <div class="toolbar">
                    <button type="button" class="btn btn-primary btn-add" data-cat="devices">新增</button>
                    <span id="count-devices"></span>
                </div>
                <div style="overflow-x:auto;">
                    <table id="table-devices"><thead><tr><th width="80">启用</th><th>ID</th><th>类型</th><th>名称</th><th width="120">操作</th></tr></thead><tbody></tbody></table>
                </div>
            </div>
            <div class="tab-content" id="tab-param">
                <div class="param-header">
                    <div id="param-space-tabs" class="param-space-tabs">
                        <div class="tab active" data-param-space="state">状态空间</div>
                        <div class="tab" data-param-space="action">动作空间</div>
                    </div>
                    <div id="param-state-subtabs-wrap" class="param-space-level2">
                        <div id="param-state-subtabs" class="param-state-subtabs">
                            <div class="sub-tab active" data-param-state="direct">直采状态</div>
                            <div class="sub-tab" data-param-state="derived">衍生状态</div>
                            <span id="param-state-hint" class="param-hint">衍生状态：由直采参数或其它衍生参数通过公式实时计算</span>
                        </div>
                    </div>
                    <div id="param-action-hint" class="param-space-level2" style="display:none;font-size:12px;color:#64748b;">动作空间：控制执行参数（如设定值）</div>
                </div>
                <div class="param-toolbar-row">
                    <div>
                        <button type="button" class="btn btn-primary btn-add" data-cat="param">新增</button>
                        <span id="count-param" style="margin-left:12px;color:#64748b;font-size:13px;"></span>
                    </div>
                </div>
                <div class="param-filter-box">
                    <div class="filter-label">筛选</div>
                    <div class="param-filter-bar">
                    <div><label>搜索</label><input type="text" id="paramSearch" placeholder="ID / 名称 / 归属 / tagid" /></div>
                    <div><label>启用</label><select id="paramFilterEnabled"><option value="">全部</option><option value="true">启用</option><option value="false">停用</option></select></div>
                    <div><label>归属</label><select id="paramFilterBelongto"><option value="">全部</option></select></div>
                    <button type="button" class="btn btn-secondary" id="paramFilterClear">清空筛选</button>
                    </div>
                </div>
                <div style="overflow-x:auto;">
                    <table id="table-param"><thead><tr><th>启用</th><th>ID</th><th>名称</th><th>归属</th><th>tagid</th><th id="param-table-extra-header"><span id="param-extra-header-text">计算公式</span></th><th>操作</th></tr></thead><tbody></tbody></table>
                </div>
                </div>
                </div>
                </div>
            </div>
            <div id="scenarios-panel" class="tab-panel" style="display:none;">
                <div class="panel-section">
                <div class="toolbar">
                    <button type="button" class="btn btn-primary btn-add" data-cat="scenarios">新增场景</button>
                    <span id="count-scenarios" style="color:#666;font-size:13px;"></span>
                </div>
                <div style="overflow-x:auto;">
                    <table id="table-scenarios"><thead><tr><th width="40"></th><th width="80">启用</th><th width="80">场景ID</th><th>归属对象</th><th width="120">操作</th></tr></thead><tbody></tbody></table>
                </div>
                </div>
            </div>
            </div>
        </div>
    </div>

    <div class="modal" id="editModal">
        <div class="modal-content">
            <h3 id="modalTitle">新增</h3>
            <div id="formSite" class="edit-form-panel">
                <div class="form-row">
                    <div class="form-group">
                        <label>站点ID</label>
                        <input type="text" id="formSiteId" placeholder="如 site_001">
                    </div>
                    <div class="form-group">
                        <label>名称</label>
                        <input type="text" id="formSiteName" placeholder="如 某园区">
                    </div>
                </div>
                <div class="form-row">
                    <div class="form-group">
                        <label>版本</label>
                        <input type="text" id="formSiteVersion" placeholder="如 1.0.0">
                    </div>
                </div>
            </div>
            <div id="formResource" class="edit-form-panel active">
                <div class="form-row">
                    <div class="form-group">
                        <label>ID</label>
                        <input type="text" id="formId" placeholder="如 Sys_L_CH">
                    </div>
                    <div class="form-group">
                        <label>类型</label>
                        <input type="text" id="formType" placeholder="如 ChilledWater_System">
                    </div>
                </div>
                <div class="form-row single">
                    <div class="form-group">
                        <label>名称</label>
                        <input type="text" id="formName" placeholder="如 低温冷冻水系统">
                    </div>
                </div>
            </div>
            <div id="formParam" class="edit-form-panel">
                <div class="form-row">
                    <div class="form-group">
                        <label>空间类型</label>
                        <select id="formParamSpace">
                            <option value="state">状态空间</option>
                            <option value="action">动作空间</option>
                        </select>
                    </div>
                    <div class="form-group" id="formStateTypeGroup">
                        <label>状态类型</label>
                        <select id="formStateType">
                            <option value="direct">直采状态</option>
                            <option value="derived">衍生状态</option>
                        </select>
                    </div>
                </div>
                <div class="form-row">
                    <div class="form-group">
                        <label>参数协议 <span class="required">*</span> <span style="font-weight:normal;color:#888;">(paramModel 点结构内的 solution)</span></label>
                        <select id="formProtocol"><option value="">请选择参数协议</option></select>
                    </div>
                    <div class="form-group">
                        <label>tagid（参数协议中的参数选项）</label>
                        <select id="formTagid"><option value="">请先选择参数协议</option></select>
                    </div>
                </div>
                <div class="form-row">
                    <div class="form-group">
                        <label>ID</label>
                        <input type="text" id="formParamId" placeholder="如 Sys_CtrlMode">
                    </div>
                    <div class="form-group">
                        <label>名称</label>
                        <input type="text" id="formParamName" placeholder="如 控制模式">
                    </div>
                </div>
                <div class="form-row">
                    <div class="form-group">
                        <label>归属 <span class="required">*</span></label>
                        <select id="formBelongto" required><option value="">请选择</option></select>
                    </div>
                </div>
                <div class="form-row" id="formActionIdRow" style="display:none;">
                    <div class="form-group">
                        <label>actionid（动作空间）</label>
                        <input type="text" id="formActionId" placeholder="如 CHLR01_Ctrl_OutletTemp_AI_Set">
                    </div>
                </div>
                <div class="form-row" id="formFormulaRow" style="display:none;">
                    <div class="form-group" style="flex:1;">
                        <label>计算公式 / 依赖参数 <span class="required">*</span></label>
                        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
                            <input type="text" id="formFormula" placeholder="加减乘除: a+b；条件: if_else(id1==值1 and id2==值2, 结果, 默认)；依赖: [id1, id2]" style="flex:1;min-width:200px;">
                            <label style="white-space:nowrap;font-weight:normal;">引用:</label>
                            <select id="formFormulaParamRef" style="min-width:180px;">
                                <option value="">-- 选择状态参数 --</option>
                            </select>
                            <button type="button" class="btn btn-secondary" id="btnFormulaInsertParam" style="padding:4px 12px;">插入</button>
                        </div>
                        <div style="font-size:11px;color:#888;margin-top:4px;">可从下拉选择已配置的状态参数插入公式，支持 if_else(id1==X and id2==Y, Z, 默认值)</div>
                    </div>
                </div>
            </div>
            <div id="formScenario" class="edit-form-panel">
                <div class="form-row">
                    <div class="form-group">
                        <label>场景 ID</label>
                        <input type="number" id="formScenarioId" placeholder="0">
                    </div>
                </div>
                <div class="form-group">
                    <label style="margin-bottom:8px;display:block;">归属配置（按系统选择设备与管路）</label>
                    <div id="scenarioBelongContainer"></div>
                </div>
            </div>
            <div class="form-group form-group-checkbox">
                <label class="checkbox-label"><input type="checkbox" id="editEnabled" checked><span>启用</span></label>
            </div>
            <div style="display:flex;gap:10px;margin-top:16px;">
                <button type="button" class="btn btn-primary" id="btnSaveEdit">保存</button>
                <button type="button" class="btn btn-secondary" id="btnCloseEdit">取消</button>
            </div>
        </div>
    </div>

    <div class="modal" id="pasteModal">
        <div class="modal-content">
            <h3>粘贴 JSON 上传</h3>
            <div class="form-group">
                <textarea id="pasteJson" class="json-paste" placeholder="粘贴 topology 配置 JSON..."></textarea>
            </div>
            <div style="display:flex;gap:10px;margin-top:15px;">
                <button type="button" class="btn btn-primary" id="btnPasteSubmit">上传</button>
                <button type="button" class="btn btn-secondary" id="btnClosePaste">取消</button>
            </div>
        </div>
    </div>

    <script>
        var currentCategory = 'site';
        var editingIndex = -1;
        var _paramAllItems = [];
        var _tagidToProtocolName = {};
        var currentParamSpace = 'state';
        var currentParamStateType = 'direct';
        var API_BASE = (function(){ var p = window.location.pathname; return p.replace(/\\/?$/, '') || '/api/v1/config-manager'; })();
        var API_ROOT = (function(){ var b = API_BASE.replace(/\\/config-manager\\/?$/, ''); return b || '/api/v1'; })();
        var PROTOCOL_API = API_ROOT + '/param-protocol';

        function getParamSpace(d) { if (!d) return 'state'; if (d.actionid) return 'action'; return d.param_space || 'state'; }
        function getStateType(d) { if (!d) return 'direct'; if (d.formula || (d.source_params && d.source_params.length)) return 'derived'; return d.state_type || 'direct'; }

        function applyParamFilter() {
            var search = (document.getElementById('paramSearch') && document.getElementById('paramSearch').value || '').trim().toLowerCase();
            var enabledFilter = (document.getElementById('paramFilterEnabled') && document.getElementById('paramFilterEnabled').value) || '';
            var belongtoFilter = (document.getElementById('paramFilterBelongto') && document.getElementById('paramFilterBelongto').value) || '';
            var filtered = _paramAllItems.filter(function(it) {
                var d = it.data || {};
                if (getParamSpace(d) !== currentParamSpace) return false;
                if (currentParamSpace === 'state' && getStateType(d) !== currentParamStateType) return false;
                if (enabledFilter === 'true' && !it.enabled) return false;
                if (enabledFilter === 'false' && it.enabled) return false;
                if (belongtoFilter) {
                    var b = (it.data && it.data.belongto) || '';
                    if (b !== belongtoFilter) return false;
                }
                if (search) {
                    var id = ((it.data && it.data.id) || '').toString().toLowerCase();
                    var name = ((it.data && it.data.name) || '').toString().toLowerCase();
                    var belongto = ((it.data && it.data.belongto) || '').toString().toLowerCase();
                    var tagid = ((it.data && it.data.tagid) || '').toString().toLowerCase();
                    var tagidName = ((it.data && it.data.tagid) && _tagidToProtocolName[it.data.tagid] || '').toString().toLowerCase();
                    if (id.indexOf(search) < 0 && name.indexOf(search) < 0 && belongto.indexOf(search) < 0 && tagid.indexOf(search) < 0 && tagidName.indexOf(search) < 0) return false;
                }
                return true;
            });
            var tbody = document.querySelector('#table-param tbody');
            if (!tbody) return;
            tbody.innerHTML = '';
            var keys = ['id','name','belongto','tagid'];
            var showExtraColumn = (currentParamSpace === 'state' && currentParamStateType === 'derived') || currentParamSpace === 'action';
            var extraHeader = document.getElementById('param-table-extra-header');
            var extraText = document.getElementById('param-extra-header-text');
            if (extraHeader) extraHeader.style.display = showExtraColumn ? '' : 'none';
            if (extraText) extraText.textContent = currentParamSpace === 'action' ? 'actionid' : '计算公式';
            filtered.forEach(function(it) {
                var tr = document.createElement('tr');
                if (!it.enabled) tr.style.opacity = '0.6';
                var toggleCls = it.enabled ? 'toggle enabled' : 'toggle disabled';
                var rowHtml = '<td><span class="' + toggleCls + ' toggle" data-cat="param" data-idx="' + it.index + '" data-enabled="' + !it.enabled + '">' + (it.enabled ? '✓ 启用' : '○ 停用') + '</span></td>';
                keys.forEach(function(k) {
                    var val = it.data && it.data[k];
                    var displayVal = (val != null && val !== '') ? (''+val).replace(/</g,'&lt;') : '-';
                    if (k === 'tagid' && val && _tagidToProtocolName[val]) {
                        displayVal = ('' + _tagidToProtocolName[val]).replace(/</g,'&lt;');
                    }
                    var titleAttr = (k === 'tagid' && val) ? ' title="' + (''+val).replace(/"/g,'&quot;') + '"' : '';
                    rowHtml += '<td' + titleAttr + '>' + displayVal + '</td>';
                });
                if (showExtraColumn) {
                    var extraVal = currentParamSpace === 'action' ? (it.data && it.data.actionid) || '-'
                        : (it.data && (it.data.formula || (it.data.source_params ? JSON.stringify(it.data.source_params) : ''))) || '-';
                    var extraStr = (typeof extraVal === 'string' ? extraVal : JSON.stringify(extraVal));
                    rowHtml += '<td title="' + extraStr.replace(/"/g,'&quot;') + '">' + (extraStr !== '-' ? (''+extraStr).replace(/</g,'&lt;').substring(0,50) + (extraStr.length > 50 ? '...' : '') : '-') + '</td>';
                }
                rowHtml += '<td class="actions"><button type="button" class="btn btn-secondary btn-edit" style="padding:4px 8px;font-size:12px;" data-cat="param" data-idx="' + it.index + '">编辑</button><button type="button" class="btn btn-danger btn-del" style="padding:4px 8px;font-size:12px;" data-cat="param" data-idx="' + it.index + '">删除</button></td>';
                tr.innerHTML = rowHtml;
                tbody.appendChild(tr);
            });
            var countEl = document.getElementById('count-param');
            if (countEl) {
                var total = _paramAllItems.length;
                countEl.textContent = '共 ' + total + ' 条' + (filtered.length < total ? '（筛选后 ' + filtered.length + ' 条）' : '');
            }
        }

        function bindEvents() {
            var jsonFile = document.getElementById('jsonFile');
            if (jsonFile) {
                jsonFile.addEventListener('change', onFileChange);
            }
            var btnSelect = document.getElementById('btnSelectFile');
            if (btnSelect) btnSelect.addEventListener('click', function() { var jf = document.getElementById('jsonFile'); if (jf) jf.click(); });
            var btnPaste = document.getElementById('btnPaste');
            if (btnPaste) btnPaste.addEventListener('click', showPasteModal);
            var btnExport = document.getElementById('btnExport');
            if (btnExport) btnExport.addEventListener('click', exportConfig);
            var btnSave = document.getElementById('btnSaveEdit');
            if (btnSave) btnSave.addEventListener('click', saveEdit);
            var btnCloseEdit = document.getElementById('btnCloseEdit');
            if (btnCloseEdit) btnCloseEdit.addEventListener('click', closeModal);
            var btnPasteSubmit = document.getElementById('btnPasteSubmit');
            if (btnPasteSubmit) btnPasteSubmit.addEventListener('click', doPasteUpload);
            var btnClosePaste = document.getElementById('btnClosePaste');
            if (btnClosePaste) btnClosePaste.addEventListener('click', function() { document.getElementById('pasteModal').classList.remove('show'); });
            var paramSearch = document.getElementById('paramSearch');
            if (paramSearch) paramSearch.addEventListener('input', function() { if (currentCategory === 'param') applyParamFilter(); });
            var paramFilterEnabled = document.getElementById('paramFilterEnabled');
            if (paramFilterEnabled) paramFilterEnabled.addEventListener('change', function() { if (currentCategory === 'param') applyParamFilter(); });
            var paramFilterBelongto = document.getElementById('paramFilterBelongto');
            if (paramFilterBelongto) paramFilterBelongto.addEventListener('change', function() { if (currentCategory === 'param') applyParamFilter(); });
            var formParamSpace = document.getElementById('formParamSpace');
            if (formParamSpace) formParamSpace.addEventListener('change', function() { updateParamFormVisibility(); onProtocolOrSpaceChange(); });
            var formStateType = document.getElementById('formStateType');
            if (formStateType) formStateType.addEventListener('change', updateParamFormVisibility);
            var formProtocol = document.getElementById('formProtocol');
            if (formProtocol) formProtocol.addEventListener('change', onProtocolOrSpaceChange);
            async function onProtocolOrSpaceChange() {
                var pid = document.getElementById('formProtocol') && document.getElementById('formProtocol').value || '';
                var space = document.getElementById('formParamSpace') && document.getElementById('formParamSpace').value || 'state';
                var curTagid = document.getElementById('formTagid') && document.getElementById('formTagid').value || '';
                await populateFormTagidSelect(pid, space, curTagid);
            }
            var paramFilterClear = document.getElementById('paramFilterClear');
            if (paramFilterClear) paramFilterClear.addEventListener('click', function() {
                var ps = document.getElementById('paramSearch'); if (ps) ps.value = '';
                var pe = document.getElementById('paramFilterEnabled'); if (pe) pe.value = '';
                var pb = document.getElementById('paramFilterBelongto'); if (pb) pb.value = '';
                if (currentCategory === 'param' && _paramAllItems.length) applyParamFilter();
            });
            var btnFormulaInsert = document.getElementById('btnFormulaInsertParam');
            if (btnFormulaInsert) btnFormulaInsert.addEventListener('click', function() {
                var sel = document.getElementById('formFormulaParamRef');
                var inp = document.getElementById('formFormula');
                if (!sel || !inp || !sel.value) return;
                var id = sel.value;
                var start = inp.selectionStart, end = inp.selectionEnd || start;
                var v = inp.value;
                inp.value = v.substring(0, start) + id + v.substring(end);
                inp.selectionStart = inp.selectionEnd = start + id.length;
                inp.focus();
            });
            var card = document.getElementById('configListCard');
            if (card) {
                card.addEventListener('click', function(e) {
                    var addBtn = e.target.closest('.btn-add');
                    if (addBtn && addBtn.dataset.cat) { addItem(addBtn.dataset.cat); return; }
                    var mainTab = e.target.closest('.tab[data-main]');
                    if (mainTab && mainTab.dataset.main) { switchMainTab(mainTab.dataset.main); return; }
                    var subTab = e.target.closest('.sub-tab');
                    if (subTab && subTab.dataset.cat) { switchSubTab(subTab.dataset.cat); return; }
                    var paramSpaceTab = e.target.closest('.tab[data-param-space]');
                    if (paramSpaceTab && paramSpaceTab.dataset.paramSpace && currentCategory === 'param') {
                        currentParamSpace = paramSpaceTab.dataset.paramSpace;
                        document.querySelectorAll('#param-space-tabs .tab').forEach(function(t){ t.classList.remove('active'); });
                        paramSpaceTab.classList.add('active');
                        var subEl = document.getElementById('param-state-subtabs');
                        var hintEl = document.getElementById('param-action-hint');
                        if (subEl) subEl.style.display = currentParamSpace === 'state' ? 'flex' : 'none';
                        if (hintEl) hintEl.style.display = currentParamSpace === 'action' ? 'block' : 'none';
                        applyParamFilter();
                        return;
                    }
                    var paramStateTab = e.target.closest('.sub-tab[data-param-state]');
                    if (paramStateTab && paramStateTab.dataset.paramState && currentCategory === 'param') {
                        currentParamStateType = paramStateTab.dataset.paramState;
                        document.querySelectorAll('#param-state-subtabs .sub-tab').forEach(function(t){ t.classList.remove('active'); });
                        paramStateTab.classList.add('active');
                        applyParamFilter();
                        return;
                    }
                    var editBtn = e.target.closest('.btn-edit');
                    if (editBtn && editBtn.dataset.cat !== undefined) { editItem(editBtn.dataset.cat, parseInt(editBtn.dataset.idx,10)); return; }
                    var delBtn = e.target.closest('.btn-del');
                    if (delBtn && delBtn.dataset.cat !== undefined) { delItem(delBtn.dataset.cat, parseInt(delBtn.dataset.idx,10)); return; }
                    var toggleSpan = e.target.closest('.toggle');
                    if (toggleSpan && toggleSpan.dataset.cat !== undefined) { toggleEnable(toggleSpan.dataset.cat, parseInt(toggleSpan.dataset.idx,10), toggleSpan.dataset.enabled === 'true'); return; }
                    var expandBtn = e.target.closest('.expand-btn');
                    if (expandBtn && expandBtn.dataset.idx !== undefined) {
                        var idx = expandBtn.dataset.idx;
                        var detail = document.querySelector('.scenario-detail[data-for-idx="' + idx + '"]');
                        if (detail) {
                            var isShown = detail.style.display !== 'none';
                            detail.style.display = isShown ? 'none' : 'table-row';
                            expandBtn.textContent = isShown ? '▶' : '▼';
                        }
                        return;
                    }
                });
            }
        }

        async function onFileChange(ev) {
            var input = ev && ev.target ? ev.target : document.getElementById('jsonFile');
            if (!input) return;
            var f = input.files[0];
            if (!f) return;
            try {
                var fd = new FormData();
                fd.append('file', f);
                var resp = await fetch(API_BASE + '/batch-upload', { method: 'POST', body: fd });
                var data = await resp.json();
                if (resp.ok && data.code === 0) {
                    alert('上传成功！合并: ' + (data.data?.merged||0) + ', 新增: ' + (data.data?.added||0));
                    await loadList(currentCategory);
                } else {
                    alert('上传失败: ' + (data.message || resp.statusText));
                }
            } catch (e) {
                alert('上传失败: ' + e.message);
            }
            input.value = '';
        }

        async function batchUpload(text) {
            const resp = await fetch(API_BASE + '/batch-upload-raw', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ content: text })
            });
            const data = await resp.json();
            if (data.code === 0) {
                return data;
            }
            throw new Error(data.message || '上传失败');
        }

        function showPasteModal() {
            document.getElementById('pasteModal').classList.add('show');
            document.getElementById('pasteJson').value = '';
        }

        async function doPasteUpload() {
            const text = document.getElementById('pasteJson').value.trim();
            if (!text) { alert('请粘贴 JSON'); return; }
            try {
                const data = await batchUpload(text);
                alert('上传成功！合并: ' + (data.data?.merged||0) + ', 新增: ' + (data.data?.added||0));
                document.getElementById('pasteModal').classList.remove('show');
                loadList(currentCategory);
            } catch (e) {
                alert('上传失败: ' + e.message);
            }
        }

        async function exportConfig() {
            window.open(API_BASE + '/export', '_blank');
        }

        function switchMainTab(main) {
            document.querySelectorAll('.tab[data-main]').forEach(function(t){ t.classList.remove('active'); });
            var activeTab = document.querySelector('.tab[data-main="' + main + '"]');
            if (activeTab) activeTab.classList.add('active');
            document.getElementById('resources-panel').style.display = main === 'resources' ? 'block' : 'none';
            document.getElementById('scenarios-panel').style.display = main === 'scenarios' ? 'block' : 'none';
            if (main === 'resources') {
                switchSubTab(currentCategory === 'scenarios' ? 'site' : currentCategory);
            } else {
                currentCategory = 'scenarios';
                loadList('scenarios');
            }
        }
        function switchSubTab(cat) {
            currentCategory = cat;
            document.querySelectorAll('.sub-tab[data-cat]').forEach(function(t){ t.classList.remove('active'); });
            var st = document.querySelector('.sub-tab[data-cat="' + cat + '"]');
            if (st) st.classList.add('active');
            document.querySelectorAll('#resources-panel .tab-content').forEach(function(c){ c.classList.remove('active'); });
            var tc = document.getElementById('tab-' + cat);
            if (tc) tc.classList.add('active');
            if (cat === 'param') {
                var subEl = document.getElementById('param-state-subtabs');
                var hintEl = document.getElementById('param-action-hint');
                if (subEl) subEl.style.display = currentParamSpace === 'state' ? 'flex' : 'none';
                if (hintEl) hintEl.style.display = currentParamSpace === 'action' ? 'block' : 'none';
            }
            loadList(cat);
        }
        function switchTab(cat) {
            if (cat === 'scenarios') {
                switchMainTab('scenarios');
            } else {
                switchMainTab('resources');
                switchSubTab(cat);
            }
        }

        async function loadList(cat) {
            try {
                const resp = await fetch(API_BASE + '/list/' + cat);
                if (!resp.ok) throw new Error('请求失败: ' + resp.status);
                const json = await resp.json();
            const items = json.data?.items || [];
            document.getElementById('count-' + cat).textContent = '共 ' + items.length + ' 条';

            const tbody = document.querySelector('#table-' + cat + ' tbody');
            tbody.innerHTML = '';
            if (cat === 'site') {
                items.forEach((it) => {
                    var tr = document.createElement('tr');
                    tr.setAttribute('data-idx', it.index);
                    var d = it.data || {};
                    tr.innerHTML = '<td>' + (d.site_id || '-') + '</td><td>' + (d.name || '-') + '</td><td>' + (d.version || '-') + '</td><td>' + (d.updatetime || '-') + '</td>' +
                        '<td class="actions"><button type="button" class="btn btn-secondary btn-edit" style="padding:4px 8px;font-size:12px;" data-cat="site" data-idx="' + it.index + '">编辑</button></td>';
                    tbody.appendChild(tr);
                });
                return;
            }
            if (cat === 'scenarios') {
                tbody.innerHTML = '';
                var devIdToName = {}, lineIdToName = {}, sysIdToName = {};
                try {
                    var r0 = await fetch(API_BASE + '/list/systems');
                    var r1 = await fetch(API_BASE + '/list/devices');
                    var r2 = await fetch(API_BASE + '/list/line');
                    if (r0.ok) { var j0 = await r0.json(); (j0.data && j0.data.items || []).forEach(function(s){ var id = s.data && (s.data.id || s.data.name); var nm = s.data && s.data.name; if (id) sysIdToName[id] = nm || id; }); }
                    if (r1.ok) { var j1 = await r1.json(); (j1.data && j1.data.items || []).forEach(function(d){ var id = d.data && d.data.id; var nm = d.data && d.data.name; if (id) devIdToName[id] = nm || id; }); }
                    if (r2.ok) { var j2 = await r2.json(); (j2.data && j2.data.items || []).forEach(function(l){ var id = l.data && (l.data.id || l.data.tpye); var nm = l.data && l.data.name; if (id) lineIdToName[id] = nm || id; }); }
                } catch (e) {}
                items.forEach((it) => {
                    var sd = it.data.system_devices || [];
                    var sl = it.data.system_lines || [];
                    var summary = '';
                    if (Array.isArray(sd) && sd.length) {
                        if (sd[0] && typeof sd[0] === 'object' && sd[0].system_id) {
                            summary = sd.length + ' 系统设备组, ';
                        } else {
                            summary = sd.length + ' 设备, ';
                        }
                    }
                    if (Array.isArray(sl) && sl.length) {
                        if (sl[0] && typeof sl[0] === 'object' && sl[0].system_id) {
                            summary += sl.length + ' 系统管路组';
                        } else {
                            summary += sl.length + ' 管路';
                        }
                    }
                    if (!summary) summary = '暂无归属';
                    var tr = document.createElement('tr');
                    tr.className = 'scenario-row';
                    tr.setAttribute('data-idx', it.index);
                    if (!it.enabled) tr.style.opacity = '0.6';
                    var toggleCls = it.enabled ? 'toggle enabled' : 'toggle disabled';
                    tr.innerHTML = '<td><span class="expand-btn" data-idx="' + it.index + '">▶</span></td>' +
                        '<td><span class="' + toggleCls + ' toggle" data-cat="scenarios" data-idx="' + it.index + '" data-enabled="' + !it.enabled + '">' + (it.enabled ? '✓ 启用' : '○ 停用') + '</span></td>' +
                        '<td>' + (it.data?.id ?? it.index) + '</td>' +
                        '<td class="scenario-summary">' + summary + '</td>' +
                        '<td class="actions"><button type="button" class="btn btn-secondary btn-edit" style="padding:4px 8px;font-size:12px;" data-cat="scenarios" data-idx="' + it.index + '">编辑</button>' +
                        '<button type="button" class="btn btn-danger btn-del" style="padding:4px 8px;font-size:12px;" data-cat="scenarios" data-idx="' + it.index + '">删除</button></td>';
                    tbody.appendChild(tr);
                    var detailRow = document.createElement('tr');
                    detailRow.className = 'expand-detail scenario-detail';
                    detailRow.style.display = 'none';
                    detailRow.setAttribute('data-for-idx', it.index);
                    var html = '<td colspan="5">';
                    if (Array.isArray(sd) && sd.length) {
                        html += '<div class="belong-section"><div class="belong-title">设备归属 (system_devices)</div><div class="belong-items">';
                        if (sd[0] && typeof sd[0] === 'object' && sd[0].system_id) {
                            sd.forEach(function(g) {
                                var sysLabel = sysIdToName[g.system_id] ? (g.system_id + ' - ' + sysIdToName[g.system_id]) : (g.system_id || '');
                                html += '<div style="margin-bottom:6px;"><strong>' + sysLabel.replace(/</g,'&lt;') + '</strong>: ';
                                (g.devices || []).forEach(function(d) {
                                    var label = devIdToName[d] ? (d + ' - ' + devIdToName[d]) : d;
                                    html += '<span title="' + (label+'').replace(/"/g,'&quot;') + '">' + label.replace(/</g,'&lt;') + '</span>';
                                });
                                html += '</div>';
                            });
                        } else {
                            sd.forEach(function(d) {
                                var label = devIdToName[d] ? (d + ' - ' + devIdToName[d]) : d;
                                html += '<span>' + label.replace(/</g,'&lt;') + '</span>';
                            });
                        }
                        html += '</div></div>';
                    }
                    if (Array.isArray(sl) && sl.length) {
                        html += '<div class="belong-section"><div class="belong-title">管路归属 (system_lines)</div><div class="belong-items">';
                        if (sl[0] && typeof sl[0] === 'object' && sl[0].system_id) {
                            sl.forEach(function(g) {
                                var sysLabel = sysIdToName[g.system_id] ? (g.system_id + ' - ' + sysIdToName[g.system_id]) : (g.system_id || '');
                                html += '<div style="margin-bottom:6px;"><strong>' + sysLabel.replace(/</g,'&lt;') + '</strong>: ';
                                (g.lines || []).forEach(function(l) {
                                    var label = lineIdToName[l] ? (l + ' - ' + lineIdToName[l]) : l;
                                    html += '<span title="' + (label+'').replace(/"/g,'&quot;') + '">' + label.replace(/</g,'&lt;') + '</span>';
                                });
                                html += '</div>';
                            });
                        } else {
                            sl.forEach(function(l) {
                                var label = lineIdToName[l] ? (l + ' - ' + lineIdToName[l]) : l;
                                html += '<span>' + label.replace(/</g,'&lt;') + '</span>';
                            });
                        }
                        html += '</div></div>';
                    }
                    if ((!sd || !sd.length) && (!sl || !sl.length)) {
                        html += '<div class="belong-section"><div class="belong-items">暂无归属对象</div></div>';
                    }
                    html += '</td>';
                    detailRow.innerHTML = html;
                    tbody.appendChild(detailRow);
                });
                return;
            }

            if (cat === 'param') {
                _paramAllItems = items;
                _tagidToProtocolName = {};
                try {
                    var r = await fetch(PROTOCOL_API + '/tagid-names');
                    if (r.ok) {
                        var j = await r.json();
                        var m = j.data && typeof j.data === 'object' ? j.data : {};
                        for (var k in m) _tagidToProtocolName[k] = m[k];
                    }
                } catch (e) { console.error('加载参数协议名称映射失败:', e); }
                var belongtoSel = document.getElementById('paramFilterBelongto');
                if (belongtoSel) {
                    var curVal = belongtoSel.value;
                    belongtoSel.innerHTML = '<option value="">全部</option>';
                    try {
                        var r0 = await fetch(API_BASE + '/list/systems');
                        var r1 = await fetch(API_BASE + '/list/devices');
                        var r2 = await fetch(API_BASE + '/list/line');
                        var validIds = {};
                        if (r0.ok) { var j0 = await r0.json(); (j0.data && j0.data.items || []).forEach(function(s){ var id = s.data && (s.data.id || s.data.name); if (id) validIds[id] = 1; }); }
                        if (r1.ok) { var j1 = await r1.json(); (j1.data && j1.data.items || []).forEach(function(d){ var id = d.data && d.data.id; if (id) validIds[id] = 1; }); }
                        if (r2.ok) { var j2 = await r2.json(); (j2.data && j2.data.items || []).forEach(function(l){ var id = l.data && (l.data.id || l.data.tpye); if (id) validIds[id] = 1; }); }
                        var seen = {};
                        items.forEach(function(it) {
                            var b = (it.data && it.data.belongto) || '';
                            if (b && !seen[b] && validIds[b]) { seen[b] = 1; var o = document.createElement('option'); o.value = b; o.textContent = b; belongtoSel.appendChild(o); }
                        });
                        if (curVal && validIds[curVal]) belongtoSel.value = curVal;
                    } catch (e) { console.error('加载归属选项失败:', e); }
                }
                applyParamFilter();
                return;
            }

            const keys = ['id','type','name'];
            items.forEach((it) => {
                const tr = document.createElement('tr');
                if (!it.enabled) tr.style.opacity = '0.6';
                const toggleCls = it.enabled ? 'toggle enabled' : 'toggle disabled';
                const toggleText = it.enabled ? '✓ 启用' : '○ 停用';
                tr.innerHTML = '<td><span class="' + toggleCls + ' toggle" data-cat="' + cat + '" data-idx="' + it.index + '" data-enabled="' + !it.enabled + '">' + toggleText + '</span></td>';
                keys.forEach(k => {
                    let val = it.data[k];
                    if (k === 'type' && cat === 'line' && (val === undefined || val === null)) val = it.data['tpye'];
                    tr.innerHTML += '<td>' + (val ?? '-') + '</td>';
                });
                tr.innerHTML += '<td class="actions"><button type="button" class="btn btn-secondary btn-edit" style="padding:4px 8px;font-size:12px;" data-cat="' + cat + '" data-idx="' + it.index + '">编辑</button>' +
                    '<button type="button" class="btn btn-danger btn-del" style="padding:4px 8px;font-size:12px;" data-cat="' + cat + '" data-idx="' + it.index + '">删除</button></td>';
                tbody.appendChild(tr);
            });
            } catch (e) {
                console.error(e);
                document.getElementById('count-' + cat).textContent = '加载失败: ' + e.message;
            }
        }

        async function toggleEnable(cat, idx, enabled) {
            try {
                const r = await fetch(API_BASE + '/enable/' + cat + '/' + idx + '?enabled=' + enabled, { method: 'POST' });
                if (!r.ok) throw new Error('操作失败');
                await loadList(cat);
            } catch (e) {
                alert('操作失败: ' + e.message);
            }
        }

        function updateParamFormVisibility() {
            var space = document.getElementById('formParamSpace') && document.getElementById('formParamSpace').value || 'state';
            var st = document.getElementById('formStateType') && document.getElementById('formStateType').value || 'direct';
            var stateGroup = document.getElementById('formStateTypeGroup');
            var actionRow = document.getElementById('formActionIdRow');
            var formulaRow = document.getElementById('formFormulaRow');
            if (stateGroup) stateGroup.style.display = space === 'state' ? '' : 'none';
            if (actionRow) actionRow.style.display = space === 'action' ? '' : 'none';
            if (formulaRow) formulaRow.style.display = (space === 'state' && st === 'derived') ? '' : 'none';
            if (space === 'state' && st === 'derived') {
                var excludeId = (document.getElementById('formParamId') && document.getElementById('formParamId').value || '').trim();
                populateFormFormulaParamRef(excludeId);
            }
        }
        function populateFormFormulaParamRef(excludeParamId) {
            var sel = document.getElementById('formFormulaParamRef');
            if (!sel) return;
            var cur = sel.value;
            sel.innerHTML = '<option value="">-- 选择状态参数 --</option>';
            var stateParams = _paramAllItems.filter(function(it) {
                var d = it.data || {};
                return getParamSpace(d) === 'state' && (d.id || '') !== excludeParamId && it.enabled !== false;
            });
            stateParams.forEach(function(it) {
                var d = it.data || {};
                var id = d.id || '';
                var name = (d.name || id);
                var typ = getStateType(d) === 'derived' ? '衍生' : '直采';
                var opt = document.createElement('option');
                opt.value = id;
                opt.textContent = id + ' (' + name + ' - ' + typ + ')';
                sel.appendChild(opt);
            });
            if (cur && stateParams.some(function(it){ return (it.data && it.data.id) === cur; })) sel.value = cur;
        }
        function showFormPanel(panelId) {
            document.querySelectorAll('.edit-form-panel').forEach(function(p){ p.classList.remove('active'); });
            var p = document.getElementById(panelId);
            if (p) p.classList.add('active');
        }

        async function buildScenarioForm(scenarioData) {
            var container = document.getElementById('scenarioBelongContainer');
            container.innerHTML = '<div style="color:#888;">加载资源列表...</div>';
            try {
                var respSys = await fetch(API_BASE + '/list/systems');
                var respDev = await fetch(API_BASE + '/list/devices');
                var respLine = await fetch(API_BASE + '/list/line');
                if (!respSys.ok || !respDev.ok || !respLine.ok) throw new Error('加载资源失败');
                var allSys = (await respSys.json()).data?.items || [];
                var allDev = (await respDev.json()).data?.items || [];
                var allLine = (await respLine.json()).data?.items || [];
                var sysData = allSys.filter(function(s){ return s.enabled !== false; });
                var devData = allDev.filter(function(d){ return d.enabled !== false; });
                var lineData = allLine.filter(function(l){ return l.enabled !== false; });
                var sd = scenarioData.system_devices || [];
                var sl = scenarioData.system_lines || [];
                var scenarioSysIds = [];
                if (Array.isArray(sd) && sd.length && sd[0] && typeof sd[0] === 'object' && sd[0].system_id) {
                    sd.forEach(function(g){ if (g.system_id && scenarioSysIds.indexOf(g.system_id) < 0) scenarioSysIds.push(g.system_id); });
                }
                if (Array.isArray(sl) && sl.length && sl[0] && typeof sl[0] === 'object' && sl[0].system_id) {
                    sl.forEach(function(g){ if (g.system_id && scenarioSysIds.indexOf(g.system_id) < 0) scenarioSysIds.push(g.system_id); });
                }
                if (scenarioSysIds.length === 0 && sysData.length && (sd.length || sl.length)) {
                    if (typeof (sd[0] || sl[0]) === 'string') {
                        var firstId = sysData[0] && sysData[0].data && (sysData[0].data.id || sysData[0].data.name);
                        if (firstId) scenarioSysIds = [firstId];
                    }
                }
                var getDevicesForSys = function(sid) {
                    if (!Array.isArray(sd) || !sd.length) return [];
                    if (typeof sd[0] === 'string') return sid === scenarioSysIds[0] ? sd : [];
                    var g = sd.find(function(x){ return x && x.system_id === sid; });
                    return g && g.devices ? g.devices : [];
                };
                var getLinesForSys = function(sid) {
                    if (!Array.isArray(sl) || !sl.length) return [];
                    if (typeof sl[0] === 'string') return sid === scenarioSysIds[0] ? sl : [];
                    var g = sl.find(function(x){ return x && x.system_id === sid; });
                    return g && g.lines ? g.lines : [];
                };
                var addOpt = sysData.filter(function(s) {
                    var sid = (s.data && (s.data.id || s.data.name)) || '';
                    return scenarioSysIds.indexOf(sid) < 0;
                });
                var html = '';
                var usedDevIds = {}, usedLineIds = {};
                scenarioSysIds.forEach(function(sid) {
                    getDevicesForSys(sid).forEach(function(did){ usedDevIds[did] = (usedDevIds[did] || 0) + 1; });
                    getLinesForSys(sid).forEach(function(lid){ usedLineIds[lid] = (usedLineIds[lid] || 0) + 1; });
                });
                if (addOpt.length) {
                    html += '<div class="scenario-add-sys">';
                    html += '<select id="scenarioAddSysSelect"><option value="">添加系统...</option>';
                    addOpt.forEach(function(s) {
                        var sid = (s.data && (s.data.id || s.data.name)) || '';
                        var sname = (s.data && s.data.name) || sid;
                        html += '<option value="' + sid.replace(/"/g,'&quot;') + '">' + (sid + (sname !== sid ? ' - ' + sname : '')).replace(/</g,'&lt;') + '</option>';
                    });
                    html += '</select><button type="button" class="btn btn-secondary" id="btnAddSysToScenario">添加</button></div>';
                }
                scenarioSysIds.forEach(function(sid) {
                    var s = sysData.find(function(x){ var xid = x.data && (x.data.id || x.data.name); return xid === sid; });
                    var sname = (s && s.data && s.data.name) || sid;
                    var selDev = getDevicesForSys(sid);
                    var selLine = getLinesForSys(sid);
                    var sidq = sid.replace(/"/g,'&quot;');
                    html += '<div class="scenario-sys-section" data-sysid="' + sidq + '">';
                    html += '<div class="scenario-sys-title">' + sid + (sname !== sid ? ' - ' + sname : '') + ' <button type="button" class="btn btn-danger btn-remove-sys" data-sysid="' + sidq + '">移除</button></div>';
                    html += '<div class="dual-list-wrap"><div class="dual-list-col"><label>可选设备</label><select multiple class="scenario-devices-available" data-sysid="' + sidq + '">';
                    devData.forEach(function(d) {
                        var did = (d.data && d.data.id) || '';
                        var dname = (d.data && d.data.name) || did;
                        var usedElse = (usedDevIds[did] || 0) - (selDev.indexOf(did) >= 0 ? 1 : 0);
                        if (usedElse > 0 || selDev.indexOf(did) >= 0) return;
                        html += '<option value="' + did.replace(/"/g,'&quot;') + '">' + (did + ' - ' + dname).replace(/</g,'&lt;') + '</option>';
                    });
                    html += '</select><div class="scenario-select-hint">可选</div></div>';
                    html += '<div class="dual-list-btns"><button type="button" class="btn btn-primary btn-sm btn-add-dev" data-sysid="' + sidq + '">添加 &gt;&gt;</button><button type="button" class="btn btn-secondary btn-sm btn-remove-dev" data-sysid="' + sidq + '">&lt;&lt; 移除</button></div>';
                    html += '<div class="dual-list-col"><label>已选设备</label><select multiple class="scenario-devices-selected" data-sysid="' + sidq + '">';
                    selDev.forEach(function(did) {
                        var d = devData.find(function(x){ return (x.data && x.data.id) === did; });
                        var dname = (d && d.data && d.data.name) || did;
                        html += '<option value="' + did.replace(/"/g,'&quot;') + '">' + (did + ' - ' + dname).replace(/</g,'&lt;') + '</option>';
                    });
                    html += '</select><div class="scenario-select-hint">已选 ' + selDev.length + ' 个</div></div></div>';
                    html += '<div class="dual-list-wrap"><div class="dual-list-col"><label>可选管路</label><select multiple class="scenario-lines-available" data-sysid="' + sidq + '">';
                    lineData.forEach(function(l) {
                        var lid = (l.data && (l.data.id || l.data.tpye)) || '';
                        var lname = (l.data && l.data.name) || lid;
                        var usedElse = (usedLineIds[lid] || 0) - (selLine.indexOf(lid) >= 0 ? 1 : 0);
                        if (usedElse > 0 || selLine.indexOf(lid) >= 0) return;
                        html += '<option value="' + (lid+'').replace(/"/g,'&quot;') + '">' + ((lid + ' - ' + lname)||'').replace(/</g,'&lt;') + '</option>';
                    });
                    html += '</select><div class="scenario-select-hint">可选</div></div>';
                    html += '<div class="dual-list-btns"><button type="button" class="btn btn-primary btn-sm btn-add-line" data-sysid="' + sidq + '">添加 &gt;&gt;</button><button type="button" class="btn btn-secondary btn-sm btn-remove-line" data-sysid="' + sidq + '">&lt;&lt; 移除</button></div>';
                    html += '<div class="dual-list-col"><label>已选管路</label><select multiple class="scenario-lines-selected" data-sysid="' + sidq + '">';
                    selLine.forEach(function(lid) {
                        var l = lineData.find(function(x){ var xid = x.data && (x.data.id || x.data.tpye); return xid === lid; });
                        var lname = (l && l.data && l.data.name) || lid;
                        html += '<option value="' + (lid+'').replace(/"/g,'&quot;') + '">' + ((lid + ' - ' + lname)||'').replace(/</g,'&lt;') + '</option>';
                    });
                    html += '</select><div class="scenario-select-hint">已选 ' + selLine.length + ' 个</div></div></div>';
                    html += '</div>';
                });
                if (!html) html = '<div class="scenario-sys-section">请先添加系统。</div>';
                container.innerHTML = html;
                _scenarioResources = { devData: devData, lineData: lineData };
                var addBtn = document.getElementById('btnAddSysToScenario');
                if (addBtn) addBtn.addEventListener('click', function() {
                    var sel = document.getElementById('scenarioAddSysSelect');
                    var sid = sel && sel.value;
                    if (!sid) return;
                    var data = collectScenarioFormData();
                    data.system_devices.push({ system_id: sid, devices: [] });
                    data.system_lines.push({ system_id: sid, lines: [] });
                    buildScenarioFormWithData(data);
                });
                container.querySelectorAll('.btn-remove-sys').forEach(function(btn) {
                    btn.addEventListener('click', function() {
                        var sid = btn.getAttribute('data-sysid');
                        var data = collectScenarioFormData();
                        data.system_devices = data.system_devices.filter(function(g){ return g.system_id !== sid; });
                        data.system_lines = data.system_lines.filter(function(g){ return g.system_id !== sid; });
                        buildScenarioFormWithData(data);
                    });
                });
                container.querySelectorAll('.btn-add-dev').forEach(function(btn) {
                    btn.addEventListener('click', function() { dualListAdd(btn.getAttribute('data-sysid'), 'device'); });
                });
                container.querySelectorAll('.btn-remove-dev').forEach(function(btn) {
                    btn.addEventListener('click', function() { dualListRemove(btn.getAttribute('data-sysid'), 'device'); });
                });
                container.querySelectorAll('.btn-add-line').forEach(function(btn) {
                    btn.addEventListener('click', function() { dualListAdd(btn.getAttribute('data-sysid'), 'line'); });
                });
                container.querySelectorAll('.btn-remove-line').forEach(function(btn) {
                    btn.addEventListener('click', function() { dualListRemove(btn.getAttribute('data-sysid'), 'line'); });
                });
            } catch (e) {
                container.innerHTML = '<div style="color:#c62828;">加载失败: ' + e.message + '</div>';
            }
        }

        function buildScenarioFormWithData(data) {
            buildScenarioForm({ system_devices: data.system_devices, system_lines: data.system_lines });
        }
        var _scenarioResources = null;
        function dualListAdd(sid, type) {
            var avail = document.querySelector('.scenario-' + type + 's-available[data-sysid="' + sid + '"]');
            var sel = document.querySelector('.scenario-' + type + 's-selected[data-sysid="' + sid + '"]');
            if (!avail || !sel) return;
            var changed = false;
            for (var i = avail.options.length - 1; i >= 0; i--) {
                if (avail.options[i].selected) { sel.appendChild(avail.options[i]); changed = true; }
            }
            if (changed) buildScenarioFormWithData(collectScenarioFormData());
        }
        function dualListRemove(sid, type) {
            var avail = document.querySelector('.scenario-' + type + 's-available[data-sysid="' + sid + '"]');
            var sel = document.querySelector('.scenario-' + type + 's-selected[data-sysid="' + sid + '"]');
            if (!avail || !sel) return;
            var changed = false;
            for (var i = sel.options.length - 1; i >= 0; i--) {
                if (sel.options[i].selected) { avail.appendChild(sel.options[i]); changed = true; }
            }
            if (changed) buildScenarioFormWithData(collectScenarioFormData());
        }
        function collectScenarioFormData() {
            var system_devices = [];
            var system_lines = [];
            document.querySelectorAll('#scenarioBelongContainer .scenario-sys-section').forEach(function(sec) {
                var sid = sec.getAttribute('data-sysid');
                if (!sid) return;
                var devs = [], lns = [];
                var dsel = sec.querySelector('.scenario-devices-selected');
                var lsel = sec.querySelector('.scenario-lines-selected');
                if (dsel) for (var i = 0; i < dsel.options.length; i++) devs.push(dsel.options[i].value);
                if (lsel) for (var i = 0; i < lsel.options.length; i++) lns.push(lsel.options[i].value);
                system_devices.push({ system_id: sid, devices: devs });
                system_lines.push({ system_id: sid, lines: lns });
            });
            return {
                id: parseInt(document.getElementById('formScenarioId').value, 10) || 0,
                system_devices: system_devices,
                system_lines: system_lines
            };
        }
        async function populateFormBelongtoSelect(selectedValue) {
            var sel = document.getElementById('formBelongto');
            if (!sel) return;
            sel.innerHTML = '<option value="">请选择</option>';
            try {
                var seen = {};
                var addOpt = function(id, name){ if (id && !seen[id]) { seen[id] = 1; var opt = document.createElement('option'); opt.value = id; opt.textContent = (name && name !== id) ? (id + ' - ' + name) : id; sel.appendChild(opt); } };
                var cfgResp = await fetch(API_BASE + '/config');
                if (cfgResp.ok) { var cfg = (await cfgResp.json()).data; if (cfg && cfg.site_id) addOpt(cfg.site_id, cfg.name || cfg.site_id); }
                var r0 = await fetch(API_BASE + '/list/systems');
                var r1 = await fetch(API_BASE + '/list/devices');
                var r2 = await fetch(API_BASE + '/list/line');
                if (r0.ok) { var j0 = await r0.json(); (j0.data && j0.data.items || []).forEach(function(s){ var id = s.data && (s.data.id || s.data.name); addOpt(id, s.data && s.data.name); }); }
                if (r1.ok) { var j1 = await r1.json(); (j1.data && j1.data.items || []).forEach(function(d){ var id = d.data && d.data.id; addOpt(id, d.data && d.data.name); }); }
                if (r2.ok) { var j2 = await r2.json(); (j2.data && j2.data.items || []).forEach(function(l){ var id = l.data && (l.data.id || l.data.tpye); addOpt(id, l.data && l.data.name); }); }
                sel.value = selectedValue || '';
            } catch (e) { console.error('加载归属选项失败:', e); }
        }
        async function populateFormProtocolSelect(selectedValue) {
            var sel = document.getElementById('formProtocol');
            if (!sel) return;
            sel.innerHTML = '<option value="">请选择参数协议</option>';
            try {
                var r = await fetch(PROTOCOL_API + '/protocols');
                if (r.ok) {
                    var j = await r.json();
                    var items = j.data && j.data.items || [];
                    items.forEach(function(it) {
                        var opt = document.createElement('option');
                        opt.value = it.id;
                        var sol = it.solution || it.name || '';
                        opt.textContent = sol + (it.id ? ' (id:' + it.id + ')' : '');
                        sel.appendChild(opt);
                    });
                }
                sel.value = selectedValue || '';
            } catch (e) { console.error('加载参数协议失败:', e); }
        }
        async function populateFormTagidSelect(protocolId, space, selectedTagid) {
            var sel = document.getElementById('formTagid');
            if (!sel) return;
            sel.innerHTML = '<option value="">' + (protocolId ? '请选择' : '请先选择参数协议') + '</option>';
            if (!protocolId) {
                if (selectedTagid) {
                    var opt = document.createElement('option');
                    opt.value = selectedTagid;
                    opt.textContent = selectedTagid + ' (当前)';
                    sel.appendChild(opt);
                    sel.value = selectedTagid;
                }
                return;
            }
            try {
                var r = await fetch(PROTOCOL_API + '/protocols/' + protocolId);
                if (!r.ok) return;
                var j = await r.json();
                var params = j.data && j.data.paramModels || [];
                var needCategory = space === 'state' ? 'property' : 'action';
                var seen = {};
                params.forEach(function(p) {
                    var cat = (p.category || 'property').toLowerCase();
                    if (cat !== needCategory) return;
                    var tid = p.tagid || '';
                    if (!tid || seen[tid]) return;
                    seen[tid] = 1;
                    var opt = document.createElement('option');
                    opt.value = tid;
                    opt.textContent = tid + (p.name ? ' - ' + p.name : '');
                    sel.appendChild(opt);
                });
                if (selectedTagid && !seen[selectedTagid]) {
                    var opt = document.createElement('option');
                    opt.value = selectedTagid;
                    opt.textContent = selectedTagid + ' (当前)';
                    sel.appendChild(opt);
                }
                sel.value = selectedTagid || '';
            } catch (e) { console.error('加载tagid选项失败:', e); }
        }
        async function addItem(cat) {
            editingIndex = -1;
            document.getElementById('modalTitle').textContent = '新增 ' + ({ systems:'系统', line:'管路', devices:'设备', param:'参数', scenarios:'场景' }[cat] || cat);
            if (cat === 'param') {
                showFormPanel('formParam');
                document.getElementById('formParamSpace').value = 'state';
                document.getElementById('formStateType').value = 'direct';
                document.getElementById('formParamId').value = '';
                document.getElementById('formParamName').value = '';
                await populateFormProtocolSelect('');
                await populateFormTagidSelect('', 'state', '');
                await populateFormBelongtoSelect('');
                document.getElementById('formActionId').value = '';
                document.getElementById('formFormula').value = '';
                updateParamFormVisibility();
            } else if (cat === 'scenarios') {
                showFormPanel('formScenario');
                document.getElementById('formScenarioId').value = '0';
                buildScenarioForm({ system_devices: [], system_lines: [] });
            } else {
                showFormPanel('formResource');
                document.getElementById('formId').value = '';
                document.getElementById('formType').value = '';
                document.getElementById('formName').value = '';
            }
            document.getElementById('editEnabled').checked = true;
            document.getElementById('editModal').classList.add('show');
        }

        async function editItem(cat, idx) {
            editingIndex = idx;
            var resp = await fetch(API_BASE + '/item/' + cat + '/' + idx);
            var json = await resp.json();
            var it = json.data;
            document.getElementById('modalTitle').textContent = '编辑';
            var cbWrap = document.getElementById('editEnabled') && document.getElementById('editEnabled').closest('.form-group-checkbox');
            if (cbWrap) cbWrap.style.display = '';
            if (cat === 'site') {
                showFormPanel('formSite');
                document.getElementById('formSiteId').value = it.data.site_id || '';
                document.getElementById('formSiteName').value = it.data.name || '';
                document.getElementById('formSiteVersion').value = it.data.version || '';
                if (cbWrap) cbWrap.style.display = 'none';
            } else if (cat === 'param') {
                showFormPanel('formParam');
                document.getElementById('formParamSpace').value = getParamSpace(it.data) || 'state';
                document.getElementById('formStateType').value = getStateType(it.data) || 'direct';
                document.getElementById('formParamId').value = it.data.id || '';
                document.getElementById('formParamName').value = it.data.name || '';
                var protocolId = it.data.protocol_id || '';
                var belongtoVal = it.data.belongto || '';
                if (it.data.tagid) {
                    try {
                        var r = await fetch(PROTOCOL_API + '/protocol-by-tagid?tagid=' + encodeURIComponent(it.data.tagid));
                        if (r.ok) {
                            var j = await r.json();
                            var info = j.data || {};
                            if (!protocolId) protocolId = (info.protocol_id || '').toString();
                            if (!belongtoVal && (info.parentid || '').toUpperCase() === 'SITE') {
                                var cfgR = await fetch(API_BASE + '/config');
                                if (cfgR.ok) { var cfg = (await cfgR.json()).data; if (cfg && cfg.site_id) belongtoVal = cfg.site_id; }
                            }
                        }
                    } catch (e) {}
                }
                await populateFormProtocolSelect(protocolId);
                await populateFormTagidSelect(protocolId, getParamSpace(it.data) || 'state', it.data.tagid || '');
                await populateFormBelongtoSelect(belongtoVal);
                document.getElementById('formActionId').value = it.data.actionid || '';
                document.getElementById('formFormula').value = it.data.formula || (it.data.source_params ? JSON.stringify(it.data.source_params) : '');
                updateParamFormVisibility();
            } else if (cat === 'scenarios') {
                showFormPanel('formScenario');
                document.getElementById('formScenarioId').value = it.data.id ?? it.index ?? 0;
                buildScenarioForm(it.data);
            } else {
                showFormPanel('formResource');
                var typeVal = it.data.type || it.data.tpye || '';
                document.getElementById('formId').value = it.data.id || '';
                document.getElementById('formType').value = typeVal;
                document.getElementById('formName').value = it.data.name || '';
            }
            document.getElementById('editEnabled').checked = it.enabled;
            document.getElementById('editModal').classList.add('show');
        }

        function closeModal() {
            document.getElementById('editModal').classList.remove('show');
        }

        function collectFormData() {
            var cat = currentCategory;
            var data;
            if (cat === 'site') {
                data = {
                    site_id: (document.getElementById('formSiteId') && document.getElementById('formSiteId').value || '').trim(),
                    name: (document.getElementById('formSiteName') && document.getElementById('formSiteName').value || '').trim(),
                    version: (document.getElementById('formSiteVersion') && document.getElementById('formSiteVersion').value || '').trim()
                };
            } else if (cat === 'param') {
                var pid = (document.getElementById('formProtocol') && document.getElementById('formProtocol').value || '').trim();
                data = {
                    id: document.getElementById('formParamId').value.trim(),
                    name: document.getElementById('formParamName').value.trim(),
                    belongto: document.getElementById('formBelongto').value.trim(),
                    tagid: document.getElementById('formTagid').value.trim(),
                    param_space: document.getElementById('formParamSpace').value || 'state',
                    state_type: document.getElementById('formStateType').value || 'direct'
                };
                if (pid) data.protocol_id = parseInt(pid, 10);
                if (data.param_space === 'action') {
                    var aid = document.getElementById('formActionId').value.trim();
                    if (aid) data.actionid = aid;
                }
                if (data.param_space === 'state' && data.state_type === 'derived') {
                    var f = document.getElementById('formFormula').value.trim();
                    if (f) {
                        if (f.startsWith('[')) try { data.source_params = JSON.parse(f); } catch(e) { data.formula = f; }
                        else data.formula = f;
                    }
                }
            } else if (cat === 'scenarios') {
                data = collectScenarioFormData();
            } else {
                data = {
                    id: document.getElementById('formId').value.trim(),
                    type: document.getElementById('formType').value.trim(),
                    name: document.getElementById('formName').value.trim()
                };
                if (cat === 'line') data.tpye = data.type;
            }
            return data;
        }

        async function saveEdit() {
            var data = collectFormData();
            if (currentCategory !== 'scenarios' && currentCategory !== 'site' && (!data.id || !data.name)) {
                alert('请填写 ID 和 名称');
                return;
            }
            if (currentCategory === 'param' && !data.id) {
                alert('请填写 ID');
                return;
            }
            if (currentCategory === 'param' && !data.belongto) {
                alert('请选择归属');
                return;
            }
            if (currentCategory === 'param' && data.param_space === 'state' && data.state_type === 'direct' && !data.tagid) {
                alert('请选择参数协议并选择 tagid');
                return;
            }
            if (currentCategory === 'param' && data.param_space === 'state' && data.state_type === 'derived') {
                var f = (document.getElementById('formFormula') && document.getElementById('formFormula').value || '').trim();
                if (!f) {
                    alert('衍生状态请填写计算公式或依赖参数');
                    return;
                }
            }
            if (currentCategory === 'scenarios') {
                var devSet = {}, lineSet = {}, hasDup = false;
                (data.system_devices || []).forEach(function(g) {
                    (g.devices || []).forEach(function(d) {
                        if (devSet[d]) { alert('设备 ' + d + ' 不能重复配置给多个系统'); hasDup = true; }
                        devSet[d] = g.system_id;
                    });
                });
                (data.system_lines || []).forEach(function(g) {
                    (g.lines || []).forEach(function(l) {
                        if (lineSet[l]) { alert('管路 ' + l + ' 不能重复配置给多个系统'); hasDup = true; }
                        lineSet[l] = g.system_id;
                    });
                });
                if (hasDup) return;
            }
            try {
                const enabled = document.getElementById('editEnabled').checked;
                if (editingIndex >= 0 || currentCategory === 'site') {
                    const r = await fetch(API_BASE + '/update/' + currentCategory + '/' + editingIndex, {
                        method: 'PUT',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ data, enabled })
                    });
                    if (!r.ok) throw new Error('更新失败');
                } else {
                    const r = await fetch(API_BASE + '/add/' + currentCategory + '?enabled=' + enabled, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(data)
                    });
                    if (!r.ok) throw new Error('添加失败');
                }
                closeModal();
                await loadList(currentCategory);
            } catch (e) {
                alert('保存失败: ' + e.message);
            }
        }

        async function delItem(cat, idx) {
            if (!confirm('确定删除？')) return;
            try {
                const r = await fetch(API_BASE + '/delete/' + cat + '/' + idx, { method: 'DELETE' });
                if (!r.ok) throw new Error('删除失败');
                await loadList(cat);
            } catch (e) {
                alert('删除失败: ' + e.message);
            }
        }

        function init() {
            bindEvents();
            document.getElementById('resources-panel').style.display = 'block';
            try { switchTab('site'); } catch (e) { console.error('init:', e); }
        }
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', init);
        } else {
            init();
        }
    </script>
</body>
</html>'''
