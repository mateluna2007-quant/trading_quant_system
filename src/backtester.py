import numpy as np
import pandas as pd

def calcular_rendimientos(df, col_precio='Close', columnas_posicion=None, costo_bps=0.0):
    """Rendimientos diarios y curvas de capital (base 1.0) de cada estrategia Long-Only.

    costo_bps: costo por operación en puntos base (1 pb = 0.01%). Se descuenta cada vez
    que la posición cambia (entrada o salida). Con el valor por defecto (0) el motor
    no cobra comisiones ni slippage, igual que el modelo de clase.
    """
    if columnas_posicion is None:
        columnas_posicion = []

    df['Retorno_Mercado'] = df[col_precio].pct_change()
    columnas_retornos = ['Retorno_Mercado']

    for col_pos in columnas_posicion:
        nombre_ret = col_pos.replace('Pos_', 'Ret_')
        # Aplicamos shift(1) obligatorio para evitar Look-Ahead Bias.
        # Multiplica por 0.0 cuando el sistema sale a cash.
        posicion_ejecutada = df[col_pos].shift(1)
        df[nombre_ret] = posicion_ejecutada * df['Retorno_Mercado']
        if costo_bps > 0:
            # Cada cambio de posición (0 -> 1 o 1 -> 0) paga el costo sobre el capital
            cambios = posicion_ejecutada.diff().abs().fillna(0)
            df[nombre_ret] = df[nombre_ret] - cambios * (costo_bps / 10000)
        columnas_retornos.append(nombre_ret)

    for col in columnas_retornos:
        df[f'Cum_{col}'] = (1 + df[col].fillna(0)).cumprod()

    return df, columnas_retornos

def contar_operaciones(df, col_posicion):
    """Número de entradas (cambios de 0 a 1) de una estrategia."""
    return int((df[col_posicion].diff() == 1).sum())

def calcular_metricas(df, columnas_retornos, nombres_estrategias, periodos_anuales=252):
    """Retorno Total, Volatilidad Anualizada, Max Drawdown y Sharpe (rf = 0).

    periodos_anuales: 252 para acciones/ETFs y 365 para criptoactivos (ver src/config.py).
    """
    resultados = []
    nombres_completos = ['Buy & Hold (Mercado)'] + nombres_estrategias

    for nombre, col in zip(nombres_completos, columnas_retornos):
        retorno_total = (df[f'Cum_{col}'].iloc[-1] - 1) * 100
        std_dev = df[col].std()
        volatilidad_anual = std_dev * np.sqrt(periodos_anuales) * 100
        sharpe = (df[col].mean() / std_dev) * np.sqrt(periodos_anuales) if std_dev > 0 else 0

        cum_ret = df[f'Cum_{col}']
        rolling_max = cum_ret.cummax()
        drawdown = (cum_ret - rolling_max) / rolling_max
        max_drawdown = drawdown.min() * 100

        col_pos = col.replace('Ret_', 'Pos_')
        if col != 'Retorno_Mercado' and col_pos in df.columns:
            operaciones = contar_operaciones(df, col_pos)
            # Porcentaje de sesiones con capital invertido (posición ejecutada = shift(1))
            exposicion = df[col_pos].shift(1).mean() * 100
        else:
            operaciones, exposicion = 0, 100.0

        resultados.append({
            'Estrategia': nombre if nombre.startswith('Buy & Hold') else nombre + " (Long-Only)",
            'Retorno Total (%)': round(retorno_total, 2),
            'Volatilidad Anual (%)': round(volatilidad_anual, 2),
            'Max Drawdown (%)': round(max_drawdown, 2),
            'Sharpe Ratio': round(sharpe, 2),
            'Operaciones': operaciones,
            'Exposición (%)': round(exposicion, 1)
        })

    return pd.DataFrame(resultados)
