# coding=utf-8
from __future__ import print_function, absolute_import, unicode_literals
from gm.api import *

import datetime
import numpy as np
import pandas as pd

'''
风格轮动策略 - 优化版
逻辑：以上证50、沪深300作为市场风格代表，每次选取表现最好的一种风格，
买入其成分股中最大市值的N只股票，每月月初进行调仓换股
'''

def init(context):
    # 待轮动的风格指数(上证50、沪深300)
    context.index = ['SHSE.000016', 'SHSE.000300']
    # 用于统计数据的天数（可调整：10/20/30/60）
    context.days = 20
    # 持股数量（可调整：3/5/8/10）
    context.holding_num = 5
    # ===== 新增：止盈止损参数 =====
    context.stop_loss = -0.08      # 止损线-8%
    context.take_profit = 0.12     # 止盈线12%
    context.use_stop = True        # 是否启用止盈止损

    # 每日定时任务
    schedule(schedule_func=algo, date_rule='1d', time_rule='09:30:00')
    # 如果启用止盈止损，每天收盘前检查
    if context.use_stop:
        schedule(schedule_func=check_stop, date_rule='1d', time_rule='14:50:00')


def algo(context):
    now_str = context.now.strftime('%Y-%m-%d')
    last_day = get_previous_n_trading_dates(exchange='SHSE', date=now_str, n=1)[0]
    
    # 月初调仓
    if context.now.month == pd.Timestamp(last_day).month:
        return
    
    print(f'\n{"="*50}')
    print(f'{now_str} 开始调仓')
    
    # 计算指数收益率
    return_index = pd.DataFrame(columns=['return'])
    for i in context.index:
        return_index_his = history_n(symbol=i, frequency='1d', count=context.days+1, 
                                    fields='close', fill_missing='Last', 
                                    adjust=ADJUST_PREV, end_time=last_day, df=True)
        return_index_his = return_index_his['close'].values
        return_index.loc[i,'return'] = return_index_his[-1] / return_index_his[0] - 1
    
    # 选择最佳指数
    sector = return_index.index[np.argmax(return_index)]
    print('{}:最佳指数:{}'.format(now_str, sector))
    
    # 获取成分股
    symbols = list(stk_get_index_constituents(index=sector, trade_date=last_day)['symbol'])
    
    # 过滤停牌
    stocks_info = get_symbols(sec_type1=1010, symbols=symbols, trade_date=now_str, 
                             skip_suspended=True, skip_st=True)
    symbols = [item['symbol'] for item in stocks_info 
              if item['listed_date'] < context.now and item['delisted_date'] > context.now]
    
    if not symbols:
        print('{}:没有符合条件的股票'.format(now_str))
        return
    
    # 选市值最大的N只
    fin = stk_get_daily_mktvalue_pt(symbols=symbols, fields='tot_mv', 
                                   trade_date=last_day, df=True).sort_values(by='tot_mv', ascending=False)
    to_buy = list(fin.iloc[:context.holding_num]['symbol'])
    
    # 计算权重
    percent = 0.95 / len(to_buy)
    positions = get_position()
    
    # 卖出不在池中的
    for position in positions:
        symbol = position['symbol']
        if symbol not in to_buy:
            new_price = current_price(symbols=symbol)[0]['price']
            order_target_percent(symbol=symbol, percent=0, 
                               order_type=OrderType_Limit, 
                               position_side=PositionSide_Long, 
                               price=new_price)
            print('{}:卖出 {} @ {:.2f}'.format(now_str, symbol, new_price))
    
    # 买入
    for symbol in to_buy:
        new_price = current_price(symbols=symbol)[0]['price']
        order_target_percent(symbol=symbol, percent=percent,
                           order_type=OrderType_Limit,
                           position_side=PositionSide_Long, 
                           price=new_price)
        print('{}:买入 {} @ {:.2f}，仓位{:.1%}'.format(now_str, symbol, new_price, percent))


def check_stop(context):
    """止盈止损检查"""
    if not context.use_stop:
        return
    
    now_str = context.now.strftime('%Y-%m-%d')
    positions = get_position()
    
    if not positions:
        return
    
    for pos in positions:
        symbol = pos['symbol']
        try:
            price_data = current_price(symbols=symbol)
            if not price_data:
                continue
            current_price_val = price_data[0]['price']
            avg_price = pos.get('vwap', 0)
            
            if avg_price <= 0:
                continue
            
            pnl_pct = (current_price_val - avg_price) / avg_price
            current_percent = pos.get('percent', 0)
            
            # 止损
            if pnl_pct < context.stop_loss:
                order_target_percent(symbol=symbol, percent=0,
                                   order_type=OrderType_Market,
                                   position_side=PositionSide_Long)
                print(f'{now_str} 止损 {symbol}，亏损 {pnl_pct:.2%}')
            
            # 止盈（卖出50%锁定利润）
            elif pnl_pct > context.take_profit and current_percent > 0.01:
                order_target_percent(symbol=symbol, 
                                   percent=current_percent * 0.5,
                                   order_type=OrderType_Limit,
                                   position_side=PositionSide_Long,
                                   price=current_price_val)
                print(f'{now_str} 止盈 {symbol}，盈利 {pnl_pct:.2%}，卖出50%')
                
        except Exception as e:
            print(f'检查 {symbol} 出错: {e}')


def on_order_status(context, order):
    if order['status'] == 3:
        symbol = order['symbol']
        price = order['price']
        volume = order['volume']
        side = '买入' if order['side'] == 1 else '卖出'
        print(f'{context.now.strftime("%Y-%m-%d %H:%M:%S")}: {side} {symbol} {volume}股 @ {price:.2f}')


def on_backtest_finished(context, indicator):
    print('*'*50)
    print('回测结果:')
    if indicator:
        print('年化收益率: {:.2%}'.format(indicator.get('annualized_return', 0)))
        print('最大回撤: {:.2%}'.format(indicator.get('max_drawdown', 0)))
        print('夏普比率: {:.2f}'.format(indicator.get('sharpe', 0)))
        print('胜率: {:.2%}'.format(indicator.get('win_ratio', 0)))
        print('总收益率: {:.2%}'.format(indicator.get('total_return', 0)))
    print('*'*50)


if __name__ == '__main__':
    run(strategy_id='863ef11f-8b24-11f1-b95d-d843ae63480e',
        filename='main.py',
        mode=MODE_BACKTEST,
        token='dfbc17631587303d2a9d0c57355b3f01bd4ba956',
        backtest_start_time='2020-01-01 08:00:00',  # 改回2020年
        backtest_end_time='2026-07-29 16:00:00',
        backtest_adjust=ADJUST_PREV,
        backtest_initial_cash=10000000,
        backtest_commission_ratio=0.0001,
        backtest_slippage_ratio=0.0001,
        backtest_match_mode=1)