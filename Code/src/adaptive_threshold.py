"""
自适应阈值系统

根据术语类别、LLM置信度和外部来源验证结果动态调整验证阈值。
"""

from typing import Dict, Optional
import logging

logger = logging.getLogger(__name__)


# ============================================================================
# 类别特定阈值配置（基于验证难度分析）
# ============================================================================

CATEGORY_THRESHOLDS = {
    # 算法类（较低阈值 - 新兴算法难以在外部源验证）
    '算法': 0.45,
    'algorithm': 0.45,
    '机器学习': 0.45,
    '深度学习': 0.45,
    '神经网络': 0.45,

    # 材料类（标准阈值 - 材料科学文献丰富）
    '材料': 0.50,
    'material': 0.50,
    '合金': 0.50,
    '复合材料': 0.50,
    '高分子': 0.50,

    # 设备类（标准阈值 - 物理设备易于验证）
    '设备': 0.50,
    'equipment': 0.50,
    '装置': 0.50,
    '仪器': 0.50,

    # 工艺类（略低阈值 - 工艺变体多样）
    '工艺': 0.48,
    'process': 0.48,
    '方法': 0.48,
    '技术': 0.48,

    # 标准类（较高阈值 - 必须是官方标准）
    '标准': 0.55,
    'standard': 0.55,
    '规范': 0.55,
    '协议': 0.55,

    # 概念类（较低阈值 - 理论概念难以验证）
    '概念': 0.42,
    'concept': 0.42,
    '理论': 0.42,
    '模型': 0.42,

    # 信号处理类（标准阈值）
    '信号处理': 0.50,
    '图像处理': 0.50,
    '数据处理': 0.50,

    # 统计学类（标准阈值 - 统计方法文献丰富）
    '统计学': 0.50,
    'statistics': 0.50,

    # 人工智能类（略低阈值 - 快速发展领域）
    '人工智能': 0.47,
    'artificial intelligence': 0.47,
    'AI': 0.47,

    # 电子工程类（标准阈值）
    '电子工程': 0.50,
    '电路': 0.50,
    '芯片': 0.50,

    # 默认阈值
    'default': 0.50
}


# ============================================================================
# 自适应阈值计算器
# ============================================================================

class AdaptiveThresholdCalculator:
    """
    Adaptive threshold calculator for term verification.

    根据术语特征动态调整验证阈值，提升系统性能。
    """

    def __init__(
        self,
        base_threshold: float = 0.45,  # 降低基础阈值: 0.50 -> 0.45
        min_threshold: float = 0.35,
        max_threshold: float = 0.65,
        high_confidence_bonus: float = 0.05,
        low_confidence_penalty: float = 0.05,
        multi_source_bonus: float = 0.05
    ):
        """
        Initialize adaptive threshold calculator.

        Args:
            base_threshold: 基础阈值（默认0.50）
            min_threshold: 最小阈值（防止过度宽松，默认0.35）
            max_threshold: 最大阈值（防止过度严格，默认0.65）
            high_confidence_bonus: 高置信度奖励（默认0.05）
            low_confidence_penalty: 低置信度惩罚（默认0.05）
            multi_source_bonus: 多源验证奖励（默认0.05）
        """
        self.base_threshold = base_threshold
        self.min_threshold = min_threshold
        self.max_threshold = max_threshold
        self.high_confidence_bonus = high_confidence_bonus
        self.low_confidence_penalty = low_confidence_penalty
        self.multi_source_bonus = multi_source_bonus

        # 统计信息
        self.stats = {
            'total_calculations': 0,
            'category_adjustments': 0,
            'confidence_adjustments': 0,
            'source_adjustments': 0,
            'avg_threshold': 0.0
        }

    def calculate_threshold(
        self,
        term: str,
        category: Optional[str] = None,
        subcategory: Optional[str] = None,
        llm_confidence: float = 0.0,
        wipo_verified: bool = False,
        china_verified: bool = False,
        scholar_verified: bool = False
    ) -> float:
        """
        Calculate adaptive threshold for a term.

        Args:
            term: 术语
            category: 主要类别
            subcategory: 子类别
            llm_confidence: LLM置信度（0-1）
            wipo_verified: WIPO是否验证通过
            china_verified: 中国标准是否验证通过
            scholar_verified: Semantic Scholar是否验证通过

        Returns:
            Adaptive threshold value (0-1)
        """
        self.stats['total_calculations'] += 1

        # Step 1: 获取类别基础阈值
        threshold = self._get_category_threshold(category, subcategory)

        # Step 2: 基于LLM置信度调整
        threshold = self._adjust_by_confidence(threshold, llm_confidence)

        # Step 3: 基于外部源验证调整
        threshold = self._adjust_by_sources(
            threshold,
            wipo_verified,
            china_verified,
            scholar_verified
        )

        # Step 4: 限制在合理范围内
        threshold = max(self.min_threshold, min(self.max_threshold, threshold))

        # 更新统计
        self.stats['avg_threshold'] = (
            (self.stats['avg_threshold'] * (self.stats['total_calculations'] - 1) + threshold)
            / self.stats['total_calculations']
        )

        logger.debug(f"Adaptive threshold for '{term}': {threshold:.3f} "
                    f"(category: {category}, llm_conf: {llm_confidence:.3f})")

        return threshold

    def _get_category_threshold(
        self,
        category: Optional[str],
        subcategory: Optional[str]
    ) -> float:
        """Get base threshold from category."""
        if not category:
            return self.base_threshold

        # 尝试匹配主类别
        category_lower = category.lower()
        for key, threshold in CATEGORY_THRESHOLDS.items():
            if key.lower() in category_lower or category_lower in key.lower():
                self.stats['category_adjustments'] += 1
                logger.debug(f"Category match: {category} -> threshold {threshold}")
                return threshold

        # 尝试匹配子类别
        if subcategory:
            subcategory_lower = subcategory.lower()
            for key, threshold in CATEGORY_THRESHOLDS.items():
                if key.lower() in subcategory_lower or subcategory_lower in key.lower():
                    self.stats['category_adjustments'] += 1
                    logger.debug(f"Subcategory match: {subcategory} -> threshold {threshold}")
                    return threshold

        # 默认阈值
        return CATEGORY_THRESHOLDS['default']

    def _adjust_by_confidence(self, threshold: float, llm_confidence: float) -> float:
        """Adjust threshold based on LLM confidence."""
        if llm_confidence >= 0.75:
            # 高置信度 -> 降低阈值（更容易通过）
            adjusted = threshold - self.high_confidence_bonus
            self.stats['confidence_adjustments'] += 1
            logger.debug(f"High confidence bonus: {threshold:.3f} -> {adjusted:.3f}")
            return adjusted

        elif llm_confidence < 0.60:
            # 低置信度 -> 提高阈值（更难通过）
            adjusted = threshold + self.low_confidence_penalty
            self.stats['confidence_adjustments'] += 1
            logger.debug(f"Low confidence penalty: {threshold:.3f} -> {adjusted:.3f}")
            return adjusted

        return threshold

    def _adjust_by_sources(
        self,
        threshold: float,
        wipo_verified: bool,
        china_verified: bool,
        scholar_verified: bool
    ) -> float:
        """Adjust threshold based on external source verification."""
        verified_sources = sum([wipo_verified, china_verified, scholar_verified])

        if verified_sources >= 2:
            # 多源验证 -> 降低阈值（更容易通过）
            adjusted = threshold - self.multi_source_bonus
            self.stats['source_adjustments'] += 1
            logger.debug(f"Multi-source bonus ({verified_sources} sources): "
                        f"{threshold:.3f} -> {adjusted:.3f}")
            return adjusted

        return threshold

    def get_statistics(self) -> Dict:
        """Get calculator statistics."""
        return {
            'total_calculations': self.stats['total_calculations'],
            'category_adjustments': self.stats['category_adjustments'],
            'confidence_adjustments': self.stats['confidence_adjustments'],
            'source_adjustments': self.stats['source_adjustments'],
            'avg_threshold': self.stats['avg_threshold'],
            'category_adjustment_rate': (
                self.stats['category_adjustments'] / max(self.stats['total_calculations'], 1)
            ),
            'confidence_adjustment_rate': (
                self.stats['confidence_adjustments'] / max(self.stats['total_calculations'], 1)
            ),
            'source_adjustment_rate': (
                self.stats['source_adjustments'] / max(self.stats['total_calculations'], 1)
            )
        }

    def print_statistics(self):
        """打印统计信息"""
        stats = self.get_statistics()

        print("\n" + "="*80)
        print("自适应阈值统计")
        print("="*80)
        print(f"总计算次数: {stats['total_calculations']}")
        print(f"类别调整: {stats['category_adjustments']} "
              f"({stats['category_adjustment_rate']*100:.1f}%)")
        print(f"置信度调整: {stats['confidence_adjustments']} "
              f"({stats['confidence_adjustment_rate']*100:.1f}%)")
        print(f"来源调整: {stats['source_adjustments']} "
              f"({stats['source_adjustment_rate']*100:.1f}%)")
        print(f"平均阈值: {stats['avg_threshold']:.3f}")
        print("="*80)


# ============================================================================
# 便捷函数
# ============================================================================

def calculate_adaptive_threshold(
    term: str,
    category: Optional[str] = None,
    subcategory: Optional[str] = None,
    llm_confidence: float = 0.0,
    wipo_verified: bool = False,
    china_verified: bool = False,
    scholar_verified: bool = False
) -> float:
    """
    Convenience function for calculating adaptive threshold.

    使用默认参数的快速计算函数。
    """
    calculator = AdaptiveThresholdCalculator()
    return calculator.calculate_threshold(
        term=term,
        category=category,
        subcategory=subcategory,
        llm_confidence=llm_confidence,
        wipo_verified=wipo_verified,
        china_verified=china_verified,
        scholar_verified=scholar_verified
    )
