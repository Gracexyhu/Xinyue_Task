"""
专利术语提取流水线配置
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Config:
    """配置"""

    # API 设置
    api_key: str
    api_base_url: str = "https://api.cloudapi.com/v1"
    model: str = "gpt-4o-mini"
    max_concurrent: int = 10
    api_timeout: int = 60

    # Extraction
    batch_size: int = 50
    patents_per_request: int = 8
    max_chars_per_request: int = 2800
    progress_batch_size: int = 200
    max_terms_per_patent: int = 8
    min_term_length: int = 2
    max_retries: int = 3

    # Validation
    cache_db_path: str = "cache/wiki_cache.db"
    enable_wikidata_fallback: bool = True
    wikipedia_api_url: str = "https://zh.wikipedia.org/w/api.php"
    wikidata_api_url: str = "https://www.wikidata.org/w/api.php"
    validation_max_concurrent: int = 10

    # Output
    output_format: str = "json"
    save_intermediate: bool = True
    verbose: bool = True

    def __post_init__(self):
        if not self.api_key:
            raise ValueError("API key is required")
        if self.batch_size < 1:
            raise ValueError("Batch size must be at least 1")
        if self.max_concurrent < 1:
            raise ValueError("Max concurrent requests must be at least 1")
        if self.patents_per_request < 1:
            raise ValueError("Patents per request must be at least 1")
        if self.max_chars_per_request < 200:
            raise ValueError("Max chars per request must be at least 200")
        if self.progress_batch_size < 1:
            raise ValueError("Progress batch size must be at least 1")


def create_default_config(api_key: str) -> Config:
    return Config(api_key=api_key)
