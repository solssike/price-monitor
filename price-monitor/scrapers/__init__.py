from .base import BaseScraper
from .jd import JDScraper
from .tmall import TmallScraper
from .pdd import PDDScraper


def get_scraper(name):
    scrapers = {
        'jd': JDScraper,
        'tmall': TmallScraper,
        'pdd': PDDScraper,
    }
    cls = scrapers.get(name)
    return cls() if cls else None


def scrape_product(product_name, model, platforms=None):
    results = []
    all_platforms = ['jd', 'tmall', 'pdd']
    for name in (platforms or all_platforms):
        scraper = get_scraper(name)
        if scraper:
            try:
                items = scraper.scrape(product_name, model)
                results.extend(items)
            except Exception as e:
                pass
    return results
