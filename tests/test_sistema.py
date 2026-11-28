import numpy as np
import pandas as pd
import pytest

from src.indicators import (
    calcular_medias_moviles, calcular_bollinger, calcular_estocastico, calcular_obv,
    calcular_macd, calcular_adx, calcular_rsi, calcular_parabolic_sar
)
from src.strategies import generar_posicion, estrategias_medias_moviles
from src.backtester import calcular_rendimientos, calcular_metricas
from src.config import CESTA_ACTIVOS, obtener_divisa, dias_anualizacion
from src.pipeline import calcular_indicadores, aplicar_estrategias, PARAMETROS_DEFECTO


def mercado_simulado(n=300, semilla=7):
    """Serie OHLCV sintética y reproducible."""
    rng = np.random.default_rng(semilla)
    cierre = 100 * np.exp(np.cumsum(rng.normal(0.0005, 0.015, n)))
    apertura = cierre * (1 + rng.normal(0, 0.003, n))
    alto = np.maximum(apertura, cierre) * (1 + rng.uniform(0, 0.01, n))
    bajo = np.minimum(apertura, cierre) * (1 - rng.uniform(0, 0.01, n))
    volumen = rng.integers(1_000, 10_000, n).astype(float)
    indice = pd.bdate_range("2024-01-01", periods=n)
    return pd.DataFrame({"Open": apertura, "High": alto, "Low": bajo, "Close": cierre, "Volume": volumen}, index=indice)


# ---------------- Indicadores ----------------
def test_sma_ejemplo_de_clase():
    # Ejemplo del material de clase: SMA-3 sobre 10, 11, 12, 14, 13, 15
    df = pd.DataFrame({"Close": [10.0, 11.0, 12.0, 14.0, 13.0, 15.0]})
    df = calcular_medias_moviles(df, ventana_rapida=3, ventana_lenta=5)
    esperado = [np.nan, np.nan, 11.0, 12.333333, 13.0, 14.0]
    np.testing.assert_allclose(df["SMA_3"].values, esperado, rtol=1e-6)


def test_ema_sigue_la_recursion_k():
    df = pd.DataFrame({"Close": [10.0, 11.0, 12.0, 14.0, 13.0, 15.0]})
    df = calcular_medias_moviles(df, ventana_rapida=3, ventana_lenta=5)
    k = 2 / (3 + 1)
    ema = [10.0]
    for p in df["Close"].values[1:]:
        ema.append(p * k + ema[-1] * (1 - k))
    np.testing.assert_allclose(df["EMA_3"].values, ema)


def test_bollinger_orden_de_bandas():
    df = calcular_bollinger(mercado_simulado()).dropna()
    assert (df["UB_20"] >= df["MB_20"]).all() and (df["MB_20"] >= df["LB_20"]).all()


def test_osciladores_acotados_entre_0_y_100():
    df = mercado_simulado()
    df = calcular_rsi(df)
    df = calcular_estocastico(df)
    df = calcular_adx(df)
    df = df.dropna()
    for col in ["RSI_14", "%K", "%D", "ADX", "+DI", "-DI"]:
        assert df[col].between(0, 100).all(), col


def test_macd_es_diferencia_de_emas():
    df = calcular_macd(mercado_simulado())
    np.testing.assert_allclose(df["MACD_Line"], df["MACD_EMA_12"] - df["MACD_EMA_26"])
    np.testing.assert_allclose(df["Histograma"], df["MACD_Line"] - df["Signal_Line"])


def test_obv_suma_volumen_con_signo():
    df = pd.DataFrame({"Close": [10.0, 11.0, 10.5, 10.5, 12.0], "Volume": [100.0, 200.0, 150.0, 80.0, 300.0]})
    df = calcular_obv(df, ventana_sma=2, ventana_ema=2, ventana_sma2=2)
    np.testing.assert_allclose(df["OBV"], [0, 200, 50, 50, 350])


def test_sar_debajo_del_minimo_en_tendencia_alcista():
    df = calcular_parabolic_sar(mercado_simulado())
    alcista = df[df["SAR_Trend"] == 1].iloc[1:]
    assert (alcista["SAR"] <= alcista["High"]).all()


# ---------------- Estrategias ----------------
def test_generar_posicion_long_only_y_estado_sostenido():
    df = pd.DataFrame(index=range(6))
    compra = pd.Series([False, True, False, False, False, False])
    venta = pd.Series([False, False, False, True, False, False])
    pos = generar_posicion(df, cond_compra=compra, cond_venta=venta)
    # Evento de compra -> estado 1 sostenido (ffill) hasta la venta, que se convierte en 0 (cash)
    assert pos.tolist() == [0.0, 1.0, 1.0, 0.0, 0.0, 0.0]


def test_estrategias_solo_toman_valores_0_y_1():
    df = estrategias_medias_moviles(calcular_medias_moviles(mercado_simulado()).dropna())
    for col in [c for c in df.columns if c.startswith("Pos_")]:
        assert set(df[col].unique()) <= {0.0, 1.0}


# ---------------- Backtester ----------------
def test_shift_evita_sesgo_de_anticipacion():
    df = pd.DataFrame({"Close": [100.0, 110.0, 99.0, 108.9]})
    df["Pos_X"] = [1.0, 0.0, 1.0, 1.0]
    df, _ = calcular_rendimientos(df, columnas_posicion=["Pos_X"])
    # El rendimiento del día t usa la posición del día t-1
    np.testing.assert_allclose(df["Ret_X"].values[1:], [0.10, 0.0, 0.10])


def test_costo_reduce_el_rendimiento():
    df = mercado_simulado()
    df["Pos_X"] = (np.arange(len(df)) // 10 % 2).astype(float)
    sin_costo, _ = calcular_rendimientos(df.copy(), columnas_posicion=["Pos_X"], costo_bps=0)
    con_costo, _ = calcular_rendimientos(df.copy(), columnas_posicion=["Pos_X"], costo_bps=10)
    assert con_costo["Cum_Ret_X"].iloc[-1] < sin_costo["Cum_Ret_X"].iloc[-1]


def test_metricas_buy_and_hold_retorno_total():
    df = pd.DataFrame({"Close": [100.0, 120.0, 90.0, 110.0]})
    df, cols = calcular_rendimientos(df)
    m = calcular_metricas(df, cols, [])
    assert m.loc[0, "Retorno Total (%)"] == pytest.approx(10.0)
    assert m.loc[0, "Max Drawdown (%)"] == pytest.approx(-25.0)
    assert m.loc[0, "Exposición (%)"] == 100.0


def test_operaciones_y_exposicion_de_una_estrategia():
    df = pd.DataFrame({"Close": [100.0, 101.0, 102.0, 103.0, 104.0]})
    df["Pos_X"] = [0.0, 1.0, 1.0, 0.0, 1.0]
    df, cols = calcular_rendimientos(df, columnas_posicion=["Pos_X"])
    m = calcular_metricas(df, cols, ["X"])
    assert m.loc[1, "Operaciones"] == 2
    # Posición ejecutada (shift 1) en los días 1-4: [0, 1, 1, 0] -> 50 % del tiempo invertido
    assert m.loc[1, "Exposición (%)"] == pytest.approx(50.0)


# ---------------- Flujo completo (pipeline) ----------------
def test_pipeline_elimina_calentamiento_y_genera_27_estrategias():
    df = calcular_indicadores(mercado_simulado(), **PARAMETROS_DEFECTO)
    assert not df.isna().any().any()
    df = aplicar_estrategias(df)
    posiciones = [c for c in df.columns if c.startswith("Pos_")]
    assert len(posiciones) == 27
    assert all(set(df[c].unique()) <= {0.0, 1.0} for c in posiciones)


# ---------------- Configuración ----------------
def test_configuracion_de_activos():
    assert len(CESTA_ACTIVOS) == len(set(CESTA_ACTIVOS))
    assert obtener_divisa("WALMEX.MX") == "MXN" and obtener_divisa("AAPL") == "USD"
    assert dias_anualizacion("BTC-USD") == 365 and dias_anualizacion("NAFTRAC.MX") == 252
