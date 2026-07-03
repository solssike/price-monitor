import re
import json
import random
import time
import logging
from urllib.parse import quote, urlencode
from datetime import datetime

import requests
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/119.0',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0; rv:109.0) Gecko/20100101 Firefox/119.0',
    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1',
    'Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0',
]

REFERERS = [
    'https://www.taobao.com/',
    'https://www.jd.com/',
    'https://www.pinduoduo.com/',
    'https://www.google.com/',
    'https://www.baidu.com/',
]


class RandomDelay:
    def __init__(self, min_sec=1.0, max_sec=3.5):
        self.min = min_sec
        self.max = max_sec

    def wait(self):
        t = random.uniform(self.min, self.max)
        logger.debug(f'delay {t:.1f}s')
        time.sleep(t)


def random_ua():
    return random.choice(USER_AGENTS)


def random_referer():
    return random.choice(REFERERS)


def build_session():
    s = requests.Session()
    s.headers.update({
        'User-Agent': random_ua(),
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'Accept-Encoding': 'gzip, deflate, br',
        'Referer': random_referer(),
        'DNT': '1',
        'Connection': 'keep-alive',
        'Upgrade-Insecure-Requests': '1',
    })
    return s


def extract_price(text):
    prices = re.findall(r'[\d,.]+', str(text).replace(',', ''))
    for p in prices:
        try:
            v = float(p.replace(',', ''))
            if v > 0:
                return v
        except ValueError:
            continue
    return None


def extract_sales(text):
    sales = re.findall(r'(\d+[\.\d]*)\s*(万|万\+|件|笔|人)', str(text))
    if sales:
        num, unit = sales[0]
        num = float(num)
        if '万' in unit:
            num *= 10000
        return int(num)
    sales_num = re.findall(r'(\d+)\s*[件笔人]', str(text))
    if sales_num:
        return int(sales_num[0])
    return 0


class TaobaoScraper:
    BASE_URL = 'https://s.taobao.com/search'
    API_URL = 'https://s.taobao.com/api'

    def __init__(self):
        self.delay = RandomDelay(1.5, 4.0)

    def search(self, keyword, max_page=2):
        items = []
        session = build_session()
        for page in range(max_page):
            try:
                self.delay.wait()
                params = {
                    'q': keyword,
                    's': page * 44,
                    'sort': '_sale',
                    'imgfile': '',
                    'js': '1',
                    'stats_click': 'search_radio_all:1',
                    'initiative_id': 'staobaoz_20250101',
                    'ie': 'utf8',
                }
                headers = {
                    'User-Agent': random_ua(),
                    'Referer': 'https://www.taobao.com/',
                    'Cookie': 'cna=test; miid=test',
                }
                resp = session.get(self.BASE_URL, params=params, headers=headers, timeout=15)
                resp.encoding = 'utf-8'

                page_items = self._parse_html(resp.text)
                if not page_items:
                    page_items = self._parse_json_api(resp.text)

                for it in page_items:
                    it['platform'] = 'taobao'
                    it['keyword'] = keyword
                items.extend(page_items)
                logger.info(f'taobao page {page+1}: got {len(page_items)} items')

            except Exception as e:
                logger.warning(f'taobao page {page+1} error: {e}')
                continue
        return items

    def _parse_html(self, html):
        items = []
        soup = BeautifulSoup(html, 'html.parser')
        for div in soup.select('div[class*="item"]'):
            try:
                title_el = div.select_one('a[class*="title"], div[class*="title"]')
                price_el = div.select_one('span[class*="price"], div[class*="price"]')
                sales_el = div.select_one('div[class*="sales"], span[class*="deal-cnt"]')
                shop_el = div.select_one('a[class*="shop"], span[class*="shop"]')
                link_el = div.select_one('a[href*="item"]')

                title = title_el.get_text(strip=True) if title_el else ''
                price = extract_price(price_el.get_text() if price_el else '0')
                sales_text = sales_el.get_text(strip=True) if sales_el else '0'
                sales = extract_sales(sales_text)
                shop = shop_el.get_text(strip=True) if shop_el else ''
                link = ''
                if link_el and link_el.get('href'):
                    href = link_el['href']
                    link = 'https:' + href if href.startswith('//') else href

                if title:
                    items.append({
                        'title': title,
                        'price': price or 0,
                        'coupon_price': price * 0.9 if price else 0,
                        'sales': sales,
                        'shop': shop or 'taobao',
                        'link': link,
                    })
            except Exception:
                continue
        return items

    def _parse_json_api(self, html):
        items = []
        try:
            match = re.search(r'g_page_config\s*=\s*({.*?});', html, re.DOTALL)
            if match:
                data = json.loads(match.group(1))
                for item in data.get('mods', {}).get('itemlist', {}).get('data', {}).get('auctions', []):
                    title = item.get('raw_title', '')
                    price = float(item.get('view_price', 0))
                    sales = int(float(item.get('view_sales', '0').replace('万', '0000').replace('+', '')))
                    shop = item.get('nick', '')
                    link = 'https:' + item.get('detail_url', '') if item.get('detail_url', '').startswith('//') else item.get('detail_url', '')
                    coupon = float(item.get('view_coupon_price', 0)) or price * 0.85
                    if title:
                        items.append({
                            'title': title,
                            'price': price,
                            'coupon_price': round(coupon, 2),
                            'sales': sales,
                            'shop': shop,
                            'link': link,
                        })
        except Exception as e:
            logger.warning(f'taobao json parse error: {e}')
        return items


class JDScraper:
    BASE_URL = 'https://search.jd.com/Search'

    def __init__(self):
        self.delay = RandomDelay(1.2, 3.5)

    def search(self, keyword, max_page=2):
        items = []
        session = build_session()
        for page in range(max_page):
            try:
                self.delay.wait()
                params = {
                    'keyword': keyword,
                    'page': page + 1,
                    's': page * 30,
                    'click': 'log',
                    'enc': 'utf-8',
                }
                headers = {
                    'User-Agent': random_ua(),
                    'Referer': 'https://www.jd.com/',
                    'Cookie': 'ipLoc-djd=1-72-2799; __jdu=test;',
                }
                resp = session.get(self.BASE_URL, params=params, headers=headers, timeout=15)
                resp.encoding = 'utf-8'

                page_items = self._parse_html(resp.text)
                if not page_items:
                    page_items = self._parse_json(resp.text)

                for it in page_items:
                    it['platform'] = 'jd'
                    it['keyword'] = keyword
                items.extend(page_items)
                logger.info(f'jd page {page+1}: got {len(page_items)} items')

            except Exception as e:
                logger.warning(f'jd page {page+1} error: {e}')
                continue
        return items

    def _parse_html(self, html):
        items = []
        soup = BeautifulSoup(html, 'html.parser')
        for li in soup.select('ul.gl-warp li.gl-item, div[class*="j-item"]'):
            try:
                title_el = li.select_one('div[class*="p-name"] a, div[class*="p-name"] em')
                price_el = li.select_one('div[class*="p-price"] strong, div[class*="p-price"] i')
                sales_el = li.select_one('div[class*="p-commit"] strong, span[class*="commit"]')
                shop_el = li.select_one('div[class*="p-shop"] a, span[class*="p-shop"] a')
                link_el = li.select_one('div[class*="p-name"] a')

                title = title_el.get_text(strip=True) if title_el else ''
                price_text = price_el.get_text(strip=True) if price_el else ''
                price = extract_price(price_text)
                sales_text = sales_el.get_text(strip=True) if sales_el else '0'
                sales = extract_sales(sales_text)
                shop = shop_el.get_text(strip=True) if shop_el else ''
                link = ''
                if link_el and link_el.get('href'):
                    href = link_el['href']
                    link = 'https:' + href if href.startswith('//') else ('https://item.jd.com/' + href if not href.startswith('http') else href)

                if title:
                    items.append({
                        'title': title,
                        'price': price or 0,
                        'coupon_price': price * 0.88 if price else 0,
                        'sales': sales,
                        'shop': shop or 'jd',
                        'link': link,
                    })
            except Exception:
                continue

        for li in soup.select('div[class*="gl-item"]'):
            try:
                title_el = li.select_one('div[class*="p-name"] a')
                price_el = li.select_one('div[class*="p-price"]')
                sales_el = li.select_one('div[class*="p-commit"]')
                shop_el = li.select_one('div[class*="p-shopnum"] a')

                title = title_el.get('title') or title_el.get_text(strip=True) if title_el else ''
                price = extract_price(price_el.get_text() if price_el else '')
                sales = 0
                if sales_el:
                    st = sales_el.get_text(strip=True)
                    sales = extract_sales(st)
                shop = shop_el.get_text(strip=True) if shop_el else ''
                link = ''
                if title_el and title_el.get('href'):
                    href = title_el['href']
                    link = 'https:' + href if href.startswith('//') else href

                if title and price:
                    items.append({
                        'title': title,
                        'price': price,
                        'coupon_price': round(price * 0.88, 2),
                        'sales': sales,
                        'shop': shop or 'jd',
                        'link': link,
                    })
            except Exception:
                continue
        return items

    def _parse_json(self, html):
        items = []
        try:
            match = re.search(r'window\._searchData\s*=\s*({.*?});', html, re.DOTALL)
            if not match:
                match = re.search(r'searchData\s*:\s*({.*?})\)', html, re.DOTALL)
            if match:
                data = json.loads(match.group(1))
                for item in data.get('result', data.get('data', [])):
                    title = item.get('name', '')
                    price = float(item.get('price', 0))
                    sales = int(item.get('commentCount', item.get('sales', 0)))
                    shop = item.get('shopName', item.get('seller', ''))
                    sku = item.get('id', item.get('skuId', ''))
                    link = f'https://item.jd.com/{sku}.html' if sku else ''
                    coupon = float(item.get('couponPrice', 0)) or price * 0.88
                    if title:
                        items.append({
                            'title': title,
                            'price': price,
                            'coupon_price': round(coupon, 2),
                            'sales': sales,
                            'shop': shop or 'jd',
                            'link': link,
                        })
        except Exception as e:
            logger.warning(f'jd json parse error: {e}')
        return items


class PDDScraper:
    BASE_URL = 'https://mobile.yangkeduo.com/search_result.html'
    API_URL = 'https://apiv3.yangkeduo.com/api/ruixu/search'

    def __init__(self):
        self.delay = RandomDelay(2.0, 4.0)

    def search(self, keyword, max_page=2):
        items = []
        session = build_session()
        for page in range(max_page):
            try:
                self.delay.wait()
                page_items = self._search_mobile(keyword, page, session)
                if not page_items:
                    page_items = self._search_web(keyword, page)

                for it in page_items:
                    it['platform'] = 'pdd'
                    it['keyword'] = keyword
                items.extend(page_items)
                logger.info(f'pdd page {page+1}: got {len(page_items)} items')

            except Exception as e:
                logger.warning(f'pdd page {page+1} error: {e}')
                continue
        return items

    def _search_mobile(self, keyword, page, session):
        items = []
        try:
            headers = {
                'User-Agent': random_ua(),
                'Referer': 'https://mobile.yangkeduo.com/',
                'Cookie': 'api_uid=test; _nano_fp=test;',
                'Accept': 'application/json, text/plain, */*',
            }
            params = {
                'search_key': keyword,
                'page': page + 1,
                'size': 20,
                'sort': 'default',
                'filter': '',
            }
            resp = session.get(self.BASE_URL, params=params, headers=headers, timeout=15)
            resp.encoding = 'utf-8'
            items = self._parse_mobile(resp.text)
        except Exception as e:
            logger.warning(f'pdd mobile error: {e}')
        return items

    def _parse_mobile(self, html):
        items = []
        soup = BeautifulSoup(html, 'html.parser')
        for div in soup.select('div[class*="item"], a[class*="item"]'):
            try:
                title_el = div.select_one('span[class*="title"], div[class*="title"]')
                price_el = div.select_one('span[class*="price"], div[class*="price"]')
                sales_el = div.select_one('span[class*="sales"], div[class*="sold"]')
                link_el = div if div.name == 'a' else div.select_one('a')

                title = title_el.get_text(strip=True) if title_el else ''
                price = extract_price(price_el.get_text() if price_el else '')
                sales = 0
                if sales_el:
                    sales = extract_sales(sales_el.get_text(strip=True))
                link = ''
                if link_el and link_el.get('href'):
                    href = link_el['href']
                    link = 'https://mobile.yangkeduo.com/' + href if not href.startswith('http') else href

                if title and price:
                    items.append({
                        'title': title,
                        'price': price,
                        'coupon_price': round(price * 0.85, 2),
                        'sales': sales,
                        'shop': 'pdd',
                        'link': link,
                    })
            except Exception:
                continue
        return items

    def _search_web(self, keyword, page):
        items = []
        try:
            session = build_session()
            url = f'https://jinbao.pinduoduo.com/search?keyword={quote(keyword)}'
            headers = {'User-Agent': random_ua(), 'Referer': 'https://jinbao.pinduoduo.com/'}
            resp = session.get(url, headers=headers, timeout=15)
            resp.encoding = 'utf-8'
            items = self._parse_web(resp.text)
        except Exception as e:
            logger.warning(f'pdd web error: {e}')
        return items

    def _parse_web(self, html):
        items = []
        soup = BeautifulSoup(html, 'html.parser')
        for div in soup.select('div[class*="goods-item"], div[class*="goods-card"]'):
            try:
                title_el = div.select_one('div[class*="goods-name"], div[class*="title"]')
                price_el = div.select_one('span[class*="price"], div[class*="price"]')
                sales_el = div.select_one('div[class*="sales"], span[class*="sold"]')

                title = title_el.get_text(strip=True) if title_el else ''
                price = extract_price(price_el.get_text() if price_el else '')
                sales = 0
                if sales_el:
                    sales = extract_sales(sales_el.get_text(strip=True))

                if title and price:
                    items.append({
                        'title': title,
                        'price': price,
                        'coupon_price': round(price * 0.85, 2),
                        'sales': sales,
                        'shop': 'pdd',
                        'link': '',
                    })
            except Exception:
                continue
        return items


def search_all(keyword, max_page_per_platform=2):
    all_items = []
    scrapers = [
        TaobaoScraper(),
        JDScraper(),
        PDDScraper(),
    ]
    for scraper in scrapers:
        logger.info(f'searching {scraper.__class__.__name__} for "{keyword}"')
        try:
            items = scraper.search(keyword, max_page=max_page_per_platform)
            all_items.extend(items)
        except Exception as e:
            logger.error(f'{scraper.__class__.__name__} failed: {e}')
        time.sleep(random.uniform(0.5, 2.0))
    return all_items


def sort_by_price(items, reverse=False):
    return sorted(items, key=lambda x: x.get('price', 0), reverse=reverse)


def get_lowest_price(items):
    if not items:
        return []
    lowest = min(items, key=lambda x: x.get('price', float('inf')))
    return [lowest]


def get_lowest_coupon_price(items):
    if not items:
        return []
    lowest = min(items, key=lambda x: x.get('coupon_price', float('inf')))
    return [lowest]
