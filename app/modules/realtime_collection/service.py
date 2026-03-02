"""
实时数据采集服务 - MQTT订阅
支持持久化存储，服务重启后记录不丢失
"""

import asyncio
import json
import os
from typing import List, Dict, Any, Optional, Callable
from datetime import datetime
from collections import deque
import threading

from app.core.logging import get_logger
from app.common.utils import generate_id

logger = get_logger(__name__)

try:
    import paho.mqtt.client as mqtt
    PAHO_AVAILABLE = True
except ImportError:
    PAHO_AVAILABLE = False
    logger.warning("paho-mqtt未安装")


class RealtimeCollectionService:
    """实时数据采集服务（支持持久化）"""
    
    DEFAULT_BROKER = "47.115.76.139"
    DEFAULT_PORT = 6015
    DEFAULT_TOPIC = "report/nsdata"
    MAX_RECORDS = 10000  # 最大存储记录数（增加到1万条）
    
    # 持久化文件路径
    DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "..", "data")
    RECORDS_FILE = "mqtt_records.json"
    STATS_FILE = "mqtt_stats.json"
    CONFIG_FILE = "mqtt_config.json"  # 连接配置文件
    
    def __init__(self):
        self._client: Optional[mqtt.Client] = None
        self._connected = False
        self._running = False
        self._records: deque = deque(maxlen=self.MAX_RECORDS)
        self._lock = threading.Lock()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._callbacks: List[Callable] = []
        self._save_counter = 0  # 保存计数器
        self._save_interval = 5  # 每5条记录保存一次（更频繁以防数据丢失）
        
        self._config = {
            "broker_host": self.DEFAULT_BROKER,
            "broker_port": self.DEFAULT_PORT,
            "topic": self.DEFAULT_TOPIC,
            "client_id": f"gimo_realtime_{generate_id('mqtt')[:8]}",
            "auto_connect": False,  # 是否自动连接
        }
        
        self._auto_connect_pending = False  # 标记是否需要自动连接
        
        self._stats = {
            "messages_received": 0,
            "bytes_received": 0,
            "connect_time": None,
            "last_message_time": None,
            "errors": 0,
            "total_records_ever": 0,  # 历史总记录数
        }
        
        # 初始化时加载持久化数据
        self._ensure_data_dir()
        self._load_persisted_data()
    
    def _ensure_data_dir(self):
        """确保数据目录存在"""
        if not os.path.exists(self.DATA_DIR):
            os.makedirs(self.DATA_DIR)
            logger.info(f"创建数据目录: {self.DATA_DIR}")
    
    def _get_records_path(self) -> str:
        """获取记录文件路径"""
        return os.path.join(self.DATA_DIR, self.RECORDS_FILE)
    
    def _get_stats_path(self) -> str:
        """获取统计文件路径"""
        return os.path.join(self.DATA_DIR, self.STATS_FILE)
    
    def _get_config_path(self) -> str:
        """获取配置文件路径"""
        return os.path.join(self.DATA_DIR, self.CONFIG_FILE)
    
    def _load_persisted_data(self):
        """加载持久化数据"""
        # 加载记录
        records_path = self._get_records_path()
        if os.path.exists(records_path):
            try:
                with open(records_path, 'r', encoding='utf-8') as f:
                    records = json.load(f)
                with self._lock:
                    for record in records:
                        self._records.append(record)
                logger.info(f"从文件加载了 {len(records)} 条历史记录")
            except Exception as e:
                logger.error(f"加载历史记录失败: {e}")
        
        # 加载统计信息
        stats_path = self._get_stats_path()
        if os.path.exists(stats_path):
            try:
                with open(stats_path, 'r', encoding='utf-8') as f:
                    saved_stats = json.load(f)
                self._stats["total_records_ever"] = saved_stats.get("total_records_ever", 0)
                self._stats["messages_received"] = len(self._records)
                logger.info(f"加载统计信息: 历史总记录 {self._stats['total_records_ever']}")
            except Exception as e:
                logger.error(f"加载统计信息失败: {e}")
        
        # 加载连接配置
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
                    logger.info(f"配置已加载，设置为自动连接: {self._config['broker_host']}:{self._config['broker_port']}")
            except Exception as e:
                logger.error(f"加载连接配置失败: {e}")
    
    def _save_records(self):
        """保存记录到文件"""
        try:
            with self._lock:
                records = list(self._records)
            
            records_path = self._get_records_path()
            with open(records_path, 'w', encoding='utf-8') as f:
                json.dump(records, f, ensure_ascii=False, indent=None)
            
            # 同时保存统计信息
            stats_path = self._get_stats_path()
            with open(stats_path, 'w', encoding='utf-8') as f:
                json.dump({
                    "total_records_ever": self._stats["total_records_ever"],
                    "last_save_time": datetime.now().isoformat(),
                }, f, ensure_ascii=False)
                
        except Exception as e:
            logger.error(f"保存记录失败: {e}")
    
    def _save_config(self):
        """保存连接配置"""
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
            logger.info(f"连接配置已保存 (auto_connect={self._config['auto_connect']})")
        except Exception as e:
            logger.error(f"保存连接配置失败: {e}")
    
    def set_auto_connect(self, enabled: bool):
        """设置自动连接"""
        self._config["auto_connect"] = enabled
        self._save_config()
        return enabled
    
    def get_auto_connect(self) -> bool:
        """获取自动连接设置"""
        return self._config.get("auto_connect", False)
    
    async def try_auto_connect(self):
        """尝试自动连接（在服务启动时调用）"""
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
    
    @property
    def statistics(self) -> Dict[str, Any]:
        return {
            **self._stats,
            "record_count": len(self._records),
            "is_connected": self._connected,
            "config": self._config,
            "auto_connect": self._config.get("auto_connect", False),
        }
    
    def add_callback(self, callback: Callable[[Dict], None]):
        """添加数据回调"""
        self._callbacks.append(callback)
    
    async def connect(
        self,
        broker_host: str = None,
        broker_port: int = None,
        topic: str = None,
    ) -> bool:
        """连接MQTT Broker并订阅主题"""
        if not PAHO_AVAILABLE:
            logger.error("paho-mqtt未安装，无法使用MQTT功能")
            return False
        
        if self._connected:
            logger.info("已经连接，先断开现有连接")
            await self.disconnect()
        
        self._config["broker_host"] = broker_host or self.DEFAULT_BROKER
        self._config["broker_port"] = broker_port or self.DEFAULT_PORT
        self._config["topic"] = topic or self.DEFAULT_TOPIC
        
        try:
            self._loop = asyncio.get_event_loop()
            
            self._client = mqtt.Client(
                client_id=self._config["client_id"],
                clean_session=True,
            )
            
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
            
            # 等待连接
            for _ in range(100):  # 10秒超时
                if self._connected:
                    break
                await asyncio.sleep(0.1)
            
            if self._connected:
                self._stats["connect_time"] = datetime.now().isoformat()
                # 保存连接配置（不改变auto_connect设置）
                self._save_config()
                logger.info(f"MQTT连接成功，已订阅主题: {self._config['topic']}")
                return True
            else:
                logger.error("MQTT连接超时")
                return False
                
        except Exception as e:
            logger.error(f"MQTT连接失败: {e}")
            self._stats["errors"] += 1
            return False
    
    async def disconnect(self):
        """断开连接（自动保存记录）"""
        self._running = False
        
        # 断开前保存记录
        if len(self._records) > 0:
            self._save_records()
            logger.info(f"断开前已保存 {len(self._records)} 条记录")
        
        if self._client:
            self._client.loop_stop()
            self._client.disconnect()
            self._client = None
        self._connected = False
        logger.info("MQTT已断开连接")
    
    def _on_connect(self, client, userdata, flags, rc):
        """连接回调"""
        if rc == 0:
            self._connected = True
            client.subscribe(self._config["topic"], qos=1)
            logger.info(f"MQTT连接成功，订阅: {self._config['topic']}")
        else:
            self._connected = False
            error_msgs = {
                1: "协议版本错误",
                2: "客户端ID无效",
                3: "服务器不可用",
                4: "用户名或密码错误",
                5: "未授权",
            }
            logger.error(f"MQTT连接失败: {error_msgs.get(rc, f'未知错误({rc})')}")
    
    def _on_disconnect(self, client, userdata, rc):
        """断开连接回调"""
        self._connected = False
        if rc != 0:
            logger.warning(f"MQTT意外断开: {rc}")
            # 自动重连
            if self._running:
                logger.info("尝试自动重连...")
    
    def _on_message(self, client, userdata, msg):
        """消息接收回调"""
        try:
            payload = msg.payload.decode('utf-8')
            
            try:
                data = json.loads(payload)
            except json.JSONDecodeError:
                data = {"raw": payload}
            
            # 转换为表格格式(与data_converter一致)
            record = self._convert_to_table_row(data, msg.topic)
            
            with self._lock:
                self._records.append(record)
            
            self._stats["messages_received"] += 1
            self._stats["bytes_received"] += len(msg.payload)
            self._stats["last_message_time"] = datetime.now().isoformat()
            self._stats["total_records_ever"] += 1
            
            # 定期保存到文件（每N条记录保存一次）
            self._save_counter += 1
            if self._save_counter >= self._save_interval:
                self._save_counter = 0
                self._save_records()
            
            # 触发回调
            for callback in self._callbacks:
                try:
                    callback(record)
                except Exception as e:
                    logger.error(f"回调执行失败: {e}")
                    
        except Exception as e:
            logger.error(f"消息处理失败: {e}")
            self._stats["errors"] += 1
    
    def _convert_to_table_row(self, data: Dict[str, Any], topic: str) -> Dict[str, Any]:
        """转换为表格行格式(与data_converter一致)"""
        row = {
            "_row_index": self._stats["messages_received"] + 1,
            "_receive_time": datetime.now().isoformat(),
            "_topic": topic,
        }
        
        # 提取基础字段
        if "site_id" in data:
            row["site_id"] = data["site_id"]
        
        if "timestamp" in data:
            row["timestamp"] = data["timestamp"]
        
        if "data_version" in data:
            row["data_version"] = data["data_version"]
        
        # 提取param字段中的参数
        if "param" in data and isinstance(data["param"], dict):
            params = data["param"]
            for key, value in params.items():
                row[key] = self._format_value(value)
        else:
            # 直接使用数据字段
            for key, value in data.items():
                if key not in ["site_id", "timestamp", "data_version"]:
                    row[key] = self._format_value(value)
        
        return row
    
    def _format_value(self, value: Any) -> Any:
        """格式化值"""
        if isinstance(value, float):
            return round(value, 6)
        elif isinstance(value, bool):
            return value
        elif isinstance(value, (list, dict)):
            return json.dumps(value, ensure_ascii=False)
        return value
    
    def get_records(
        self,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """获取采集记录"""
        with self._lock:
            records = list(self._records)
        
        # 倒序(最新在前)
        records = records[::-1]
        
        # 分页
        return records[offset:offset + limit]
    
    def get_all_records(self) -> List[Dict[str, Any]]:
        """获取所有记录"""
        with self._lock:
            return list(self._records)
    
    def get_columns(self) -> List[str]:
        """获取所有列名"""
        columns = set()
        with self._lock:
            for record in self._records:
                columns.update(record.keys())
        
        # 排序
        priority = ["_row_index", "_receive_time", "_topic", "site_id", "timestamp", "data_version"]
        priority_cols = [c for c in priority if c in columns]
        other_cols = sorted([c for c in columns if c not in priority])
        
        return priority_cols + other_cols
    
    def clear_records(self):
        """清空记录（包括持久化文件）"""
        with self._lock:
            self._records.clear()
        
        self._stats["messages_received"] = 0
        self._stats["bytes_received"] = 0
        self._stats["total_records_ever"] = 0
        self._save_counter = 0
        
        # 删除持久化文件
        try:
            records_path = self._get_records_path()
            if os.path.exists(records_path):
                os.remove(records_path)
                logger.info(f"已删除记录文件: {records_path}")
            
            stats_path = self._get_stats_path()
            if os.path.exists(stats_path):
                os.remove(stats_path)
                logger.info(f"已删除统计文件: {stats_path}")
        except Exception as e:
            logger.error(f"删除持久化文件失败: {e}")
        
        logger.info("已清空采集记录（含持久化数据）")
    
    def save_now(self):
        """立即保存当前记录"""
        self._save_records()
        logger.info(f"已保存 {len(self._records)} 条记录")
    
    def get_record_count(self) -> int:
        """获取记录数量"""
        return len(self._records)


# 单例
realtime_collection_service = RealtimeCollectionService()
