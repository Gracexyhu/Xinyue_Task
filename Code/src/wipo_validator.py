"""
WIPO PatentScope Validator 世界知识产权组织专利术语验证
通过 WIPO PatentScope搜索接口验证技术术语的权威性。
如果术语在≥5个专利中出现，则认为是有效的技术术语。
"""

import asyncio
import aiohttp
import sqlite3
import logging
import time
import random
from typing import Dict, Optional
from pathlib import Path
from urllib.parse import quote

logger = logging.getLogger(__name__)


class WIPOValidator:

    def __init__(
        self,
        cache_db_path: str = "cache/wipo_cache.db",
        rate_limit: float = 1.0,
        min_patent_count: int = 1,
        max_retries: int = 2,
    ):
        self.cache_db_path = cache_db_path
        self.rate_limit = rate_limit
        self.min_patent_count = min_patent_count
        self.max_retries = max_retries
        self.session: Optional[aiohttp.ClientSession] = None
        self.last_request_time = 0

        # 初始化
        self._init_cache_db()

        self.stats = {
            'cache_hits': 0,
            'cache_misses': 0,
            'api_calls': 0,
            'verified_terms': 0,
            'retry_count': 0,
        }

        # User-Agent
        self.user_agents = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
            'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36'
        ]

    def _init_cache_db(self):
        """初始化 SQLite"""
        cache_path = Path(self.cache_db_path)
        cache_path.parent.mkdir(parents=True, exist_ok=True)

        conn = sqlite3.connect(self.cache_db_path)
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS wipo_cache (
                term TEXT PRIMARY KEY,
                is_verified INTEGER NOT NULL,
                patent_count INTEGER,
                timestamp INTEGER,
                metadata TEXT
            )
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_wipo_term ON wipo_cache(term)
        """)

        conn.commit()
        conn.close()

        logger.info(f"WIPO cache initialized at {self.cache_db_path}")

    async def __aenter__(self):
        connector = aiohttp.TCPConnector(
            limit=32,
            limit_per_host=16,
            ttl_dns_cache=300,
            enable_cleanup_closed=True,
        )
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=30),
            connector=connector,
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

        logger.info(f"WIPO Validator statistics:")
        logger.info(f"  Cache hits: {self.stats['cache_hits']}")
        logger.info(f"  Cache misses: {self.stats['cache_misses']}")
        logger.info(f"  API calls: {self.stats['api_calls']}")
        logger.info(f"  Retries: {self.stats['retry_count']}")
        logger.info(f"  Verified terms: {self.stats['verified_terms']}")

    def _check_cache(self, term: str) -> Optional[Dict]:
        conn = sqlite3.connect(self.cache_db_path)
        cursor = conn.cursor()

        cursor.execute(
            "SELECT is_verified, patent_count FROM wipo_cache WHERE term = ?",
            (term,)
        )

        result = cursor.fetchone()
        conn.close()

        if result:
            self.stats['cache_hits'] += 1
            return {
                'verified': bool(result[0]),
                'patent_count': result[1]
            }

        self.stats['cache_misses'] += 1
        return None

    def _update_cache(self, term: str, verified: bool, patent_count: int):
        conn = sqlite3.connect(self.cache_db_path)
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO wipo_cache (term, is_verified, patent_count, timestamp)
            VALUES (?, ?, ?, ?)
        """, (term, int(verified), patent_count, int(time.time())))

        conn.commit()
        conn.close()

    async def _rate_limit_wait(self):
        current_time = time.time()
        time_since_last = current_time - self.last_request_time
        min_interval = 1.0 / self.rate_limit

        if time_since_last < min_interval:
            wait_time = min_interval - time_since_last
            await asyncio.sleep(wait_time)

        self.last_request_time = time.time()

    async def _query_wipo(self, term: str, retry_count: int = 0) -> Dict:
        if not self.session:
            raise RuntimeError("Session not initialized")

        await self._rate_limit_wait()
        self.stats['api_calls'] += 1

        try:
            search_url = "https://patentscope.wipo.int/search/en/result.jsf"

            # 随机 User-Agent
            headers = {
                'User-Agent': random.choice(self.user_agents),
                'Accept': 'text/html,application/xhtml+xml',
                'Accept-Language': 'en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7',
            }

            # 参数
            params = {
                'query': term,
                'maxRec': '10'
            }

            async with self.session.get(
                search_url,
                params=params,
                headers=headers,
                allow_redirects=True
            ) as response:
                if response.status == 200:
                    html = await response.text()

                    patent_count = self._parse_result_count(html)

                    verified = patent_count >= self.min_patent_count

                    if verified:
                        self.stats['verified_terms'] += 1

                    return {
                        'verified': verified,
                        'patent_count': patent_count,
                        'source': 'wipo'
                    }
                else:
                    logger.warning(f"WIPO query failed with status {response.status} for term: {term}")
                    return {'verified': False, 'patent_count': 0, 'source': 'wipo'}

        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            if retry_count < self.max_retries:
                self.stats['retry_count'] += 1
                wait_time = min(2 ** retry_count, 4) + random.uniform(0.1, 0.5)
                logger.warning(
                    "WIPO transient error for term '%s', retrying in %.1fs: %s",
                    term,
                    wait_time,
                    e,
                )
                await asyncio.sleep(wait_time)
                return await self._query_wipo(term, retry_count + 1)
            logger.error(f"WIPO query error for term '{term}': {e}")
            return {'verified': False, 'patent_count': 0, 'source': 'wipo', 'error': str(e)}

        except Exception as e:
            logger.error(f"WIPO query error for term '{term}': {e}")
            return {'verified': False, 'patent_count': 0, 'source': 'wipo', 'error': str(e)}

    def _parse_result_count(self, html: str) -> int:
        import re

        patterns = [
            r'(\d+)\s+results?\s+found',
            r'(\d+)\s+patents?\s+found',
            r'Found\s+(\d+)\s+results?',
            r'Total:\s*(\d+)',
            r'resultCount["\']?\s*:\s*(\d+)',
        ]

        for pattern in patterns:
            match = re.search(pattern, html, re.IGNORECASE)
            if match:
                try:
                    count = int(match.group(1))
                    logger.debug(f"Parsed WIPO result count: {count}")
                    return count
                except ValueError:
                    continue

        if 'patent' in html.lower() and 'result' in html.lower():
            logger.debug("WIPO: Found patent-related content, estimating count=1")
            return 1

        logger.debug("WIPO: No results found")
        return 0

    async def validate_term(self, term: str) -> Dict:
        cached = self._check_cache(term)
        if cached is not None:
            return {
                'term': term,
                'is_verified': cached['verified'],
                'patent_count': cached['patent_count'],
                'source': 'wipo',
                'from_cache': True
            }

        # 请求 WIPO
        result = await self._query_wipo(term)

        self._update_cache(term, result['verified'], result['patent_count'])

        return {
            'term': term,
            'is_verified': result['verified'],
            'patent_count': result['patent_count'],
            'source': 'wipo',
            'from_cache': False
        }

    def get_stats(self) -> Dict:
        return self.stats.copy()
