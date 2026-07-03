import os
import json
import threading
from datetime import datetime

from flask import Flask, render_template, request, jsonify, send_file

from scrapers import scrape_all
from exporter import export_deals_excel
from scheduler import (
    start_scheduler, stop_scheduler, get_scheduler_status,
    scheduled_task, get_last_result, get_schedule_logs,
    save_cache, load_cache,
)

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'local-deals-key-2025')
app.config['MAX_CONTENT_LENGTH'] = 32 * 1024 * 1024
app.config['JSON_AS_ASCII'] = False

RESULTS_DIR = os.path.join(os.path.dirname(__file__), 'exports')
os.makedirs(RESULTS_DIR, exist_ok=True)

_manual_scan_lock = threading.Lock()


def api_res(data=None, msg='ok', code=200):
    return jsonify({'code': code, 'msg': msg, 'data': data}), 200


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/deals', methods=['POST'])
def search_deals():
    body = request.get_json(silent=True) or {}
    keyword = body.get('keyword', '').strip()
    city = body.get('city', '北京')
    max_page = int(body.get('max_page', 2))

    max_page = max(1, min(max_page, 5))

    try:
        result = scrape_all(keyword=keyword, city=city, max_page=max_page)
        save_cache(result)
        return api_res(data={
            'active': result['active'],
            'expired': result['expired'],
            'active_count': result['active_count'],
            'expired_count': result['expired_count'],
            'districts': {k: len(v) for k, v in result['districts'].items()},
            'district_list': list(result['districts'].keys()),
            'platforms': result['platforms'],
            'categories': result['categories'],
            'scraped_at': result['scraped_at'],
            'city': result['city'],
            'total': result['total'],
        })
    except Exception as e:
        return api_res(msg=f'采集失败: {str(e)}', code=500)


@app.route('/api/deals/active')
def get_active_deals():
    result = get_last_result()
    if not result:
        return api_res(msg='暂无数据，请先搜索', code=404)

    district = request.args.get('district', '')
    platform = request.args.get('platform', '')
    category = request.args.get('category', '')
    sort_by = request.args.get('sort', 'price')
    sort_dir = request.args.get('dir', 'asc')

    deals = list(result['active'])
    if district:
        deals = [d for d in deals if d.get('district') == district]
    if platform:
        deals = [d for d in deals if d.get('platform') == platform]
    if category:
        deals = [d for d in deals if d.get('category') == category]

    reverse = sort_dir == 'desc'
    if sort_by == 'price':
        deals.sort(key=lambda x: x.get('deal_price', 0), reverse=reverse)
    elif sort_by == 'discount':
        deals.sort(key=lambda x: x.get('discount', 1), reverse=reverse)
    elif sort_by == 'sales':
        deals.sort(key=lambda x: x.get('sales', 0), reverse=reverse)
    elif sort_by == 'end_date':
        deals.sort(key=lambda x: x.get('end_date', ''), reverse=reverse)

    return api_res(data={
        'deals': deals,
        'count': len(deals),
        'filters': {'district': district, 'platform': platform, 'category': category},
    })


@app.route('/api/deals/districts')
def get_districts():
    result = get_last_result()
    if not result:
        return api_res(msg='暂无数据', code=404)

    districts = result.get('districts', {})
    data = []
    for name, deals in sorted(districts.items()):
        min_p = min((d.get('deal_price', 0) for d in deals), default=0)
        data.append({'name': name, 'count': len(deals), 'min_price': min_p})
    return api_res(data=data)


@app.route('/api/deals/expired')
def get_expired():
    result = get_last_result()
    if not result:
        return api_res(msg='暂无数据', code=404)
    return api_res(data={'expired': result['expired'], 'count': len(result['expired'])})


@app.route('/api/export', methods=['POST'])
def export_deals():
    body = request.get_json(silent=True) or {}
    include_expired = body.get('include_expired', False)

    result = get_last_result()
    if not result:
        return api_res(msg='暂无数据，请先搜索', code=404)

    if not include_expired:
        result = dict(result)
        result['active'] = result.get('active', [])
        result['expired'] = []
        districts = {}
        for d in result['active']:
            dist = d.get('district', '其他') or '其他'
            districts.setdefault(dist, []).append(d)
        result['districts'] = districts

    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f'优惠清单_{timestamp}.xlsx'
    filepath = os.path.join(RESULTS_DIR, filename)

    try:
        export_deals_excel(result, filepath=filepath)
    except Exception as e:
        return api_res(msg=f'导出失败: {str(e)}', code=500)

    return api_res(data={
        'filename': filename,
        'download_url': f'/api/download/{filename}',
        'count': len(result.get('active', [])),
    })


@app.route('/api/download/<filename>')
def download(filename):
    filepath = os.path.join(RESULTS_DIR, filename)
    if not os.path.exists(filepath):
        return api_res(msg='文件不存在', code=404)
    return send_file(
        filepath, as_attachment=True,
        download_name=filename,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@app.route('/api/scan', methods=['POST'])
def manual_scan():
    if not _manual_scan_lock.acquire(blocking=False):
        return api_res(msg='正在采集中，请稍候', code=429)

    try:
        body = request.get_json(silent=True) or {}
        city = body.get('city', '北京')
        keyword = body.get('keyword', '优惠')
        max_page = int(body.get('max_page', 2))

        def task():
            try:
                scheduled_task(city=city, keyword=keyword, max_page=max_page)
            finally:
                _manual_scan_lock.release()

        t = threading.Thread(target=task, daemon=True)
        t.start()
        return api_res(msg='开始后台采集')
    except Exception as e:
        _manual_scan_lock.release()
        return api_res(msg=str(e), code=500)


@app.route('/api/scan/status')
def scan_status():
    return api_res(data={
        'is_running': not _manual_scan_lock.acquire(blocking=False),
    })


@app.route('/api/scheduler/start', methods=['POST'])
def start_sched():
    body = request.get_json(silent=True) or {}
    city = body.get('city', '北京')
    keyword = body.get('keyword', '优惠')
    hour = int(body.get('hour', 6))
    minute = int(body.get('minute', 0))
    start_scheduler(city=city, keyword=keyword, max_page=2, hour=hour, minute=minute)
    return api_res(msg=f'定时任务已启动，每天 {hour:02d}:{minute:02d} 采集')


@app.route('/api/scheduler/stop', methods=['POST'])
def stop_sched():
    stop_scheduler()
    return api_res(msg='定时任务已停止')


@app.route('/api/scheduler/status')
def sched_status():
    s = get_scheduler_status()
    return api_res(data={
        'running': s['running'],
        'jobs': s['jobs'],
        'logs': get_schedule_logs(10),
    })


@app.route('/api/status')
def system_status():
    result = get_last_result()
    s = get_scheduler_status()
    return api_res(data={
        'scheduler_running': s['running'],
        'last_scan': result.get('scraped_at', '从未采集') if result else '从未采集',
        'active_count': result.get('active_count', 0) if result else 0,
        'expired_count': result.get('expired_count', 0) if result else 0,
        'districts': list(result.get('districts', {}).keys()) if result else [],
        'platforms': result.get('platforms', []) if result else [],
        'categories': result.get('categories', []) if result else [],
        'scheduler_logs': get_schedule_logs(5),
    })


@app.errorhandler(404)
def not_found(e):
    return api_res(msg='接口不存在', code=404)


@app.errorhandler(500)
def server_error(e):
    return api_res(msg='服务器错误', code=500)


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5001))
    debug = os.environ.get('DEBUG', 'false').lower() == 'true'
    print(f'[*] 本地优惠采集系统启动: http://localhost:{port}')
    app.run(host='0.0.0.0', port=port, debug=debug)
