"""
实时数据采集服务 - MQTT订阅
记录持久化：优先数据库（PostgreSQL），连接失败时回退到文件存储
"""

import asyncio
import json
import os
from typing import List, Dict, Any, Optional, Callable
from datetime import datetime
from collections import deque
import threading

from sqlalchemy import select, func, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.common.utils import generate_id

logger = get_logger(__name__)

try:
    import paho.mqtt.client as mqtt
    PAHO_AVAILABLE = True
except ImportError:
    PAHO_AVAILABLE = False
    logger.warning("paho-mqtt未安装")


def _db_available() -> bool:
    """数据库引擎是否存在"""
    try:
        from app.core.database import db_manager
        return db_manager._engine is not None
    except Exception:
        return False


async def _check_db_connected() -> bool:
    """实际检测数据库连接是否可用"""
    if not _db_available():
        return False
    try:
        from app.modules.realtime_collection.models import RealtimeCollectionRecord
        from app.core.database import db_manager
        async with db_manager.session_factory() as session:
            await session.execute(select(func.count()).select_from(RealtimeCollectionRecord))
        return True
    except Exception:
        return False


def _try_recover_records_file(path: str, records: deque, lock: threading.Lock):
    """损坏时尝试从文件中恢复可读内容"""
    try:
        with open(path, 'r', encoding='utf-8') as f:
            raw = f.read().strip()
        recovered = []
        decoder = json.JSONDecoder()
        idx = 0
        while idx < len(raw):
            # 跳过空白和逗号
            while idx < len(raw) and raw[idx] in ' \t\n\r,':
                idx += 1
            if idx >= len(raw):
                break
            try:
                obj, end = decoder.raw_decode(raw, idx)
                if isinstance(obj, dict):
                    recovered.append(obj)
                elif isinstance(obj, list):
                    recovered.extend(obj)
                idx += end
            except json.JSONDecodeError:
                break
        with lock:
            for r in recovered:
                records.append(r)
        if recovered:
            logger.info(f"恢复 {len(recovered)} 条记录")
    except Exception as e:
        logger.warning(f"恢复记录失败: {e}")


async def _get_session() -> AsyncSession:
    """获取数据库会话"""
    from app.core.database import db_manager
    return db_manager.session_factory()


class RealtimeCollectionService:
    """实时数据采集服务（数据库持久化）"""

    DEFAULT_BROKER = "47.115.76.139"
    DEFAULT_PORT = 6015
    DEFAULT_TOPIC = "report/nsdata"
    MAX_RECORDS = 10000  # 内存模式下最大记录数

    DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "..", "data")
    CONFIG_FILE = "mqtt_config.json"
    RECORDS_FILE = "mqtt_records.json"
    _save_interval = 5

    def __init__(self):
        self._client: Optional[mqtt.Client] = None
        self._connected = False
        self._running = False
        self._records: deque = deque(maxlen=self.MAX_RECORDS)
        self._lock = threading.Lock()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._callbacks: List[Callable] = []
        self._save_counter = 0

        self._config = {
            "broker_host": self.DEFAULT_BROKER,
            "broker_port": self.DEFAULT_PORT,
            "topic": self.DEFAULT_TOPIC,
            "client_id": f"gimo_realtime_{generate_id('mqtt')[:8]}",
            "auto_connect": False,
        }
        self._auto_connect_pending = False

        self._stats = {
            "messages_received": 0,
            "bytes_received": 0,
            "connect_time": None,
            "last_message_time": None,
            "errors": 0,
        }

        self._ensure_data_dir()
        self._load_config()
        self._load_records_from_file()

    def _ensure_data_dir(self):
        if not os.path.exists(self.DATA_DIR):
            os.makedirs(self.DATA_DIR)

    def _get_config_path(self) -> str:
        return os.path.join(self.DATA_DIR, self.CONFIG_FILE)

    def _load_config(self):
        config_path = self._get_config_path()
        if os.path.exists(config_path):
            try:
                with open(config_path, 'r', encoding='utf-8') as f:
                    saved_config = json.load(f)
                self._config["broker_host"] = saved_config.get("broker_host", self.DEFAULT_BROKER)
                self._config["broker_port"] = saved_config.get("broker_port", self.DEFAULT_PORT)
                self._config["topic"] = saved_config.get("topic", self.DEFAULT_TOPIC)
                self._config["auto_connect"] = saved_config.get("auto_connect", False)
                if self._config["auto_connect"]:
                    self._auto_connect_pending = True
                    logger.info(f"配置已加载，自动连接: {self._config['broker_host']}:{self._config['broker_port']}")
            except Exception as e:
                logger.error(f"加载连接配置失败: {e}")

    def _save_config(self):
        try:
            config_path = self._get_config_path()
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump({
                    "broker_host": self._config["broker_host"],
                    "broker_port": self._config["broker_port"],
                    "topic": self._config["topic"],
                    "auto_connect": self._config["auto_connect"],
                    "last_save_time": datetime.now().isoformat(),
                }, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"保存连接配置失败: {e}")

    def _get_records_path(self) -> str:
        return os.path.join(self.DATA_DIR, self.RECORDS_FILE)

    def _load_records_from_file(self):
        """从文件加载历史记录（数据库不可用时的持久化数据）"""
        path = self._get_records_path()
        if not os.path.exists(path):
            return
        try:
            with open(path, 'r', encoding='utf-8') as f:
                raw = f.read()
            if not raw.strip():
                return
            data = json.loads(raw)
            records = data if isinstance(data, list) else []
            with self._lock:
                for r in records:
                    self._records.append(r)
            logger.info(f"从文件加载了 {len(records)} 条采集记录")
        except json.JSONDecodeError as e:
            logger.warning(f"解析 mqtt_records.json 失败，尝试恢复: {e}")
            _try_recover_records_file(path, self._records, self._lock)
        except Exception as e:
            logger.error(f"加载采集记录文件失败: {e}")

    def _save_records_to_file(self):
        """将内存记录持久化到文件（数据库不可用时）"""
        try:
            with self._lock:
                records = list(self._records)
            path = self._get_records_path()
            tmp = path + ".tmp"
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(records, f, ensure_ascii=False, default=str)
            if os.path.exists(path):
                os.remove(path)
            os.rename(tmp, path)
        except Exception as e:
            logger.error(f"保存采集记录到文件失败: {e}")

    def set_auto_connect(self, enabled: bool):
        self._config["auto_connect"] = enabled
        self._save_config()
        return enabled

    def get_auto_connect(self) -> bool:
        return self._config.get("auto_connect", False)

    async def try_auto_connect(self):
        if self._auto_connect_pending and not self._connected:
            logger.info("执行自动连接...")
            self._auto_connect_pending = False
            success = await self.connect(
                self._config["broker_host"],
                self._config["broker_port"],
                self._config["topic"],
            )
            if success:
                logger.info("自动连接成功")
            else:
                logger.warning("自动连接失败")
            return success
        return False

    @property
    def is_connected(self) -> bool:
        return self._connected

    async def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息，包含数据库连接状态"""
        db_connected = await _check_db_connected()
        storage_mode = "database" if db_connected else "file"
        try:
            record_count = await self.get_record_count()
        except Exception as e:
            logger.warning(f"获取记录数失败: {e}")
            record_count = len(self._records)
        total_records_ever = record_count
        return {
            **self._stats,
            "record_count": record_count,
            "total_records_ever": total_records_ever,
            "is_connected": self._connected,
            "db_connected": db_connected,
            "storage_mode": storage_mode,
            "config": self._config,
            "auto_connect": self._config.get("auto_connect", False),
        }

    def add_callback(self, callback: Callable[[Dict], None]):
        self._callbacks.append(callback)

    async def connect(
        self,
        broker_host: str = None,
        broker_port: int = None,
        topic: str = None,
    ) -> bool:
        if not PAHO_AVAILABLE:
            logger.error("paho-mqtt未安装，无法使用MQTT功能")
            return False
        if self._connected:
            await self.disconnect()

        self._config["broker_host"] = broker_host or self.DEFAULT_BROKER
        self._config["broker_port"] = broker_port or self.DEFAULT_PORT
        self._config["topic"] = topic or self.DEFAULT_TOPIC

        try:
            self._loop = asyncio.get_event_loop()
            self._client = mqtt.Client(client_id=self._config["client_id"], clean_session=True)
            self._client.on_connect = self._on_connect
            self._client.on_disconnect = self._on_disconnect
            self._client.on_message = self._on_message

            logger.info(f"正在连接MQTT: {self._config['broker_host']}:{self._config['broker_port']}")
            self._client.connect_async(
                self._config["broker_host"],
                self._config["broker_port"],
                keepalive=60,
            )
            self._client.loop_start()
            self._running = True

            for _ in range(100):
                if self._connected:
                    break
                await asyncio.sleep(0.1)

            if self._connected:
                self._stats["connect_time"] = datetime.now().isoformat()
                self._save_config()
                logger.info(f"MQTT连接成功，已订阅: {self._config['topic']}")
                return True
            logger.error("MQTT连接超时")
            return False
        except Exception as e:
            logger.error(f"MQTT连接失败: {e}")
            self._stats["errors"] += 1
            return False

    async def disconnect(self):
        self._running = False
        if _db_available():
            pass
        elif len(self._records) > 0:
            logger.info(f"断开前内存中有 {len(self._records)} 条记录（数据库不可用，未持久化）")
        if self._client:
            self._client.loop_stop()
            self._client.disconnect()
            self._client = None
        self._connected = False
        logger.info("MQTT已断开连接")

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            self._connected = True
            client.subscribe(self._config["topic"], qos=1)
        else:
            self._connected = False
            logger.error(f"MQTT连接失败 rc={rc}")

    def _on_disconnect(self, client, userdata, rc):
        self._connected = False
        if rc != 0:
            logger.warning(f"MQTT意外断开: rc={rc}")

    def _on_message(self, client, userdata, msg):
        try:
            payload = msg.payload.decode('utf-8')
            try:
                data = json.loads(payload)
            except json.JSONDecodeError:
                data = {"raw": payload}

            record = self._convert_to_table_row(data, msg.topic)

            self._stats["messages_received"] += 1
            self._stats["bytes_received"] += len(msg.payload)
            self._stats["last_message_time"] = datetime.now().isoformat()

            if _db_available() and self._loop:
                asyncio.run_coroutine_threadsafe(
                    self._insert_record_async(record),
                    self._loop,
                )
            else:
                with self._lock:
                    self._records.append(record)
                    self._save_counter += 1
                    if self._save_counter >= self._save_interval:
                        self._save_counter = 0
                        self._save_records_to_file()

            for callback in self._callbacks:
                try:
                    callback(record)
                except Exception as e:
                    logger.error(f"回调执行失败: {e}")
        except Exception as e:
            logger.error(f"消息处理失败: {e}")
            self._stats["errors"] += 1

    async def _insert_record_async(self, record: Dict[str, Any]):
        """异步插入记录到数据库"""
        try:
            from app.modules.realtime_collection.models import RealtimeCollectionRecord
            from app.core.database import db_manager

            receive_time_str = record.get("_receive_time") or datetime.now().isoformat()
            try:
                receive_time = datetime.fromisoformat(
                    receive_time_str.replace("Z", "+00:00")
                )
            except Exception:
                receive_time = datetime.now()

            async with db_manager.session_factory() as session:
                row = RealtimeCollectionRecord(
                    receive_time=receive_time,
                    topic=record.get("_topic", ""),
                    data=record,
                )
                session.add(row)
                await session.commit()
        except Exception as e:
            logger.warning(f"插入数据库失败，回退文件存储: {e}")
            with self._lock:
                self._records.append(record)
                self._save_counter += 1
                if self._save_counter >= self._save_interval:
                    self._save_counter = 0
                    self._save_records_to_file()

    def _convert_to_table_row(self, data: Dict[str, Any], topic: str) -> Dict[str, Any]:
        row = {
            "_receive_time": datetime.now().isoformat(),
            "_topic": topic,
        }
        if "site_id" in data:
            row["site_id"] = data["site_id"]
        if "timestamp" in data:
            row["timestamp"] = data["timestamp"]
        if "data_version" in data:
            row["data_version"] = data["data_version"]
        if "param" in data and isinstance(data["param"], dict):
            for key, value in data["param"].items():
                row[key] = self._format_value(value)
        else:
            for key, value in data.items():
                if key not in ["site_id", "timestamp", "data_version"]:
                    row[key] = self._format_value(value)
        return row

    def _format_value(self, value: Any) -> Any:
        if isinstance(value, float):
            return round(value, 6)
        elif isinstance(value, bool):
            return value
        elif isinstance(value, (list, dict)):
            return json.dumps(value, ensure_ascii=False)
        return value

    async def get_records(self, limit: int = 100, offset: int = 0) -> List[Dict[str, Any]]:
        if _db_available():
            try:
                from app.modules.realtime_collection.models import RealtimeCollectionRecord
                from app.core.database import db_manager

                async with db_manager.session_factory() as session:
                    stmt = (
                        select(RealtimeCollectionRecord)
                        .order_by(RealtimeCollectionRecord.id.desc())
                        .offset(offset)
                        .limit(limit)
                    )
                result = await session.execute(stmt)
                rows = result.scalars().all()
                records = []
                for i, row in enumerate(rows):
                    r = dict(row.data) if row.data else {}
                    r["_row_index"] = row.id
                    records.append(r)
                return records
            except Exception as e:
                logger.debug(f"数据库查询失败，回退内存: {e}")

        with self._lock:
            all_rec = list(self._records)[::-1]
            records = all_rec[offset:offset + limit]
        result = []
        total = len(all_rec)
        for i, r in enumerate(records):
            row = dict(r)
            row["_row_index"] = total - offset - i
            result.append(row)
        return result

    async def get_all_records(self) -> List[Dict[str, Any]]:
        return await self.get_records(limit=100000, offset=0)

    async def get_columns(self) -> List[str]:
        records = await self.get_records(limit=500, offset=0)
        columns = set()
        for r in records:
            columns.update(r.keys())
        priority = ["_row_index", "_receive_time", "_topic", "site_id", "timestamp", "data_version"]
        priority_cols = [c for c in priority if c in columns]
        other_cols = sorted([c for c in columns if c not in priority])
        return priority_cols + other_cols

    async def clear_records(self):
        db_ok = False
        if _db_available():
            try:
                from app.modules.realtime_collection.models import RealtimeCollectionRecord
                from app.core.database import db_manager

                async with db_manager.session_factory() as session:
                    await session.execute(delete(RealtimeCollectionRecord))
                    await session.commit()
                logger.info("已清空数据库中的采集记录")
                db_ok = True
            except Exception as e:
                logger.warning(f"清空数据库失败: {e}")
        if not db_ok:
            with self._lock:
                self._records.clear()
            self._save_records_to_file()
            logger.info("已清空文件中的采集记录")
        self._stats["messages_received"] = 0
        self._stats["bytes_received"] = 0

    def save_now(self):
        """数据库模式下为 no-op；文件模式下将内存记录写入文件"""
        if not _db_available() and len(self._records) > 0:
            self._save_records_to_file()
            logger.info("已保存采集记录到文件")

    async def get_record_count(self) -> int:
        if _db_available():
            try:
                from app.modules.realtime_collection.models import RealtimeCollectionRecord
                from app.core.database import db_manager

                async with db_manager.session_factory() as session:
                    result = await session.execute(select(func.count()).select_from(RealtimeCollectionRecord))
                    return result.scalar() or 0
            except Exception as e:
                logger.debug(f"数据库查询失败，回退内存: {e}")
        return len(self._records)

    @property
    def statistics(self) -> Dict[str, Any]:
        """同步统计（兼容旧调用，部分字段需异步获取时用缓存）"""
        return {
            **self._stats,
            "record_count": len(self._records) if not _db_available() else -1,
            "total_records_ever": len(self._records) if not _db_available() else -1,
            "is_connected": self._connected,
            "config": self._config,
            "auto_connect": self._config.get("auto_connect", False),
        }


realtime_collection_service = RealtimeCollectionService()
