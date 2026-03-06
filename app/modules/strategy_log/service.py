"""
控制策略日志服务 - 订阅 MQTT test/innobot/results，解析 parameter_only 并记录
"""

import asyncio
import hashlib
import json
import os
from typing import List, Dict, Any, Optional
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


class StrategyLogService:
    """控制策略日志服务 - 订阅控制策略 JSON，提取 parameter_only 列表"""

    DEFAULT_BROKER = "47.115.76.139"
    DEFAULT_PORT = 6015
    DEFAULT_TOPIC = "test/innobot/results"
    MAX_RECORDS = 5000

    DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "..", "data")
    RECORDS_FILE = "strategy_log_records.json"
    STATS_FILE = "strategy_log_stats.json"
    CONFIG_FILE = "strategy_log_config.json"

    def __init__(self):
        self._client: Optional[mqtt.Client] = None
        self._connected = False
        self._running = False
        self._records: deque = deque(maxlen=self.MAX_RECORDS)
        self._lock = threading.Lock()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._save_counter = 0
        self._save_interval = 5

        self._config = {
            "broker_host": self.DEFAULT_BROKER,
            "broker_port": self.DEFAULT_PORT,
            "topic": self.DEFAULT_TOPIC,
            "client_id": f"gimo_strategy_{generate_id('mqtt')[:8]}",
            "auto_connect": False,
        }

        self._stats = {
            "messages_received": 0,
            "bytes_received": 0,
            "connect_time": None,
            "last_message_time": None,
            "errors": 0,
            "total_records_ever": 0,
            "duplicates_skipped": 0,
        }
        self._seen_fingerprints: set = set()
        self._last_connect_error: str = ""  # 最后连接失败原因

        self._ensure_data_dir()
        self._load_persisted_data()

    def _ensure_data_dir(self):
        if not os.path.exists(self.DATA_DIR):
            os.makedirs(self.DATA_DIR)
            logger.info(f"创建数据目录: {self.DATA_DIR}")

    def _get_records_path(self) -> str:
        return os.path.join(self.DATA_DIR, self.RECORDS_FILE)

    def _get_stats_path(self) -> str:
        return os.path.join(self.DATA_DIR, self.STATS_FILE)

    def _get_config_path(self) -> str:
        return os.path.join(self.DATA_DIR, self.CONFIG_FILE)

    def _load_persisted_data(self):
        records_path = self._get_records_path()
        if os.path.exists(records_path):
            try:
                with open(records_path, 'r', encoding='utf-8') as f:
                    records = json.load(f)
                with self._lock:
                    for record in records:
                        fp = self._compute_dedup_fingerprint(record)
                        if fp not in self._seen_fingerprints:
                            self._seen_fingerprints.add(fp)
                            self._records.append(record)
                logger.info(f"策略日志：从文件加载了 {len(self._records)} 条历史记录")
            except Exception as e:
                logger.error(f"加载策略日志记录失败: {e}")

        stats_path = self._get_stats_path()
        if os.path.exists(stats_path):
            try:
                with open(stats_path, 'r', encoding='utf-8') as f:
                    saved_stats = json.load(f)
                self._stats["total_records_ever"] = saved_stats.get("total_records_ever", 0)
                logger.info(f"策略日志：历史总记录 {self._stats['total_records_ever']}")
            except Exception as e:
                logger.error(f"加载策略日志统计失败: {e}")

        config_path = self._get_config_path()
        if os.path.exists(config_path):
            try:
                with open(config_path, 'r', encoding='utf-8') as f:
                    saved_config = json.load(f)
                self._config["broker_host"] = saved_config.get("broker_host", self.DEFAULT_BROKER)
                self._config["broker_port"] = saved_config.get("broker_port", self.DEFAULT_PORT)
                self._config["topic"] = saved_config.get("topic", self.DEFAULT_TOPIC)
                self._config["auto_connect"] = saved_config.get("auto_connect", False)
            except Exception as e:
                logger.error(f"加载策略日志配置失败: {e}")

    def _save_records(self):
        try:
            with self._lock:
                records = list(self._records)
            records_path = self._get_records_path()
            with open(records_path, 'w', encoding='utf-8') as f:
                json.dump(records, f, ensure_ascii=False, indent=None)
            stats_path = self._get_stats_path()
            with open(stats_path, 'w', encoding='utf-8') as f:
                json.dump({
                    "total_records_ever": self._stats["total_records_ever"],
                    "last_save_time": datetime.now().isoformat(),
                }, f, ensure_ascii=False)
        except Exception as e:
            logger.error(f"保存策略日志失败: {e}")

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
            logger.error(f"保存策略日志配置失败: {e}")

    def set_auto_connect(self, enabled: bool):
        self._config["auto_connect"] = enabled
        self._save_config()
        return enabled

    def get_auto_connect(self) -> bool:
        return self._config.get("auto_connect", False)

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def statistics(self) -> Dict[str, Any]:
        return {
            **self._stats,
            "record_count": len(self._records),
            "is_connected": self._connected,
            "last_connect_error": self._last_connect_error,
            "config": self._config,
            "auto_connect": self._config.get("auto_connect", False),
        }

    def _extract_parameter_only_list(self, data: Dict) -> List[tuple]:
        """
        从 modlresult 格式提取 parameter_only 列表。
        支持: (1) 根级 parameter_only; (2) optimizers.<key>.parameter_only
        返回: [(item, extra_context), ...]，extra_context 含 input_site_id, input_timestamp, optimizer_name
        """
        result = []
        ctx = {
            "input_site_id": data.get("input_site_id"),
            "input_timestamp": data.get("timestamp") or data.get("input_timestamp"),
        }
        # 根级 parameter_only
        root_po = data.get("parameter_only")
        if isinstance(root_po, list):
            for item in root_po:
                if isinstance(item, dict):
                    result.append((item, {**ctx, "optimizer_name": None}))
        # optimizers.<key>.parameter_only
        optimizers = data.get("optimizers") or {}
        for opt_name, opt_data in optimizers.items():
            if isinstance(opt_data, dict):
                po = opt_data.get("parameter_only")
                if isinstance(po, list):
                    for item in po:
                        if isinstance(item, dict):
                            result.append((item, {**ctx, "optimizer_name": opt_name}))
        return result

    def _compute_dedup_fingerprint(self, record: Dict[str, Any]) -> str:
        """计算记录的去重指纹，用于识别重复消息。基于 opt_timestamp、site、scenario、rank、system_control 等核心字段"""
        core = {
            "opt_timestamp": record.get("opt_timestamp"),
            "site": record.get("site"),
            "scenario": record.get("scenario"),
            "rank": record.get("rank"),
            "system_control": record.get("system_control"),
            "start_stop_strategy": record.get("start_stop_strategy"),
            "input_timestamp": record.get("input_timestamp"),
            "optimizer_name": record.get("optimizer_name"),
        }
        s = json.dumps(core, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(s.encode("utf-8")).hexdigest()

    def _trim_seen_fingerprints(self):
        """当去重集合过大时，从当前记录重建以限制内存"""
        if len(self._seen_fingerprints) <= self.MAX_RECORDS * 2:
            return
        with self._lock:
            self._seen_fingerprints = {
                self._compute_dedup_fingerprint(r) for r in self._records
            }
        logger.debug(f"策略日志：去重指纹集已收缩至 {len(self._seen_fingerprints)} 条")

    def _flatten_parameter_item(
        self, item: Dict, receive_time: str, topic: str, row_index: int, ctx: Dict = None
    ) -> Dict[str, Any]:
        """将 parameter_only 单条数据展平为表格行（符合 modlresult.json 格式），并保留原始嵌套结构供树状展示"""
        ctx = ctx or {}
        row = {
            "_row_index": row_index,
            "_receive_time": receive_time,
            "_topic": topic,
            "input_site_id": ctx.get("input_site_id"),
            "input_timestamp": ctx.get("input_timestamp"),
            "optimizer_name": ctx.get("optimizer_name"),
            "rank": item.get("rank"),
            "predicted_cop": item.get("predicted_cop"),
            "current_cop": item.get("current_cop"),
            "cop_improvement": item.get("cop_improvement"),
            "cop_improvement_percent": item.get("cop_improvement_percent"),
            "capacity_constraint_note": item.get("capacity_constraint_note"),
        }
        pred_cap = item.get("predicted_cooling_capacity")
        if isinstance(pred_cap, dict):
            row["predicted_cooling_capacity"] = json.dumps(pred_cap, ensure_ascii=False)
        else:
            row["predicted_cooling_capacity"] = pred_cap
        po = item.get("parameter_optimization") or {}
        row["opt_timestamp"] = po.get("timestamp")
        row["site"] = po.get("site")
        row["scenario"] = po.get("scenario")
        system_control = po.get("system_control")
        if isinstance(system_control, (list, dict)):
            row["system_control"] = json.dumps(system_control, ensure_ascii=False)
        else:
            row["system_control"] = system_control
        start_stop = item.get("start_stop_strategy")
        if isinstance(start_stop, dict):
            row["start_stop_strategy"] = json.dumps(start_stop, ensure_ascii=False)
        else:
            row["start_stop_strategy"] = start_stop
        row["_raw_item"] = item
        row["_receive_ctx"] = ctx
        return row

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
        self._config["broker_port"] = int(broker_port or self.DEFAULT_PORT)
        self._config["topic"] = topic or self.DEFAULT_TOPIC
        self._last_connect_error = ""

        # 每次连接使用新 client_id，避免旧会话残留导致连接失败
        self._config["client_id"] = f"gimo_strategy_{generate_id('mqtt')[:8]}"

        try:
            self._loop = asyncio.get_event_loop()
            self._client = mqtt.Client(
                client_id=self._config["client_id"],
                clean_session=True,
                protocol=mqtt.MQTTv311,
            )
            self._client.on_connect = self._on_connect
            self._client.on_disconnect = self._on_disconnect
            self._client.on_message = self._on_message

            logger.info(f"策略日志：连接MQTT {self._config['broker_host']}:{self._config['broker_port']}")
            self._client.connect_async(
                self._config["broker_host"],
                self._config["broker_port"],
                keepalive=60,
            )
            self._client.loop_start()
            self._running = True

            # 等待连接结果，最多 12 秒
            for _ in range(120):
                if self._connected:
                    break
                if self._last_connect_error:
                    break  # 已有明确错误（如 rc!=0）
                await asyncio.sleep(0.1)

            if self._connected:
                self._stats["connect_time"] = datetime.now().isoformat()
                self._save_config()
                logger.info(f"策略日志：MQTT连接成功，已订阅 {self._config['topic']}")
                return True
            else:
                err = self._last_connect_error or "连接超时，请检查网络或 Broker 是否可达"
                self._last_connect_error = err
                logger.error(f"策略日志：MQTT连接失败 - {err}")
                # 清理未成功的连接
                self._running = False
                if self._client:
                    try:
                        self._client.loop_stop()
                        self._client.disconnect()
                    except Exception:
                        pass
                    self._client = None
                self._connected = False
                return False
        except Exception as e:
            self._last_connect_error = str(e)
            logger.error(f"策略日志连接失败: {e}")
            self._stats["errors"] += 1
            self._running = False
            if self._client:
                try:
                    self._client.loop_stop()
                    self._client.disconnect()
                except Exception:
                    pass
                self._client = None
            self._connected = False
            return False

    async def disconnect(self):
        self._running = False
        if len(self._records) > 0:
            self._save_records()
        if self._client:
            self._client.loop_stop()
            self._client.disconnect()
            self._client = None
        self._connected = False
        logger.info("策略日志：MQTT已断开")

    def _rc_to_message(self, rc: int) -> str:
        """将 MQTT rc 转为可读说明"""
        msgs = {
            1: "协议版本不正确",
            2: "客户端 ID 非法",
            3: "服务器不可用",
            4: "用户名或密码错误",
            5: "未授权",
        }
        return msgs.get(rc, f"错误码 rc={rc}")

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            self._connected = True
            client.subscribe(self._config["topic"], qos=1)
            logger.info(f"策略日志：已订阅 {self._config['topic']}")
        else:
            self._connected = False
            self._last_connect_error = self._rc_to_message(rc)
            logger.error(f"策略日志：MQTT连接失败 rc={rc} - {self._last_connect_error}")

    def _on_disconnect(self, client, userdata, rc):
        self._connected = False
        if rc != 0:
            logger.warning(f"策略日志：MQTT意外断开 rc={rc}")

    def _on_message(self, client, userdata, msg):
        self._stats["messages_received"] += 1
        self._stats["bytes_received"] += len(msg.payload)
        self._stats["last_message_time"] = datetime.now().isoformat()
        try:
            payload = msg.payload.decode('utf-8')
            receive_time = datetime.now().isoformat()

            try:
                data = json.loads(payload)
            except json.JSONDecodeError:
                logger.warning("策略日志：收到非JSON消息，已忽略")
                return

            items_with_ctx = self._extract_parameter_only_list(data)
            if not items_with_ctx:
                logger.info("策略日志：消息中无 parameter_only（根级或 optimizers.<key>.parameter_only），已忽略")
                return

            base_index = self._stats["total_records_ever"]
            added = 0
            with self._lock:
                for i, (item, ctx) in enumerate(items_with_ctx):
                    record = self._flatten_parameter_item(
                        item, receive_time, msg.topic, base_index + added + 1, ctx
                    )
                    fp = self._compute_dedup_fingerprint(record)
                    if fp in self._seen_fingerprints:
                        self._stats["duplicates_skipped"] += 1
                        continue
                    self._seen_fingerprints.add(fp)
                    self._records.append(record)
                    self._stats["total_records_ever"] += 1
                    added += 1
                self._trim_seen_fingerprints()

            if added > 0:
                self._save_counter += 1
            if self._save_counter >= self._save_interval:
                self._save_counter = 0
                self._save_records()

        except Exception as e:
            logger.error(f"策略日志消息处理失败: {e}")
            self._stats["errors"] += 1

    def get_records(self, limit: int = 100, offset: int = 0) -> List[Dict[str, Any]]:
        with self._lock:
            records = list(self._records)
        records = records[::-1]
        return records[offset:offset + limit]

    def get_all_records(self) -> List[Dict[str, Any]]:
        with self._lock:
            return list(self._records)[::-1]

    def get_columns(self) -> List[str]:
        columns = set()
        with self._lock:
            for record in self._records:
                columns.update(record.keys())
        priority = ["_row_index", "_receive_time", "_topic", "input_site_id", "input_timestamp", "optimizer_name",
                    "rank", "predicted_cop", "current_cop", "cop_improvement", "cop_improvement_percent",
                    "capacity_constraint_note", "predicted_cooling_capacity", "opt_timestamp", "site", "scenario",
                    "system_control", "start_stop_strategy"]
        priority_cols = [c for c in priority if c in columns]
        other_cols = sorted([c for c in columns if c not in priority])
        return priority_cols + other_cols

    def clear_records(self):
        with self._lock:
            self._records.clear()
            self._seen_fingerprints.clear()
        self._stats["messages_received"] = 0
        self._stats["duplicates_skipped"] = 0
        self._stats["bytes_received"] = 0
        self._stats["total_records_ever"] = 0
        self._save_counter = 0
        try:
            for path in [self._get_records_path(), self._get_stats_path()]:
                if os.path.exists(path):
                    os.remove(path)
        except Exception as e:
            logger.error(f"删除策略日志文件失败: {e}")
        logger.info("策略日志：已清空记录")

    def save_now(self):
        self._save_records()

    def get_record_count(self) -> int:
        return len(self._records)


strategy_log_service = StrategyLogService()
