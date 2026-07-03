# 3C数码价格监控系统

自动监控京东、天猫、拼多多三大平台的3C数码商品价格，屏蔽二手/翻新/海外版，提供降价提醒和定时采集。

## 功能

- **三平台采集**：京东 + 天猫 + 拼多多，专注3C数码国行全新商品
- **智能过滤**：自动识别并屏蔽二手、翻新、海外版、水货设备
- **价格监控**：记录历史价格，检测降价并生成文本日志
- **定时任务**：APScheduler 持久化保存，重启服务不丢失
- **批量导入**：支持多型号批量添加监控
- **自动清理**：SQLite 每90天自动清理过期数据
- **防封禁**：10组UA轮换 + 3~6秒随机延时 + 会话持久化
- **离线演示**：无外网时自动加载模拟商品数据展示完整界面

## 快速开始

```bash
cd /workspace/price-monitor
pip install -r requirements.txt
python app.py
# 访问 http://localhost:5002
```

## 项目结构

```
price-monitor/
├── app.py               # Flask主程序 + API路由
├── database.py          # SQLite数据库(建表/CRUD/自动清理)
├── scheduler.py         # APScheduler定时调度(持久化作业)
├── price_logger.py      # 降价检测 + 文本日志
├── exporter.py          # Excel/TXT导出
├── scrapers/
│   ├── __init__.py      # 爬虫入口
│   ├── base.py          # 基类(会话持久/UA池/延时/过滤)
│   ├── jd.py            # 京东爬虫
│   ├── tmall.py         # 天猫爬虫
│   └── pdd.py           # 拼多多爬虫
├── templates/
│   └── index.html       # 单页前端(监控面板/商品管理/降价提醒/设置)
├── static/style.css
├── data/                # SQLite数据库
├── logs/                # 降价文本日志
├── exports/             # 导出文件
├── requirements.txt
└── README.md
```

## 接口一览

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/products` | GET | 商品列表 |
| `/api/products` | POST | 添加商品 |
| `/api/products/batch` | POST | 批量导入 |
| `/api/products/<id>` | DELETE | 删除商品 |
| `/api/prices` | GET | 最新价格 |
| `/api/prices/history/<id>` | GET | 价格历史 |
| `/api/scrape` | POST | 手动采集 |
| `/api/scrape/preview` | POST | 预览采集结果 |
| `/api/drops` | GET | 降价记录 |
| `/api/drops/log` | GET | 降价日志文本 |
| `/api/export/prices` | POST | 导出价格报告 |
| `/api/export/drops` | POST | 导出降价提醒 |
| `/api/scheduler/start` | POST | 启动定时器 |
| `/api/scheduler/stop` | POST | 停止定时器 |
| `/api/db/cleanup` | POST | 手动清理旧数据 |

## 技术栈

- 后端: Python 3 + Flask + Requests + BeautifulSoup + APScheduler
- 前端: 原生 JS 单页应用 (无框架依赖)
- 数据: SQLite (WAL模式) + OpenPyXL 导出
