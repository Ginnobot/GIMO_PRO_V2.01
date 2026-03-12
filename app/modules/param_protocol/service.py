"""
参数协议管理服务
存储：数据库优先，文件备用
"""

import re
import json
from typing import Dict, Any, List, Optional
from pathlib import Path
from datetime import datetime

from sqlalchemy import select, func

from app.core.logging import get_logger
from app.core.database import db_manager
from app.modules.param_protocol.models import ParamProtocol, ParamModel

logger = get_logger(__name__)

DEFAULT_PARAMMODEL_PATH = Path(__file__).parent.parent.parent / "docs" / "design" / "parammodel.json"


def _strip_jsonc_comments(content: str) -> str:
    """移除 JSONC 注释"""
    content = re.sub(r"//.*?$", "", content, flags=re.MULTILINE)
    content = re.sub(r"/\*.*?\*/", "", content, flags=re.DOTALL)
    return content


def _param_to_dict(pm: "ParamModel") -> Dict:
    return {
        "id": pm.id,
        "tagid": pm.tagid,
        "name": pm.name,
        "parentid": pm.parentid or "",
        "parentname": pm.parentname or "",
        "category": pm.category,
        "datatype": pm.datatype,
        "paramType": pm.param_type or "",
        "description": pm.description or "",
    }


class ParamProtocolService:
    """参数协议管理服务 - 数据库优先，文件备用"""

    def __init__(self):
        self._storage_mode: str = "db"
        self._file_path = Path(__file__).parent.parent.parent / "data" / "param_protocols.json"
        self._file_path.parent.mkdir(parents=True, exist_ok=True)

    def _use_db(self) -> bool:
        return db_manager._engine is not None

    def get_storage_mode(self) -> str:
        """当前存储模式：db | file"""
        return self._storage_mode

    def _load_from_file(self) -> Dict[str, Any]:
        """从文件加载所有协议"""
        if not self._file_path.exists():
            return {"protocols": [], "next_protocol_id": 1, "next_param_id": 1}
        try:
            with open(self._file_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"加载参数协议文件失败: {e}")
            return {"protocols": [], "next_protocol_id": 1, "next_param_id": 1}

    def _save_to_file(self, data: Dict[str, Any]) -> bool:
        """保存到文件"""
        try:
            data.setdefault("protocols", [])
            data.setdefault("next_protocol_id", 1)
            data.setdefault("next_param_id", 1)
            with open(self._file_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            logger.error(f"保存参数协议到文件失败: {e}")
            return False

    async def list_protocols(self) -> List[Dict[str, Any]]:
        """获取所有参数协议列表"""
        if self._use_db():
            try:
                async with db_manager.session_factory() as session:
                    stmt = select(ParamProtocol).order_by(ParamProtocol.updated_at.desc())
                    result = await session.execute(stmt)
                    rows = result.scalars().all()
                    out = []
                    for r in rows:
                        cnt_stmt = select(func.count()).select_from(ParamModel).where(ParamModel.protocol_id == r.id)
                        cnt_r = await session.execute(cnt_stmt)
                        param_count = cnt_r.scalar() or 0
                        out.append({
                            "id": r.id,
                            "name": r.name,
                            "solution": r.name,
                            "description": r.description or "",
                            "param_count": param_count,
                            "created_at": r.created_at.isoformat() if r.created_at else None,
                            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
                        })
                    self._storage_mode = "db"
                    return out
            except Exception as e:
                logger.warning(f"从数据库加载参数协议失败: {e}，回退到文件")
        self._storage_mode = "file"
        data = self._load_from_file()
        protocols = data.get("protocols", [])
        return [
            {
                "id": p.get("id", 0),
                "name": p.get("name", ""),
                "solution": p.get("name", ""),
                "description": p.get("description", ""),
                "param_count": len(p.get("paramModels", [])),
                "created_at": p.get("created_at"),
                "updated_at": p.get("updated_at"),
            }
            for p in protocols
        ]

    async def get_protocol_id_by_tagid(self, tagid: str) -> Optional[int]:
        """根据 tagid 查找所属的协议 id"""
        r = await self.get_param_model_by_tagid(tagid)
        return r.get("protocol_id") if r else None

    async def get_param_model_by_tagid(self, tagid: str) -> Optional[Dict[str, Any]]:
        """根据 tagid 查找 paramModel 及协议 id，用于自动带出 protocol_id、归属等"""
        if not (tagid or "").strip():
            return None
        tagid = tagid.strip()
        protocols = await self.list_protocols()
        for p in protocols:
            pid = p.get("id")
            if pid is None:
                continue
            detail = await self.get_protocol(pid)
            if detail and detail.get("paramModels"):
                for pm in detail["paramModels"]:
                    if (pm.get("tagid") or "").strip() == tagid:
                        return {"protocol_id": pid, "parentid": pm.get("parentid") or ""}
        return None

    async def get_tagid_to_name_map(self) -> Dict[str, str]:
        """获取 tagid -> name 映射，供配置管理等展示用。仅从数据库/存储中读取，JSON 为上传格式"""
        mapping: Dict[str, str] = {}
        protocols = await self.list_protocols()
        for p in protocols:
            pid = p.get("id")
            if pid is None:
                continue
            detail = await self.get_protocol(pid)
            if detail and detail.get("paramModels"):
                for pm in detail["paramModels"]:
                    tid = (pm.get("tagid") or "").strip()
                    if tid and tid not in mapping:
                        mapping[tid] = (pm.get("name") or "").strip() or tid
        return mapping

    async def get_protocol(self, protocol_id: int) -> Optional[Dict[str, Any]]:
        """获取单个协议详情（含参数列表）"""
        if self._use_db():
            try:
                async with db_manager.session_factory() as session:
                    stmt = select(ParamProtocol).where(ParamProtocol.id == protocol_id)
                    result = await session.execute(stmt)
                    p = result.scalar_one_or_none()
                    if not p:
                        return None
                    stmt2 = select(ParamModel).where(ParamModel.protocol_id == protocol_id).order_by(ParamModel.sort_order, ParamModel.id)
                    r2 = await session.execute(stmt2)
                    params = r2.scalars().all()
                    param_list = [_param_to_dict(pm) for pm in params]
                    self._storage_mode = "db"
                    return {
                        "id": p.id,
                        "name": p.name,
                        "description": p.description or "",
                        "created_at": p.created_at.isoformat() if p.created_at else None,
                        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
                        "paramModels": param_list,
                    }
            except Exception as e:
                logger.warning(f"从数据库获取协议失败: {e}，回退到文件")
        self._storage_mode = "file"
        data = self._load_from_file()
        for p in data.get("protocols", []):
            if p.get("id") == protocol_id:
                return {
                    "id": p.get("id"),
                    "name": p.get("name", ""),
                    "description": p.get("description", ""),
                    "created_at": p.get("created_at"),
                    "updated_at": p.get("updated_at"),
                    "paramModels": p.get("paramModels", []),
                }
        return None

    async def create_protocol(self, name: str, description: str = "", param_models: Optional[List[Dict]] = None) -> int:
        """新建参数协议"""
        if self._use_db():
            try:
                async with db_manager.session_factory() as session:
                    p = ParamProtocol(name=name, description=description)
                    session.add(p)
                    await session.flush()
                    protocol_id = p.id
                    if param_models:
                        for i, pm in enumerate(param_models):
                            m = ParamModel(
                                protocol_id=protocol_id,
                                tagid=pm.get("tagid", ""),
                                name=pm.get("name", ""),
                                parentid=pm.get("parentid"),
                                parentname=pm.get("parentname"),
                                category=pm.get("category", "property"),
                                datatype=pm.get("datatype", "浮点"),
                                param_type=pm.get("paramType") or pm.get("param_type"),
                                description=pm.get("description"),
                                sort_order=i,
                            )
                            session.add(m)
                    await session.commit()
                    self._storage_mode = "db"
                    logger.info(f"新建参数协议: {name} id={protocol_id}")
                    return protocol_id
            except Exception as e:
                logger.warning(f"数据库创建协议失败: {e}，回退到文件")
        self._storage_mode = "file"
        data = self._load_from_file()
        protocols = data.get("protocols", [])
        next_pid = data.get("next_protocol_id", len(protocols) + 1)
        next_param_id = data.get("next_param_id", 1)
        now = datetime.now().isoformat()
        param_models = param_models or []
        param_list = []
        for pm in param_models:
            param_list.append({
                "id": next_param_id,
                "tagid": pm.get("tagid", ""),
                "name": pm.get("name", ""),
                "parentid": pm.get("parentid") or "",
                "parentname": pm.get("parentname") or "",
                "category": pm.get("category", "property"),
                "datatype": pm.get("datatype", "浮点"),
                "paramType": pm.get("paramType") or pm.get("param_type") or "",
                "description": pm.get("description") or "",
            })
            next_param_id += 1
        new_protocol = {
            "id": next_pid,
            "name": name,
            "description": description or "",
            "created_at": now,
            "updated_at": now,
            "paramModels": param_list,
        }
        protocols.append(new_protocol)
        data["protocols"] = protocols
        data["next_protocol_id"] = next_pid + 1
        data["next_param_id"] = next_param_id
        self._save_to_file(data)
        logger.info(f"新建参数协议(文件): {name} id={next_pid}")
        return next_pid

    async def update_protocol(self, protocol_id: int, name: Optional[str] = None, description: Optional[str] = None) -> bool:
        """更新协议基本信息"""
        if self._use_db():
            try:
                async with db_manager.session_factory() as session:
                    stmt = select(ParamProtocol).where(ParamProtocol.id == protocol_id)
                    result = await session.execute(stmt)
                    p = result.scalar_one_or_none()
                    if not p:
                        return False
                    if name is not None:
                        p.name = name
                    if description is not None:
                        p.description = description
                    await session.commit()
                    self._storage_mode = "db"
                    return True
            except Exception as e:
                logger.warning(f"数据库更新协议失败: {e}，回退到文件")
        self._storage_mode = "file"
        data = self._load_from_file()
        for p in data.get("protocols", []):
            if p.get("id") == protocol_id:
                if name is not None:
                    p["name"] = name
                if description is not None:
                    p["description"] = description
                p["updated_at"] = datetime.now().isoformat()
                self._save_to_file(data)
                return True
        return False

    async def clone_protocol(self, protocol_id: int, new_name: str) -> int:
        """复制协议为新版本"""
        data = await self.get_protocol(protocol_id)
        if not data:
            raise ValueError("协议不存在")
        param_models = [
            {
                "tagid": pm.get("tagid"),
                "name": pm.get("name"),
                "parentid": pm.get("parentid"),
                "parentname": pm.get("parentname"),
                "category": pm.get("category", "property"),
                "datatype": pm.get("datatype", "浮点"),
                "paramType": pm.get("paramType"),
                "description": pm.get("description"),
            }
            for pm in data.get("paramModels", [])
        ]
        return await self.create_protocol(name=new_name, description=data.get("description", ""), param_models=param_models)

    async def add_param(self, protocol_id: int, param: Dict[str, Any]) -> int:
        """向协议添加参数"""
        if self._use_db():
            try:
                async with db_manager.session_factory() as session:
                    stmt = select(ParamModel).where(ParamModel.protocol_id == protocol_id).order_by(ParamModel.sort_order.desc())
                    r = await session.execute(stmt)
                    last = r.scalars().first()
                    sort_order = (last.sort_order + 1) if last else 0
                    m = ParamModel(
                        protocol_id=protocol_id,
                        tagid=param.get("tagid", ""),
                        name=param.get("name", ""),
                        parentid=param.get("parentid"),
                        parentname=param.get("parentname"),
                        category=param.get("category", "property"),
                        datatype=param.get("datatype", "浮点"),
                        param_type=param.get("paramType") or param.get("param_type"),
                        description=param.get("description"),
                        sort_order=sort_order,
                    )
                    session.add(m)
                    await session.commit()
                    self._storage_mode = "db"
                    return m.id
            except Exception as e:
                logger.warning(f"数据库添加参数失败: {e}，回退到文件")
        self._storage_mode = "file"
        data = self._load_from_file()
        next_param_id = data.get("next_param_id", 1)
        for p in data.get("protocols", []):
            if p.get("id") == protocol_id:
                param_models = p.setdefault("paramModels", [])
                new_pm = {
                    "id": next_param_id,
                    "tagid": param.get("tagid", ""),
                    "name": param.get("name", ""),
                    "parentid": param.get("parentid") or "",
                    "parentname": param.get("parentname") or "",
                    "category": param.get("category", "property"),
                    "datatype": param.get("datatype", "浮点"),
                    "paramType": param.get("paramType") or param.get("param_type") or "",
                    "description": param.get("description") or "",
                }
                param_models.append(new_pm)
                p["updated_at"] = datetime.now().isoformat()
                data["next_param_id"] = next_param_id + 1
                self._save_to_file(data)
                return next_param_id
        raise ValueError("协议不存在")

    async def update_param(self, param_id: int, data: Dict[str, Any]) -> bool:
        """更新参数"""
        if self._use_db():
            try:
                async with db_manager.session_factory() as session:
                    stmt = select(ParamModel).where(ParamModel.id == param_id)
                    result = await session.execute(stmt)
                    m = result.scalar_one_or_none()
                    if not m:
                        return False
                    if "tagid" in data:
                        m.tagid = data["tagid"]
                    if "name" in data:
                        m.name = data["name"]
                    if "parentid" in data:
                        m.parentid = data["parentid"]
                    if "parentname" in data:
                        m.parentname = data["parentname"]
                    if "category" in data:
                        m.category = data["category"]
                    if "datatype" in data:
                        m.datatype = data["datatype"]
                    if "paramType" in data or "param_type" in data:
                        m.param_type = data.get("paramType") or data.get("param_type")
                    if "description" in data:
                        m.description = data["description"]
                    await session.commit()
                    self._storage_mode = "db"
                    return True
            except Exception as e:
                logger.warning(f"数据库更新参数失败: {e}，回退到文件")
        self._storage_mode = "file"
        file_data = self._load_from_file()
        for p in file_data.get("protocols", []):
            for pm in p.get("paramModels", []):
                if pm.get("id") == param_id:
                    if "tagid" in data:
                        pm["tagid"] = data["tagid"]
                    if "name" in data:
                        pm["name"] = data["name"]
                    if "parentid" in data:
                        pm["parentid"] = data["parentid"]
                    if "parentname" in data:
                        pm["parentname"] = data["parentname"]
                    if "category" in data:
                        pm["category"] = data["category"]
                    if "datatype" in data:
                        pm["datatype"] = data["datatype"]
                    if "paramType" in data or "param_type" in data:
                        pm["paramType"] = data.get("paramType") or data.get("param_type")
                    if "description" in data:
                        pm["description"] = data["description"]
                    p["updated_at"] = datetime.now().isoformat()
                    self._save_to_file(file_data)
                    return True
        return False

    async def delete_param(self, param_id: int) -> bool:
        """删除参数"""
        if self._use_db():
            try:
                async with db_manager.session_factory() as session:
                    stmt = select(ParamModel).where(ParamModel.id == param_id)
                    result = await session.execute(stmt)
                    m = result.scalar_one_or_none()
                    if not m:
                        return False
                    await session.delete(m)
                    await session.commit()
                    self._storage_mode = "db"
                    return True
            except Exception as e:
                logger.warning(f"数据库删除参数失败: {e}，回退到文件")
        self._storage_mode = "file"
        file_data = self._load_from_file()
        for p in file_data.get("protocols", []):
            param_models = p.get("paramModels", [])
            for i, pm in enumerate(param_models):
                if pm.get("id") == param_id:
                    param_models.pop(i)
                    p["updated_at"] = datetime.now().isoformat()
                    self._save_to_file(file_data)
                    return True
        return False

    async def delete_protocol(self, protocol_id: int) -> bool:
        """删除协议（级联删除参数）"""
        if self._use_db():
            try:
                async with db_manager.session_factory() as session:
                    stmt = select(ParamProtocol).where(ParamProtocol.id == protocol_id)
                    result = await session.execute(stmt)
                    p = result.scalar_one_or_none()
                    if not p:
                        return False
                    await session.delete(p)
                    await session.commit()
                    self._storage_mode = "db"
                    return True
            except Exception as e:
                logger.warning(f"数据库删除协议失败: {e}，回退到文件")
        self._storage_mode = "file"
        file_data = self._load_from_file()
        protocols = file_data.get("protocols", [])
        for i, p in enumerate(protocols):
            if p.get("id") == protocol_id:
                protocols.pop(i)
                file_data["protocols"] = protocols
                self._save_to_file(file_data)
                return True
        return False

    async def import_from_json(self, content: str) -> int:
        """从 JSON/JSONC 导入创建新协议"""
        content = _strip_jsonc_comments(content)
        data = json.loads(content)
        solution = data.get("solution", "未知版本")
        param_models = data.get("paramModels", [])
        desc = data.get("description", "")
        return await self.create_protocol(name=solution, description=desc, param_models=param_models)

    async def export_json(self, protocol_id: int) -> str:
        """导出协议为 JSON"""
        data = await self.get_protocol(protocol_id)
        if not data:
            raise ValueError("协议不存在")
        out = {
            "description": "参数标准库",
            "solution": data["name"],
            "updatetime": data.get("updated_at", ""),
            "paramModels": [
                {
                    "name": pm["name"],
                    "tagid": pm["tagid"],
                    "parentid": pm.get("parentid") or "",
                    "parentname": pm.get("parentname") or "",
                    "category": pm.get("category", "property"),
                    "datatype": pm.get("datatype", "浮点"),
                    "paramType": pm.get("paramType", ""),
                    "solution": [data["name"]],
                    "description": pm.get("description") or "",
                }
                for pm in data.get("paramModels", [])
            ],
        }
        return json.dumps(out, ensure_ascii=False, indent=2)


param_protocol_service = ParamProtocolService()
