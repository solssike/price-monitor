import random
import time
import logging
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/121.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 14_1) AppleWebKit/537.36 Chrome/121.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/119.0',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 14.0; rv:119.0) Gecko/20100101 Firefox/119.0',
    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1',
    'Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1',
]

EXCLUDED_KEYWORDS = [
    '二手', '翻新', '拆机', '官翻', '99新', '95新', '9成新',
    '海外', '港版', '美版', '日版', '韩版', '欧版', '水货',
    '非国行', '外版', '国际版', '展示机', '资源机', '有锁',
    '卡贴', 'ID机', '组装', '维修', '换屏', '改版',
    '工包', '散片', '测试版', '工程机',
]

PLATFORM_NAMES = {
    'jd': '京东',
    'tmall': '天猫',
    'pdd': '拼多多',
}

PLATFORM_COLORS = {
    'jd': '#E4393C',
    'tmall': '#FF6A00',
    'pdd': '#E02E24',
}


def is_excluded(title):
    title_lower = title.lower()
    for kw in EXCLUDED_KEYWORDS:
        if kw.lower() in title_lower:
            return True
    return False


class BaseScraper:
    def __init__(self, platform_name):
        self.platform = platform_name
        self.session = self._create_session()

    def _create_session(self):
        s = requests.Session()
        s.headers.update({
            'User-Agent': self._random_ua(),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br',
            'DNT': '1',
            'Connection': 'keep-alive',
        })
        jar = requests.cookies.RequestsCookieJar()
        s.cookies = jar
        return s

    def _random_ua(self):
        return random.choice(USER_AGENTS)

    def _rotate_ua(self):
        self.session.headers.update({'User-Agent': self._random_ua()})

    def _delay(self):
        delay = random.uniform(3.0, 6.0)
        logger.debug(f'{self.platform} delay {delay:.1f}s')
        time.sleep(delay)

    def _jitter(self):
        time.sleep(random.uniform(0.3, 1.0))

    def scrape(self, product_name, model):
        raise NotImplementedError

    def _mock_items(self, product_name, model, count=4):
        """Generate mock data for offline demo."""
        import datetime
        items = []
        base_price_map = {
            '手机': 5999, '笔记本': 8999, '平板': 3999, '耳机': 1999,
            '显卡': 4999, '显示器': 2499, '键盘': 899, '鼠标': 499,
        }
        base = 3999
        for cat, p in base_price_map.items():
            if cat in model or cat in product_name:
                base = p
                break
        now = datetime.datetime.now()
        for i in range(count):
            adj = random.uniform(-0.15, 0.25)
            price = round(base * (1 + adj), 2)
            coupon = round(price * random.uniform(0.85, 0.98), 2)
            items.append({
                'platform': self.platform,
                'title': f'{product_name} {model} {"".join(random.choices("ABCDEFGHIJ", k=2))} 国行正品',
                'price': price,
                'coupon_price': coupon,
                'sales': random.randint(200, 50000),
                'shop': f'{PLATFORM_NAMES.get(self.platform, self.platform)}{random.choice(["数码专营", "官方旗舰", "品牌直营"])}店',
                'is_used': 0,
                'is_refurbished': 0,
                'is_overseas': 0,
                'url': f'https://www.{self.platform}.com/item/{random.randint(1000000,9999999)}',
            })
        return items
