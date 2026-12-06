"""
Carga, validación y guardado de los datos del modelo dinámico.

Formato del archivo (Excel o CSV):

    Piso | Masa (t·s²/m) | Modo 1 | Modo 2 | Modo 3 | ...
    5    | 27.50         | 0.10834| 0.10609| 0.09176
    ...
    1    | 31.80         | 0.03112|-0.08102| 0.10415
    T (s)|               | 0.556  | 0.193  | 0.126

La última fila guarda los periodos de cada modo. En Excel, además, se puede
agregar una hoja "Parametros" con dos columnas (Parametro, Valor) para cargar
Z, U, S, Tp, TL, R0, Ia, Ip, CT, h_piso y deriva_lim.
"""
import os

import numpy as np
import pandas as pd

# Nombres que se aceptan en la hoja de parámetros (en minúsculas)
ALIAS_PARAMETROS = {
    "z": "Z", "u": "U", "s": "S",
    "tp": "Tp", "tl": "TL",
    "r0": "R0", "ia": "Ia", "ip": "Ip",
    "ct": "CT",
    "h_piso": "h_piso", "hei": "h_piso", "altura": "h_piso", "altura de entrepiso": "h_piso",
    "deriva_lim": "deriva_lim", "deriva límite": "deriva_lim", "deriva limite": "deriva_lim",
}


def datos_ejemplo():
    """Edificio de 5 pisos del Entregable 1."""
    phi = np.array([
        [0.10834,  0.10609,  0.09176],
        [0.09940,  0.03358, -0.05769],
        [0.08302, -0.05484, -0.09525],
        [0.05959, -0.10193,  0.03021],
        [0.03112, -0.08102,  0.10415],
    ])
    masas = np.array([27.50, 31.80, 31.80, 31.80, 31.80])
    periodos = np.array([0.556, 0.193, 0.126])
    param = {"Z": 0.45, "U": 1.00, "S": 1.00, "Tp": 0.40, "TL": 2.50,
             "R0": 8.0, "Ia": 1.0, "Ip": 1.0, "CT": 35.0,
             "h_piso": 3.00, "deriva_lim": 0.007}
    return {"phi": phi, "masas": masas, "periodos": periodos, "param": param}


def a_numero(valor):
    """Convierte a float aceptando coma decimal. Devuelve NaN si no se puede."""
    if valor is None:
        return np.nan
    if isinstance(valor, (int, float, np.integer, np.floating)):
        return float(valor)
    texto = str(valor).strip().replace(",", ".")
    if texto == "":
        return np.nan
    try:
        return float(texto)
    except ValueError:
        return np.nan


def leer_archivo(ruta):
    """Lee un archivo .xlsx, .xls, .csv o .txt y devuelve phi, masas, periodos y parámetros."""
    extension = os.path.splitext(ruta)[1].lower()

    if extension in (".xlsx", ".xlsm", ".xls"):
        hojas = pd.read_excel(ruta, sheet_name=None, header=0)
        nombres = {nombre.strip().lower(): nombre for nombre in hojas}
        hoja_modos = nombres.get("modos", list(hojas)[0])
        tabla = hojas[hoja_modos]
        param = {}
        for clave in ("parametros", "parámetros"):
            if clave in nombres:
                param = leer_parametros(hojas[nombres[clave]])
    elif extension in (".csv", ".txt"):
        tabla = pd.read_csv(ruta, sep=None, engine="python", dtype=str)
        param = {}
    else:
        raise ValueError(f"Formato no soportado: {extension}\nUsa un archivo .xlsx, .csv o .txt")

    phi, masas, periodos = leer_tabla_modos(tabla)
    validar(phi, masas, periodos)
    return {"phi": phi, "masas": masas, "periodos": periodos, "param": param}


def leer_tabla_modos(tabla):
    """Separa la tabla en formas de modo, masas y periodos."""
    tabla = tabla.dropna(how="all")
    tabla.columns = [str(c).strip() for c in tabla.columns]

    col_piso = tabla.columns[0]
    cols_masa = [c for c in tabla.columns if "masa" in c.lower()]
    cols_modo = [c for c in tabla.columns if c.lower().startswith("modo")]
    if not cols_masa:
        raise ValueError("No se encontró la columna de masas (debe llamarse 'Masa ...').")
    if not cols_modo:
        raise ValueError("No se encontraron columnas de modos ('Modo 1', 'Modo 2', ...).")

    texto_piso = tabla[col_piso].astype(str).str.strip().str.lower()
    es_periodo = texto_piso.str.startswith(("t", "periodo"))
    if not es_periodo.any():
        raise ValueError("Falta la fila de periodos (primera columna = 'T (s)').")

    fila_T = tabla[es_periodo].iloc[0]
    periodos = np.array([a_numero(fila_T[c]) for c in cols_modo])

    pisos = tabla[~es_periodo].copy()
    pisos["_n"] = [a_numero(v) for v in pisos[col_piso]]
    if pisos["_n"].isna().any():
        raise ValueError("La columna 'Piso' debe tener solo números (además de la fila T).")
    pisos = pisos.sort_values("_n", ascending=False)

    masas = np.array([a_numero(v) for v in pisos[cols_masa[0]]])
    phi = np.array([[a_numero(v) for v in pisos[c]] for c in cols_modo]).T
    return phi, masas, periodos


def leer_parametros(tabla):
    """Lee la hoja de parámetros y devuelve solo los que reconoce."""
    param = {}
    if tabla.shape[1] < 2:
        return param
    for _, fila in tabla.iterrows():
        nombre = str(fila.iloc[0]).strip().lower()
        valor = a_numero(fila.iloc[1])
        if nombre in ALIAS_PARAMETROS and not np.isnan(valor):
            param[ALIAS_PARAMETROS[nombre]] = valor
    return param


def validar(phi, masas, periodos):
    """Revisa que los datos tengan sentido. Lanza ValueError con el problema encontrado."""
    phi = np.asarray(phi, dtype=float)
    masas = np.asarray(masas, dtype=float)
    periodos = np.asarray(periodos, dtype=float)

    if phi.ndim != 2 or phi.size == 0:
        raise ValueError("No hay formas de modo para analizar.")
    n_pisos, n_modos = phi.shape
    if len(masas) != n_pisos:
        raise ValueError("La cantidad de masas no coincide con la cantidad de pisos.")
    if len(periodos) != n_modos:
        raise ValueError("La cantidad de periodos no coincide con la cantidad de modos.")
    if np.isnan(phi).any():
        raise ValueError("Hay celdas vacías o con texto en las formas de modo.")
    if np.isnan(masas).any() or np.any(masas <= 0):
        raise ValueError("Todas las masas deben ser números mayores que cero.")
    if np.isnan(periodos).any() or np.any(periodos <= 0):
        raise ValueError("Todos los periodos deben ser números mayores que cero.")
    for j in range(n_modos):
        if np.allclose(phi[:, j], 0):
            raise ValueError(f"El modo {j + 1} tiene todas sus amplitudes en cero.")
    if n_modos > n_pisos:
        raise ValueError("No puede haber más modos que pisos.")


def guardar_archivo(ruta, phi, masas, periodos, param=None):
    """Guarda los datos del modelo con el mismo formato que se usa para cargarlos."""
    n_pisos, n_modos = phi.shape
    tabla = pd.DataFrame({"Piso": [str(n_pisos - i) for i in range(n_pisos)],
                          "Masa (t·s²/m)": masas})
    for j in range(n_modos):
        tabla[f"Modo {j + 1}"] = phi[:, j]
    fila_T = {"Piso": "T (s)", "Masa (t·s²/m)": None}
    fila_T.update({f"Modo {j + 1}": periodos[j] for j in range(n_modos)})
    tabla = pd.concat([tabla, pd.DataFrame([fila_T])], ignore_index=True)

    if ruta.lower().endswith((".csv", ".txt")):
        tabla.to_csv(ruta, index=False, encoding="utf-8-sig")
        return

    descripcion = {
        "Z": "Factor de zona", "U": "Factor de uso", "S": "Factor de suelo",
        "Tp": "Periodo Tp del suelo (s)", "TL": "Periodo TL del suelo (s)",
        "R0": "Coeficiente básico de reducción", "Ia": "Irregularidad en altura",
        "Ip": "Irregularidad en planta", "CT": "Coeficiente para el periodo aproximado",
        "h_piso": "Altura de entrepiso (m)", "deriva_lim": "Deriva máxima permitida",
    }
    with pd.ExcelWriter(ruta, engine="openpyxl") as escritor:
        tabla.to_excel(escritor, sheet_name="Modos", index=False)
        if param:
            hoja = pd.DataFrame({"Parametro": list(descripcion),
                                 "Valor": [param.get(k) for k in descripcion],
                                 "Descripción": list(descripcion.values())})
            hoja.to_excel(escritor, sheet_name="Parametros", index=False)
        for hoja in escritor.book.worksheets:
            for columna in hoja.columns:
                letra = columna[0].column_letter
                hoja.column_dimensions[letra].width = 16 if letra != "C" else 18
            if hoja.title == "Parametros":
                hoja.column_dimensions["C"].width = 40
