import json
import os
import logging
from datetime import datetime
from functools import wraps

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from scrapers import scrape_all

logger = logging.getLogger(__name__)

DATA_DIR = os.path.join(os.path.dirname(__file__), 'data')
os.makedirs(DATA_DIR, exist_ok=True)

CACHE_FILE = os.path.join(DATA_DIR, 'deals_cache.json')
SCHEDULE_LOG = os.path.join(DATA_DIR, 'schedule_log.json')

scheduler = BackgroundScheduler(daemon=True)
_last_result = None
_is_running = False


def get_last_result():
    global _last_result
    if _last_result:
        return _last_result
    return load_cache()


def load_cache():
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f'load cache failed: {e}')
    return None


def save_cache(data):
    try:
        with open(CACHE_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info('cache saved')
    except Exception as e:
        logger.error(f'save cache failed: {e}')


def log_schedule(status, detail=''):
    log = {'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'status': status, 'detail': detail}
    logs = []
    if os.path.exists(SCHEDULE_LOG):
        try:
            with open(SCHEDULE_LOG, 'r', encoding='utf-8') as f:
                logs = json.load(f)
        except Exception:
            logs = []
    logs.insert(0, log)
    logs = logs[:50]
    try:
        with open(SCHEDULE_LOG, 'w', encoding='utf-8') as f:
            json.dump(logs, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return log


def get_schedule_logs(limit=10):
    if os.path.exists(SCHEDULE_LOG):
        try:
            with open(SCHEDULE_LOG, 'r', encoding='utf-8') as f:
                logs = json.load(f)
            return logs[:limit]
        except Exception:
            return []
    return []


def scheduled_task(city='北京', keyword='优惠', max_page=2):
    global _last_result, _is_running
    if _is_running:
        logger.warning('task already running, skip')
        return
    _is_running = True
    try:
        logger.info(f'[scheduled] start: city={city} keyword="{keyword}"')
        result = scrape_all(keyword=keyword, city=city, max_page=max_page)
        _last_result = result
        save_cache(result)
        log_schedule('success', f'active={result["active_count"]} expired={result["expired_count"]}')
        logger.info(f'[scheduled] done: {result["active_count"]} active, {result["expired_count"]} expired')
    except Exception as e:
        logger.error(f'[scheduled] failed: {e}')
        log_schedule('error', str(e))
    finally:
        _is_running = False


def start_scheduler(city='北京', keyword='优惠', max_page=2, hour=6, minute=0):
    if scheduler.running:
        logger.warning('scheduler already running')
        return scheduler

    scheduler.add_job(
        scheduled_task,
        CronTrigger(hour=hour, minute=minute),
        args=[city, keyword, max_page],
        id='daily_deal_update',
        name='每日优惠更新',
        misfire_grace_time=3600,
    )

    scheduler.add_job(
        scheduled_task,
        CronTrigger(hour=hour, minute=minute + 30),
        args=[city, keyword, max_page],
        id='daily_deal_update_retry',
        name='每日优惠更新(重试)',
        misfire_grace_time=3600,
    )

    scheduler.start()
    logger.info(f'scheduler started: daily at {hour:02d}:{minute:02d} (retry +30min)')
    return scheduler


def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info('scheduler stopped')


def get_scheduler_status():
    jobs = scheduler.get_jobs()
    return {
        'running': scheduler.running,
        'jobs': [{'id': j.id, 'name': j.name, 'next_run': str(j.next_run_time)} for j in jobs],
    }
