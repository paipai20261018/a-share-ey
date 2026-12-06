# -*- coding: utf-8 -*-
"""
指数盈利收益率排行榜 数据抓取（A股 + 港股 + 全球）
盈利收益率 = 1 / PE × 100%
数据源：
  - 蛋卷基金 djapi/index_eva/dj            → A股宽基/行业/主题 + 港股指数 PE
  - 韭圈儿 ai2.jiucaishuo.com category=hy  → A股行业/主题指数 PE
  - 韭圈儿 category=jw                     → 全球主要宽基指数 PE（含印度 MSCI）
合并去重，剔除亏损(PE<=0)指数，按盈利收益率从高到低排序。
颜色分档：>10% 绿(低估) / 6.4%~10% 橙(中估) / <6.4% 红(高估)
每条记录带 mkt 字段：A股 / 港股 / 全球，前端按市场筛选并在表头区分。
"""
import json, os, datetime, urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TZ8 = datetime.timezone(datetime.timedelta(hours=8))
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36'
UA_J = {'User-Agent': UA, 'Accept': 'application/json',
        'Origin': 'https://funddb.cn', 'Referer': 'https://funddb.cn/'}

MKT_A, MKT_HK, MKT_G = 'A股', '港股', '全球'

# 蛋卷 dj 中属于港股的代码（不从 A股 源里取，单独作为港股源）
HK_CODES = {
    'HKHSI':    ('恒生指数',   '宽基'),
    'HKHSCEI':  ('国企指数',   '宽基'),
    'HSFML25':  ('香港大盘',   '宽基'),
    'SPHCMSHP': ('香港中小',   '宽基'),
    'HKHSTECH': ('恒生科技',   '主题'),
    'HKHSSCNE': ('港股新经济', '主题'),
}
# 韭圈儿 jw 全球主要宽基（含印度 MSCI）
GLOBAL_CODES = {
    'SPX.GI':      '标普500',
    'NDX.GI':      '纳指100',
    'DJI.GI':      '道琼斯',
    'FTSE.GI':     '英国富时100',
    'FCHI.GI':     '法国CAC40',
    'GDAXI.GI':    '德国DAX',
    'N225.GI':     '日经225',
    'KS11.GI':     '韩国综指',
    'AS51.GI':     '澳洲标普200',
    'IBOVESPA.GI': '巴西IBOV',
    'VNINDEX.GI':  '越南胡志明',
    'TWII.TW':     '台湾加权',
    '935600':      'MSCI印度',   # 蛋卷 dj 内代码，韭圈儿无；下方单独补
}
GJ_SKIP = {'980001.SZ'}  # 湾创100 属 A股主题，剔除

# 非 A 股指数代码/名称关键词（蛋卷 A股源里排除港股/海外/中概）
DJ_EXCLUDE_CODE = {'HKHSTECH','HKHSSCNE','HSFML25','HKHSCEI','HKHSI','SP500','NDX',
                   'SPACEVCP','CSPSADRP','SPCQVCP','SPHCMSHP','GDAXI','935600',
                   'CSIH30094','CSIH30269','CSI931157','CSI930740','CSI931142',
                   'CSI716567','CSI930782'}
DJ_EXCLUDE_NAME = ['中概互联','中国互联','恒生','国企指数','香港','标普','纳指','德国','印度','MSCI中国','50AH']
JCS_EXCLUDE_NAME = ['中国互联网']

# 宽基指数（规模/市场指数）
BROAD = {'沪深300','上证50','上证180','上证380','中证100','中证200','中证500','中证1000',
         '深证100','深证成指','创业板','创业板指','中小板指','国证A指','中证全指',
         '科创50','科创综指','深证300','上证红利'}
STRATEGY_KW = ['红利','价值','基本面','低波','成长','高股息','红利成长','央视','LV','优选','竞争','质量']
SW_KW = ['(申万)','Ⅱ(申万)']
INDUSTRY_KW = ['银行','证券','券商','保险','非银','房地产','煤炭','钢铁','有色','化工','医药',
               '医疗','军工','国防','传媒','电子','计算机','通信','食品饮料','白酒','家电',
               '汽车','机械','电力设备','公用事业','交通运输','建筑装饰','建材','基础化工',
               '农林牧渔','商贸零售','纺织服饰','社会服务','石油石化','环保','综合','金融地产',
               '全指能源','全指材料','全指工业','全指信息','全指可选','全指消费','全指公用','全指金融']


def get(url, headers=None, timeout=20):
    h = {'User-Agent': UA}
    if headers:
        h.update(headers)
    try:
        req = urllib.request.Request(url, headers=h)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode('utf-8', 'ignore')
    except Exception as e:
        print(f'  [warn] {url[:60]} {e}', flush=True)
        return None


def classify(name, code, ttype=None):
    if name in BROAD:
        return '宽基'
    if any(k in name for k in SW_KW):
        return '行业'
    if any(k in name for k in STRATEGY_KW):
        return '策略'
    if any(k in name for k in INDUSTRY_KW):
        return '行业'
    if ttype == '2':
        return '策略'
    if ttype == '3':
        return '主题'
    return '主题'


def mk_row(code, name, pe, pct, cat, src, mkt):
    if not pe or float(pe) <= 0:
        return None
    pe = float(pe)
    p = None
    if pct is not None:
        try:
            p = round(float(pct), 2)
        except (ValueError, TypeError):
            p = None
    return {
        'code': code, 'name': name, 'pe': round(pe, 2),
        'ey': round(100.0 / pe, 2),
        'pct': p, 'cat': cat, 'src': src, 'mkt': mkt,
    }


def fetch_danjuan():
    """蛋卷：A股宽基/行业/主题指数（剔除港股/海外/中概与亏损）"""
    txt = get('https://danjuanfunds.com/djapi/index_eva/dj')
    out = []
    if not txt:
        return out
    try:
        items = json.loads(txt)['data']['items']
    except Exception:
        return out
    for x in items:
        code = x.get('index_code', '')
        name = x.get('name', '')
        pe = x.get('pe')
        if code in DJ_EXCLUDE_CODE or any(k in name for k in DJ_EXCLUDE_NAME):
            continue
        pct_raw = x.get('pe_percentile')  # 0~1 小数，转百分数
        pct = round(float(pct_raw) * 100, 2) if pct_raw is not None else None
        r = mk_row(code, name, pe, pct, classify(name, code, x.get('ttype')), 'dj', MKT_A)
        if r:
            out.append(r)
    return out


def fetch_hk():
    """港股：蛋卷 dj 内 HK* 指数"""
    txt = get('https://danjuanfunds.com/djapi/index_eva/dj')
    out = []
    if not txt:
        return out
    try:
        items = json.loads(txt)['data']['items']
    except Exception:
        return out
    meta = {x.get('index_code'): x for x in items}
    for code, (name, cat) in HK_CODES.items():
        x = meta.get(code)
        if not x:
            continue
        pct_raw = x.get('pe_percentile')
        pct = round(float(pct_raw) * 100, 2) if pct_raw is not None else None
        r = mk_row(code, name, x.get('pe'), pct, cat, 'dj', MKT_HK)
        if r:
            out.append(r)
    return out


def fetch_jiucaishuo():
    """韭圈儿 hy：A股行业/主题指数"""
    txt = get('https://ai2.jiucaishuo.com/api/index-valuation?category=hy', UA_J)
    out = []
    if not txt:
        return out
    try:
        rows = json.loads(txt).get('rows', [])
    except Exception:
        return out
    for r in rows:
        code = r.get('code', '')
        name = r.get('name', '')
        if any(k in name for k in JCS_EXCLUDE_NAME):
            continue
        r0 = mk_row(code, name, r.get('pe'), r.get('pe_pct'), classify(name, code), 'jcs', MKT_A)
        if r0:
            out.append(r0)
    return out


def fetch_global():
    """韭圈儿 jw：全球主要宽基指数（pe_pct 本身为百分数）"""
    txt = get('https://ai2.jiucaishuo.com/api/index-valuation?category=jw', UA_J)
    out = []
    if not txt:
        return out
    try:
        rows = json.loads(txt).get('rows', [])
    except Exception:
        return out
    for r in rows:
        code = r.get('code', '')
        if code in GJ_SKIP:
            continue
        name = GLOBAL_CODES.get(code)
        if not name:
            continue
        # 台湾加权按地区口径保留名称，市场归为全球
        r0 = mk_row(code, name, r.get('pe'), r.get('pe_pct'), '宽基', 'jcs', MKT_G)
        if r0:
            out.append(r0)
    # 补印度 MSCI（蛋卷 dj 内 935600）
    txt2 = get('https://danjuanfunds.com/djapi/index_eva/dj')
    if txt2:
        try:
            for x in json.loads(txt2)['data']['items']:
                if x.get('index_code') == '935600':
                    pct_raw = x.get('pe_percentile')
                    pct = round(float(pct_raw) * 100, 2) if pct_raw is not None else None
                    r = mk_row('935600', 'MSCI印度', x.get('pe'), pct, '宽基', 'dj', MKT_G)
                    if r:
                        out.append(r)
                    break
        except Exception:
            pass
    return out


def norm_name(name):
    s = name.replace(' ', '').replace('Ⅱ', '').replace('(申万)', '').replace('（申万）', '')
    s = s.replace('中证', '').replace('全指', '').replace('CS', '').replace('指数', '')
    return s


def merge(groups):
    """合并去重：按市场分组内按名称/代码去重，蛋卷优先；全局按 EY 降序"""
    seen_name, seen_code, merged = {}, {}, []
    for grp in groups:
        for x in grp:
            key = (x['mkt'], norm_name(x['name']))
            if key in seen_name or (x['mkt'], x['code']) in seen_code:
                continue
            seen_name[key] = True
            seen_code[(x['mkt'], x['code'])] = True
            merged.append(x)
    merged.sort(key=lambda r: r['ey'], reverse=True)
    return merged


def ey_level(ey):
    if ey > 10:
        return {'label': '低估', 'cls': 'low'}
    if ey >= 6.4:
        return {'label': '中估', 'cls': 'mid'}
    return {'label': '高估', 'cls': 'high'}


def stats_of(rows):
    return {
        'count': len(rows),
        'low': sum(1 for r in rows if r['ey'] > 10),
        'mid': sum(1 for r in rows if 6.4 <= r['ey'] <= 10),
        'high': sum(1 for r in rows if r['ey'] < 6.4),
    }


def main():
    print('开始抓取指数盈利收益率（A股 + 港股 + 全球）...', flush=True)
    dj = fetch_danjuan()
    jcs = fetch_jiucaishuo()
    hk = fetch_hk()
    gl = fetch_global()
    print(f'  蛋卷A股 {len(dj)} / 韭圈儿A股 {len(jcs)} / 港股 {len(hk)} / 全球 {len(gl)}', flush=True)
    rows = merge([dj, jcs, hk, gl])
    print(f'  合并去重后 {len(rows)} 条', flush=True)

    for i, r in enumerate(rows):
        lv = ey_level(r['ey'])
        r['level'] = lv['label']
        r['cls'] = lv['cls']
        r['rank'] = i + 1

    by_mkt = {m: stats_of([r for r in rows if r['mkt'] == m]) for m in (MKT_A, MKT_HK, MKT_G)}
    now = datetime.datetime.now(TZ8)
    out = {
        'generated_at': now.strftime('%Y-%m-%d %H:%M (北京时间)'),
        'date': now.strftime('%Y-%m-%d'),
        'trade_date': now.strftime('%Y-%m-%d'),
        'count': len(rows),
        'source': '蛋卷基金（A股/港股） + 韭圈儿（A股行业/全球）',
        'method': '盈利收益率 = 1/PE × 100%；>10%绿(低估)、6.4%~10%橙(中估)、<6.4%红(高估)',
        'thresholds': {'low': 10, 'mid': 6.4},
        'markets': [MKT_A, MKT_HK, MKT_G],
        'stats': stats_of(rows),
        'stats_by_mkt': by_mkt,
        'rows': rows,
    }
    json.dump(out, open(os.path.join(BASE_DIR, 'data.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, separators=(',', ':'))
    print(f"已写出 data.json，{len(rows)} 个指数；低估{out['stats']['low']} 中估{out['stats']['mid']} 高估{out['stats']['high']}", flush=True)
    for m in (MKT_A, MKT_HK, MKT_G):
        print(f"  {m}: {by_mkt[m]}", flush=True)
    print('  前5:', [(r['name'], r['mkt'], r['ey']) for r in rows[:5]], flush=True)


if __name__ == '__main__':
    main()
