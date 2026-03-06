"""
数据预处理模块 - 处理器实现
"""

from typing import Optional, List, Dict, Any, Tuple
from datetime import datetime
import numpy as np
import pandas as pd
from scipy import stats

from app.modules.data_preprocess.schemas import PreprocessConfig, DataStatistics
from app.common.enums import NormalizationType, MissingValueStrategy, OutlierStrategy
from app.core.logging import get_logger

logger = get_logger(__name__)


class DataCleaner:
    """数据清洗器"""
    
    def __init__(self, config: PreprocessConfig):
        self.config = config
        self.filled_count = 0
        self.removed_rows = 0
    
    def clean(self, df: pd.DataFrame) -> pd.DataFrame:
        """执行数据清洗"""
        original_rows = len(df)
        
        if self.config.remove_duplicates:
            df = self._remove_duplicates(df)
        
        df = self._handle_missing_values(df)
        
        df = self._handle_outliers(df)
        
        self.removed_rows = original_rows - len(df)
        return df
    
    def _remove_duplicates(self, df: pd.DataFrame) -> pd.DataFrame:
        """删除重复值"""
        before = len(df)
        df = df.drop_duplicates()
        removed = before - len(df)
        if removed > 0:
            logger.info(f"删除重复行: {removed}")
        return df
    
    def _handle_missing_values(self, df: pd.DataFrame) -> pd.DataFrame:
        """处理缺失值"""
        strategy = self.config.missing_value_strategy
        fill_method = self.config.missing_value_fill
        
        numeric_cols = df.select_dtypes(include=[np.number]).columns
        
        for col in numeric_cols:
            missing_count = df[col].isna().sum()
            if missing_count == 0:
                continue
            
            if strategy == MissingValueStrategy.DELETE:
                df = df.dropna(subset=[col])
            elif strategy == MissingValueStrategy.FILL:
                if fill_method == "mean":
                    df[col] = df[col].fillna(df[col].mean())
                elif fill_method == "median":
                    df[col] = df[col].fillna(df[col].median())
                elif fill_method == "0":
                    df[col] = df[col].fillna(0)
                else:
                    df[col] = df[col].fillna(0)
                self.filled_count += missing_count
            elif strategy == MissingValueStrategy.INTERPOLATE:
                df[col] = df[col].interpolate(method='linear')
                self.filled_count += missing_count
            elif strategy == MissingValueStrategy.FORWARD_FILL:
                df[col] = df[col].ffill()
                self.filled_count += missing_count
            elif strategy == MissingValueStrategy.BACKWARD_FILL:
                df[col] = df[col].bfill()
                self.filled_count += missing_count
        
        return df
    
    def _handle_outliers(self, df: pd.DataFrame) -> pd.DataFrame:
        """处理异常值"""
        strategy = self.config.outlier_strategy
        threshold = self.config.outlier_threshold
        method = self.config.outlier_method
        
        if strategy == OutlierStrategy.IGNORE:
            return df
        
        numeric_cols = df.select_dtypes(include=[np.number]).columns
        
        for col in numeric_cols:
            if method == "zscore":
                outlier_mask = self._detect_outliers_zscore(df[col], threshold)
            elif method == "iqr":
                outlier_mask = self._detect_outliers_iqr(df[col])
            else:
                outlier_mask = self._detect_outliers_zscore(df[col], threshold)
            
            outlier_count = outlier_mask.sum()
            if outlier_count == 0:
                continue
            
            if strategy == OutlierStrategy.DELETE:
                df = df[~outlier_mask]
            elif strategy == OutlierStrategy.CLIP:
                lower = df[col].quantile(0.01)
                upper = df[col].quantile(0.99)
                df[col] = df[col].clip(lower=lower, upper=upper)
            elif strategy == OutlierStrategy.MODIFY:
                median = df[col].median()
                df.loc[outlier_mask, col] = median
            
            logger.info(f"列 {col} 处理异常值: {outlier_count}")
        
        return df
    
    def _detect_outliers_zscore(self, series: pd.Series, threshold: float) -> pd.Series:
        """使用Z-score检测异常值"""
        z_scores = np.abs(stats.zscore(series.dropna()))
        mask = pd.Series(False, index=series.index)
        mask[series.dropna().index] = z_scores > threshold
        return mask
    
    def _detect_outliers_iqr(self, series: pd.Series) -> pd.Series:
        """使用IQR检测异常值"""
        q1 = series.quantile(0.25)
        q3 = series.quantile(0.75)
        iqr = q3 - q1
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr
        return (series < lower) | (series > upper)


class DataTransformer:
    """数据转换器"""
    
    def __init__(self, config: PreprocessConfig):
        self.config = config
        self.scalers: Dict[str, Any] = {}
    
    def normalize(self, df: pd.DataFrame, fit: bool = True) -> pd.DataFrame:
        """归一化数据"""
        norm_type = self.config.normalization_type
        
        if norm_type == NormalizationType.NONE:
            return df
        
        numeric_cols = df.select_dtypes(include=[np.number]).columns
        
        for col in numeric_cols:
            if fit:
                if norm_type == NormalizationType.MINMAX:
                    self.scalers[col] = {
                        "min": df[col].min(),
                        "max": df[col].max(),
                        "type": "minmax",
                    }
                elif norm_type == NormalizationType.STANDARD:
                    self.scalers[col] = {
                        "mean": df[col].mean(),
                        "std": df[col].std(),
                        "type": "standard",
                    }
                elif norm_type == NormalizationType.MAXABS:
                    self.scalers[col] = {
                        "maxabs": df[col].abs().max(),
                        "type": "maxabs",
                    }
                elif norm_type == NormalizationType.ROBUST:
                    self.scalers[col] = {
                        "median": df[col].median(),
                        "iqr": df[col].quantile(0.75) - df[col].quantile(0.25),
                        "type": "robust",
                    }
            
            df[col] = self._apply_normalization(df[col], self.scalers.get(col, {}))
        
        return df
    
    def _apply_normalization(self, series: pd.Series, scaler: Dict) -> pd.Series:
        """应用归一化"""
        if not scaler:
            return series
        
        scaler_type = scaler.get("type")
        
        if scaler_type == "minmax":
            min_val = scaler["min"]
            max_val = scaler["max"]
            if max_val != min_val:
                return (series - min_val) / (max_val - min_val)
            return series
        elif scaler_type == "standard":
            mean = scaler["mean"]
            std = scaler["std"]
            if std != 0:
                return (series - mean) / std
            return series
        elif scaler_type == "maxabs":
            maxabs = scaler["maxabs"]
            if maxabs != 0:
                return series / maxabs
            return series
        elif scaler_type == "robust":
            median = scaler["median"]
            iqr = scaler["iqr"]
            if iqr != 0:
                return (series - median) / iqr
            return series
        
        return series
    
    def inverse_normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        """逆归一化"""
        for col, scaler in self.scalers.items():
            if col not in df.columns:
                continue
            
            df[col] = self._apply_inverse_normalization(df[col], scaler)
        
        return df
    
    def _apply_inverse_normalization(self, series: pd.Series, scaler: Dict) -> pd.Series:
        """应用逆归一化"""
        scaler_type = scaler.get("type")
        
        if scaler_type == "minmax":
            min_val = scaler["min"]
            max_val = scaler["max"]
            return series * (max_val - min_val) + min_val
        elif scaler_type == "standard":
            mean = scaler["mean"]
            std = scaler["std"]
            return series * std + mean
        elif scaler_type == "maxabs":
            maxabs = scaler["maxabs"]
            return series * maxabs
        elif scaler_type == "robust":
            median = scaler["median"]
            iqr = scaler["iqr"]
            return series * iqr + median
        
        return series


class FeatureEngineer:
    """特征工程器"""
    
    def __init__(self, config: PreprocessConfig):
        self.config = config
        self.generated_features: List[str] = []
    
    def extract_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """提取特征"""
        datetime_col = self.config.datetime_column
        
        if datetime_col and datetime_col in df.columns:
            df = self._extract_time_features(df, datetime_col)
        
        if self.config.statistical_features:
            df = self._extract_statistical_features(df)
        
        return df
    
    def _extract_time_features(self, df: pd.DataFrame, datetime_col: str) -> pd.DataFrame:
        """提取时间特征"""
        dt_series = pd.to_datetime(df[datetime_col])
        
        features = self.config.feature_extraction
        
        if "hour" in features:
            df["hour"] = dt_series.dt.hour
            self.generated_features.append("hour")
        
        if "weekday" in features:
            df["weekday"] = dt_series.dt.weekday
            self.generated_features.append("weekday")
        
        if "month" in features:
            df["month"] = dt_series.dt.month
            self.generated_features.append("month")
        
        if "day" in features:
            df["day"] = dt_series.dt.day
            self.generated_features.append("day")
        
        if "is_weekend" in features:
            df["is_weekend"] = (dt_series.dt.weekday >= 5).astype(int)
            self.generated_features.append("is_weekend")
        
        if "season" in features:
            df["season"] = dt_series.dt.month.map(self._get_season)
            self.generated_features.append("season")
        
        if "hour_sin" in features:
            df["hour_sin"] = np.sin(2 * np.pi * dt_series.dt.hour / 24)
            df["hour_cos"] = np.cos(2 * np.pi * dt_series.dt.hour / 24)
            self.generated_features.extend(["hour_sin", "hour_cos"])
        
        if "weekday_sin" in features:
            df["weekday_sin"] = np.sin(2 * np.pi * dt_series.dt.weekday / 7)
            df["weekday_cos"] = np.cos(2 * np.pi * dt_series.dt.weekday / 7)
            self.generated_features.extend(["weekday_sin", "weekday_cos"])
        
        return df
    
    def _extract_statistical_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """提取统计特征"""
        window = self.config.rolling_window
        numeric_cols = df.select_dtypes(include=[np.number]).columns
        stat_features = self.config.statistical_features
        
        for col in numeric_cols:
            if col in self.generated_features:
                continue
            
            if "rolling_mean" in stat_features:
                new_col = f"{col}_rolling_mean"
                df[new_col] = df[col].rolling(window=window, min_periods=1).mean()
                self.generated_features.append(new_col)
            
            if "rolling_std" in stat_features:
                new_col = f"{col}_rolling_std"
                df[new_col] = df[col].rolling(window=window, min_periods=1).std()
                self.generated_features.append(new_col)
            
            if "rolling_min" in stat_features:
                new_col = f"{col}_rolling_min"
                df[new_col] = df[col].rolling(window=window, min_periods=1).min()
                self.generated_features.append(new_col)
            
            if "rolling_max" in stat_features:
                new_col = f"{col}_rolling_max"
                df[new_col] = df[col].rolling(window=window, min_periods=1).max()
                self.generated_features.append(new_col)
            
            if "diff" in stat_features:
                new_col = f"{col}_diff"
                df[new_col] = df[col].diff()
                self.generated_features.append(new_col)
            
            if "pct_change" in stat_features:
                new_col = f"{col}_pct_change"
                df[new_col] = df[col].pct_change()
                self.generated_features.append(new_col)
            
            if "lag_1" in stat_features:
                new_col = f"{col}_lag_1"
                df[new_col] = df[col].shift(1)
                self.generated_features.append(new_col)
            
            if "lag_24" in stat_features:
                new_col = f"{col}_lag_24"
                df[new_col] = df[col].shift(24)
                self.generated_features.append(new_col)
        
        return df
    
    def _get_season(self, month: int) -> int:
        """获取季节"""
        if month in [3, 4, 5]:
            return 1  # 春
        elif month in [6, 7, 8]:
            return 2  # 夏
        elif month in [9, 10, 11]:
            return 3  # 秋
        else:
            return 4  # 冬


class DataSplitter:
    """数据分割器"""
    
    def __init__(self, config: PreprocessConfig):
        self.config = config
    
    def split(
        self, 
        df: pd.DataFrame,
        target_columns: Optional[List[str]] = None,
    ) -> Tuple[pd.DataFrame, pd.DataFrame, Optional[pd.DataFrame], Optional[pd.DataFrame]]:
        """分割数据集
        返回: (X_train, X_test, y_train, y_test)
        """
        ratio = self.config.train_test_split_ratio
        strategy = self.config.split_strategy
        targets = target_columns or self.config.target_columns
        
        if strategy == "time":
            split_idx = int(len(df) * ratio)
            train_df = df.iloc[:split_idx]
            test_df = df.iloc[split_idx:]
        else:
            from sklearn.model_selection import train_test_split
            train_df, test_df = train_test_split(df, train_size=ratio, random_state=42)
        
        if targets:
            X_train = train_df.drop(columns=targets, errors='ignore')
            X_test = test_df.drop(columns=targets, errors='ignore')
            y_train = train_df[targets] if set(targets).issubset(train_df.columns) else None
            y_test = test_df[targets] if set(targets).issubset(test_df.columns) else None
            return X_train, X_test, y_train, y_test
        
        return train_df, test_df, None, None


def calculate_statistics(df: pd.DataFrame) -> List[DataStatistics]:
    """计算数据统计信息"""
    stats_list = []
    
    for col in df.columns:
        series = df[col]
        
        stat = DataStatistics(
            column_name=col,
            count=len(series),
            missing_count=int(series.isna().sum()),
            missing_ratio=float(series.isna().mean()),
            unique_count=int(series.nunique()),
        )
        
        if pd.api.types.is_numeric_dtype(series):
            stat.mean = float(series.mean()) if not series.isna().all() else None
            stat.std = float(series.std()) if not series.isna().all() else None
            stat.min = float(series.min()) if not series.isna().all() else None
            stat.max = float(series.max()) if not series.isna().all() else None
            stat.median = float(series.median()) if not series.isna().all() else None
            stat.q25 = float(series.quantile(0.25)) if not series.isna().all() else None
            stat.q75 = float(series.quantile(0.75)) if not series.isna().all() else None
            
            if not series.isna().all() and len(series.dropna()) > 0:
                z_scores = np.abs(stats.zscore(series.dropna()))
                stat.outlier_count = int((z_scores > 3).sum())
        
        stats_list.append(stat)
    
    return stats_list
