#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Author: leeyoshinari

import os
import time
import json
import random
import logging
import traceback
from utils.http_client import http, cffi_request
from utils.dispatcher import AsyncRoundRobinDispatcher
from settings import HTTP_HOST_CLOUD, HTTP_HOST_VERCEL, HTTP_HOST_NETLIFY, BASE_PATH


logger = logging.getLogger(__name__)
xueQiuCookiePath = os.path.join(BASE_PATH, 'xueqiu.txt')
# 完整题材白名单（不可拆）
FULL_TOPICS = {"虚拟现实", "增强现实", "混合现实", "工业互联网", "新能源车", "新材料"}
# 词头无效词（仅能删在开头）
SUFFIX_STARTWORDS = ("人形")
# 词尾无效词（仅能删在末尾）
SUFFIX_STOPWORDS = ("概念", "行业", "板块", "相关", "受益", "标的", "龙头")
# 结构性无效词（安全删除）
STRUCT_STOPWORDS = ("开发", "服务", "制造", "加工", "生产", "供应", "销售", "流通", "贸易", "商业", "工程", "装备",
                    "施工", "咨询", "检测", "运维", "系统", "平台", "方案", "设备", "装置", "部件", "组件", "模块")


def getStockRegion(code: str) -> str:
    if code.startswith("60") or code.startswith("68") or code.startswith("5"):
        return "sh"
    elif code.startswith("00") or code.startswith("30") or code.startswith("1"):
        return "sz"
    else:
        return ""


def getStockRegionNum(code: str) -> str:
    if code.startswith("60") or code.startswith("68") or code.startswith("5"):
        return "1"
    elif code.startswith("00") or code.startswith("30") or code.startswith("1"):
        return "0"
    else:
        return ""


# 核心清洗函数
def normalize_topic(name: str) -> str:
    name = name.strip()
    # 完整题材优先（不拆）
    for topic in FULL_TOPICS:
        if topic in name:
            return topic
    # 删除词头无效词
    for suffix in SUFFIX_STARTWORDS:
        if name.startswith(suffix):
            name = name[len(suffix) + 1:]
            break
    # 删除词尾无效词
    for suffix in SUFFIX_STOPWORDS:
        if name.endswith(suffix):
            name = name[:-len(suffix)]
            break
    # 删除结构性无效词（只删一次，防止过度）
    for word in STRUCT_STOPWORDS:
        if name.endswith(word):
            name = name[:-len(word)]
            break
    return name.strip()


# async def isOpenStock() -> bool:
#     url = 'https://w.sinajs.cn/?&list=market_status_cn'
#     header = {'Referer': 'https://finance.sina.com.cn', 'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36'}
#     res = await http.get(url, headers=header)
#     if res.status_code == 200:
#         if "未开盘" in res.text or '休市' in res.text:
#             return False
#         else:
#             return True
#     else:
#         return False


async def getStockZhuLiFundFromDongCai(code: str) -> float:
    '''获取东方财富当前股票的主力净流入'''
    '''https://data.eastmoney.com/stockdata/000045.html'''
    current_time = int(time.time() * 1000)
    rand = str(int(random.randint(10**17, 10**18 - 1) / 10))
    h = {
        "accept": "*/*",
        "accept-encoding": "gzip, deflate, br, zstd",
        "accept-language": "en,zh-CN;q=0.9,zh;q=0.8",
        "cache-control": "no-cache",
        "connection": "keep-alive",
        "cookie": "qgqp_b_id=652bf4c98a74e210088f372a17d4e27b; st_nvi=ulN5JAj9FUocz3p4klMME9f20; emshistory=%5B%22603777%22%5D; nid18=010d039dd427dc4d187090491f47d7ad; nid18_create_time=1764582801999; gviem=gSdeY51VWSuTzM3kWaagtf560; gviem_create_time=1764582801999; st_si=55269775884615; st_pvi=66803244437563; st_sp=2025-11-19%2014%3A19%3A16; st_inirUrl=https%3A%2F%2Fso.eastmoney.com%2Fnews%2Fs; st_sn=2; st_psi=20251201223210488-118000300905-0940816858; st_asi=delete",
        "host": "push2his.eastmoney.com",
        "pragma": "no-cache",
        "referer": "https://data.eastmoney.com/",
        "sec-ch-ua": '"Chromium";v="142", "Google Chrome";v="142", "Not_A Brand";v="99"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Windows"',
        "sec-fetch-dest": "script",
        "sec-fetch-mode": "no-cors",
        "sec-fetch-site": "same-site",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
    }
    url = f'https://push2.eastmoney.com/api/qt/stock/get?secid={getStockRegionNum(code)}.{code}&fields=f469,f137,f193,f140,f194,f143,f195,f146,f196,f149,f197,f470,f434,f454,f435,f455,f436,f456,f437,f457,f438,f458,f471,f459,f460,f461,f462,f463,f464,f465,f466,f467,f468,f170,f119,f291&ut=b2884a393a59ad64002292a3e90d46a5&cb=jQuery11230{rand}_{current_time}&_={current_time + 1}'
    res = await cffi_request(url, method="GET", headers=h)
    res_json = json.loads(res.text.split('(')[1].split(')')[0])
    return round(res_json['data']['f137'] / 10000, 2)


async def getStockZhuLiFundFromSina(code: str) -> float:
    '''获取新浪当前股票的主力净流入：https://quotes.sina.cn/hs/company/quotes/view/sz002261?autocallup=no&isfromsina=yes'''
    header = {'Referer': 'https://finance.sina.com.cn', 'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36'}
    url = f"https://hq.sinajs.cn/?list=zjlxn_{getStockRegion(code)}{code}"
    res = await http.get(url, headers=header)
    res_list = res.text.split(',')
    fund = round(float(res_list[22]) / 10000, 2)
    return fund


async def getStockZhuLiFundFromTencent(host: str, code: str) -> float:
    '''获取腾讯财经当前股票的主力净流入'''
    '''https://gu.qq.com/sz300274/gp'''
    current_day = time.strftime("%Y-%m-%d")
    header = {'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36'}
    url = f'https://proxy.finance.qq.com/cgi/cgi-bin/fundflow/hsfundtab?code={getStockRegion(code)}{code}&type=fiveDayFundFlow,todayFundFlow&klineNeedDay=20'
    if host and host.startswith('http'):
        param_data = {"url": url, "method": "GET", "headers": header}
        res = await http.post(f'{host}/api/proxy', json_data=param_data, headers={'Content-Type': 'application/json'})
    else:
        res = await http.get(url, headers=header)
    res_json = json.loads(res.text)
    if 'todayFundFlow' in res_json['data'] and 'mainNetIn' in res_json['data']['todayFundFlow']:
        fund = round(float(res_json['data']['todayFundFlow']['mainNetIn']) / 10000, 2)
    else:
        day_list = res_json['data']['fiveDayFundFlow']['DayMainNetInList']
        fund = next((round(float(item['mainNetIn']) / 10000, 2) for item in day_list if item['date'] == current_day), 0)
    return fund


async def getStockFundFlowFromDongCai(stockCode: str) -> dict[str, float]:
    '''从东方财富获取资金流向，最近10日'''
    '''https://data.eastmoney.com/zjlx/600067.html'''
    fflow = {}
    h = {
        "accept": "*/*",
        "accept-encoding": "gzip, deflate, br, zstd",
        "accept-language": "en,zh-CN;q=0.9,zh;q=0.8",
        "cache-control": "no-cache",
        "connection": "keep-alive",
        "cookie": "qgqp_b_id=652bf4c98a74e210088f372a17d4e27b; st_nvi=ulN5JAj9FUocz3p4klMME9f20; emshistory=%5B%22603777%22%5D; nid18=010d039dd427dc4d187090491f47d7ad; nid18_create_time=1764582801999; gviem=gSdeY51VWSuTzM3kWaagtf560; gviem_create_time=1764582801999; st_si=55269775884615; st_pvi=66803244437563; st_sp=2025-11-19%2014%3A19%3A16; st_inirUrl=https%3A%2F%2Fso.eastmoney.com%2Fnews%2Fs; st_sn=2; st_psi=20251201223210488-118000300905-0940816858; st_asi=delete",
        "host": "push2his.eastmoney.com",
        "pragma": "no-cache",
        "referer": "https://data.eastmoney.com/",
        "sec-ch-ua": '"Chromium";v="142", "Google Chrome";v="142", "Not_A Brand";v="99"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Windows"',
        "sec-fetch-dest": "script",
        "sec-fetch-mode": "no-cors",
        "sec-fetch-site": "same-site",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
    }
    url = f'https://push2his.eastmoney.com/api/qt/stock/fflow/daykline/get?secid={getStockRegionNum(stockCode)}.{stockCode}&fields1=f1,f2,f3,f7&fields2=f51,f52,f62,f63&lmt=10&ut=f057cbcbce2a86e2866ab8877db1d059&cb=cbrnd_F713A9A752FE43CA996C8E4BC0E854DB'
    res = await cffi_request(url, method="GET", headers=h)
    res_json = json.loads(res.text.split('(')[1].split(')')[0])
    klines = res_json['data']['klines']
    for k in klines:
        datas = k.split(',')
        fflow.update({datas[0].replace('-', ''): round(float(datas[1]) / 10000, 2)})
    return fflow


async def getStockOrderByFundFromSina(host: str, page_size: int, p: int) -> list[dict]:
    '''从新浪获取股票资金净流入排序, 分页从 0 开始'''
    '''https://gu.sina.cn/m/?vt=4&cid=76524&node_id=76524#/index/index'''
    fflow = []
    rand_num = time.strftime("%m%d%H%M%S")
    header = {'Referer': 'https://finance.sina.com.cn', 'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36'}
    url = f"https://cnrank.finance.sina.cn/getSymRankByNode?sort=rp_net&num={page_size}&hnew=1&hcnew=1&asc=0&node=hs&page={p + 1}&callback=hqccall{rand_num}"
    if host and host.startswith('http'):
        param_data = {"url": url, "method": "GET", "headers": header}
        res = await http.post(f'{host}/api/proxy', json_data=param_data, headers={'Content-Type': 'application/json'})
    else:
        res = await http.get(url, headers=header)
    res_json = json.loads(res.text.split('(')[1].split(')')[0])
    for k in res_json['data']:
        try:
            fund = round(float(k['rp_net']) / 10000, 2)
        except:
            fund = 0.0
        fflow.append({'code': k['code'], 'name': k['name'], 'fund': fund, 'total': res_json['total'], 'percent': float(k['percent']), 'price': float(k['price'])})
    return fflow


async def getStockOrderByFundFromTencent(host: str, page_size: int, p: int) -> list[dict]:
    '''从腾讯获取股票资金净流入排序, 分页从 0 开始'''
    '''网页：https://stockapp.finance.qq.com/mstats/#mod=list&id=hs_hsj&module=hs&type=hsj&sort=6&page=1&max=20'''
    fflow = []
    header = {'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36'}
    url = f'https://proxy.finance.qq.com/cgi/cgi-bin/rank/hs/getBoardRankList?_appver=11.17.0&board_code=aStock&sort_type=netMainIn&direct=down&offset={page_size * p}&count={page_size}'
    if host and host.startswith('http'):
        param_data = {"url": url, "method": "GET", "headers": header}
        res = await http.post(f'{host}/api/proxy', json_data=param_data, headers={'Content-Type': 'application/json'})
    else:
        res = await http.get(url, headers=header)
    res_json = json.loads(res.text)
    for k in res_json['data']['rank_list']:
        try:
            fund = float(k['zljlr'])
        except:
            fund = 0.0
        fflow.append({'code': k['code'][2:], 'name': k['name'], 'fund': fund, 'total': res_json['data']['total'], 'percent': float(k['zdf']), 'price': float(k['zxj'])})
    return fflow


async def getStockDaDanFromTencent(code: str) -> dict:
    '''获取买卖盘占比：https://gu.qq.com/sz300959/gp/dadan'''
    res = {}
    try:
        header = {'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36'}
        url = f'https://stock.gtimg.cn/data/index.php?appn=dadan&action=summary&c={getStockRegion(code)}{code}'
        res = await http.get(url, headers=header)
        res_json = res.text.split('],[')
        da_dan = res_json[9].split(',')
        total_num = float(da_dan[2].strip())
        buy_num = float(da_dan[4].strip())
        sale_num = float(da_dan[5].strip())
        m_num = float(da_dan[6].strip())
        res = {'b': round(buy_num / total_num * 100, 2), 's': round(sale_num / total_num * 100, 2), 'm': round(m_num / total_num * 100, 2)}
    except Exception as e:
        res = {'msg': type(e).__name__}
    return res


async def getStockDaDanFromSina(code: str) -> dict:
    '''从新浪获取买卖盘占比：https://vip.stock.finance.sina.com.cn/quotes_service/view/cn_bill.php?symbol=sz000534'''
    res = {}
    try:
        current_day = time.strftime("%Y-%m-%d")
        current_day = '2026-03-06'
        header = {'referer': 'https://vip.stock.finance.sina.com.cn/quotes_service/view/cn_bill.php',
                  'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36'}
        url = f'https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_Bill.GetBillSum?symbol={getStockRegion(code)}{code}&num=60&sort=ticktime&asc=0&volume=40000&amount=0&type=0&day={current_day}'
        res = await http.get(url, headers=header)
        res_json = json.loads(res.text)
        total_num = float(res_json[0]['totalvol'])
        buy_num = float(res_json[0]['kuvolume'])
        sale_num = float(res_json[0]['kdvolume'])
        m_num = float(res_json[0]['kevolume'])
        res = {'b': round(buy_num / total_num * 100, 2), 's': round(sale_num / total_num * 100, 2), 'm': round(m_num / total_num * 100, 2)}
    except Exception as e:
        res = {'msg': type(e).__name__}
    return res


async def getStockBanKuaiFromDOngCai(code: str) -> dict:
    '''从东方财富获取股票的板块、概念信息'''
    '''https://emweb.securities.eastmoney.com/pc_hsf10/pages/index.html?type=web&code=SH600693&color=b'''
    res = {}
    try:
        header = {'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36'}
        url = f'https://datacenter.eastmoney.com/securities/api/data/get?type=RPT_F10_CORETHEME_BOARDTYPE&sty=ALL&filter=(SECUCODE%3D%22{code}.{getStockRegion(code).upper()}%22)&p=1&ps=&sr=1&st=BOARD_RANK&source=HSF10&client=PC&v=02238{int(time.time() * 1000)}'
        res = await http.get(url, headers=header)
        res_json = json.loads(res.text)
        data_list = res_json['result']['data']
        region = ''
        industry = ''
        concept = []
        for d in data_list:
            if d['BOARD_TYPE'] == "行业" and d['BOARD_LEVEL'] == "1":
                industry = d['BOARD_NAME']
            elif d['BOARD_TYPE'] == "板块":
                region = d['BOARD_NAME'].replace("板块", "")
            else:
                a = d['BOARD_NAME']
                if ('昨日' in a or '连板' in a or '涨停' in a or '预增' in a or '预减' in a or '扭亏' in a or '财富热' in a or '百元股' in a or '次新股' in a or '最近' in a or 'ST股' in a or '0' in a or '创业' in a or '融资' in a or '沪股' in a or '转债' in a or '深股' in a or 'MSCI中国' in a or '标准普尔' in a or '富时罗素' in a or '证金持股' in a or '重仓' in a or '价值股' in a or '宁组合' in a or '茅指数' in a or '周期股' in a or '破发' in a):
                    continue
                concept.append(d['BOARD_NAME'].rstrip('_').strip())
        res = {'region': region, 'industry': industry, 'concept': ','.join(concept)}
    except Exception as e:
        res = {'msg': type(e).__name__}
    return res


async def getStockDivideData(day: str) -> list[dict]:
    '''从东方财富获取股票日历（除权、分红、派息等息）

    https://data.eastmoney.com/gsrl/nbjb.html?id=17

    :params day: 当天的数据, 日期格式: 2026-11-20
    '''
    result = []
    try:
        h = {
            "accept": "*/*",
            "accept-encoding": "gzip, deflate, br, zstd",
            "accept-language": "en,zh-CN;q=0.9,zh;q=0.8",
            "cache-control": "no-cache",
            "connection": "keep-alive",
            "cookie": "qgqp_b_id=652bf4c98a74e210088f372a17d4e27b; st_nvi=ulN5JAj9FUocz3p4klMME9f20; emshistory=%5B%22603777%22%5D; nid18=010d039dd427dc4d187090491f47d7ad; nid18_create_time=1764582801999; gviem=gSdeY51VWSuTzM3kWaagtf560; gviem_create_time=1764582801999; st_si=55269775884615; st_pvi=66803244437563; st_sp=2025-11-19%2014%3A19%3A16; st_inirUrl=https%3A%2F%2Fso.eastmoney.com%2Fnews%2Fs; st_sn=2; st_psi=20251201223210488-118000300905-0940816858; st_asi=delete",
            "host": "datacenter-web.eastmoney.com",
            "pragma": "no-cache",
            "referer": "https://data.eastmoney.com/",
            "sec-ch-ua": '"Chromium";v="142", "Google Chrome";v="142", "Not_A Brand";v="99"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Windows"',
            "sec-fetch-dest": "script",
            "sec-fetch-mode": "no-cors",
            "sec-fetch-site": "same-site",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
        }
        url = f"https://datacenter-web.eastmoney.com/api/data/v1/get?callback=jQuery112308645994508564511_{int(time.time() * 1000)}&sortColumns=SECUCODE&sortTypes=1&pageSize=50&pageNumber=1&columns=ALL&source=WEB&client=WEB&reportName=RPT_CALENDER_YEARQUARTER_ASSIGNSCHEME&filter=(%7CEX_DIVIDEND_DATE%3D%27{day}%27)(%7CPAY_CASH_DATE%3D%27{day}%27)"
        res = await cffi_request(url, method="GET", headers=h)
        if res.status_code == 200:
            res_json = json.loads('{' + res.text.split("({")[1].split("})")[0] + '}')
            data = res_json['result']['data']
            for r in data:
                PAY_CASH_DATE = r['PAY_CASH_DATE']
                EX_DIVIDEND_DATE = r['EX_DIVIDEND_DATE']
                if day in PAY_CASH_DATE or day in EX_DIVIDEND_DATE:
                    result.append({'name': r['SECURITY_NAME_ABBR'], 'code': r['SECURITY_CODE'], 'content': r['HOLDERS_PUBLISH_CONTENT']})
                    logger.info(f"divide: {r['SECURITY_NAME_ABBR']} - {r['SECURITY_CODE']} - {r['HOLDERS_PUBLISH_CONTENT']} - {r['EXECUTE_CONTENT']} - {r['ASSIGN_PROGRESS']}")
    except:
        logger.error(traceback.format_exc())
    return result


async def getStockDetailFromXueQiu(host: str, code: str) -> dict:
    """从雪球中获取单个股票数据，成交额、市值、市盈率

    https://www.xueqiu.com/hq/detail?type=sha&market=CN&first_name=0&second_name=1

    :params code: str 股票代码
    """
    header = {"host": "stock.xueqiu.com", "Referer": "https://www.xueqiu.com/",
              "cookie": "cookiesu=141775365190148; device_id=8fc5b1eaa2f27255f3a57e733348dad7; xq_a_token=d503b3910f0762d59ff11336e26e4f451c79a533; xqat=d503b3910f0762d59ff11336e26e4f451c79a533; xq_r_token=c91675d78f7249547546a492cd800b47017c2fcb; xq_id_token=eyJ0eXAiOiJKV1QiLCJhbGciOiJSUzI1NiJ9.eyJ1aWQiOi0xLCJpc3MiOiJ1YyIsImV4cCI6MTc5NzkwMjg4NywiY3RtIjoxNzk1Njk0MjE5MDQ5LCJjaWQiOiJkOWQwbjRBWnVwIn0.XPG6HGrhCBK8XfgUepWjMSKJFLwJnEn04yfaQ50xAITQ1zGrLV2RscnGjrRcAZ6jXohv8xXQHRx-BI3xaI1KbpXH-0z3-RMovrGcBityHBS2_DoEJcRLunZBw73yiS2dhZ3UyT5JMvJF2UWt3lM8LvA2H9hSXdtz58Mhiu6aTxw6VnMfadVoedLcQVm4C84E_2MIoURshw5-ufNU9pHua0MVsOWxxog8MGgsymoRD1zB4YnM2qa0dTB13s57iC78AvFP4vT-FVJBVvPS1QCfDgsZdYdCBB9NP37HcgE_EJX1KAEB9E6SWVmeL8Bb_whqwI6idXChQOjhfmqA4T8UKA; HMACCOUNT=D4B8C27E984096B5; Hm_lpvt_1db88642e346389874251b5a1eded6e3=1795694277",
              "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"}
    url = f"https://stock.xueqiu.com/v5/stock/quote.json?symbol={getStockRegion(code).upper()}{code}&extend=detail"
    if host and host.startswith('http'):
        param_data = {"url": url, "method": "GET", "headers": header}
        res = await http.post(f'{host}/api/proxy', json_data=param_data, headers={})
    else:
        res = await http.get(url, headers=header)
    res_json = json.loads(res.text)
    r: dict = res_json['data']['quote']
    capital = round(r['market_capital'] / 100000000, 2)   # 总市值(亿)
    shares = round(r['total_shares'] / 100000000, 2)      # 总股数(亿)
    amount = round(r['amount'] / 100000000, 2)            # 成交额(亿)
    pe_ttm = round(r['pe_ttm'], 2) if r['pe_ttm'] else r['pe_ttm']       # 市盈率(TTM)
    pb_ttm = round(r['pb'], 2) if r['pb'] else r['pb']       # 市净率(TTM)
    dividend_yield = round(r['dividend_yield'], 2) if r['dividend_yield'] else r['dividend_yield']       # 股息率(TTM)
    return {'capital': capital, 'shares': shares, 'amount': amount, 'pe_ttm': pe_ttm, 'pb_ttm': pb_ttm, 'dividend_yield': dividend_yield}


async def getXueQiuCookie() -> str:
    header = {
        "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/jxl,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
        "accept-language": "zh-CN,zh;q=0.9",
        "priority": "u=0, i",
        "sec-ch-ua": '"Google Chrome";v="159", "Not/A)Brand";v="8", "Chromium";v="159"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"macOS"',
        "sec-fetch-dest": "document",
        "sec-fetch-mode": "navigate",
        "sec-fetch-site": "none",
        "sec-fetch-user": "?1",
        "upgrade-insecure-requests": "1",
        "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36",
    }
    codes = ['sz301660', 'sh603448', 'sz001381', 'sh688836', 'sz301677']
    url = f'https://www.xueqiu.com/S/{codes[int(time.time()) % 5]}'
    res = await cffi_request(url, headers=header)
    cookie = "; ".join(f"{k}={v}" for k, v in res.cookies.items())
    with open(xueQiuCookiePath, 'w', encoding='utf-8') as f:
        f.write(cookie)
    logger.info(f"Get XueQiu cookie success - {cookie}")
    return cookie


async def getStockDetailListFromXueQiu(host: str, page: int) -> list[dict]:
    """从雪球中获取股票数据，成交额、市值、市盈率, 一页一页的批量

    https://www.xueqiu.com/hq/detail?type=sha&market=CN&first_name=0&second_name=1

    :params page: int 第几页
    """
    if os.path.exists(xueQiuCookiePath):
        with open(xueQiuCookiePath, 'r', encoding='utf-8') as f:
            cookie = f.read()
    else:
        cookie = await getXueQiuCookie()
    result = []
    header = {"host": "stock.xueqiu.com", "Referer": "https://www.xueqiu.com/", "cookie": cookie,
              "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"}
    url = f"https://stock.xueqiu.com/v5/stock/screener/quote/list.json?page={page}&size=60&order=desc&order_by=percent&market=CN&type=sh_sz"
    if host and host.startswith('http'):
        param_data = {"url": url, "method": "GET", "headers": header}
        res = await http.post(f'{host}/api/proxy', json_data=param_data, headers={})
    else:
        res = await http.get(url, headers=header)
    res_json = json.loads(res.text)
    for r in res_json['data']['list']:
        code = r['symbol'][2:]
        capital = round(r['market_capital'] / 100000000, 2)   # 总市值(亿)
        shares = round(r['total_shares'] / 100000000, 2)      # 总股数(亿)
        amount = round(r['amount'] / 100000000, 2)            # 成交额(亿)
        pe_ttm = round(r['pe_ttm'], 2) if r['pe_ttm'] else r['pe_ttm']       # 市盈率(TTM)
        pb_ttm = round(r['pb_ttm'], 2) if r['pb_ttm'] else r['pb_ttm']       # 市净率(TTM)
        dividend_yield = round(r['dividend_yield'], 2) if r['dividend_yield'] else r['dividend_yield']       # 股息率(TTM)
        result.append({'total': res_json['data']['count'], 'code': code, 'capital': capital, 'shares': shares, 'amount': amount, 'pe_ttm': pe_ttm, 'pb_ttm': pb_ttm, 'dividend_yield': dividend_yield})
    return result


async def getStockZhuLiFundFromTencentLocal(code: str) -> float:
    return await getStockZhuLiFundFromTencent('', code)


async def getStockZhuLiFundFromTencentCloud(code: str) -> float:
    return await getStockZhuLiFundFromTencent(HTTP_HOST_CLOUD, code)


async def getStockZhuLiFundFromTencentVercel(code: str) -> float:
    return await getStockZhuLiFundFromTencent(HTTP_HOST_VERCEL, code)


async def getStockZhuLiFundFromTencentNetlify(code: str) -> float:
    return await getStockZhuLiFundFromTencent(HTTP_HOST_NETLIFY, code)


async def getStockZhuLiFundOrderFromTencentLocal(page_size: int, p: int) -> list[dict]:
    return await getStockOrderByFundFromTencent('', page_size, p)


async def getStockZhuLiFundOrderFromTencentCloud(page_size: int, p: int) -> list[dict]:
    return await getStockOrderByFundFromTencent(HTTP_HOST_CLOUD, page_size, p)


async def getStockZhuLiFundOrderFromTencentVercel(page_size: int, p: int) -> list[dict]:
    return await getStockOrderByFundFromTencent(HTTP_HOST_VERCEL, page_size, p)


async def getStockZhuLiFundOrderFromTencentNetlify(page_size: int, p: int) -> list[dict]:
    return await getStockOrderByFundFromTencent(HTTP_HOST_NETLIFY, page_size, p)


async def getStockDetailListFromLocal(page: int) -> list[dict]:
    return await getStockDetailListFromXueQiu('', page)


async def getStockDetailListFromCloud(page: int) -> list[dict]:
    return await getStockDetailListFromXueQiu(HTTP_HOST_CLOUD, page)


async def getStockDetailListFromVercel(page: int) -> list[dict]:
    return await getStockDetailListFromXueQiu(HTTP_HOST_VERCEL, page)


async def getStockDetailListFromNetlify(page: int) -> list[dict]:
    return await getStockDetailListFromXueQiu(HTTP_HOST_NETLIFY, page)


async def getStockDetailFromLocal(code: str) -> dict:
    return await getStockDetailFromXueQiu('', code)


async def getStockDetailFromCloud(code: str) -> dict:
    return await getStockDetailFromXueQiu(HTTP_HOST_CLOUD, code)


async def getStockDetailFromVercel(code: str) -> dict:
    return await getStockDetailFromXueQiu(HTTP_HOST_VERCEL, code)


async def getStockDetailFromNetlify(code: str) -> dict:
    return await getStockDetailFromXueQiu(HTTP_HOST_NETLIFY, code)


stockZhuLiFundList = [getStockZhuLiFundFromTencentLocal, getStockZhuLiFundFromDongCai, getStockZhuLiFundFromTencentCloud, getStockZhuLiFundFromTencentVercel, getStockZhuLiFundFromTencentNetlify]
fund_dispatcher = AsyncRoundRobinDispatcher(methods=stockZhuLiFundList, max_retries=3, timeout=60, cooldown=120, name="ZhuLiFundDispatcher")
stockFundOrderList = [getStockZhuLiFundOrderFromTencentLocal, getStockZhuLiFundOrderFromTencentCloud, getStockZhuLiFundOrderFromTencentVercel, getStockZhuLiFundOrderFromTencentNetlify]
fund_order_dispatcher = AsyncRoundRobinDispatcher(methods=stockFundOrderList, max_retries=3, timeout=60, cooldown=120, name="ZhuLiFundOrderDispatcher")
stockDetailListList = [getStockDetailListFromLocal, getStockDetailListFromCloud, getStockDetailListFromVercel, getStockDetailListFromNetlify]
stock_detail_list_dispatcher = AsyncRoundRobinDispatcher(methods=stockDetailListList, max_retries=3, timeout=60, cooldown=120, name="StockDetailListDispatcher")
stockDetailList = [getStockDetailFromLocal, getStockDetailFromCloud, getStockDetailFromVercel, getStockDetailFromNetlify]
stock_detail_dispatcher = AsyncRoundRobinDispatcher(methods=stockDetailList, max_retries=3, timeout=60, cooldown=120, name="StockDetailDispatcher")


async def getStockZhuLiFund(*args, **kwargs) -> float:
    """获取单个股票的主力资金

    :params code: code
    """
    return await fund_dispatcher.call(*args, **kwargs)


async def getStockZhuLiFundOrder(*args, **kwargs) -> list[dict]:
    """获取整个市场的主力资金

    :params page_size: int 每页大小
    :params p: int 第几页
    """
    return await fund_order_dispatcher.call(*args, **kwargs)


async def getStockDetailList(*args, **kwargs) -> list[dict]:
    """获取股票数据，成交额、市值、市盈率、市净率

    :params page: int 第几页
    """
    return await stock_detail_list_dispatcher.call(*args, **kwargs)


async def getStockDetail(*args, **kwargs) -> dict:
    """获取股票数据，成交额、市值、市盈率、市净率

    :params code: str 股票代码
    """
    return await stock_detail_dispatcher.call(*args, **kwargs)
