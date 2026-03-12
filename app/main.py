"""
能源数据分析平台 - FastAPI主入口
"""

import base64
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse, Response
import os

from app.core.config import settings
from app.core.logging import setup_logging, logger
from app.core.database import init_db, close_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    setup_logging()
    logger.info(f"启动 {settings.APP_NAME} v{settings.APP_VERSION}")
    
    await init_db()
    logger.info("数据库连接已初始化")

    try:
        from app.core.database import db_manager
        if db_manager._engine:
            from app.modules.realtime_collection.models import RealtimeCollectionRecord  # noqa: F401
            from app.modules.param_protocol.models import ParamProtocol, ParamModel  # noqa: F401
            from app.modules.config_manager.models import TopologyConfig  # noqa: F401
            await db_manager.create_tables()
    except Exception as e:
        logger.warning(f"创建数据表失败: {e}，实时采集将使用内存模式")

    # 拓扑配置：优先从数据库加载
    try:
        from app.modules.config_manager.service import config_manager_service
        await config_manager_service.load_from_db()
    except Exception as e:
        logger.warning(f"拓扑配置从数据库加载失败: {e}，已使用文件配置")

    # 参数协议：无协议时从 parammodel.json 导入（JSON 仅作上传格式，逻辑以数据库为准）
    try:
        from app.core.database import db_manager
        from pathlib import Path
        if db_manager._engine:
            from app.modules.param_protocol.service import param_protocol_service
            protocols = await param_protocol_service.list_protocols()
            if not protocols:
                parammodel_path = Path(__file__).parent.parent / "docs" / "design" / "parammodel.json"
                if parammodel_path.exists():
                    content = parammodel_path.read_text(encoding="utf-8")
                    pid = await param_protocol_service.import_from_json(content)
                    logger.info(f"已从 parammodel.json 导入参数协议到数据库，id={pid}")
    except Exception as e:
        logger.warning(f"参数协议自动导入失败: {e}")

    # 尝试MQTT自动连接
    try:
        from app.modules.realtime_collection.service import realtime_collection_service
        if realtime_collection_service.get_auto_connect():
            logger.info("检测到MQTT自动连接配置，尝试连接...")
            await realtime_collection_service.try_auto_connect()
    except Exception as e:
        logger.warning(f"MQTT自动连接失败: {e}")
    
    yield
    
    # 关闭前：数据库模式已实时落库，无需额外保存
    try:
        from app.modules.realtime_collection.service import realtime_collection_service
        realtime_collection_service.save_now()
    except Exception as e:
        logger.error(f"MQTT采集收尾失败: {e}")
    
    await close_db()
    logger.info("应用已关闭")


def create_app() -> FastAPI:
    """创建FastAPI应用实例"""
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="能源数据分析平台 - 基于模块化架构的能源管理解决方案",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )
    
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    static_dir = os.path.join(os.path.dirname(__file__), "static")
    if os.path.exists(static_dir):
        app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon():
        """返回网站图标，消除 404"""
        # 16x16 蓝色方块 PNG（能源平台风格）
        favicon_b64 = (
            "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAA"
            "GElEQVR42mP8/5+BgYGDYQCMjIwMDP//MzAwAADZ0QEpflL5"
            "GwAAAABJRU5ErkJggg=="
        )
        return Response(
            content=base64.b64decode(favicon_b64),
            media_type="image/png",
        )

    register_routers(app)
    register_exception_handlers(app)
    
    return app


def register_routers(app: FastAPI):
    """注册各模块路由"""
    from app.modules.data_collection.api import router as data_collection_router
    from app.modules.data_preprocess.api import router as data_preprocess_router
    from app.modules.energy_diagnosis.api import router as energy_diagnosis_router
    from app.modules.load_prediction.api import router as load_prediction_router
    from app.modules.equipment_performance.api import router as equipment_performance_router
    from app.modules.equipment_constraint.api import router as equipment_constraint_router
    from app.modules.global_optimization.api import router as global_optimization_router
    from app.modules.model_evaluation.api import router as model_evaluation_router
    from app.modules.system_config.api import router as system_config_router
    from app.modules.data_converter.api import router as data_converter_router
    from app.modules.cop_analysis.api import router as cop_analysis_router
    from app.modules.topology.api import router as topology_router
    from app.modules.efficiency_diagnosis.api import router as efficiency_diagnosis_router
    from app.modules.realtime_collection.api import router as realtime_collection_router
    from app.modules.performance_inference.api import router as performance_inference_router
    from app.modules.chiller_cop_inference.api import router as chiller_cop_inference_router
    from app.modules.config_manager.api import router as config_manager_router
    from app.modules.strategy_log.api import router as strategy_log_router
    from app.modules.param_protocol.api import router as param_protocol_router

    app.include_router(data_collection_router, prefix="/api/v1")
    app.include_router(data_preprocess_router, prefix="/api/v1")
    app.include_router(energy_diagnosis_router, prefix="/api/v1")
    app.include_router(load_prediction_router, prefix="/api/v1")
    app.include_router(equipment_performance_router, prefix="/api/v1")
    app.include_router(equipment_constraint_router, prefix="/api/v1")
    app.include_router(global_optimization_router, prefix="/api/v1")
    app.include_router(model_evaluation_router, prefix="/api/v1")
    app.include_router(system_config_router, prefix="/api/v1")
    app.include_router(data_converter_router, prefix="/api/v1")
    app.include_router(cop_analysis_router, prefix="/api/v1")
    app.include_router(topology_router, prefix="/api/v1")
    app.include_router(efficiency_diagnosis_router, prefix="/api/v1")
    app.include_router(realtime_collection_router, prefix="/api/v1")
    app.include_router(performance_inference_router, prefix="/api/v1")
    app.include_router(chiller_cop_inference_router, prefix="/api/v1")
    app.include_router(config_manager_router, prefix="/api/v1")
    app.include_router(strategy_log_router, prefix="/api/v1")
    app.include_router(param_protocol_router, prefix="/api/v1")


def register_exception_handlers(app: FastAPI):
    """注册全局异常处理器"""
    from app.core.exceptions import (
        AppException,
        ValidationException,
        NotFoundError,
        DatabaseError,
    )
    
    @app.exception_handler(AppException)
    async def app_exception_handler(request, exc: AppException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": exc.code,
                "message": exc.message,
                "detail": exc.detail,
            },
        )
    
    @app.exception_handler(ValidationException)
    async def validation_exception_handler(request, exc: ValidationException):
        return JSONResponse(
            status_code=422,
            content={
                "code": "VALIDATION_ERROR",
                "message": exc.message,
                "detail": exc.errors,
            },
        )
    
    @app.exception_handler(NotFoundError)
    async def not_found_handler(request, exc: NotFoundError):
        return JSONResponse(
            status_code=404,
            content={
                "code": "NOT_FOUND",
                "message": exc.message,
            },
        )
    
    @app.exception_handler(DatabaseError)
    async def database_error_handler(request, exc: DatabaseError):
        logger.error(f"数据库错误: {exc.message}")
        return JSONResponse(
            status_code=500,
            content={
                "code": "DATABASE_ERROR",
                "message": "数据库操作失败",
            },
        )


app = create_app()


@app.get("/strategy-log", tags=["系统"])
async def strategy_log_redirect():
    """重定向到控制策略日志页面"""
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/api/v1/strategy-log/")


@app.get("/", tags=["系统"])
async def root():
    """系统根路径"""
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "running",
        "docs": "/docs",
    }


@app.get("/health", tags=["系统"])
async def health_check():
    """健康检查接口"""
    from app.core.database import db_manager
    
    components = {
        "postgresql": db_manager._engine is not None,
        "redis": db_manager.redis_available,
    }
    
    return {
        "status": "healthy",
        "version": settings.APP_VERSION,
        "components": components,
    }
