# 中国专利技术术语提取与交叉验证

本项目用于从中国专利数据中抽取关键技术术语，并结合外部权威来源进行交叉验证。当前输入为 `parquet` 文件，字段包含申请号、标题和摘要；当前实现面向 `10,000` 条中文专利样本。

## 任务目标

1. 从专利标题与摘要中提取技术相关术语。
2. 对提取结果进行交叉验证，优先结合 LLM 判断与 WIPO PatentScope 检索结果。
3. 输出逐专利结果文件，以及可复现的完整代码。

## 方法概述

提取阶段采用批量 LLM 抽取。每次请求同时处理多条专利，以提高吞吐；模型接收标题和摘要，并按结构化 JSON 返回每条专利对应的术语列表。提示词对“技术术语”和“专利套话/泛词”做了明确区分，以减少空泛词和模板化表述进入结果。

验证阶段分两步进行。第一步使用 LLM 对术语是否属于真实技术术语、所属类别和置信度进行判断；第二步使用 WIPO PatentScope 进行补充检索验证。最终结果结合多源信号与自适应阈值进行汇总。

## 输入文件

- `test_10K.parquet`

程序会自动识别并映射以下字段：

- `application_num_sear` → `application_number`
- `title_sear` → `title`
- `abstract_ab` → `abstract`

## 运行方式

安装依赖：

```bash
pip install -r requirements.txt
```

启动主程序：

```bash
python run_full_10k.py
```

程序启动后会依次提示：

- 选择模型
- 选择处理范围
- 是否启用验证
- 验证比例

## 输出文件

默认输出目录为：

```text
results/
```

主要输出包括：

- `results.xlsx`：逐专利提取结果与统计摘要
- `results.json`：整体统计信息与术语验证详情
- `patent_terms.parquet`：逐专利结构化结果，适合后续数据分析
- `patent_terms.csv`：逐专利结果的通用表格版本

其中，`patent_terms.parquet/csv` 的核心字段包括：

- `application_number`
- `title`
- `abstract`
- `extracted_terms`
- `extracted_terms_text`
- `extracted_terms_count`
- `verified_terms`
- `verified_terms_text`
- `verified_terms_count`

## 结果解释

程序结束时会显示两类提取统计：

- `有术语专利`：至少提取到 1 个术语的专利数
- `空术语专利`：本轮提取结果为空的专利数

这两个数字之和等于处理的专利总数。出现空术语并不意味着该条专利未被处理，而是表示在当前规则下没有抽取到满足条件的技术术语。

## 关于 WIPO 验证日志

运行过程中，个别术语可能出现类似以下日志：

```text
WIPO query error for term '供电电路': Cannot connect to host patentscope.wipo.int:443 ssl:default [None]
WIPO query error for term '三维片上系统': Cannot write to closing transport
```

这类信息通常来自外部网络连接波动、远端站点限流或连接被提前关闭，不会中断主程序。当前实现会将该次 WIPO 查询记为失败，并继续处理其他术语。其影响主要体现在：

- 个别术语可能拿不到 WIPO 补充验证
- 该术语更依赖 LLM 验证结果
- 不会影响提取阶段本身，也不会导致整批专利终止

## 代码结构

- [run_full_10k.py](/C:/Users/HUAWEI/Desktop/TASK/run_full_10k.py)：主程序入口
- [src/extractor.py](/C:/Users/HUAWEI/Desktop/TASK/src/extractor.py)：术语提取
- [src/enhanced_llm_validator.py](/C:/Users/HUAWEI/Desktop/TASK/src/enhanced_llm_validator.py)：LLM 验证
- [src/wipo_validator.py](/C:/Users/HUAWEI/Desktop/TASK/src/wipo_validator.py)：WIPO 检索验证
- [src/excel_writer.py](/C:/Users/HUAWEI/Desktop/TASK/src/excel_writer.py)：Excel 输出
- [src/data_loader.py](/C:/Users/HUAWEI/Desktop/TASK/src/data_loader.py)：数据加载与预处理

## 备注

本项目当前重点是保证：

- 提取速度适合 `10,000` 条专利批处理
- 输出结果可以直接进入后续统计分析
- 运行过程中保留较清晰的进度与结果摘要

如需进一步扩展，可在此基础上继续增加术语规范化、来源对齐或人工抽样评估模块。
