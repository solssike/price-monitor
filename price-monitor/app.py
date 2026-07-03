import os
import json
import logging
from datetime import datetime

from flask import Flask, render_template, request, jsonify, send_file

import database as db
from scrapers.base import PLATFORM_NAMES
from scrapers import scrape_product
from price_logger import check_price_drops, get_drop_stats, get_log_content
from exporter import export_price_report, export_price_drops, export_price_drops_txt
from scheduler import start_scheduler, stop_scheduler, restart_scheduler, run_monitor, get_status

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'price-monitor-3c-digital-2025')
app.config['MAX_CONTENT_LENGTH'] = 32 * 1024 * 1024
app.config['JSON_AS_ASCII'] = False

EXPORT_DIR = os.path.join(os.path.dirname(__file__), 'exports')
os.makedirs(EXPORT_DIR, exist_ok=True)


def api_json(data=None, msg='ok', code=200):
    return jsonify({'code': code, 'msg': msg, 'data': data}), 200


@app.route('/')
def index():
    return render_template('index.html')


# ==================== Products ====================

@app.route('/api/products', methods=['GET'])
def list_products():
    active_only = request.args.get('active', '1') == '1'
    products = db.get_all_products(active_only=active_only)
    return api_json(data=products)


@app.route('/api/products/<int:pid>', methods=['GET'])
def get_product_detail(pid):
    prod = db.get_product(pid)
    if not prod:
        return api_json(msg='not found', code=404)
    latest = db.get_all_latest_prices()
    prod['latest_prices'] = [p for p in latest if p['id'] == pid]
    prod['drop_stats'] = get_drop_stats(pid)
    return api_json(data=prod)


@app.route('/api/products', methods=['POST'])
def add_product():
    body = request.get_json(silent=True) or {}
    name = body.get('name', '').strip()
    model = body.get('model', '').strip()
    if not name or not model:
        return api_json(msg='请填写商品名称和型号', code=400)
    category = body.get('category', '')
    target_price = float(body.get('target_price', 0))
    max_price = float(body.get('max_price', 0))
    pid = db.add_product(name, model, category, target_price, max_price)
    return api_json(data={'id': pid, 'name': name, 'model': model})


@app.route('/api/products/batch', methods=['POST'])
def batch_add_products():
    body = request.get_json(silent=True) or {}
    items = body.get('items', [])
    if not items:
        return api_json(msg='请提供商品列表', code=400)
    pids = db.batch_add_products(items)
    return api_json(data={'count': len(pids), 'ids': pids})


@app.route('/api/products/<int:pid>', methods=['PUT'])
def update_product(pid):
    body = request.get_json(silent=True) or {}
    db.update_product(pid, **body)
    return api_json()


@app.route('/api/products/<int:pid>', methods=['DELETE'])
def delete_product_route(pid):
    db.delete_product(pid)
    return api_json()


# ==================== Price Data ====================

@app.route('/api/prices', methods=['GET'])
def get_prices():
    data = db.get_all_latest_prices()
    return api_json(data=data)


@app.route('/api/prices/history/<int:product_id>', methods=['GET'])
def get_history(product_id):
    days = int(request.args.get('days', 90))
    records = db.get_price_history(product_id, days)
    return api_json(data=records)


# ==================== Scrape ====================

@app.route('/api/scrape', methods=['POST'])
def manual_scrape():
    body = request.get_json(silent=True) or {}
    product_id = body.get('product_id')
    if product_id:
        prod = db.get_product(product_id)
        if not prod:
            return api_json(msg='商品不存在', code=404)
        items = scrape_product(prod['name'], prod['model'])
        for item in items:
            is_used = item.get('is_used', 0) or 0
            is_refurb = item.get('is_refurbished', 0) or 0
            is_overseas = item.get('is_overseas', 0) or 0
            is_valid = not (is_used or is_refurb or is_overseas)
            if is_valid:
                db.add_price_record(
                    product_id=product_id,
                    platform=item['platform'],
                    title=item['title'],
                    price=item['price'],
                    coupon_price=item.get('coupon_price', 0),
                    sales=item.get('sales', 0),
                    shop=item.get('shop', ''),
                    is_used=is_used,
                    is_refurbished=is_refurb,
                    is_overseas=is_overseas,
                )
        drops = check_price_drops(product_id, items)
        return api_json(data={'items': len(items), 'drops': len(drops)})
    else:
        run_monitor()
        return api_json(msg='全量采集完成')


@app.route('/api/scrape/preview', methods=['POST'])
def preview_scrape():
    body = request.get_json(silent=True) or {}
    name = body.get('name', '')
    model = body.get('model', '')
    if not name or not model:
        return api_json(msg='请填写商品名称和型号', code=400)
    items = scrape_product(name, model)
    filtered = []
    for item in items:
        is_used = item.get('is_used', 0) or 0
        is_refurb = item.get('is_refurbished', 0) or 0
        is_overseas = item.get('is_overseas', 0) or 0
        item['_status'] = '国行正品'
        if is_used: item['_status'] = '二手(已屏蔽)'
        elif is_refurb: item['_status'] = '翻新(已屏蔽)'
        elif is_overseas: item['_status'] = '海外版(已屏蔽)'
        filtered.append(item)
    return api_json(data=filtered)


# ==================== Price Drops ====================

@app.route('/api/drops', methods=['GET'])
def get_drops():
    product_id = request.args.get('product_id', type=int)
    days = int(request.args.get('days', 90))
    drops = db.get_price_drops(product_id, days)
    return api_json(data=drops)


@app.route('/api/drops/stats', methods=['GET'])
def drops_stats():
    product_id = request.args.get('product_id', type=int)
    days = int(request.args.get('days', 90))
    stats = get_drop_stats(product_id, days)
    return api_json(data=stats)


@app.route('/api/drops/log', methods=['GET'])
def drops_log():
    days = int(request.args.get('days', 90))
    content = get_log_content(days)
    return api_json(data={'content': content[:100000]})


# ==================== Export ====================

@app.route('/api/export/prices', methods=['POST'])
def export_prices():
    data = db.get_all_latest_prices()
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    fn = f'价格监控_{ts}.xlsx'
    fp = os.path.join(EXPORT_DIR, fn)
    export_price_report(data, filepath=fp)
    return api_json(data={'filename': fn, 'url': f'/api/download/{fn}'})


@app.route('/api/export/drops', methods=['POST'])
def export_drops():
    body = request.get_json(silent=True) or {}
    fmt = body.get('format', 'xlsx')
    product_id = body.get('product_id', type=int)
    drops = db.get_price_drops(product_id)

    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    if fmt == 'txt':
        fn = f'降价提醒_{ts}.txt'
        fp = os.path.join(EXPORT_DIR, fn)
        export_price_drops_txt(drops, filepath=fp)
    else:
        fn = f'降价提醒_{ts}.xlsx'
        fp = os.path.join(EXPORT_DIR, fn)
        export_price_drops(drops, filepath=fp)
    return api_json(data={'filename': fn, 'url': f'/api/download/{fn}'})


@app.route('/api/download/<filename>')
def download(filename):
    fp = os.path.join(EXPORT_DIR, filename)
    if not os.path.exists(fp):
        return api_json(msg='文件不存在', code=404)
    return send_file(fp, as_attachment=True, download_name=filename)


# ==================== Scheduler ====================

@app.route('/api/scheduler/start', methods=['POST'])
def sched_start():
    body = request.get_json(silent=True) or {}
    interval = float(body.get('interval_hours', 3))
    restart_scheduler(interval)
    return api_json(msg=f'定时监控已启动，间隔 {interval} 小时')


@app.route('/api/scheduler/stop', methods=['POST'])
def sched_stop():
    stop_scheduler()
    return api_json(msg='定时监控已停止')


@app.route('/api/scheduler/status')
def sched_status():
    return api_json(data=get_status())


# ==================== System ====================

@app.route('/api/status')
def system_status():
    s = get_status()
    d = db.get_config('last_data_update', '')
    return api_json(data={
        'scheduler': s,
        'products_count': len(db.get_all_products(active_only=True)),
        'drops_count': get_drop_stats()['count'],
        'last_cleanup': db.get_config('last_cleanup', ''),
    })


@app.route('/api/db/cleanup', methods=['POST'])
def manual_cleanup():
    db.clean_old_data(90)
    db.set_config('last_cleanup', datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    return api_json(msg='90天前的过期数据已清理')


@app.errorhandler(404)
def not_found(e):
    return api_json(msg='接口不存在', code=404)


@app.errorhandler(500)
def server_error(e):
    return api_json(msg='服务器错误', code=500)


if __name__ == '__main__':
    db.init_db()
    db.clean_old_data(90)
    port = int(os.environ.get('PORT', 5002))
    debug = os.environ.get('DEBUG', 'false').lower() == 'true'
    print(f'[*] 3C数码价格监控系统: http://localhost:{port}')
    app.run(host='0.0.0.0', port=port, debug=debug)
