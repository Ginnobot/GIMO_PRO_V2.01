/* strategy-log.js - Control strategy log page script */
(function(){
    var API_BASE = '/api/v1/strategy-log';
    window.isConnected = false;
    window.refreshInterval = null;
    window.currentPage = 1;
    window.pageSize = 50;
    window.totalRecords = 0;
    window.lastRecordCount = 0;

    window.toggleConnection = function() {
        var btn = document.getElementById('connectBtn');
        if (!btn) return;
        if (window.isConnected) {
            fetch(API_BASE + '/disconnect', { method: 'POST' }).catch(function(e){});
            window.isConnected = false;
            if (window.updateConnectionUI) window.updateConnectionUI();
            if (window.stopAutoRefresh) window.stopAutoRefresh();
            return;
        }
        btn.disabled = true;
        btn.textContent = '连接中...';
        var host = document.getElementById('brokerHost').value;
        var port = document.getElementById('brokerPort').value;
        var topic = document.getElementById('topic').value;
        var url = API_BASE + '/connect?broker_host=' + encodeURIComponent(host) + '&broker_port=' + encodeURIComponent(port) + '&topic=' + encodeURIComponent(topic);
        var ctrl = new AbortController();
        var timeoutId = setTimeout(function(){ ctrl.abort(); }, 25000);
        fetch(url, { method: 'POST', signal: ctrl.signal })
            .then(function(r){ clearTimeout(timeoutId); return r.json(); })
            .then(function(result) {
                if (result.code === 0) {
                    window.isConnected = true;
                    if (window.startAutoRefresh) window.startAutoRefresh();
                } else {
                    var msg = result.detail || result.message || '未知错误';
                    alert('连接失败: ' + (Array.isArray(msg) ? msg.join(', ') : msg));
                }
            })
            .catch(function(error) {
                clearTimeout(timeoutId);
                var errMsg = (error.name === 'AbortError') ? '连接超时，请检查网络或 Broker 是否可达' : (error.message || '网络错误');
                alert('连接失败: ' + errMsg);
            })
            .then(function() {
                btn.disabled = false;
                btn.textContent = '连接';
                if (window.updateConnectionUI) window.updateConnectionUI();
            });
    };
})();

var API_BASE = '/api/v1/strategy-log';
var isConnected = false;
var refreshInterval = null;
var currentPage = 1;
var pageSize = 50;
var totalRecords = 0;
var lastRecordCount = 0;

try { document.getElementById('connectBtn').addEventListener('click', window.toggleConnection); } catch (e) {}
try { document.getElementById('modalCloseBtn').addEventListener('click', function(){ document.getElementById('modalRaw').classList.remove('show'); }); } catch (e) {}

function updateConnectionUI() {
    var btn = document.getElementById('connectBtn');
    var dot = document.getElementById('statusDot');
    var text = document.getElementById('statusText');
    if (!btn) return;
    var conn = window.isConnected !== undefined ? window.isConnected : isConnected;
    btn.disabled = false;
    if (conn) {
        btn.textContent = '断开';
        btn.className = 'btn btn-danger';
        if (dot) dot.className = 'status-dot connected';
        if (text) text.textContent = '已连接';
    } else {
        btn.textContent = '连接';
        btn.className = 'btn btn-primary';
        if (dot) dot.className = 'status-dot disconnected';
        if (text) text.textContent = '未连接';
    }
}
window.updateConnectionUI = updateConnectionUI;

async function fetchStatus() {
    try {
        var response = await fetch(API_BASE + '/status');
        var result = await response.json();
        if (result.code === 0) {
            var stats = result.data;
            isConnected = stats.is_connected;
            window.isConnected = isConnected;
            updateConnectionUI();
            if (document.getElementById('autoRefresh').checked) {
                startAutoRefresh();
            }
            document.getElementById('messageCount').textContent = stats.messages_received || 0;
            document.getElementById('bytesReceived').textContent = formatBytes(stats.bytes_received || 0);
            document.getElementById('recordCount').textContent = stats.record_count || 0;
            document.getElementById('totalRecords').textContent = stats.total_records_ever || stats.record_count || 0;
            if (stats.last_message_time) {
                var time = new Date(stats.last_message_time);
                document.getElementById('lastMessageTime').textContent = time.toLocaleTimeString('zh-CN');
            }
            document.getElementById('duplicatesSkipped').textContent = stats.duplicates_skipped || 0;
            if (stats.record_count > lastRecordCount) fetchRecords();
            lastRecordCount = stats.record_count;
        }
    } catch (e) { console.error('获取状态失败:', e); }
}

var columnNameMap = {};

async function fetchRecords() {
    try {
        var offset = (currentPage - 1) * pageSize;
        var response = await fetch(API_BASE + '/records?limit=' + pageSize + '&offset=' + offset);
        var result = await response.json();
        if (result.code === 0) {
            columnNameMap = result.data.column_names || {};
            renderTable(result.data.records, result.data.columns);
            totalRecords = result.data.total;
            updatePagination();
        }
    } catch (e) { console.error('获取记录失败:', e); }
}

function formatCellValue(value) {
    if (value === undefined || value === null) return '';
    if (typeof value === 'object') return JSON.stringify(value);
    return String(value);
}

function parseMaybeJson(val) {
    if (typeof val === 'object') return val;
    if (typeof val !== 'string') return val;
    try { return JSON.parse(val); } catch (e) { return val; }
}

function renderTreeNode(key, value, labelMap) {
    var label = labelMap[key] || key;
    var isObj = value !== null && typeof value === 'object' && !Array.isArray(value);
    var isArr = Array.isArray(value);
    var expandable = isObj || isArr;
    var id = 'tn-' + Math.random().toString(36).slice(2);
    var valPreview = '';
    if (!expandable) valPreview = formatCellValue(value);
    else if (isArr) valPreview = '[' + value.length + ' 项]';
    else valPreview = '{' + Object.keys(value).length + ' 个键}';
    var escapedVal = valPreview.replace(/</g, '&lt;').replace(/"/g, '&quot;');
    var html = '<div class="tree-node">';
    html += '<div class="tree-node-header" ' + (expandable ? 'onclick="toggleTree(\'' + id + '\')"' : '') + '>';
    html += '<span class="expand-icon">' + (expandable ? '\u25b6' : '') + '</span>';
    html += '<span class="node-key">' + label.replace(/</g, '&lt;') + '</span>';
    html += '<span class="node-value" title="' + escapedVal + '">' + escapedVal + '</span>';
    html += '</div>';
    if (expandable) {
        var items = isArr ? value.map(function(v,i){ return [String(i),v]; }) : Object.entries(value);
        var childLabels = { predicted_cooling_capacity: '预测冷量', system_control: '系统控制', start_stop_strategy: '启停策略', parameter_optimization: '参数优化', devices: '设备', systems: '系统' };
        html += '<div class="tree-node-children" id="' + id + '" style="display:none;">';
        for (var ii = 0; ii < items.length; ii++) {
            var kv = items[ii];
            html += renderTreeNode(kv[0], kv[1], Object.assign({}, labelMap, childLabels));
        }
        html += '</div>';
    }
    html += '</div>';
    return html;
}

function toggleTree(id) {
    var el = document.getElementById(id);
    if (!el) return;
    var parent = el.previousElementSibling;
    var icon = parent && parent.querySelector('.expand-icon');
    if (el.style.display === 'none') {
        el.style.display = 'block';
        if (icon) icon.textContent = '▼';
    } else {
        el.style.display = 'none';
        if (icon) icon.textContent = '▶';
    }
}
window.toggleTree = toggleTree;

function viewRawData(record) {
    var raw = record._raw_item || record;
    var ctx = record._receive_ctx || {};
    var combined = Object.assign({ _receive_time: record._receive_time, _topic: record._topic, input_site_id: ctx.input_site_id, input_timestamp: ctx.input_timestamp, optimizer_name: ctx.optimizer_name }, raw);
    document.getElementById('modalRawContent').textContent = JSON.stringify(combined, null, 2);
    document.getElementById('modalRaw').classList.add('show');
}
window.viewRawData = viewRawData;

var TREE_LABELS = { input_site_id: '输入站点', input_timestamp: '输入时间', optimizer_name: '优化器', rank: '排名', predicted_cop: '预测COP', current_cop: '当前COP', cop_improvement: 'COP提升', cop_improvement_percent: 'COP提升%', predicted_cooling_capacity: '预测冷量', system_control: '系统控制', start_stop_strategy: '启停策略', capacity_constraint_note: '容量约束说明', parameter_optimization: '参数优化', opt_timestamp: '优化时间', site: '站点', scenario: '场景', sys_id: '系统ID', devices: '设备', systems: '系统' };

function renderTable(records, columns) {
    var container = document.getElementById('tableContainer');
    document.getElementById('showingCount').textContent = records.length;
    if (!records || records.length === 0) {
        container.innerHTML = '<div class="empty-state"><svg viewBox="0 0 24 24" fill="#0d47a1"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2z"/></svg><h3>等待数据...</h3><p>连接MQTT后，parameter_only 数据将在此显示</p></div>';
        return;
    }
    var html = '<div class="tree-list">';
    records.forEach(function(record, idx) {
        var ctx = record._receive_ctx || {};
        var header = (record.input_site_id || ctx.input_site_id || '-') + ' | ' + (record.input_timestamp || ctx.input_timestamp || record._receive_time || '-') + ' | 优化器: ' + (record.optimizer_name || ctx.optimizer_name || '-') + ' | rank:' + (record.rank != null ? record.rank : '-');
        html += '<div class="tree-record">';
        html += '<div class="tree-record-header">';
        html += '<span>#' + (record._row_index || idx + 1) + ' ' + header.replace(/</g, '&lt;') + '</span>';
        html += '<button class="btn-view-raw" onclick="viewRawData(window._recordsRef[' + idx + '])">查看原数据</button>';
        html += '</div>';
        var root = {};
        if (record._raw_item) {
            root = Object.assign({ input_site_id: ctx.input_site_id, input_timestamp: ctx.input_timestamp || record.input_timestamp, optimizer_name: ctx.optimizer_name }, record._raw_item);
        } else {
            root = {
                input_site_id: record.input_site_id || ctx.input_site_id,
                input_timestamp: record.input_timestamp || ctx.input_timestamp,
                optimizer_name: record.optimizer_name != null ? record.optimizer_name : ctx.optimizer_name,
                rank: record.rank,
                predicted_cop: record.predicted_cop,
                current_cop: record.current_cop,
                cop_improvement: record.cop_improvement,
                cop_improvement_percent: record.cop_improvement_percent,
                capacity_constraint_note: record.capacity_constraint_note,
                predicted_cooling_capacity: parseMaybeJson(record.predicted_cooling_capacity),
                parameter_optimization: { timestamp: record.opt_timestamp, site: record.site, scenario: record.scenario, system_control: parseMaybeJson(record.system_control) },
                start_stop_strategy: parseMaybeJson(record.start_stop_strategy),
            };
        }
        html += '<div style="padding:12px 16px;">';
        var rootEntries = Object.keys(root).map(function(k){ return [k, root[k]]; });
        for (var ei = 0; ei < rootEntries.length; ei++) {
            var k = rootEntries[ei][0], v = rootEntries[ei][1];
            if (k === '_raw_item' || k === '_receive_ctx' || k === '_row_index' || k === '_receive_time' || k === '_topic') continue;
            if (v === undefined || v === null) continue;
            html += renderTreeNode(k, v, TREE_LABELS);
        }
        html += '</div></div>';
    });
    html += '</div>';
    container.innerHTML = html;
    window._recordsRef = records;
}

function updatePagination() {
    var totalPages = Math.max(1, Math.ceil(totalRecords / pageSize));
    var pagination = document.getElementById('pagination');
    if (totalPages > 1) {
        pagination.style.display = 'flex';
        document.getElementById('pageInfo').textContent = currentPage + ' / ' + totalPages;
        document.getElementById('prevBtn').disabled = currentPage <= 1;
        document.getElementById('nextBtn').disabled = currentPage >= totalPages;
    } else {
        pagination.style.display = 'none';
    }
}

function changePage(delta) {
    var totalPages = Math.max(1, Math.ceil(totalRecords / pageSize));
    var newPage = currentPage + delta;
    if (newPage >= 1 && newPage <= totalPages) {
        currentPage = newPage;
        fetchRecords();
    }
}
window.changePage = changePage;

async function clearRecords() {
    var rc = document.getElementById('recordCount').textContent;
    if (confirm('确定要清空所有 ' + rc + ' 条策略日志记录吗？')) {
        try {
            await fetch(API_BASE + '/records', { method: 'DELETE' });
            lastRecordCount = 0;
            currentPage = 1;
            document.getElementById('persistInfo').textContent = '';
            fetchRecords();
            fetchStatus();
            alert('已清空所有记录');
        } catch (e) { alert('清空失败: ' + e.message); }
    }
}
window.clearRecords = clearRecords;

async function saveRecords() {
    try {
        var response = await fetch(API_BASE + '/save', { method: 'POST' });
        var result = await response.json();
        if (result.code === 0) alert('已保存 ' + (result.data.record_count || 0) + ' 条记录到文件');
        else alert('保存失败: ' + result.message);
    } catch (e) { alert('保存失败: ' + e.message); }
}
window.saveRecords = saveRecords;

function formatBytes(bytes) {
    if (!bytes) return '0';
    if (bytes < 1024) return bytes + 'B';
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + 'KB';
    return (bytes / (1024 * 1024)).toFixed(1) + 'MB';
}

function startAutoRefresh() {
    if (refreshInterval) clearInterval(refreshInterval);
    if (document.getElementById('autoRefresh').checked) {
        refreshInterval = setInterval(fetchStatus, 2000);
    }
}
window.startAutoRefresh = startAutoRefresh;

function stopAutoRefresh() {
    if (refreshInterval) { clearInterval(refreshInterval); refreshInterval = null; }
}
window.stopAutoRefresh = stopAutoRefresh;

document.getElementById('autoRefresh').addEventListener('change', function() {
    if (this.checked && isConnected) startAutoRefresh();
    else stopAutoRefresh();
});

async function loadAutoConnectStatus() {
    try {
        var response = await fetch(API_BASE + '/auto-connect');
        var result = await response.json();
        if (result.code === 0) {
            var enabled = result.data.auto_connect;
            document.getElementById('autoConnectCheckbox').checked = enabled;
            document.getElementById('autoConnectStatus').textContent = enabled ? '(已启用)' : '';
        }
    } catch (e) { console.error('加载自动连接设置失败:', e); }
}

document.getElementById('autoConnectCheckbox').addEventListener('change', async function() {
    var enabled = this.checked;
    try {
        var response = await fetch(API_BASE + '/auto-connect?enabled=' + enabled, { method: 'POST' });
        var result = await response.json();
        if (result.code === 0) document.getElementById('autoConnectStatus').textContent = enabled ? '(已启用)' : '';
        else { this.checked = !enabled; alert('设置失败: ' + result.message); }
    } catch (e) { this.checked = !enabled; alert('设置失败: ' + e.message); }
});

fetchStatus().then(function() {
    var rc = parseInt(document.getElementById('recordCount').textContent, 10) || 0;
    if (rc > 0 && !isConnected) document.getElementById('persistInfo').textContent = '(已加载 ' + rc + ' 条历史记录)';
    if (document.getElementById('autoRefresh').checked) startAutoRefresh();
});
loadAutoConnectStatus();
fetchRecords();
