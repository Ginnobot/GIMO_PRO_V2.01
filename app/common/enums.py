"""
公共枚举定义
"""

from enum import Enum


class TaskStatus(str, Enum):
    """任务状态"""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    PAUSED = "paused"
    CANCELLED = "cancelled"


class DataQuality(str, Enum):
    """数据质量"""
    GOOD = "good"
    BAD = "bad"
    UNCERTAIN = "uncertain"


class ProtocolType(str, Enum):
    """协议类型"""
    MODBUS_TCP = "modbus_tcp"
    MODBUS_RTU = "modbus_rtu"
    OPC_UA = "opc_ua"
    MQTT = "mqtt"
    HTTP = "http"
    SQL = "sql"


class TriggerType(str, Enum):
    """触发器类型"""
    CRON = "cron"
    EVENT = "event"
    MANUAL = "manual"


class ModelType(str, Enum):
    """模型类型"""
    ARIMA = "arima"
    LSTM = "lstm"
    XGBOOST = "xgboost"
    PROPHET = "prophet"
    RANDOM_FOREST = "random_forest"
    LINEAR_REGRESSION = "linear_regression"


class PredictionHorizon(str, Enum):
    """预测时间跨度"""
    SHORT_TERM = "short_term"   # 小时级
    MEDIUM_TERM = "medium_term" # 日/周级
    LONG_TERM = "long_term"     # 月/年级


class EnergyProblemType(str, Enum):
    """能耗问题类型"""
    PEAK_OVERLOAD = "peak_overload"
    IDLE_CONSUMPTION = "idle_consumption"
    EQUIPMENT_FAULT = "equipment_fault"
    OPERATION_INEFFICIENCY = "operation_inefficiency"


class SeverityLevel(str, Enum):
    """严重程度"""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class EquipmentHealthLevel(str, Enum):
    """设备健康等级"""
    EXCELLENT = "excellent"
    GOOD = "good"
    NORMAL = "normal"
    POOR = "poor"
    BAD = "bad"


class ConstraintType(str, Enum):
    """约束类型"""
    MAX_LOAD = "max_load"
    MIN_LOAD = "min_load"
    MAX_TEMPERATURE = "max_temperature"
    MIN_TEMPERATURE = "min_temperature"
    MAX_PRESSURE = "max_pressure"
    MIN_PRESSURE = "min_pressure"
    POWER_LIMIT = "power_limit"
    RAMP_RATE = "ramp_rate"


class OptimizationAlgorithm(str, Enum):
    """优化算法"""
    GENETIC_ALGORITHM = "ga"
    PARTICLE_SWARM = "pso"
    LINEAR_PROGRAMMING = "lp"
    NONLINEAR_PROGRAMMING = "nlp"
    MIXED_INTEGER = "milp"


class OptimizationObjectiveType(str, Enum):
    """优化目标类型"""
    MINIMIZE_ENERGY = "min_energy"
    MINIMIZE_COST = "min_cost"
    MAXIMIZE_EFFICIENCY = "max_efficiency"
    MAXIMIZE_LIFETIME = "max_lifetime"
    MINIMIZE_EMISSIONS = "min_emissions"


class NormalizationType(str, Enum):
    """归一化类型"""
    MINMAX = "minmax"
    STANDARD = "standard"
    MAXABS = "maxabs"
    ROBUST = "robust"
    NONE = "none"


class MissingValueStrategy(str, Enum):
    """缺失值处理策略"""
    FILL = "fill"
    DELETE = "delete"
    INTERPOLATE = "interpolate"
    FORWARD_FILL = "ffill"
    BACKWARD_FILL = "bfill"


class OutlierStrategy(str, Enum):
    """异常值处理策略"""
    CLIP = "clip"
    DELETE = "delete"
    MODIFY = "modify"
    IGNORE = "ignore"
