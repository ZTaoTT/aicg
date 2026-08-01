# coding=utf-8
from gm.api import *
import numpy as np
import pandas as pd

set_token("dfbc17631587303d2a9d0c57355b3f01bd4ba956")

# 获取数据（改用日线）
data = history_n(
    symbol="SZSE.399001",  # 改用深证成指（更常见）
    frequency="1d",         # 日线
    count=100, 
    end_time="2025-07-31",  # 改用最近时间
    fields="close", 
    fill_missing="list", 
    adjust=ADJUST_PREV, 
    df=True
)

# 检查数据
print("数据形状:", data.shape)
print("列名:", data.columns.tolist())
print("数据前5行:\n", data.head())

# 提取收盘价
if 'close' in data.columns:
    close = np.asarray(data["close"].values)
    print("收盘价:", close[:10])
else:
    print("错误: 没有 'close' 列")
    exit()