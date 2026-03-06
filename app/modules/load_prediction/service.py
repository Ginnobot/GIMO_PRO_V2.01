"""
负荷预测模块 - 服务层
"""

from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
import os

from app.modules.load_prediction.schemas import (
    PredictionInput,
    PredictionOutput,
    PredictionResult,
    ModelConfig,
    ModelMetrics,
    TrainTaskCreate,
    PredictRequest,
    PredictionEvaluationResult,
)
from app.modules.load_prediction.models import (
    BasePredictor,
    ArimaPredictor,
    LstmPredictor,
    XGBoostPredictor,
    ProphetPredictor,
)
from app.common.enums import ModelType, PredictionHorizon, TaskStatus
from app.common.utils import generate_task_id, ensure_dir
from app.core.config import settings
from app.core.logging import get_logger
from app.core.exceptions import NotFoundError, ValidationException, ModelError

logger = get_logger(__name__)


class PredictionTask:
    """预测任务"""
    
    def __init__(
        self,
        task_id: str,
        task_name: str,
        model_type: ModelType,
        config: ModelConfig,
    ):
        self.task_id = task_id
        self.task_name = task_name
        self.model_type = model_type
        self.config = config
        
        self.predictor: Optional[BasePredictor] = None
        self.status = TaskStatus.PENDING
        self.metrics: Optional[ModelMetrics] = None
        self.predictions: List[PredictionResult] = []
        self.model_path: Optional[str] = None
        self.created_at = datetime.now()
        self.trained_at: Optional[datetime] = None


class LoadPredictionService:
    """负荷预测服务"""
    
    def __init__(self):
        self.tasks: Dict[str, PredictionTask] = {}
        self.model_dir = ensure_dir(settings.MODEL_STORAGE_PATH)
    
    def _create_predictor(self, model_type: ModelType, config: ModelConfig) -> BasePredictor:
        """创建预测器"""
        if model_type == ModelType.ARIMA:
            return ArimaPredictor(config)
        elif model_type == ModelType.LSTM:
            return LstmPredictor(config)
        elif model_type == ModelType.XGBOOST:
            return XGBoostPredictor(config)
        elif model_type == ModelType.PROPHET:
            return ProphetPredictor(config)
        else:
            raise ModelError(f"不支持的模型类型: {model_type}", model_name=model_type.value)
    
    async def create_task(self, data: TrainTaskCreate) -> PredictionOutput:
        """创建训练任务"""
        task_id = generate_task_id()
        config = data.config or ModelConfig(model_type=data.model_type)
        
        task = PredictionTask(
            task_id=task_id,
            task_name=data.task_name,
            model_type=data.model_type,
            config=config,
        )
        
        task.predictor = self._create_predictor(data.model_type, config)
        self.tasks[task_id] = task
        
        logger.info(f"预测任务已创建: {task_id}, 模型: {data.model_type.value}")
        
        return self._build_output(task)
    
    async def train_model(
        self,
        task_id: str,
        training_data: List[Dict[str, Any]],
        target_column: str = "load",
    ) -> PredictionOutput:
        """训练模型"""
        task = self.tasks.get(task_id)
        if not task:
            raise NotFoundError(f"任务不存在: {task_id}", resource="PredictionTask")
        
        task.status = TaskStatus.RUNNING
        
        try:
            df = pd.DataFrame(training_data)
            
            if target_column not in df.columns:
                raise ValidationException(f"目标列不存在: {target_column}")
            
            y = df[target_column].values.astype(np.float64)
            
            feature_cols = [c for c in df.columns if c not in [target_column, "timestamp"]]
            if feature_cols:
                X = df[feature_cols].values.astype(np.float64)
            else:
                X = y.copy()
            
            split_idx = int(len(y) * task.config.train_test_split)
            X_train, X_val = X[:split_idx], X[split_idx:]
            y_train, y_val = y[:split_idx], y[split_idx:]
            
            task.metrics = task.predictor.train(X_train, y_train, X_val, y_val)
            
            model_path = os.path.join(self.model_dir, f"{task_id}.pkl")
            task.predictor.save(model_path)
            task.model_path = model_path
            
            task.status = TaskStatus.SUCCESS
            task.trained_at = datetime.now()
            
            logger.info(f"模型训练完成: {task_id}")
            
            return self._build_output(task)
            
        except Exception as e:
            task.status = TaskStatus.FAILED
            logger.error(f"模型训练失败: {task_id}, 错误: {e}")
            raise ModelError(f"模型训练失败: {e}", model_name=task.model_type.value)
    
    async def predict(
        self,
        task_id: str,
        prediction_steps: int = 24,
        input_data: Optional[List[Dict[str, Any]]] = None,
    ) -> PredictionOutput:
        """执行预测"""
        task = self.tasks.get(task_id)
        if not task:
            raise NotFoundError(f"任务不存在: {task_id}", resource="PredictionTask")
        
        if not task.predictor or not task.predictor.is_trained:
            raise ModelError("模型未训练", model_name=task.model_type.value)
        
        try:
            if input_data:
                df = pd.DataFrame(input_data)
                X = df.values.astype(np.float64)
            else:
                X = np.zeros(prediction_steps)
            
            predictions, lower, upper = task.predictor.predict(X, return_confidence=True)
            
            base_time = datetime.now()
            task.predictions = []
            
            for i in range(len(predictions)):
                task.predictions.append(PredictionResult(
                    timestamp=base_time + timedelta(hours=i),
                    predicted_value=float(predictions[i]),
                    lower_bound=float(lower[i]) if lower is not None else None,
                    upper_bound=float(upper[i]) if upper is not None else None,
                ))
            
            logger.info(f"预测完成: {task_id}, 步数: {len(predictions)}")
            
            return self._build_output(task)
            
        except Exception as e:
            logger.error(f"预测失败: {task_id}, 错误: {e}")
            raise ModelError(f"预测失败: {e}", model_name=task.model_type.value)
    
    async def get_task(self, task_id: str) -> PredictionOutput:
        """获取任务信息"""
        task = self.tasks.get(task_id)
        if not task:
            raise NotFoundError(f"任务不存在: {task_id}", resource="PredictionTask")
        return self._build_output(task)
    
    async def list_tasks(self) -> List[PredictionOutput]:
        """获取任务列表"""
        return [self._build_output(t) for t in self.tasks.values()]
    
    async def delete_task(self, task_id: str) -> bool:
        """删除任务"""
        task = self.tasks.get(task_id)
        if not task:
            raise NotFoundError(f"任务不存在: {task_id}", resource="PredictionTask")
        
        if task.model_path and os.path.exists(task.model_path):
            os.remove(task.model_path)
        
        del self.tasks[task_id]
        logger.info(f"预测任务已删除: {task_id}")
        return True
    
    async def load_model(self, task_id: str, model_path: str) -> PredictionOutput:
        """加载已有模型"""
        task = self.tasks.get(task_id)
        if not task:
            raise NotFoundError(f"任务不存在: {task_id}", resource="PredictionTask")
        
        task.predictor.load(model_path)
        task.model_path = model_path
        task.status = TaskStatus.SUCCESS
        task.trained_at = datetime.now()
        
        logger.info(f"模型已加载: {task_id}")
        return self._build_output(task)
    
    async def evaluate_model(self, task_id: str) -> PredictionEvaluationResult:
        """评估模型"""
        task = self.tasks.get(task_id)
        if not task:
            raise NotFoundError(f"任务不存在: {task_id}", resource="PredictionTask")
        
        if not task.metrics:
            raise ValidationException("模型尚未训练")
        
        return PredictionEvaluationResult(
            task_id=task_id,
            mae=task.metrics.mae,
            rmse=task.metrics.rmse,
            mape=task.metrics.mape,
            r2=task.metrics.r2,
        )
    
    def _build_output(self, task: PredictionTask) -> PredictionOutput:
        """构建输出模型"""
        return PredictionOutput(
            task_id=task.task_id,
            task_name=task.task_name,
            status=task.status,
            model_type=task.model_type,
            prediction_horizon=PredictionHorizon.SHORT_TERM,
            predictions=task.predictions,
            metrics=task.metrics,
            model_path=task.model_path,
            created_at=task.created_at,
            trained_at=task.trained_at,
        )


load_prediction_service = LoadPredictionService()
