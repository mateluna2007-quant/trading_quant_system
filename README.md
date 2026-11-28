# Terminal Quant · Sistema de Indicadores Técnicos y Backtesting

Proyecto Final del **Módulo VI: Indicadores técnicos y estrategias de inversión**
Diplomado en Finanzas Bursátiles Cuantitativas con Python · Autor: **Mateo Rafael Luna Paredes**

> Uso exclusivamente académico. Las señales y resultados históricos no constituyen recomendación de inversión.

Terminal web en Streamlit que calcula 8 indicadores técnicos, genera señales con 27 estrategias Long-Only y evalúa su desempeño histórico contra Buy & Hold. Un escáner automático (GitHub Actions) audita la cesta de activos cada día hábil y guarda el diagnóstico en `data/`.

- **Aplicación en línea:** https://terminal-quant-luna.streamlit.app
- **Repositorio base:** este proyecto parte del sistema desarrollado en clase por el Dr. Jorge Alberto Nájera Salmerón ([jans101194/trading_quant_system](https://github.com/jans101194/trading_quant_system)). Las aportaciones propias se listan al final.

## Estructura

```
trading_quant_system/
├── app.py                        # Terminal web (Streamlit): 3 pestañas
├── .streamlit/config.toml        # Tema visual de la terminal (oscuro, tipografía Geist)
├── src/
│   ├── config.py                 # Cesta de activos, divisas y días de anualización
│   ├── pipeline.py               # Flujo compartido: descarga → indicadores → estrategias
│   ├── indicators.py             # Cálculo de los 8 indicadores técnicos
│   ├── strategies.py             # Reglas de entrada/salida (posiciones 0/1)
│   ├── backtester.py             # Rendimientos, curvas de capital y métricas
│   └── scanner.py                # Escáner diario de la cesta → data/
├── data/
│   ├── latest_market_scan.json   # Último diagnóstico de cada activo
│   └── signals_log.csv           # Bitácora histórica de todos los escaneos
├── tests/test_sistema.py         # Pruebas de fórmulas, señales y backtest
├── reporte/
│   ├── caso_practico.py          # Genera las tablas y figuras del caso práctico
│   ├── datos/                    # Copia fija de los datos OHLCV usados en el reporte
│   ├── resultados/, tablas/, figuras/
│   └── reporte.tex / reporte.pdf # Reporte técnico (LaTeX y PDF)
├── .github/workflows/
│   ├── scanner.yml               # CI/CD: escaneo programado (L-V 22:00 UTC)
│   └── tests.yml                 # CI: pruebas en cada push
├── requirements.txt
└── .gitignore
```

## Flujo de datos

El sistema tiene dos flujos independientes:

1. **Escáner programado.** GitHub Actions ejecuta `src/scanner.py` de lunes a viernes a las 22:00 UTC. Descarga 6 meses de datos OHLCV de cada activo con `yfinance`, calcula los indicadores, emite un diagnóstico por familia y un **Mandato Global Sugerido**, y guarda los resultados en `data/latest_market_scan.json` (último corte) y `data/signals_log.csv` (historial). El bot hace commit de esos archivos.
2. **Análisis interactivo.** `app.py` lee el JSON del escáner para los indicadores clave de la pestaña 1 y, en paralelo, descarga el histórico del activo y período elegidos. La descarga se guarda en caché (`@st.cache_data`, vigencia de 1 hora) para no repetirla con cada interacción.

**Periodo de calentamiento.** Los indicadores necesitan datos previos (la SMA de 50 días no existe en los primeros 49). Las filas con valores faltantes se eliminan (`dropna`) antes de generar señales, por lo que el backtest empieza después de ese periodo.

## Indicadores (`src/indicators.py`)

| Familia | Indicador | Parámetros por defecto |
|---|---|---|
| Tendencia | SMA y EMA | 20 y 50 periodos |
| Tendencia | MACD | 12, 26, señal 9 |
| Tendencia | ADX / DMI | 14 (suavizado de Wilder) |
| Tendencia | Parabolic SAR | paso 0.02, máximo 0.20 |
| Volatilidad | Bandas de Bollinger | 20 periodos, ±2σ |
| Momentum | RSI | 14 (suavizado de Wilder), SMA 9 del RSI |
| Momentum | Oscilador Estocástico | %K 14, %D 3 |
| Volumen | On-Balance Volume | SMA 20, EMA 10, SMA 30 del OBV |

## Estrategias (`src/strategies.py`)

27 estrategias **Long-Only**: Medias Móviles (4), Bollinger (2), Estocástico (3), OBV (4), MACD (3), ADX (2), RSI (4), SAR (2) y 3 sistemas de confluencia (EMA 50 + MACD; Bollinger + RSI; EMA + ADX + Estocástico).

- **Codificación de señales:** cada evento se marca como +1 (compra), −1 (venta) o 0 (neutral). `ffill()` convierte el evento en un **estado sostenido** hasta la siguiente señal. Como el sistema es Long-Only, el estado −1 se convierte en 0 (efectivo).
- **Sin sesgo de anticipación:** el backtester multiplica el rendimiento del día *t* por la posición del día *t−1* (`shift(1)`).

**Mandato Global Sugerido (escáner):** si las Bandas de Bollinger están en estrangulamiento (ancho de banda actual por debajo del percentil 20 de la ventana) el mandato es `ALERTA: VOLATILIDAD`. En caso contrario se usa el cruce EMA 20 / EMA 50: cruce alcista → `Entrar Largo`; cruce bajista → `Liquidar a Cash`; EMA 20 > EMA 50 → `Hold Largo`; EMA 20 < EMA 50 → `Mantener Cash`.

## Métricas de backtesting (`src/backtester.py`)

Retorno Total, Volatilidad Anualizada, Máximo Drawdown y Ratio de Sharpe, más el número de operaciones (entradas) y la exposición (porcentaje de sesiones con capital invertido).

- Sharpe con tasa libre de riesgo **rf = 0**.
- Anualización con **252 días** para acciones y ETFs y **365** para criptoactivos (`src/config.py`).
- Costo por operación **opcional** (en puntos base), aplicado en cada entrada y salida. **Por defecto es 0**: sin ajustarlo, el backtest no considera comisiones ni slippage.

## Activos

La cesta está en `src/config.py`. Para agregar un activo basta con añadir su ticker de Yahoo Finance a `ACTIVOS_PROPIOS`; el escáner y la terminal lo toman automáticamente. En la terminal también se puede escribir cualquier otro ticker en la barra lateral.

- **Base de clase (USD, salvo AMXB.MX):** AAPL, MSFT, NVDA, AMZN, META, TSLA, BTC-USD, AMXB.MX
- **Incorporados en este proyecto (MXN):** WALMEX.MX, GFNORTEO.MX, FEMSAUBD.MX, CEMEXCPO.MX y NAFTRAC.MX (ETF que replica al IPC)

## Uso local

```bash
git clone https://github.com/mateluna2007-quant/trading_quant_system.git
cd trading_quant_system
python -m venv venv
venv\Scripts\activate          # Windows  (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt

python src/scanner.py           # Genera data/latest_market_scan.json y data/signals_log.csv
streamlit run app.py            # Abre la terminal en http://localhost:8501
pytest                          # Ejecuta las pruebas (pip install pytest)
python -m reporte.caso_practico # Regenera tablas y figuras del reporte (pip install matplotlib)
```

Requiere Python 3.11 o superior.

## Aportaciones propias sobre el repositorio base

- Cesta de activos centralizada en `src/config.py` y ampliada con 4 emisoras de la BMV y el ETF NAFTRAC.
- Divisa correcta por activo (MXN para `.MX`) en el escáner y la terminal, en lugar de etiquetar todo como USD.
- Anualización de 365 días para criptoactivos.
- Costo opcional por operación en el backtester, número de operaciones y exposición por estrategia.
- Pestaña de backtesting con tabla de métricas contextualizada (divisa, período, supuestos) y comparativa de varias estrategias contra Buy & Hold.
- Campo para analizar cualquier ticker de Yahoo Finance.
- Rango de fechas fijo (inicio y fin) además de los períodos relativos, para que un backtest sea reproducible en cualquier día.
- Bitácora CSV con columnas fijas y fecha de escaneo, para anexar corridas sin desalinear columnas.
- Pruebas automatizadas (`tests/`) y workflow de pruebas en cada push.
- Interfaz rediseñada: tema oscuro sobrio, tipografía Geist, fechas en español y colores de gráficas validados para daltonismo (azul para la serie principal, aqua para alzas y naranja para bajas).
- Lectura del JSON del escáner en UTF-8, para que los acentos se muestren bien también en Windows.
