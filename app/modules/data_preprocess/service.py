"""
数据预处理模块 - 服务层
"""

from typing import List, Optional, Dict, Any, Tuple
from datetime import datetime
import pandas as pd

from app.modules.data_preprocess.schemas import (
    PreprocessConfig,
    PreprocessInput,
    PreprocessOutput,
    PreprocessTaskCreate,
    PreprocessEvaluationResult,
    DataStatistics,
)
from app.modules.data_preprocess.processors import (
    DataCleaner,
    DataTransformer,
    FeatureEngineer,
    DataSplitter,
    calculate_statistics,
)
from app.common.enums import TaskStatus
from app.common.utils import generate_task_id, Timer
from app.core.logging import get_logger
from app.core.exceptions import NotFoundError, ValidationException

logger = get_logger(__name__)


class PreprocessTask:
    """预处理任务"""
    
    def __init__(self, task_id: str, task_name: str, config: PreprocessConfig):
        self.task_id = task_id
        self.task_name = task_name
        self.config = config
        self.status = TaskStatus.PENDING
        
        self.cleaner = DataCleaner(config)
        self.transformer = DataTransformer(config)
        self.feature_engineer = FeatureEngineer(config)
        self.splitter = DataSplitter(config)
        
        self.input_df: Optional[pd.DataFrame] = None
        self.output_df: Optional[pd.DataFrame] = None
        self.train_df: Optional[pd.DataFrame] = None
        self.test_df: Optional[pd.DataFrame] = None
        
        self.statistics_before: List[DataStatistics] = []
        self.statistics_after: List[DataStatistics] = []
        self.processing_time: float = 0.0
        self.created_at = datetime.now()


class DataPreprocessService:
    """数据预处理服务"""
    
    def __init__(self):
        self.tasks: Dict[str, PreprocessTask] = {}
        self._data_cache: Dict[str, pd.DataFrame] = {}
    
    async def create_task(self, data: PreprocessTaskCreate) -> PreprocessOutput:
        """创建预处理任务"""
        task_id = generate_task_id()
        
        task = PreprocessTask(
            task_id=task_id,
            task_name=data.task_name,
            config=data.config,
        )
        
        self.tasks[task_id] = task
        logger.info(f"预处理任务已创建: {task_id}")
        
        return self._build_output(task)
    
    async def execute_task(
        self, 
        task_id: str, 
        data: Optional[List[Dict[str, Any]]] = None,
        file_path: Optional[str] = None,
    ) -> PreprocessOutput:
        """执行预处理任务"""
        task = self.tasks.get(task_id)
        if not task:
            raise NotFoundError(f"任务不存在: {task_id}", resource="PreprocessTask")
        
        task.status = TaskStatus.RUNNING
        
        with Timer() as timer:
            try:
                if data:
                    df = pd.DataFrame(data)
                elif file_path:
                    df = self._load_data(file_path)
                else:
                    raise ValidationException("必须提供数据或文件路径")
                
                task.input_df = df.copy()
                task.statistics_before = calculate_statistics(df)
                
                df = task.cleaner.clean(df)
                
                df = task.feature_engineer.extract_features(df)
                
                df = task.transformer.normalize(df)
                
                df = df.fillna(0)
                
                task.output_df = df
                task.statistics_after = calculate_statistics(df)
                
                if task.config.train_test_split_ratio < 1.0:
                    train_df, test_df, _, _ = task.splitter.split(df)
                    task.train_df = train_df
                    task.test_df = test_df
                
                task.status = TaskStatus.SUCCESS
                logger.info(f"预处理任务执行成功: {task_id}")
                
            except Exception as e:
                task.status = TaskStatus.FAILED
                logger.error(f"预处理任务执行失败: {task_id}, 错误: {e}")
                raise
        
        task.processing_time = timer.elapsed_seconds
        return self._build_output(task)
    
    async def get_task(self, task_id: str) -> PreprocessOutput:
        """获取任务信息"""
        task = self.tasks.get(task_id)
        if not task:
            raise NotFoundError(f"任务不存在: {task_id}", resource="PreprocessTask")
        return self._build_output(task)
    
    async def list_tasks(self) -> List[PreprocessOutput]:
        """获取任务列表"""
        return [self._build_output(t) for t in self.tasks.values()]
    
    async def delete_task(self, task_id: str) -> bool:
        """删除任务"""
        if task_id not in self.tasks:
            raise NotFoundError(f"任务不存在: {task_id}", resource="PreprocessTask")
        
        del self.tasks[task_id]
        logger.info(f"预处理任务已删除: {task_id}")
        return True
    
    async def get_processed_data(
        self, 
        task_id: str,
        data_type: str = "output",  # output/train/test
    ) -> List[Dict[str, Any]]:
        """获取处理后的数据"""
        task = self.tasks.get(task_id)
        if not task:
            raise NotFoundError(f"任务不存在: {task_id}", resource="PreprocessTask")
        
        if data_type == "output" and task.output_df is not None:
            return task.output_df.to_dict(orient="records")
        elif data_type == "train" and task.train_df is not None:
            return task.train_df.to_dict(orient="records")
        elif data_type == "test" and task.test_df is not None:
            return task.test_df.to_dict(orient="records")
        
        return []
    
    async def export_data(
        self, 
        task_id: str, 
        output_path: str,
        data_type: str = "output",
    ) -> str:
        """导出处理后的数据"""
        task = self.tasks.get(task_id)
        if not task:
            raise NotFoundError(f"任务不存在: {task_id}", resource="PreprocessTask")
        
        if data_type == "output":
            df = task.output_df
        elif data_type == "train":
            df = task.train_df
        elif data_type == "test":
            df = task.test_df
        else:
            raise ValidationException(f"无效的数据类型: {data_type}")
        
        if df is None:
            raise ValidationException(f"没有可导出的{data_type}数据")
        
        if output_path.endswith(".csv"):
            df.to_csv(output_path, index=False)
        elif output_path.endswith(".parquet"):
            df.to_parquet(output_path, index=False)
        elif output_path.endswith(".xlsx"):
            df.to_excel(output_path, index=False)
        else:
            df.to_csv(output_path, index=False)
        
        logger.info(f"数据已导出: {output_path}")
        return output_path
    
    async def evaluate_task(self, task_id: str) -> PreprocessEvaluationResult:
        """评估预处理任务"""
        task = self.tasks.get(task_id)
        if not task:
            raise NotFoundError(f"任务不存在: {task_id}", resource="PreprocessTask")
        
        if task.input_df is None or task.output_df is None:
            raise ValidationException("任务尚未执行")
        
        input_rows = len(task.input_df)
        output_rows = len(task.output_df)
        cleaning_rate = (output_rows / input_rows * 100) if input_rows > 0 else 0
        
        feature_effectiveness = self._calculate_feature_effectiveness(task)
        
        distribution_normality = self._calculate_distribution_normality(task)
        
        processing_efficiency = (input_rows / task.processing_time) if task.processing_time > 0 else 0
        
        return PreprocessEvaluationResult(
            task_id=task_id,
            data_cleaning_rate=cleaning_rate,
            feature_effectiveness=feature_effectiveness,
            distribution_normality=distribution_normality,
            processing_efficiency=processing_efficiency,
        )
    
    def _load_data(self, file_path: str) -> pd.DataFrame:
        """加载数据文件"""
        if file_path.endswith(".csv"):
            return pd.read_csv(file_path)
        elif file_path.endswith(".parquet"):
            return pd.read_parquet(file_path)
        elif file_path.endswith(".xlsx") or file_path.endswith(".xls"):
            return pd.read_excel(file_path)
        elif file_path.endswith(".json"):
            return pd.read_json(file_path)
        else:
            return pd.read_csv(file_path)
    
    def _build_output(self, task: PreprocessTask) -> PreprocessOutput:
        """构建输出模型"""
        input_rows = len(task.input_df) if task.input_df is not None else 0
        output_rows = len(task.output_df) if task.output_df is not None else 0
        input_columns = len(task.input_df.columns) if task.input_df is not None else 0
        output_columns = len(task.output_df.columns) if task.output_df is not None else 0
        
        return PreprocessOutput(
            task_id=task.task_id,
            task_name=task.task_name,
            status=task.status,
            input_rows=input_rows,
            output_rows=output_rows,
            input_columns=input_columns,
            output_columns=output_columns,
            removed_rows=task.cleaner.removed_rows,
            filled_values=task.cleaner.filled_count,
            clipped_outliers=0,
            generated_features=task.feature_engineer.generated_features,
            statistics_before=task.statistics_before,
            statistics_after=task.statistics_after,
            train_size=len(task.train_df) if task.train_df is not None else None,
            test_size=len(task.test_df) if task.test_df is not None else None,
            processing_time_seconds=task.processing_time,
            created_at=task.created_at,
        )
    
    def _calculate_feature_effectiveness(self, task: PreprocessTask) -> float:
        """计算特征有效性"""
        if task.output_df is None or len(task.config.target_columns) == 0:
            return 0.0
        
        df = task.output_df
        targets = task.config.target_columns
        
        if not set(targets).issubset(df.columns):
            return 0.0
        
        numeric_cols = df.select_dtypes(include=['number']).columns
        feature_cols = [c for c in numeric_cols if c not in targets]
        
        if not feature_cols:
            return 0.0
        
        correlations = []
        for target in targets:
            for feature in feature_cols:
                corr = df[feature].corr(df[target])
                if not pd.isna(corr):
                    correlations.append(abs(corr))
        
        return float(sum(correlations) / len(correlations)) if correlations else 0.0
    
    def _calculate_distribution_normality(self, task: PreprocessTask) -> float:
        """计算数据分布合理性"""
        if task.output_df is None:
            return 0.0
        
        df = task.output_df
        numeric_cols = df.select_dtypes(include=['number']).columns
        
        scores = []
        for col in numeric_cols:
            series = df[col].dropna()
            if len(series) < 3:
                continue
            
            mean = series.mean()
            std = series.std()
            
            if abs(mean) < 1 and std < 2:
                scores.append(1.0)
            elif abs(mean) < 5 and std < 5:
                scores.append(0.7)
            else:
                scores.append(0.3)
        
        return float(sum(scores) / len(scores)) if scores else 0.0


data_preprocess_service = DataPreprocessService()
