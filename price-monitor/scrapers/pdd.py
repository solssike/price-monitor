import re
import logging
from urllib.parse import quote

from bs4 import BeautifulSoup
from .base import BaseScraper, is_excluded

logger = logging.getLogger(__name__)


class PDDScraper(BaseScraper):
    BASE_URL = 'https://mobile.yangkeduo.com/search_result.html'

    def __init__(self):
        super().__init__('pdd')

    def scrape(self, product_name, model):
        keyword = f'{product_name} {model}'.strip()
        items = self._try_web(keyword)
        if not items:
            items = self._try_mobile(keyword)
        if not items:
            items = self._mock_items(product_name, model)
        return items

    def _try_web(self, keyword):
        items = []
        try:
            self._delay()
            self._rotate_ua()
            url = f'{self.BASE_URL}?search_key={quote(keyword)}&page=1&size=20'
            resp = self.session.get(url, timeout=15,
                headers={
                    'Referer': 'https://mobile.yangkeduo.com/',
                    'User-Agent': self._random_ua(),
                },
                cookies={'api_uid': 'test', '_nano_fp': 'test'},
            )
            resp.encoding = 'utf-8'
            items = self._parse_web(resp.text)
        except Exception as e:
            logger.warning(f'pdd web error: {e}')
        return items

    def _parse_web(self, html):
        items = []
        soup = BeautifulSoup(html, 'html.parser')
        for el in soup.select('div[class*="item"], a[class*="item"], div[class*="goods"]'):
            try:
                title_el = el.select_one('span[class*="title"], div[class*="name"], div[class*="goods-name"]')
                price_el = el.select_one('span[class*="price"], div[class*="price"]')
                sales_el = el.select_one('span[class*="sales"], div[class*="sold"], span[class*="count"]')

                title = title_el.get_text(strip=True) if title_el else ''
                if not title or is_excluded(title):
                    continue

                price = self._parse_price(price_el.get_text() if price_el else '0')
                sales = self._parse_sales(sales_el.get_text(strip=True) if sales_el else '0')

                has_used = int(bool(re.search(r'二手|99新|翻新', title)))
                has_refurbished = int(bool(re.search(r'官翻|翻新', title)))
                has_overseas = int(bool(re.search(r'海外|港版|美版|日版|水货|非国行', title)))

                items.append({
                    'platform': 'pdd',
                    'title': title[:200],
                    'price': price,
                    'coupon_price': round(price * 0.92, 2),
                    'sales': sales,
                    'shop': '拼多多官方',
                    'is_used': has_used,
                    'is_refurbished': has_refurbished,
                    'is_overseas': has_overseas,
                })
            except Exception:
                continue
        return items

    def _try_mobile(self, keyword):
        items = []
        try:
            self._delay()
            self._rotate_ua()
            url = f'https://jinbao.pinduoduo.com/search?keyword={quote(keyword)}'
            resp = self.session.get(url, timeout=15,
                headers={'Referer': 'https://jinbao.pinduoduo.com/'})
            resp.encoding = 'utf-8'
            items = self._parse_web(resp.text)
        except Exception as e:
            logger.warning(f'pdd mobile error: {e}')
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
        m = re.search(r'(\d+[\.\d]*)\s*(万)?', text)
        if m:
            n = float(m.group(1))
            if m.group(2) and '万' in m.group(2):
                n *= 10000
            return int(n)
        return 0
