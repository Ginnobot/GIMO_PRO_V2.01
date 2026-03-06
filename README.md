# 能源数据分析平台

基于模块化架构的能源管理解决方案，支持数据采集、预处理、能效诊断、负荷预测、设备性能推理、约束推理和全局优化。

## 技术栈

- **后端框架**: FastAPI 0.104+
- **数据库**: PostgreSQL + Redis
- **数据处理**: Pandas, NumPy, SciPy
- **机器学习**: Scikit-learn, XGBoost, TensorFlow
- **优化算法**: PuLP, SciPy.optimize, DEAP
- **日志监控**: Loguru

## 功能模块

| 模块 | 说明 | API前缀 |
|------|------|---------|
| 数据采集 | 多协议数据源采集 | `/api/v1/data-collection` |
| 数据预处理 | 清洗、转换、特征工程 | `/api/v1/data-preprocess` |
| 能效诊断 | 能耗分析、问题识别 | `/api/v1/energy-diagnosis` |
| 负荷预测 | 时序预测模型 | `/api/v1/load-prediction` |
| 设备性能 | 性能分析、健康评估 | `/api/v1/equipment-performance` |
| 约束推理 | 能力极限约束推理 | `/api/v1/equipment-constraint` |
| 全局优化 | 多目标优化 | `/api/v1/global-optimization` |
| 模型评估 | 模型评估对比 | `/api/v1/model-evaluation` |
| 系统配置 | 配置管理、用户管理 | `/api/v1/system-config` |

## 快速开始

### 环境要求

- Python 3.10+
- PostgreSQL 15+
- Redis 7+

### 本地开发

```bash
# 克隆项目
git clone <repository-url>
cd Gimo

# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Linux/Mac
venv\Scripts\activate     # Windows

# 安装依赖
pip install -r requirements.txt

# 配置环境变量
cp .env.example .env
# 编辑 .env 文件配置数据库等参数

# 启动服务
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Docker部署

```bash
# 构建并启动所有服务
docker-compose up -d

# 查看日志
docker-compose logs -f app

# 停止服务
docker-compose down
```

## API文档

启动服务后访问：

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
- OpenAPI Schema: http://localhost:8000/openapi.json

## 项目结构

```
Gimo/
├── app/
│   ├── __init__.py
│   ├── main.py                    # FastAPI入口
│   ├── core/                      # 核心模块
│   │   ├── config.py              # 配置管理
│   │   ├── database.py            # 数据库连接
│   │   ├── logging.py             # 日志配置
│   │   └── exceptions.py          # 异常定义
│   ├── common/                    # 公共组件
│   │   ├── schemas.py             # 通用数据模型
│   │   ├── enums.py               # 枚举定义
│   │   └── utils.py               # 工具函数
│   └── modules/                   # 业务模块
│       ├── data_collection/       # 数据采集模块
│       ├── data_preprocess/       # 数据预处理模块
│       ├── energy_diagnosis/      # 能效诊断模块
│       ├── load_prediction/       # 负荷预测模块
│       ├── equipment_performance/ # 设备性能模块
│       ├── equipment_constraint/  # 约束推理模块
│       ├── global_optimization/   # 全局优化模块
│       ├── model_evaluation/      # 模型评估模块
│       └── system_config/         # 系统配置模块
├── config/                        # 配置文件目录
├── tests/                         # 测试目录
├── requirements.txt               # Python依赖
├── Dockerfile                     # Docker镜像
├── docker-compose.yml             # Docker编排
└── README.md
```

## 配置说明

主要环境变量：

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `APP_NAME` | 应用名称 | 能源数据分析平台 |
| `DATABASE_URL` | PostgreSQL连接串 | - |
| `REDIS_URL` | Redis连接串 | - |
| `LOG_LEVEL` | 日志级别 | INFO |
| `LOG_FORMAT` | 日志格式(text/json) | text |

## 开发指南

### 运行测试

```bash
# 运行所有测试
pytest

# 运行覆盖率测试
pytest --cov=app --cov-report=html
```

### 代码格式化

```bash
# 格式化代码
black app/

# 排序导入
isort app/

# 类型检查
mypy app/
```

## 许可证

MIT License
