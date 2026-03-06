"""
能效诊断规则引擎 - 基于拓扑物理约束
"""

from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from app.modules.efficiency_diagnosis.schemas import (
    DiagnosisProblem, SeverityLevel, ProblemCategory, PhysicalConstraint
)
from app.common.utils import generate_id


@dataclass
class DiagnosisRule:
    """诊断规则"""
    rule_id: str
    name: str
    category: ProblemCategory
    description: str
    check_func: str  # 检查函数名
    severity: SeverityLevel
    threshold: Dict[str, Any]
    affected_equipment: List[str]
    cop_impact_factor: float  # 对COP影响系数


class PhysicalConstraints:
    """物理约束定义 - 基于制冷机房拓扑"""
    
    # 温度约束
    CHILLED_WATER_SUPPLY_TEMP_RANGE = (5.0, 12.0)  # 冷冻水供水温度范围
    CHILLED_WATER_RETURN_TEMP_RANGE = (10.0, 18.0)  # 冷冻水回水温度范围
    CHILLED_WATER_DELTA_T_MIN = 3.0  # 冷冻水最小温差
    CHILLED_WATER_DELTA_T_MAX = 8.0  # 冷冻水最大温差
    
    COOLING_WATER_SUPPLY_TEMP_RANGE = (20.0, 38.0)  # 冷却水供水温度范围
    COOLING_WATER_RETURN_TEMP_RANGE = (25.0, 42.0)  # 冷却水回水温度范围
    COOLING_WATER_DELTA_T_MIN = 3.0  # 冷却水最小温差
    COOLING_WATER_DELTA_T_MAX = 8.0  # 冷却水最大温差
    COOLING_WATER_APPROACH_MAX = 5.0  # 冷却塔逼近度上限
    
    # COP约束
    SYSTEM_COP_MIN = 2.5  # 系统COP下限
    SYSTEM_COP_OPTIMAL = 4.5  # 系统COP最优值
    CHILLER_COP_MIN = 4.0  # 冷机COP下限
    CHILLER_COP_OPTIMAL = 5.5  # 冷机COP最优值
    
    # 负载约束
    CHILLER_LOAD_MIN = 30  # 冷机最低负载率%
    CHILLER_LOAD_OPTIMAL_MIN = 50  # 冷机最优负载下限%
    CHILLER_LOAD_OPTIMAL_MAX = 85  # 冷机最优负载上限%
    CHILLER_LOAD_MAX = 100  # 冷机最大负载率%
    
    # 压力约束
    PRESSURE_DIFF_MIN = 50  # 最小压差kPa
    PRESSURE_DIFF_MAX = 200  # 最大压差kPa
    
    # 设备运行约束
    PUMP_FREQ_MIN = 25  # 水泵最低频率Hz
    PUMP_FREQ_MAX = 50  # 水泵最大频率Hz
    TOWER_FREQ_MIN = 15  # 冷却塔最低频率Hz
    TOWER_FREQ_MAX = 50  # 冷却塔最大频率Hz


class DiagnosisRuleEngine:
    """诊断规则引擎"""
    
    def __init__(self):
        self.rules = self._init_rules()
        self.constraints = PhysicalConstraints()
    
    def _init_rules(self) -> List[DiagnosisRule]:
        """初始化诊断规则"""
        return [
            # COP相关规则
            DiagnosisRule(
                rule_id="R001",
                name="系统COP过低",
                category=ProblemCategory.LOW_COP,
                description="系统COP低于正常运行水平,能效较差",
                check_func="check_low_system_cop",
                severity=SeverityLevel.WARNING,
                threshold={"min_cop": 2.5, "warning_cop": 3.5},
                affected_equipment=["chiller", "pump", "tower"],
                cop_impact_factor=1.0
            ),
            DiagnosisRule(
                rule_id="R002",
                name="冷机COP异常低",
                category=ProblemCategory.EQUIPMENT_INEFFICIENT,
                description="冷水机组COP显著低于标称值",
                check_func="check_low_chiller_cop",
                severity=SeverityLevel.CRITICAL,
                threshold={"min_cop": 4.0, "warning_cop": 4.5},
                affected_equipment=["chiller"],
                cop_impact_factor=0.8
            ),
            
            # 温度相关规则
            DiagnosisRule(
                rule_id="R003",
                name="冷冻水供水温度偏高",
                category=ProblemCategory.TEMP_ABNORMAL,
                description="冷冻水供水温度高于设定值,制冷效果受影响",
                check_func="check_high_supply_temp",
                severity=SeverityLevel.WARNING,
                threshold={"max_temp": 10.0, "setpoint_deviation": 2.0},
                affected_equipment=["chiller"],
                cop_impact_factor=0.3
            ),
            DiagnosisRule(
                rule_id="R004",
                name="冷冻水温差过小",
                category=ProblemCategory.TEMP_ABNORMAL,
                description="冷冻水供回水温差过小,可能存在大流量小温差问题",
                check_func="check_small_delta_t",
                severity=SeverityLevel.WARNING,
                threshold={"min_delta_t": 3.0},
                affected_equipment=["pump", "valve"],
                cop_impact_factor=0.4
            ),
            DiagnosisRule(
                rule_id="R005",
                name="冷却水温度过高",
                category=ProblemCategory.TEMP_ABNORMAL,
                description="冷却水回水温度过高,冷机冷凝压力升高",
                check_func="check_high_cooling_water_temp",
                severity=SeverityLevel.WARNING,
                threshold={"max_temp": 35.0},
                affected_equipment=["cooling_tower"],
                cop_impact_factor=0.5
            ),
            DiagnosisRule(
                rule_id="R006",
                name="冷却塔逼近度过大",
                category=ProblemCategory.EQUIPMENT_INEFFICIENT,
                description="冷却塔出水温度与湿球温度差值过大",
                check_func="check_cooling_tower_approach",
                severity=SeverityLevel.WARNING,
                threshold={"max_approach": 5.0},
                affected_equipment=["cooling_tower"],
                cop_impact_factor=0.3
            ),
            
            # 负载相关规则
            DiagnosisRule(
                rule_id="R007",
                name="冷机低负载运行",
                category=ProblemCategory.EQUIPMENT_INEFFICIENT,
                description="冷水机组负载率过低,运行效率下降",
                check_func="check_low_chiller_load",
                severity=SeverityLevel.WARNING,
                threshold={"min_load": 30, "warning_load": 50},
                affected_equipment=["chiller"],
                cop_impact_factor=0.6
            ),
            DiagnosisRule(
                rule_id="R008",
                name="冷机负载不均衡",
                category=ProblemCategory.LOAD_IMBALANCE,
                description="多台冷机之间负载分配不均匀",
                check_func="check_load_imbalance",
                severity=SeverityLevel.INFO,
                threshold={"max_deviation": 20},
                affected_equipment=["chiller"],
                cop_impact_factor=0.2
            ),
            
            # 控制相关规则
            DiagnosisRule(
                rule_id="R009",
                name="出水温度设定值偏差",
                category=ProblemCategory.CONTROL_DEVIATION,
                description="实际出水温度与设定值偏差过大",
                check_func="check_setpoint_deviation",
                severity=SeverityLevel.INFO,
                threshold={"max_deviation": 1.0},
                affected_equipment=["chiller"],
                cop_impact_factor=0.2
            ),
            DiagnosisRule(
                rule_id="R010",
                name="压差设定不合理",
                category=ProblemCategory.CONTROL_DEVIATION,
                description="冷冻水泵压差设定可能过高或过低",
                check_func="check_pressure_diff",
                severity=SeverityLevel.INFO,
                threshold={"min_diff": 50, "max_diff": 200},
                affected_equipment=["pump"],
                cop_impact_factor=0.15
            ),
            
            # 能耗相关规则
            DiagnosisRule(
                rule_id="R011",
                name="水泵能耗占比过高",
                category=ProblemCategory.HIGH_ENERGY,
                description="水泵能耗占系统总能耗比例过高",
                check_func="check_pump_energy_ratio",
                severity=SeverityLevel.WARNING,
                threshold={"max_ratio": 0.25},
                affected_equipment=["pump"],
                cop_impact_factor=0.3
            ),
            DiagnosisRule(
                rule_id="R012",
                name="冷却塔能耗过高",
                category=ProblemCategory.HIGH_ENERGY,
                description="冷却塔风机能耗占比过高",
                check_func="check_tower_energy_ratio",
                severity=SeverityLevel.INFO,
                threshold={"max_ratio": 0.08},
                affected_equipment=["cooling_tower"],
                cop_impact_factor=0.1
            ),
        ]
    
    def diagnose(self, data: List[Dict[str, Any]], cop_results: List[Dict[str, Any]] = None) -> List[DiagnosisProblem]:
        """
        执行诊断分析
        
        Args:
            data: 原始数据或清洗后的数据
            cop_results: COP计算结果(可选)
        
        Returns:
            诊断问题列表
        """
        problems = []
        
        if not data:
            return problems
        
        # 执行各项检查
        problems.extend(self._check_cop_issues(data, cop_results))
        problems.extend(self._check_temperature_issues(data))
        problems.extend(self._check_load_issues(data))
        problems.extend(self._check_control_issues(data))
        problems.extend(self._check_energy_issues(data, cop_results))
        
        return problems
    
    def _check_cop_issues(self, data: List[Dict], cop_results: List[Dict] = None) -> List[DiagnosisProblem]:
        """检查COP相关问题"""
        problems = []
        
        # 获取COP数据
        cop_values = []
        chiller_cop_values = []
        timestamps = []
        
        if cop_results:
            for r in cop_results:
                if isinstance(r, dict):
                    cop_values.append(r.get("system_cop", 0))
                    chiller_cop_values.append(r.get("chiller_cop", 0))
                    timestamps.append(r.get("timestamp", ""))
                else:
                    cop_values.append(r.system_cop)
                    chiller_cop_values.append(r.chiller_cop)
                    timestamps.append(r.timestamp)
        else:
            for row in data:
                if "system_cop" in row:
                    cop_values.append(row["system_cop"])
                    chiller_cop_values.append(row.get("chiller_cop", 0))
                    timestamps.append(row.get("timestamp", ""))
        
        if not cop_values:
            return problems
        
        # 检查系统COP过低
        low_cop_records = [(i, v) for i, v in enumerate(cop_values) if v < 3.0 and v > 0]
        if low_cop_records:
            avg_low_cop = sum(v for _, v in low_cop_records) / len(low_cop_records)
            duration = len(low_cop_records) * 5  # 假设5分钟间隔
            
            problems.append(DiagnosisProblem(
                problem_id=generate_id("prob"),
                category=ProblemCategory.LOW_COP,
                severity=SeverityLevel.CRITICAL if avg_low_cop < 2.5 else SeverityLevel.WARNING,
                title="系统COP过低",
                description=f"系统COP平均值为{avg_low_cop:.2f}，低于正常水平(>3.0)，存在{len(low_cop_records)}条低效运行记录",
                affected_equipment=["CHLR01", "CHLR02", "CHLR03", "CHLR04"],
                affected_parameters=["system_cop"],
                current_value=avg_low_cop,
                expected_range="3.0 - 6.0",
                duration_minutes=duration,
                first_occurrence=timestamps[low_cop_records[0][0]] if timestamps else None,
                last_occurrence=timestamps[low_cop_records[-1][0]] if timestamps else None,
                occurrence_count=len(low_cop_records),
                energy_loss_kwh=self._estimate_energy_loss(low_cop_records, 3.5),
                cop_impact=3.5 - avg_low_cop
            ))
        
        # 检查冷机COP问题
        low_chiller_cop = [(i, v) for i, v in enumerate(chiller_cop_values) if v < 4.5 and v > 0]
        if low_chiller_cop and len(low_chiller_cop) > len(cop_values) * 0.1:
            avg_chiller_cop = sum(v for _, v in low_chiller_cop) / len(low_chiller_cop)
            problems.append(DiagnosisProblem(
                problem_id=generate_id("prob"),
                category=ProblemCategory.EQUIPMENT_INEFFICIENT,
                severity=SeverityLevel.WARNING,
                title="冷机COP效率偏低",
                description=f"冷水机组COP平均{avg_chiller_cop:.2f}，低于设计值(>5.0)，可能存在换热效率下降",
                affected_equipment=["CHLR01", "CHLR02", "CHLR03", "CHLR04"],
                affected_parameters=["chiller_cop"],
                current_value=avg_chiller_cop,
                expected_range="5.0 - 7.0",
                duration_minutes=len(low_chiller_cop) * 5,
                occurrence_count=len(low_chiller_cop),
                cop_impact=0.5
            ))
        
        return problems
    
    def _check_temperature_issues(self, data: List[Dict]) -> List[DiagnosisProblem]:
        """检查温度相关问题"""
        problems = []
        
        # 检查冷冻水供水温度
        supply_temps = [row.get("Sys_L_CHWS_Temp1") or row.get("Sys_M_CHWS_Temp1") for row in data]
        supply_temps = [t for t in supply_temps if t is not None and isinstance(t, (int, float))]
        
        if supply_temps:
            high_temp_count = sum(1 for t in supply_temps if t > 10.0)
            if high_temp_count > len(supply_temps) * 0.1:
                avg_high = sum(t for t in supply_temps if t > 10.0) / max(high_temp_count, 1)
                problems.append(DiagnosisProblem(
                    problem_id=generate_id("prob"),
                    category=ProblemCategory.TEMP_ABNORMAL,
                    severity=SeverityLevel.WARNING,
                    title="冷冻水供水温度偏高",
                    description=f"冷冻水供水温度平均{avg_high:.1f}°C，高于正常范围(7-9°C)，影响末端制冷效果",
                    affected_equipment=["CHLR01", "CHLR02", "CHLR03", "CHLR04"],
                    affected_parameters=["Sys_L_CHWS_Temp1", "Sys_M_CHWS_Temp1"],
                    current_value=avg_high,
                    expected_range="7.0 - 9.0°C",
                    duration_minutes=high_temp_count * 5,
                    occurrence_count=high_temp_count,
                    cop_impact=0.3
                ))
        
        # 检查冷冻水温差
        delta_temps = []
        for row in data:
            supply = row.get("Sys_L_CHWS_Temp1") or row.get("Sys_M_CHWS_Temp1")
            return_t = row.get("Sys_L_CHWR_Temp1") or row.get("Sys_M_CHWR_Temp1")
            if supply and return_t and isinstance(supply, (int, float)) and isinstance(return_t, (int, float)):
                delta_temps.append(return_t - supply)
        
        if delta_temps:
            small_delta_count = sum(1 for d in delta_temps if d < 3.0 and d > 0)
            if small_delta_count > len(delta_temps) * 0.15:
                avg_delta = sum(d for d in delta_temps if d < 3.0 and d > 0) / max(small_delta_count, 1)
                problems.append(DiagnosisProblem(
                    problem_id=generate_id("prob"),
                    category=ProblemCategory.TEMP_ABNORMAL,
                    severity=SeverityLevel.WARNING,
                    title="冷冻水温差过小(大流量小温差)",
                    description=f"冷冻水供回水温差仅{avg_delta:.1f}°C，低于正常值(4-6°C)，水泵能耗浪费",
                    affected_equipment=["CHWP01", "CHWP02", "CHWP03", "CHWP04"],
                    affected_parameters=["Sys_L_CHW_TempDiff1", "Sys_M_CHW_TempDiff1"],
                    current_value=avg_delta,
                    expected_range="4.0 - 6.0°C",
                    duration_minutes=small_delta_count * 5,
                    occurrence_count=small_delta_count,
                    cop_impact=0.4
                ))
        
        # 检查冷却水温度
        cw_temps = [row.get("Sys_CW_ReturnTemp") for row in data]
        cw_temps = [t for t in cw_temps if t is not None and isinstance(t, (int, float))]
        
        if cw_temps:
            high_cw_count = sum(1 for t in cw_temps if t > 35.0)
            if high_cw_count > len(cw_temps) * 0.1:
                avg_cw = sum(t for t in cw_temps if t > 35.0) / max(high_cw_count, 1)
                problems.append(DiagnosisProblem(
                    problem_id=generate_id("prob"),
                    category=ProblemCategory.TEMP_ABNORMAL,
                    severity=SeverityLevel.WARNING,
                    title="冷却水温度过高",
                    description=f"冷却水回水温度{avg_cw:.1f}°C过高，冷机冷凝压力升高，COP下降",
                    affected_equipment=["CT01", "CT02", "CT03", "CT04", "CT05", "CT06", "CT07", "CT08"],
                    affected_parameters=["Sys_CW_ReturnTemp"],
                    current_value=avg_cw,
                    expected_range="28.0 - 33.0°C",
                    duration_minutes=high_cw_count * 5,
                    occurrence_count=high_cw_count,
                    cop_impact=0.5
                ))
        
        return problems
    
    def _check_load_issues(self, data: List[Dict]) -> List[DiagnosisProblem]:
        """检查负载相关问题"""
        problems = []
        
        # 检查冷机负载率
        load_fields = ["Equip_L_CH1_LoadRate", "Equip_L_CH2_LoadRate", 
                       "Equip_M_CH3_LoadRate", "Equip_M_CH4_LoadRate"]
        
        all_loads = []
        low_load_records = []
        
        for i, row in enumerate(data):
            loads = [row.get(f) for f in load_fields if row.get(f) is not None and isinstance(row.get(f), (int, float)) and row.get(f) > 0]
            if loads:
                all_loads.extend(loads)
                for load in loads:
                    if load < 40:
                        low_load_records.append((i, load))
        
        if low_load_records and len(low_load_records) > len(all_loads) * 0.1:
            avg_low_load = sum(l for _, l in low_load_records) / len(low_load_records)
            problems.append(DiagnosisProblem(
                problem_id=generate_id("prob"),
                category=ProblemCategory.EQUIPMENT_INEFFICIENT,
                severity=SeverityLevel.WARNING,
                title="冷机低负载运行",
                description=f"冷机平均负载率仅{avg_low_load:.1f}%，低于最佳效率区间(50-85%)，建议减少运行台数",
                affected_equipment=["CHLR01", "CHLR02", "CHLR03", "CHLR04"],
                affected_parameters=load_fields,
                current_value=avg_low_load,
                expected_range="50% - 85%",
                duration_minutes=len(set(i for i, _ in low_load_records)) * 5,
                occurrence_count=len(low_load_records),
                cop_impact=0.5
            ))
        
        # 检查负载不均衡
        load_imbalance_count = 0
        for row in data:
            loads = [row.get(f) for f in load_fields if row.get(f) is not None and isinstance(row.get(f), (int, float)) and row.get(f) > 10]
            if len(loads) >= 2:
                max_load, min_load = max(loads), min(loads)
                if max_load - min_load > 25:
                    load_imbalance_count += 1
        
        if load_imbalance_count > len(data) * 0.1:
            problems.append(DiagnosisProblem(
                problem_id=generate_id("prob"),
                category=ProblemCategory.LOAD_IMBALANCE,
                severity=SeverityLevel.INFO,
                title="冷机负载分配不均衡",
                description=f"存在{load_imbalance_count}条记录显示冷机间负载差异超过25%，可调整优先级",
                affected_equipment=["CHLR01", "CHLR02", "CHLR03", "CHLR04"],
                affected_parameters=load_fields,
                duration_minutes=load_imbalance_count * 5,
                occurrence_count=load_imbalance_count,
                cop_impact=0.15
            ))
        
        return problems
    
    def _check_control_issues(self, data: List[Dict]) -> List[DiagnosisProblem]:
        """检查控制相关问题"""
        problems = []
        
        # 检查出水温度设定偏差
        setpoint_deviations = []
        for row in data:
            actual = row.get("Equip_CH1_ChillOutTemp") or row.get("Equip_CH2_ChillOutTemp")
            setpoint = row.get("Ctrl_CH1_OutletTempSet") or row.get("Ctrl_CH2_OutletTempSet")
            if actual and setpoint and isinstance(actual, (int, float)) and isinstance(setpoint, (int, float)):
                deviation = abs(actual - setpoint)
                if deviation > 1.5:
                    setpoint_deviations.append(deviation)
        
        if setpoint_deviations and len(setpoint_deviations) > len(data) * 0.05:
            avg_dev = sum(setpoint_deviations) / len(setpoint_deviations)
            problems.append(DiagnosisProblem(
                problem_id=generate_id("prob"),
                category=ProblemCategory.CONTROL_DEVIATION,
                severity=SeverityLevel.INFO,
                title="出水温度控制偏差",
                description=f"冷机出水温度与设定值偏差平均{avg_dev:.1f}°C，控制精度待提升",
                affected_equipment=["CHLR01", "CHLR02", "CHLR03", "CHLR04"],
                affected_parameters=["Equip_CH1_ChillOutTemp", "Ctrl_CH1_OutletTempSet"],
                current_value=avg_dev,
                expected_range="< 1.0°C",
                occurrence_count=len(setpoint_deviations),
                cop_impact=0.1
            ))
        
        return problems
    
    def _check_energy_issues(self, data: List[Dict], cop_results: List[Dict] = None) -> List[DiagnosisProblem]:
        """检查能耗相关问题"""
        problems = []
        
        if not cop_results:
            return problems
        
        # 检查水泵能耗占比
        high_pump_ratio_count = 0
        for r in cop_results:
            if isinstance(r, dict):
                total = r.get("total_power", 0)
                chilled_pump = r.get("chilled_pump_power", 0)
                cooling_pump = r.get("cooling_pump_power", 0)
            else:
                total = r.total_power
                chilled_pump = getattr(r, "chilled_pump_power", 0)
                cooling_pump = getattr(r, "cooling_pump_power", 0)
            
            if total > 0:
                pump_ratio = (chilled_pump + cooling_pump) / total
                if pump_ratio > 0.25:
                    high_pump_ratio_count += 1
        
        if high_pump_ratio_count > len(cop_results) * 0.1:
            problems.append(DiagnosisProblem(
                problem_id=generate_id("prob"),
                category=ProblemCategory.HIGH_ENERGY,
                severity=SeverityLevel.WARNING,
                title="水泵能耗占比过高",
                description=f"水泵能耗占系统总能耗超过25%的记录有{high_pump_ratio_count}条，可优化水泵运行策略",
                affected_equipment=["CHWP01", "CHWP02", "CHWP03", "CHWP04", "CWP01", "CWP02", "CWP03", "CWP04"],
                affected_parameters=["pump_power"],
                expected_range="< 25%",
                occurrence_count=high_pump_ratio_count,
                cop_impact=0.25
            ))
        
        return problems
    
    def _estimate_energy_loss(self, low_cop_records: List[Tuple[int, float]], target_cop: float) -> float:
        """估算能耗损失"""
        total_loss = 0
        for _, cop in low_cop_records:
            if cop > 0:
                # 假设每条记录5分钟，平均功率500kW
                power = 500
                time_hours = 5 / 60
                actual_energy = power * time_hours
                optimal_energy = actual_energy * cop / target_cop
                total_loss += actual_energy - optimal_energy
        return round(total_loss, 2)
