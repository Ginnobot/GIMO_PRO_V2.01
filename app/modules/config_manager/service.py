"""
拓扑配置管理服务 - 增删改查、启用停用、批量上传
存储：数据库优先，文件备用
"""

import re
import json
from typing import Dict, Any, List, Optional
from pathlib import Path
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.logging import get_logger
from app.core.database import db_manager

logger = get_logger(__name__)

CONFIG_KEYS = ["systems", "line", "devices", "param", "scenarios"]
SITE_FIELDS = ["site_id", "name", "version", "updatetime"]
CONFIG_KEY_MAIN = "main"


def _strip_jsonc(content: str) -> str:
    """移除 JSONC 注释"""
    content = re.sub(r"//.*?$", "", content, flags=re.MULTILINE)
    content = re.sub(r"/\*.*?\*/", "", content, flags=re.DOTALL)
    return content


class ConfigManagerService:
    """拓扑配置管理服务 - 数据库优先，文件备用"""

    def __init__(self):
        self._config: Dict[str, Any] = {}
        self._storage_mode: str = "file"  # "db" | "file"
        self._config_dir = Path(__file__).parent.parent.parent.parent / "data"
        self._config_dir.mkdir(parents=True, exist_ok=True)
        self._config_file = self._config_dir / "topology_config.json"
        self._load_from_file()

    def _load_from_file(self):
        """从文件加载配置（备用）：优先 data/topology_config.json，不存在则从 docs/design/tolopy.jsonc 初始化"""
        if self._config_file.exists():
            try:
                with open(self._config_file, "r", encoding="utf-8") as f:
                    self._config = json.load(f)
                logger.info("拓扑配置已从文件加载")
                return
            except Exception as e:
                logger.error(f"从文件加载配置失败: {e}")

        # 尝试从 tolopy.jsonc 加载初始配置
        for base in [Path(__file__).parent.parent.parent.parent, Path.cwd()]:
            p = base / "docs" / "design" / "tolopy.jsonc"
            if p.exists():
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        content = _strip_jsonc(f.read())
                    self._config = json.loads(content)
                    for key in CONFIG_KEYS:
                        for obj in self._config.get(key, []):
                            if "enabled" not in obj:
                                obj["enabled"] = True
                    self._save_to_file()
                    logger.info("从 tolopy.jsonc 初始化配置")
                    return
                except Exception as e:
                    logger.warning(f"从 tolopy.jsonc 加载失败: {e}")
                break

        self._config = {
            "site_id": "", "name": "", "version": "", "updatetime": "", "current_scenario": 0,
            "systems": [], "line": [], "devices": [], "param": [], "scenarios": [],
        }

    async def load_from_db(self) -> bool:
        """从数据库加载配置（启动时调用，优先于文件）"""
        if not db_manager._engine:
            return False
        try:
            from app.modules.config_manager.models import TopologyConfig
            async with db_manager.session_factory() as session:
                stmt = select(TopologyConfig).where(TopologyConfig.config_key == CONFIG_KEY_MAIN)
                result = await session.execute(stmt)
                row = result.scalar_one_or_none()
                if row and row.data:
                    self._config = dict(row.data)
                    self._storage_mode = "db"
                    logger.info("拓扑配置已从数据库加载")
                    return True
        except Exception as e:
            logger.warning(f"从数据库加载拓扑配置失败: {e}，将使用文件")
        return False

    def _save_to_file(self) -> bool:
        """保存到文件（备用）"""
        try:
            self._config["updatetime"] = datetime.now().isoformat()
            with open(self._config_file, "w", encoding="utf-8") as f:
                json.dump(self._config, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            logger.error(f"保存配置到文件失败: {e}")
            return False

    async def _persist(self) -> bool:
        """持久化：优先数据库，失败则写文件"""
        self._config["updatetime"] = datetime.now().isoformat()
        if db_manager._engine:
            try:
                from app.modules.config_manager.models import TopologyConfig
                async with db_manager.session_factory() as session:
                    stmt = insert(TopologyConfig).values(
                        config_key=CONFIG_KEY_MAIN,
                        data=self._config,
                        updated_at=datetime.now(),
                    ).on_conflict_do_update(
                        index_elements=["config_key"],
                        set_={"data": self._config, "updated_at": datetime.now()},
                    )
                    await session.execute(stmt)
                    await session.commit()
                    self._storage_mode = "db"
                    return True
            except Exception as e:
                logger.warning(f"保存拓扑配置到数据库失败: {e}，回退到文件")
        self._storage_mode = "file"
        return self._save_to_file()

    def get_storage_mode(self) -> str:
        """当前存储模式：db | file"""
        return self._storage_mode

    def _ensure_enabled(self, obj: Dict) -> Dict:
        """确保对象有 enabled 字段"""
        o = dict(obj)
        if "enabled" not in o:
            o["enabled"] = True
        return o

    def get_config(self) -> Dict[str, Any]:
        """获取完整配置"""
        return dict(self._config)

    def get_list(self, category: str) -> List[Dict[str, Any]]:
        """获取某类对象的列表（含索引和启用状态）"""
        if category == "site":
            data = {k: self._config.get(k, "") for k in SITE_FIELDS}
            return [{"index": 0, "enabled": True, "data": data}]
        if category not in CONFIG_KEYS:
            return []
        items = self._config.get(category, [])
        result = []
        for i, item in enumerate(items):
            d = self._ensure_enabled(item)
            result.append({
                "index": i,
                "enabled": d.get("enabled", True),
                "data": {k: v for k, v in d.items() if k != "enabled"},
            })
        return result

    def get_item(self, category: str, index: int) -> Optional[Dict[str, Any]]:
        """获取单个对象"""
        if category == "site" and index == 0:
            data = {k: self._config.get(k, "") for k in SITE_FIELDS}
            return {"index": 0, "enabled": True, "data": data}
        items = self._config.get(category, [])
        if 0 <= index < len(items):
            d = self._ensure_enabled(items[index])
            return {"index": index, "enabled": d.get("enabled", True), "data": {k: v for k, v in d.items() if k != "enabled"}}
        return None

    async def add_item(self, category: str, data: Dict[str, Any], enabled: bool = True) -> int:
        """添加对象"""
        if category not in CONFIG_KEYS:
            raise ValueError("无效分类")
        d = dict(data)
        d["enabled"] = enabled
        self._config.setdefault(category, []).append(d)
        await self._persist()
        return len(self._config[category]) - 1

    async def update_item(self, category: str, index: int, data: Dict[str, Any], enabled: Optional[bool] = None) -> bool:
        """更新对象"""
        if category == "site" and index == 0:
            for k in SITE_FIELDS:
                if k in data:
                    self._config[k] = data[k]
            await self._persist()
            return True
        items = self._config.get(category, [])
        if 0 <= index < len(items):
            d = dict(data)
            if enabled is not None:
                d["enabled"] = enabled
            else:
                d["enabled"] = items[index].get("enabled", True)
            items[index] = d
            await self._persist()
            return True
        return False

    async def delete_item(self, category: str, index: int) -> bool:
        """删除对象"""
        items = self._config.get(category, [])
        if 0 <= index < len(items):
            items.pop(index)
            await self._persist()
            return True
        return False

    async def set_enabled(self, category: str, index: int, enabled: bool) -> bool:
        """设置启用/停用"""
        items = self._config.get(category, [])
        if 0 <= index < len(items):
            self._ensure_enabled(items[index])
            items[index]["enabled"] = enabled
            await self._persist()
            return True
        return False

    async def batch_upload(self, content: str) -> Dict[str, Any]:
        """
        批量上传 JSON 配置
        合并或覆盖：新对象默认启用，已有对象保留 enabled 状态
        """
        try:
            text = _strip_jsonc(content)
            uploaded = json.loads(text)
        except json.JSONDecodeError as e:
            return {"success": False, "error": str(e)}

        merged = 0
        added = 0
        for key in CONFIG_KEYS:
            if key not in uploaded:
                continue
            new_items = uploaded[key]
            if not isinstance(new_items, list):
                continue
            existing = self._config.setdefault(key, [])
            id_key = "id"
            existing_ids = {}
            for i, e in enumerate(existing):
                o = self._ensure_enabled(e)
                vid = o.get(id_key)
                if vid is not None:
                    existing_ids[vid] = i
            for obj in new_items:
                o = dict(obj)
                oid = o.get(id_key)
                if oid in existing_ids:
                    idx = existing_ids[oid]
                    old = existing[idx]
                    o["enabled"] = old.get("enabled", True)
                    existing[idx] = o
                    merged += 1
                else:
                    if "enabled" not in o:
                        o["enabled"] = True
                    existing.append(o)
                    added += 1

        self._config["site_id"] = uploaded.get("site_id", self._config.get("site_id", ""))
        self._config["name"] = uploaded.get("name", self._config.get("name", ""))
        self._config["version"] = uploaded.get("version", self._config.get("version", ""))
        if "current_scenario" in uploaded:
            self._config["current_scenario"] = uploaded["current_scenario"]
        await self._persist()
        return {"success": True, "merged": merged, "added": added}

    def export_json(self) -> str:
        """导出为 JSON 字符串"""
        return json.dumps(self._config, ensure_ascii=False, indent=2)


config_manager_service = ConfigManagerService()
