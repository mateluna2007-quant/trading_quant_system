import pandas as pd
import yfinance as yf

from src.indicators import (
    calcular_medias_moviles, calcular_bollinger, calcular_macd,
    calcular_estocastico, calcular_obv, calcular_adx,
    calcular_rsi, calcular_parabolic_sar
)
from src.strategies import (
    estrategias_medias_moviles, estrategias_bollinger, estrategias_estocastico,
    estrategias_obv, estrategias_macd, estrategias_adx, estrategias_rsi, estrategias_sar,
    estrategias_conjuntas
)

# ==========================================
# Flujo compartido: descarga -> indicadores -> estrategias
# ==========================================
# La terminal web (app.py) y el script del caso práctico (reporte/caso_practico.py)
# usan estas mismas funciones, de modo que las métricas del reporte salen del mismo código.

PARAMETROS_DEFECTO = {
    "mm_r": 20, "mm_l": 50,              # Medias móviles rápida / lenta
    "bb_p": 20, "bb_s": 2.0,             # Bollinger: periodos / desviaciones
    "m_r": 12, "m_l": 26, "m_s": 9,      # MACD: rápida / lenta / señal
    "r_p": 14, "a_p": 14,                # Periodos RSI / ADX
    "s_k": 14, "s_d": 3,                 # Estocástico %K / %D
    "sar_p": 0.02, "sar_m": 0.20,        # Parabolic SAR: paso / máximo
}

def descargar_ohlcv(ticker, period=None, inicio=None, fin=None):
    """Descarga OHLCV de Yahoo Finance por período relativo (ej. '1y') o por rango fijo [inicio, fin]."""
    if inicio is not None:
        # En yfinance el parámetro end no se incluye: se suma un día para incluir la fecha final
        fin_exclusivo = (pd.Timestamp(fin) + pd.Timedelta(days=1)).strftime('%Y-%m-%d')
        df = yf.download(ticker, start=pd.Timestamp(inicio).strftime('%Y-%m-%d'), end=fin_exclusivo, progress=False)
    else:
        df = yf.download(ticker, period=period, progress=False)
    if df is None or df.empty:
        return None
    if isinstance(df.columns, pd.MultiIndex):
        df = df.xs(ticker, level=1, axis=1) if ticker in df.columns.get_level_values(1) else df.copy()
        df.columns = df.columns.get_level_values(0)
    for col in ['Open', 'High', 'Low', 'Close', 'Volume']:
        if col in df.columns: df[col] = pd.to_numeric(df[col], errors='coerce')
    return df

def calcular_indicadores(df, mm_r=20, mm_l=50, bb_p=20, bb_s=2.0, m_r=12, m_l=26, m_s=9,
                         r_p=14, a_p=14, s_k=14, s_d=3, sar_p=0.02, sar_m=0.20):
    """Calcula los 8 indicadores y elimina el periodo de calentamiento (filas con NaN)."""
    df = calcular_medias_moviles(df, 'Close', mm_r, mm_l)
    df = calcular_bollinger(df, 'Close', bb_p, bb_s)
    df = calcular_macd(df, 'Close', m_r, m_l, m_s)
    df = calcular_estocastico(df, 'High', 'Low', 'Close', s_k, s_d)
    df = calcular_obv(df, 'Close', 'Volume')
    df = calcular_adx(df, 'High', 'Low', 'Close', a_p)
    df = calcular_rsi(df, 'Close', r_p)
    df = calcular_parabolic_sar(df, 'High', 'Low', sar_p, sar_m)
    df.dropna(inplace=True)
    return df

def aplicar_estrategias(df, mm_r=20, mm_l=50, bb_p=20, r_p=14):
    """Genera las 27 columnas de posición Long-Only (Pos_*)."""
    df = estrategias_medias_moviles(df, mm_r=mm_r, mm_l=mm_l)
    df = estrategias_bollinger(df, periodos=bb_p)
    df = estrategias_estocastico(df)
    df = estrategias_obv(df, sma_obv=20, ema_obv=10, sma2_obv=30, sma_precio=mm_r)
    df = estrategias_macd(df)
    df = estrategias_adx(df, umbral=25)
    df = estrategias_rsi(df, rsi_p=r_p, sma_rsi=9)
    df = estrategias_sar(df, ema_l=mm_l)
    df = estrategias_conjuntas(df, ema_l=mm_l, bb_p=bb_p, rsi_p=r_p, adx_u=25)
    return df
