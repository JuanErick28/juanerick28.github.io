"""
Análisis dinámico tiempo-historia del edificio con OpenSeesPy
(NTE E.030-2026, capítulo IV, subcapítulo 3, artículos 46 a 49).

Modelo
    Edificio de cortante: una masa y un grado de libertad horizontal por piso
    (diafragma rígido, art. 30.3), unidos por un resorte por entrepiso (elemento
    zeroLength de OpenSees). Unidades: tonf, m y s (masas en tonf·s²/m).

    La rigidez de cada entrepiso se deduce del modo 1 del modelo dinámico. Las fuerzas
    de inercia del modo 1 son ω1²·m·φ; su suma desde un piso hacia arriba es la cortante
    de ese entrepiso, y dividida entre el desplazamiento relativo del modo da la rigidez:

        k_i = ω1² · Σ(j ≥ i) m_j·φ_j  /  (φ_i − φ_i-1)

    Después, el análisis de autovalores de OpenSees comprueba que el modelo tenga los
    mismos periodos que los datos.

Análisis
    - Lineal: resortes elásticos (material Elastic).
    - No lineal: resortes bilineales con endurecimiento cinemático (material Steel01).
      Resistencia de cada entrepiso Vy = Ω·V_diseño, donde V_diseño es la cortante del
      análisis modal espectral ya escalada a la cortante mínima (art. 44) y Ω es la
      sobrerresistencia. Después de la fluencia la rigidez baja a α·k.
    - Amortiguamiento de Rayleigh con ξ = 5 % en los modos 1 y 3 (art. 48.5: máximo 5 %),
      proporcional a la masa y a la rigidez de los resortes.
    - Integración directa de las ecuaciones de movimiento (art. 46.2) con el método de
      Newmark y el mismo Δt del registro (0.01 s):
          aceleración promedio   γ = 1/2, β = 1/4   (incondicionalmente estable)
          aceleración lineal     γ = 1/2, β = 1/6   (estable si Δt ≤ 0.551·Tmín)
      En cada paso se itera con Newton-Raphson hasta que el incremento de los
      desplazamientos sea menor que 1e-8 m.
"""
import time

import numpy as np
import openseespy.opensees as ops
import pandas as pd

METODOS = {
    "Newmark · aceleración promedio (γ = 1/2, β = 1/4)": (0.5, 0.25),
    "Newmark · aceleración lineal (γ = 1/2, β = 1/6)": (0.5, 1 / 6),
}
TOLERANCIA = 1e-8          # m, prueba de convergencia NormDispIncr
ITERACIONES = 30
MODOS_RAYLEIGH = (1, 3)
FACTOR_DERIVA_TH = 1.25    # art. 49.2: hasta 1.25 veces los valores de la Tabla N° 14
REGISTROS_MINIMOS = 7      # art. 47.1


# ---------------------------------------------------------------------------
# Modelo en OpenSees
# ---------------------------------------------------------------------------
def rigideces_entrepiso(phi, masas, periodos):
    """
    Rigidez lateral de cada entrepiso (tonf/m) a partir del modo 1.
    phi y masas vienen del último piso al primero, como en la tabla de datos;
    el resultado va del primer entrepiso al último.
    """
    m = np.asarray(masas, dtype=float)[::-1]
    f1 = np.asarray(phi, dtype=float)[::-1, 0]
    if f1[-1] < 0:                       # el signo de un modo es arbitrario
        f1 = -f1
    w1 = 2 * np.pi / periodos[0]
    inercia = w1 ** 2 * m * f1
    V = np.cumsum(inercia[::-1])[::-1]
    desp_relativo = np.diff(np.concatenate(([0.0], f1)))
    if np.any(desp_relativo <= 0) or np.any(V <= 0):
        raise ValueError("Las amplitudes del modo 1 no crecen de piso en piso, así que no se "
                         "puede deducir un modelo de cortante con estos datos.")
    return V / desp_relativo


def crear_modelo(m, k, Vy=None, alfa=0.03):
    """
    Edificio de cortante en OpenSees. El nudo 0 es la base empotrada y el nudo i el piso i.
    Sin Vy los resortes son elásticos; con Vy son bilineales (Steel01).
    """
    ops.wipe()
    ops.model("basic", "-ndm", 1, "-ndf", 1)
    ops.node(0, 0.0)
    ops.fix(0, 1)
    for i in range(1, len(m) + 1):
        ops.node(i, 0.0)
        ops.mass(i, m[i - 1])
        if Vy is None:
            ops.uniaxialMaterial("Elastic", i, k[i - 1])
        else:
            ops.uniaxialMaterial("Steel01", i, Vy[i - 1], k[i - 1], alfa)
        ops.element("zeroLength", i, i - 1, i, "-mat", i, "-dir", 1)


def periodos_opensees(n_modos):
    """Periodos del modelo con el análisis de autovalores de OpenSees."""
    valores = ops.eigen("-fullGenLapack", n_modos)
    return 2 * np.pi / np.sqrt(np.array(valores))


def coeficientes_rayleigh(T, xi, modos=MODOS_RAYLEIGH):
    """a0 y a1 de C = a0·M + a1·K para tener el amortiguamiento xi en los dos modos dados."""
    i = modos[0] - 1
    j = min(modos[1], len(T)) - 1
    wi, wj = 2 * np.pi / T[i], 2 * np.pi / T[j]
    return 2 * xi * wi * wj / (wi + wj), 2 * xi / (wi + wj)


def paso_con_ayuda(dt, tiempo):
    """Si Newton-Raphson no converge en un paso, se repite con pasos más cortos."""
    for algoritmo, divisiones in (("Newton", 10), ("ModifiedNewton", 10), ("KrylovNewton", 20)):
        if algoritmo == "ModifiedNewton":
            ops.algorithm("ModifiedNewton", "-initial")
        else:
            ops.algorithm(algoritmo)
        ok = ops.analyze(divisiones, dt / divisiones)
        ops.algorithm("Newton")
        if ok == 0:
            return
    raise RuntimeError(f"El análisis no convergió en t = {tiempo:.2f} s.")


def integrar(m, k, ag, dt, Vy=None, alfa=0.03, xi=0.05, gamma=0.5, beta=0.25, avance=None):
    """
    Resuelve M·ü + C·u̇ + fs(u) = −M·1·üg paso a paso con OpenSees (ag en m/s²).
    Devuelve los desplazamientos de cada piso respecto a la base (m) y las cortantes
    de cada entrepiso (tonf) en todos los instantes, del piso 1 al último.
    """
    n = len(m)
    crear_modelo(m, k, Vy, alfa)
    a0, a1 = coeficientes_rayleigh(periodos_opensees(n), xi)
    ops.rayleigh(a0, 0.0, 0.0, a1)

    ops.timeSeries("Path", 1, "-dt", dt, "-values", *ag)
    ops.pattern("UniformExcitation", 1, 1, "-accel", 1)

    ops.constraints("Plain")
    ops.numberer("Plain")
    ops.system("BandGeneral")
    ops.test("NormDispIncr", TOLERANCIA, ITERACIONES)
    ops.algorithm("Newton")
    ops.integrator("Newmark", gamma, beta)
    ops.analysis("Transient")

    pasos = len(ag)
    u = np.zeros((pasos, n))
    V = np.zeros((pasos, n))
    for s in range(1, pasos):
        if ops.analyze(1, dt) != 0:
            paso_con_ayuda(dt, s * dt)
        u[s] = [ops.nodeDisp(i, 1) for i in range(1, n + 1)]
        V[s] = [ops.eleResponse(i, "force")[1] for i in range(1, n + 1)]
        if avance is not None and s % 400 == 0:
            avance(s / pasos)
    ops.wipe()
    return u, V, (a0, a1)


def resumir(u, V, h):
    """Máximos de una historia de respuesta."""
    delta = np.diff(np.column_stack((np.zeros(len(u)), u)), axis=1)     # desplazamiento relativo
    return {
        "u": u, "V": V, "delta": delta,
        "u_max": np.abs(u).max(axis=0),
        "delta_max": np.abs(delta).max(axis=0),
        "deriva": np.abs(delta).max(axis=0) / h,
        "V_max": np.abs(V).max(axis=0),
        "i_azotea": int(np.argmax(np.abs(u[:, -1]))),
        "i_base": int(np.argmax(np.abs(V[:, 0]))),
        "residual": u[-1].copy(),
    }


# ---------------------------------------------------------------------------
# Análisis completo
# ---------------------------------------------------------------------------
def analizar(res, sismo, omega=2.5, alfa=0.03, xi=0.05, metodo=None, avance=None):
    """
    Análisis tiempo-historia lineal y no lineal del edificio frente al registro.

    res     resultados del análisis modal espectral (analisis_sismico.analizar)
    sismo   registro preparado (registro_sismico.preparar_sismo)
    omega   sobrerresistencia (Vy = Ω·V_diseño)
    alfa    relación entre la rigidez después de la fluencia y la inicial
    xi      amortiguamiento (fracción del crítico)
    metodo  clave de METODOS (Newmark de aceleración promedio por defecto)
    avance  función avance(fracción, texto) para la barra de progreso
    """
    inicio = time.perf_counter()
    metodo = metodo or list(METODOS)[0]
    gamma, beta = METODOS[metodo]
    n, h, g = res["n_pisos"], res["h_piso"], res["g"]

    m = res["masas"][::-1]                               # del piso 1 al último
    k = rigideces_entrepiso(res["phi"], res["masas"], res["periodos"])
    crear_modelo(m, k)
    T_modelo = periodos_opensees(n)
    ops.wipe()

    # resistencia de cada entrepiso: Ω veces la cortante de diseño del análisis modal espectral
    V_diseno = (res["V_rnc_h"] * res["factor_escala"])[::-1]
    Vy = omega * V_diseno
    delta_y = Vy / k

    reg = sismo["reg"]
    dt = reg["dt"]
    ag = sismo["ag"] / 100.0                             # cm/s² → m/s²
    t = reg["t"]
    if beta < 0.25 and dt > 0.551 * T_modelo.min():
        raise ValueError(f"Con aceleración lineal el método de Newmark es estable solo si "
                         f"Δt ≤ 0.551·Tmín = {0.551 * T_modelo.min():.4f} s.")

    def parte(desde, hasta, texto):
        if avance is None:
            return None
        return lambda f: avance(desde + (hasta - desde) * f, texto)

    u_l, V_l, rayleigh = integrar(m, k, ag, dt, None, alfa, xi, gamma, beta,
                                  parte(0.0, 0.5, "Análisis lineal en OpenSeesPy..."))
    u_n, V_n, _ = integrar(m, k, ag, dt, Vy, alfa, xi, gamma, beta,
                           parte(0.5, 1.0, "Análisis no lineal en OpenSeesPy..."))

    lineal = resumir(u_l, V_l, h)
    no_lineal = resumir(u_n, V_n, h)
    no_lineal["mu"] = no_lineal["delta_max"] / delta_y
    # ductilidad acumulada hasta cada instante (para colorear la animación)
    no_lineal["mu_t"] = np.maximum.accumulate(np.abs(no_lineal["delta"]), axis=0) / delta_y

    th = {
        "res": res, "sismo": sismo, "n_pisos": n, "h_piso": h, "g": g,
        "t": t, "dt": dt, "ag": ag, "m": m, "k": k, "T_modelo": T_modelo,
        "V_diseno": V_diseno, "Vy": Vy, "delta_y": delta_y,
        "omega": omega, "alfa": alfa, "xi": xi, "metodo": metodo, "gamma": gamma, "beta": beta,
        "rayleigh": rayleigh, "lineal": lineal, "no_lineal": no_lineal,
        "deriva_lim": res["deriva_lim"], "deriva_lim_th": FACTOR_DERIVA_TH * res["deriva_lim"],
        "peso": res["P_total"],
        "etiquetas": [f"Piso {i}" for i in range(1, n + 1)],
    }
    th["duracion"] = time.perf_counter() - inicio
    th["tablas"] = armar_tablas(th)
    return th


# ---------------------------------------------------------------------------
# Tablas de resultados
# ---------------------------------------------------------------------------
def texto_metodo(th):
    return (f"{th['metodo']} · Δt = {th['dt']:.3f} s · {len(th['t']) - 1:,} pasos · "
            f"iteraciones de Newton-Raphson (tolerancia {TOLERANCIA:g} m)")


def armar_tablas(th):
    """Ordena los resultados en DataFrames (del último piso al primero, como el resto del programa)."""
    sismo, reg = th["sismo"], th["sismo"]["reg"]
    lin, nl = th["lineal"], th["no_lineal"]
    n = th["n_pisos"]
    orden = slice(None, None, -1)
    t = th["t"]
    a0, a1 = th["rayleigh"]

    pga = np.abs(sismo["ag"]).max()
    if sismo["escalado"]:
        e = sismo["escala_e030"]
        escala = (f"E.030-2026, art. 47.5: factor {sismo['factor']:.3f} "
                  f"(controla T = {e['T_control']:.2f} s en el rango {e['T_min']:.2f}–{e['T_max']:.2f} s)")
    else:
        escala = "Registro real, sin escalar (factor 1.000)"

    datos = pd.DataFrame({"Descripción": [
        f"{reg['evento']} · estación {reg['codigo']} ({reg['estacion']}) · componente {sismo['componente']}",
        escala,
        f"{pga:.2f} cm/s² = {pga / (100 * th['g']):.3f} g",
        f"Edificio de cortante de {n} GDL en OpenSeesPy (nudos con masa y resortes zeroLength)",
        "Deducida del modo 1:  k = ω1²·Σ m·φ / (φi − φi-1)",
        f"Steel01 bilineal · Vy = Ω·V diseño · Ω = {th['omega']:.2f} · α = {th['alfa']:.3f}",
        f"Rayleigh, ξ = {100 * th['xi']:.1f} % en los modos 1 y 3  (a0 = {a0:.4f} 1/s, a1 = {a1:.6f} s)",
        f"{th['metodo']}",
        f"Δt = {th['dt']:.3f} s · {len(t) - 1:,} pasos · Δt/Tmín = {th['dt'] / th['T_modelo'].min():.3f}",
        f"Newton-Raphson en cada paso · prueba NormDispIncr con tolerancia {TOLERANCIA:g} m",
        f"{th['duracion']:.1f} s",
    ]}, index=["Registro", "Escalamiento", "PGA aplicada", "Modelo", "Rigidez de entrepiso",
               "Comportamiento no lineal", "Amortiguamiento", "Integración en el tiempo",
               "Paso de tiempo", "Iteración", "Tiempo de cálculo"])

    n_datos = len(th["res"]["periodos"])
    T_datos = np.full(n, np.nan)
    T_datos[:n_datos] = th["res"]["periodos"][:n]
    periodos = pd.DataFrame({
        "T datos (s)": T_datos,
        "T OpenSees (s)": th["T_modelo"],
        "Diferencia (%)": np.round(100 * (th["T_modelo"] - T_datos) / T_datos, 2) + 0.0,
    }, index=[f"Modo {j + 1}" for j in range(n)])

    piso_l = int(np.argmax(lin["deriva"]))
    piso_n = int(np.argmax(nl["deriva"]))
    fluyen = int(np.sum(nl["mu"] > 1.0))
    resumen = pd.DataFrame({
        "Lineal": [lin["u_max"][-1] * 100, t[lin["i_azotea"]], lin["V_max"][0],
                   100 * lin["V_max"][0] / th["peso"], lin["deriva"].max(), f"Piso {piso_l + 1}",
                   "—", abs(lin["residual"][-1]) * 100, "—"],
        "No lineal": [nl["u_max"][-1] * 100, t[nl["i_azotea"]], nl["V_max"][0],
                      100 * nl["V_max"][0] / th["peso"], nl["deriva"].max(), f"Piso {piso_n + 1}",
                      nl["mu"].max(), abs(nl["residual"][-1]) * 100, f"{fluyen} de {n}"],
        "Unidad": ["cm", "s", "tonf", "%", "—", "—", "—", "cm", "—"],
    }, index=["Desplazamiento máximo de la azotea", "Instante del desplazamiento máximo",
              "Cortante basal máxima", "Cortante basal / peso", "Deriva máxima de entrepiso",
              "Entrepiso con la deriva máxima", "Ductilidad máxima μ",
              "Desplazamiento residual de la azotea", "Entrepisos que fluyen"])

    ame = th["res"]["deriva"][::-1]                    # del análisis modal espectral (art. 50)
    por_piso = pd.DataFrame({
        "k (tonf/m)": th["k"],
        "Vy (tonf)": th["Vy"],
        "δ lineal (cm)": lin["u_max"] * 100,
        "δ no lineal (cm)": nl["u_max"] * 100,
        "Δ/h AME": ame,
        "Δ/h lineal": lin["deriva"],
        "Δ/h no lineal": nl["deriva"],
        "V lineal (tonf)": lin["V_max"],
        "V no lineal (tonf)": nl["V_max"],
        "μ": nl["mu"],
        "Estado": np.where(nl["mu"] > 1.0, "FLUYE", "ELÁSTICO"),
    }, index=th["etiquetas"]).iloc[orden]

    deriva_nl = nl["deriva"].max()
    lim = th["deriva_lim_th"]
    e = sismo["escala_e030"]
    filas = [
        ("Registros (art. 47.1)", "1 par (NS y EW)", f"≥ {REGISTROS_MINIMOS} pares", "REFERENCIAL"),
        ("Escalamiento (art. 47.5)",
         f"factor {sismo['factor']:.3f}" if sismo["escalado"] else f"real (pide {e['factor']:.3f})",
         "SRSS ≥ Sa (R = 1)", "CUMPLE" if sismo["escalado"] else "SIN ESCALAR"),
        ("Amortiguamiento (art. 48.5)", f"{100 * th['xi']:.1f} %", "≤ 5 %",
         "CUMPLE" if th["xi"] <= 0.05 + 1e-9 else "NO CUMPLE"),
        ("Deriva no lineal (art. 49.2)", f"{deriva_nl:.5f}", f"≤ {lim:.5f}",
         "CUMPLE" if deriva_nl <= lim else "NO CUMPLE"),
        ("Deriva del AME (art. 51)", f"{th['res']['deriva'].max():.5f}", f"≤ {th['deriva_lim']:g}",
         "CUMPLE" if th["res"]["deriva"].max() <= th["deriva_lim"] else "NO CUMPLE"),
    ]
    verificacion = pd.DataFrame([f[1:] for f in filas],
                                columns=["Valor obtenido", "Requisito", "Estado"],
                                index=[f[0] for f in filas])

    historias = pd.DataFrame({
        "t (s)": t,
        "ag (cm/s²)": th["ag"] * 100,
        "u azotea lineal (cm)": lin["u"][:, -1] * 100,
        "u azotea no lineal (cm)": nl["u"][:, -1] * 100,
        "V basal lineal (tonf)": lin["V"][:, 0],
        "V basal no lineal (tonf)": nl["V"][:, 0],
    })

    return {
        "Datos del análisis": datos,
        "Periodos: datos y OpenSees": periodos,
        "Resumen lineal y no lineal": resumen,
        "Respuesta por entrepiso": por_piso,
        "Verificación E.030-2026": verificacion,
        "Historias en el tiempo": historias,
    }


def formatear_resumen(df):
    """Resumen como texto, con los decimales que le corresponden a cada fila."""
    tabla = df.copy()
    for nombre in tabla.index:
        for columna in ("Lineal", "No lineal"):
            valor = tabla.at[nombre, columna]
            if isinstance(valor, str):
                continue
            if nombre.startswith("Deriva"):
                tabla.at[nombre, columna] = f"{valor:.5f}"
            else:
                tabla.at[nombre, columna] = f"{valor:,.2f}"
    return tabla
