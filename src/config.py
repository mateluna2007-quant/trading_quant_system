# ==========================================
# Configuración central del sistema
# ==========================================
# Un solo lugar para la cesta de activos: el escáner (src/scanner.py) y la
# terminal web (app.py) leen esta lista. Para agregar un activo basta con
# añadir su ticker de Yahoo Finance aquí.

# Activos base del repositorio de clase
ACTIVOS_BASE = ["AAPL", "MSFT", "NVDA", "AMZN", "META", "TSLA", "BTC-USD", "AMXB.MX"]

# Activos incorporados en este proyecto: emisoras de la BMV y el ETF del IPC
ACTIVOS_PROPIOS = ["WALMEX.MX", "GFNORTEO.MX", "FEMSAUBD.MX", "CEMEXCPO.MX", "NAFTRAC.MX"]

CESTA_ACTIVOS = ACTIVOS_BASE + ACTIVOS_PROPIOS

PERIODOS_HISTORICOS = ["6mo", "1y", "2y", "4y"]


def obtener_divisa(ticker):
    """Divisa de cotización según el sufijo del ticker en Yahoo Finance."""
    if ticker.endswith(".MX"):
        return "MXN"
    return "USD"


def es_criptoactivo(ticker):
    """Los criptoactivos cotizan 24/7 (ej. BTC-USD)."""
    return ticker.endswith("-USD")


def dias_anualizacion(ticker):
    """Sesiones por año para anualizar volatilidad y Sharpe.

    Acciones y ETFs: 252 días hábiles bursátiles.
    Criptoactivos: 365 días, porque cotizan todos los días del año.
    """
    return 365 if es_criptoactivo(ticker) else 252
