"""
云雾API模型定价配置
定价规则: 2积分=1元
预估基准: 实测 10k专利 = 5.23M输入 + 1.03M输出 tokens（提取阶段）
"""

YUNWU_MODELS_WITH_PRICING = [
    # ── 经济型 (< RMB3/10k) ─────────────────────────────────────────────────
    {
        "name": "gpt-4o-mini-2024-07-18",
        "display_name": "GPT-4o-mini",
        "api_endpoint": "openai",
        "input_price": 0.0450,   # 积分0.09/M ÷2
        "output_price": 0.1800,  # 积分0.36/M ÷2
        "estimated_total_10k": 0.42,   # 5.23×0.045 + 1.03×0.18
        "tier": "4-star",
        "description": "GPT-4o轻量版，成本极低但保持良好性能"
    },
    {
        "name": "gpt-5.4-nano-2026-03-17",
        "display_name": "GPT-5.4-nano",
        "api_endpoint": "openai",
        "input_price": 0.0600,   # 积分0.12/M ÷2
        "output_price": 0.3600,  # 积分0.72/M ÷2
        "estimated_total_10k": 0.68,   # 5.23×0.06 + 1.03×0.36
        "tier": "3-star",
        "description": "GPT-5.4超轻量版，成本极低"
    },
    {
        "name": "gemini-3.1-flash-lite-preview",
        "display_name": "Gemini 3.1 Flash Lite (DEFAULT)",
        "api_endpoint": "openai",
        "input_price": 0.1875,   # 积分0.375/M ÷2
        "output_price": 1.1250,  # 积分2.25/M ÷2
        "estimated_total_10k": 2.14,   # 5.23×0.1875 + 1.03×1.125（实测校准）
        "tier": "4-star",
        "description": "Google超快速轻量模型，极低延迟和成本"
    },
    {
        "name": "gpt-5.4-mini",
        "display_name": "GPT-5.4-mini",
        "api_endpoint": "openai",
        "input_price": 0.2250,   # 积分0.45/M ÷2
        "output_price": 1.3500,  # 积分2.70/M ÷2
        "estimated_total_10k": 2.57,   # 5.23×0.225 + 1.03×1.35
        "tier": "4-star",
        "description": "GPT-5.4轻量版，继承新一代模型的能力"
    },
    # ── 平衡型 (RMB3–15/10k) ────────────────────────────────────────────────
    {
        "name": "deepseek-v3.2",
        "display_name": "DeepSeek v3.2",
        "api_endpoint": "openai",
        "input_price": 0.6000,   # 积分1.20/M ÷2
        "output_price": 0.9000,  # 积分1.80/M ÷2
        "estimated_total_10k": 4.07,   # 5.23×0.60 + 1.03×0.90
        "tier": "4-star",
        "description": "DeepSeek最新版本，代码生成优异"
    },
    {
        "name": "qwen3.5-plus-2026-02-15",
        "display_name": "Qwen 3.5 Plus",
        "api_endpoint": "openai",
        "input_price": 0.4000,   # 积分0.80/M ÷2
        "output_price": 2.4000,  # 积分4.80/M ÷2
        "estimated_total_10k": 4.56,   # 5.23×0.40 + 1.03×2.40
        "tier": "4-star",
        "description": "通义千问增强版，性价比极高的中文模型"
    },
    {
        "name": "deepseek-chat",
        "display_name": "DeepSeek Chat",
        "api_endpoint": "openai",
        "input_price": 1.0000,   # 积分2.00/M ÷2
        "output_price": 1.5000,  # 积分3.00/M ÷2
        "estimated_total_10k": 6.78,   # 5.23×1.00 + 1.03×1.50
        "tier": "4-star",
        "description": "DeepSeek对话版本，技术问答稳定"
    },
    {
        "name": "qwen3.5-397b-a17b",
        "display_name": "Qwen 3.5 (397B)",
        "api_endpoint": "openai",
        "input_price": 0.6000,   # 积分1.20/M ÷2
        "output_price": 3.6000,  # 积分7.20/M ÷2
        "estimated_total_10k": 6.85,   # 5.23×0.60 + 1.03×3.60
        "tier": "5-star",
        "description": "阿里云通义千问超大规模模型，中文理解顶尖"
    },
    {
        "name": "gpt-4o-2024-11-20",
        "display_name": "GPT-4o (2024-11-20)",
        "api_endpoint": "openai",
        "input_price": 0.7500,   # 积分1.50/M ÷2
        "output_price": 3.0000,  # 积分6.00/M ÷2
        "estimated_total_10k": 7.01,   # 5.23×0.75 + 1.03×3.00
        "tier": "5-star",
        "description": "OpenAI多模态旗舰模型，平衡性能与成本"
    },
    {
        "name": "gpt-5.3-chat-latest",
        "display_name": "GPT-5.3-chat",
        "api_endpoint": "openai",
        "input_price": 0.5250,   # 积分1.05/M ÷2
        "output_price": 4.2000,  # 积分8.40/M ÷2
        "estimated_total_10k": 7.07,   # 5.23×0.525 + 1.03×4.20
        "tier": "4-star",
        "description": "GPT-5系列对话优化版本，响应速度快"
    },
    {
        "name": "gpt-5.4",
        "display_name": "GPT-5.4",
        "api_endpoint": "openai-response",
        "input_price": 0.7500,   # 积分1.50/M ÷2
        "output_price": 4.5000,  # 积分9.00/M ÷2
        "estimated_total_10k": 8.56,   # 5.23×0.75 + 1.03×4.50
        "tier": "5-star",
        "description": "OpenAI下一代旗舰模型，显著提升的推理能力"
    },
    {
        "name": "MiniMax-M2.7",
        "display_name": "MiniMax M2.7",
        "api_endpoint": "openai",
        "input_price": 1.0500,   # 积分2.10/M ÷2
        "output_price": 4.2000,  # 积分8.40/M ÷2
        "estimated_total_10k": 9.82,   # 5.23×1.05 + 1.03×4.20
        "tier": "4-star",
        "description": "MiniMax国产大模型，中文理解能力强"
    },
    # ── 旗舰型 (>= RMB15/10k) ───────────────────────────────────────────────
    {
        "name": "claude-sonnet-4-6",
        "display_name": "Claude Sonnet 4.6",
        "api_endpoint": "anthropic",
        "input_price": 1.5000,   # 积分3.00/M ÷2
        "output_price": 7.5000,  # 积分15.00/M ÷2
        "estimated_total_10k": 15.57,  # 5.23×1.50 + 1.03×7.50
        "tier": "5-star",
        "description": "Anthropic最强推理模型，顶级质量和准确性"
    },
    {
        "name": "gemini-3.1-pro-preview",
        "display_name": "Gemini 3.1 Pro",
        "api_endpoint": "openai",
        "input_price": 1.5000,   # 积分3.00/M ÷2
        "output_price": 9.0000,  # 积分18.00/M ÷2
        "estimated_total_10k": 17.12,  # 5.23×1.50 + 1.03×9.00
        "tier": "5-star",
        "description": "Google旗舰多模态模型，视觉理解顶尖"
    },
    {
        "name": "kimi-k2.5",
        "display_name": "Kimi K2.5",
        "api_endpoint": "openai",
        "input_price": 2.0000,   # 积分4.00/M ÷2
        "output_price": 10.500,  # 积分21.00/M ÷2
        "estimated_total_10k": 21.28,  # 5.23×2.00 + 1.03×10.50
        "tier": "4-star",
        "description": "Moonshot AI长文本模型，超长上下文"
    }
]

DEFAULT_MODEL = "gemini-3.1-flash-lite-preview"

# 按成本排序(从低到高) - 基于10k专利预估总成本 (正确计算值)
# 公式: input_M=24.8, output_M=11.9
MODELS_BY_COST = [
    "gpt-4o-mini-2024-07-18",          # ¥0.42  - 最便宜
    "gpt-5.4-nano-2026-03-17",         # ¥0.68
    "gemini-3.1-flash-lite-preview",   # ¥2.14
    "gpt-5.4-mini",                    # ¥2.57
    "deepseek-v3.2",                   # ¥4.07
    "qwen3.5-plus-2026-02-15",         # ¥4.56
    "deepseek-chat",                   # ¥6.78
    "qwen3.5-397b-a17b",               # ¥6.85
    "gpt-4o-2024-11-20",               # ¥7.01
    "gpt-5.3-chat-latest",             # ¥7.07
    "gpt-5.4",                         # ¥8.56
    "MiniMax-M2.7",                    # ¥9.82
    "claude-sonnet-4-6",               # ¥15.57 - 旗舰
    "gemini-3.1-pro-preview",          # ¥17.12 - 旗舰
    "kimi-k2.5",                       # ¥21.28 - 旗舰，最贵
]

# 按质量排序(从高到低)
MODELS_BY_QUALITY = [
    "claude-sonnet-4-6",               # 5-star - 最高质量
    "gemini-3.1-pro-preview",          # 5-star
    "gpt-5.4",                         # 5-star
    "qwen3.5-397b-a17b",               # 5-star
    "gpt-4o-2024-11-20",               # 5-star
    "kimi-k2.5",                       # 4-star (超长上下文)
    "MiniMax-M2.7",                    # 4-star
    "gpt-5.3-chat-latest",             # 4-star
    "deepseek-chat",                   # 4-star
    "deepseek-v3.2",                   # 4-star
    "qwen3.5-plus-2026-02-15",         # 4-star
    "gpt-5.4-mini",                    # 4-star
    "gemini-3.1-flash-lite-preview",   # 4-star
    "gpt-4o-mini-2024-07-18",          # 4-star
    "gpt-5.4-nano-2026-03-17",         # 3-star
]

# 推荐配置
RECOMMENDED_FOR_TASK = {
    "ultra_low_cost": {
        "model": "gpt-4o-mini-2024-07-18",
        "reason": "成本最低(¥0.42/10k专利)，适合超大规模处理和预算极度受限场景",
        "estimated_cost_10k": 0.42
    },
    "quick_test": {
        "model": "gemini-3.1-flash-lite-preview",
        "reason": "实测校准(¥2.14/10k专利)，速度最快，适合快速原型验证和日常运行",
        "estimated_cost_10k": 2.14
    },
    "balanced": {
        "model": "qwen3.5-plus-2026-02-15",
        "reason": "性价比最佳(¥4.56/10k专利)，中文优化，质量和成本完美平衡",
        "estimated_cost_10k": 4.56
    },
    "chinese_optimized": {
        "model": "qwen3.5-397b-a17b",
        "reason": "中文理解顶尖(397B参数)，专利分析最佳选择，成本适中(¥6.85/10k专利)",
        "estimated_cost_10k": 6.85
    },
    "quality_first": {
        "model": "claude-sonnet-4-6",
        "reason": "最高质量和准确性(¥15.57/10k专利)，适合关键任务和高精度要求场景",
        "estimated_cost_10k": 15.57
    },
    "next_gen": {
        "model": "gpt-5.4",
        "reason": "下一代旗舰模型(¥8.56/10k专利)，推理能力强，适合复杂任务",
        "estimated_cost_10k": 8.56
    },
    "long_context": {
        "model": "kimi-k2.5",
        "reason": "超长上下文支持(200k+ tokens)，适合需要大量上下文的场景",
        "estimated_cost_10k": 21.28
    },
    "code_tech": {
        "model": "deepseek-v3.2",
        "reason": "技术文档和代码理解优秀，国产开源，成本低(¥4.07/10k专利)",
        "estimated_cost_10k": 4.07
    }
}


def estimate_cost(model_name: str, num_patents: int):
    """
    估算处理成本
    """
    model = next((m for m in YUNWU_MODELS_WITH_PRICING if m["name"] == model_name), None)
    if not model:
        return None

    # 估算token使用量
    # 提取阶段: 每专利约500 tokens输入 + 200 tokens输出
    # 验证阶段: 每术语约300 tokens输入 + 150 tokens输出
    # 平均每专利提取6.6个术语
    input_tokens = num_patents * (500 + 6.6 * 300)  # 提取 + 验证输入
    output_tokens = num_patents * (200 + 6.6 * 150)  # 提取 + 验证输出

    input_cost = (input_tokens / 1_000_000) * model["input_price"]
    output_cost = (output_tokens / 1_000_000) * model["output_price"]
    total_cost = input_cost + output_cost

    return {
        "model": model_name,
        "display_name": model["display_name"],
        "num_patents": num_patents,
        "input_tokens": int(input_tokens),
        "output_tokens": int(output_tokens),
        "input_cost": round(input_cost, 4),
        "output_cost": round(output_cost, 4),
        "total_cost": round(total_cost, 2),
        "cost_per_patent": round(total_cost / num_patents, 4),
        "tier": model["tier"]
    }


def print_model_comparison_table():
    """打印模型对比表格"""
    print("\n" + "="*120)
    print("云雾API模型定价对比表 (官方定价)")
    print("="*120)
    print(f"{'模型名称':<35} {'输入价格':<12} {'输出价格':<12} {'10k专利':<12} {'等级':<8} {'描述'}")
    print("-"*120)

    for model in YUNWU_MODELS_WITH_PRICING:
        print(f"{model['display_name']:<35} "
              f"¥{model['input_price']:<11.4f} "
              f"¥{model['output_price']:<11.4f} "
              f"¥{model['estimated_total_10k']:<11.2f} "
              f"{model['tier']:<8} "
              f"{model['description'][:60]}")

    print("="*120)


if __name__ == "__main__":
    print("云雾API模型定价配置")
    print("="*80)

    print("\n数据来源: https://yunwu.ai/pricing")

    print(f"\n默认模型: {DEFAULT_MODEL}")

    print("\n" + "="*80)
    print("TOP 5 最低成本模型 (10k专利预估)")
    print("="*80)
    for i, model_name in enumerate(MODELS_BY_COST[:5], 1):
        model = next(m for m in YUNWU_MODELS_WITH_PRICING if m["name"] == model_name)
        print(f"\n{i}. {model['display_name']}")
        print(f"   输入: ¥{model['input_price']:.4f}/M tokens")
        print(f"   输出: ¥{model['output_price']:.4f}/M tokens")
        print(f"   10k专利预估: ¥{model['estimated_total_10k']:.2f}")
        print(f"   {model['description']}")

    print("\n" + "="*80)
    print("推荐配置 (不同使用场景)")
    print("="*80)
    for task, config in RECOMMENDED_FOR_TASK.items():
        print(f"\n【{task}】")
        print(f"  模型: {config['model']}")
        print(f"  成本: ¥{config['estimated_cost_10k']:.2f} (10k专利)")
        print(f"  理由: {config['reason']}")

    print("\n" + "="*80)
    print("成本估算示例 (不同规模)")
    print("="*80)

    test_models = [
        "gpt-4o-mini-2024-07-18",
        "qwen3.5-plus-2026-02-15",
        "claude-sonnet-4-6"
    ]

    for scale in [100, 1000, 10000]:
        print(f"\n处理 {scale} 个专利:")
        for model_name in test_models:
            cost = estimate_cost(model_name, scale)
            if cost:
                print(f"  {cost['display_name']:<30} "
                      f"总成本: ¥{cost['total_cost']:>8.2f}  "
                      f"单价: ¥{cost['cost_per_patent']:.4f}/专利")

    # 打印完整对比表
    print_model_comparison_table()
