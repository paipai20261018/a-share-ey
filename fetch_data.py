# -*- coding: utf-8 -*-
"""
A股指数盈利收益率排行榜 数据抓取
盈利收益率 = 1 / PE × 100%
数据源：
  - 蛋卷基金 djapi/index_eva/dj         → A股宽基/行业/主题指数 PE（63个，取A股部分）
  - 韭圈儿 ai2.jiucaishuo.com category=hy → A股行业/主题指数 PE（94个）
合并去重，剔除港股/海外/中概与亏损(PE<=0)指数，按盈利收益率从高到低排序。
颜色分档：>10% 绿(低估) / 6.4%~10% 橙(中估) / <6.4% 红(高估)
"""
import json, os, datetime, urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TZ8 = datetime.timezone(datetime.timedelta(hours=8))
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36'
UA_J = {'User-Agent': UA, 'Accept': 'application/json',
        'Origin': 'https://funddb.cn', 'Referer': 'https://funddb.cn/'}

# 非 A 股指数代码/名称关键词（蛋卷）：港股、海外、中概、全球
DJ_EXCLUDE_CODE = {'HKHSTECH','HKHSSCNE','HSFML25','HKHSCEI','HKHSI','SP500','NDX',
                   'SPACEVCP','CSPSADRP','SPCQVCP','SPHCMSHP','GDAXI','935600',
                   'CSIH30094','CSIH30269','CSI931157','CSI930740','CSI931142',
                   'CSI716567','CSI930782'}  # 港股/海外/部分中概/海外策略
DJ_EXCLUDE_NAME = ['中概互联','中国互联','恒生','国企指数','香港','标普','纳指','德国','印度','MSCI中国','50AH']
# 韭圈儿 hy 中非 A 股/中概
JCS_EXCLUDE_NAME = ['中国互联网']

# 宽基指数（规模/市场指数）—— 蛋卷 ttype=1 且是境内宽基
BROAD = {'沪深300','上证50','上证180','上证380','中证100','中证200','中证500','中证1000',
         '深证100','深证成指','创业板','创业板指','中小板指','国证A指','中证全指',
         '科创50','科创综指','深证300','上证红利'}
# 策略指数（红利/价值/基本面/低波等）
STRATEGY_KW = ['红利','价值','基本面','低波','成长','高股息','红利成长','央视','LV','优选','竞争','质量']
# 申万一级行业
SW_KW = ['(申万)','Ⅱ(申万)']
# 明确的行业指数（非申万命名）—— 归为行业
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
    # 策略优先于行业（如"中证红利"属策略，"300价值"属策略）
    if any(k in name for k in STRATEGY_KW):
        return '策略'
    if any(k in name for k in INDUSTRY_KW):
        return '行业'
    if ttype == '2':
        return '策略'
    if ttype == '3':
        return '主题'
    return '主题'


def fetch_danjuan():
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
        if not pe or pe <= 0:
            continue
        # 蛋卷 pe_percentile 为 0~1 小数，转为百分数
        pct_raw = x.get('pe_percentile')
        pct = round(float(pct_raw) * 100, 2) if pct_raw is not None else None
        out.append({
            'code': code, 'name': name, 'pe': round(float(pe), 2),
            'ey': round(100.0 / float(pe), 2),
            'pct': pct,
            'cat': classify(name, code, x.get('ttype')),
            'src': 'dj',
        })
    return out


def fetch_jiucaishuo():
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
        pe = r.get('pe')
        if any(k in name for k in JCS_EXCLUDE_NAME):
            continue
        if not pe or pe <= 0:
            continue
        pct = r.get('pe_pct')
        out.append({
            'code': code, 'name': name, 'pe': round(float(pe), 2),
            'ey': round(100.0 / float(pe), 2),
            'pct': round(float(pct), 2) if pct is not None else None,
            'cat': classify(name, code),
            'src': 'jcs',
        })
    return out


def norm_name(name):
    """用于去重的名称标准化：去空格、括号内容、简称后缀"""
    s = name.replace(' ', '').replace('Ⅱ', '').replace('(申万)', '').replace('（申万）', '')
    s = s.replace('中证', '').replace('全指', '').replace('CS', '').replace('指数', '')
    return s


def merge(dj, jcs):
    """合并去重：蛋卷优先，韭圈儿补充；按标准化名称+代码去重"""
    seen_name = {}
    seen_code = {}
    merged = []
    # 蛋卷优先
    for x in dj:
        key = norm_name(x['name'])
        if key in seen_name or x['code'] in seen_code:
            continue
        seen_name[key] = True
        seen_code[x['code']] = True
        merged.append(x)
    # 韭圈儿补充
    for x in jcs:
        key = norm_name(x['name'])
        if key in seen_name or x['code'] in seen_code:
            continue
        seen_name[key] = True
        seen_code[x['code']] = True
        merged.append(x)
    # 按盈利收益率从高到低
    merged.sort(key=lambda r: r['ey'], reverse=True)
    return merged


def ey_level(ey):
    if ey > 10:
        return {'label': '低估', 'cls': 'low'}
    if ey >= 6.4:
        return {'label': '中估', 'cls': 'mid'}
    return {'label': '高估', 'cls': 'high'}


def main():
    print('开始抓取A股指数盈利收益率...', flush=True)
    dj = fetch_danjuan()
    jcs = fetch_jiucaishuo()
    print(f'  蛋卷A股 {len(dj)} 条 / 韭圈儿 {len(jcs)} 条', flush=True)
    rows = merge(dj, jcs)
    print(f'  合并去重后 {len(rows)} 条', flush=True)

    for i, r in enumerate(rows):
        lv = ey_level(r['ey'])
        r['level'] = lv['label']
        r['cls'] = lv['cls']
        r['rank'] = i + 1

    now = datetime.datetime.now(TZ8)
    out = {
        'generated_at': now.strftime('%Y-%m-%d %H:%M (北京时间)'),
        'date': now.strftime('%Y-%m-%d'),
        'trade_date': now.strftime('%Y-%m-%d'),
        'count': len(rows),
        'source': '蛋卷基金 + 韭圈儿',
        'method': '盈利收益率 = 1/PE × 100%；>10%绿(低估)、6.4%~10%橙(中估)、<6.4%红(高估)',
        'thresholds': {'low': 10, 'mid': 6.4},
        'stats': {
            'low': sum(1 for r in rows if r['ey'] > 10),
            'mid': sum(1 for r in rows if 6.4 <= r['ey'] <= 10),
            'high': sum(1 for r in rows if r['ey'] < 6.4),
        },
        'rows': rows,
    }
    json.dump(out, open(os.path.join(BASE_DIR, 'data.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, separators=(',', ':'))
    print(f"已写出 data.json，{len(rows)} 个指数；低估{out['stats']['low']} 中估{out['stats']['mid']} 高估{out['stats']['high']}", flush=True)
    print('  前5:', [(r['name'], r['ey']) for r in rows[:5]], flush=True)
    print('  后5:', [(r['name'], r['ey']) for r in rows[-5:]], flush=True)


if __name__ == '__main__':
    main()
