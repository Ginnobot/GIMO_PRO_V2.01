"""
MQTT协议插件 - 实时数据采集

子功能1: 协议插件
- 连接MQTT Broker
- 订阅主题
- 实时接收消息
- 消息回调处理
"""

import asyncio
import json
from typing import Optional, Callable, Dict, Any, List
from datetime import datetime

from app.modules.data_collection.schemas import (
    MqttConfig,
    RawDataPoint,
    ProtocolType,
)
from app.core.logging import get_logger
from app.core.exceptions import ProtocolError

logger = get_logger(__name__)

try:
    import paho.mqtt.client as mqtt
    PAHO_AVAILABLE = True
except ImportError:
    PAHO_AVAILABLE = False
    logger.warning("paho-mqtt未安装, MQTT功能将受限")


class MqttPlugin:
    """
    MQTT协议插件
    
    负责:
    - 建立与MQTT Broker的连接
    - 订阅指定主题
    - 实时接收消息并回调
    - 断线重连
    """
    
    def __init__(self, config: MqttConfig):
        self.config = config
        self._client: Optional[mqtt.Client] = None
        self._connected = False
        self._running = False
        self._message_callback: Optional[Callable[[RawDataPoint], None]] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._message_queue: asyncio.Queue = asyncio.Queue()
        self._stats = {
            "messages_received": 0,
            "bytes_received": 0,
            "connect_count": 0,
            "last_message_time": None,
        }
    
    @property
    def is_connected(self) -> bool:
        return self._connected
    
    @property
    def statistics(self) -> Dict[str, Any]:
        return self._stats.copy()
    
    def set_message_callback(self, callback: Callable[[RawDataPoint], None]):
        """设置消息回调函数"""
        self._message_callback = callback
    
    async def connect(self) -> bool:
        """连接到MQTT Broker"""
        if not PAHO_AVAILABLE:
            raise ProtocolError("paho-mqtt库未安装", protocol="mqtt")
        
        try:
            self._loop = asyncio.get_event_loop()
            
            client_id = self.config.client_id or f"energy_platform_{id(self)}"
            self._client = mqtt.Client(
                client_id=client_id,
                clean_session=self.config.clean_session,
            )
            
            if self.config.username:
                self._client.username_pw_set(
                    self.config.username, 
                    self.config.password
                )
            
            if self.config.use_tls:
                self._client.tls_set()
            
            self._client.on_connect = self._on_connect
            self._client.on_disconnect = self._on_disconnect
            self._client.on_message = self._on_message
            
            self._client.connect_async(
                self.config.broker_host,
                self.config.broker_port,
                self.config.keepalive,
            )
            
            self._client.loop_start()
            
            for _ in range(50):
                if self._connected:
                    break
                await asyncio.sleep(0.1)
            
            if self._connected:
                logger.info(f"MQTT已连接: {self.config.broker_host}:{self.config.broker_port}")
                self._stats["connect_count"] += 1
                return True
            else:
                raise ProtocolError("MQTT连接超时", protocol="mqtt")
                
        except Exception as e:
            logger.error(f"MQTT连接失败: {e}")
            raise ProtocolError(f"MQTT连接失败: {e}", protocol="mqtt")
    
    async def disconnect(self):
        """断开连接"""
        self._running = False
        if self._client:
            self._client.loop_stop()
            self._client.disconnect()
            self._connected = False
            logger.info("MQTT已断开连接")
    
    async def subscribe(self, topics: Optional[List[str]] = None):
        """订阅主题"""
        if not self._client or not self._connected:
            raise ProtocolError("MQTT未连接", protocol="mqtt")
        
        topics_to_sub = topics or self.config.topics
        
        for topic in topics_to_sub:
            self._client.subscribe(topic, qos=self.config.qos)
            logger.info(f"已订阅主题: {topic}")
    
    async def start_receiving(self):
        """开始接收消息(异步处理队列)"""
        self._running = True
        
        while self._running:
            try:
                raw_data = await asyncio.wait_for(
                    self._message_queue.get(), 
                    timeout=1.0
                )
                
                if self._message_callback:
                    try:
                        self._message_callback(raw_data)
                    except Exception as e:
                        logger.error(f"消息回调处理失败: {e}")
                        
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"消息接收异常: {e}")
    
    async def get_message(self, timeout: float = 1.0) -> Optional[RawDataPoint]:
        """获取一条消息"""
        try:
            return await asyncio.wait_for(
                self._message_queue.get(),
                timeout=timeout
            )
        except asyncio.TimeoutError:
            return None
    
    def _on_connect(self, client, userdata, flags, rc):
        """连接回调"""
        if rc == 0:
            self._connected = True
            logger.debug("MQTT连接成功")
            
            for topic in self.config.topics:
                client.subscribe(topic, qos=self.config.qos)
                logger.debug(f"自动订阅: {topic}")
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
    
    def _on_message(self, client, userdata, msg):
        """消息接收回调"""
        try:
            payload = msg.payload.decode('utf-8')
        except UnicodeDecodeError:
            payload = msg.payload
        
        raw_data = RawDataPoint(
            topic=msg.topic,
            payload=payload,
            timestamp=datetime.now(),
            protocol=ProtocolType.MQTT,
        )
        
        self._stats["messages_received"] += 1
        self._stats["bytes_received"] += len(msg.payload)
        self._stats["last_message_time"] = datetime.now()
        
        if self._loop:
            asyncio.run_coroutine_threadsafe(
                self._message_queue.put(raw_data),
                self._loop
            )
    
    async def publish(self, topic: str, payload: Any, qos: int = 1) -> bool:
        """发布消息"""
        if not self._client or not self._connected:
            return False
        
        if isinstance(payload, dict):
            payload = json.dumps(payload)
        
        result = self._client.publish(topic, payload, qos=qos)
        return result.rc == mqtt.MQTT_ERR_SUCCESS


class MqttPluginManager:
    """MQTT插件管理器"""
    
    def __init__(self):
        self._plugins: Dict[str, MqttPlugin] = {}
    
    def create_plugin(self, source_id: str, config: MqttConfig) -> MqttPlugin:
        """创建MQTT插件实例"""
        plugin = MqttPlugin(config)
        self._plugins[source_id] = plugin
        return plugin
    
    def get_plugin(self, source_id: str) -> Optional[MqttPlugin]:
        """获取插件实例"""
        return self._plugins.get(source_id)
    
    async def stop_all(self):
        """停止所有插件"""
        for plugin in self._plugins.values():
            await plugin.disconnect()
        self._plugins.clear()


mqtt_plugin_manager = MqttPluginManager()
