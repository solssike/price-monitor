import os
import logging
from datetime import datetime

import database as db

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

LOG_DIR = os.path.join(os.path.dirname(__file__), 'logs')
os.makedirs(LOG_DIR, exist_ok=True)


def get_log_file():
    return os.path.join(LOG_DIR, f'price_drops_{datetime.now().strftime("%Y%m")}.log')


def check_price_drops(product_id, items):
    """Compare current prices with latest records and log drops."""
    prod = db.get_product(product_id)
    if not prod:
        return []

    drops = []
    for item in items:
        is_used = item.get('is_used', 0)
        is_refurb = item.get('is_refurbished', 0)
        is_overseas = item.get('is_overseas', 0)
        if is_used or is_refurb or is_overseas:
            continue

        platform = item['platform']
        current_price = item.get('price', 0)

        prev = db.get_latest_price(product_id, platform)
        if not prev:
            continue

        old_price = prev.get('price', 0)
        if old_price > 0 and current_price > 0 and current_price < old_price:
            drop_amount = old_price - current_price
            drop_percent = round((drop_amount / old_price) * 100, 2)
            if drop_percent >= 0.5:
                drop_id = db.add_price_drop(
                    product_id=product_id,
                    platform=platform,
                    old_price=old_price,
                    new_price=current_price,
                    title=item.get('title', ''),
                    shop=item.get('shop', ''),
                )
                _write_log(prod, item, old_price, current_price, drop_amount, drop_percent)
                drops.append({
                    'id': drop_id,
                    'product_name': prod['name'],
                    'platform': platform,
                    'old_price': old_price,
                    'new_price': current_price,
                    'drop_amount': drop_amount,
                    'drop_percent': drop_percent,
                })
                logger.info(f'price drop: {prod["name"]} {platform} ¥{old_price}->¥{current_price} (-{drop_percent}%)')

    return drops


def _write_log(prod, item, old_price, new_price, drop_amount, drop_percent):
    """Write price drop record to text log file."""
    log_file = get_log_file()
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = (
        f'[{timestamp}] 降价提醒 | '
        f'商品: {prod["name"]} ({prod["model"]}) | '
        f'平台: {item["platform"]} | '
        f'店铺: {item.get("shop", "")} | '
        f'原价: ¥{old_price:.2f} | '
        f'现价: ¥{new_price:.2f} | '
        f'降价: ¥{drop_amount:.2f} ({drop_percent:.2f}%) | '
        f'标题: {item.get("title", "")[:80]}\n'
    )
    try:
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(line)
    except Exception as e:
        logger.warning(f'write log failed: {e}')


def get_log_content(days=90):
    """Read recent price drop logs."""
    from datetime import timedelta
    cutoff = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')
    lines = []
    log_dir = LOG_DIR
    if not os.path.exists(log_dir):
        return ''
    for fn in sorted(os.listdir(log_dir), reverse=True):
        fp = os.path.join(log_dir, fn)
        if not fn.endswith('.log'):
            continue
        try:
            with open(fp, 'r', encoding='utf-8') as f:
                for line in f:
                    if line.startswith('[') and cutoff <= line[1:11]:
                        lines.append(line)
        except Exception:
            continue
    return ''.join(lines[-500:])


def get_drop_stats(product_id=None, days=90):
    drops = db.get_price_drops(product_id, days)
    if not drops:
        return {'count': 0, 'total_saved': 0, 'avg_drop': 0}
    total_saved = sum(d.get('drop_amount', 0) for d in drops)
    avg_drop = total_saved / len(drops) if drops else 0
    return {
        'count': len(drops),
        'total_saved': round(total_saved, 2),
        'avg_drop': round(avg_drop, 2),
    }
