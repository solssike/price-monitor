import os
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side


def export_price_report(products_with_prices, filepath=None):
    wb = Workbook()
    ws = wb.active
    ws.title = '价格监控报告'

    headers = ['商品名称', '型号', '平台', '当前价格(¥)', '券后价(¥)',
               '销量', '店铺', '标题', '状态', '采集时间']
    hfont = Font(name='Microsoft YaHei', bold=True, color='FFFFFF', size=10)
    hfill = PatternFill(start_color='2F5496', end_color='2F5496', fill_type='solid')
    halign = Alignment(horizontal='center', vertical='center')
    border = Border(
        left=Side('thin', 'B0B0B0'), right=Side('thin', 'B0B0B0'),
        top=Side('thin', 'B0B0B0'), bottom=Side('thin', 'B0B0B0'),
    )

    for col, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=col, value=h)
        c.font = hfont
        c.fill = hfill
        c.alignment = halign
        c.border = border

    platform_colors = {
        'jd': PatternFill(start_color='FFF0F0', end_color='FFF0F0', fill_type='solid'),
        'tmall': PatternFill(start_color='FFF5E6', end_color='FFF5E6', fill_type='solid'),
        'pdd': PatternFill(start_color='F0FFF0', end_color='F0FFF0', fill_type='solid'),
    }

    dfont = Font(name='Microsoft YaHei', size=10)
    pfont = Font(name='Microsoft YaHei', size=10, color='CC0000', bold=True)
    efont = Font(name='Microsoft YaHei', size=10, color='999999')

    row = 2
    for item in products_with_prices:
        platform = item.get('platform', '')
        is_used = item.get('is_used', 0)
        is_refurb = item.get('is_refurbished', 0)
        is_overseas = item.get('is_overseas', 0)
        is_invalid = is_used or is_refurb or is_overseas

        status = '国行正品'
        if is_used: status = '二手'
        elif is_refurb: status = '翻新'
        elif is_overseas: status = '海外版'

        row_data = [
            item.get('name', ''),
            item.get('model', ''),
            {'jd': '京东', 'tmall': '天猫', 'pdd': '拼多多'}.get(platform, platform),
            item.get('price', 0),
            item.get('coupon_price', 0),
            item.get('sales', 0),
            item.get('shop', ''),
            item.get('title', '')[:100],
            status,
            item.get('scraped_at', ''),
        ]

        for col, val in enumerate(row_data, 1):
            c = ws.cell(row=row, column=col, value=val)
            c.font = efont if is_invalid else dfont
            c.border = border
            c.alignment = Alignment(vertical='center', wrap_text=(col == 8))

            if not is_invalid:
                pf = platform_colors.get(platform)
                if pf:
                    c.fill = pf

            if col == 4:
                c.font = efont if is_invalid else pfont
                c.number_format = '#,##0.00'

        row += 1

    widths = [16, 20, 8, 14, 14, 10, 22, 50, 10, 18]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[chr(64 + i)].width = w
    ws.auto_filter.ref = f'A1:J{row - 1}'
    ws.freeze_panes = 'A2'

    if filepath:
        os.makedirs(os.path.dirname(filepath) or '.', exist_ok=True)
        wb.save(filepath)
        return filepath
    else:
        import io
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return buf


def export_price_drops(drops, filepath=None):
    wb = Workbook()
    ws = wb.active
    ws.title = '降价提醒清单'

    headers = ['时间', '商品', '型号', '平台', '原价(¥)', '现价(¥)',
               '降价金额(¥)', '降幅(%)', '店铺', '商品标题']
    hfont = Font(name='Microsoft YaHei', bold=True, color='FFFFFF', size=10)
    hfill = PatternFill(start_color='C00000', end_color='C00000', fill_type='solid')
    border = Border(
        left=Side('thin', 'B0B0B0'), right=Side('thin', 'B0B0B0'),
        top=Side('thin', 'B0B0B0'), bottom=Side('thin', 'B0B0B0'),
    )
    for col, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=col, value=h)
        c.font = hfont
        c.fill = hfill
        c.alignment = Alignment(horizontal='center', vertical='center')
        c.border = border

    dfont = Font(name='Microsoft YaHei', size=10)
    dfill = PatternFill(start_color='FFF2F2', end_color='FFF2F2', fill_type='solid')

    for i, d in enumerate(drops, 2):
        data = [
            d.get('logged_at', ''),
            d.get('product_name', ''),
            d.get('product_model', ''),
            {'jd': '京东', 'tmall': '天猫', 'pdd': '拼多多'}.get(d.get('platform', ''), d.get('platform', '')),
            d.get('old_price', 0),
            d.get('new_price', 0),
            d.get('drop_amount', 0),
            d.get('drop_percent', 0),
            d.get('shop', ''),
            d.get('title', '')[:80],
        ]
        for col, val in enumerate(data, 1):
            c = ws.cell(row=i, column=col, value=val)
            c.font = dfont
            c.border = border
            c.fill = dfill
            if col in (5, 6, 7):
                c.number_format = '#,##0.00'
            if col == 8:
                c.number_format = '0.00'

    widths = [18, 18, 20, 8, 12, 12, 12, 10, 22, 50]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[chr(64 + i)].width = w
    ws.auto_filter.ref = f'A1:J{len(drops) + 1}'
    ws.freeze_panes = 'A2'

    if filepath:
        os.makedirs(os.path.dirname(filepath) or '.', exist_ok=True)
        wb.save(filepath)
        return filepath
    else:
        import io
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return buf


def export_price_drops_txt(drops, filepath=None):
    lines = []
    lines.append('=' * 80)
    lines.append(f'降价提醒清单 - 导出时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
    lines.append(f'共计: {len(drops)} 条降价记录')
    lines.append('=' * 80)
    lines.append('')

    for d in drops:
        lines.append(f'时间:     {d.get("logged_at", "")}')
        lines.append(f'商品:     {d.get("product_name", "")} ({d.get("product_model", "")})')
        plat_name = {'jd': '京东', 'tmall': '天猫', 'pdd': '拼多多'}.get(d.get('platform', ''), d.get('platform', ''))
        lines.append(f'平台:     {plat_name}')
        lines.append(f'店铺:     {d.get("shop", "")}')
        lines.append(f'原价:     ¥{d.get("old_price", 0):.2f}')
        lines.append(f'现价:     ¥{d.get("new_price", 0):.2f}')
        lines.append(f'降价:     ¥{d.get("drop_amount", 0):.2f} ({d.get("drop_percent", 0):.2f}%)')
        lines.append(f'标题:     {d.get("title", "")[:80]}')
        lines.append('-' * 80)
        lines.append('')

    content = '\n'.join(lines)

    if filepath:
        os.makedirs(os.path.dirname(filepath) or '.', exist_ok=True)
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)
        return filepath
    return content
