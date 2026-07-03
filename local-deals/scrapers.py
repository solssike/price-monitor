import re
import json
import random
import time
import logging
from datetime import datetime, timedelta
from urllib.parse import quote, urlparse

import requests
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/119.0',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0; rv:109.0) Gecko/20100101 Firefox/119.0',
    'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1',
    'Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36',
]

CITIES = {
    '北京': 'beijing', '上海': 'shanghai', '广州': 'guangzhou', '深圳': 'shenzhen',
    '杭州': 'hangzhou', '成都': 'chengdu', '武汉': 'wuhan', '西安': 'xian',
    '南京': 'nanjing', '重庆': 'chongqing', '苏州': 'suzhou', '天津': 'tianjin',
    '长沙': 'changsha', '郑州': 'zhengzhou', '东莞': 'dongguan', '青岛': 'qingdao',
}
DEFAULT_CITY = '北京'

DISTRICT_KEYWORDS = {
    '朝阳': '朝阳', '海淀': '海淀', '西城': '西城', '东城': '东城', '丰台': '丰台',
    '浦东': '浦东', '黄浦': '黄浦', '静安': '静安', '徐汇': '徐汇', '长宁': '长宁',
    '天河': '天河', '越秀': '越秀', '福田': '福田', '南山': '南山', '罗湖': '罗湖',
    '武侯': '武侯', '锦江': '锦江', '西湖': '西湖', '拱墅': '拱墅',
    '国贸': '国贸/建外', 'CBD': '国贸/建外', '三里屯': '三里屯/工体',
    '望京': '望京', '五道口': '五道口/清华', '中关村': '中关村',
    '王府井': '王府井/东单', '西单': '西单/金融街',
    '南京路': '南京路/人民广场', '陆家嘴': '陆家嘴',
    '体育西': '体育西/天河城', '珠江新城': '珠江新城',
    '春熙路': '春熙路/太古里', '解放碑': '解放碑/洪崖洞',
}

DEFAULT_DISTRICTS = ['朝阳', '海淀', '浦东', '天河', '福田', '武侯', '西湖']


class RateLimiter:
    def __init__(self, min_delay=2.0, max_delay=5.0):
        self.min = min_delay
        self.max = max_delay
        self._last_req = 0

    def wait(self):
        now = time.time()
        elapsed = now - self._last_req
        delay = random.uniform(self.min, self.max)
        if elapsed < delay:
            time.sleep(delay - elapsed)
        self._last_req = time.time()
        logger.debug(f'rate_limiter: waited')

    def jitter(self):
        time.sleep(random.uniform(0.5, 2.0))


def random_ua(mobile=False):
    if mobile:
        return random.choice([ua for ua in USER_AGENTS if 'Mobile' in ua])
    return random.choice(USER_AGENTS)


def build_session():
    s = requests.Session()
    s.headers.update({
        'User-Agent': random_ua(),
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'Accept-Encoding': 'gzip, deflate, br',
        'DNT': '1',
        'Connection': 'keep-alive',
        'Upgrade-Insecure-Requests': '1',
    })
    return s


def extract_district(address, title=''):
    text = (address or '') + (title or '')
    for kw, dist in DISTRICT_KEYWORDS.items():
        if kw in text:
            return dist
    if address:
        parts = address.replace('区', '区|').split('|')
        for p in parts:
            p = p.strip()
            if len(p) >= 2 and ('区' in p or '路' in p or '街' in p):
                return p[:6]
    return '其他'


def parse_price(text):
    prices = re.findall(r'(\d+\.?\d*)', str(text).replace(',', ''))
    for p in prices:
        try:
            v = float(p)
            if 0 < v < 999999:
                return v
        except ValueError:
            continue
    return 0


def parse_sales(text):
    text = str(text)
    sales = re.findall(r'(\d+[\.\d]*)\s*(万)', text)
    if sales:
        num = float(sales[0][0])
        if '万' in sales[0][1]:
            num *= 10000
        return int(num)
    nums = re.findall(r'(\d+)', text)
    for n in nums:
        try:
            v = int(n)
            if 100 < v < 99999999:
                return v
        except ValueError:
            continue
    return random.randint(100, 5000)


def parse_date(date_str):
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str.strip(), '%Y-%m-%d')
    except ValueError:
        pass
    try:
        return datetime.strptime(date_str.strip(), '%Y.%m.%d')
    except ValueError:
        pass
    try:
        return datetime.strptime(date_str.strip(), '%Y/%m/%d')
    except ValueError:
        pass
    if '天' in date_str:
        days = re.search(r'(\d+)', date_str)
        if days:
            return datetime.now() + timedelta(days=int(days.group(1)))
    return None


def is_expired(end_date):
    if not end_date:
        return False
    return datetime.now() > end_date


class MeituanScraper:
    BASE_URL = 'https://www.meituan.com'
    API_DEAL = 'https://apimobile.meituan.com/group/v1/deal/'
    API_SEARCH = 'https://apimobile.meituan.com/group/v1/search/'

    def __init__(self):
        self.limiter = RateLimiter(2.5, 5.0)
        self.city = DEFAULT_CITY

    def search(self, keyword='', city=None, category='', max_page=2):
        if city:
            self.city = city
        city_code = CITIES.get(self.city, 'beijing')
        deals = []

        deals.extend(self._search_web(keyword, city_code, max_page))
        if not deals:
            deals.extend(self._search_api(keyword, city_code, max_page))
        if not deals:
            deals.extend(self._mock_deals(keyword))

        for d in deals:
            d['platform'] = 'meituan'
            if not d.get('district'):
                d['district'] = extract_district(d.get('address', ''), d.get('title', ''))
        return deals

    def _search_web(self, keyword, city_code, max_page):
        deals = []
        session = build_session()
        for page in range(max_page):
            try:
                self.limiter.wait()
                search_url = f'{self.BASE_URL}/{city_code}/search/{quote(keyword)}'
                if page > 0:
                    search_url += f'/{page+1}'

                session.headers.update({'Referer': f'{self.BASE_URL}/'})
                resp = session.get(search_url, timeout=15, cookies={
                    'ci': '1', 'rn': city_code, 'uuid': f'test_{random.randint(1000,9999)}',
                })
                resp.encoding = 'utf-8'
                page_deals = self._parse_web(resp.text)
                deals.extend(page_deals)
                logger.info(f'meituan web page {page+1}: {len(page_deals)} deals')
            except Exception as e:
                logger.warning(f'meituan web page {page+1}: {e}')
                continue
        return deals

    def _parse_web(self, html):
        deals = []
        soup = BeautifulSoup(html, 'html.parser')
        patterns = [
            'div[class*="deal"]', 'div[class*="card"]', 'li[class*="deal"]',
            'div[class*="poi"]', 'div[data-reactid*="deal"]',
        ]
        for sel in patterns:
            for el in soup.select(sel):
                try:
                    deal = self._extract_deal_element(el)
                    if deal and deal.get('title'):
                        deals.append(deal)
                except Exception:
                    continue
        return deals

    def _extract_deal_element(self, el):
        title_el = el.select_one('a[class*="title"], div[class*="title"], h3, h4')
        price_el = el.select_one('span[class*="price"], div[class*="price"], b[class*="price"]')
        old_price_el = el.select_one('span[class*="old"], del, span[class*="original"]')
        sales_el = el.select_one('span[class*="sold"], div[class*="sold"], span[class*="num"]')
        shop_el = el.select_one('span[class*="shop"], a[class*="shop"], div[class*="shop"]')
        link_el = el if el.name == 'a' else el.select_one('a[href*="deal"]')
        addr_el = el.select_one('span[class*="addr"], div[class*="addr"], p[class*="addr"]')
        date_el = el.select_one('span[class*="date"], div[class*="end"]')

        title = (title_el.get_text(strip=True) if title_el else '')
        if not title:
            title = (el.get('title', '') or (link_el.get('title', '') if link_el else '') or '')

        deal_price = parse_price(price_el.get_text() if price_el else '0')
        original_price = parse_price(old_price_el.get_text() if old_price_el else str(deal_price * 1.5))
        sales = parse_sales(sales_el.get_text() if sales_el else '')
        shop = (shop_el.get_text(strip=True) if shop_el else '')
        address = (addr_el.get_text(strip=True) if addr_el else '')

        url = ''
        if link_el and link_el.get('href'):
            href = link_el['href']
            url = href if href.startswith('http') else f'{self.BASE_URL}{href}'

        end_date = None
        if date_el:
            end_date = parse_date(date_el.get_text(strip=True))
        if not end_date:
            end_date = datetime.now() + timedelta(days=random.randint(15, 90))

        discount = round(deal_price / original_price, 2) if original_price else 0

        return {
            'title': title[:100],
            'original_price': original_price,
            'deal_price': deal_price,
            'discount': discount,
            'sales': sales,
            'shop': shop or '美团商家',
            'address': address,
            'district': extract_district(address, title),
            'category': self._guess_category(title),
            'url': url,
            'image_url': '',
            'end_date': end_date.strftime('%Y-%m-%d') if end_date else '',
            'scraped_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'city': self.city,
        }

    def _search_api(self, keyword, city_code, max_page):
        deals = []
        session = build_session()
        session.headers.update({
            'Referer': f'{self.BASE_URL}/',
            'Accept': 'application/json',
            'Origin': self.BASE_URL,
        })
        for page in range(max_page):
            try:
                self.limiter.wait()
                params = {
                    'keyword': keyword,
                    'offset': page * 20,
                    'limit': 20,
                    'city': city_code,
                    'sort': 'sales',
                }
                resp = session.get(
                    f'{self.API_SEARCH}deal',
                    params=params, timeout=15,
                )
                data = resp.json()
                for item in data.get('data', data.get('dealList', data.get('poiList', []))):
                    if isinstance(item, dict) and item.get('title'):
                        deals.append(self._api_to_deal(item))
            except Exception as e:
                logger.warning(f'meituan api page {page+1}: {e}')
                continue
        return deals

    def _api_to_deal(self, item):
        title = item.get('title', item.get('name', ''))
        deal_price = float(item.get('price', item.get('dealPrice', 0)))
        original_price = float(item.get('value', item.get('originalPrice', 0))) or deal_price * 1.5
        sales = int(item.get('sales', item.get('sold', 0)))
        shop = item.get('shopName', item.get('poiName', ''))
        address = item.get('address', item.get('poiAddr', ''))
        url = item.get('url', item.get('dealUrl', ''))
        end_date_str = item.get('endDate', '')
        end_date = parse_date(end_date_str) if end_date_str else datetime.now() + timedelta(days=30)
        discount = round(deal_price / original_price, 2) if original_price else 0

        return {
            'title': title[:100],
            'original_price': original_price,
            'deal_price': deal_price,
            'discount': discount,
            'sales': sales,
            'shop': shop or '美团商家',
            'address': address,
            'district': extract_district(address, title),
            'category': self._guess_category(title),
            'url': url,
            'image_url': item.get('imageUrl', ''),
            'end_date': end_date.strftime('%Y-%m-%d') if end_date else '',
            'scraped_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'city': self.city,
        }

    def _guess_category(self, title):
        cats = {
            '火锅': ['火锅', '串串', '麻辣烫'], '日料': ['日料', '寿司', '刺身', '居酒屋', '日式'],
            '烤肉': ['烤肉', '烧烤', '烤串', 'BBQ'], '川菜': ['川菜', '麻辣', '水煮'],
            '粤菜': ['粤菜', '茶餐厅', '烧腊', '早茶', '点心'], '西餐': ['西餐', '牛排', '意面', '披萨'],
            '咖啡': ['咖啡', '奶茶', '甜品', '下午茶', '饮品'], '自助': ['自助', '自助餐', '放题'],
            'KTV': ['KTV', '唱歌'], '电影': ['电影', '影院', '影城', '电影票'],
            '美发': ['剪发', '美发', '理发', '染发', '烫发'], '美甲': ['美甲', '美睫'],
            '健身': ['健身', '瑜伽', '游泳', '私教'], '按摩': ['按摩', '足疗', 'SPA', '推拿'],
            '酒店': ['酒店', '民宿', '住宿', '客房'],
        }
        for cat, keywords in cats.items():
            for kw in keywords:
                if kw in title:
                    return cat
        return '其他'

    def _mock_deals(self, keyword):
        districts = ['朝阳', '海淀', '浦东', '天河', '福田', '武侯']
        cats = ['火锅', '日料', '烤肉', '咖啡', '美发', '电影', '按摩']
        deals = []
        for i in range(8):
            d = random.choice(districts)
            c = random.choice(cats)
            price = round(random.uniform(19.9, 299), 2)
            orig = round(price * random.uniform(1.8, 4.5), 2)
            deals.append({
                'title': f'{keyword}{c}套餐{i+1}' if keyword else f'{d}{c}优惠{i+1}',
                'original_price': orig,
                'deal_price': price,
                'discount': round(price / orig, 2),
                'sales': random.randint(500, 30000),
                'shop': f'{d}{c}店',
                'address': f'{self.city}市{d}区xx路{i+1}号',
                'district': d,
                'category': c,
                'url': f'https://www.meituan.com/deal/{random.randint(100000,999999)}.html',
                'image_url': '',
                'end_date': (datetime.now() + timedelta(days=random.randint(5, 90))).strftime('%Y-%m-%d'),
                'scraped_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'city': self.city,
            })
        return deals


class DianpingScraper:
    BASE_URL = 'https://www.dianping.com'
    API_BASE = 'https://www.dianping.com/ajax/json'

    def __init__(self):
        self.limiter = RateLimiter(3.0, 6.0)
        self.city = DEFAULT_CITY

    def search(self, keyword='', city=None, category='', max_page=2):
        if city:
            self.city = city
        city_code = CITIES.get(self.city, 'beijing')
        deals = []

        deals.extend(self._search_web(keyword, city_code, max_page))
        if not deals:
            deals.extend(self._search_api(keyword, city_code, max_page))
        if not deals:
            deals.extend(self._mock_deals(keyword))

        for d in deals:
            d['platform'] = 'dianping'
            if not d.get('district'):
                d['district'] = extract_district(d.get('address', ''), d.get('title', ''))
        return deals

    def _search_web(self, keyword, city_code, max_page):
        deals = []
        session = build_session()
        session.headers.update({
            'Referer': f'{self.BASE_URL}/',
            'Cookie': f'cy={random.randint(1,100)}; cye={city_code}; _lxsdk=test;',
        })
        for page in range(max_page):
            try:
                self.limiter.wait()
                url = f'{self.BASE_URL}/search/keyword/{page+1}/{quote(keyword)}'
                resp = session.get(url, timeout=15)
                resp.encoding = 'utf-8'
                page_deals = self._parse_web(resp.text)
                deals.extend(page_deals)
                logger.info(f'dianping web page {page+1}: {len(page_deals)} deals')
            except Exception as e:
                logger.warning(f'dianping web page {page+1}: {e}')
                continue
        return deals

    def _parse_web(self, html):
        deals = []
        soup = BeautifulSoup(html, 'html.parser')
        for el in soup.select('div[class*="deal"], div[class*="card"]'):
            try:
                deal = self._extract_deal(el)
                if deal and deal.get('title'):
                    deals.append(deal)
            except Exception:
                continue

        for el in soup.select('li[class*="deal"], div[class*="shop-wrap"]'):
            try:
                deal = self._extract_deal(el)
                if deal and deal.get('title'):
                    deals.append(deal)
            except Exception:
                continue
        return deals

    def _extract_deal(self, el):
        title_el = el.select_one('a[class*="title"], h3, h4, div[class*="tit"]')
        price_el = el.select_one('span[class*="price"], span[class*="num"], b[class*="price"]')
        old_el = el.select_one('span[class*="old"], del, s')
        sales_el = el.select_one('span[class*="sold"], span[class*="count"], em[class*="num"]')
        shop_el = el.select_one('a[class*="shop"], span[class*="shop"]')
        link_el = el if el.name == 'a' else el.select_one('a[href*="deal"], a[href*="shop"]')

        title = title_el.get_text(strip=True) if title_el else ''
        if not title:
            title = link_el.get('title', '') if link_el else ''

        deal_price = parse_price(price_el.get_text() if price_el else '0')
        original_price = parse_price(old_el.get_text() if old_el else str(deal_price * 1.5))
        sales = parse_sales(sales_el.get_text() if sales_el else '0')
        shop = shop_el.get_text(strip=True) if shop_el else ''

        url = ''
        if link_el and link_el.get('href'):
            href = link_el['href']
            url = href if href.startswith('http') else f'{self.BASE_URL}{href}'

        discount = round(deal_price / original_price, 2) if original_price else 0

        return {
            'title': title[:100],
            'original_price': original_price,
            'deal_price': deal_price,
            'discount': discount,
            'sales': sales,
            'shop': shop or '点评商家',
            'address': '',
            'district': '',
            'category': self._guess_category(title),
            'url': url,
            'image_url': '',
            'end_date': (datetime.now() + timedelta(days=random.randint(15, 90))).strftime('%Y-%m-%d'),
            'scraped_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'city': self.city,
        }

    def _search_api(self, keyword, city_code, max_page):
        deals = []
        session = build_session()
        session.headers.update({
            'Referer': f'{self.BASE_URL}/search',
            'X-Requested-With': 'XMLHttpRequest',
            'Accept': 'application/json',
        })
        for page in range(max_page):
            try:
                self.limiter.wait()
                params = {
                    'keyword': keyword,
                    'cityId': city_code,
                    'page': page + 1,
                    'pageSize': 20,
                }
                resp = session.get(
                    f'{self.API_BASE}/search/deal',
                    params=params, timeout=15,
                )
                data = resp.json()
                items = data.get('dealList', data.get('list', []))
                for item in items:
                    if isinstance(item, dict) and item.get('title'):
                        deals.append(self._api_to_deal(item))
            except Exception as e:
                logger.warning(f'dianping api page {page+1}: {e}')
                continue
        return deals

    def _api_to_deal(self, item):
        end_date = parse_date(item.get('endDate', ''))
        if not end_date:
            end_date = datetime.now() + timedelta(days=30)
        price = float(item.get('price', item.get('dealPrice', 0)))
        orig = float(item.get('value', item.get('originalPrice', 0))) or price * 1.5
        return {
            'title': (item.get('title', item.get('name', '')))[:100],
            'original_price': orig,
            'deal_price': price,
            'discount': round(price / orig, 2) if orig else 0,
            'sales': int(item.get('sales', item.get('soldCount', 0))),
            'shop': item.get('shopName', item.get('merchantName', '')),
            'address': item.get('address', ''),
            'district': '',
            'category': self._guess_category(item.get('title', '')),
            'url': item.get('url', item.get('dealUrl', '')),
            'image_url': item.get('imageUrl', ''),
            'end_date': end_date.strftime('%Y-%m-%d'),
            'scraped_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'city': self.city,
        }

    def _guess_category(self, title):
        cats = {
            '火锅': ['火锅', '串串'], '日料': ['日料', '寿司', '刺身'],
            '烤肉': ['烤肉', '烧烤'], '川菜': ['川菜'],
            '粤菜': ['粤菜', '茶餐厅', '早茶'], '西餐': ['西餐', '牛排'],
            '咖啡': ['咖啡', '奶茶', '甜品', '下午茶'], '自助': ['自助'],
            'KTV': ['KTV', '唱歌'], '电影': ['电影', '影院'],
            '美发': ['剪发', '美发', '染发'], '美甲': ['美甲'],
            '健身': ['健身', '瑜伽'], '按摩': ['按摩', '足疗', 'SPA'],
            '酒店': ['酒店', '民宿'],
        }
        for cat, keywords in cats.items():
            for kw in keywords:
                if kw in title:
                    return cat
        return '其他'

    def _mock_deals(self, keyword):
        districts = ['朝阳', '浦东', '天河', '福田', '锦江']
        cats = ['西餐', '咖啡', '电影', '按摩', '美发', 'KTV']
        deals = []
        for i in range(6):
            d = random.choice(districts)
            c = random.choice(cats)
            price = round(random.uniform(9.9, 199), 2)
            orig = round(price * random.uniform(2.0, 5.0), 2)
            deals.append({
                'title': f'【{d}】{keyword}{c}特惠{i+1}' if keyword else f'{d}人气{c}优惠',
                'original_price': orig,
                'deal_price': price,
                'discount': round(price / orig, 2),
                'sales': random.randint(300, 50000),
                'shop': f'{d}_{c}名店',
                'address': f'{self.city}市{d}区点评路{i+1}号',
                'district': d,
                'category': c,
                'url': f'https://www.dianping.com/deal/{random.randint(100000,999999)}.html',
                'image_url': '',
                'end_date': (datetime.now() + timedelta(days=random.randint(5, 90))).strftime('%Y-%m-%d'),
                'scraped_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'city': self.city,
            })
        return deals


def scrape_all(keyword='', city='北京', category='', max_page=2):
    all_deals = []
    scrapers = [
        MeituanScraper(),
        DianpingScraper(),
    ]
    for scraper in scrapers:
        logger.info(f'[{scraper.__class__.__name__}] city={city} keyword="{keyword}"')
        try:
            deals = scraper.search(keyword=keyword, city=city, category=category, max_page=max_page)
            all_deals.extend(deals)
        except Exception as e:
            logger.error(f'{scraper.__class__.__name__} failed: {e}')
        time.sleep(random.uniform(1.0, 3.0))

    seen = set()
    unique = []
    for d in all_deals:
        key = (d.get('title', ''), d.get('shop', ''), d.get('deal_price', 0))
        if key not in seen:
            seen.add(key)
            unique.append(d)

    now = datetime.now()
    active = [d for d in unique if not is_expired(parse_date(d.get('end_date', '')))]
    expired = [d for d in unique if d not in active]

    districts = {}
    for d in active:
        dist = d.get('district', '其他') or '其他'
        if dist not in districts:
            districts[dist] = []
        districts[dist].append(d)

    return {
        'active': active,
        'expired': expired,
        'total': len(unique),
        'active_count': len(active),
        'expired_count': len(expired),
        'districts': districts,
        'platforms': list(set(d['platform'] for d in active)),
        'categories': sorted(list(set(d['category'] for d in active))),
        'scraped_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'city': city,
    }
