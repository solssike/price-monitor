import os
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side, numbers
from openpyxl.utils import get_column_letter


def export_deals_excel(result, filepath=None):
    wb = Workbook()

    # === Sheet 1: 优惠清单 ===
    ws = wb.active
    ws.title = '优惠清单'

    headers = ['平台', '商圈', '分类', '商品名称', '门市价(¥)', '团购价(¥)',
               '折扣', '已售', '店铺', '地址', '有效期至', '采集时间', '链接']
    header_font = Font(name='Microsoft YaHei', bold=True, color='FFFFFF', size=10)
    header_fill = PatternFill(start_color='2F5496', end_color='2F5496', fill_type='solid')
    header_align = Alignment(horizontal='center', vertical='center', wrap_text=True)
    thin_border = Border(
        left=Side('thin', 'B0B0B0'), right=Side('thin', 'B0B0B0'),
        top=Side('thin', 'B0B0B0'), bottom=Side('thin', 'B0B0B0'),
    )

    for col, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=col, value=h)
        c.font = header_font
        c.fill = header_fill
        c.alignment = header_align
        c.border = thin_border

    platform_fills = {
        'meituan': PatternFill(start_color='FFF0E0', end_color='FFF0E0', fill_type='solid'),
        'dianping': PatternFill(start_color='E8F0FE', end_color='E8F0FE', fill_type='solid'),
    }

    data_font = Font(name='Microsoft YaHei', size=10)
    price_font = Font(name='Microsoft YaHei', size=10, color='CC0000', bold=True)
    link_font = Font(name='Microsoft YaHei', size=10, color='0563C1', underline='single')
    expired_font = Font(name='Microsoft YaHei', size=10, color='999999')
    expired_fill = PatternFill(start_color='F0F0F0', end_color='F0F0F0', fill_type='solid')

    platform_names = {'meituan': '美团', 'dianping': '大众点评'}

    active = result.get('active', [])
    expired = result.get('expired', [])

    all_deals = [('active', d) for d in active] + [('expired', d) for d in expired]

    row = 2
    for status, deal in all_deals:
        plat = deal.get('platform', '')
        district = deal.get('district', '其他') or '其他'
        category = deal.get('category', '其他')
        title = deal.get('title', '')
        original_price = deal.get('original_price', 0)
        deal_price = deal.get('deal_price', 0)
        discount = deal.get('discount', 0)
        sales = deal.get('sales', 0)
        shop = deal.get('shop', '')
        address = deal.get('address', '')
        end_date = deal.get('end_date', '')
        scraped_at = deal.get('scraped_at', '')
        link = deal.get('url', '')

        row_data = [
            platform_names.get(plat, plat),
            district,
            category,
            title,
            original_price,
            deal_price,
            f'{discount:.1f}折' if discount and discount < 1 else f'{discount:.0f}折',
            sales,
            shop,
            address,
            end_date,
            scraped_at,
            link,
        ]

        is_dead = (status == 'expired')

        for col, val in enumerate(row_data, 1):
            c = ws.cell(row=row, column=col, value=val)
            c.font = data_font
            c.alignment = Alignment(vertical='center', wrap_text=(col == 4))
            c.border = thin_border

            if is_dead:
                c.font = expired_font
                c.fill = expired_fill
            else:
                pf = platform_fills.get(plat)
                if pf:
                    c.fill = pf

            if col == 6:
                c.font = price_font
                c.number_format = '#,##0.00'
            if col == 5:
                c.font = Font(name='Microsoft YaHei', size=10, color='888888', strike=True)
                c.number_format = '#,##0.00'
            if col in (8,):
                c.number_format = '#,##0'
            if col == 13 and link and not is_dead:
                c.font = link_font
                c.hyperlink = link

        row += 1

    ws.column_dimensions['A'].width = 10
    ws.column_dimensions['B'].width = 12
    ws.column_dimensions['C'].width = 10
    ws.column_dimensions['D'].width = 45
    ws.column_dimensions['E'].width = 12
    ws.column_dimensions['F'].width = 12
    ws.column_dimensions['G'].width = 10
    ws.column_dimensions['H'].width = 10
    ws.column_dimensions['I'].width = 18
    ws.column_dimensions['J'].width = 25
    ws.column_dimensions['K'].width = 14
    ws.column_dimensions['L'].width = 18
    ws.column_dimensions['M'].width = 35

    ws.auto_filter.ref = f'A1:M{row - 1}'
    ws.freeze_panes = 'A2'

    # === Sheet 2: 按商圈汇总 ===
    ws2 = wb.create_sheet('按商圈汇总')
    districts = result.get('districts', {})
    sum_headers = ['商圈', '优惠数量', '最低价(¥)', '平均价(¥)', '主要分类', '平台分布']
    for col, h in enumerate(sum_headers, 1):
        c = ws2.cell(row=1, column=col, value=h)
        c.font = header_font
        c.fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
        c.alignment = header_align
        c.border = thin_border

    row2 = 2
    platform_names_rev = {'meituan': '美团', 'dianping': '点评'}
    for dist, deals_list in sorted(districts.items()):
        prices = [d.get('deal_price', 0) for d in deals_list]
        cats = list(set(d.get('category', '其他') for d in deals_list))
        plats = list(set(platform_names_rev.get(d.get('platform', ''), d.get('platform', '')) for d in deals_list))
        min_p = min(prices) if prices else 0
        avg_p = round(sum(prices) / len(prices), 2) if prices else 0

        ws2.cell(row=row2, column=1, value=dist).font = data_font
        ws2.cell(row=row2, column=2, value=len(deals_list)).font = data_font
        c = ws2.cell(row=row2, column=3, value=min_p)
        c.font = price_font
        c.number_format = '#,##0.00'
        ws2.cell(row=row2, column=4, value=avg_p).font = data_font
        ws2.cell(row=row2, column=5, value='、'.join(cats[:4])).font = data_font
        ws2.cell(row=row2, column=6, value='、'.join(plats)).font = data_font
        for col in range(1, 7):
            ws2.cell(row=row2, column=col).border = thin_border
        row2 += 1

    ws2.column_dimensions['A'].width = 14
    ws2.column_dimensions['B'].width = 12
    ws2.column_dimensions['C'].width = 12
    ws2.column_dimensions['D'].width = 12
    ws2.column_dimensions['E'].width = 25
    ws2.column_dimensions['F'].width = 20

    # === Sheet 3: 采集日志 ===
    ws3 = wb.create_sheet('采集日志')
    log_headers = ['字段', '值']
    for col, h in enumerate(log_headers, 1):
        c = ws3.cell(row=1, column=col, value=h)
        c.font = header_font
        c.fill = PatternFill(start_color='7F7F7F', end_color='7F7F7F', fill_type='solid')
        c.border = thin_border

    log_data = [
        ('城市', result.get('city', '')),
        ('采集时间', result.get('scraped_at', '')),
        ('有效优惠数', str(result.get('active_count', 0))),
        ('已过期数', str(result.get('expired_count', 0))),
        ('涉及商圈', '、'.join(sorted(districts.keys()))),
        ('覆盖平台', '、'.join(platform_names.get(p, p) for p in result.get('platforms', []))),
    ]
    for i, (k, v) in enumerate(log_data, 2):
        ws3.cell(row=i, column=1, value=k).font = data_font
        ws3.cell(row=i, column=2, value=v).font = data_font
        ws3.cell(row=i, column=1).border = thin_border
        ws3.cell(row=i, column=2).border = thin_border

    ws3.column_dimensions['A'].width = 15
    ws3.column_dimensions['B'].width = 50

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
