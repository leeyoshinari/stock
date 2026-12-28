import multiprocessing as mp
import sys
import time
import json
from itertools import product
from utils.metric_shrink import should_buy, should_sell, should_add_pullback, should_add_breakout, calc_position, DEFAULT_PARAMS

# ============================================================
# 多进程 worker 全局数据
# ============================================================

GLOBAL_ALL_DATA = None


def init_worker(all_data):
    """
    多进程初始化函数。

    每个子进程启动时，把全部股票数据传入并保存为全局变量，
    避免每个任务重复传递 all_data。
    """
    global GLOBAL_ALL_DATA
    GLOBAL_ALL_DATA = all_data


# ============================================================
# 单只股票回测
# ============================================================

def run_backtest(datas, params):
    """
    对单只股票进行回测。

    返回：
        stats, trade_records

        stats：
            回测统计结果

        trade_records：
            每一笔买入 / 卖出记录
    """
    high_lookback = 40
    params = {**DEFAULT_PARAMS, **(params or {})}

    # 完整交易记录，包含 buy / sell
    total_trade_list = []
    trade_records = []

    # 已平仓交易盈亏列表
    closed_pnls = []

    # 盈利笔数
    win_count = 0

    empty_stats = {
        'total_pnl': 0.0,
        'trade_count': 0,
        'win_count': 0,
        'win_rate': 0.0,
        'avg_pnl': 0.0,
        'max_win': 0.0,
        'max_loss': 0.0,
        'transaction_count': 0
    }

    if not datas or len(datas) <= 20:
        return empty_stats, trade_records

    for idx in range(high_lookback, len(datas)):
        try:
            position = calc_position(trade_records)
        except:
            print(trade_records)
            raise
        if position['shares'] == 0:
            total_trade_list += trade_records
            trade_records = []
        buy_list = [d for d in trade_records if d['status'] == 'buy']

        # 包含当天K线
        data = datas[idx - high_lookback: idx]
        day = data[-1]['day']

        # 1. 先判断卖出
        sell = None
        if trade_records:
            sell = should_sell(data, trade_records, position, params)

        if sell:
            sell_price = sell['price']
            sell_shares = sell['shares']
            avg_cost = position['price']

            # 盈亏 = 差价收益 - 手续费
            buy_cost = avg_cost * sell_shares
            sell_amount = sell_price * sell_shares
            pnl = (sell_price - avg_cost) * sell_shares - params['fee_rate'] * (buy_cost + sell_amount)

            closed_pnls.append(pnl)

            if pnl > 0:
                win_count += 1

            trade_records.append({
                'create_time': day,
                'price': sell_price,
                'shares': sell_shares,
                'stop_loss': sell['stop_loss'],
                'status': 'sell',
                'reason': sell.get('reason', 'sell'),
                'pnl': round(pnl, 2)
            })

            # 卖出当天不再做买入/加仓
            continue

        # 2. 根据当前阶段判断操作
        if not trade_records:
            buy = should_buy(data, params)
            if buy and buy['shares'] > 0:
                trade_records.append({
                    'create_time': day,
                    'price': buy['price'],
                    'shares': buy['shares'],
                    'status': 'buy',
                    'reason': buy.get('reason', 'base_buy'),
                    'stage': 1
                })

        elif len(buy_list) == 1:
            add = should_add_pullback(data, trade_records, position, params)
            if add and add['shares'] > 0:
                trade_records.append({
                    'create_time': day,
                    'price': add['price'],
                    'shares': add['shares'],
                    'status': 'buy',
                    'reason': add.get('reason', 'pullback_add'),
                    'stage': 2
                })

        elif len(buy_list) == 2:
            add = should_add_breakout(data, trade_records, position, params)
            if add and add['shares'] > 0:
                trade_records.append({
                    'create_time': day,
                    'price': add['price'],
                    'shares': add['shares'],
                    'status': 'buy',
                    'reason': add.get('reason', 'breakout_add'),
                    'stage': 3
                })

    # 回测结束时，如果还有持仓，按最后一天收盘价强制平仓，方便统计
    total_trade_list += trade_records
    position = calc_position(total_trade_list)

    if position['shares'] > 0:
        last_price = datas[-1]['current_price']
        sell_shares = position['shares']
        avg_cost = position['price']

        buy_cost = avg_cost * sell_shares
        sell_amount = last_price * sell_shares
        pnl = (last_price - avg_cost) * sell_shares - params['fee_rate'] * (buy_cost + sell_amount)

        closed_pnls.append(pnl)

        if pnl > 0:
            win_count += 1

        total_trade_list.append({
            'create_time': datas[-1]['day'],
            'price': last_price,
            'shares': sell_shares,
            'status': 'sell',
            'reason': 'force_close',
            'pnl': round(pnl, 2)
        })

    # 统计结果
    trade_count = len(closed_pnls)
    total_pnl = sum(closed_pnls) if closed_pnls else 0.0
    win_rate = win_count / trade_count if trade_count > 0 else 0.0
    avg_pnl = total_pnl / trade_count if trade_count > 0 else 0.0

    max_win = max(closed_pnls) if closed_pnls else 0.0
    max_loss = min(closed_pnls) if closed_pnls else 0.0

    stats = {
        'total_pnl': round(total_pnl, 2),
        'trade_count': trade_count,
        'win_count': win_count,
        'win_rate': round(win_rate, 4),
        'avg_pnl': round(avg_pnl, 2),
        'max_win': round(max_win, 2),
        'max_loss': round(max_loss, 2),
        'transaction_count': len(total_trade_list)
    }

    return stats, total_trade_list


# ============================================================
# 多进程任务：一次处理多个参数组合
# ============================================================

def run_param_block(param_list):
    """
    处理一批参数组合。

    参数：
        param_list:
            [
                {...参数组合1...},
                {...参数组合2...},
                ...
            ]

    返回：
        [
            {
                'params': {...},
                'summary': {...},
                'stock_results': [...]
            },
            ...
        ]
    """

    if GLOBAL_ALL_DATA is None:
        raise RuntimeError('多进程 worker 未初始化，GLOBAL_ALL_DATA 为空')

    block_results = []

    for combo_params in param_list:
        stock_results = []

        combo_total_pnl = 0.0
        combo_trade_count = 0
        combo_win_count = 0
        combo_transaction_count = 0
        combo_max_win = 0.0
        combo_max_loss = 0.0

        for code in sorted(GLOBAL_ALL_DATA.keys()):
            stock_info = GLOBAL_ALL_DATA[code]
            name = stock_info.get('name', code)
            data = stock_info.get('data', [])

            stats, trade_records = run_backtest(data, combo_params)

            if trade_records:
                stock_results.append({
                    'code': code,
                    'name': name,
                    'stats': stats,
                    'trade_records': trade_records
                })

            combo_total_pnl += stats['total_pnl']
            combo_trade_count += stats['trade_count']
            combo_win_count += stats['win_count']
            combo_transaction_count += stats['transaction_count']

            if stats['max_win'] > combo_max_win:
                combo_max_win = stats['max_win']

            if stats['max_loss'] < combo_max_loss:
                combo_max_loss = stats['max_loss']

        combo_summary = {
            'stock_count': len(stock_results),
            'total_pnl': round(combo_total_pnl, 2),
            'trade_count': combo_trade_count,
            'win_count': combo_win_count,
            'win_rate': round(combo_win_count / combo_trade_count, 4) if combo_trade_count > 0 else 0.0,
            'avg_pnl': round(combo_total_pnl / combo_trade_count, 2) if combo_trade_count > 0 else 0.0,
            'max_win': round(combo_max_win, 2),
            'max_loss': round(combo_max_loss, 2),
            'transaction_count': combo_transaction_count
        }

        block_results.append({
            'params': combo_params,
            'summary': combo_summary,
            'stock_results': stock_results
        })

    return block_results


# ============================================================
# 参数组合切块
# ============================================================

def iter_param_chunks(param_grid, chunk_size):
    """
    将参数组合切块，方便多进程批量执行。

    例如：
        chunk_size = 1
        每个任务处理1组参数

        chunk_size = 5
        每个任务处理5组参数
    """
    if chunk_size is None or chunk_size <= 0:
        chunk_size = 1

    keys = list(param_grid.keys())
    values = [param_grid[k] for k in keys]

    chunk = []

    for combo in product(*values):
        chunk.append(dict(zip(keys, combo)))

        if len(chunk) >= chunk_size:
            yield chunk
            chunk = []

    if chunk:
        yield chunk


# ============================================================
# 多进程网格搜索
# ============================================================

def grid_search(
        all_data,
        param_grid,
        result_file='backtest_all_results.jsonl',
        best_result_file='backtest_best_result.json',
        n_proc=None,
        chunk_size=1
):
    """
    多进程遍历所有参数组合。

    保存：
        1. 所有参数组合结果 + 每只股票每笔交易记录
            -> result_file
            格式：JSONL，每行一个参数组合结果

        2. 最优参数组合结果 + 对应每笔交易记录
            -> best_result_file
            格式：JSON

    最优标准：
        按该参数组合在所有股票上的总盈亏 summary.total_pnl 排序。
    """
    if not param_grid:
        return None

    # 计算总参数组合数
    total = 1
    for v in param_grid.values():
        total *= len(v)

    if total == 0:
        return None

    if n_proc is None:
        n_proc = mp.cpu_count() or 1

    if chunk_size is None or chunk_size <= 0:
        chunk_size = 1

    # 清空结果文件
    with open(result_file, 'w', encoding='utf-8') as f:
        pass

    best_result = None
    processed = 0
    start = time.time()

    chunks = iter_param_chunks(param_grid, chunk_size)

    with mp.Pool(
            processes=n_proc,
            initializer=init_worker,
            initargs=(all_data,)
    ) as pool:

        for block_results in pool.imap_unordered(run_param_block, chunks):

            # 增量写入结果文件
            with open(result_file, 'a', encoding='utf-8') as f:
                for r in block_results:
                    f.write(json.dumps(r, ensure_ascii=False) + '\n')

                    # 维护当前最优结果
                    if best_result is None:
                        best_result = r
                    else:
                        if r['summary']['total_pnl'] > best_result['summary']['total_pnl']:
                            best_result = r

            processed += len(block_results)

            elapsed = time.time() - start
            rate = processed / elapsed if elapsed > 0 else 0
            eta = (total - processed) / rate if rate > 0 else 0

            sys.stdout.write(
                f'\r  进度 {processed}/{total} '
                f'({processed / total * 100:.1f}%) | '
                f'{rate:.1f}组合/秒 | 剩余{eta:.0f}秒   '
            )
            sys.stdout.flush()

    sys.stdout.write('\n')

    # 保存最优参数组合结果
    if best_result is not None:
        with open(best_result_file, 'w', encoding='utf-8') as f:
            json.dump(best_result, f, ensure_ascii=False, indent=2)

    return best_result


# ============================================================
# 主入口
# ============================================================

if __name__ == '__main__':
    # Windows 打包环境建议保留
    mp.freeze_support()

    param_grid = {
        'm_drop_days': [7, 8, 9],
        'lookback_days': [2, 3],
        'shallow_drop_pct': [0.15, 0.2, 0.25, 0.3],
        'buy_qrr_threshold': [1.1, 1.2, 1.3],
        'pullback_shrink_qrr_min': [0.5, 0.6, 0.7],
        'low_shrink_days': [3, 4, 5],
        'pullback_shrink_days': [2, 3]
    }

    with open('stockai.txt', 'r', encoding='utf-8') as f:
        all_data = json.load(f)

    N_PROC = mp.cpu_count() - 1

    RESULT_FILE = 'backtest_all_results.jsonl'
    BEST_RESULT_FILE = 'backtest_best_result.json'

    best_result = grid_search(
        all_data,
        param_grid,
        result_file=RESULT_FILE,
        best_result_file=BEST_RESULT_FILE,
        n_proc=N_PROC,
        chunk_size=1
    )

    if best_result is not None:
        print('\n最优参数：')
        print(best_result['params'])

        print('\n最优结果汇总：')
        print(best_result['summary'])

        print('\n结果文件：')
        print(RESULT_FILE)
        print(BEST_RESULT_FILE)
    else:
        print('无回测结果')
