"""
Wikipedia 验证器，使用 SQLite 缓存
"""

import asyncio
import aiohttp
import sqlite3
import logging
import time
from typing import List, Dict, Optional, Set
from pathlib import Path
from tqdm.asyncio import tqdm_asyncio

from .config import Config

logger = logging.getLogger(__name__)


class WikipediaValidator:

    def __init__(self, config: Config):

        self.config = config
        self.semaphore = asyncio.Semaphore(config.validation_max_concurrent)
        self.session: Optional[aiohttp.ClientSession] = None

        self._init_cache_db()

        self.cache_hits = 0
        self.cache_misses = 0
        self.api_calls = 0

    def _init_cache_db(self):
        cache_path = Path(self.config.cache_db_path)
        cache_path.parent.mkdir(parents=True, exist_ok=True)

        conn = sqlite3.connect(self.config.cache_db_path)
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS term_cache (
                term TEXT PRIMARY KEY,
                is_verified INTEGER NOT NULL,
                source TEXT,
                timestamp INTEGER,
                page_id INTEGER,
                page_title TEXT
            )
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_term ON term_cache(term)
        """)

        conn.commit()
        conn.close()

        logger.info(f"Cache database initialized at {self.config.cache_db_path}")

    async def __aenter__(self):
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=30)
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

        total_queries = self.cache_hits + self.cache_misses
        if total_queries > 0:
            hit_rate = (self.cache_hits / total_queries) * 100
            logger.info(f"Cache statistics: {self.cache_hits} hits, {self.cache_misses} misses ({hit_rate:.1f}% hit rate)")
            logger.info(f"API calls made: {self.api_calls}")

    def _check_cache(self, term: str) -> Optional[Dict]:
        """
        检查term是不是存在了
        """
        conn = sqlite3.connect(self.config.cache_db_path)
        cursor = conn.cursor()

        cursor.execute(
            "SELECT is_verified, source, page_id, page_title FROM term_cache WHERE term = ?",
            (term,)
        )

        result = cursor.fetchone()
        conn.close()

        if result:
            self.cache_hits += 1
            return {
                'exists': bool(result[0]),
                'source': result[1],
                'page_id': result[2],
                'page_title': result[3]
            }

        self.cache_misses += 1
        return None

    def _update_cache(self, term: str, exists: bool, source: str, page_id: Optional[int] = None, page_title: Optional[str] = None):

        conn = sqlite3.connect(self.config.cache_db_path)
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO term_cache (term, is_verified, source, timestamp, page_id, page_title)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (term, int(exists), source, int(time.time()), page_id, page_title))

        conn.commit()
        conn.close()

    async def _query_wikipedia_api(self, term: str) -> Dict:
        if not self.session:
            raise RuntimeError("Session not initialized. Use async context manager.")

        async with self.semaphore:
            self.api_calls += 1

            try:
                params = {
                    'action': 'query',
                    'titles': term,
                    'format': 'json',
                    'formatversion': '2'
                }

                async with self.session.get(
                    self.config.wikipedia_api_url,
                    params=params
                ) as response:
                    if response.status == 200:
                        data = await response.json()

                        pages = data.get('query', {}).get('pages', [])

                        if pages and len(pages) > 0:
                            page = pages[0]

                            if 'missing' not in page:
                                return {
                                    'exists': True,
                                    'source': 'zh.wikipedia',
                                    'page_id': page.get('pageid'),
                                    'page_title': page.get('title')
                                }

                        return {'exists': False, 'source': 'zh.wikipedia'}

                    else:
                        logger.warning(f"Wikipedia API error {response.status} for term: {term}")
                        return {'exists': False, 'source': 'zh.wikipedia'}

            except Exception as e:
                logger.error(f"Failed to query Wikipedia for term '{term}': {e}")
                return {'exists': False, 'source': 'zh.wikipedia'}

    async def _query_wikidata_api(self, term: str) -> Dict:
        if not self.session:
            raise RuntimeError("Session not initialized. Use async context manager.")

        async with self.semaphore:
            self.api_calls += 1

            try:
                params = {
                    'action': 'wbsearchentities',
                    'search': term,
                    'language': 'zh',
                    'format': 'json',
                    'limit': 1
                }

                async with self.session.get(
                    self.config.wikidata_api_url,
                    params=params
                ) as response:
                    if response.status == 200:
                        data = await response.json()

                        search_results = data.get('search', [])

                        if search_results and len(search_results) > 0:
                            entity = search_results[0]
                            return {
                                'exists': True,
                                'source': 'wikidata',
                                'page_id': entity.get('id'),
                                'page_title': entity.get('label')
                            }

                        return {'exists': False, 'source': 'wikidata'}

                    else:
                        logger.warning(f"Wikidata API error {response.status} for term: {term}")
                        return {'exists': False, 'source': 'wikidata'}

            except Exception as e:
                logger.error(f"Failed to query Wikidata for term '{term}': {e}")
                return {'exists': False, 'source': 'wikidata'}

    async def validate_term(self, term: str) -> Dict:
        cached = self._check_cache(term)
        if cached is not None:
            return {
                'term': term,
                'is_verified': cached['exists'],
                'verification_source': cached['source'],
                'wikipedia_page_id': cached['page_id'],
                'wikipedia_page_title': cached['page_title'],
                'from_cache': True
            }

        result = await self._query_wikipedia_api(term)

        if not result['exists'] and self.config.enable_wikidata_fallback:
            result = await self._query_wikidata_api(term)

        self._update_cache(
            term,
            result['exists'],
            result['source'],
            result.get('page_id'),
            result.get('page_title')
        )

        return {
            'term': term,
            'is_verified': result['exists'],
            'verification_source': result['source'],
            'wikipedia_page_id': result.get('page_id'),
            'wikipedia_page_title': result.get('page_title'),
            'from_cache': False
        }

    async def validate_terms(self, terms: List[str]) -> List[Dict]:

        unique_terms = list(dict.fromkeys(terms))

        tasks = [self.validate_term(term) for term in unique_terms]
        results = await tqdm_asyncio.gather(*tasks, desc="Validating terms")

        return results

    def get_cache_stats(self) -> Dict:

        conn = sqlite3.connect(self.config.cache_db_path)
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) FROM term_cache")
        total_cached = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM term_cache WHERE is_verified = 1")
        verified_cached = cursor.fetchone()[0]

        conn.close()

        total_queries = self.cache_hits + self.cache_misses
        hit_rate = (self.cache_hits / total_queries * 100) if total_queries > 0 else 0

        return {
            'total_cached_terms': total_cached,
            'verified_cached_terms': verified_cached,
            'cache_hits': self.cache_hits,
            'cache_misses': self.cache_misses,
            'cache_hit_rate': hit_rate,
            'api_calls_made': self.api_calls
        }
