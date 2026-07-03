import os
import io
import json
import threading
import uuid
from datetime import datetime
from functools import wraps

from flask import (Flask, render_template, request, jsonify,
                   send_file, session, redirect, url_for)
import openpyxl

from scrapers import search_all, sort_by_price, get_lowest_price, get_lowest_coupon_price
from exporter import export_to_excel

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'price-compare-secret-key-2025')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024
app.config['JSON_AS_ASCII'] = False

RESULTS_DIR = os.path.join(os.path.dirname(__file__), 'results')
os.makedirs(RESULTS_DIR, exist_ok=True)

search_cache = {}
cache_lock = threading.Lock()


def api_response(data=None, message='ok', status=200):
    return jsonify({'status': status, 'message': message, 'data': data}), 200


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/search', methods=['POST'])
def search():
    data = request.get_json(silent=True) or {}
    keyword = data.get('keyword', '').strip()
    max_page = int(data.get('max_page', 2))

    if not keyword:
        return api_response(message='请输入商品名称', status=400)

    max_page = max(1, min(max_page, 5))

    search_id = str(uuid.uuid4())[:8]
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    try:
        items = search_all(keyword, max_page_per_platform=max_page)
    except Exception as e:
        return api_response(message=f'搜索失败: {str(e)}', status=500)

    if not items:
        return api_response(message='未搜索到商品，请尝试其他关键词', status=404)

    items_sorted = sorted(items, key=lambda x: x.get('price', 0))
    lowest_price_item = items_sorted[0] if items_sorted else None

    platforms = list(set(it.get('platform') for it in items))

    with cache_lock:
        search_cache[search_id] = {
            'items': items,
            'keyword': keyword,
            'timestamp': timestamp,
        }

    result = {
        'search_id': search_id,
        'keyword': keyword,
        'total': len(items),
        'platforms': platforms,
        'timestamp': timestamp,
        'lowest_price_item': {
            'title': lowest_price_item.get('title', ''),
            'price': lowest_price_item.get('price', 0),
            'platform': lowest_price_item.get('platform', ''),
            'shop': lowest_price_item.get('shop', ''),
        } if lowest_price_item else None,
        'items': items,
    }

    return api_response(data=result)


@app.route('/api/export', methods=['POST'])
def export():
    data = request.get_json(silent=True) or {}
    search_id = data.get('search_id', '')

    with cache_lock:
        cache_entry = search_cache.get(search_id)

    if not cache_entry:
        return api_response(message='搜索结果已过期，请重新搜索', status=404)

    items = cache_entry['items']
    keyword = cache_entry['keyword']

    items_sorted = sorted(items, key=lambda x: x.get('price', 0))

    filename = f'比价结果_{keyword}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    filepath = os.path.join(RESULTS_DIR, filename)

    try:
        export_to_excel(items_sorted, filepath=filepath)
    except Exception as e:
        return api_response(message=f'导出失败: {str(e)}', status=500)

    return api_response(data={
        'filename': filename,
        'download_url': f'/api/download/{filename}',
        'total': len(items_sorted),
    })


@app.route('/api/download/<filename>')
def download(filename):
    filepath = os.path.join(RESULTS_DIR, filename)
    if not os.path.exists(filepath):
        return api_response(message='文件不存在或已过期', status=404)

    return send_file(
        filepath,
        as_attachment=True,
        download_name=filename,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@app.route('/api/clear_cache', methods=['POST'])
def clear_cache():
    with cache_lock:
        search_cache.clear()
    return api_response(message='缓存已清除')


@app.errorhandler(404)
def not_found(e):
    return api_response(message='接口不存在', status=404)


@app.errorhandler(500)
def server_error(e):
    return api_response(message='服务器内部错误', status=500)


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('DEBUG', 'false').lower() == 'true'
    print(f'[*] 比价系统启动: http://localhost:{port}')
    app.run(host='0.0.0.0', port=port, debug=debug)
