# 全网商品比价系统

一键比价淘宝、京东、拼多多，快速找到最低价商品。

## 功能特点

- **多平台比价**：自动搜索淘宝、京东、拼多多三大平台的公开商品数据
- **价格筛选**：自动标注最低价商品，支持按价格/销量排序、按平台筛选
- **券后价展示**：展示商品券后预估价格
- **数据导出**：一键导出带格式的 Excel 表格（含最低价高亮、平台分类、超链接）
- **反爬保护**：内置随机 User-Agent 轮换 + 请求延时（1-4s），降低被封风险
- **轻量部署**：Flask 后端 + 纯前端，单机可运行

## 快速开始

### 1. 安装依赖

```bash
cd price-compare
pip install -r requirements.txt
```

### 2. 启动服务

```bash
python app.py
```

访问 `http://localhost:5000`

### 3. 使用

1. 在搜索框输入商品关键词（如"iPhone 16 手机壳"）
2. 选择搜索页数（每平台 1-3 页）
3. 点击"搜索比价"，等待系统抓取三大平台数据
4. 查看比价结果，可按价格/销量排序，按平台筛选
5. 点击"导出 Excel"下载完整比价表格

## 项目结构

```
price-compare/
├── app.py              # Flask 主程序（路由+API）
├── scrapers.py         # 爬虫引擎（淘宝/京东/拼多多）
├── exporter.py         # Excel 导出模块
├── requirements.txt    # Python 依赖
├── templates/
│   └── index.html      # 前端页面
├── static/
│   └── style.css       # 样式文件
└── README.md           # 本文件
```

## 技术栈

- **后端**: Python 3 + Flask + Requests + BeautifulSoup
- **前端**: HTML5 + CSS3 + Vanilla JavaScript
- **数据导出**: OpenPyXL (Excel .xlsx)

## 重要提示

1. **仅抓取公开页面数据**，不涉及用户登录态、不爬取非公开接口
2. 内置**随机延时（1-4秒）**和 **User-Agent 轮换**，模拟正常浏览行为
3. 请**合理控制请求频率**，不要设置过高的页数
4. 各平台可能随时调整页面结构，如遇抓取失败请更新解析规则
5. 本工具仅供学习研究使用，请遵守各平台服务条款
