import os
import json
import logging
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

import database as db
from scrapers import scrape_product
from price_logger import check_price_drops

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

scheduler = BackgroundScheduler(daemon=True)

JOB_FILE = os.path.join(os.path.dirname(__file__), 'data', 'scheduler_jobs.json')


def _save_jobs():
    try:
        jobs = []
        for j in scheduler.get_jobs():
            jobs.append({
                'id': j.id,
                'name': j.name,
                'interval_seconds': j.trigger.interval_length if hasattr(j.trigger, 'interval_length') else None,
                'next_run_time': str(j.next_run_time) if j.next_run_time else None,
            })
        with open(JOB_FILE, 'w', encoding='utf-8') as f:
            json.dump(jobs, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f'save jobs failed: {e}')


def _load_jobs():
    if not os.path.exists(JOB_FILE):
        return
    try:
        with open(JOB_FILE, 'r', encoding='utf-8') as f:
            jobs = json.load(f)
        for j in jobs:
            interval = j.get('interval_seconds', 10800)
            scheduler.add_job(
                run_monitor,
                IntervalTrigger(seconds=interval),
                id=j['id'],
                name=j['name'],
                replace_existing=True,
                misfire_grace_time=600,
            )
        logger.info(f'restored {len(jobs)} scheduled jobs')
    except Exception as e:
        logger.warning(f'load jobs failed: {e}')


def run_monitor():
    """Main monitoring task: scrape all active products and check price drops."""
    logger.info('[monitor] start')
    products = db.get_all_products(active_only=True)
    if not products:
        logger.info('[monitor] no active products')
        return

    for prod in products:
        pid = prod['id']
        try:
            items = scrape_product(prod['name'], prod['model'])

            for item in items:
                is_used = item.get('is_used', 0) or 0
                is_refurb = item.get('is_refurbished', 0) or 0
                is_overseas = item.get('is_overseas', 0) or 0

                is_valid = not (is_used or is_refurb or is_overseas)
                if is_valid:
                    db.add_price_record(
                        product_id=pid,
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

            check_price_drops(pid, items)
            logger.info(f'[monitor] product {pid} ({prod["name"]}): {len(items)} items')

        except Exception as e:
            logger.error(f'[monitor] product {pid} error: {e}')

    db.clean_old_data(days=90)
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    db.update_schedule_config(last_run_at=now)
    logger.info(f'[monitor] done')


def start_scheduler(interval_hours=3):
    if scheduler.running:
        logger.warning('scheduler already running')
        return scheduler

    interval_seconds = int(interval_hours * 3600)
    scheduler.add_job(
        run_monitor,
        IntervalTrigger(seconds=interval_seconds),
        id='price_monitor',
        name='价格监控任务',
        replace_existing=True,
        misfire_grace_time=600,
    )
    scheduler.start()
    _save_jobs()

    next_run = scheduler.get_job('price_monitor').next_run_time
    db.update_schedule_config(
        is_running=1,
        interval_hours=interval_hours,
        next_run_at=str(next_run) if next_run else '',
    )
    logger.info(f'scheduler started: every {interval_hours}h')
    return scheduler


def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
    db.update_schedule_config(is_running=0)
    _save_jobs()
    logger.info('scheduler stopped')


def restart_scheduler(interval_hours=3):
    global scheduler
    try:
        if scheduler.running:
            scheduler.shutdown(wait=False)
    except Exception:
        pass
    scheduler = BackgroundScheduler(daemon=True)
    start_scheduler(interval_hours)


def get_status():
    job = scheduler.get_job('price_monitor') if scheduler.running else None
    config = db.get_schedule_config()
    return {
        'running': scheduler.running,
        'interval_hours': config.get('interval_hours', 3),
        'last_run_at': config.get('last_run_at', ''),
        'next_run_at': str(job.next_run_time) if job and job.next_run_time else '',
        'products_count': len(db.get_all_products(active_only=True)),
    }
