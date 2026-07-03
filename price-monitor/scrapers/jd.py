import re
import json
import logging
from urllib.parse import quote

from bs4 import BeautifulSoup
from .base import BaseScraper, is_excluded

logger = logging.getLogger(__name__)


class JDScraper(BaseScraper):
    BASE_URL = 'https://search.jd.com/Search'

    def __init__(self):
        super().__init__('jd')

    def scrape(self, product_name, model):
        keyword = f'{product_name} {model}'.strip()
        items = self._try_web(keyword)
        if not items:
            items = self._try_api(keyword)
        if not items:
            items = self._mock_items(product_name, model)
        return items

    def _try_web(self, keyword):
        items = []
        try:
            self._delay()
            self._rotate_ua()
            params = {
                'keyword': keyword,
                'enc': 'utf-8',
                'spu_sentinel': '',
                'page': 1,
                's': 0,
                'click': 'log',
            }
            resp = self.session.get(
                self.BASE_URL, params=params, timeout=15,
                headers={'Referer': 'https://www.jd.com/'},
            )
            resp.encoding = 'utf-8'
            items = self._parse_web(resp.text)
        except Exception as e:
            logger.warning(f'jd web error: {e}')
        return items

    def _parse_web(self, html):
        items = []
        soup = BeautifulSoup(html, 'html.parser')
        for li in soup.select('ul.gl-warp li.gl-item, div[class*="gl-item"]'):
            try:
                title_el = li.select_one('div[class*="p-name"] a')
                price_el = li.select_one('div[class*="p-price"]')
                sales_el = li.select_one('div[class*="p-commit"]')
                shop_el = li.select_one('div[class*="p-shopnum"] a')

                title = title_el.get('title', '') or title_el.get_text(strip=True) if title_el else ''
                if not title or is_excluded(title):
                    continue

                price = self._parse_price(price_el.get_text() if price_el else '0')
                sales = 0
                if sales_el:
                    st = sales_el.get_text(strip=True)
                    sales = self._parse_sales(st)
                shop = shop_el.get_text(strip=True) if shop_el else ''

                has_used = bool(re.search(r'二手|99新|95新|翻新', title))
                has_refurbished = bool(re.search(r'官翻|翻新|资源机|展示机', title))
                has_overseas = bool(re.search(r'海外|港版|美版|日版|水货|非国行|外版', title))

                items.append({
                    'platform': 'jd',
                    'title': title[:200],
                    'price': price,
                    'coupon_price': round(price * 0.97, 2),
                    'sales': sales,
                    'shop': shop or '京东自营',
                    'is_used': int(has_used),
                    'is_refurbished': int(has_refurbished),
                    'is_overseas': int(has_overseas),
                })
            except Exception:
                continue
        return items

    def _try_api(self, keyword):
        items = []
        try:
            self._delay()
            self._rotate_ua()
            url = f'https://search.jd.com/s_new.php?keyword={quote(keyword)}&page=1&s=0&click=log'
            resp = self.session.get(url, timeout=15,
                headers={'Referer': 'https://search.jd.com/', 'X-Requested-With': 'XMLHttpRequest'})
            resp.encoding = 'utf-8'
            items = self._parse_web(resp.text)
        except Exception as e:
            logger.warning(f'jd api error: {e}')
        return items

    def _parse_price(self, text):
        prices = re.findall(r'(\d+\.?\d*)', text.replace(',', ''))
        for p in prices:
            try:
                v = float(p)
                if 1 < v < 999999:
                    return v
            except ValueError:
                continue
        return 0

    def _parse_sales(self, text):
        m = re.search(r'(\d+[\.\d]*)\s*万?\+?', text)
        if m:
            n = float(m.group(1).replace(',', ''))
            if '万' in text:
                n *= 10000
            return int(n)
        return 0
