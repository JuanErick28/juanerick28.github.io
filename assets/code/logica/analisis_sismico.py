"""
Funciones del análisis sísmico dinámico modal espectral (NTE E.030-2026,
aprobada con la RM N.° 183-2026-VIVIENDA).

Son las funciones del Entregable 1 reunidas en un módulo, más la función
analizar() que corre todo el procedimiento con los datos que llegan desde la
interfaz. Este archivo no usa PyQt5, así que también se puede importar desde un
notebook o desde otro script.
"""
import numpy as np
import pandas as pd

G = 9.81

# ---------------------------------------------------------------------------
# Valores de la norma que se usan para llenar los factores en la interfaz
# ---------------------------------------------------------------------------
ZONAS = {
    "Zona 4": 0.45,
    "Zona 3": 0.35,
    "Zona 2": 0.25,
    "Zona 1": 0.10,
}

CATEGORIAS = {
    "A - Edificación esencial": 1.5,
    "B - Edificación importante": 1.3,
    "C - Edificación común": 1.0,
}

# Perfiles de suelo de la E.030-2026 (art. 14, Tabla N° 2)
SUELOS = {
    "S0 - Roca": "S0",
    "S1 - Suelo muy rígido": "S1",
    "S2 - Suelo rígido": "S2",
    "S3 - Suelo intermedio": "S3",
    "S4 - Suelo blando": "S4",
}

# Factor de suelo S según zona y perfil (Tabla N° 4). Para S2 y S3 la norma da un
# intervalo que se interpola con Vs30; sin ese dato se usa el mayor valor del
# intervalo (nota de las Tablas N° 4 y 5). En la zona 4 el suelo S4 requiere un
# análisis de respuesta de sitio, por eso no tiene valor (None).
FACTOR_SUELO = {
    "Zona 4": {"S0": 0.80, "S1": 1.00, "S2": 1.10, "S3": 1.20, "S4": None},
    "Zona 3": {"S0": 0.80, "S1": 1.00, "S2": 1.15, "S3": 1.20, "S4": 1.30},
    "Zona 2": {"S0": 0.80, "S1": 1.00, "S2": 1.30, "S3": 1.40, "S4": 1.70},
    "Zona 1": {"S0": 0.80, "S1": 1.00, "S2": 1.30, "S3": 1.60, "S4": 2.40},
}

# Periodos TP y TL de cada perfil de suelo (Tabla N° 5; sin Vs30, S2: 0.6 y 2.0 s, S3: 0.9 y 1.6 s)
PERIODOS_SUELO = {
    "S0": (0.3, 3.0),
    "S1": (0.4, 2.5),
    "S2": (0.6, 2.0),
    "S3": (0.9, 1.6),
    "S4": (1.2, 1.6),
}

# Sistema estructural: (R0, CT, deriva límite)
SISTEMAS = {
    "Pórticos de concreto armado": (8.0, 35.0, 0.007),
    "Dual de concreto armado": (7.0, 60.0, 0.007),
    "Muros de concreto armado": (6.0, 60.0, 0.007),
    "Pórticos de acero (SMF)": (8.0, 35.0, 0.010),
    "Albañilería confinada": (3.0, 60.0, 0.005),
}


# ---------------------------------------------------------------------------
# Funciones del análisis (Entregable 1)
# ---------------------------------------------------------------------------
def periodo_aproximado(hn, ct):
    """Periodo fundamental aproximado del edificio."""
    return hn / ct


def factor_amplificacion(T, tp, tl):
    """
    Factor de amplificación sísmica C (E.030-2026, art. 18, Tabla N° 6):
        T < 0.2·Tp          C = 1 + 7.5·T/Tp   (tramo nuevo de la versión 2026)
        0.2·Tp ≤ T ≤ Tp     C = 2.5
        Tp < T < TL         C = 2.5·Tp/T
        T ≥ TL              C = 2.5·Tp·TL/T²
    """
    T = np.asarray(T, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        C = np.where(T < 0.2 * tp, 1 + 7.5 * T / tp,
            np.where(T <= tp, 2.5,
            np.where(T < tl, 2.5 * tp / T, 2.5 * tp * tl / T ** 2)))
    return C


def factor_amplificacion_estatico(T, tp, tl):
    """C del análisis estático: 2.5 en todo el rango 0 ≤ T ≤ Tp (arts. 18.3 y 34.1)."""
    return 2.5 if T <= tp else float(factor_amplificacion(T, tp, tl))


def tramo_espectral(T, tp, tl):
    """Indica en qué tramo de la Tabla N° 6 cae cada periodo."""
    tramos = []
    for t in np.atleast_1d(T):
        if t < 0.2 * tp:
            tramos.append("T < 0.2·Tp")
        elif t <= tp:
            tramos.append("0.2·Tp ≤ T ≤ Tp")
        elif t < tl:
            tramos.append("Tp < T < TL")
        else:
            tramos.append("T ≥ TL")
    return tramos


def pseudo_aceleracion(C, z, u, s, r, g):
    """Espectro inelástico de pseudo-aceleraciones."""
    return z * u * np.asarray(C, dtype=float) * s / r * g


def frecuencia(T):
    """Frecuencia circular de cada modo."""
    return 2 * np.pi / np.asarray(T, dtype=float)


def desplazamiento_espectral(Sa, w):
    """Desplazamiento espectral Sd = Sa / w²."""
    return np.asarray(Sa, dtype=float) / np.asarray(w, dtype=float) ** 2


def participacion_masa(phi, masas):
    """Devuelve el factor de participación, la masa efectiva y el % de masa de cada modo."""
    M = np.diag(masas)
    m = masas.reshape(-1, 1)
    n_modos = phi.shape[1]
    gamma = np.zeros(n_modos)
    masa_efectiva = np.zeros(n_modos)
    norma = np.zeros(n_modos)

    for j in range(n_modos):
        X = phi[:, j].reshape(-1, 1)
        numerador = (X.T @ m)[0, 0]
        denominador = (X.T @ M @ X)[0, 0]
        gamma[j] = numerador / denominador
        masa_efectiva[j] = numerador ** 2 / denominador
        norma[j] = denominador

    porcentaje = 100 * masa_efectiva / masas.sum()
    return gamma, masa_efectiva, porcentaje, norma


def respuesta_por_piso(espectral, gamma, phi):
    """Respuesta modal por piso: Sa·Γ·X (aceleraciones) o Sd·Γ·X (desplazamientos)."""
    return espectral * gamma * phi


def fuerzas_sismicas(masas, aceleraciones):
    """Fuerza sísmica de cada piso, F = M·Û."""
    return masas.reshape(-1, 1) * aceleraciones


def cortantes_por_piso(F):
    """Cortante de cada piso sumando su fuerza y las de los pisos superiores."""
    return np.cumsum(F, axis=0)


def combinar_modos(V):
    """Combina las respuestas de todos los modos (suma abs., RCSC y 0,25 + 0,75)."""
    V_sum_abs = np.sum(np.abs(V), axis=1)
    V_rcsc = np.sqrt(np.sum(V ** 2, axis=1))
    V_rnc_h = 0.25 * V_sum_abs + 0.75 * V_rcsc
    return V_sum_abs, V_rcsc, V_rnc_h


def cortante_real(V_rnc_h, r, factor=0.75):
    """Cortante real por piso, Vreal = 0,75·R·Vrnc_h (0,85·R si la estructura es irregular)."""
    return factor * r * V_rnc_h


def fuerzas_de_piso(V):
    """Fuerza de cada nivel obtenida como la diferencia de cortantes."""
    return np.diff(np.concatenate(([0.0], V)))


def derivas(u_real, h_piso):
    """Desplazamiento relativo y deriva de cada entrepiso (filas del techo a la base)."""
    u_con_base = np.concatenate([u_real, [0.0]])
    delta = u_con_base[:-1] - u_con_base[1:]
    return delta, delta / h_piso


# ---------------------------------------------------------------------------
# Análisis completo
# ---------------------------------------------------------------------------
def analizar(phi, masas, periodos, p):
    """
    Ejecuta todo el análisis y devuelve un diccionario con los resultados.

    phi       matriz (pisos x modos) con las formas de modo, del último piso al primero
    masas     masa de cada piso en t·s²/m, en el mismo orden que phi
    periodos  periodo de cada modo (s)
    p         diccionario con Z, U, S, Tp, TL, R0, Ia, Ip, CT, h_piso y deriva_lim
    """
    phi = np.asarray(phi, dtype=float)
    masas = np.asarray(masas, dtype=float)
    periodos = np.asarray(periodos, dtype=float)
    n_pisos, n_modos = phi.shape

    Z, U, S = p["Z"], p["U"], p["S"]
    TP, TL = p["Tp"], p["TL"]
    g = p.get("g", G)
    h = p["h_piso"]
    hn = n_pisos * h

    R = p["R0"] * p["Ia"] * p["Ip"]
    regular = p["Ia"] >= 1.0 and p["Ip"] >= 1.0
    factor_r = 0.75 if regular else 0.85

    masa_total = masas.sum()
    P_total = masa_total * g

    # Parámetros espectrales de cada modo
    T_aprox = periodo_aproximado(hn, p["CT"])
    C_modal = factor_amplificacion(periodos, TP, TL)
    Sa = pseudo_aceleracion(C_modal, Z, U, S, R, g)
    W = frecuencia(periodos)
    Sd = desplazamiento_espectral(Sa, W)

    # Participación de masa
    gamma, masa_ef, pct_masa, norma = participacion_masa(phi, masas)

    # Fuerzas y cortantes de cada modo
    U_acel = respuesta_por_piso(Sa, gamma, phi)
    F_modal = fuerzas_sismicas(masas, U_acel)
    V_modal = cortantes_por_piso(F_modal)

    # Combinación modal y cortante real
    V_sum_abs, V_rcsc, V_rnc_h = combinar_modos(V_modal)
    V_real = cortante_real(V_rnc_h, R, factor_r)
    F_real = fuerzas_de_piso(V_real)

    # Desplazamientos y derivas
    u_modal = respuesta_por_piso(Sd, gamma, phi)
    u_comb = combinar_modos(u_modal)[2]
    u_real = factor_r * R * u_comb
    delta, deriva = derivas(u_real, h)

    # Cortante mínima en la base (comparación con el análisis estático)
    C_est = factor_amplificacion_estatico(T_aprox, TP, TL)
    V_est = Z * U * C_est * S / R * P_total
    V_din = V_rnc_h[-1]
    pct_min = 0.80 if regular else 0.90
    relacion = pct_min * V_est / V_din
    factor_escala = max(1.0, relacion)

    etiquetas = [f"Piso {n_pisos - i}" for i in range(n_pisos)]
    modos = [f"Modo {j + 1}" for j in range(n_modos)]

    res = {
        "phi": phi, "masas": masas, "periodos": periodos, "param": dict(p),
        "n_pisos": n_pisos, "n_modos": n_modos, "h_piso": h, "hn": hn, "g": g,
        "R": R, "regular": regular, "factor_r": factor_r,
        "masa_total": masa_total, "P_total": P_total,
        "etiquetas": etiquetas, "modos": modos,
        "T_aprox": T_aprox, "C_modal": C_modal, "Sa": Sa, "W": W, "Sd": Sd,
        "tramo": tramo_espectral(periodos, TP, TL),
        "gamma": gamma, "masa_ef": masa_ef, "pct_masa": pct_masa, "norma": norma,
        "U_acel": U_acel, "F_modal": F_modal, "V_modal": V_modal,
        "V_sum_abs": V_sum_abs, "V_rcsc": V_rcsc, "V_rnc_h": V_rnc_h,
        "V_real": V_real, "F_real": F_real,
        "u_modal": u_modal, "u_comb": u_comb, "u_real": u_real,
        "delta": delta, "deriva": deriva, "deriva_lim": p["deriva_lim"],
        "C_est": C_est, "V_est": V_est, "V_din": V_din,
        "pct_min": pct_min, "relacion_escala": relacion, "factor_escala": factor_escala,
    }
    res["tablas"] = armar_tablas(res)
    return res


def armar_tablas(res):
    """Ordena los resultados en DataFrames para mostrarlos y exportarlos."""
    etiq, modos = res["etiquetas"], res["modos"]
    p = res["param"]

    espectro = pd.DataFrame({
        "T (s)": res["periodos"],
        "Tramo": res["tramo"],
        "C": res["C_modal"],
        "ZUCS/R": p["Z"] * p["U"] * res["C_modal"] * p["S"] / res["R"],
        "Sa (m/s²)": res["Sa"],
        "w (rad/s)": res["W"],
        "Sd (cm)": res["Sd"] * 100,
    }, index=modos)

    participacion = pd.DataFrame({
        "T (s)": res["periodos"],
        "XᵀMX": res["norma"],
        "Γ": res["gamma"],
        "Masa efectiva (t·s²/m)": res["masa_ef"],
        "% masa": res["pct_masa"],
        "% acumulado": np.cumsum(res["pct_masa"]),
    }, index=modos)

    aceleraciones = pd.DataFrame(res["U_acel"], index=etiq, columns=modos)
    fuerzas = pd.DataFrame(res["F_modal"], index=etiq, columns=modos)
    cortantes = pd.DataFrame(res["V_modal"], index=etiq, columns=modos)

    combinacion = pd.DataFrame({f"V {m.lower()}": res["V_modal"][:, j]
                                for j, m in enumerate(modos)}, index=etiq)
    combinacion["Vsum_abs"] = res["V_sum_abs"]
    combinacion["Vrcsc"] = res["V_rcsc"]
    combinacion["Vrnc_h"] = res["V_rnc_h"]
    combinacion["F real"] = res["F_real"]
    combinacion["Vreal"] = res["V_real"]

    desplazamientos = pd.DataFrame({f"u {m.lower()} (cm)": res["u_modal"][:, j] * 100
                                    for j, m in enumerate(modos)}, index=etiq)
    desplazamientos["u combinado (cm)"] = res["u_comb"] * 100
    desplazamientos["δ real (cm)"] = res["u_real"] * 100
    desplazamientos["Δi (cm)"] = res["delta"] * 100
    desplazamientos["Δi/hei"] = res["deriva"]
    desplazamientos["Estado"] = np.where(res["deriva"] <= res["deriva_lim"],
                                         "CUMPLE", "NO CUMPLE")

    piso_deriva = etiq[int(np.argmax(res["deriva"]))]
    principales = pd.DataFrame({
        "Valor": [res["P_total"], res["periodos"][0], res["T_aprox"], res["V_est"],
                  res["V_din"], res["V_real"][-1], 100 * res["V_real"][-1] / res["P_total"],
                  res["pct_masa"].sum(), res["u_real"][0] * 100, res["deriva"].max(),
                  res["factor_escala"]],
        "Unidad": ["tonf", "s", "s", "tonf", "tonf", "tonf", "%", "%", "cm", "—", "—"]},
        index=["Peso total del edificio", "Periodo fundamental (modo 1)",
               "Periodo aproximado T = hn/CT", "Cortante estática en la base",
               "Cortante dinámica en la base (Vrnc_h)", "Cortante real en la base (Vreal)",
               "Vreal / peso total", "Masa participativa acumulada",
               "Desplazamiento de la azotea", f"Deriva máxima ({piso_deriva})",
               "Factor de escala de fuerzas"])

    return {
        "Resultados principales": principales,
        "Parámetros espectrales": espectro,
        "Participación de masa": participacion,
        "Aceleraciones por piso (m/s²)": aceleraciones,
        "Fuerzas sísmicas por modo (tonf)": fuerzas,
        "Cortantes por modo (tonf)": cortantes,
        "Combinación modal y cortante real (tonf)": combinacion,
        "Desplazamientos y derivas": desplazamientos,
        "Verificaciones": verificaciones(res),
    }


def formatear_principales(df):
    """Resultados principales como texto, con los decimales que le corresponden a cada uno."""
    valores = []
    for nombre, valor in df["Valor"].items():
        if nombre.startswith("Periodo") or nombre.startswith("Factor"):
            valores.append(f"{valor:.3f}")
        elif nombre.startswith("Deriva"):
            valores.append(f"{valor:.5f}")
        else:
            valores.append(f"{valor:,.2f}")
    tabla = df.copy()
    tabla["Valor"] = valores
    return tabla


def verificaciones(res):
    """Cuadro de verificaciones de la norma."""
    pct = res["pct_masa"].sum()
    c_r = (res["C_modal"] / res["R"]).min()
    norma = res["norma"]
    deriva_max = res["deriva"].max()
    lim = res["deriva_lim"]
    v_min = res["pct_min"] * res["V_est"]

    filas = [
        ("Masa participativa", f"{pct:.2f} %", "≥ 90 %",
         "CUMPLE" if pct >= 90 else "NO CUMPLE"),
        ("Relación C/R mínima", f"{c_r:.4f}", "≥ 0.11",
         "CUMPLE" if c_r >= 0.11 else "NO CUMPLE"),
        ("Normalización XᵀMX", f"{norma.min():.4f} – {norma.max():.4f}", "≈ 1.00",
         "CUMPLE" if np.all(np.abs(norma - 1) < 0.03) else "REVISAR"),
        ("Deriva máxima", f"{deriva_max:.5f}", f"≤ {lim:g}",
         "CUMPLE" if deriva_max <= lim else "NO CUMPLE"),
        (f"Cortante mínima ({100 * res['pct_min']:.0f} % V est.)",
         f"{res['V_din']:.2f} tonf", f"≥ {v_min:.2f} tonf",
         "CUMPLE" if res["V_din"] >= v_min else "SE ESCALA"),
    ]
    return pd.DataFrame([f[1:] for f in filas],
                        columns=["Valor obtenido", "Requisito", "Estado"],
                        index=[f[0] for f in filas])
