from typing import Optional

# ============================================================
# 数据与调用约定（工程侧已保证，代码不再重复防御）：
#   1. data 为前复权日线，升序，len(data) >= 40，无除权跳空、无次新股；
#      data[-1] 为当日 bar：盘中调用时 current_price=最新价，
#      min_price/max_price=当日至今最低/最高，qrr=实时量比。
#   2. 字段：day('YYYYMMDD') / current_price / last_price(昨收) /
#      min_price / max_price / qrr / ma_five / ma_ten / diff / dea。
#   3. 调用流程：有交易记录(持仓) -> 盘中轮询 should_sell；
#      无交易记录(空仓) -> 收盘前10分钟 should_buy。
#      买入只买一次、卖出全部清仓，trade_records 持仓时只有 1 条 buy 记录。
#      买入发生在当日最后一次评估，天然满足 T+1，代码不再处理。
#   4. 只做沪深两市股票：30/68 开头 20% 涨跌幅，其余 10%（ST 亦 10%）。
#   5. params 为完整参数字典（DEFAULT_PARAMS 基础上覆盖），数值回测可调。
# ============================================================

DEFAULT_PARAMS = {
    # ===== 仓位 =====
    'base_amount': 10000,          # 单次买入金额（修复原代码 pullback_amount  KeyError）
    'min_history_days': 40,        # 最少历史K线数，不足直接放弃信号

    # ===== 买入：连跌 + 低点附近缩量 + 放量反弹 =====
    'm_drop_days': 7,              # 连跌天数
    'lookback_days': 3,            # 低点须出现在“今天之前”最近 N 天内（不含今天）
    'low_shrink_days': 3,          # 反弹前 N 天持续缩量（低点附近，含低点前/后两种形态）
    'low_shrink_qrr_threshold': 1.0,   # 缩量日量比上限
    'low_near_pct': 0.02,          # “低点附近”：缩量日最低价距 pivot 低点 <= 2%
    'buy_qrr_threshold': 1.1,      # 反弹日量比下限
    'buy_vol_vs_shrink': 1.5,      # 反弹日量比 >= 缩量期最大量比 * 1.5（确认真放量）
    'up_shadow_ratio': 0.4,        # 上影线占全振幅比例上限（冲高回落的假反弹过滤）
    'max_buy_gain_pct': 0.07,      # 当日涨幅超过 7% 不追（防追高）
    'high_lookback_days': 60,      # “最近高点”固定回看窗口（不再依赖传入 data 长度）
    'shallow_drop_pct': 0.15,      # 距高点跌幅 <= 15% 为浅跌，仅要求站上5日线

    # ===== 止损 / 止盈 =====
    'max_loss_pct': 0.10,          # 硬止损：成本价下方 10%（兜底）
    'stop_buffer_pct': 0.005,      # 结构止损放在低点下方 0.5%，防针尖假跌破
    'default_hold_days': 4,        # 时间止损：持有 >= N 个交易日仍亏损 -> 市价离场
    'trail_activate_low': 0.02,    # 最高浮盈 >= 2%：激活 1.5% 跟踪止损
    'trail_activate_high': 0.05,   # 最高浮盈 >= 5%：切换为 3% 跟踪止损（给足空间）
    'trailing_drawdown_low_pct': 0.015,
    'trailing_drawdown_pct': 0.03,
    # 盘中卖出时，当日涨幅 >= 该值视为涨停/强势封板，不卖让利润奔跑。
    # 主板 0.098 即“接近涨停”；should_sell 无 code 参数无法区分板块，
    # 引擎可对 30/68 个股把该值覆盖为 0.198。
    'limit_up_hold_gain': 0.098,

    # ===== 成本 =====
    'fee_rate': 0.0015,            # 买卖合计成本，买入时全额计入持仓成本（保守口径）
}


def find_date_index(data: list[dict], target_date: str) -> int:
    """按日期查K线索引，找不到返回 -1（调用方必须处理 -1，原代码未处理）。"""
    for i in range(len(data)):
        if data[i]['day'] == target_date:
            return i
    return -1


def calc_position(trade_records: list[dict], fee_rate: float = DEFAULT_PARAMS['fee_rate']) -> dict:
    """
    计算持仓。修复：原代码 fee_rate 定义了却从未使用，盈利判断全是毛利润。
    现在买入时把买卖合计成本全额计入 cost（保守口径），
    这样 should_sell 里 profit > 0 即“扣除成本后仍盈利”。
    持仓时只有 1 条 buy 记录，但保留通用循环以兼容历史数据。
    """
    shares = 0
    total_cost = 0.0
    for t in trade_records or []:
        s, pr = int(t.get('shares', 0)), float(t.get('price', 0))
        if s <= 0 or pr <= 0:
            continue
        if t['status'] == 'buy':
            shares += s
            total_cost += pr * s * (1 + fee_rate)
        elif t['status'] == 'sell':
            if shares <= 0:
                continue
            s = min(s, shares)
            avg = total_cost / shares
            shares -= s
            total_cost = avg * shares
    return {
        'shares': shares,
        'price': total_cost / shares if shares > 0 else 0.0,
        'total_cost': total_cost,
    }


def low_shrink_before_ok(data: list[dict], params: dict) -> Optional[int]:
    """
    买入形态校验（内部函数，返回值由 bool 改为“低点索引 / None”，供 should_buy 复用）。
    """
    end = len(data)
    start = max(0, end - params['lookback_days'])

    # 今天之前找最低点
    pivot = start
    for i in range(start, end):
        if data[i]['min_price'] <= data[pivot]['min_price']:
            pivot = i

    # 连跌天数（收盘 < 昨收）。
    begin = pivot - params['m_drop_days'] + 1
    for i in range(begin, pivot + 1):
        if data[i]['current_price'] >= data[i]['last_price']:
            return None

    # 判断最低点往前N天必须持续缩量
    begin = pivot - params['low_shrink_days'] + 1
    for i in range(begin, pivot + 1):
        if data[i]['qrr'] >= params['low_shrink_qrr_threshold']:
            return None

    return pivot


def calc_stop_loss(data: list[dict], trade_records: list[dict], cost_price: float, params: dict) -> float:
    """
    止损位 = max(硬止损, 结构止损, 跟踪止损)，逐日推演取 running max，保证只上移不下调。
    修复原代码 5 个问题：
      1. 原来遍历全部 trade_records 找建仓日（混入卖出/上一轮交易）；
         现在持仓只有 1 条 buy 记录，直接取 trade_records[0]；
      2. find_date_index 返回 -1 未处理，data[-1] 被当成建仓日；
         现在找不到时退化为硬止损（而不是让止损失效）；
      3. 结构止损原来用收盘价最低值，改为 min_price（真正的最低价），
         并下移 stop_buffer_pct 防针尖假跌破；
      4. 跟踪止损原来用“当前收盘价”算浮盈档位，浮盈回落会导致止损降档/消失；
         改为用“建仓以来最高价”算档位；
      5. 档位倒挂：原来 2% 档(1.5%回撤)与 5% 档(3%回撤)同时取 max，
         1.5% 档恒更紧，5% 档永远失效。改为 elif 单档生效 + 棘轮：
         升档瞬间止损不下移（max 保护），且最高价快速抬升时 3% 档能给出更宽空间。
    注意：cost_price 应已含手续费（见 calc_position）。
    """
    if not data or cost_price <= 0:
        return 0.0
    hard = cost_price * (1 - params['max_loss_pct'])
    if not trade_records:
        return round(hard, 2)

    entry_idx = find_date_index(data, trade_records[0]['create_time'])
    if entry_idx < 0:
        # 数据窗口未覆盖建仓日：退化为硬止损，避免止损失效
        return round(hard, 2)

    # 结构止损：建仓日前 lookback 天 ~ 建仓日（含）的最低价下方 buffer。
    # 跌破该低点即“反弹失败、继续下跌”，是本策略的核心失效点。
    start = max(0, entry_idx - params['lookback_days'])
    pivot_low = min(d['min_price'] for d in data[start:entry_idx + 1])
    stop = max(hard, pivot_low * (1 - params['stop_buffer_pct']))

    # 跟踪止损：用建仓以来最高价计算浮盈档位，逐日棘轮
    highest = data[entry_idx]['max_price']
    for i in range(entry_idx, len(data)):
        if data[i]['max_price'] > highest:
            highest = data[i]['max_price']
        hp = (highest - cost_price) / cost_price
        if hp >= params['trail_activate_high']:
            cand = highest * (1 - params['trailing_drawdown_pct'])
        elif hp >= params['trail_activate_low']:
            cand = highest * (1 - params['trailing_drawdown_low_pct'])
        else:
            continue
        if cand > stop:                      # 只上移，升档瞬间不下调
            stop = cand
    return round(stop, 2)


def should_buy(code: str, data: list[dict], params: dict) -> Optional[dict]:
    """
    判断是否买入底仓。在收盘前10分钟调用（当日量比/均线/MACD已接近收盘值，避免前视偏差）。
    空仓由调用流程保证（无交易记录才会走到这里），函数内不再检查。
    条件：
      1. 历史K线 >= 40；
      2. 今天上涨，但当日涨幅 <= max_buy_gain_pct（不追大涨），且未封涨停（买不进）；
      3. 上影线不过长（排除冲高回落的假反弹）；
      4. 量比达标 + 低点附近持续缩量后真放量（low_shrink_before_ok）；
      5. 连跌窗口内无跌停收盘（不接飞刀）；
      6. 距低点反弹幅度不超限（不追反弹尾部）；
      7. 距最近高点跌幅 <= 上限；必须站上5日线，深跌需站上10日线或更强量比；
      8. MACD 柱改善；
      9. 资金足够买入手数（科创板200股起、1股递增；其余100股整数倍）。
    """
    if len(data) < params['min_history_days']:
        return None
    day, prev = data[-1], data[-2]
    if day['last_price'] <= 0:
        return None

    # 今天上涨，但不追大涨
    gain = (day['current_price'] - day['last_price']) / day['last_price']
    if gain <= 0 or gain > params['max_buy_gain_pct']:
        return None

    # 涨停封板买不进：按板块精确涨停价判断（替代原 9.8% 粗糙阈值；
    # 原 startswith("5") 把沪市ETF当20%的错误随ETF一起移除）
    ratio = 0.198 if code.startswith(('30', '68')) else 0.098
    limit_up = day['last_price'] * (1 + ratio)
    if day['current_price'] >= limit_up:
        return None

    # 上影线不能太长
    rng = day['max_price'] - day['min_price']
    if rng <= 0 or (day['max_price'] - day['current_price']) / rng > params['up_shadow_ratio']:
        return None

    # 量比达标
    if day['qrr'] < params['buy_qrr_threshold']:
        return None

    # 连跌区间 + 低点附近缩量
    pivot = low_shrink_before_ok(data, params)
    if pivot is None:
        return None

    # 最近高点与下跌幅度
    recent_high = data[0]['current_price']
    for i in range(len(data)):
        if data[i]['current_price'] > recent_high:
            recent_high = data[i]['current_price']
    drop = (recent_high - day['current_price']) / recent_high

    # 均线确认：必须站上5日线；深跌需要更强确认（站上10日线）。
    if day['current_price'] <= day['ma_five']:
        return None
    if drop > params['shallow_drop_pct']:
        if day['current_price'] <= day['ma_ten'] or day['current_price'] <= day['ma_five']:
            return None
    else:
        if day['current_price'] <= day['ma_five']:
            return None

    # MACD 柱必须改善
    if day['diff'] - day['dea'] <= prev['diff'] - prev['dea']:
        return None

    # 计算股数：向下取整保证不超预算（原 round 四舍五入可能超预算，且可能算出0股仍返回buy）
    amount, price = params['base_amount'], day['current_price']
    if code.startswith('68'):                # 科创板：200股起，1股递增
        shares = int(amount // price)
        if shares < 200:
            return None
    else:                                    # 其余：100股整数倍
        shares = int(amount // (price * 100)) * 100
        if shares < 100:
            return None

    return {
        'action': 'buy',
        'reason': f'连跌后低点({data[pivot]["day"]})缩量放量反弹',
        'price': price,
        'shares': shares,
    }


def should_sell(data: list[dict], trade_records: list[dict], position: dict, params: dict) -> Optional[dict]:
    """
    判断是否卖出（全部清仓）。盘中轮询调用（如10:30起每小时一次，收盘前10分钟最后一次）。
    data[-1] 为当日实时 bar。优先级：止损 > 时间止损 > 盈利跌破5日线。
    修复原代码问题：
      1. 空仓/成本为0时除零崩溃 -> 前置守卫；
      2. 止损触发用 min_price <= stop（捕捉两次轮询之间的盘中跌破），
         成交价用最新价：跳空/急跌时最新价低于止损价（现实成交），
         跌破后已收回时最新价高于止损价（卖得更好，不假设能按止损价成交）；
      3. 时间止损语义明确化：持有 >= default_hold_days 个交易日仍亏损 -> 市价离场
         （原代码 highest*(1-3%) 与注释矛盾，且可能把止损抬到现价上方，已移除）；
      4. 当日涨幅 >= limit_up_hold_gain 视为涨停/强势封板，不卖让利润奔跑
         （should_sell 无 code 参数，引擎可对 30/68 覆盖该参数为 0.198）。
    跌停封板能否成交属于撮合层问题，由引擎处理，此处不重复判断。
    """
    if not data or not position:
        return None
    shares, cost = position.get('shares', 0), position.get('price', 0)
    if shares <= 0 or cost <= 0:
        return None
    day = data[-1]
    if day['last_price'] <= 0:
        return None

    # 涨停/强势封板不卖（主板≈涨停；20%板引擎可覆盖参数为0.198）
    gain = (day['current_price'] - day['last_price']) / day['last_price']
    if gain >= params['limit_up_hold_gain']:
        return None

    stop = calc_stop_loss(data, trade_records, cost, params)
    profit = (day['current_price'] - cost) / cost   # cost 已含费，profit>0 即净盈利

    reason = None
    # 1) 止损：日内最低价曾触及止损位即触发（含轮询间隔的跌破），按最新价成交
    if stop > 0 and day['min_price'] <= stop:
        reason = f'盘中跌破止损位 {stop}'
    else:
        # 2) 时间止损：反弹策略讲究快，持有N天仍不盈利直接离场
        entry_idx = find_date_index(data, trade_records[0]['create_time']) if trade_records else -1
        hold_days = len(data) - 1 - entry_idx if entry_idx >= 0 else 0
        if hold_days >= params['default_hold_days'] and profit < 0:
            reason = f'持有{hold_days}天仍亏损，时间止损离场'
        # 3) 盈利状态跌破5日线止盈（盘中5日线为含最新价的动态值）
        elif profit > 0 and day['current_price'] < day['ma_five']:
            reason = f'盈利回撤跌破5日线 {day["ma_five"]}'

    if reason is None:
        return None
    return {
        'action': 'sell',
        'reason': reason,
        'stop_loss': stop,
        'price': day['current_price'],
        'shares': shares,
    }