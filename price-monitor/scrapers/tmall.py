import re
import json
import logging
from urllib.parse import quote

from bs4 import BeautifulSoup
from .base import BaseScraper, is_excluded

logger = logging.getLogger(__name__)


class TmallScraper(BaseScraper):
    BASE_URL = 'https://list.tmall.com/search_product.htm'

    def __init__(self):
        super().__init__('tmall')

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
                'q': keyword,
                'sort': 's',
                'pageNo': 1,
            }
            resp = self.session.get(
                self.BASE_URL, params=params, timeout=15,
                headers={'Referer': 'https://www.tmall.com/'},
            )
            resp.encoding = 'utf-8'
            items = self._parse_web(resp.text)
        except Exception as e:
            logger.warning(f'tmall web error: {e}')
        return items

    def _parse_web(self, html):
        items = []
        soup = BeautifulSoup(html, 'html.parser')
        for el in soup.select('div[class*="product"], div[class*="item"]'):
            try:
                title_el = el.select_one('a[class*="title"], p[class*="title"], a[class*="productTitle"]')
                price_el = el.select_one('span[class*="price"], div[class*="price"], p[class*="price"]')
                sales_el = el.select_one('span[class*="sales"], div[class*="sales"], p[class*="saleCount"]')
                shop_el = el.select_one('a[class*="shop"], div[class*="shop"], span[class*="seller"]')

                title = title_el.get('title', '') or title_el.get_text(strip=True) if title_el else ''
                if not title or is_excluded(title):
                    continue

                price = self._parse_price(price_el.get_text() if price_el else '0')
                sales = self._parse_sales(sales_el.get_text(strip=True) if sales_el else '0')
                shop = shop_el.get_text(strip=True) if shop_el else ''

                has_used = int(bool(re.search(r'二手|99新|翻新', title)))
                has_refurbished = int(bool(re.search(r'官翻|翻新|资源机', title)))
                has_overseas = int(bool(re.search(r'海外|港版|美版|水货|非国行|国际版', title)))

                items.append({
                    'platform': 'tmall',
                    'title': title[:200],
                    'price': price,
                    'coupon_price': round(price * 0.95, 2),
                    'sales': sales,
                    'shop': shop or '天猫旗舰',
                    'is_used': has_used,
                    'is_refurbished': has_refurbished,
                    'is_overseas': has_overseas,
                })
            except Exception:
                continue
        return items

    def _try_api(self, keyword):
        items = []
        try:
            self._delay()
            self._rotate_ua()
            url = f'https://list.tmall.com/search_product.htm?q={quote(keyword)}&type=p&spm=1&pageNo=1'
            resp = self.session.get(url, timeout=15,
                headers={'Referer': 'https://www.tmall.com/', 'User-Agent': self._random_ua()})
            resp.encoding = 'utf-8'
            items = self._parse_web(resp.text)

            if not items:
                match = re.search(r'g_page_config\s*=\s*({.*?});', resp.text, re.DOTALL)
                if match:
                    data = json.loads(match.group(1))
                    for item in data.get('mods', {}).get('itemlist', {}).get('data', {}).get('auctions', []):
                        title = item.get('raw_title', '')
                        if not title or is_excluded(title):
                            continue
                        price = float(item.get('view_price', 0))
                        sales = int(float(str(item.get('view_sales', '0')).replace('万', '0000').replace('+', '')))
                        shop = item.get('nick', '')
                        items.append({
                            'platform': 'tmall',
                            'title': title[:200],
                            'price': price,
                            'coupon_price': round(price * 0.95, 2),
                            'sales': sales,
                            'shop': shop or '天猫旗舰',
                            'is_used': 0, 'is_refurbished': 0, 'is_overseas': 0,
                        })
        except Exception as e:
            logger.warning(f'tmall api error: {e}')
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
        m = re.search(r'(\d+[\.\d]*)', text)
        if m:
            n = float(m.group(1))
            if '万' in text:
                n *= 10000
            return int(n)
        return 0
