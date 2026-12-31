#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Author: leeyoshinari
from typing import Optional

# 默认策略参数
DEFAULT_PARAMS = {
    'base_amount': 10000,    # 底仓金额

    # 底仓买入：连续下跌条件
    'm_drop_days': 9,

    # 在最近几天内找到最低点
    'lookback_days': 3,

    # 下跌幅度分类
    # 硬止损点
    'max_loss_pct': 0.1,
    # 当买入后 default_hold_days 天内跌幅在5%以内，以跌幅 default_loss_pct 作为止损点
    'default_hold_days': 4,
    'default_loss_pct': 0.03,
    # 从最近高点下跌幅度 <= shallow_drop_pct，认为回调幅度不大，要求站上5日线；
    'shallow_drop_pct': 0.15,

    # 底仓买入量比阈值
    'buy_qrr_threshold': 1.1,
    # 上影线占比
    'up_shadow_ratio': 0.4,

    # 底仓买入前：最近最低点往前持续缩量
    # 判断最低点当天、最低点前1天、最低点前2天是否持续缩量。
    'low_shrink_days': 3,
    'low_shrink_qrr_threshold': 1.0,

    # 止损
    'trailing_drawdown_pct': 0.03,     # 盈利超过5%后, 从最高价回撤3%止盈
    'trailing_drawdown_low_pct': 0.015,     # 盈利在 2% ～ 5% 之间, 从最高价回撤1.5%止盈

    # 手续费，简化为买卖合计成本
    'fee_rate': 0.0015
}


def find_date_index(data: list[dict], target_date: str) -> int:
    """
    根据日期在原始K线数据中查找索引。

    参数：
        data: K线数据列表，按日期升序排列
        date: 交易记录中的 create_time

    返回：
        对应K线索引；如果没找到，返回 -1
    """
    for i in range(len(data)):
        if data[i]['day'] == target_date:
            return i

    return -1


def calc_position(trade_records: list[dict]) -> dict:
    """
    根据交易记录计算当前持仓状态。

    交易记录字段固定：
        {
            'create_time': '20240102',
            'price': 10.23,
            'shares': 900,
            'status': 'buy'  # buy / sell
        }

    返回：
        shares：剩余持股数量
        price：当前平均成本
        total_cost：当前剩余持仓成本
    """
    shares = 0
    total_cost = 0.0
    avg_cost = 0.0

    for t in trade_records:
        if t['status'] == 'buy':
            shares += t['shares']
            total_cost += t['price'] * t['shares']
            avg_cost = total_cost / shares
        else:
            if shares <= 0:
                continue

            sell_shares = min(t['shares'], shares)
            shares -= sell_shares

            if shares > 0:
                total_cost = avg_cost * shares
            else:
                total_cost = 0.0
                avg_cost = 0.0

    return {
        'shares': shares,
        'price': avg_cost,
        'total_cost': total_cost
    }


def low_shrink_before_ok(data: list[dict], params: dict) -> bool:
    """
    底仓买入前：最近最低点往前，持续下跌 & 持续缩量。

    逻辑：
        1. 在今天之前的最近 lookback_days 天中找最低点；
        2. 从最低点往前找 low_shrink_days 天；
        3. 这些天的量比必须低于 low_shrink_qrr_threshold。
    """
    start = max(0, len(data) - params['lookback_days'])

    # 在今天之前的窗口中找最近最低点
    low_price = data[start]['min_price']
    low_idx = start
    for i in range(start, len(data)):
        if data[i]['min_price'] <= low_price:
            low_price = data[i]['min_price']
            low_idx = i

    # 判断最低点往前N天必须持续下跌
    begin = low_idx - params['m_drop_days'] + 1
    for i in range(begin, low_idx + 1):
        if data[i]['current_price'] >= data[i]['last_price']:
            return False

    # 判断最低点往前N天必须持续缩量
    begin = low_idx - params['low_shrink_days'] + 1
    for i in range(begin, low_idx + 1):
        if data[i]['qrr'] >= params['low_shrink_qrr_threshold']:
            return False

    return True


def calc_stop_loss(data: list[dict], trade_records: list[dict], cost_price: float, params: dict) -> float:
    """
    根据当前未平仓交易记录计算止损位。止损位取所有止损位中的最大值，因为止损位只能上移，不能下调。

    :params: trade_records: list[dict] - 交易记录
    :params: cost_price: float - 持仓成本价格

    """
    entry_indices = [find_date_index(data, d['create_time']) for d in trade_records]
    stops = [0]
    hold_days = 0

    # 硬止损
    max_loss_stop = cost_price * (1.0 - params['max_loss_pct'])
    stops.append(max_loss_stop)

    # 底仓止损：买入日前 m 天到买入日低点作为止损点
    if entry_indices:
        first_idx = entry_indices[0]
        start = max(0, first_idx - params['lookback_days'])

        low = data[start]['current_price']
        for i in range(start, first_idx + 1):
            if data[i]['current_price'] < low:
                low = data[i]['current_price']
        stops.append(low)
        hold_days = len(data) - first_idx - 1
    else:
        return 0.0

    # 移动止损, 盈利大于5%时, 从最高点回撤3%作为止损位; 盈利在 2% ～ 5% 之间, 从最高价回撤1.5%止盈
    highest = data[first_idx]['max_price']
    for i in range(first_idx, len(data)):
        if data[i]['max_price'] > highest:
            highest = data[i]['max_price']

    highest_profit_pct = (data[-1]['current_price'] - cost_price) / cost_price if cost_price > 0 else -99
    if highest_profit_pct >= 0.05:
        trailing_stop = highest * (1.0 - params['trailing_drawdown_pct'])
        stops.append(trailing_stop)
    elif highest_profit_pct >= 0.02:
        trailing_stop = highest * (1.0 - params['trailing_drawdown_low_pct'])
        stops.append(trailing_stop)

    # 如果连续多天阴跌, 则直接更新止损位
    if hold_days >= params['default_hold_days']:
        profit_tmp = (data[-1]['current_price'] - cost_price) / cost_price if cost_price > 0 else -99
        if profit_tmp < 0 and profit_tmp > -0.05:
            stops.append(highest * (1.0 - params['default_loss_pct']))

    return round(max(stops), 2)


def should_buy(code: str, data: list[dict], params: dict) -> Optional[dict]:
    """
    判断当天是否买入底仓。

    买入条件：
        1. 当前空仓；
        2. 今天之前连续下跌 m 天；
        3. 今天上涨；
        4. 今天放量，量比超过阈值；
        5. 最近最低点往前持续缩量；
        6. 从最近高点下跌幅度不大时，收盘站上5日线；
           从高点下跌幅度较大时，收盘站上10日线；
        7. 最大下跌幅度不超过阈值；
        8. 当天 MACD 柱大于前一天。
    """
    day = data[-1]

    # 今天必须上涨
    if day['current_price'] <= day['last_price']:
        return None

    # 涨停板
    max_up_ratio = 0.098
    if code.startswith("30") or code.startswith("68"):
        max_up_ratio = 0.198
    if (day['current_price'] - day['last_price']) / day['last_price'] > max_up_ratio:
        return None
    # 上影线太长
    if day['max_price'] - day['min_price'] == 0 or (day['max_price'] - day['current_price']) / (day['max_price'] - day['min_price']) > params['up_shadow_ratio']:
        return None

    # 必须放量
    if day['qrr'] < params['buy_qrr_threshold']:
        return None

    # 底仓买入前：最低点往前持续缩量, 最低点往前连续下跌 m 天
    if not low_shrink_before_ok(data, params):
        return None

    # 最近高点与下跌幅度
    recent_high = data[0]['current_price']
    for i in range(len(data)):
        if data[i]['current_price'] > recent_high:
            recent_high = data[i]['current_price']

    # 根据下跌幅度决定站上5日线还是10日线
    drop_pct = (recent_high - day['current_price']) / recent_high
    if drop_pct <= params['shallow_drop_pct']:
        if day['current_price'] <= day['ma_five']:
            return None
    else:
        if not ((day['current_price'] >= day['ma_ten']) or (day['current_price'] >= day['ma_five'] and day['qrr'] > params['buy_qrr_threshold'])):
            return None

    # MACD柱必须变大
    today_hist = day['diff'] - day['dea']
    yesterday_hist = data[-2]['diff'] - data[-2]['dea']
    if today_hist <= yesterday_hist:
        return None

    # 计算底仓股数
    shares = int(round(params['base_amount'] / (day['current_price'] * 100), 0) * 100)

    return {
        'action': 'buy',
        'reason': 'buy',
        'price': day['current_price'],
        'shares': shares
    }


def should_sell(data: list[dict], trade_records: list[dict], params: dict) -> Optional[dict]:
    """
    判断当天是否卖出。
    """
    day = data[-1]

    # 止损
    cost = trade_records[0]['price'] * trade_records[0]['shares'] * (1 - params['fee_rate']) / trade_records[0]['shares']
    stop_loss = calc_stop_loss(data, trade_records, cost, params)

    if stop_loss is not None:
        # 盘中跌破止损位
        if day['current_price'] <= stop_loss:
            return {
                'action': 'sell',
                'reason': f'当前价格跌破止损位 {stop_loss}',
                'stop_loss': stop_loss,
                'price': day['current_price'],
                'shares': trade_records[0]['shares']
            }

    # 盈利状态下跌破5日线止盈
    profit_pct = (day['current_price'] - cost) / cost
    if day['current_price'] < day['ma_five'] and profit_pct > 0:
        return {
            'action': 'sell',
            'reason': f'当前盈利回撤跌破5日均线 {day["ma_five"]}',
            'stop_loss': stop_loss,
            'price': day['current_price'],
            'shares': trade_records[0]['shares']
        }

    return None


def evaluate_today(code: str, data: list[dict], trade_records: list[dict], position: dict, params: dict):
    """
    实盘每天只给截至当天的数据列表。 该函数根据最后一天数据判断今天应该执行什么操作。
    """
    params = {**DEFAULT_PARAMS, **(params or {})}

    day = data[-1]
    if not position:
        position = calc_position(trade_records)

    # 当前持仓的止损位，用于 hold / sell
    current_stop_loss = calc_stop_loss(data, trade_records, position['price'], params)

    # 先判断卖出
    if trade_records:
        sell = should_sell(data, trade_records, position, params)
        if sell:
            sell['stop_loss'] = current_stop_loss
            return sell

    # 空仓，判断底仓买入
    if not trade_records:
        buy = should_buy(code, data, params)
        if buy and buy['shares'] > 0:
            new_record = {
                'create_time': day['day'],
                'price': buy['price'],
                'shares': buy['shares'],
                'status': 'buy'
            }

            # 用买入后的交易记录重新计算持仓
            new_position = calc_position(trade_records + [new_record])
            # 用买入后的持仓重新计算止损位
            new_stop_loss = calc_stop_loss(data, trade_records, new_position['price'], params)
            buy['stop_loss'] = new_stop_loss
            return buy

        return {'action': 'hold'}

    # 已经满三笔仓位，不再加仓，只等待卖出
    return {'action': 'hold', 'stop_loss': current_stop_loss}
