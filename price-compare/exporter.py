import os
import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter


def export_to_excel(items, filepath=None):
    wb = Workbook()
    ws = wb.active
    ws.title = '比价结果'

    headers = ['平台', '商品名称', '价格(¥)', '券后价(¥)', '销量', '店铺', '商品链接']
    header_font = Font(name='Microsoft YaHei', bold=True, color='FFFFFF', size=11)
    header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
    header_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

    thin_border = Border(
        left=Side(style='thin', color='B0B0B0'),
        right=Side(style='thin', color='B0B0B0'),
        top=Side(style='thin', color='B0B0B0'),
        bottom=Side(style='thin', color='B0B0B0'),
    )

    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = thin_border

    data_font = Font(name='Microsoft YaHei', size=10)
    link_font = Font(name='Microsoft YaHei', size=10, color='0563C1', underline='single')
    price_font = Font(name='Microsoft YaHei', size=10, color='CC0000', bold=True)

    platform_colors = {
        'taobao': PatternFill(start_color='FFF0E0', end_color='FFF0E0', fill_type='solid'),
        'jd': PatternFill(start_color='E8F0FE', end_color='E8F0FE', fill_type='solid'),
        'pdd': PatternFill(start_color='E8F5E9', end_color='E8F5E9', fill_type='solid'),
    }
    lowest_fill = PatternFill(start_color='FFD700', end_color='FFD700', fill_type='solid')

    if items:
        items_sorted = sorted(items, key=lambda x: x.get('price', 0))
        lowest_price = items_sorted[0].get('price', float('inf'))

    for row_idx, item in enumerate(items, 2):
        platform = item.get('platform', '')
        title = item.get('title', '')
        price = item.get('price', 0)
        coupon_price = item.get('coupon_price', 0)
        sales = item.get('sales', 0)
        shop = item.get('shop', '')
        link = item.get('link', '')

        row_data = [platform, title, price, coupon_price, sales, shop, link]

        for col, value in enumerate(row_data, 1):
            cell = ws.cell(row=row_idx, column=col, value=value)
            cell.font = data_font
            cell.border = thin_border
            cell.alignment = Alignment(vertical='center', wrap_text=(col == 2))

            pf = platform_colors.get(platform)
            if pf:
                cell.fill = pf

            if col == 3 and platform:
                if value == lowest_price:
                    cell.fill = lowest_fill
                    cell.font = price_font

            if col == 7 and value and isinstance(value, str) and value.startswith('http'):
                cell.font = link_font
                cell.hyperlink = value

    ws.column_dimensions['A'].width = 10
    ws.column_dimensions['B'].width = 50
    ws.column_dimensions['C'].width = 12
    ws.column_dimensions['D'].width = 12
    ws.column_dimensions['E'].width = 12
    ws.column_dimensions['F'].width = 20
    ws.column_dimensions['G'].width = 40

    ws.auto_filter.ref = f'A1:G{len(items) + 1}'

    ws.freeze_panes = 'A2'

    summary_sheet = wb.create_sheet('价格汇总')
    summary_sheet.column_dimensions['A'].width = 15
    summary_sheet.column_dimensions['B'].width = 20
    summary_sheet.column_dimensions['C'].width = 15

    sum_headers = ['平台', '商品数量', '最低价(¥)']
    for col, h in enumerate(sum_headers, 1):
        cell = summary_sheet.cell(row=1, column=col, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = thin_border

    platform_stats = {}
    for item in items:
        p = item.get('platform', 'unknown')
        if p not in platform_stats:
            platform_stats[p] = {'count': 0, 'prices': []}
        platform_stats[p]['count'] += 1
        platform_stats[p]['prices'].append(item.get('price', 0))

    row = 2
    for plat, stats in platform_stats.items():
        summary_sheet.cell(row=row, column=1, value=plat).border = thin_border
        summary_sheet.cell(row=row, column=1).font = data_font
        summary_sheet.cell(row=row, column=2, value=stats['count']).border = thin_border
        summary_sheet.cell(row=row, column=2).font = data_font
        min_price = min(stats['prices']) if stats['prices'] else 0
        cell = summary_sheet.cell(row=row, column=3, value=min_price)
        cell.font = price_font
        cell.border = thin_border
        row += 1

    if filepath:
        os.makedirs(os.path.dirname(filepath) if os.path.dirname(filepath) else '.', exist_ok=True)
        wb.save(filepath)
        return filepath
    else:
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        return output
