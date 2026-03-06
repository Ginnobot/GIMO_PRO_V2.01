"""
离线数据转换工具 - 服务层
支持转换记录持久化，作为能效诊断的数据源
"""

import json
import os
from typing import List, Dict, Any, Optional, BinaryIO
from datetime import datetime
from io import StringIO
import csv

from app.modules.data_converter.schemas import (
    ConversionResult,
    ConversionTask,
    ConversionSummary,
)
from app.common.utils import generate_id
from app.core.logging import get_logger

logger = get_logger(__name__)


class DataConverterService:
    """数据转换服务（支持持久化）"""
    
    # 持久化文件路径
    DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "..", "data")
    RECORDS_FILE = "conversion_records.json"
    
    def __init__(self):
        self._tasks: Dict[str, ConversionTask] = {}
        self._saved_records: List[Dict[str, Any]] = []  # 持久化的转换记录
        self._ensure_data_dir()
        self._load_records()
    
    def _ensure_data_dir(self):
        """确保数据目录存在"""
        if not os.path.exists(self.DATA_DIR):
            os.makedirs(self.DATA_DIR)
    
    def _get_records_path(self) -> str:
        """获取记录文件路径"""
        return os.path.join(self.DATA_DIR, self.RECORDS_FILE)
    
    def _load_records(self):
        """加载持久化的转换记录"""
        records_path = self._get_records_path()
        if os.path.exists(records_path):
            try:
                with open(records_path, 'r', encoding='utf-8') as f:
                    self._saved_records = json.load(f)
                logger.info(f"加载了 {len(self._saved_records)} 组历史转换记录")
            except Exception as e:
                logger.error(f"加载转换记录失败: {e}")
                self._saved_records = []
    
    def _save_records(self):
        """保存转换记录到文件"""
        try:
            records_path = self._get_records_path()
            with open(records_path, 'w', encoding='utf-8') as f:
                json.dump(self._saved_records, f, ensure_ascii=False, indent=2)
            logger.info(f"保存了 {len(self._saved_records)} 组转换记录")
        except Exception as e:
            logger.error(f"保存转换记录失败: {e}")
    
    def get_saved_records(self) -> List[Dict[str, Any]]:
        """获取所有保存的转换记录（不含数据行，仅摘要）"""
        return [{
            "record_id": r.get("record_id"),
            "name": r.get("name"),
            "created_at": r.get("created_at"),
            "file_names": r.get("file_names", []),
            "total_rows": r.get("total_rows", 0),
            "total_columns": r.get("total_columns", 0),
        } for r in self._saved_records]
    
    def get_record_by_id(self, record_id: str) -> Optional[Dict[str, Any]]:
        """获取指定ID的转换记录（含完整数据）"""
        for r in self._saved_records:
            if r.get("record_id") == record_id:
                return r
        return None
    
    def get_record_data(self, record_id: str) -> Optional[List[Dict[str, Any]]]:
        """获取指定记录的数据行"""
        record = self.get_record_by_id(record_id)
        if record:
            return record.get("rows", [])
        return None
    
    def delete_record(self, record_id: str) -> bool:
        """删除指定的转换记录"""
        for i, r in enumerate(self._saved_records):
            if r.get("record_id") == record_id:
                del self._saved_records[i]
                self._save_records()
                logger.info(f"已删除转换记录: {record_id}")
                return True
        return False
    
    def save_conversion_result(
        self,
        task: ConversionTask,
        name: Optional[str] = None,
    ) -> str:
        """保存转换结果为持久化记录"""
        record_id = generate_id("conv_rec")
        
        # 合并所有文件的数据行
        all_rows = []
        all_columns = set()
        for result in task.results:
            all_rows.extend(result.rows)
            all_columns.update(result.columns)
        
        record = {
            "record_id": record_id,
            "name": name or f"转换记录_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            "created_at": datetime.now().isoformat(),
            "file_names": task.file_names,
            "total_rows": len(all_rows),
            "total_columns": len(all_columns),
            "columns": self._sort_columns(list(all_columns)),
            "rows": all_rows,
        }
        
        self._saved_records.append(record)
        self._save_records()
        
        logger.info(f"保存转换记录: {record_id}, {len(all_rows)} 行")
        return record_id
    
    async def convert_json_file(
        self,
        file_name: str,
        content: str,
        param_field: str = "param",
    ) -> ConversionResult:
        """
        转换单个JSON文件
        
        支持格式:
        1. JSONL (每行一个JSON对象)
        2. JSON数组
        3. 单个JSON对象
        """
        rows = []
        columns = set()
        errors = []
        
        lines = content.strip().split('\n')
        
        for line_num, line in enumerate(lines, 1):
            line = line.strip()
            if not line:
                continue
            
            try:
                obj = json.loads(line)
                
                row_data = self._extract_row_data(obj, param_field, line_num)
                
                if row_data:
                    rows.append(row_data)
                    columns.update(row_data.keys())
                    
            except json.JSONDecodeError as e:
                errors.append(f"行{line_num}: JSON解析错误 - {e}")
        
        if not rows and content.strip().startswith('['):
            try:
                data_list = json.loads(content)
                for idx, obj in enumerate(data_list, 1):
                    row_data = self._extract_row_data(obj, param_field, idx)
                    if row_data:
                        rows.append(row_data)
                        columns.update(row_data.keys())
            except json.JSONDecodeError as e:
                errors.append(f"JSON数组解析错误: {e}")
        
        sorted_columns = self._sort_columns(list(columns))
        
        return ConversionResult(
            file_name=file_name,
            total_rows=len(rows),
            columns=sorted_columns,
            rows=rows,
            errors=errors,
        )
    
    def _extract_row_data(
        self, 
        obj: Dict[str, Any], 
        param_field: str,
        row_index: int,
    ) -> Dict[str, Any]:
        """提取行数据"""
        row = {"_row_index": row_index}
        
        if "site_id" in obj:
            row["site_id"] = obj["site_id"]
        
        if "timestamp" in obj:
            row["timestamp"] = obj["timestamp"]
        
        if "data_version" in obj:
            row["data_version"] = obj["data_version"]
        
        if param_field in obj and isinstance(obj[param_field], dict):
            params = obj[param_field]
            for key, value in params.items():
                row[key] = self._format_value(value)
        else:
            for key, value in obj.items():
                if key not in ["site_id", "timestamp", "data_version"]:
                    row[key] = self._format_value(value)
        
        # 计算系统COP = 总冷量 / 总功率
        row["_system_cop"] = self._calculate_system_cop(row)
        
        return row
    
    def _calculate_system_cop(self, row: Dict[str, Any]) -> Optional[float]:
        """
        计算系统COP
        COP = 总冷量(kW) / 总功率(kW)
        
        总冷量 = 低温系统冷量1 + 低温系统冷量2 + 中温系统冷量1 + 中温系统冷量2
        总功率 = 主机功率 + 水泵功率 + 冷却塔功率
        """
        try:
            # 计算总冷量
            cooling_fields = [
                "Res_L_CoolingCap1", "Res_L_CoolingCap2",
                "Res_M_CoolingCap1", "Res_M_CoolingCap2"
            ]
            total_cooling = 0
            for field in cooling_fields:
                val = row.get(field)
                if val is not None and isinstance(val, (int, float)):
                    total_cooling += val
            
            # 计算总功率
            # 主机功率
            chiller_power_fields = [
                "Res_L_CH1_Power", "Res_L_CH2_Power",
                "Res_M_CH3_Power", "Res_M_CH4_Power"
            ]
            # 水泵功率
            pump_power_fields = [
                "Res_L_CHP1_Power", "Res_L_CHP2_Power",
                "Res_M_CHP1_Power", "Res_M_CHP2_Power",
                "Res_CWP1_Power", "Res_CWP2_Power", "Res_CWP3_Power",
            ]
            # 冷却塔功率
            tower_power_fields = [
                "Res_CT1_Power", "Res_CT2_Power", "Res_CT3_Power",
            ]
            
            total_power = 0
            for field in chiller_power_fields + pump_power_fields + tower_power_fields:
                val = row.get(field)
                if val is not None and isinstance(val, (int, float)):
                    total_power += val
            
            # 计算COP
            if total_power > 0 and total_cooling > 0:
                cop = total_cooling / total_power
                return round(cop, 3)
            
            return None
        except Exception:
            return None
    
    def _format_value(self, value: Any) -> Any:
        """格式化值"""
        if isinstance(value, float):
            return round(value, 6)
        elif isinstance(value, bool):
            return value
        elif isinstance(value, (list, dict)):
            return json.dumps(value, ensure_ascii=False)
        return value
    
    def _sort_columns(self, columns: List[str]) -> List[str]:
        """排序列名，关键列提前"""
        # 优先列顺序:
        # 1. _row_index
        # 2. site_id  
        # 3. timestamp
        # 4. _system_cop (系统COP)
        # 5. Sys_CtrlMode (控制模式)
        # 6. Sys_Topology (拓扑方案)
        # 7. data_version
        # 其他列按字母排序
        priority = [
            "_row_index", "site_id", "timestamp", "_system_cop",
            "Sys_CtrlMode", "Sys_Topology", "data_version"
        ]
        
        priority_cols = [c for c in priority if c in columns]
        other_cols = sorted([c for c in columns if c not in priority])
        
        return priority_cols + other_cols
    
    async def convert_multiple_files(
        self,
        files: List[Dict[str, Any]],
    ) -> ConversionTask:
        """转换多个文件"""
        task_id = generate_id("conv")
        
        task = ConversionTask(
            task_id=task_id,
            file_names=[f["name"] for f in files],
            status="processing",
        )
        
        all_columns = set()
        
        for file_info in files:
            result = await self.convert_json_file(
                file_info["name"],
                file_info["content"],
            )
            task.results.append(result)
            all_columns.update(result.columns)
        
        task.status = "completed"
        self._tasks[task_id] = task
        
        logger.info(f"转换完成: {task_id}, 文件数: {len(files)}")
        
        return task
    
    async def get_task(self, task_id: str) -> Optional[ConversionTask]:
        """获取转换任务"""
        return self._tasks.get(task_id)
    
    async def get_summary(self, task_id: str) -> Optional[ConversionSummary]:
        """获取转换摘要"""
        task = self._tasks.get(task_id)
        if not task:
            return None
        
        all_columns = set()
        total_rows = 0
        file_summaries = []
        
        for result in task.results:
            all_columns.update(result.columns)
            total_rows += result.total_rows
            file_summaries.append({
                "file_name": result.file_name,
                "rows": result.total_rows,
                "columns": len(result.columns),
                "errors": len(result.errors),
            })
        
        return ConversionSummary(
            task_id=task_id,
            total_files=len(task.results),
            total_rows=total_rows,
            columns=self._sort_columns(list(all_columns)),
            file_summaries=file_summaries,
        )
    
    async def export_to_csv(self, task_id: str) -> Optional[str]:
        """导出为CSV"""
        task = self._tasks.get(task_id)
        if not task:
            return None
        
        all_columns = set()
        all_rows = []
        
        for result in task.results:
            all_columns.update(result.columns)
            for row in result.rows:
                row["_source_file"] = result.file_name
                all_rows.append(row)
        
        columns = self._sort_columns(list(all_columns))
        columns.append("_source_file")
        
        output = StringIO()
        writer = csv.DictWriter(output, fieldnames=columns, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(all_rows)
        
        return output.getvalue()
    
    async def convert_local_file(self, file_path: str) -> ConversionResult:
        """转换本地文件"""
        if not os.path.exists(file_path):
            return ConversionResult(
                file_name=os.path.basename(file_path),
                total_rows=0,
                columns=[],
                rows=[],
                errors=[f"文件不存在: {file_path}"],
            )
        
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        return await self.convert_json_file(
            os.path.basename(file_path),
            content,
        )


data_converter_service = DataConverterService()
