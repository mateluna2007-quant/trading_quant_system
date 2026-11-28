"""Caso práctico del reporte: métricas, tablas y figuras generadas con el mismo código que la terminal web.

Uso (desde la raíz del repositorio):
    python -m reporte.caso_practico

Los rangos de fechas son fijos, igual que la opción "Rango de fechas fijo" de app.py.
La primera ejecución guarda los datos OHLCV descargados en reporte/datos/ y las siguientes
los reutilizan: Yahoo Finance puede devolver precios ajustados que difieren en el séptimo
dígito entre descargas, lo que basta para alterar alguna señal en igualdades exactas
(p. ej. Parabolic SAR). Para volver a descargar: python -m reporte.caso_practico --descargar
"""
import os
import sys
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

from src.pipeline import descargar_ohlcv, calcular_indicadores, aplicar_estrategias, PARAMETROS_DEFECTO
from src.backtester import calcular_rendimientos, calcular_metricas
from src.config import obtener_divisa, dias_anualizacion

CARPETA = os.path.dirname(os.path.abspath(__file__))
RESULTADOS, FIGURAS, TABLAS, DATOS = (os.path.join(CARPETA, d) for d in ("resultados", "figuras", "tablas", "datos"))
DESCARGAR = "--descargar" in sys.argv

CASOS = {
    "naftrac_2a": {"ticker": "NAFTRAC.MX", "inicio": "2024-11-29", "fin": "2026-11-27"},
    "naftrac_4a": {"ticker": "NAFTRAC.MX", "inicio": "2022-11-28", "fin": "2026-11-27"},
    "walmex_2a": {"ticker": "WALMEX.MX", "inicio": "2024-11-29", "fin": "2026-11-27"},
}
# Selección ex ante: un seguidor de tendencia (estándar de clase), un sistema de confluencia
# y un oscilador de alta rotación.
ESTRATEGIAS_CASO = ["Pos_MM_E4_Cruce_EMA", "Pos_CONJ_E1_Momentum", "Pos_STOCH_E2_Cruce_Puro"]
COSTOS_BPS = [0, 10]

COLOR = {"Buy & Hold": "#1C1C1E", "Pos_MM_E4_Cruce_EMA": "#9B2226",
         "Pos_CONJ_E1_Momentum": "#C9A227", "Pos_STOCH_E2_Cruce_Puro": "#2E86AB"}
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
FORMATO_FECHA = matplotlib.ticker.FuncFormatter(lambda x, _: f"{MESES[mdates.num2date(x).month - 1]}-{mdates.num2date(x):%y}")


def nombre_corto(col):
    return col.replace("Pos_", "")


def obtener_datos(ticker, inicio, fin):
    """OHLCV del rango: copia guardada en reporte/datos/ o descarga nueva (y se guarda)."""
    ruta = os.path.join(DATOS, f"{ticker}_{inicio}_{fin}.csv")
    if os.path.exists(ruta) and not DESCARGAR:
        return pd.read_csv(ruta, index_col=0, parse_dates=True)
    df = descargar_ohlcv(ticker, inicio=inicio, fin=fin)
    os.makedirs(DATOS, exist_ok=True)
    df.to_csv(ruta)
    return df


def preparar(ticker, inicio, fin, **parametros):
    p = {**PARAMETROS_DEFECTO, **parametros}
    df = obtener_datos(ticker, inicio, fin)
    descargadas = len(df)
    df = calcular_indicadores(df, **p)
    df = aplicar_estrategias(df, mm_r=p["mm_r"], mm_l=p["mm_l"], bb_p=p["bb_p"], r_p=p["r_p"])
    return df, descargadas


def metricas(df, ticker, costo_bps, columnas=None):
    columnas = columnas or [c for c in df.columns if c.startswith("Pos_")]
    d, cols_ret = calcular_rendimientos(df.copy(), "Close", columnas, costo_bps=costo_bps)
    m = calcular_metricas(d, cols_ret, [nombre_corto(c) for c in columnas], periodos_anuales=dias_anualizacion(ticker))
    return d, m


def figura_curvas(d, titulo, ruta, divisa):
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.plot(d.index, d["Cum_Retorno_Mercado"], color=COLOR["Buy & Hold"], lw=2.2, label="Buy & Hold")
    for col in ESTRATEGIAS_CASO:
        ax.plot(d.index, d[f"Cum_{col.replace('Pos_', 'Ret_')}"], color=COLOR[col], lw=1.6, label=nombre_corto(col))
    ax.axhline(1, color="#7f8c8d", ls="--", lw=0.8)
    ax.set_title(titulo, fontsize=11)
    ax.set_ylabel(f"Capital (base 1.0, {divisa})")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8, ncol=2, loc="upper left")
    ax.xaxis.set_major_formatter(FORMATO_FECHA)
    fig.tight_layout()
    fig.savefig(ruta, dpi=200)
    plt.close(fig)


def figura_cruce_ema(df, ruta):
    pos = df["Pos_MM_E4_Cruce_EMA"]
    cambios = pos.diff().fillna(0)
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.fill_between(df.index, df["Close"].min() * 0.97, df["Close"].max() * 1.02, where=df["EMA_20"] > df["EMA_50"],
                    color="#27ae60", alpha=0.08, label="EMA 20 > EMA 50 (estado alcista)")
    ax.fill_between(df.index, df["Close"].min() * 0.97, df["Close"].max() * 1.02, where=pos.shift(1) == 1,
                    color="#9B2226", alpha=0.18, label="Capital invertido por MM_E4")
    ax.plot(df.index, df["Close"], color="#1C1C1E", lw=1.2, label="Cierre")
    ax.plot(df.index, df["EMA_20"], color="#C9A227", lw=1.3, label="EMA 20")
    ax.plot(df.index, df["EMA_50"], color="#6A1B29", lw=1.3, label="EMA 50")
    ax.scatter(df.index[cambios == 1], df["Close"][cambios == 1], marker="^", s=70, color="#27ae60", edgecolor="black", zorder=5, label="Entrada")
    ax.scatter(df.index[cambios == -1], df["Close"][cambios == -1], marker="X", s=60, color="#9B2226", zorder=5, label="Salida a cash")
    ax.set_ylim(df["Close"].min() * 0.97, df["Close"].max() * 1.02)
    ax.set_title("NAFTRAC.MX: cruce EMA 20/50 y periodos invertidos de MM_E4", fontsize=11)
    ax.set_ylabel("Precio (MXN)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=7.5, ncol=2, loc="upper left")
    ax.xaxis.set_major_formatter(FORMATO_FECHA)
    fig.tight_layout()
    fig.savefig(ruta, dpi=200)
    plt.close(fig)


def figura_dispersion(m_a, m_b, ruta, periodo):
    a = m_a.iloc[1:].set_index("Estrategia")["Sharpe Ratio"]
    b = m_b.iloc[1:].set_index("Estrategia")["Sharpe Ratio"].reindex(a.index)
    orden = a.sort_values().index
    y = np.arange(len(orden))
    fig, ax = plt.subplots(figsize=(8.5, 7.5))
    ax.scatter(a[orden], y, color="#9B2226", s=28, label="NAFTRAC.MX (tendencia alcista)", zorder=3)
    ax.scatter(b[orden], y, color="#2E86AB", s=28, marker="s", label="WALMEX.MX (lateral/bajista)", zorder=3)
    ax.axvline(m_a.iloc[0]["Sharpe Ratio"], color="#9B2226", ls="--", lw=1, label="Buy & Hold NAFTRAC")
    ax.axvline(m_b.iloc[0]["Sharpe Ratio"], color="#2E86AB", ls=":", lw=1.2, label="Buy & Hold WALMEX")
    ax.set_yticks(y)
    ax.set_yticklabels([e.replace(" (Long-Only)", "") for e in orden], fontsize=7)
    ax.set_xlabel("Ratio de Sharpe (rf = 0, 252 días)")
    ax.set_title(f"Sharpe de las 27 estrategias en dos regímenes ({periodo})", fontsize=10.5)
    ax.grid(alpha=0.3, axis="x")
    ax.legend(fontsize=7.5, loc="lower right")
    fig.tight_layout()
    fig.savefig(ruta, dpi=200)
    plt.close(fig)


def tabla_tex(m, ruta, columnas_extra=True):
    """Tabla booktabs con las métricas (signos y decimales tal como los entrega el backtester)."""
    filas = []
    for _, r in m.iterrows():
        nombre = r["Estrategia"].replace(" (Long-Only)", "").replace("_", r"\_").replace("&", r"\&")
        # Los números van en modo matemático para que el signo negativo se imprima como menos (−) y no como guion
        celdas = [nombre, f"${r['Retorno Total (%)']:.2f}$", f"${r['Volatilidad Anual (%)']:.2f}$",
                  f"${r['Max Drawdown (%)']:.2f}$", f"${r['Sharpe Ratio']:.2f}$"]
        if columnas_extra:
            celdas += [f"${int(r['Operaciones'])}$", f"${r['Exposición (%)']:.1f}$"]
        filas.append(" & ".join(celdas) + r" \\")
    with open(ruta, "w", encoding="utf-8") as f:
        f.write("\n".join(filas) + "\n")


def sensibilidad_parametros(ticker, inicio, fin):
    """Ejemplos numéricos del impacto de modificar parámetros (sección teórica del reporte)."""
    base, _ = preparar(ticker, inicio, fin)
    resultados = {}
    for etiqueta, params in {"mm_20_50": {}, "mm_10_30": {"mm_r": 10, "mm_l": 30}}.items():
        df, _ = preparar(ticker, inicio, fin, **params)
        _, m = metricas(df, ticker, 0, ["Pos_MM_E4_Cruce_EMA"])
        resultados[etiqueta] = {"operaciones": int(m.iloc[1]["Operaciones"]), "retorno": float(m.iloc[1]["Retorno Total (%)"]),
                                "exposicion": float(m.iloc[1]["Exposición (%)"]), "sesiones": len(df)}
    for k in [2.0, 2.5]:
        df, _ = preparar(ticker, inicio, fin, bb_s=k)
        fuera = ((df["Close"] > df["UB_20"]) | (df["Close"] < df["LB_20"])).mean() * 100
        resultados[f"bb_{k}"] = {"pct_fuera_bandas": round(float(fuera), 1)}
    for n in [14, 7]:
        df, _ = preparar(ticker, inicio, fin, r_p=n)
        rsi = df[f"RSI_{n}"]
        resultados[f"rsi_{n}"] = {"pct_extremos": round(float(((rsi > 70) | (rsi < 30)).mean() * 100), 1)}
    for k in [14, 5]:
        df, _ = preparar(ticker, inicio, fin, s_k=k)
        cruces = ((df["%K"] > df["%D"]) & (df["%K"].shift(1) <= df["%D"].shift(1))).sum()
        resultados[f"stoch_{k}"] = {"cruces_alcistas": int(cruces)}
    ema_sobre = (base["EMA_20"] > base["EMA_50"]).mean() * 100
    resultados["ema20_sobre_ema50_pct"] = round(float(ema_sobre), 1)
    return resultados


def verificacion_suavizado(sesiones_calentamiento):
    """Peso que conserva el valor semilla de cada suavizado exponencial al terminar el calentamiento."""
    filas = {}
    for nombre, alfa in {"EMA 20": 2 / 21, "EMA 50": 2 / 51, "EMA 12 (MACD)": 2 / 13, "EMA 26 (MACD)": 2 / 27,
                         "Wilder 14 (RSI, ADX)": 1 / 14}.items():
        filas[nombre] = {"alfa": round(alfa, 4), "vida_media": round(float(np.log(0.5) / np.log(1 - alfa)), 1),
                         "peso_semilla_pct": round(float((1 - alfa) ** sesiones_calentamiento * 100), 1)}
    return filas


def main():
    for d in (RESULTADOS, FIGURAS, TABLAS):
        os.makedirs(d, exist_ok=True)
    resumen, completas = {}, {}
    for clave, caso in CASOS.items():
        t = caso["ticker"]
        df, descargadas = preparar(t, caso["inicio"], caso["fin"])
        info = {**caso, "divisa": obtener_divisa(t), "sesiones_descargadas": descargadas, "sesiones_backtest": len(df),
                "backtest_desde": str(df.index[0].date()), "backtest_hasta": str(df.index[-1].date()),
                "cierre_inicial": round(float(df["Close"].iloc[0]), 2), "cierre_final": round(float(df["Close"].iloc[-1]), 2)}
        for costo in COSTOS_BPS:
            d, m = metricas(df, t, costo)
            m.to_csv(os.path.join(RESULTADOS, f"{clave}_{costo}bps.csv"), index=False)
            completas[(clave, costo)] = m
            seleccion = m[m["Estrategia"].str.replace(" (Long-Only)", "", regex=False).isin(
                ["Buy & Hold (Mercado)"] + [nombre_corto(c) for c in ESTRATEGIAS_CASO])]
            info[f"seleccion_{costo}bps"] = seleccion.to_dict(orient="records")
            tabla_tex(seleccion, os.path.join(TABLAS, f"{clave}_{costo}bps.tex"))
            if costo == 0:
                # El título muestra el periodo evaluado (tras el calentamiento), no el rango descargado
                titulo = f"{t}: capital Long-Only vs Buy & Hold ({df.index[0]:%d/%m/%Y} a {df.index[-1]:%d/%m/%Y}, {info['divisa']})"
                figura_curvas(d, titulo, os.path.join(FIGURAS, f"curvas_{clave}.png"), info["divisa"])
                bh = d["Cum_Retorno_Mercado"]
                caida = bh / bh.cummax() - 1
                info["bh_fecha_valle"] = str(caida.idxmin().date())
                info["bh_fecha_pico_previo"] = str(bh.loc[:caida.idxmin()].idxmax().date())
                for col in ESTRATEGIAS_CASO:
                    cambios = df[col].diff().fillna(0)
                    info[f"entradas_{nombre_corto(col)}"] = [str(x.date()) for x in df.index[cambios == 1]][:6]
        if clave == "naftrac_2a":
            figura_cruce_ema(df, os.path.join(FIGURAS, "cruce_ema_naftrac_2a.png"))
            info["calentamiento"] = descargadas - len(df)
        resumen[clave] = info

    tabla_tex(completas[("naftrac_2a", 0)], os.path.join(TABLAS, "anexo_naftrac_2a_0bps.tex"))
    n2a = resumen["naftrac_2a"]
    periodo = f"{pd.Timestamp(n2a['backtest_desde']):%d/%m/%Y} a {pd.Timestamp(n2a['backtest_hasta']):%d/%m/%Y}"
    figura_dispersion(completas[("naftrac_2a", 0)], completas[("walmex_2a", 0)], os.path.join(FIGURAS, "dispersion_sharpe.png"), periodo)
    resumen["sensibilidad_parametros"] = sensibilidad_parametros(**{k: CASOS["naftrac_2a"][k] for k in ("ticker", "inicio", "fin")})
    resumen["verificacion_suavizado"] = verificacion_suavizado(resumen["naftrac_2a"]["calentamiento"])
    sharpe_n = completas[("naftrac_2a", 0)].iloc[1:].set_index("Estrategia")["Sharpe Ratio"]
    sharpe_w = completas[("walmex_2a", 0)].iloc[1:].set_index("Estrategia")["Sharpe Ratio"].reindex(sharpe_n.index)
    resumen["dispersion"] = {
        "naftrac_supera_bh_sharpe": int((sharpe_n > completas[("naftrac_2a", 0)].iloc[0]["Sharpe Ratio"]).sum()),
        "walmex_supera_bh_sharpe": int((sharpe_w > completas[("walmex_2a", 0)].iloc[0]["Sharpe Ratio"]).sum()),
        # Correlación de Spearman = correlación de Pearson entre los rangos
        "spearman_sharpe_naftrac_walmex": round(float(sharpe_n.rank().corr(sharpe_w.rank())), 2),
        "top3_naftrac": [e.replace(" (Long-Only)", "") for e in sharpe_n.sort_values(ascending=False).index[:3]],
        "top3_naftrac_sharpe_en_walmex": [float(sharpe_w[e]) for e in sharpe_n.sort_values(ascending=False).index[:3]],
    }
    with open(os.path.join(RESULTADOS, "resumen.json"), "w", encoding="utf-8") as f:
        json.dump(resumen, f, indent=1, ensure_ascii=False)
    print(json.dumps({k: v for k, v in resumen.items() if k in ("sensibilidad_parametros", "verificacion_suavizado", "dispersion")}, indent=1, ensure_ascii=False))
    for clave in CASOS:
        print(clave, {k: resumen[clave][k] for k in ("backtest_desde", "backtest_hasta", "sesiones_backtest", "cierre_inicial", "cierre_final")})


if __name__ == "__main__":
    main()
