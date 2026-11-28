import os
import json
import datetime
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# Importar ecosistema completo
from src.pipeline import descargar_ohlcv, calcular_indicadores, aplicar_estrategias
from src.backtester import calcular_rendimientos, calcular_metricas
from src.config import CESTA_ACTIVOS, PERIODOS_HISTORICOS, obtener_divisa, dias_anualizacion

# ==========================================
# Configuración visual
# ==========================================
# El tema general (fondo, tipografía y bordes) está en .streamlit/config.toml.
# Paleta de las gráficas, validada para daltonismo sobre el fondo oscuro:
# azul = serie principal, aqua = alza, naranja = baja; los grises marcan referencias.
COLOR = {
    "texto": "#f2f4f5",
    "texto_2": "#a3aab0",
    "texto_3": "#8a939a",
    "rejilla": "#16191c",
    "eje": "#22272b",
    "superficie": "#0b0d0f",
    "neutro": "#c9ced2",
    "tenue": "#6b7378",
    "serie": "#338ced",
    "alza": "#00a888",
    "baja": "#e76624",
}
# Orden fijo para comparar estrategias: cada estrategia conserva su color mientras esté seleccionada
PALETA_ESTRATEGIAS = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"]
RELLENO_BANDAS = "rgba(201,206,210,0.06)"
# Gráficas sin el logotipo de Plotly; los meses del eje se rotulan en español con MESES
CONFIG_GRAFICAS = {"displaylogo": False}
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

st.set_page_config(page_title="Terminal Quant", page_icon=":material/candlestick_chart:",
                   layout="wide", initial_sidebar_state="expanded")

st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500&display=swap');
    [data-testid="stDecoration"] { display: none; }
    [data-testid="stHeader"] { background: transparent; }
    .block-container { padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1440px; }
    h1, h2, h3, h4 { letter-spacing: -0.02em; }
    [data-testid="stMarkdownContainer"] p.etiqueta { font-family: 'Geist Mono', ui-monospace, monospace !important; font-size: 0.7rem !important;
        letter-spacing: 0.12em !important; text-transform: uppercase; color: #a3aab0 !important; margin: 0 0 0.45rem 0 !important; line-height: 1.4 !important; }
    [data-testid="stMarkdownContainer"] p.titulo { font-size: 1.85rem !important; font-weight: 500 !important; letter-spacing: -0.035em !important;
        line-height: 1.15 !important; color: #f2f4f5 !important; margin: 0 0 1.4rem 0 !important; }
    [data-testid="stMarkdownContainer"] p.subtitulo { font-size: 1.05rem !important; font-weight: 500 !important; letter-spacing: -0.01em !important;
        color: #f2f4f5 !important; margin: 1.6rem 0 0.2rem 0 !important; }
    [data-testid="stMarkdownContainer"] p.marca-nombre { font-size: 1.3rem !important; font-weight: 600 !important; letter-spacing: -0.03em !important;
        color: #f2f4f5 !important; margin: 0 !important; }
    [data-testid="stMarkdownContainer"] p.marca-sub { font-size: 0.82rem !important; color: #a3aab0 !important; margin: 0.2rem 0 0 0 !important; }
    [data-testid="stMetric"] { background: #0b0d0f; border: 1px solid #1f2427; border-radius: 10px; padding: 14px 16px 12px; }
    [data-testid="stMetricLabel"] p { font-family: 'Geist Mono', ui-monospace, monospace; font-size: 0.68rem !important; letter-spacing: 0.1em;
        text-transform: uppercase; color: #a3aab0; }
    [data-testid="stMetricValue"] { font-size: 1.15rem !important; letter-spacing: -0.02em; }
    [data-testid="stMetricValue"] * { white-space: normal !important; overflow: visible !important; text-overflow: clip !important; }
    [role="tablist"] { gap: 28px; border-bottom: 1px solid #1f2427; }
    [data-testid="stTab"] p { font-size: 0.95rem !important; font-weight: 500; color: #a3aab0; }
    [data-testid="stTab"][aria-selected="true"] p { color: #f2f4f5; }
    [data-testid="stTab"] .react-aria-SelectionIndicator { background-color: #f2f4f5 !important; height: 1px !important; }
    [data-testid="stMultiSelectTagsContainer"] span[data-tag] { background-color: #15181b !important; border: 1px solid #2a2f33;
        border-radius: 999px !important; }
    [data-testid="stMultiSelectTagsContainer"] span[data-tag] span { color: #f2f4f5 !important; }
    </style>
""", unsafe_allow_html=True)


def etiqueta(texto, destino=st):
    """Rótulo corto en mayúsculas sobre una sección."""
    destino.markdown(f'<p class="etiqueta">{texto}</p>', unsafe_allow_html=True)


def titulo(rotulo, texto):
    st.markdown(f'<p class="etiqueta">{rotulo}</p><p class="titulo">{texto}</p>', unsafe_allow_html=True)


def subtitulo(texto):
    st.markdown(f'<p class="subtitulo">{texto}</p>', unsafe_allow_html=True)


def linea_umbral(fig, y, fila, punteada=False):
    fig.add_hline(y=y, line_dash="dot" if punteada else "dash", line_color=COLOR["tenue"], line_width=1, row=fila, col=1)


def marcas_de_fecha(indice):
    """Marcas del eje x al inicio de cada mes (cada 1, 2, 3 o 6 meses según el periodo), rotuladas en español."""
    inicio, fin = indice.min(), indice.max()
    meses = (fin.year - inicio.year) * 12 + fin.month - inicio.month
    paso = 1 if meses <= 8 else 2 if meses <= 16 else 3 if meses <= 30 else 6
    fechas = [f for f in pd.date_range(inicio.to_period("M").to_timestamp(), fin, freq=f"{paso}MS") if f >= inicio]
    return fechas, [f"{MESES[f.month - 1]} {f:%Y}" for f in fechas]


def estilo_figura(fig, altura, titulo_grafico=None, indice=None):
    """Estilo común de las gráficas: fondo transparente, rejilla tenue y línea vertical de lectura."""
    fig.update_layout(
        height=altura, template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Geist, ui-sans-serif, system-ui, sans-serif", color=COLOR["texto_2"], size=12),
        margin=dict(l=8, r=8, t=70 if titulo_grafico else 44, b=8),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, traceorder="normal",
                    bgcolor="rgba(0,0,0,0)", font=dict(color=COLOR["texto_2"], size=11)),
        hovermode="x unified",
        hoverlabel=dict(bgcolor="#0e1113", bordercolor="#2a2f33",
                        font=dict(family="Geist Mono, ui-monospace, monospace", color=COLOR["texto"], size=12)),
    )
    if titulo_grafico:
        fig.update_layout(title=dict(text=titulo_grafico, x=0, xanchor="left", font=dict(color=COLOR["texto"], size=14)))
    fig.update_xaxes(showgrid=True, gridcolor=COLOR["rejilla"], zeroline=False, linecolor=COLOR["eje"], rangeslider_visible=False,
                     showspikes=True, spikemode="across", spikesnap="cursor", spikethickness=1, spikecolor="#3a4146", spikedash="solid")
    fig.update_yaxes(showgrid=True, gridcolor=COLOR["rejilla"], zeroline=False, linecolor=COLOR["eje"])
    if indice is not None and len(indice) > 1:
        fechas, rotulos = marcas_de_fecha(indice)
        fig.update_xaxes(tickvals=fechas, ticktext=rotulos, hoverformat="%d/%m/%Y")
    # Títulos de los paneles alineados a la izquierda, en gris
    fig.update_annotations(font=dict(color=COLOR["texto_2"], size=12), x=0, xanchor="left")
    return fig


def color_posicion(valor):
    return f"color: {COLOR['alza']}" if valor == "Largo" else f"color: {COLOR['texto_3']}"


@st.cache_data(ttl=3600)
def load_scanner_data():
    if os.path.exists('data/latest_market_scan.json'):
        try:
            with open('data/latest_market_scan.json', 'r', encoding='utf-8') as f: return json.load(f)
        except (OSError, ValueError): return []
    return []

scanner_data = load_scanner_data()
df_scanner = pd.DataFrame(scanner_data) if scanner_data else pd.DataFrame()

# ==========================================
# Barra Lateral (Sidebar)
# ==========================================
st.sidebar.markdown('<p class="marca-nombre">Terminal Quant</p>'
                    '<p class="marca-sub">Indicadores técnicos y backtesting Long-Only</p>', unsafe_allow_html=True)
st.sidebar.markdown("---")

activos_disponibles = list(CESTA_ACTIVOS)
if not df_scanner.empty and "Activo" in df_scanner.columns:
    activos_disponibles += [a for a in df_scanner["Activo"].tolist() if a not in activos_disponibles]

activo_seleccionado = st.sidebar.selectbox("Activo", activos_disponibles)
ticker_libre = st.sidebar.text_input("Otro ticker (Yahoo Finance)", "", placeholder="Ej. BIMBOA.MX, SPY").strip().upper()
if ticker_libre:
    activo_seleccionado = ticker_libre
divisa = obtener_divisa(activo_seleccionado)
usar_fechas = st.sidebar.toggle("Rango de fechas fijo", value=False,
                                help="Fija inicio y fin para que el backtest sea reproducible en cualquier día.")
if usar_fechas:
    fecha_inicio = st.sidebar.date_input("Inicio", value=datetime.date.today() - datetime.timedelta(days=730))
    fecha_fin = st.sidebar.date_input("Fin (incluido)", value=datetime.date.today())
    periodo = None
else:
    fecha_inicio = fecha_fin = None
    periodo = st.sidebar.select_slider("Período histórico", options=PERIODOS_HISTORICOS, value="1y")

with st.sidebar.expander("Parámetros de indicadores", expanded=False):
    st.markdown("**Medias móviles**")
    mm_rapida = st.number_input("Rápida", 5, 200, 20)
    mm_lenta = st.number_input("Lenta", 10, 300, 50)

    st.markdown("**Bandas de Bollinger**")
    bb_periodos = st.number_input("Periodos (BB)", 5, 100, 20)
    bb_std = st.number_input("Desviación", 1.0, 5.0, 2.0, step=0.1)

    st.markdown("**MACD**")
    macd_r = st.number_input("Rápida (MACD)", 2, 50, 12)
    macd_l = st.number_input("Lenta (MACD)", 5, 100, 26)
    macd_s = st.number_input("Señal (MACD)", 2, 50, 9)

    st.markdown("**RSI y ADX**")
    rsi_p = st.number_input("Periodos RSI", 2, 100, 14)
    adx_p = st.number_input("Periodos ADX", 2, 100, 14)

    st.markdown("**Estocástico**")
    sto_k = st.number_input("%K", 2, 50, 14)
    sto_d = st.number_input("%D", 2, 50, 3)

    st.markdown("**Parabolic SAR**")
    sar_paso = st.number_input("Paso SAR", 0.001, 0.1, 0.02, format="%.3f")
    sar_max = st.number_input("Máx SAR", 0.05, 1.0, 0.2, format="%.2f")

st.sidebar.markdown("---")
opcion_sma = f"SMA ({mm_rapida}, {mm_lenta})"
opcion_ema = f"EMA ({mm_rapida}, {mm_lenta})"

etiqueta("Capas del gráfico principal", st.sidebar)
overlays_seleccionados = st.sidebar.multiselect("Superposiciones técnicas", [opcion_sma, opcion_ema, "Bollinger", "Parabolic SAR"], default=[opcion_ema, "Bollinger"], label_visibility="collapsed")

etiqueta("Paneles inferiores", st.sidebar)
subplots_seleccionados = st.sidebar.multiselect("Osciladores", ["Volumen", "MACD", "RSI", "OBV", "ADX", "Estocástico"], default=["Volumen", "MACD"], label_visibility="collapsed")

st.sidebar.markdown("---")
st.sidebar.caption("Proyecto Final · Módulo VI · Diplomado en Finanzas Bursátiles Cuantitativas con Python  \n"
                   "Mateo Rafael Luna Paredes  \n"
                   "Uso académico: no constituye recomendación de inversión.")

# ==========================================
# CÁLCULOS DINÁMICOS EN BACKEND
# ==========================================
@st.cache_data(ttl=3600, show_spinner="Procesando datos...")
def obtener_datos_grafica(ticker, period, inicio, fin, mm_r, mm_l, bb_p, bb_s, m_r, m_l, m_s, r_p, a_p, s_k, s_d, sar_p, sar_m):
    df = descargar_ohlcv(ticker, period=period, inicio=inicio, fin=fin)
    if df is None: return None
    return calcular_indicadores(df, mm_r, mm_l, bb_p, bb_s, m_r, m_l, m_s, r_p, a_p, s_k, s_d, sar_p, sar_m)

df_chart = obtener_datos_grafica(activo_seleccionado, periodo, fecha_inicio, fecha_fin, mm_rapida, mm_lenta, bb_periodos, bb_std, macd_r, macd_l, macd_s, rsi_p, adx_p, sto_k, sto_d, sar_paso, sar_max)
if df_chart is None or df_chart.empty:
    st.warning(f"No se obtuvieron datos suficientes para **{activo_seleccionado}**. Verifique el ticker en Yahoo Finance o amplíe el período histórico.")

if df_chart is not None and not df_chart.empty:
    df_chart = aplicar_estrategias(df_chart, mm_r=mm_rapida, mm_l=mm_lenta, bb_p=bb_periodos, r_p=rsi_p)

# ==========================================
# VISTA PRINCIPAL (3 PESTAÑAS)
# ==========================================
tab_grafico, tab_datos, tab_backtest = st.tabs(["Análisis Gráfico", "Desglose Técnico", "Evaluación y Backtesting"])

# ----------------- TAB 1: GRÁFICO -----------------
with tab_grafico:
    titulo("Análisis gráfico", activo_seleccionado)
    if not df_scanner.empty:
        df_activo = df_scanner[df_scanner["Activo"] == activo_seleccionado]
        if not df_activo.empty:
            data_activo = df_activo.iloc[0]
            fecha_escaneo = data_activo.get('Fecha')
            etiqueta(f"Último escaneo · {pd.Timestamp(fecha_escaneo):%d/%m/%Y}" if isinstance(fecha_escaneo, str) else "Último escaneo")
            kpi1, kpi2, kpi3, kpi4, kpi5 = st.columns(5)
            cierre_scanner = data_activo.get('Cierre', data_activo.get('Cierre_USD', 0))
            kpi1.metric(f"Último cierre ({divisa})", f"${cierre_scanner:,.2f}")
            kpi2.metric("RSI 14", data_activo.get('RSI_14', 0))
            kpi3.metric("ADX 14", data_activo.get('Fuerza_ADX', 0))
            # Espacio de ancho cero tras la diagonal: si el texto no cabe, se corta ahí y no a mitad de palabra
            kpi4.metric("MACD", str(data_activo.get('Diagnostico_MACD', 'N/A')).replace("/", "/​"))
            kpi5.metric("Mandato", data_activo.get('Mandato_Global_Sugerido', 'N/A'))

    st.markdown("<br>", unsafe_allow_html=True)
    if df_chart is not None and not df_chart.empty:
        num_subplots = len(subplots_seleccionados)
        row_heights = [0.5] + [(0.5 / num_subplots)] * num_subplots if num_subplots > 0 else [1.0]
        fig = make_subplots(rows=num_subplots+1, cols=1, shared_xaxes=True, vertical_spacing=0.04, subplot_titles=["Precio"] + subplots_seleccionados, row_heights=row_heights)

        fig.add_trace(go.Candlestick(x=df_chart.index, open=df_chart['Open'], high=df_chart['High'], low=df_chart['Low'], close=df_chart['Close'], name='Precio',
                                     increasing=dict(line=dict(color=COLOR["alza"], width=1), fillcolor=COLOR["alza"]),
                                     decreasing=dict(line=dict(color=COLOR["baja"], width=1), fillcolor=COLOR["baja"])), row=1, col=1)

        if opcion_sma in overlays_seleccionados:
            fig.add_trace(go.Scatter(x=df_chart.index, y=df_chart[f'SMA_{mm_rapida}'], line=dict(color=COLOR["serie"], width=1.5), name=f'SMA {mm_rapida}'), row=1, col=1)
            fig.add_trace(go.Scatter(x=df_chart.index, y=df_chart[f'SMA_{mm_lenta}'], line=dict(color=COLOR["neutro"], width=1.5), name=f'SMA {mm_lenta}'), row=1, col=1)
        if opcion_ema in overlays_seleccionados:
            fig.add_trace(go.Scatter(x=df_chart.index, y=df_chart[f'EMA_{mm_rapida}'], line=dict(color=COLOR["serie"], width=1.5, dash='dash'), name=f'EMA {mm_rapida}'), row=1, col=1)
            fig.add_trace(go.Scatter(x=df_chart.index, y=df_chart[f'EMA_{mm_lenta}'], line=dict(color=COLOR["neutro"], width=1.5, dash='dash'), name=f'EMA {mm_lenta}'), row=1, col=1)
        if "Bollinger" in overlays_seleccionados:
            fig.add_trace(go.Scatter(x=df_chart.index, y=df_chart[f'UB_{bb_periodos}'], line=dict(color=COLOR["tenue"], width=1, dash='dot'), name='Banda sup.'), row=1, col=1)
            fig.add_trace(go.Scatter(x=df_chart.index, y=df_chart[f'LB_{bb_periodos}'], line=dict(color=COLOR["tenue"], width=1, dash='dot'), name='Banda inf.', fill='tonexty', fillcolor=RELLENO_BANDAS), row=1, col=1)
        if "Parabolic SAR" in overlays_seleccionados:
            fig.add_trace(go.Scatter(x=df_chart.index, y=df_chart['SAR'], mode='markers', marker=dict(color=COLOR["neutro"], size=3), name='SAR'), row=1, col=1)

        current_row = 2
        for subplot in subplots_seleccionados:
            if subplot == "Volumen":
                colores_volumen = [COLOR["alza"] if c >= o else COLOR["baja"] for c, o in zip(df_chart['Close'], df_chart['Open'])]
                fig.add_trace(go.Bar(x=df_chart.index, y=df_chart['Volume'], marker_color=colores_volumen, marker_line_width=0, opacity=0.55, name='Volumen'), row=current_row, col=1)
            elif subplot == "MACD":
                fig.add_trace(go.Scatter(x=df_chart.index, y=df_chart['MACD_Line'], line=dict(color=COLOR["serie"], width=1.5), name='MACD'), row=current_row, col=1)
                fig.add_trace(go.Scatter(x=df_chart.index, y=df_chart['Signal_Line'], line=dict(color=COLOR["neutro"], width=1.3), name='Señal'), row=current_row, col=1)
                colores_hist = [COLOR["alza"] if val >= 0 else COLOR["baja"] for val in df_chart['Histograma']]
                fig.add_trace(go.Bar(x=df_chart.index, y=df_chart['Histograma'], marker_color=colores_hist, marker_line_width=0, opacity=0.6, name='Histograma'), row=current_row, col=1)
            elif subplot == "RSI":
                fig.add_trace(go.Scatter(x=df_chart.index, y=df_chart[f'RSI_{rsi_p}'], line=dict(color=COLOR["serie"], width=1.5), name=f'RSI {rsi_p}'), row=current_row, col=1)
                linea_umbral(fig, 70, current_row)
                linea_umbral(fig, 30, current_row)
            elif subplot == "OBV":
                fig.add_trace(go.Scatter(x=df_chart.index, y=df_chart['OBV'], line=dict(color=COLOR["serie"], width=1.5), name='OBV'), row=current_row, col=1)
                fig.add_trace(go.Scatter(x=df_chart.index, y=df_chart['OBV_SMA20'], line=dict(color=COLOR["neutro"], width=1.3, dash='dot'), name='SMA 20 (OBV)'), row=current_row, col=1)
            elif subplot == "ADX":
                fig.add_trace(go.Scatter(x=df_chart.index, y=df_chart['ADX'], line=dict(color=COLOR["neutro"], width=2), name=f'ADX {adx_p}'), row=current_row, col=1)
                fig.add_trace(go.Scatter(x=df_chart.index, y=df_chart['+DI'], line=dict(color=COLOR["alza"], width=1.2), name='+DI'), row=current_row, col=1)
                fig.add_trace(go.Scatter(x=df_chart.index, y=df_chart['-DI'], line=dict(color=COLOR["baja"], width=1.2), name='-DI'), row=current_row, col=1)
                linea_umbral(fig, 25, current_row)
            elif subplot == "Estocástico":
                fig.add_trace(go.Scatter(x=df_chart.index, y=df_chart['%K'], line=dict(color=COLOR["serie"], width=1.5), name='%K'), row=current_row, col=1)
                fig.add_trace(go.Scatter(x=df_chart.index, y=df_chart['%D'], line=dict(color=COLOR["neutro"], width=1.3, dash='dot'), name='%D'), row=current_row, col=1)
                linea_umbral(fig, 80, current_row)
                linea_umbral(fig, 20, current_row)
            current_row += 1

        estilo_figura(fig, 520 + (190 * num_subplots), indice=df_chart.index)
        st.plotly_chart(fig, width="stretch", theme=None, config=CONFIG_GRAFICAS)

# ----------------- TAB 2: DATOS DINÁMICOS -----------------
with tab_datos:
    titulo("Desglose técnico", activo_seleccionado)

    if df_chart is not None and not df_chart.empty:
        ultima_fila = df_chart.iloc[-1]

        etiqueta(f"Último cierre del periodo · {df_chart.index[-1]:%d/%m/%Y}")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric(f"Cierre ({divisa})", f"${ultima_fila['Close']:,.2f}")
        c2.metric("Volumen", f"{ultima_fila['Volume']:,.0f}")
        c3.metric(f"RSI {rsi_p}", f"{ultima_fila[f'RSI_{rsi_p}']:.2f}")
        c4.metric(f"ADX {adx_p}", f"{ultima_fila['ADX']:.2f}")

        filas_desglose_individual = []
        filas_desglose_conjunta = []

        for col in df_chart.columns:
            if col.startswith('Pos_'):
                val = ultima_fila[col]
                estado = "Largo" if val == 1.0 else "Efectivo"

                familia = ""
                valores = ""
                nombre_estrategia = col.replace('Pos_', '')

                if 'Pos_CONJ_' in col:
                    familia = "Confluencia"
                    if 'E1' in col: valores = f"Cierre: {ultima_fila['Close']:.2f} | EMA {mm_lenta}: {ultima_fila[f'EMA_{mm_lenta}']:.2f} | MACD: {ultima_fila['MACD_Line']:.2f}"
                    elif 'E2' in col: valores = f"BB inf.: {ultima_fila[f'LB_{bb_periodos}']:.2f} | BB sup.: {ultima_fila[f'UB_{bb_periodos}']:.2f} | RSI: {ultima_fila[f'RSI_{rsi_p}']:.2f}"
                    elif 'E3' in col: valores = f"ADX: {ultima_fila['ADX']:.2f} | EMA {mm_lenta}: {ultima_fila[f'EMA_{mm_lenta}']:.2f} | %K: {ultima_fila['%K']:.2f}"
                elif 'MM_' in col:
                    familia = "Medias móviles"
                    valores = f"Cierre: {ultima_fila['Close']:.2f} | Rápida: {ultima_fila[f'EMA_{mm_rapida}']:.2f} | Lenta: {ultima_fila[f'EMA_{mm_lenta}']:.2f}"
                elif 'BB_' in col:
                    familia = "Bandas de Bollinger"
                    valores = f"Sup.: {ultima_fila[f'UB_{bb_periodos}']:.2f} | Cierre: {ultima_fila['Close']:.2f} | Inf.: {ultima_fila[f'LB_{bb_periodos}']:.2f}"
                elif 'STOCH_' in col:
                    familia = "Estocástico"
                    valores = f"%K: {ultima_fila['%K']:.2f} | %D: {ultima_fila['%D']:.2f}"
                elif 'OBV_' in col:
                    familia = "On-Balance Volume"
                    valores = f"OBV: {ultima_fila['OBV']:,.0f} | SMA 20: {ultima_fila['OBV_SMA20']:,.0f}"
                elif 'MACD_' in col:
                    familia = "MACD"
                    valores = f"MACD: {ultima_fila['MACD_Line']:.2f} | Señal: {ultima_fila['Signal_Line']:.2f} | Hist.: {ultima_fila['Histograma']:.2f}"
                elif 'ADX_' in col:
                    familia = "ADX / DMI"
                    valores = f"ADX: {ultima_fila['ADX']:.2f} | +DI: {ultima_fila['+DI']:.2f} | -DI: {ultima_fila['-DI']:.2f}"
                elif 'RSI_' in col:
                    familia = "RSI"
                    valores = f"RSI: {ultima_fila[f'RSI_{rsi_p}']:.2f} | SMA 9: {ultima_fila.get(f'SMA9_del_RSI', 0):.2f}"
                elif 'SAR_' in col:
                    familia = "Parabolic SAR"
                    valores = f"SAR: {ultima_fila['SAR']:.2f} | Cierre: {ultima_fila['Close']:.2f}"

                fila_obj = {
                    "Familia": familia,
                    "Estrategia": nombre_estrategia.replace('_', ' '),
                    "Lecturas clave": valores,
                    "Posición": estado
                }

                if 'Pos_CONJ_' in col: filas_desglose_conjunta.append(fila_obj)
                else: filas_desglose_individual.append(fila_obj)

        column_cfg = {
            "Familia": st.column_config.TextColumn("Familia", width="medium"),
            "Estrategia": st.column_config.TextColumn("Estrategia", width="medium"),
            "Lecturas clave": st.column_config.TextColumn("Lecturas clave", width="large"),
            "Posición": st.column_config.TextColumn("Posición", width="small")
        }

        df_dinamico = pd.DataFrame(filas_desglose_individual)
        subtitulo(f"Estrategias individuales · {int((df_dinamico['Posición'] == 'Largo').sum())} de {len(df_dinamico)} en largo")
        st.dataframe(df_dinamico.style.map(color_posicion, subset=["Posición"]), width="stretch", hide_index=True,
                     column_config=column_cfg, height=(len(df_dinamico) + 1) * 35 + 3)

        df_conjunto = pd.DataFrame(filas_desglose_conjunta)
        subtitulo("Sistemas de confluencia")
        st.dataframe(df_conjunto.style.map(color_posicion, subset=["Posición"]), width="stretch", hide_index=True,
                     column_config=column_cfg)

# ----------------- TAB 3: BACKTESTING -----------------
with tab_backtest:
    titulo("Evaluación y backtesting", activo_seleccionado)

    if df_chart is not None and not df_chart.empty:
        cols_posicion = [col for col in df_chart.columns if col.startswith('Pos_')]

        familias = {
            "Medias Móviles": "Pos_MM_",
            "Bandas de Bollinger": "Pos_BB_",
            "Oscilador Estocástico": "Pos_STOCH_",
            "On-Balance Volume (OBV)": "Pos_OBV_",
            "MACD": "Pos_MACD_",
            "ADX": "Pos_ADX_",
            "RSI": "Pos_RSI_",
            "Parabolic SAR": "Pos_SAR_",
            "Estrategias Conjuntas": "Pos_CONJ_"
        }

        col1, col2 = st.columns(2)

        with col1:
            familia_seleccionada = st.selectbox("Familia de indicadores", list(familias.keys()))

        prefijo = familias[familia_seleccionada]
        estrategias_disponibles = [col for col in cols_posicion if col.startswith(prefijo)]

        with col2:
            estrategia_visual = st.selectbox(
                "Estrategia",
                estrategias_disponibles,
                format_func=lambda x: x.replace(prefijo, '').replace('_', ' ')
            )

        costo_bps = st.slider("Costo por operación (puntos base)", 0, 50, 0,
                              help="1 pb = 0.01 %. Se descuenta en cada entrada y salida. En 0, el backtest no considera comisiones ni slippage.")
        periodos_anuales = dias_anualizacion(activo_seleccionado)

        df_bt, cols_retornos = calcular_rendimientos(df_chart.copy(), 'Close', [estrategia_visual], costo_bps=costo_bps)
        nombre_estrategia = estrategia_visual.replace('Pos_', '')
        df_metrics = calcular_metricas(df_bt, cols_retornos, [nombre_estrategia], periodos_anuales=periodos_anuales)

        subtitulo("Métricas de desempeño vs Buy & Hold")
        st.dataframe(df_metrics, width="stretch", hide_index=True)
        st.caption(f"Divisa: {divisa} · Período: {df_bt.index[0]:%d/%m/%Y} a {df_bt.index[-1]:%d/%m/%Y} ({len(df_bt)} sesiones tras el calentamiento) · "
                   f"Anualización: {periodos_anuales} días · Sharpe con tasa libre de riesgo rf = 0 · Costo por operación: {costo_bps} pb.")

        subtitulo(f"Entradas, salidas y capital · {nombre_estrategia.replace('_', ' ')}")

        es_sistema_institucional = familia_seleccionada == "Estrategias Conjuntas" and "E3" in estrategia_visual
        requiere_subplot = familia_seleccionada in ["Oscilador Estocástico", "On-Balance Volume (OBV)", "MACD", "ADX", "RSI", "Estrategias Conjuntas"]
        titulo_capital = "Capital Long-Only (base 1.0)"

        if es_sistema_institucional:
            fig_bt = make_subplots(rows=4, cols=1, shared_xaxes=True, vertical_spacing=0.04, subplot_titles=("Entradas y salidas", "Filtro direccional (ADX)", "Gatillo estocástico", titulo_capital), row_heights=[0.4, 0.2, 0.2, 0.3])
            row_equity, altura_grafico = 4, 1000
        elif requiere_subplot:
            fig_bt = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.05, subplot_titles=("Entradas y salidas", f"Indicador · {familia_seleccionada}", titulo_capital), row_heights=[0.4, 0.3, 0.3])
            row_equity, altura_grafico = 3, 900
        else:
            fig_bt = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.06, subplot_titles=(f"Entradas y salidas · {familia_seleccionada}", titulo_capital), row_heights=[0.5, 0.5])
            row_equity, altura_grafico = 2, 750

        fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['Close'], mode='lines', name='Precio', line=dict(color=COLOR["neutro"], width=1.3)), row=1, col=1)

        cambios = df_bt[estrategia_visual].diff().fillna(0)  # el primer día no es un cambio de posición
        compras = df_bt[(cambios != 0) & (df_bt[estrategia_visual] == 1.0)]
        salidas_cash = df_bt[(cambios != 0) & (df_bt[estrategia_visual] == 0.0)]

        fig_bt.add_trace(go.Scatter(x=compras.index, y=compras['Close'], mode='markers', marker=dict(symbol='triangle-up', size=11, color=COLOR["alza"], line=dict(width=1.5, color=COLOR["superficie"])), name='Entrada'), row=1, col=1)
        fig_bt.add_trace(go.Scatter(x=salidas_cash.index, y=salidas_cash['Close'], mode='markers', marker=dict(symbol='x', size=9, color=COLOR["baja"]), name='Salida a efectivo'), row=1, col=1)

        # --- Indicadores Técnicos ---
        if familia_seleccionada == "Estrategias Conjuntas":
            if "E1" in estrategia_visual:
                fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt[f'EMA_{mm_lenta}'], line=dict(color=COLOR["serie"], width=1.5), name=f'EMA {mm_lenta}'), row=1, col=1)
                fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['MACD_Line'], line=dict(color=COLOR["serie"], width=1.5), name='MACD'), row=2, col=1)
                fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['Signal_Line'], line=dict(color=COLOR["neutro"], width=1.3), name='Señal'), row=2, col=1)
                colores_hist = [COLOR["alza"] if val >= 0 else COLOR["baja"] for val in df_bt['Histograma']]
                fig_bt.add_trace(go.Bar(x=df_bt.index, y=df_bt['Histograma'], marker_color=colores_hist, marker_line_width=0, opacity=0.6, name='Histograma'), row=2, col=1)
            elif "E2" in estrategia_visual:
                fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt[f'UB_{bb_periodos}'], line=dict(color=COLOR["tenue"], width=1, dash='dot'), name='Banda sup.'), row=1, col=1)
                fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt[f'LB_{bb_periodos}'], line=dict(color=COLOR["tenue"], width=1, dash='dot'), name='Banda inf.', fill='tonexty', fillcolor=RELLENO_BANDAS), row=1, col=1)
                fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt[f'RSI_{rsi_p}'], line=dict(color=COLOR["serie"], width=1.5), name=f'RSI {rsi_p}'), row=2, col=1)
                linea_umbral(fig_bt, 70, 2)
                linea_umbral(fig_bt, 30, 2)
            elif "E3" in estrategia_visual:
                fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt[f'EMA_{mm_lenta}'], line=dict(color=COLOR["serie"], width=1.5), name=f'EMA {mm_lenta}'), row=1, col=1)
                fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['ADX'], line=dict(color=COLOR["neutro"], width=2), name=f'ADX {adx_p}'), row=2, col=1)
                linea_umbral(fig_bt, 25, 2)
                fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['%K'], line=dict(color=COLOR["serie"], width=1.5), name='%K'), row=3, col=1)
                fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['%D'], line=dict(color=COLOR["neutro"], width=1.3, dash='dot'), name='%D'), row=3, col=1)
                linea_umbral(fig_bt, 80, 3)
                linea_umbral(fig_bt, 20, 3)

        elif familia_seleccionada == "Medias Móviles":
            tipo = "SMA" if "SMA" in estrategia_visual else "EMA"
            fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt[f'{tipo}_{mm_rapida}'], line=dict(color=COLOR["serie"], width=1.5), name=f'{tipo} {mm_rapida}'), row=1, col=1)
            fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt[f'{tipo}_{mm_lenta}'], line=dict(color=COLOR["tenue"], width=1.5), name=f'{tipo} {mm_lenta}'), row=1, col=1)

        elif familia_seleccionada == "Bandas de Bollinger":
            fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt[f'UB_{bb_periodos}'], line=dict(color=COLOR["tenue"], width=1, dash='dot'), name='Banda sup.'), row=1, col=1)
            fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt[f'MB_{bb_periodos}'], line=dict(color=COLOR["tenue"], width=1, dash='dash'), name='Media central'), row=1, col=1)
            fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt[f'LB_{bb_periodos}'], line=dict(color=COLOR["tenue"], width=1, dash='dot'), name='Banda inf.', fill='tonexty', fillcolor=RELLENO_BANDAS), row=1, col=1)

        elif familia_seleccionada == "Parabolic SAR":
            fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['SAR'], mode='markers', marker=dict(color=COLOR["tenue"], size=3), name='SAR'), row=1, col=1)
            if "Filtro_EMA" in estrategia_visual:
                fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt[f'EMA_{mm_lenta}'], line=dict(color=COLOR["serie"], width=1.5), name=f'EMA {mm_lenta}'), row=1, col=1)

        elif familia_seleccionada == "MACD":
            fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['MACD_Line'], line=dict(color=COLOR["serie"], width=1.5), name='MACD'), row=2, col=1)
            fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['Signal_Line'], line=dict(color=COLOR["neutro"], width=1.3), name='Señal'), row=2, col=1)
            colores_hist = [COLOR["alza"] if val >= 0 else COLOR["baja"] for val in df_bt['Histograma']]
            fig_bt.add_trace(go.Bar(x=df_bt.index, y=df_bt['Histograma'], marker_color=colores_hist, marker_line_width=0, opacity=0.6, name='Histograma'), row=2, col=1)

        elif familia_seleccionada == "RSI":
            fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt[f'RSI_{rsi_p}'], line=dict(color=COLOR["serie"], width=1.5), name=f'RSI {rsi_p}'), row=2, col=1)
            if "Gatillo" in estrategia_visual:
                fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['SMA9_del_RSI'], line=dict(color=COLOR["neutro"], width=1.3, dash='dot'), name='SMA 9 RSI'), row=2, col=1)
            linea_umbral(fig_bt, 70, 2)
            linea_umbral(fig_bt, 50, 2, punteada=True)
            linea_umbral(fig_bt, 30, 2)

        elif familia_seleccionada == "Oscilador Estocástico":
            fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['%K'], line=dict(color=COLOR["serie"], width=1.5), name='%K'), row=2, col=1)
            fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['%D'], line=dict(color=COLOR["neutro"], width=1.3, dash='dot'), name='%D'), row=2, col=1)
            linea_umbral(fig_bt, 80, 2)
            linea_umbral(fig_bt, 20, 2)

        elif familia_seleccionada == "ADX":
            fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['ADX'], line=dict(color=COLOR["neutro"], width=2), name=f'ADX {adx_p}'), row=2, col=1)
            fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['+DI'], line=dict(color=COLOR["alza"], width=1.2), name='+DI'), row=2, col=1)
            fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['-DI'], line=dict(color=COLOR["baja"], width=1.2), name='-DI'), row=2, col=1)
            linea_umbral(fig_bt, 25, 2)

        elif familia_seleccionada == "On-Balance Volume (OBV)":
            fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['OBV'], line=dict(color=COLOR["serie"], width=1.5), name='OBV'), row=2, col=1)
            if "Cruce_Medias" in estrategia_visual:
                fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['OBV_EMA10'], line=dict(color=COLOR["neutro"], width=1.3), name='OBV EMA 10'), row=2, col=1)
                fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['OBV_SMA30'], line=dict(color=COLOR["tenue"], width=1.3, dash='dot'), name='OBV SMA 30'), row=2, col=1)
            else:
                fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['OBV_SMA20'], line=dict(color=COLOR["neutro"], width=1.3, dash='dot'), name='OBV SMA 20'), row=2, col=1)

        ret_col = cols_retornos[1]
        fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt['Cum_Retorno_Mercado'], mode='lines', name='Buy & Hold', line=dict(color=COLOR["neutro"], width=2)), row=row_equity, col=1)
        fig_bt.add_trace(go.Scatter(x=df_bt.index, y=df_bt[f'Cum_{ret_col}'], mode='lines', name='Estrategia (Long-Only)', line=dict(color=COLOR["serie"], width=2)), row=row_equity, col=1)
        linea_umbral(fig_bt, 1.0, row_equity, punteada=True)

        estilo_figura(fig_bt, altura_grafico, indice=df_bt.index)
        st.plotly_chart(fig_bt, width="stretch", theme=None, config=CONFIG_GRAFICAS)

        # --- Comparativa Multiestrategia vs Buy & Hold ---
        st.markdown("---")
        subtitulo("Comparativa multiestrategia vs Buy & Hold")
        defaults_comparativa = [c for c in ["Pos_MM_E4_Cruce_EMA", "Pos_CONJ_E1_Momentum"] if c in cols_posicion]
        estrategias_comparar = st.multiselect(
            "Estrategias a comparar (de cualquier familia, hasta 8)",
            cols_posicion, default=defaults_comparativa, max_selections=len(PALETA_ESTRATEGIAS),
            format_func=lambda x: x.replace('Pos_', '').replace('_', ' ')
        )
        if estrategias_comparar:
            df_cmp, cols_ret_cmp = calcular_rendimientos(df_chart.copy(), 'Close', estrategias_comparar, costo_bps=costo_bps)
            nombres_cmp = [c.replace('Pos_', '') for c in estrategias_comparar]
            st.dataframe(calcular_metricas(df_cmp, cols_ret_cmp, nombres_cmp, periodos_anuales=periodos_anuales),
                         width="stretch", hide_index=True)

            # Cada estrategia conserva su color aunque se agreguen o quiten otras de la selección
            colores_asignados = st.session_state.setdefault("colores_comparativa", {})
            for clave in [k for k in colores_asignados if k not in estrategias_comparar]:
                del colores_asignados[clave]
            for clave in estrategias_comparar:
                if clave not in colores_asignados:
                    libres = [i for i in range(len(PALETA_ESTRATEGIAS)) if i not in colores_asignados.values()]
                    colores_asignados[clave] = libres[0]

            fig_cmp = go.Figure()
            fig_cmp.add_trace(go.Scatter(x=df_cmp.index, y=df_cmp['Cum_Retorno_Mercado'], mode='lines', name='Buy & Hold', line=dict(color=COLOR["neutro"], width=2.2)))
            for col_pos, col_ret, nombre in zip(estrategias_comparar, cols_ret_cmp[1:], nombres_cmp):
                fig_cmp.add_trace(go.Scatter(x=df_cmp.index, y=df_cmp[f'Cum_{col_ret}'], mode='lines', name=nombre.replace('_', ' '),
                                             line=dict(color=PALETA_ESTRATEGIAS[colores_asignados[col_pos]], width=1.8)))
            fig_cmp.add_hline(y=1.0, line_dash="dot", line_color=COLOR["tenue"], line_width=1)
            estilo_figura(fig_cmp, 460, f"Capital Long-Only (base 1.0) · {activo_seleccionado} · {divisa}", indice=df_cmp.index)
            st.plotly_chart(fig_cmp, width="stretch", theme=None, config=CONFIG_GRAFICAS)
