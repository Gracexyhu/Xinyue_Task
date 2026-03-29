"""Data loading and preprocessing module for patent data."""

import pandas as pd
from typing import Iterator, List, Tuple
import logging

logger = logging.getLogger(__name__)


class PatentDataLoader:

    def __init__(self, file_path: str):
        self.file_path = file_path
        self.df: pd.DataFrame = None

    def load_parquet(self, limit: int = None) -> pd.DataFrame:
        logger.info(f"Loading parquet file: {self.file_path}")

        try:
            self.df = pd.read_parquet(self.file_path)
        except Exception as e:
            raise FileNotFoundError(f"Failed to load parquet file: {e}")

        column_mapping = {
            'application_num_sear': 'application_number',
            'title_sear': 'title',
            'abstract_ab': 'abstract'
        }

        if 'application_num_sear' in self.df.columns:
            self.df = self.df.rename(columns=column_mapping)
            logger.info("Renamed columns to standard names")

        # 验证列
        required_columns = ['application_number', 'title', 'abstract']
        missing_columns = [col for col in required_columns if col not in self.df.columns]

        if missing_columns:
            raise ValueError(f"Missing required columns: {missing_columns}. Available: {self.df.columns.tolist()}")

        # 加限制
        if limit:
            self.df = self.df.head(limit)
            logger.info(f"Limited to {limit} records for testing")

        logger.info(f"Loaded {len(self.df)} patents")
        logger.info(f"Columns: {self.df.columns.tolist()}")

        return self.df

    def preprocess_abstracts(self) -> pd.DataFrame:
        if self.df is None:
            raise ValueError("Data not loaded. Call load_parquet() first.")

        logger.info("Preprocessing abstracts...")

        # 移除空摘要
        initial_count = len(self.df)
        self.df = self.df[self.df['abstract'].notna()]
        removed = initial_count - len(self.df)

        if removed > 0:
            logger.warning(f"Removed {removed} patents with null abstracts")

        # 清理白底
        self.df['abstract'] = self.df['abstract'].str.strip()

        # 清理空摘要
        self.df = self.df[self.df['abstract'].str.len() > 0]

        logger.info(f"Preprocessing complete. {len(self.df)} patents remaining")

        return self.df

    def create_batches(self, batch_size: int = 50) -> Iterator[pd.DataFrame]:
        if self.df is None:
            raise ValueError("Data not loaded. Call load_parquet() first.")

        total_batches = (len(self.df) + batch_size - 1) // batch_size
        logger.info(f"Creating {total_batches} batches of size {batch_size}")

        for i in range(0, len(self.df), batch_size):
            batch = self.df.iloc[i:i + batch_size]
            yield batch

    def get_patent_data(self) -> List[Tuple[str, str, str]]:
        if self.df is None:
            raise ValueError("Data not loaded. Call load_parquet() first.")

        return list(self.df[['application_number', 'title', 'abstract']].itertuples(index=False, name=None))
