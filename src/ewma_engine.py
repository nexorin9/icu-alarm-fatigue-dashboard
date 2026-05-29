"""
ICU Alarm Fatigue Dashboard - EWMA Control Chart Engine
EWMA（指数加权移动平均）控制图算法，用于建立报警率正常波动基线
"""

import math
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass


@dataclass
class EWMAResult:
    """EWMA 计算结果"""
    bed_id: str
    timestamp: str
    ewma_value: float
    ucl: float  # Upper Control Limit
    lcl: float  # Lower Control Limit
    is_out_of_control: bool
    raw_value: float  # 原始报警率


class EWMA:
    """EWMA 控制图引擎"""

    def __init__(self, lambda_: float = 0.3, sigma_multiplier: float = 3.0):
        """
        初始化 EWMA 引擎

        Args:
            lambda_: 衰减因子 (0 < lambda <= 1)，越小对历史数据越敏感
                     常用值: 0.2-0.3
            sigma_multiplier: 控制限倍数 (默认 3σ)
        """
        if not 0 < lambda_ <= 1:
            raise ValueError("lambda 必须在 (0, 1] 范围内")
        self.lambda_ = lambda_
        self.sigma_multiplier = sigma_multiplier
        self._ewma_history: Dict[str, List[float]] = {}  # 按床位存储 EWMA 历史
        self._variance_history: Dict[str, List[float]] = {}  # 按床位存储方差历史

    def calculate_ewma(
        self,
        bed_id: str,
        values: List[float],
        timestamps: Optional[List[str]] = None
    ) -> List[EWMAResult]:
        """
        计算 EWMA 控制图

        Args:
            bed_id: 床位 ID
            values: 时间序列值（报警率/报警次数）
            timestamps: 对应时间戳列表

        Returns:
            List[EWMAResult]: 每时间点的 EWMA 计算结果
        """
        if not values:
            return []

        n = len(values)
        results = []

        # 初始化
        if bed_id not in self._ewma_history:
            self._ewma_history[bed_id] = []
            self._variance_history[bed_id] = []

        ewma_history = self._ewma_history[bed_id]
        variance_history = self._variance_history[bed_id]

        # 初始值：用前几个值的均值作为启动值
        if not ewma_history:
            # 使用前 3-5 个值的均值作为初始 EWMA
            init_len = min(5, n)
            initial_ewma = sum(values[:init_len]) / init_len
            initial_variance = sum((v - initial_ewma) ** 2 for v in values[:init_len]) / init_len
            ewma_history.append(initial_ewma)
            variance_history.append(initial_variance)

        current_ewma = ewma_history[-1]
        current_variance = variance_history[-1]

        for i, value in enumerate(values):
            # EWMA 递推公式: S_t = lambda * x_t + (1 - lambda) * S_{t-1}
            new_ewma = self.lambda_ * value + (1 - self.lambda_) * current_ewma

            # 方差递推
            # Var(S_t) = lambda * (2 - lambda) * Var(x_t) + (1 - lambda)^2 * Var(S_{t-1})
            # 但简化起见，用递归方差估计
            new_variance = (
                self.lambda_ * (value - current_ewma) ** 2 / (1 - (1 - self.lambda_) ** 2)
                + (1 - self.lambda_) ** 2 * current_variance
            )

            # 控制限计算 (3σ 原则)
            sigma = math.sqrt(current_variance) if current_variance > 0 else 1.0
            ucl = current_ewma + self.sigma_multiplier * sigma * math.sqrt(
                self.lambda_ / (2 - self.lambda_)
            )
            lcl = current_ewma - self.sigma_multiplier * sigma * math.sqrt(
                self.lambda_ / (2 - self.lambda_)
            )

            is_out_of_control = value > ucl or value < lcl

            timestamp = timestamps[i] if timestamps else f"t{i}"

            results.append(EWMAResult(
                bed_id=bed_id,
                timestamp=timestamp,
                ewma_value=new_ewma,
                ucl=ucl,
                lcl=lcl,
                is_out_of_control=is_out_of_control,
                raw_value=value
            ))

            # 更新状态
            current_ewma = new_ewma
            current_variance = new_variance
            ewma_history.append(new_ewma)
            variance_history.append(new_variance)

        return results

    def compute_control_limits(
        self,
        bed_id: str,
        baseline_values: List[float]
    ) -> Dict[str, float]:
        """
        基于基线数据计算控制限

        Args:
            bed_id: 床位 ID
            baseline_values: 基线数据（无报警或正常状态下的数据）

        Returns:
            Dict: {ucl, lcl, center_line, sigma}
        """
        if not baseline_values:
            raise ValueError("基线数据不能为空")

        mean = sum(baseline_values) / len(baseline_values)
        variance = sum((v - mean) ** 2 for v in baseline_values) / len(baseline_values)
        sigma = math.sqrt(variance)

        # EWMA 控制限公式
        # UCL = center + L * sigma * sqrt(lambda / (2 - lambda))
        # 其中 L = sigma_multiplier (默认 3)
        factor = math.sqrt(self.lambda_ / (2 - self.lambda_))
        ucl = mean + self.sigma_multiplier * sigma * factor
        lcl = mean - self.sigma_multiplier * sigma * factor

        return {
            'ucl': ucl,
            'lcl': lcl,
            'center_line': mean,
            'sigma': sigma,
            'factor': factor
        }

    def detect_out_of_control(
        self,
        bed_id: str,
        values: List[float],
        timestamps: Optional[List[str]] = None
    ) -> List[EWMAResult]:
        """
        检测超出控制限的点

        Returns:
            List[EWMAResult]: 仅包含超出控制限的记录
        """
        all_results = self.calculate_ewma(bed_id, values, timestamps)
        return [r for r in all_results if r.is_out_of_control]

    def get_ewma_series(
        self,
        bed_id: str
    ) -> Tuple[List[float], List[float], List[float]]:
        """
        获取指定床位的 EWMA 历史序列

        Returns:
            (ewma_values, ucl_values, lcl_values)
        """
        # 简化版本：返回空列表（实际应用中可以从 history 重建）
        return [], [], []

    def reset(self, bed_id: Optional[str] = None):
        """
        重置 EWMA 历史

        Args:
            bed_id: 如果指定，只重置该床位；否则重置所有
        """
        if bed_id:
            if bed_id in self._ewma_history:
                self._ewma_history[bed_id] = []
                self._variance_history[bed_id] = []
        else:
            self._ewma_history.clear()
            self._variance_history.clear()


def calculate_alarm_rate_by_hour(
    records: List[Dict[str, Any]],
    bed_id: str
) -> List[float]:
    """
    计算指定床位每小时的报警率（用于 EWMA 输入）

    Args:
        records: 报警记录列表
        bed_id: 床位 ID

    Returns:
        每小时报警次数列表
    """
    from collections import defaultdict

    # 按小时聚合
    hourly_counts = defaultdict(int)
    for record in records:
        if record.get('bed_id') == bed_id:
            ts = record.get('timestamp')
            if ts:
                # 提取小时作为 key
                hour_key = ts[:13]  # "2026-05-27T12"
                hourly_counts[hour_key] += 1

    # 转换为有序列表
    sorted_hours = sorted(hourly_counts.keys())
    return [hourly_counts[h] for h in sorted_hours], sorted_hours


def main():
    """测试 EWMA 引擎"""
    import sys
    import os
    sys.path.insert(0, os.path.dirname(__file__))

    from data_loader import DataLoader

    # 加载数据
    csv_path = os.path.join(os.path.dirname(__file__), '..', 'data', 'icu_alarms_sample.csv')
    print(f"读取数据: {csv_path}")

    loader = DataLoader(csv_path)
    records = loader.load_csv()

    # 转换为字典列表
    record_dicts = [r.to_dict() for r in records]

    # 初始化 EWMA 引擎
    ewma = EWMA(lambda_=0.3, sigma_multiplier=3.0)

    # 获取所有床位
    beds = loader.get_beds()
    print(f"\n床位列表: {beds}")

    # 对每个床位计算 EWMA
    for bed in beds[:3]:  # 只展示前 3 个床位
        print(f"\n{'='*60}")
        print(f"床位: {bed}")
        print('='*60)

        # 计算每小时报警率
        hourly_values, timestamps = calculate_alarm_rate_by_hour(record_dicts, bed)
        if not hourly_values:
            print("  无数据")
            continue

        print(f"  数据点数: {len(hourly_values)}")
        print(f"  值范围: {min(hourly_values):.1f} - {max(hourly_values):.1f}")

        # 计算 EWMA
        results = ewma.calculate_ewma(bed, hourly_values, timestamps)

        # 显示最后 5 个结果
        print(f"\n  最近 5 个 EWMA 结果:")
        for r in results[-5:]:
            status = "⚠️ 超限" if r.is_out_of_control else "✓"
            print(f"    {r.timestamp}: EWMA={r.ewma_value:.2f}, "
                  f"UCL={r.ucl:.2f}, LCL={r.lcl:.2f} {status}")

        # 检测超限点
        out_of_control = ewma.detect_out_of_control(bed, hourly_values, timestamps)
        print(f"\n  超限次数: {len(out_of_control)}")

    # 测试控制限计算
    print(f"\n{'='*60}")
    print("控制限计算测试")
    print('='*60)

    # 使用前 20 个点作为基线
    baseline = hourly_values[:20] if len(hourly_values) >= 20 else hourly_values
    limits = ewma.compute_control_limits(bed, baseline)
    print(f"  床位 {bed} 控制限:")
    print(f"    UCL: {limits['ucl']:.2f}")
    print(f"    Center: {limits['center_line']:.2f}")
    print(f"    LCL: {limits['lcl']:.2f}")
    print(f"    Sigma: {limits['sigma']:.2f}")


if __name__ == '__main__':
    main()