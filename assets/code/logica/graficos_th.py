"""
Gráficos del análisis tiempo-historia, con el mismo formato de Excel de graficos.py.

Las funciones del registro reciben el diccionario "sismo" (registro_sismico.preparar_sismo)
y las de la respuesta del edificio el diccionario "th" (tiempo_historia.analizar).
Colores: no lineal en azul, lineal en naranja oscuro y análisis modal espectral (AME)
en morado; los límites de la norma en rojo.
"""
import os

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import LineCollection
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter
from PIL import Image

from . import graficos as gr
from .graficos import (AZUL, AZUL_OSCURO, CUADRICULA, GRIS, NARANJA, OSCURO, ROJO, TEXTO,
                       curva_columna, ejes_excel, leyenda_abajo)

NARANJA_OSCURO = "#C55A11"
MORADO = "#7030A0"
AZUL_CLARO = "#BDD7EE"
FONDO_BANDA = "#DEEBF7"
G = 9.81


def nombres_niveles(n):
    return ["Base"] + [f"Piso {k}" for k in range(1, n + 1)]


def escalones(valores, h):
    """Puntos de un diagrama escalonado: valor constante en cada entrepiso."""
    x, y = [], []
    for i, v in enumerate(valores):
        x += [v, v]
        y += [i * h, (i + 1) * h]
    return np.array(x), np.array(y)


def ejes_altura(ax, n, h):
    """Eje vertical con los niveles del edificio (Base, Piso 1, ...)."""
    paso = 1 if n <= 12 else 2
    alturas = np.arange(n + 1) * h
    ax.set_yticks(alturas[::paso])
    ax.set_yticklabels(nombres_niveles(n)[::paso])
    ax.set_ylim(0, alturas[-1] + 0.35 * h)


# ---------------------------------------------------------------------------
# Registro sísmico
# ---------------------------------------------------------------------------
def grafico_acelerograma(fig, sismo):
    """Las tres componentes del registro con el PGA y la duración significativa."""
    fig.clear()
    reg, proc, comp = sismo["reg"], sismo["proc"], sismo["componente"]
    t, f = reg["t"], sismo["factor"]
    componentes = ("NS", "EW", "UD")
    tope = max(np.abs(reg["acel"][c]).max() for c in componentes) * f * 1.25
    ejes = fig.subplots(3, 1, sharex=True)
    for ax, c in zip(ejes, componentes):
        a = reg["acel"][c] * f
        elegida = c == comp
        color = AZUL if elegida else (NARANJA_OSCURO if c in ("NS", "EW") else GRIS)
        if elegida:
            d = proc[c]
            ax.axvspan(d["t5"], d["t95"], color=FONDO_BANDA, zorder=1, lw=0)
            ax.text(d["t95"] + 1.5, -tope * 0.86, f"D5-95 = {d['d595']:.1f} s", fontsize=8.5,
                    color=TEXTO, va="bottom")
        ax.plot(t, a, color=color, lw=0.55 if elegida else 0.45, zorder=3)
        i = int(np.argmax(np.abs(a)))
        ax.plot(t[i], a[i], ls="none", marker="o", ms=6, mfc=color, mec="white", mew=1.0, zorder=5)
        etiqueta = f"{c}{'  (componente analizada)' if elegida else ''}"
        ax.text(0.005, 0.95, etiqueta, transform=ax.transAxes, fontsize=9.5, fontweight="bold",
                color=OSCURO, va="top", zorder=6,
                bbox=dict(boxstyle="square,pad=0.15", fc="white", ec="none", alpha=0.85))
        ax.text(0.995, 0.95, f"PGA = {abs(a[i]):.1f} cm/s² ({abs(a[i]) / (100 * G):.3f} g) "
                             f"en t = {t[i]:.1f} s",
                transform=ax.transAxes, fontsize=8.5, color=TEXTO, va="top", ha="right")
        ejes_excel(ax, "y")
        ax.set_ylim(-tope, tope)
        ax.axhline(0, color=CUADRICULA, lw=0.8, zorder=2)
    ejes[1].set_ylabel("Aceleración (cm/s²)")
    ejes[-1].set_xlabel("Tiempo (s)")
    ejes[-1].set_xlim(0, t[-1])
    extra = f"  ·  escalado × {f:.3f} (E.030-2026, art. 47.5)" if sismo["escalado"] else ""
    fig.suptitle(f"Acelerogramas · {reg['codigo']} · {reg['evento']} ({reg['fecha']}){extra}",
                 fontsize=12.5, color=TEXTO)


def grafico_fourier(fig, sismo):
    """Espectro de amplitudes de Fourier de la componente analizada."""
    fig.clear()
    ax = fig.add_subplot(111)
    d = sismo["proc"][sismo["componente"]]
    f, amp, suave = d["f"], d["fourier"] * sismo["factor"], d["fourier_suave"] * sismo["factor"]
    zona = (f >= 0.05) & (f <= 25)
    ax.loglog(f[zona], amp[zona], color=AZUL_CLARO, lw=0.6, zorder=2, label="Espectro de Fourier")
    ax.loglog(f[zona], suave[zona], color=AZUL, lw=1.8, zorder=3, label="Suavizado (ventana de 0.2 Hz)")
    tope = amp[zona].max() * 3
    for j, T in enumerate(sismo["periodos_edificio"][:3]):
        fj = 1 / T
        ax.axvline(fj, color=OSCURO, lw=1.0, ls=(0, (2, 2)), zorder=4,
                   label="Frecuencias del edificio" if j == 0 else None)
        ax.text(fj * 1.04, tope / 1.35, f"f{j + 1} = {fj:.2f} Hz", fontsize=8.5, color=OSCURO,
                rotation=90, va="top", ha="left")
    j = int(np.argmin(np.abs(f - d["f_pred"])))
    ax.plot(f[j], suave[j], ls="none", marker="o", ms=7, mfc=AZUL, mec="white", mew=1.2, zorder=5)
    gr.etiqueta(ax, f[j], suave[j], f"{d['f_pred']:.2f} Hz", fs=8.5, dx=8)
    ejes_excel(ax, "y")
    ax.grid(True, which="major", axis="x", color=CUADRICULA, lw=0.6)
    numeros = FuncFormatter(lambda v, _: f"{v:g}")
    ax.xaxis.set_major_formatter(numeros)
    ax.yaxis.set_major_formatter(numeros)
    ax.set_xlim(0.05, 25)
    ax.set_ylim(amp[zona].max() / 3000, tope)
    ax.set_xlabel("Frecuencia (Hz)")
    ax.set_ylabel("Amplitud de Fourier (cm/s)")
    ax.set_title(f"Espectro de Fourier · componente {sismo['componente']}")
    leyenda_abajo(fig, 3)


def grafico_espectros(fig, sismo):
    """Espectros de respuesta del registro frente al espectro de la NTE E.030-2026."""
    fig.clear()
    ax = fig.add_subplot(111)
    proc, comp, f = sismo["proc"], sismo["componente"], sismo["factor"]
    otra = "EW" if comp == "NS" else "NS"
    T = proc["periodos"]
    e = sismo["escala_e030"]
    sufijo = f" × {f:.3f}" if sismo["escalado"] else ""

    ax.axvspan(e["T_min"], e["T_max"], color=FONDO_BANDA, lw=0, zorder=1)
    ax.plot(T, proc[comp]["Sa"] * f / G, color=AZUL, lw=2.0, zorder=4, label=f"{comp}{sufijo}")
    ax.plot(T, proc[otra]["Sa"] * f / G, color=NARANJA_OSCURO, lw=1.3, zorder=3, label=f"{otra}{sufijo}")
    ax.plot(T, proc["Sa_srss"] * f / G, color=MORADO, lw=1.6, ls=(0, (5, 2)), zorder=3,
            label=f"SRSS (NS, EW){sufijo}")
    ax.plot(T, sismo["Sa_objetivo"] / G, color=ROJO, lw=2.0, zorder=5, label="E.030-2026 elástico (R = 1)")
    if sismo["Sa_diseno"] is not None:
        ax.plot(T, sismo["Sa_diseno"] / G, color=ROJO, lw=1.2, ls=(0, (4, 3)), zorder=5,
                label=f"E.030-2026 de diseño (R = {sismo['R']:g})")
    T1 = sismo["T1"]
    tope = max(proc["Sa_srss"].max() * f, sismo["Sa_objetivo"].max()) / G * 1.22
    ax.axvline(T1, color=OSCURO, lw=1.0, ls=(0, (2, 2)), zorder=4)
    ax.text(T1 + 0.02, tope * 0.03, f"T1 = {T1:.3f} s", fontsize=8.5, color=OSCURO, va="bottom",
            rotation=90)
    ax.text(e["T_max"] + 0.03, tope * 0.97, "← rango 0.2·T1 a 1.5·T1\n    (art. 47.5)", fontsize=8.5,
            color=TEXTO, ha="left", va="top")
    ejes_excel(ax, "y")
    ax.set_xlim(0, 3.0)
    ax.set_ylim(0, tope)
    ax.set_xlabel("Periodo T (s)")
    ax.set_ylabel("Pseudo-aceleración Sa (g)")
    ax.set_title("Espectros de respuesta (ξ = 5 %) y espectro de la E.030-2026")
    # la leyenda va dentro, arriba a la derecha, donde los espectros ya son bajos
    ax.legend(loc="upper right", fontsize=8, frameon=True, facecolor="white", edgecolor=CUADRICULA,
              framealpha=0.92, handlelength=1.8)


# ---------------------------------------------------------------------------
# Respuesta del edificio
# ---------------------------------------------------------------------------
def grafico_desplazamiento_azotea(fig, th):
    """Historia del desplazamiento de la azotea en los dos análisis."""
    fig.clear()
    ax = fig.add_subplot(111)
    t = th["t"]
    for clave, color, lw, nombre in (("lineal", NARANJA_OSCURO, 0.9, "Lineal"),
                                     ("no_lineal", AZUL, 1.2, "No lineal")):
        r = th[clave]
        u = r["u"][:, -1] * 100
        ax.plot(t, u, color=color, lw=lw, zorder=3 if clave == "lineal" else 4, label=nombre)
        i = r["i_azotea"]
        ax.plot(t[i], u[i], ls="none", marker="o", ms=7, mfc=color, mec="white", mew=1.2, zorder=6)
        gr.etiqueta(ax, t[i], u[i], f"{abs(u[i]):.2f} cm  (t = {t[i]:.1f} s)", fs=8.5, dx=9)
    residual = th["no_lineal"]["residual"][-1] * 100
    ax.axhline(residual, xmin=0.82, xmax=1.0, color=AZUL, lw=1.0, ls=(0, (3, 2)), zorder=5)
    ax.text(t[-1], residual, f"residual {residual:+.2f} cm  ", fontsize=8.5, color=TEXTO,
            ha="right", va="bottom")
    ejes_excel(ax, "y")
    ax.axhline(0, color="#BFBFBF", lw=0.8, zorder=2)
    lim = max(np.abs(th["lineal"]["u"][:, -1]).max(), np.abs(th["no_lineal"]["u"][:, -1]).max()) * 100
    ax.set_ylim(-lim * 1.3, lim * 1.3)
    ax.set_xlim(0, t[-1])
    ax.set_xlabel("Tiempo (s)")
    ax.set_ylabel("Desplazamiento de la azotea (cm)")
    ax.set_title(f"Desplazamiento de la azotea (piso {th['n_pisos']}) respecto a la base")
    leyenda_abajo(fig, 2)


def grafico_histeresis(fig, th, piso=None):
    """Cortante del entrepiso frente a su desplazamiento relativo (lazo histerético)."""
    fig.clear()
    ax = fig.add_subplot(111)
    nl, lin = th["no_lineal"], th["lineal"]
    i = int(np.argmax(nl["mu"])) if piso is None else piso
    d_nl, V_nl = nl["delta"][:, i] * 100, nl["V"][:, i]
    d_l, V_l = lin["delta"][:, i] * 100, lin["V"][:, i]
    Vy, dy = th["Vy"][i], th["delta_y"][i] * 100
    ax.plot(d_l, V_l, color=NARANJA_OSCURO, lw=1.0, zorder=3,
            label=f"Lineal (llega a {np.abs(V_l).max():,.0f} tonf)")
    ax.plot(d_nl, V_nl, color=AZUL, lw=0.9, zorder=4, label="No lineal (Steel01)")
    for signo in (1, -1):
        ax.axhline(signo * Vy, color=OSCURO, lw=1.0, ls=(0, (4, 3)), zorder=2)
    ax.text(0.01, Vy, f" Vy = {Vy:,.1f} tonf", transform=ax.get_yaxis_transform(), fontsize=8.5,
            color=OSCURO, va="bottom")
    ax.plot([dy, -dy], [Vy, -Vy], ls="none", marker="D", ms=6, mfc="white", mec=OSCURO, mew=1.2, zorder=6)
    ejes_excel(ax, "y")
    ax.grid(True, axis="x", color=CUADRICULA, lw=0.75)
    ax.axhline(0, color="#BFBFBF", lw=0.8, zorder=2)
    ax.axvline(0, color="#BFBFBF", lw=0.8, zorder=2)
    vmax = np.abs(V_nl).max() * 1.45
    dmax = np.abs(d_nl).max() * 1.25
    ax.set_ylim(-vmax, vmax)
    ax.set_xlim(-dmax, dmax)
    ax.set_xlabel(f"Desplazamiento relativo del entrepiso {i + 1}, Δ (cm)")
    ax.set_ylabel("Cortante V (tonf)")
    ax.set_title(f"Lazo histerético · entrepiso {i + 1}  (μ = {nl['mu'][i]:.2f})")
    leyenda_abajo(fig, 2)
    return i


def grafico_derivas_th(fig, th):
    """Derivas máximas de entrepiso: tiempo-historia lineal, no lineal y AME, con los límites."""
    fig.clear()
    ax = fig.add_subplot(111)
    n, h = th["n_pisos"], th["h_piso"]
    series = (("No lineal", th["no_lineal"]["deriva"], AZUL, "-", "o"),
              ("Lineal", th["lineal"]["deriva"], NARANJA_OSCURO, "-", "s"),
              ("AME (art. 50)", th["res"]["deriva"][::-1], MORADO, (0, (5, 2)), "^"))
    medio = (np.arange(n) + 0.5) * h
    for nombre, d, color, estilo, marca in series:
        x, y = escalones(d, h)
        ax.plot(x, y, color=color, lw=1.8, ls=estilo, zorder=4, label=nombre)
        ax.plot(d, medio, ls="none", marker=marca, ms=6.5, mfc=color, mec="white", mew=1.0, zorder=5)
    dn = th["no_lineal"]["deriva"]
    j = int(np.argmax(dn))
    gr.etiqueta(ax, dn[j], medio[j], f"{dn[j]:.5f}", fs=8.5, dx=8, dy=7)
    tope = max(th["deriva_lim_th"], max(s[1].max() for s in series)) * 1.25
    for valor, texto, estilo in ((th["deriva_lim"], f"{th['deriva_lim']:g} (Tabla N° 14)", (0, (4, 3))),
                                 (th["deriva_lim_th"], f"{th['deriva_lim_th']:.5f} (art. 49.2)", "-")):
        ax.axvline(valor, color=ROJO, lw=1.3, ls=estilo, zorder=3)
        ax.text(valor, n * h + 0.5 * h, texto + " ", color=ROJO, fontsize=8, ha="right", va="top",
                rotation=90)
    ejes_excel(ax, "x")
    ejes_altura(ax, n, h)
    ax.set_ylim(0, n * h + 0.55 * h)
    ax.set_xlim(0, tope)
    ax.set_xlabel("Deriva de entrepiso Δ/h")
    ax.set_title("Derivas máximas de entrepiso")
    leyenda_abajo(fig, 3)


def grafico_cortantes_th(fig, th):
    """Cortantes máximas por entrepiso frente a la resistencia y a la cortante de diseño."""
    fig.clear()
    ax = fig.add_subplot(111)
    n, h = th["n_pisos"], th["h_piso"]
    series = (("Lineal", th["lineal"]["V_max"], NARANJA_OSCURO, "-"),
              ("No lineal", th["no_lineal"]["V_max"], AZUL, "-"),
              ("Resistencia Vy = Ω·V diseño", th["Vy"], OSCURO, (0, (4, 3))),
              ("V diseño (AME escalado)", th["V_diseno"], MORADO, (0, (5, 2))))
    for nombre, V, color, estilo in series:
        x, y = escalones(V, h)
        ax.plot(x, y, color=color, lw=1.8 if estilo == "-" else 1.4, ls=estilo, zorder=4, label=nombre)
    medio = (np.arange(n) + 0.5) * h
    for V, color in ((th["lineal"]["V_max"], NARANJA_OSCURO), (th["no_lineal"]["V_max"], AZUL)):
        ax.plot(V[0], medio[0], ls="none", marker="o", ms=6.5, mfc=color, mec="white", mew=1.0, zorder=5)
        gr.etiqueta(ax, V[0], medio[0], f"{V[0]:,.0f} tonf", fs=8.5, dx=8)
    ejes_excel(ax, "x")
    ejes_altura(ax, n, h)
    ax.set_xlim(0, th["lineal"]["V_max"].max() * 1.22)
    ax.set_xlabel("Cortante máxima de entrepiso (tonf)")
    ax.set_title("Cortantes máximas por entrepiso")
    ax.legend(loc="upper right", fontsize=8, frameon=True, facecolor="white", edgecolor=CUADRICULA,
              framealpha=0.92, handlelength=2.2)


def resorte(y0, y1, x=0.0, amplitud=0.16, vueltas=4):
    """Zigzag de un resorte vertical entre las alturas y0 e y1."""
    puntos = 2 * vueltas + 4
    s = np.linspace(0, 1, puntos)
    xs = np.full(puntos, x)
    xs[2:-2] += amplitud * np.tile([1.0, -1.0], vueltas)
    return xs, y0 + (y1 - y0) * s


def grafico_modelo_th(fig, th):
    """Modelo de OpenSees (masas y resortes de entrepiso) y ley bilineal de un entrepiso."""
    fig.clear()
    ax1, ax2 = fig.subplots(2, 1, gridspec_kw={"height_ratios": [1.45, 1]})
    n, h = th["n_pisos"], th["h_piso"]
    alturas = np.arange(n + 1) * h
    fs = 8.5 if n <= 8 else 7
    paso = 1 if n <= 10 else 2
    for i in range(n):
        xs, ys = resorte(alturas[i] + 0.12 * h, alturas[i + 1] - 0.12 * h, amplitud=0.12)
        ax1.plot([0, 0], [alturas[i], alturas[i] + 0.12 * h], color=OSCURO, lw=1.2, zorder=3)
        ax1.plot([0, 0], [alturas[i + 1] - 0.12 * h, alturas[i + 1]], color=OSCURO, lw=1.2, zorder=3)
        ax1.plot(xs, ys, color=OSCURO, lw=1.2, zorder=3)
        if i % paso == 0:
            ax1.text(0.26, (alturas[i] + alturas[i + 1]) / 2,
                     f"k{i + 1} = {th['k'][i]:,.0f} tonf/m · Vy{i + 1} = {th['Vy'][i]:,.0f} tonf",
                     fontsize=fs, color=TEXTO, va="center")
    ax1.plot(np.zeros(n), alturas[1:], ls="none", marker="o", ms=13 if n <= 8 else 8, mfc=AZUL,
             mec="white", mew=1.5, zorder=5)
    for i in range(0, n, paso):
        ax1.text(-0.24, alturas[i + 1], f"m{i + 1} = {th['m'][i]:.2f}", fontsize=fs, color=OSCURO,
                 ha="right", va="center")
    gr.base_empotrada(ax1, -0.45, 0.45, 0.06 * h)
    ax1.set_xlim(-1.25, 2.3)
    ax1.set_ylim(-0.35 * h, alturas[-1] + 0.45 * h)
    ax1.axis("off")
    ax1.set_title(f"Modelo en OpenSees: {n} masas (tonf·s²/m) y {n} resortes zeroLength", fontsize=11)

    # ley bilineal del primer entrepiso (Steel01)
    k, Vy, dy, a = th["k"][0], th["Vy"][0], th["delta_y"][0] * 100, th["alfa"]
    d_max = max(th["no_lineal"]["delta_max"][0] * 100, 3 * dy)
    d = np.array([0, dy, d_max])
    V = np.array([0, Vy, Vy + a * k * (d_max - dy) / 100])
    ax2.plot(d, V, color=AZUL, lw=2.2, zorder=4, label="Carga: k y luego α·k")
    ax2.plot([d_max, d_max - 2 * Vy / k * 100], [V[-1], V[-1] - 2 * Vy], color=AZUL, lw=1.3,
             ls=(0, (4, 3)), zorder=3, label="Descarga con rigidez k")
    ax2.plot(dy, Vy, ls="none", marker="D", ms=6, mfc="white", mec=OSCURO, mew=1.2, zorder=6)
    ax2.text(dy * 0.45, Vy * 0.45, "k", fontsize=10, color=OSCURO, ha="right", fontweight="bold")
    x_ak = 0.82 * d_max
    ax2.text(x_ak, Vy + a * k * (x_ak - dy) / 100 + 0.08 * Vy, "α·k", fontsize=10, color=OSCURO,
             ha="center", va="bottom", fontweight="bold")
    ax2.text(dy + 0.04 * d_max, Vy * 0.78, f"Δy = {dy:.2f} cm\nVy = {Vy:,.0f} tonf", fontsize=8.5,
             color=TEXTO, ha="left", va="top")
    ejes_excel(ax2, "y")
    ax2.axhline(0, color="#BFBFBF", lw=0.8)
    ax2.set_xlim(0, d_max * 1.08)
    ax2.set_ylim(-Vy * 0.9, Vy * 1.55)
    ax2.set_xlabel("Desplazamiento relativo Δ (cm)")
    ax2.set_ylabel("V (tonf)")
    ax2.set_title(f"Ley bilineal del entrepiso 1 (α = {a:.3f})", fontsize=11)
    ax2.legend(loc="lower right", fontsize=8, frameon=True, facecolor="white", edgecolor=CUADRICULA)


# ---------------------------------------------------------------------------
# Animación del edificio durante el sismo
# ---------------------------------------------------------------------------
COLORES_DUCTILIDAD = ((1.0, AZUL, "elástico"), (2.0, "#ED7D31", "1 ≤ μ < 2"),
                      (np.inf, ROJO, "μ ≥ 2"))


def color_ductilidad(mu):
    for limite, color, _ in COLORES_DUCTILIDAD:
        if mu < limite:
            return color
    return ROJO


def preparar_animacion_th(fig, th, modelo="no_lineal"):
    """
    Dibuja el pórtico, el acelerograma y el desplazamiento de la azotea, y devuelve
    actualizar(i): pone el edificio en el instante i del registro.
    """
    fig.clear()
    n, h = th["n_pisos"], th["h_piso"]
    t, ag = th["t"], th["ag"] * 100
    r = th[modelo]
    u = r["u"]
    vano = 1.5 * h
    ancho = 2 * vano
    alturas = np.arange(n + 1) * h
    hn = alturas[-1]
    ug = th["sismo"]["ug"] / 100                       # desplazamiento del suelo (m)
    # la deformación del edificio y el movimiento del suelo se amplifican por separado
    escala = 0.28 * ancho / max(np.abs(u).max(), 1e-9)
    escala_suelo = 0.18 * ancho / max(np.abs(ug).max(), 1e-9)
    mu_t = th["no_lineal"]["mu_t"] if modelo == "no_lineal" else None

    rejilla = fig.add_gridspec(2, 2, width_ratios=[1.0, 1.55], hspace=0.55, wspace=0.12)
    axA = fig.add_subplot(rejilla[:, 0])
    axB = fig.add_subplot(rejilla[0, 1])
    axC = fig.add_subplot(rejilla[1, 1], sharex=axB)

    # --- suelo que se mueve: línea del terreno y rayado ---
    prof = 0.06 * hn
    x_rayas = np.arange(-1.5 * ancho, 2.5 * ancho, 0.07 * ancho)
    terreno, = axA.plot([], [], color="#7F7F7F", lw=1.8, solid_capstyle="butt", zorder=3)
    rayas = LineCollection([], colors="#8C8C8C", linewidths=0.9, zorder=3)
    axA.add_collection(rayas)
    # posición inicial del suelo (fija) y cuánto se ha movido
    y_marca = -0.15 * hn
    axA.plot([vano, vano], [-0.21 * hn, -0.09 * hn], color=OSCURO, lw=1.0, ls=(0, (2, 2)), zorder=3)
    axA.text(vano, -0.225 * hn, "posición inicial del suelo", fontsize=8, color=TEXTO, ha="center", va="top")
    linea_ug, = axA.plot([], [], color=NARANJA_OSCURO, lw=2.2, solid_capstyle="butt", zorder=5)
    marca_ug, = axA.plot([], [], ls="none", marker="^", ms=9, mfc=NARANJA_OSCURO, mec="white",
                         mew=1.0, zorder=6)

    # --- pórtico: sin deformar (punteado, va con el suelo) y deformado ---
    referencias = [axA.plot([], [], color="#D0D0D0", lw=1.0, ls=(0, (3, 2)), zorder=2)[0]
                   for _ in range(3)]
    lw_losa = 6 if n <= 8 else (4 if n <= 15 else 2.5)
    columnas = [[axA.plot([], [], color=AZUL, lw=2.4, zorder=4)[0] for _ in range(3)]
                for _ in range(n)]
    losas = [axA.plot([], [], color=AZUL_OSCURO, lw=lw_losa, solid_capstyle="butt", zorder=5)[0]
             for _ in range(n)]
    masas, = axA.plot([], [], ls="none", marker="o", ms=8 if n <= 8 else 5, mfc=NARANJA,
                      mec="white", mew=1.0, zorder=6)
    texto = axA.text(0.02, 0.99, "", transform=axA.transAxes, fontsize=9, color=OSCURO,
                     va="top", ha="left", family="monospace",
                     bbox=dict(boxstyle="square,pad=0.4", fc="white", ec=CUADRICULA, lw=0.8))
    axA.set_xlim(-0.75 * ancho, 1.75 * ancho)
    axA.set_ylim(-0.30 * hn, hn * 1.32)
    axA.axis("off")
    nombre = "no lineal" if modelo == "no_lineal" else "lineal"
    axA.set_title(f"Edificio · análisis {nombre}  (deformación × {escala:,.0f} · suelo × "
                  f"{escala_suelo:,.0f})", fontsize=11)
    if mu_t is not None:
        marcas = [Line2D([], [], color=c, lw=3, label=e) for _, c, e in COLORES_DUCTILIDAD]
        axA.legend(handles=marcas, loc="upper right", ncol=1, fontsize=8, handlelength=1.4,
                   title="Columnas: ductilidad μ", title_fontsize=8, frameon=True,
                   facecolor="white", edgecolor=CUADRICULA, framealpha=1.0)

    # --- acelerograma con el avance del tiempo ---
    axB.plot(t, ag, color="#D0D0D0", lw=0.5, zorder=2)
    traza_ag, = axB.plot([], [], color=GRIS, lw=0.6, zorder=3)
    punto_ag, = axB.plot([], [], ls="none", marker="o", ms=6, mfc=OSCURO, mec="white", mew=1.0, zorder=5)
    cursor_b = axB.axvline(0, color=OSCURO, lw=0.9, zorder=4)
    ejes_excel(axB, "y")
    tope = np.abs(ag).max() * 1.2
    axB.set_ylim(-tope, tope)
    axB.set_ylabel("ag (cm/s²)")
    axB.set_title(f"Aceleración del suelo · {th['sismo']['componente']}"
                  f"{' escalada' if th['sismo']['escalado'] else ''}", fontsize=11)

    # --- desplazamiento de la azotea ---
    trazas = {}
    for clave, color in (("lineal", NARANJA_OSCURO), ("no_lineal", AZUL)):
        ur = th[clave]["u"][:, -1] * 100
        axC.plot(t, ur, color=color, lw=0.6, alpha=0.25, zorder=2)
        traza, = axC.plot([], [], color=color, lw=1.1, zorder=3,
                          label="Lineal" if clave == "lineal" else "No lineal")
        punto, = axC.plot([], [], ls="none", marker="o", ms=6, mfc=color, mec="white", mew=1.0, zorder=5)
        trazas[clave] = (ur, traza, punto)
    cursor_c = axC.axvline(0, color=OSCURO, lw=0.9, zorder=4)
    ejes_excel(axC, "y")
    lim = max(np.abs(v[0]).max() for v in trazas.values()) * 1.25
    axC.set_ylim(-lim, lim)
    axC.set_xlim(0, t[-1])
    axC.set_xlabel("Tiempo (s)")
    axC.set_ylabel("u azotea (cm)")
    axC.set_title("Desplazamiento de la azotea", fontsize=11)
    axC.legend(loc="upper right", ncol=2, fontsize=8.5)

    def actualizar(i):
        i = int(np.clip(i, 0, len(t) - 1))
        g = escala_suelo * ug[i]                        # corrimiento del suelo en el dibujo
        x = g + np.concatenate(([0.0], escala * u[i]))  # la base se mueve con el suelo
        terreno.set_data([-1.5 * ancho + g, 2.5 * ancho + g], [0.0, 0.0])
        rayas.set_segments([[(xr + g, 0.0), (xr + g - 0.05 * ancho, -prof)] for xr in x_rayas])
        linea_ug.set_data([vano, vano + g], [y_marca, y_marca])
        marca_ug.set_data([vano + g], [y_marca])
        for c, xc in enumerate((0, vano, ancho)):
            referencias[c].set_data([xc + g, xc + g], [0.0, hn])
        for k in range(1, n + 1):
            color = color_ductilidad(mu_t[i, k - 1]) if mu_t is not None else AZUL
            for c, xc in enumerate((0, vano, ancho)):
                xs, ys = curva_columna(xc + x[k - 1], alturas[k - 1], xc + x[k], alturas[k])
                columnas[k - 1][c].set_data(xs, ys)
                columnas[k - 1][c].set_color(color)
            losas[k - 1].set_data([x[k] - 0.06 * ancho, x[k] + 1.06 * ancho], [alturas[k]] * 2)
        masas.set_data(x[1:] + vano, alturas[1:])
        texto.set_text(f"t      = {t[i]:7.2f} s\nag     = {ag[i]:+7.1f} cm/s²\n"
                       f"ug     = {ug[i] * 100:+7.1f} cm  (suelo)\n"
                       f"u azot = {u[i, -1] * 100:+7.2f} cm  (relativo)")
        traza_ag.set_data(t[:i + 1], ag[:i + 1])
        punto_ag.set_data([t[i]], [ag[i]])
        cursor_b.set_xdata([t[i], t[i]])
        cursor_c.set_xdata([t[i], t[i]])
        for ur, traza, punto in trazas.values():
            traza.set_data(t[:i + 1], ur[:i + 1])
            punto.set_data([t[i]], [ur[i]])

    actualizar(0)
    return actualizar


def exportar_gif_th(th, ruta, modelo="no_lineal", t_ini=None, duracion=60.0, rapidez=4.0, fps=12):
    """
    Guarda la animación del edificio durante la parte fuerte del sismo como GIF.
    Por defecto: 60 s del registro desde poco antes del 5 % de la intensidad de Arias,
    reproducidos 4 veces más rápido (15 s de GIF).
    """
    d = th["sismo"]["proc"][th["sismo"]["componente"]]
    t = th["t"]
    if t_ini is None:
        t_ini = max(0.0, d["t5"] - 3.0)
    t_fin = min(t[-1], t_ini + duracion)
    instantes = np.arange(t_ini, t_fin, rapidez / fps)
    fig = Figure(figsize=(10.5, 5.4), dpi=80)
    lienzo = FigureCanvasAgg(fig)
    actualizar = preparar_animacion_th(fig, th, modelo)
    fig.subplots_adjust(left=0.03, right=0.98, top=0.90, bottom=0.11)
    fig.suptitle(f"{th['sismo']['reg']['evento']} · {th['sismo']['reg']['codigo']} · "
                 f"respuesta del edificio de {th['n_pisos']} pisos (OpenSeesPy)",
                 fontsize=12, color=TEXTO)
    cuadros = []
    for ti in instantes:
        actualizar(int(round(ti / th["dt"])))
        lienzo.draw()
        cuadros.append(Image.fromarray(np.asarray(lienzo.buffer_rgba())).convert("RGB"))
    paleta = cuadros[len(cuadros) // 3].quantize(colors=96, method=Image.Quantize.FASTOCTREE)
    cuadros = [c.quantize(palette=paleta, dither=Image.Dither.NONE) for c in cuadros]
    cuadros[0].save(ruta, save_all=True, append_images=cuadros[1:], duration=int(1000 / fps),
                    loop=0, optimize=True)
    return len(cuadros)


# ---------------------------------------------------------------------------
# Figuras para el reporte
# ---------------------------------------------------------------------------
# (archivo, título, función, tamaño, datos que recibe: "sismo" o "th")
FIGURAS_TH = [
    ("th1_acelerogramas", "Acelerogramas del registro", grafico_acelerograma, (12.0, 6.4), "sismo"),
    ("th2_espectro_fourier", "Espectro de Fourier", grafico_fourier, (10.0, 5.6), "sismo"),
    ("th3_espectros_respuesta", "Espectros de respuesta y E.030-2026", grafico_espectros, (10.5, 6.0), "sismo"),
    ("th4_desplazamiento_azotea", "Desplazamiento de la azotea", grafico_desplazamiento_azotea, (12.0, 5.4), "th"),
    ("th5_histeresis", "Lazo histerético del entrepiso más exigido", grafico_histeresis, (9.0, 6.4), "th"),
    ("th6_derivas", "Derivas máximas de entrepiso", grafico_derivas_th, (9.5, 6.4), "th"),
    ("th7_cortantes", "Cortantes máximas por entrepiso", grafico_cortantes_th, (9.5, 6.4), "th"),
    ("th8_modelo_opensees", "Modelo de OpenSees y ley bilineal", grafico_modelo_th, (7.5, 8.0), "th"),
]


def guardar_figuras_th(th, carpeta, dpi=170):
    """Guarda las figuras del análisis tiempo-historia en PNG y devuelve sus rutas."""
    rutas = {}
    for nombre, _, funcion, tamano, fuente in FIGURAS_TH:
        fig = Figure(figsize=tamano, layout="constrained")
        FigureCanvasAgg(fig)
        funcion(fig, th["sismo"] if fuente == "sismo" else th)
        ruta = os.path.join(carpeta, nombre + ".png")
        fig.savefig(ruta, dpi=dpi)
        rutas[nombre] = ruta
    return rutas
