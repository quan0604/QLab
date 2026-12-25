from __future__ import annotations

import numpy as np
import pandas as pd

_TF_MAP = {
    "M15": "15min",
    "H1": "1h",
}


def resample(m1: pd.DataFrame, tf: str) -> pd.DataFrame:
    if tf not in _TF_MAP:
        raise ValueError(f"Unsupported timeframe {tf!r}; expected one of {sorted(_TF_MAP)}.")

    freq = _TF_MAP[tf]
    df = m1.loc[:, ["time", "open", "high", "low", "close", "tick_volume"]].copy()
    df["time"] = pd.to_datetime(df["time"], utc=True)
    df = df.set_index("time").sort_index()

    agg = (
        df.resample(freq, label="left", closed="left")
        .agg(
            {
                "open": "first",
                "high": "max",
                "low": "min",
                "close": "last",
                "tick_volume": "sum",
            }
        )
        .dropna(subset=["open", "high", "low", "close"])
        .reset_index()
    )
    return agg.loc[:, ["time", "open", "high", "low", "close", "tick_volume"]]


def ema(x, n: int) -> np.ndarray:
    if n < 1:
        raise ValueError(f"EMA period must be >= 1, got {n}.")
    arr = np.asarray(x, dtype=np.float64)
    out = np.full(len(arr), np.nan, dtype=np.float64)
    if len(arr) < n:
        return out

    alpha = 2.0 / (n + 1.0)
    out[n - 1] = np.mean(arr[:n])
    for i in range(n, len(arr)):
        out[i] = arr[i] * alpha + out[i - 1] * (1.0 - alpha)
    return out


def atr(bars: pd.DataFrame, n: int = 14) -> np.ndarray:
    if n < 1:
        raise ValueError(f"ATR period must be >= 1, got {n}.")
    high = np.asarray(bars["high"], dtype=np.float64)
    low = np.asarray(bars["low"], dtype=np.float64)
    close = np.asarray(bars["close"], dtype=np.float64)
    length = len(high)

    out = np.full(length, np.nan, dtype=np.float64)
    if length < n:
        return out

    tr = np.empty(length, dtype=np.float64)
    tr[0] = high[0] - low[0]
    if length > 1:
        prev_close = close[:-1]
        tr[1:] = np.maximum(
            high[1:] - low[1:],
            np.maximum(np.abs(high[1:] - prev_close), np.abs(low[1:] - prev_close)),
        )

    out[n - 1] = np.mean(tr[:n])
    for i in range(n, length):
        out[i] = (out[i - 1] * (n - 1) + tr[i]) / n
    return out


def _rsi_value(avg_gain: float, avg_loss: float) -> float:
    if avg_loss == 0.0:
        return 50.0 if avg_gain == 0.0 else 100.0
    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


def rsi(x, n: int = 14) -> np.ndarray:
    if n < 1:
        raise ValueError(f"RSI period must be >= 1, got {n}.")
    arr = np.asarray(x, dtype=np.float64)
    length = len(arr)
    out = np.full(length, np.nan, dtype=np.float64)
    if length <= n:
        return out

    delta = np.diff(arr)
    gain = np.where(delta > 0.0, delta, 0.0)
    loss = np.where(delta < 0.0, -delta, 0.0)

    avg_gain = float(np.mean(gain[:n]))
    avg_loss = float(np.mean(loss[:n]))
    out[n] = _rsi_value(avg_gain, avg_loss)

    for i in range(n + 1, length):
        avg_gain = (avg_gain * (n - 1) + float(gain[i - 1])) / n
        avg_loss = (avg_loss * (n - 1) + float(loss[i - 1])) / n
        out[i] = _rsi_value(avg_gain, avg_loss)
    return out


def bollinger(
    x, n: int = 20, k: float = 2.0
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    if n < 1:
        raise ValueError(f"Bollinger period must be >= 1, got {n}.")
    s = pd.Series(np.asarray(x, dtype=np.float64))
    mid = s.rolling(window=n, min_periods=n).mean().to_numpy(dtype=np.float64)
    std = s.rolling(window=n, min_periods=n).std(ddof=0).to_numpy(dtype=np.float64)
    upper = mid + k * std
    lower = mid - k * std
    return mid, upper, lower


def donchian(bars: pd.DataFrame, n: int = 20) -> tuple[np.ndarray, np.ndarray]:
    if n < 1:
        raise ValueError(f"Donchian period must be >= 1, got {n}.")
    high = bars["high"].astype(np.float64)
    low = bars["low"].astype(np.float64)
    upper = (
        high.shift(1).rolling(window=n, min_periods=n).max().to_numpy(dtype=np.float64)
    )
    lower = (
        low.shift(1).rolling(window=n, min_periods=n).min().to_numpy(dtype=np.float64)
    )
    return upper, lower


def day_vwap(m1: pd.DataFrame) -> np.ndarray:
    times = pd.to_datetime(m1["time"], utc=True)
    day = times.dt.floor("D")
    high = m1["high"].astype(np.float64)
    low = m1["low"].astype(np.float64)
    close = m1["close"].astype(np.float64)
    vol = m1["tick_volume"].astype(np.float64)

    typical = (high + low + close) / 3.0
    cum_pv = (typical * vol).groupby(day).cumsum()
    cum_v = vol.groupby(day).cumsum()

    out = np.where(cum_v > 0.0, cum_pv / cum_v, np.nan)
    return np.asarray(out, dtype=np.float64)
