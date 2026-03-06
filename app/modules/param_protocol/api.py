"""
参数协议管理 - API 与 Web 界面
"""

from typing import Optional, Dict, Any
from fastapi import APIRouter, HTTPException, Body
from fastapi.responses import HTMLResponse, PlainTextResponse

from app.modules.param_protocol.service import param_protocol_service
from app.common.schemas import BaseResponse

router = APIRouter(prefix="/param-protocol", tags=["参数协议管理"])


@router.get("/", response_class=HTMLResponse)
async def param_protocol_page():
    """参数协议管理 Web 界面"""
    return _get_param_protocol_html()


@router.get("/protocols")
async def list_protocols():
    """获取所有参数协议列表"""
    items = await param_protocol_service.list_protocols()
    return BaseResponse.success({"items": items})


@router.get("/storage-mode")
async def get_storage_mode():
    """获取当前存储模式：db | file"""
    return BaseResponse.success({"storage_mode": param_protocol_service.get_storage_mode()})


@router.get("/protocols/{protocol_id}")
async def get_protocol(protocol_id: int):
    """获取协议详情（含参数列表）"""
    data = await param_protocol_service.get_protocol(protocol_id)
    if not data:
        raise HTTPException(404, "协议不存在")
    return BaseResponse.success(data)


@router.post("/protocols")
async def create_protocol(body: Dict[str, Any] = Body(...)):
    """新建参数协议"""
    name = body.get("name", "").strip()
    if not name:
        raise HTTPException(400, "协议名称不能为空")
    pid = await param_protocol_service.create_protocol(
        name=name,
        description=body.get("description", ""),
        param_models=body.get("param_models"),
    )
    return BaseResponse.success({"id": pid}, "新建成功")


@router.post("/protocols/{protocol_id}/clone")
async def clone_protocol(protocol_id: int, new_name: str):
    """复制协议为新版本"""
    pid = await param_protocol_service.clone_protocol(protocol_id, new_name)
    return BaseResponse.success({"id": pid}, "复制成功")


@router.put("/protocols/{protocol_id}")
async def update_protocol(protocol_id: int, body: Dict[str, Any] = Body(...)):
    """更新协议基本信息"""
    ok = await param_protocol_service.update_protocol(
        protocol_id,
        name=body.get("name"),
        description=body.get("description"),
    )
    if not ok:
        raise HTTPException(404, "协议不存在")
    return BaseResponse.success(None, "更新成功")


@router.delete("/protocols/{protocol_id}")
async def delete_protocol(protocol_id: int):
    """删除协议"""
    ok = await param_protocol_service.delete_protocol(protocol_id)
    if not ok:
        raise HTTPException(404, "协议不存在")
    return BaseResponse.success(None, "删除成功")


@router.post("/protocols/{protocol_id}/params")
async def add_param(protocol_id: int, body: Dict[str, Any] = Body(...)):
    """向协议添加参数"""
    param_id = await param_protocol_service.add_param(protocol_id, body)
    return BaseResponse.success({"id": param_id}, "添加成功")


@router.put("/params/{param_id}")
async def update_param(param_id: int, body: Dict[str, Any] = Body(...)):
    """更新参数"""
    ok = await param_protocol_service.update_param(param_id, body)
    if not ok:
        raise HTTPException(404, "参数不存在")
    return BaseResponse.success(None, "更新成功")


@router.delete("/params/{param_id}")
async def delete_param(param_id: int):
    """删除参数"""
    ok = await param_protocol_service.delete_param(param_id)
    if not ok:
        raise HTTPException(404, "参数不存在")
    return BaseResponse.success(None, "删除成功")


@router.post("/import")
async def import_json(body: Optional[Dict] = Body(default=None)):
    """从 JSON 导入创建新协议，body: { content: "..." }"""
    content = ((body or {}).get("content") or "").strip()
    if not content:
        raise HTTPException(400, "请提供 content 字段（JSON 内容）")
    pid = await param_protocol_service.import_from_json(content)
    return BaseResponse.success({"id": pid}, "导入成功")


@router.get("/protocols/{protocol_id}/export")
async def export_protocol(protocol_id: int):
    """导出协议为 JSON"""
    try:
        text = await param_protocol_service.export_json(protocol_id)
        return PlainTextResponse(text, media_type="application/json")
    except ValueError as e:
        raise HTTPException(404, str(e))


def _get_param_protocol_html() -> str:
    return '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>参数协议管理</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f0f2f5; padding: 24px; }
        .container { max-width: 1400px; margin: 0 auto; }
        .page-header { margin-bottom: 24px; }
        .page-header h1 { font-size: 1.5rem; color: #1a1a1a; margin-bottom: 4px; font-weight: 600; }
        .page-header p { color: #666; font-size: 13px; }
        .card { background: #fff; border-radius: 10px; box-shadow: 0 2px 8px rgba(0,0,0,0.06); padding: 24px; margin-bottom: 20px; }
        .card-header { display: flex; justify-content: space-between; align-items: center; padding-bottom: 16px; margin-bottom: 16px; border-bottom: 2px solid #e8eaed; flex-wrap: wrap; gap: 12px; }
        .card-header h2 { font-size: 1.1rem; color: #1a1a1a; margin: 0; font-weight: 600; }
        .toolbar { margin-bottom: 15px; display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
        .btn { padding: 8px 16px; border: none; border-radius: 4px; cursor: pointer; font-size: 13px; }
        .btn-primary { background: #1976d2; color: #fff; }
        .btn-success { background: #2e7d32; color: #fff; }
        .btn-danger { background: #c62828; color: #fff; }
        .btn-secondary { background: #757575; color: #fff; }
        .btn-sm { padding: 4px 10px; font-size: 12px; }
        table { width: 100%; border-collapse: collapse; font-size: 13px; }
        th, td { padding: 10px 12px; border-bottom: 1px solid #eee; text-align: left; }
        th { background: #f5f5f5; font-weight: 600; }
        .actions { display: flex; gap: 6px; }
        .modal { display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.5); z-index: 1000; align-items: center; justify-content: center; padding: 20px; }
        .modal.show { display: flex; }
        .modal-content { background: #fff; border-radius: 8px; padding: 24px; max-width: 560px; width: 100%; max-height: 90vh; overflow-y: auto; }
        .form-group { margin-bottom: 12px; }
        .form-group label { display: block; font-size: 12px; color: #666; margin-bottom: 4px; }
        .form-group input, .form-group select, .form-group textarea { width: 100%; padding: 8px 12px; border: 1px solid #ddd; border-radius: 4px; font-size: 13px; }
        .form-row { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
        .form-row.single { grid-template-columns: 1fr; }
        .protocol-list { display: flex; flex-direction: column; gap: 8px; }
        .protocol-item { padding: 12px 16px; border: 1px solid #e0e2e5; border-radius: 8px; cursor: pointer; display: flex; justify-content: space-between; align-items: center; }
        .protocol-item:hover { background: #f5f9fc; border-color: #1976d2; }
        .protocol-item.active { background: #e3f2fd; border-color: #1976d2; }
        .protocol-item .name { font-weight: 500; color: #333; }
        .protocol-item .meta { font-size: 12px; color: #888; margin-top: 4px; }
        .layout { display: grid; grid-template-columns: 320px 1fr; gap: 20px; min-height: 500px; }
        .param-filter { display: flex; gap: 10px; margin-bottom: 12px; flex-wrap: wrap; }
        .param-filter input { padding: 6px 10px; border: 1px solid #ddd; border-radius: 4px; font-size: 13px; min-width: 180px; }
        .empty-state { text-align: center; padding: 60px 20px; color: #888; }
        .required { color: #d32f2f; }
    </style>
</head>
<body>
    <div class="container">
        <div class="page-header">
            <h1>参数协议管理</h1>
            <p>管理参数协议版本，参数 tagid 为唯一标识。修改协议时请新建版本。</p>
        </div>

        <div class="layout">
            <div class="card">
                <div class="card-header">
                    <h2>参数协议列表</h2>
                    <button type="button" class="btn btn-primary" id="btnNewProtocol">新建协议</button>
                </div>
                <div class="toolbar">
                    <button type="button" class="btn btn-secondary" id="btnImport">导入 JSON</button>
                </div>
                <div class="protocol-list" id="protocolList">
                    <div class="empty-state">加载中...</div>
                </div>
            </div>

            <div class="card" id="detailPanel" style="display:none;">
                <div class="card-header">
                    <h2 id="detailTitle">协议详情</h2>
                    <div>
                        <button type="button" class="btn btn-secondary btn-sm" id="btnClone">复制为新版本</button>
                        <button type="button" class="btn btn-success btn-sm" id="btnExport">导出 JSON</button>
                        <button type="button" class="btn btn-primary btn-sm" id="btnAddParam">添加参数</button>
                        <button type="button" class="btn btn-danger btn-sm" id="btnDeleteProtocol">删除协议</button>
                    </div>
                </div>
                <div class="param-filter">
                    <input type="text" id="paramSearch" placeholder="搜索 tagid / 名称 / parentid">
                </div>
                <div style="overflow-x:auto;max-height:500px;overflow-y:auto;">
                    <table id="paramTable">
                        <thead>
                            <tr>
                                <th>tagid</th>
                                <th>名称</th>
                                <th>parentid</th>
                                <th>category</th>
                                <th>datatype</th>
                                <th>paramType</th>
                                <th width="100">操作</th>
                            </tr>
                        </thead>
                        <tbody></tbody>
                    </table>
                </div>
            </div>
        </div>
    </div>

    <div class="modal" id="modalProtocol">
        <div class="modal-content">
            <h3 id="modalProtocolTitle">新建参数协议</h3>
            <div class="form-group">
                <label>协议名称 (solution) <span class="required">*</span></label>
                <input type="text" id="formProtocolName" placeholder="如 paramModel V2.2.06">
            </div>
            <div class="form-group">
                <label>描述</label>
                <textarea id="formProtocolDesc" rows="2" placeholder="协议描述"></textarea>
            </div>
            <div style="display:flex;gap:10px;margin-top:16px;">
                <button type="button" class="btn btn-primary" id="btnSaveProtocol">保存</button>
                <button type="button" class="btn btn-secondary" id="btnCloseProtocol">取消</button>
            </div>
        </div>
    </div>

    <div class="modal" id="modalParam">
        <div class="modal-content">
            <h3 id="modalParamTitle">添加参数</h3>
            <div class="form-row">
                <div class="form-group">
                    <label>tagid (唯一标识) <span class="required">*</span></label>
                    <input type="text" id="formTagid" placeholder="如 SITE_P_S_MODEL">
                </div>
                <div class="form-group">
                    <label>名称 <span class="required">*</span></label>
                    <input type="text" id="formParamName" placeholder="如 控制模式">
                </div>
            </div>
            <div class="form-row">
                <div class="form-group">
                    <label>parentid</label>
                    <input type="text" id="formParentid" placeholder="如 SITE">
                </div>
                <div class="form-group">
                    <label>parentname</label>
                    <input type="text" id="formParentname" placeholder="如 机房模型">
                </div>
            </div>
            <div class="form-row">
                <div class="form-group">
                    <label>category</label>
                    <select id="formCategory">
                        <option value="property">property</option>
                        <option value="action">action</option>
                    </select>
                </div>
                <div class="form-group">
                    <label>datatype</label>
                    <select id="formDatatype">
                        <option value="浮点">浮点</option>
                        <option value="整数">整数</option>
                        <option value="布尔">布尔</option>
                    </select>
                </div>
            </div>
            <div class="form-group">
                <label>paramType</label>
                <select id="formParamType">
                    <option value="">-</option>
                    <option value="control_param">control_param</option>
                    <option value="env_param">env_param</option>
                    <option value="result_param">result_param</option>
                    <option value="condition_param">condition_param</option>
                    <option value="basic_param">basic_param</option>
                    <option value="equipment_param">equipment_param</option>
                </select>
            </div>
            <div class="form-group">
                <label>description</label>
                <input type="text" id="formDescription" placeholder="参数描述">
            </div>
            <div style="display:flex;gap:10px;margin-top:16px;">
                <button type="button" class="btn btn-primary" id="btnSaveParam">保存</button>
                <button type="button" class="btn btn-secondary" id="btnCloseParam">取消</button>
            </div>
        </div>
    </div>

    <div class="modal" id="modalImport">
        <div class="modal-content">
            <h3>导入 JSON</h3>
            <div class="toolbar" style="margin-bottom:10px;">
                <input type="file" id="fileImport" accept=".json,.jsonc" style="display:none">
                <button type="button" class="btn btn-secondary" id="btnSelectFile">选择文件</button>
            </div>
            <div class="form-group">
                <label>或粘贴 parammodel.json 内容</label>
                <textarea id="pasteJson" style="min-height:260px;font-family:monospace;font-size:12px;" placeholder='{"solution":"...", "paramModels":[...]}'></textarea>
            </div>
            <div style="display:flex;gap:10px;margin-top:16px;">
                <button type="button" class="btn btn-primary" id="btnDoImport">导入</button>
                <button type="button" class="btn btn-secondary" id="btnCloseImport">取消</button>
            </div>
        </div>
    </div>

    <script>
        var API = (function(){ var p = window.location.pathname; return p.replace(/\\/?$/, '') || '/api/v1/param-protocol'; })();
        var currentProtocolId = null;
        var currentProtocol = null;
        var editingParamId = null;

        async function loadProtocols() {
            try {
                var r = await fetch(API + '/protocols');
                var j = await r.json();
                var items = j.data && j.data.items || [];
                var list = document.getElementById('protocolList');
                if (!items.length) {
                    list.innerHTML = '<div class="empty-state">暂无协议，请新建或导入</div>';
                    return;
                }
                list.innerHTML = items.map(function(it) {
                    var active = it.id === currentProtocolId ? ' active' : '';
                    return '<div class="protocol-item' + active + '" data-id="' + it.id + '">' +
                        '<div><div class="name">' + (it.name || '').replace(/</g,'&lt;') + '</div>' +
                        '<div class="meta">' + (it.param_count || 0) + ' 参数 · ' + ((it.updated_at || '').slice(0,10) || '-') + '</div></div></div>';
                }).join('');
                list.querySelectorAll('.protocol-item').forEach(function(el) {
                    el.onclick = function() { selectProtocol(parseInt(el.dataset.id)); };
                });
            } catch (e) {
                document.getElementById('protocolList').innerHTML = '<div class="empty-state">加载失败: ' + e.message + '</div>';
            }
        }

        async function selectProtocol(id) {
            currentProtocolId = id;
            try {
                var r = await fetch(API + '/protocols/' + id);
                var j = await r.json();
                currentProtocol = j.data;
                document.getElementById('detailPanel').style.display = 'block';
                document.getElementById('detailTitle').textContent = currentProtocol.name || '协议详情';
                renderParams(currentProtocol.paramModels || []);
                loadProtocols();
            } catch (e) {
                alert('加载失败: ' + e.message);
            }
        }

        function renderParams(params) {
            var search = (document.getElementById('paramSearch').value || '').toLowerCase();
            var filtered = params;
            if (search) {
                filtered = params.filter(function(p) {
                    var s = ((p.tagid||'')+(p.name||'')+(p.parentid||'')).toLowerCase();
                    return s.indexOf(search) >= 0;
                });
            }
            var tbody = document.querySelector('#paramTable tbody');
            tbody.innerHTML = filtered.map(function(p) {
                return '<tr><td>' + (p.tagid||'').replace(/</g,'&lt;') + '</td><td>' + (p.name||'').replace(/</g,'&lt;') + '</td>' +
                    '<td>' + (p.parentid||'').replace(/</g,'&lt;') + '</td><td>' + (p.category||'') + '</td>' +
                    '<td>' + (p.datatype||'') + '</td><td>' + (p.paramType||'').replace(/</g,'&lt;') + '</td>' +
                    '<td class="actions"><button type="button" class="btn btn-secondary btn-sm btn-edit-param" data-id="' + p.id + '">编辑</button>' +
                    '<button type="button" class="btn btn-danger btn-sm btn-del-param" data-id="' + p.id + '">删除</button></td></tr>';
            }).join('');
            tbody.querySelectorAll('.btn-edit-param').forEach(function(b) { b.onclick = function() { editParam(parseInt(b.dataset.id)); }; });
            tbody.querySelectorAll('.btn-del-param').forEach(function(b) { b.onclick = function() { delParam(parseInt(b.dataset.id)); }; });
        }

        function openProtocolModal(title, name, desc) {
            document.getElementById('modalProtocolTitle').textContent = title;
            document.getElementById('formProtocolName').value = name || '';
            document.getElementById('formProtocolDesc').value = desc || '';
            document.getElementById('modalProtocol').classList.add('show');
        }

        async function saveProtocol() {
            var name = document.getElementById('formProtocolName').value.trim();
            if (!name) { alert('请填写协议名称'); return; }
            try {
                var r = await fetch(API + '/protocols', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ name: name, description: document.getElementById('formProtocolDesc').value.trim(), param_models: [] })
                });
                var body = await r.json();
                if (body.code !== 0) throw new Error(body.message || '保存失败');
                document.getElementById('modalProtocol').classList.remove('show');
                loadProtocols();
                if (body.data && body.data.id) selectProtocol(body.data.id);
            } catch (e) { alert(e.message); }
        }

        document.getElementById('btnNewProtocol').onclick = function() { openProtocolModal('新建参数协议', '', ''); };
        document.getElementById('btnSaveProtocol').onclick = saveProtocol;
        document.getElementById('btnCloseProtocol').onclick = function() { document.getElementById('modalProtocol').classList.remove('show'); };

        document.getElementById('btnImport').onclick = function() { document.getElementById('modalImport').classList.add('show'); };
        document.getElementById('btnSelectFile').onclick = function() { document.getElementById('fileImport').click(); };
        document.getElementById('fileImport').onchange = async function() {
            var f = this.files[0];
            if (!f) return;
            var t = await f.text();
            document.getElementById('pasteJson').value = t;
            document.getElementById('modalImport').classList.add('show');
            this.value = '';
        };

        document.getElementById('btnDoImport').onclick = async function() {
            var content = document.getElementById('pasteJson').value.trim();
            if (!content) { alert('请粘贴或选择 JSON 文件'); return; }
            try {
                var r = await fetch(API + '/import', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ content: content })
                });
                var j = await r.json();
                if (j.code !== 0) throw new Error(j.message || '导入失败');
                document.getElementById('modalImport').classList.remove('show');
                document.getElementById('pasteJson').value = '';
                loadProtocols();
                if (j.data && j.data.id) selectProtocol(j.data.id);
            } catch (e) { alert(e.message); }
        };
        document.getElementById('btnCloseImport').onclick = function() { document.getElementById('modalImport').classList.remove('show'); };

        document.getElementById('btnClone').onclick = async function() {
            if (!currentProtocolId) return;
            var name = prompt('新版本名称（如 paramModel V2.2.07）', (currentProtocol && currentProtocol.name || '') + ' copy');
            if (!name) return;
            try {
                var r = await fetch(API + '/protocols/' + currentProtocolId + '/clone?new_name=' + encodeURIComponent(name), { method: 'POST' });
                var j = await r.json();
                if (j.code !== 0) throw new Error(j.message || '复制失败');
                loadProtocols();
                if (j.data && j.data.id) selectProtocol(j.data.id);
            } catch (e) { alert(e.message); }
        };

        document.getElementById('btnExport').onclick = function() {
            if (!currentProtocolId) return;
            window.open(API + '/protocols/' + currentProtocolId + '/export', '_blank');
        };

        document.getElementById('btnDeleteProtocol').onclick = async function() {
            if (!currentProtocolId || !confirm('确定删除该协议？')) return;
            try {
                var r = await fetch(API + '/protocols/' + currentProtocolId, { method: 'DELETE' });
                var j = await r.json();
                if (j.code !== 0) throw new Error(j.message || '删除失败');
                currentProtocolId = null;
                currentProtocol = null;
                document.getElementById('detailPanel').style.display = 'none';
                loadProtocols();
            } catch (e) { alert(e.message); }
        };

        document.getElementById('btnAddParam').onclick = function() {
            editingParamId = null;
            document.getElementById('modalParamTitle').textContent = '添加参数';
            document.getElementById('formTagid').value = '';
            document.getElementById('formParamName').value = '';
            document.getElementById('formParentid').value = '';
            document.getElementById('formParentname').value = '';
            document.getElementById('formCategory').value = 'property';
            document.getElementById('formDatatype').value = '浮点';
            document.getElementById('formParamType').value = '';
            document.getElementById('formDescription').value = '';
            document.getElementById('formTagid').readOnly = false;
            document.getElementById('modalParam').classList.add('show');
        };

        function editParam(id) {
            var p = (currentProtocol.paramModels || []).find(function(x) { return x.id === id; });
            if (!p) return;
            editingParamId = id;
            document.getElementById('modalParamTitle').textContent = '编辑参数';
            document.getElementById('formTagid').value = p.tagid || '';
            document.getElementById('formParamName').value = p.name || '';
            document.getElementById('formParentid').value = p.parentid || '';
            document.getElementById('formParentname').value = p.parentname || '';
            document.getElementById('formCategory').value = p.category || 'property';
            document.getElementById('formDatatype').value = p.datatype || '浮点';
            document.getElementById('formParamType').value = p.paramType || '';
            document.getElementById('formDescription').value = p.description || '';
            document.getElementById('formTagid').readOnly = true;
            document.getElementById('modalParam').classList.add('show');
        }

        async function delParam(id) {
            if (!confirm('确定删除该参数？')) return;
            try {
                var r = await fetch(API + '/params/' + id, { method: 'DELETE' });
                var j = await r.json();
                if (j.code !== 0) throw new Error(j.message || '删除失败');
                selectProtocol(currentProtocolId);
            } catch (e) { alert(e.message); }
        }

        document.getElementById('btnSaveParam').onclick = async function() {
            var tagid = document.getElementById('formTagid').value.trim();
            var name = document.getElementById('formParamName').value.trim();
            if (!tagid || !name) { alert('请填写 tagid 和名称'); return; }
            var body = {
                tagid: tagid,
                name: name,
                parentid: document.getElementById('formParentid').value.trim(),
                parentname: document.getElementById('formParentname').value.trim(),
                category: document.getElementById('formCategory').value,
                datatype: document.getElementById('formDatatype').value,
                paramType: document.getElementById('formParamType').value,
                description: document.getElementById('formDescription').value.trim()
            };
            try {
                var url, method;
                if (editingParamId) {
                    url = API + '/params/' + editingParamId;
                    method = 'PUT';
                    delete body.tagid;
                } else {
                    url = API + '/protocols/' + currentProtocolId + '/params';
                    method = 'POST';
                    body = body;
                }
                var r = await fetch(url, { method: method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
                var j = await r.json();
                if (j.code !== 0) throw new Error(j.message || '保存失败');
                document.getElementById('modalParam').classList.remove('show');
                selectProtocol(currentProtocolId);
            } catch (e) { alert(e.message); }
        };
        document.getElementById('btnCloseParam').onclick = function() { document.getElementById('modalParam').classList.remove('show'); };

        document.getElementById('paramSearch').oninput = function() {
            if (currentProtocol) renderParams(currentProtocol.paramModels || []);
        };

        loadProtocols();
    </script>
</body>
</html>'''
