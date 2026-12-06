"""
Lectura y procesamiento de registros sísmicos (acelerogramas).

El programa trae el registro del sismo de Pisco del 15 de agosto de 2007 (Mw 7.9)
obtenido en la estación ICA002 (Universidad Nacional San Luis Gonzaga de Ica) de la
Red Acelerográfica del CISMID-UNI (REDACIS). Se descargó de:

    https://www.cismid.uni.edu.pe/ceois/redacis/red/sismo.php?event=2OfGDaX9Cl

y se guarda sin modificaciones en datos/registros/. Con el botón "Cargar registro"
se puede usar cualquier otro archivo de la misma base de datos, porque todos tienen
el mismo formato: una cabecera con los datos de la estación y del sismo, y cuatro
columnas T, EW, NS, UD con las aceleraciones en cm/s².

Para cada registro se calcula:
    - PGA, PGV y PGD (integrando con un filtro pasa altos de 0.1 Hz), intensidad de
      Arias y duración significativa (5 % - 95 %)
    - espectro de amplitudes de Fourier (FFT)
    - espectro de respuesta elástico con 5 % de amortiguamiento (método exacto
      para una excitación lineal por tramos, Chopra, Dinámica de Estructuras, cap. 5)
    - espectro de diseño de la NTE E.030-2026 (arts. 18 y 41) y el factor de escala
      del art. 47.5

Este archivo no usa PyQt5 ni OpenSeesPy.
"""
import os
from datetime import datetime

import numpy as np
import pandas as pd

from . import analisis_sismico as sis

G = sis.G
CM = 100.0                      # cm/s² → m/s² dividiendo entre 100
HORIZONTALES = ("NS", "EW")
FC_PASA_ALTOS = 0.1             # Hz, filtro para integrar velocidad y desplazamiento del suelo

# Periodos del espectro de respuesta: cada 0.01 s hasta 1 s y cada 0.02 s hasta 4 s
PERIODOS_ESPECTRO = np.unique(np.round(np.concatenate(
    (np.arange(0.02, 1.0, 0.01), np.arange(1.0, 4.0001, 0.02))), 4))

# Sismos conocidos: la cabecera del CISMID no trae el nombre del evento
EVENTOS = {
    "2007-08-15": {"nombre": "Pisco 2007", "magnitud": "Mw 7.9 (IGP)",
                   "pagina": "https://www.cismid.uni.edu.pe/ceois/redacis/red/sismo.php?event=2OfGDaX9Cl"},
}
PAGINA_REDACIS = "https://www.cismid.uni.edu.pe/ceois/redacis/red/"


# ---------------------------------------------------------------------------
# Lectura del archivo del CISMID
# ---------------------------------------------------------------------------
def a_float(texto):
    try:
        return float(str(texto).split()[0])
    except (ValueError, IndexError):
        return np.nan


def leer_registro(ruta):
    """
    Lee un archivo de aceleraciones de la red del CISMID y devuelve un diccionario
    con los datos de la estación, del sismo y las tres componentes en cm/s².
    """
    with open(ruta, encoding="latin-1") as archivo:
        lineas = archivo.read().splitlines()

    # La cabecera tiene líneas "CLAVE : valor" agrupadas en secciones 1., 2., 3. y 4.
    cabecera = {}
    seccion = "0"
    inicio_datos = None
    for i, linea in enumerate(lineas):
        texto = linea.strip().replace("﻿", "").replace("ï»¿", "")
        palabras = texto.upper().split()
        if palabras[:4] == ["T", "EW", "NS", "UD"]:
            inicio_datos = i + 1
            break
        if texto[:2] in ("1.", "2.", "3.", "4.", "5."):
            seccion = texto[0]
            continue
        if ":" in texto and seccion != "0":
            clave, valor = texto.split(":", 1)
            cabecera[(seccion, clave.strip().upper())] = valor.strip()
        elif seccion == "4" and texto:
            cabecera[("4", "COMENTARIOS")] = (cabecera.get(("4", "COMENTARIOS"), "") + " " + texto).strip()

    if inicio_datos is None:
        raise ValueError("El archivo no tiene el formato de la Red Acelerográfica del CISMID\n"
                         "(no se encontró la fila de títulos «T  EW  NS  UD»).")

    filas = []
    for linea in lineas[inicio_datos:]:
        partes = linea.split()
        if len(partes) >= 4:
            try:
                filas.append([float(x) for x in partes[:4]])
            except ValueError:
                break
    datos = np.array(filas)
    if len(datos) < 100:
        raise ValueError("El archivo tiene muy pocos datos de aceleración.")
    t = datos[:, 0]
    pasos = np.diff(t)
    dt = float(np.round(np.median(pasos), 6))
    if np.abs(pasos - dt).max() > 1e-4:
        raise ValueError("El intervalo de tiempo del registro no es constante.")

    def dato(seccion, clave, defecto="—"):
        return cabecera.get((seccion, clave), defecto)

    fecha_texto = dato("2", "DATE")
    try:
        fecha = datetime.strptime(fecha_texto, "%B %d, %Y")
    except ValueError:
        fecha = None
    clave_fecha = fecha.strftime("%Y-%m-%d") if fecha else ""
    evento = EVENTOS.get(clave_fecha, {})
    if evento:
        nombre = evento["nombre"]
    elif fecha:
        nombre = "Sismo del " + fecha.strftime("%d/%m/%Y")
    else:
        nombre = "Registro sísmico"

    return {
        "archivo": os.path.basename(ruta),
        "ruta": ruta,
        "evento": nombre,
        "fecha": fecha.strftime("%d/%m/%Y") if fecha else fecha_texto,
        "hora": dato("2", "ORIGIN TIME (LOCAL)"),
        "lat_epicentro": a_float(dato("2", "LATITUDE")),
        "lon_epicentro": a_float(dato("2", "LONGITUDE")),
        "profundidad": a_float(dato("2", "DEPTH (KM)")),
        "magnitud_archivo": dato("2", "MAGNITUDE"),
        "magnitud": evento.get("magnitud", dato("2", "MAGNITUDE")),
        "fuente_sismo": dato("2", "INFORMATION SOURCE"),
        "estacion": dato("1", "STATION NAME"),
        "codigo": dato("1", "STATION CODE"),
        "ubicacion": dato("1", "STATION LOCATION"),
        "lat_estacion": a_float(dato("1", "LATITUDE")),
        "lon_estacion": a_float(dato("1", "LONGITUDE")),
        "altitud": a_float(dato("1", "ALTITUDE (M)")),
        "instrumento": dato("1", "ACCELEROMETER MODEL"),
        "comentarios": dato("4", "COMENTARIOS", ""),
        "pagina": evento.get("pagina", PAGINA_REDACIS),
        "t": t - t[0],
        "dt": dt,
        "acel": {"EW": datos[:, 1], "NS": datos[:, 2], "UD": datos[:, 3]},
    }


def distancia_epicentral(reg):
    """Distancia en km entre el epicentro y la estación (fórmula del haversine)."""
    lat1, lon1 = np.radians([reg["lat_epicentro"], reg["lon_epicentro"]])
    lat2, lon2 = np.radians([reg["lat_estacion"], reg["lon_estacion"]])
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return float(2 * 6371.0 * np.arcsin(np.sqrt(a)))


# ---------------------------------------------------------------------------
# Parámetros del movimiento del suelo
# ---------------------------------------------------------------------------
def pico(t, a):
    """Valor máximo absoluto (con su signo) y el instante en que ocurre."""
    i = int(np.argmax(np.abs(a)))
    return float(a[i]), float(t[i])


def pasa_altos(x, dt, fc=FC_PASA_ALTOS):
    """Filtro pasa altos Butterworth de orden 4 aplicado con la FFT (no desfasa la señal)."""
    n = len(x)
    n_fft = 2 ** int(np.ceil(np.log2(2 * n)))       # con ceros al final para no "envolver" la señal
    X = np.fft.rfft(x - x.mean(), n_fft)
    f = np.fft.rfftfreq(n_fft, dt)
    H = 1.0 / np.sqrt(1.0 + (fc / np.maximum(f, 1e-12)) ** 8)
    H[0] = 0.0
    return np.fft.irfft(X * H, n_fft)[:n]


def integrar(x, dt):
    """Integral acumulada con la regla del trapecio."""
    return np.concatenate(([0.0], np.cumsum((x[1:] + x[:-1]) / 2 * dt)))


def velocidad_desplazamiento(a, dt):
    """
    Velocidad (cm/s) y desplazamiento (cm) del suelo a partir de la aceleración.
    Al integrar un registro real se acumulan errores de muy baja frecuencia (la línea
    base se "va"), por eso antes y después de cada integración se aplica un filtro
    pasa altos de 0.1 Hz.
    """
    v = pasa_altos(integrar(pasa_altos(a, dt), dt), dt)
    d = pasa_altos(integrar(v, dt), dt)
    return v, d


def intensidad_arias(a_cm, dt):
    """Intensidad de Arias Ia = π/(2g)·∫a² dt en m/s y la curva acumulada (0 a 1)."""
    a = a_cm / CM
    acumulada = np.cumsum(a ** 2) * dt * np.pi / (2 * G)
    return float(acumulada[-1]), acumulada / acumulada[-1]


def duracion_significativa(t, husid, inicio=0.05, fin=0.95):
    """Tiempo entre el 5 % y el 95 % de la intensidad de Arias."""
    t5 = float(t[np.searchsorted(husid, inicio)])
    t95 = float(t[np.searchsorted(husid, fin)])
    return t5, t95, t95 - t5


def espectro_fourier(a_cm, dt, ancho_suavizado=0.20):
    """
    Espectro de amplitudes de Fourier |A(f)| = |FFT(a)|·Δt en cm/s y una versión
    suavizada con un promedio móvil de 0.20 Hz de ancho.
    """
    n = len(a_cm)
    n_fft = 2 ** int(np.ceil(np.log2(n)))           # se completa con ceros hasta una potencia de 2
    amplitud = np.abs(np.fft.rfft(a_cm - a_cm.mean(), n_fft)) * dt
    f = np.fft.rfftfreq(n_fft, dt)
    puntos = int(round(ancho_suavizado / (f[1] - f[0])))
    puntos += 1 - puntos % 2                        # número impar: la ventana queda centrada
    ventana = np.ones(puntos) / puntos
    suavizado = np.convolve(amplitud, ventana, mode="same")
    zona = (f >= 0.1) & (f <= 20.0)
    f_pred = float(f[zona][np.argmax(suavizado[zona])])
    return f, amplitud, suavizado, f_pred


def espectro_respuesta(ag, dt, periodos=PERIODOS_ESPECTRO, xi=0.05):
    """
    Espectro de respuesta elástico de un oscilador de 1 GDL con amortiguamiento xi.

    Usa el método exacto para una excitación que varía linealmente entre dos
    instantes (interpolación de la excitación, Chopra, sección 5.2): para cada paso
        u[i+1] = A·u[i] + B·v[i] + C·p[i] + D·p[i+1]
        v[i+1] = A'·u[i] + B'·v[i] + C'·p[i] + D'·p[i+1]
    con p = -ag (por unidad de masa). Todos los periodos se resuelven a la vez con
    vectores de numpy. Devuelve Sd (mismas unidades de ag · s²) y Sa = ω²·Sd.
    """
    T = np.asarray(periodos, dtype=float)
    w = 2 * np.pi / T
    wd = w * np.sqrt(1 - xi ** 2)
    e = np.exp(-xi * w * dt)
    s, c = np.sin(wd * dt), np.cos(wd * dt)
    r = xi / np.sqrt(1 - xi ** 2)

    A = e * (r * s + c)
    B = e * s / wd
    C = (2 * xi / (w * dt) + e * (((1 - 2 * xi ** 2) / (wd * dt) - r) * s
                                  - (1 + 2 * xi / (w * dt)) * c)) / w ** 2
    D = (1 - 2 * xi / (w * dt) + e * ((2 * xi ** 2 - 1) / (wd * dt) * s
                                      + 2 * xi / (w * dt) * c)) / w ** 2
    A1 = -e * w / np.sqrt(1 - xi ** 2) * s
    B1 = e * (c - r * s)
    C1 = (-1 / dt + e * ((w / np.sqrt(1 - xi ** 2) + r / dt) * s + c / dt)) / w ** 2
    D1 = (1 - e * (r * s + c)) / (w ** 2 * dt)

    p = -np.asarray(ag, dtype=float)
    u = np.zeros_like(T)
    v = np.zeros_like(T)
    sd = np.zeros_like(T)
    for i in range(len(p) - 1):
        u, v = A * u + B * v + C * p[i] + D * p[i + 1], A1 * u + B1 * v + C1 * p[i] + D1 * p[i + 1]
        np.maximum(sd, np.abs(u), out=sd)
    return sd, w ** 2 * sd


def procesar(reg, avance=None):
    """Parámetros, espectro de Fourier y espectro de respuesta de las tres componentes."""
    t, dt = reg["t"], reg["dt"]
    proc = {"periodos": PERIODOS_ESPECTRO}
    for k, comp in enumerate(("NS", "EW", "UD")):
        a = reg["acel"][comp]
        pga, t_pga = pico(t, a)
        v, u = velocidad_desplazamiento(a, dt)
        pgv, t_pgv = pico(t, v)
        pgd, _ = pico(t, u)
        ia, husid = intensidad_arias(a, dt)
        t5, t95, d595 = duracion_significativa(t, husid)
        f, amp, amp_suave, f_pred = espectro_fourier(a, dt)
        datos = {"pga": pga, "t_pga": t_pga, "pgv": pgv, "t_pgv": t_pgv, "pgd": pgd, "desp": u, "arias": ia,
                 "husid": husid, "t5": t5, "t95": t95, "d595": d595,
                 "f": f, "fourier": amp, "fourier_suave": amp_suave, "f_pred": f_pred}
        if comp in HORIZONTALES:
            _, sa = espectro_respuesta(a / CM, dt)
            datos["Sa"] = sa                                  # m/s²
            datos["T_pred"] = float(PERIODOS_ESPECTRO[np.argmax(sa)])
        proc[comp] = datos
        if avance is not None:
            avance((k + 1) / 3)
    proc["Sa_srss"] = np.sqrt(proc["NS"]["Sa"] ** 2 + proc["EW"]["Sa"] ** 2)   # art. 47.4
    return proc


# ---------------------------------------------------------------------------
# Espectro de la NTE E.030-2026 y escalamiento del registro (art. 47.5)
# ---------------------------------------------------------------------------
def espectro_e030(T, p, R=1.0, g=G):
    """Sa = Z·U·C·S/R·g (art. 41) con C de la Tabla N° 6. Con R = 1 es el espectro elástico."""
    C = sis.factor_amplificacion(T, p["Tp"], p["TL"])
    return p["Z"] * p["U"] * C * p["S"] / R * g


def factor_escala_e030(proc, p, T1):
    """
    Factor de escala del art. 47.5: el espectro SRSS de las dos componentes horizontales,
    multiplicado por el factor, no debe quedar por debajo del espectro de diseño con R = 1
    en el rango de periodos 0.2·T a 1.5·T (T = periodo fundamental).
    Con un solo par de registros el "promedio" es el propio espectro SRSS, así que el factor
    es el mayor cociente Sa_objetivo / Sa_SRSS dentro del rango.
    """
    T = proc["periodos"]
    rango = (T >= 0.2 * T1) & (T <= 1.5 * T1)
    objetivo = espectro_e030(T[rango], p)
    cociente = objetivo / proc["Sa_srss"][rango]
    j = int(np.argmax(cociente))
    return {"factor": float(cociente[j]), "T_control": float(T[rango][j]),
            "T_min": 0.2 * T1, "T_max": 1.5 * T1, "promedio": float(cociente.mean())}


def preparar_sismo(reg, proc, componente, p, periodos_edificio, escalar, R=None):
    """
    Junta todo lo que necesitan los gráficos del registro: la componente elegida, el
    factor de escala (1.0 si se usa el registro real) y los espectros de la E.030.
    """
    periodos_edificio = np.asarray(periodos_edificio, dtype=float)
    T1 = float(periodos_edificio[0])
    escala = factor_escala_e030(proc, p, T1)
    factor = escala["factor"] if escalar else 1.0
    a = reg["acel"][componente]
    return {
        "reg": reg, "proc": proc, "componente": componente, "param": dict(p),
        "periodos_edificio": periodos_edificio, "T1": T1, "R": R,
        "escalado": escalar, "factor": factor, "escala_e030": escala,
        "ag": a * factor,                                    # cm/s², la que se aplica al edificio
        "ug": proc[componente]["desp"] * factor,             # cm, desplazamiento del suelo (animación)
        "Sa_objetivo": espectro_e030(proc["periodos"], p),
        "Sa_diseno": espectro_e030(proc["periodos"], p, R) if R else None,
    }


def ficha_registro(sismo):
    """Tabla con los datos del registro para la interfaz y el reporte."""
    reg, proc, comp = sismo["reg"], sismo["proc"], sismo["componente"]
    d = proc[comp]
    filas = [
        ("Sismo", f"{reg['evento']} · {reg['fecha']} · {reg['hora']} (hora local)"),
        ("Magnitud", f"{reg['magnitud']}  (archivo: {reg['magnitud_archivo']})"),
        ("Epicentro", f"{reg['lat_epicentro']:.2f}°, {reg['lon_epicentro']:.2f}° · "
                      f"profundidad {reg['profundidad']:.0f} km"),
        ("Estación", f"{reg['codigo']} · {reg['estacion']}"),
        ("Ubicación", reg["ubicacion"]),
        ("Distancia epicentral", f"{distancia_epicentral(reg):.0f} km"),
        ("Instrumento", f"{reg['instrumento']} · {1 / reg['dt']:.0f} muestras/s"),
        ("Duración del registro", f"{reg['t'][-1]:.2f} s · {len(reg['t']):,} datos · Δt = {reg['dt']:.3f} s"),
        ("Componente analizada", comp),
        ("PGA", f"{abs(d['pga']):.2f} cm/s² = {abs(d['pga']) / (G * CM):.3f} g  (t = {d['t_pga']:.2f} s)"),
        ("PGV · PGD", f"{abs(d['pgv']):.1f} cm/s · {abs(d['pgd']):.1f} cm  (filtro pasa altos de "
                      f"{FC_PASA_ALTOS:g} Hz)"),
        ("Intensidad de Arias", f"{d['arias']:.2f} m/s"),
        ("Duración significativa D5-95", f"{d['d595']:.1f} s  ({d['t5']:.1f} s a {d['t95']:.1f} s)"),
        ("Frecuencia predominante", f"{d['f_pred']:.2f} Hz  (T = {1 / d['f_pred']:.2f} s)"),
        ("Pico del espectro (ξ = 5 %)", f"T = {d['T_pred']:.2f} s"),
        ("Fuente", f"CISMID-UNI, Red Acelerográfica (REDACIS) · {reg['archivo']}"),
    ]
    return pd.DataFrame({"Dato": [f[1] for f in filas]}, index=[f[0] for f in filas])
