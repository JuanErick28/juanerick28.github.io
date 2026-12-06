"""
Gráficos del análisis con el formato de los gráficos de Excel.

Cada función recibe una figura de matplotlib y el diccionario de resultados,
limpia la figura y la vuelve a dibujar. La misma función sirve para los lienzos
de la ventana y para las imágenes que se guardan en el reporte.
"""
import os

import matplotlib as mpl
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from matplotlib.transforms import ScaledTranslation
from PIL import Image

from . import analisis_sismico as sis

# Colores del tema de Office, los mismos de las series de Excel
AZUL, NARANJA, GRIS, DORADO, CELESTE, VERDE = (
    "#4472C4", "#ED7D31", "#A5A5A5", "#FFC000", "#5B9BD5", "#70AD47")
SERIES = [AZUL, NARANJA, GRIS, DORADO, CELESTE, VERDE]
AZUL_OSCURO = "#2F5597"
ROJO = "#C00000"
TEXTO = "#595959"
OSCURO = "#404040"
CUADRICULA = "#D9D9D9"
CONCRETO = "#D9D9D9"
MARCAS = ["o", "s", "^", "D", "v", "P"]

mpl.rcParams.update({
    "font.family": ["Calibri", "Segoe UI", "DejaVu Sans"],
    "font.size": 10, "text.color": OSCURO,
    "axes.titlesize": 13, "axes.titleweight": "normal", "axes.titlecolor": TEXTO,
    "axes.titlepad": 10, "axes.labelsize": 10, "axes.labelcolor": TEXTO,
    "axes.labelweight": "bold", "axes.edgecolor": CUADRICULA, "axes.linewidth": 0.8,
    "axes.facecolor": "white", "figure.facecolor": "white", "savefig.facecolor": "white",
    "axes.grid": True, "grid.color": CUADRICULA, "grid.linestyle": "-", "grid.linewidth": 0.75,
    "axes.axisbelow": True, "xtick.color": TEXTO, "ytick.color": TEXTO,
    "xtick.labelsize": 9, "ytick.labelsize": 9, "xtick.major.size": 0, "ytick.major.size": 0,
    "xtick.major.pad": 6, "ytick.major.pad": 6,
    "legend.frameon": False, "legend.fontsize": 9, "legend.labelcolor": TEXTO,
    "lines.linewidth": 2.25, "lines.markersize": 6,
})


def color_serie(j):
    return SERIES[j % len(SERIES)]


def rampa_azul(n):
    """Tonos de azul del piso 1 (claro) al último piso (oscuro)."""
    mapa = LinearSegmentedColormap.from_list("azules", ["#9DC3E6", "#4472C4", "#1F3864"])
    return [mapa(k / max(n - 1, 1)) for k in range(n)]


def ejes_excel(ax, cuadricula="y"):
    """Formato de Excel: cuadrícula gris clara y solo la línea del eje de categorías."""
    ax.grid(False)
    ax.grid(True, axis=cuadricula, color=CUADRICULA, linewidth=0.75)
    ax.set_axisbelow(True)
    for lado in ax.spines.values():
        lado.set_visible(False)
    eje = ax.spines["bottom"] if cuadricula == "y" else ax.spines["left"]
    eje.set_visible(True)
    eje.set_color(CUADRICULA)
    ax.tick_params(length=0, colors=TEXTO)


def leyenda_abajo(fig, ncol_max):
    """Leyenda centrada debajo del gráfico; usa menos columnas si no entra a lo ancho."""
    elementos, etiquetas = [], []
    for ax in fig.axes:
        h, e = ax.get_legend_handles_labels()
        elementos += h
        etiquetas += e
    if not etiquetas:
        return
    ancho = fig.get_figwidth() * 72 * 0.92
    por_entrada = max(len(e) for e in etiquetas) * 9 * 0.5 + 38
    ncol = int(max(1, min(ncol_max, ancho // por_entrada)))
    fig.legend(elementos, etiquetas, loc="outside lower center", ncol=ncol, frameon=False,
               fontsize=9, handlelength=1.8, columnspacing=1.6)


def etiqueta(ax, x, y, texto, fs=9, dx=4, dy=0, color=OSCURO):
    """Etiqueta de datos al final de una barra o junto a un punto."""
    ax.annotate(texto, (x, y), xytext=(dx if x >= 0 else -dx, dy), textcoords="offset points",
                ha="left" if x >= 0 else "right", va="center", fontsize=fs, color=color)


def tam_etiqueta(n_pisos):
    if n_pisos <= 6:
        return 9
    if n_pisos <= 12:
        return 8
    return 7


def nombres_pisos(n):
    return [f"Piso {n - i}" for i in range(n)]


def posiciones_pisos(n):
    """Posición vertical de cada fila (del último piso, arriba, al primero, abajo)."""
    return np.arange(n)[::-1]


def mensaje_vacio(fig, texto):
    """Lienzo vacío antes de calcular."""
    fig.clear()
    ax = fig.add_subplot(111)
    ax.axis("off")
    ax.text(0.5, 0.53, "Sin resultados", ha="center", va="center", fontsize=13,
            color="#A6A6A6", transform=ax.transAxes)
    ax.text(0.5, 0.44, texto, ha="center", va="center", fontsize=9.5,
            color="#A6A6A6", transform=ax.transAxes)


# ---------------------------------------------------------------------------
# Dibujo del edificio como pórtico
# ---------------------------------------------------------------------------
def curva_columna(x0, y0, x1, y1, puntos=14):
    """Forma de una columna con giro impedido en sus dos extremos (doble curvatura)."""
    s = np.linspace(0, 1, puntos)
    forma = 3 * s ** 2 - 2 * s ** 3
    return x0 + (x1 - x0) * forma, y0 + (y1 - y0) * s


def base_empotrada(ax, x0, x1, alto, color="#7F7F7F"):
    """Línea de terreno con rayado de empotramiento."""
    ax.plot([x0, x1], [0, 0], color=color, lw=1.4, zorder=2, solid_capstyle="butt")
    for x in np.linspace(x0, x1, 16)[:-1]:
        ax.plot([x, x + (x1 - x0) / 22], [0, -alto], color=color, lw=0.8, zorder=2)


def dibujar_edificio(ax, n, h, vano, masas_visibles=True):
    """Pórtico de dos vanos: columnas, losas y una masa concentrada en cada nivel."""
    ancho = 2 * vano
    alturas = np.arange(n + 1) * h
    for k in range(1, n + 1):
        for xc in (0, vano, ancho):
            ax.plot([xc, xc], [alturas[k - 1], alturas[k]], color="#595959", lw=2.2,
                    zorder=3, solid_capstyle="butt")
        ax.add_patch(Rectangle((-0.06 * ancho, alturas[k] - 0.055 * h), 1.12 * ancho, 0.11 * h,
                               fc=CONCRETO, ec="#7F7F7F", lw=0.8, zorder=4))
    if masas_visibles:
        ax.plot(np.full(n, vano), alturas[1:], ls="none", marker="o",
                ms=11 if n <= 8 else (8 if n <= 15 else 5),
                mfc=AZUL, mec="white", mew=1.3, zorder=5)
    base_empotrada(ax, -0.18 * ancho, 1.18 * ancho, 0.07 * h * min(n, 8) / 5)
    return alturas, ancho


def grafico_modelo(fig, masas, h_piso):
    """Modelo de masas concentradas que se muestra en la pestaña de datos."""
    fig.clear()
    ax = fig.add_subplot(111)
    n = len(masas)
    h, vano = h_piso, 1.5 * h_piso
    alturas, ancho = dibujar_edificio(ax, n, h, vano)
    paso = 1 if n <= 12 else 2
    fs = tam_etiqueta(n) + 0.5

    for k in range(1, n + 1, paso):
        m = masas[n - k]
        texto = "m = ?" if np.isnan(m) else f"m{k} = {m:.2f}"
        ax.text(1.18 * ancho, alturas[k], texto, fontsize=fs, va="center", ha="left",
                color=ROJO if np.isnan(m) else OSCURO)

    # cotas de los entrepisos
    xc = -0.30 * ancho
    for k in range(n + 1):
        ax.plot([-0.07 * ancho, xc - 0.03 * ancho], [alturas[k]] * 2, color="#A6A6A6", lw=0.6)
    ax.plot([xc, xc], [0, alturas[-1]], color="#7F7F7F", lw=0.8)
    for k in range(n + 1):
        ax.plot([xc - 0.025 * ancho, xc + 0.025 * ancho],
                [alturas[k] - 0.06 * h, alturas[k] + 0.06 * h], color="#595959", lw=1.0)
    for k in range(1, n + 1, paso):
        ax.text(xc - 0.05 * ancho, (alturas[k - 1] + alturas[k]) / 2, f"{h:.2f}", rotation=90,
                ha="right", va="center", fontsize=fs - 0.5, color=TEXTO)

    ax.text(0.5 * ancho, -0.55 * h, "Masas en t·s²/m  ·  cotas en m", ha="center", va="top",
            fontsize=8.5, color=TEXTO)
    ax.set_xlim(-0.55 * ancho, 1.75 * ancho)
    ax.set_ylim(-0.95 * h, alturas[-1] + 0.45 * h)
    ax.axis("off")
    ax.set_title("Modelo de masas concentradas")


def fuerzas_reales(ax, res):
    """Pórtico con las fuerzas sísmicas reales aplicadas en cada nivel."""
    n, h = res["n_pisos"], res["h_piso"]
    vano = 1.5 * h
    alturas, ancho = dibujar_edificio(ax, n, h, vano)
    F = res["F_real"]
    Fmx = np.abs(F).max()
    largo_max = 1.05 * ancho
    fs = tam_etiqueta(n) + 0.5
    for k in range(1, n + 1):
        f = F[n - k]
        largo = largo_max * abs(f) / Fmx
        x_fin = -0.09 * ancho
        ax.annotate("", xy=(x_fin, alturas[k]), xytext=(x_fin - largo, alturas[k]),
                    arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.7",
                                    color=ROJO, lw=2.0, shrinkA=0, shrinkB=0), zorder=6)
        ax.text(x_fin - 0.03 * ancho, alturas[k] + 0.16 * h, f"F{k} = {f:,.2f} tonf",
                fontsize=fs, ha="right", va="bottom", color=OSCURO)
    ax.set_xlim(-1.35 * ancho, 1.3 * ancho)
    ax.set_ylim(-0.5 * h, alturas[-1] + 0.6 * h)
    ax.axis("off")
    ax.set_title("Fuerzas sísmicas reales por nivel")


# ---------------------------------------------------------------------------
# Gráficos de resultados
# ---------------------------------------------------------------------------
def grafico_espectro(fig, res):
    """Espectro de diseño con los periodos de cada modo."""
    fig.clear()
    ax = fig.add_subplot(111)
    p = res["param"]
    t_max = max(3.0, 1.15 * res["periodos"].max(), 1.2 * p["TL"])
    T = np.linspace(0.005, t_max, 700)
    Sa = sis.pseudo_aceleracion(sis.factor_amplificacion(T, p["Tp"], p["TL"]),
                                p["Z"], p["U"], p["S"], res["R"], res["g"])
    smax = Sa.max()

    ax.plot(T, Sa, color=AZUL, lw=2.25, label="Espectro de diseño", zorder=3)
    for valor, nombre in ((p["Tp"], "Tp"), (p["TL"], "TL")):
        ax.plot([valor, valor], [0, smax * 1.12], color=GRIS, lw=1.2, ls=(0, (4, 3)), zorder=2)
        ax.text(valor, smax * 1.14, f"{nombre} = {valor:g} s", ha="center", va="bottom",
                fontsize=9, color=TEXTO)
    for j, (t, sa) in enumerate(zip(res["periodos"], res["Sa"])):
        c = color_serie(j + 1)
        ax.plot([t, t], [0, sa], color=c, lw=1.0, ls=(0, (2, 2)), zorder=3)
        ax.plot(t, sa, ls="none", marker=MARCAS[j % 6], ms=7.5, color=c, mec="white", mew=1.0,
                zorder=5, label=f"Modo {j + 1} (T = {t:.3f} s)")

    ejes_excel(ax, "y")
    ax.set_xlim(0, t_max)
    ax.set_ylim(0, smax * 1.28)
    ax.set_xlabel("Periodo T (s)")
    ax.set_ylabel("Sa (m/s²)")
    ax.set_title(f"Espectro de diseño  (Z = {p['Z']:.2f}, U = {p['U']:.2f}, "
                 f"S = {p['S']:.2f}, R = {res['R']:g})")
    leyenda_abajo(fig, min(res["n_modos"] + 1, 4))


def grafico_formas_modo(fig, res, separado=False):
    """Formas de modo como gráfico de dispersión con líneas y marcadores."""
    fig.clear()
    n, h = res["n_pisos"], res["h_piso"]
    alturas = np.arange(n + 1) * h
    phi = res["phi"]
    limite = np.abs(phi).max() * 1.3
    paso = 1 if n <= 12 else 2

    if not separado:
        ax = fig.add_subplot(111)
        ax.axvline(0, color=GRIS, lw=1.0, zorder=2)
        for j in range(res["n_modos"]):
            forma = np.concatenate(([0.0], phi[::-1, j]))
            ax.plot(forma, alturas, color=color_serie(j), lw=2.0, marker=MARCAS[j % 6], ms=5.5,
                    mec="white", mew=0.8, zorder=4,
                    label=f"Modo {j + 1} ({res['pct_masa'][j]:.1f} % de masa)")
        ejes_excel(ax, "y")
        ax.set_xlim(-limite, limite)
        ax.set_ylim(0, alturas[-1] + 0.3 * h)
        ax.set_yticks(alturas[::paso])
        ax.set_xlabel("Amplitud modal X")
        ax.set_ylabel("Altura (m)")
        ax.set_title("Formas de modo")
        leyenda_abajo(fig, min(res["n_modos"], 3))
        return

    ejes = fig.subplots(1, res["n_modos"], sharey=True, squeeze=False)[0]
    for j, ax in enumerate(ejes):
        c = color_serie(j)
        forma = np.concatenate(([0.0], phi[::-1, j]))
        ax.axvline(0, color=GRIS, lw=1.0, zorder=2)
        ax.plot(forma, alturas, color=c, lw=2.25, marker="o", ms=6, mec="white", mew=1.0, zorder=4)
        if n <= 12:
            for k in range(1, n + 1):
                etiqueta(ax, forma[k], alturas[k], f"{forma[k]:+.4f}", fs=8, dx=6)
        ejes_excel(ax, "y")
        ax.set_xlim(-limite * 1.25, limite * 1.25)
        ax.set_ylim(0, alturas[-1] + 0.4 * h)
        ax.set_yticks(alturas[::paso])
        ax.set_xlabel("Amplitud modal X")
        ax.set_title(f"Modo {j + 1}\nT = {res['periodos'][j]:.3f} s  ·  "
                     f"{res['pct_masa'][j]:.2f} % de masa", fontsize=11.5)
    ejes[0].set_ylabel("Altura (m)")


def grafico_cortantes_modo(fig, res, etiquetas=False):
    """Barras agrupadas con la cortante de cada piso en cada modo."""
    fig.clear()
    ax = fig.add_subplot(111)
    n, m = res["n_pisos"], res["n_modos"]
    V = res["V_modal"]
    y = posiciones_pisos(n)
    alto = 0.78 / m
    for j in range(m):
        desfase = ((m - 1) / 2 - j) * alto
        ax.barh(y + desfase, V[:, j], height=alto * 0.9, color=color_serie(j), zorder=3,
                label=f"Modo {j + 1}")
        if etiquetas and n <= 10:
            for i in range(n):
                etiqueta(ax, V[i, j], y[i] + desfase, f"{V[i, j]:.2f}", fs=7.5, dx=3)
    ax.axvline(0, color="#7F7F7F", lw=0.9, zorder=4)
    ejes_excel(ax, "x")
    vmin, vmax = min(V.min(), 0), V.max()
    ax.set_xlim(vmin - 0.12 * (vmax - vmin), vmax + 0.16 * (vmax - vmin))
    ax.set_yticks(y)
    ax.set_yticklabels(nombres_pisos(n))
    ax.set_ylim(-0.6, n - 0.4)
    ax.set_xlabel("Fuerza cortante (tonf)")
    ax.set_title("Cortante por piso en cada modo")
    leyenda_abajo(fig, m)


def barras_cortante_real(ax, res, fs=9):
    n = res["n_pisos"]
    V = res["V_real"]
    y = posiciones_pisos(n)
    ax.barh(y, V, height=0.62, color=AZUL, zorder=3)
    paso = 1 if n <= 15 else 2
    for i in range(0, n, paso):
        etiqueta(ax, V[i], y[i], f"{V[i]:,.2f}", fs=fs)
    ejes_excel(ax, "x")
    ax.set_xlim(0, V.max() * 1.2)
    ax.set_yticks(y[::paso])
    ax.set_yticklabels(nombres_pisos(n)[::paso])
    ax.set_ylim(-0.6, n - 0.4)
    ax.set_xlabel("Vreal (tonf)")


def grafico_cortante_real(fig, res, completo=False):
    """Cortante real por piso. Con completo=True agrega las fuerzas por nivel."""
    fig.clear()
    if completo:
        ax1, ax = fig.subplots(1, 2, gridspec_kw={"width_ratios": [1, 1.25]})
        fuerzas_reales(ax1, res)
    else:
        ax = fig.add_subplot(111)
    barras_cortante_real(ax, res, fs=tam_etiqueta(res["n_pisos"]))
    ax.set_title("Cortante real por piso (tonf)")


def grafico_combinaciones(fig, res):
    """Combinación de las respuestas modales y cortante real (reporte)."""
    fig.clear()
    ax1, ax2 = fig.subplots(1, 2)
    n = res["n_pisos"]
    y = posiciones_pisos(n)
    series = [("Suma de valores absolutos", res["V_sum_abs"], GRIS),
              ("Raíz de la suma de cuadrados", res["V_rcsc"], NARANJA),
              ("0.25 · Σ|V| + 0.75 · √ΣV²", res["V_rnc_h"], AZUL)]
    alto = 0.78 / 3
    for j, (nombre, valores, color) in enumerate(series):
        ax1.barh(y + (1 - j) * alto, valores, height=alto * 0.9, color=color, zorder=3,
                 label=nombre)
    ejes_excel(ax1, "x")
    ax1.set_xlim(0, res["V_sum_abs"].max() * 1.12)
    ax1.set_yticks(y)
    ax1.set_yticklabels(nombres_pisos(n))
    ax1.set_ylim(-0.6, n - 0.4)
    ax1.set_xlabel("Fuerza cortante (tonf)")
    ax1.set_title("Combinación modal (tonf)")
    barras_cortante_real(ax2, res, fs=tam_etiqueta(n))
    ax2.set_title("Cortante real Vreal = 0.75·R·Vrnc_h (tonf)" if res["regular"]
                  else "Cortante real Vreal = 0.85·R·Vrnc_h (tonf)")
    leyenda_abajo(fig, 3)


def grafico_derivas(fig, res):
    """Desplazamientos laterales y derivas de entrepiso con el límite de la norma."""
    fig.clear()
    ax1, ax2 = fig.subplots(1, 2)
    n, h = res["n_pisos"], res["h_piso"]
    fs = tam_etiqueta(n)
    paso = 1 if n <= 12 else 2

    alturas = np.arange(n + 1) * h
    u = np.concatenate(([0.0], res["u_real"][::-1] * 100))
    ax1.plot(u, alturas, color=AZUL, lw=2.25, marker="o", ms=6, mec="white", mew=1.0, zorder=4)
    for k in range(1, n + 1, paso):
        etiqueta(ax1, u[k], alturas[k], f"{u[k]:.2f}", fs=fs, dx=7)
    ejes_excel(ax1, "y")
    ax1.set_xlim(0, u.max() * 1.3)
    ax1.set_ylim(0, alturas[-1] + 0.3 * h)
    ax1.set_yticks(alturas[::paso])
    ax1.set_xlabel("Desplazamiento lateral (cm)")
    ax1.set_ylabel("Altura (m)")
    ax1.set_title("Desplazamientos laterales")

    d = res["deriva"]
    lim = res["deriva_lim"]
    y = posiciones_pisos(n)
    colores = [AZUL if x <= lim else ROJO for x in d]
    ax2.barh(y, d, height=0.62, color=colores, zorder=3)
    tope = max(lim, d.max()) * 1.3
    ax2.plot([lim, lim], [-0.6, n - 0.4], color=ROJO, lw=1.6, ls=(0, (5, 3)), zorder=4)
    ax2.text(lim, n - 0.45, f" Límite {lim:g}", color=ROJO, fontsize=9, ha="left", va="bottom")
    for i in range(0, n, paso):
        etiqueta(ax2, d[i], y[i], f"{d[i]:.5f}", fs=fs)
    ejes_excel(ax2, "x")
    ax2.set_xlim(0, tope)
    ax2.set_yticks(y[::paso])
    ax2.set_yticklabels(nombres_pisos(n)[::paso])
    ax2.set_ylim(-0.6, n + 0.2)
    ax2.set_xlabel("Deriva de entrepiso  Δ / h")
    ax2.set_title("Derivas de entrepiso")


# ---------------------------------------------------------------------------
# Animación de los modos
# ---------------------------------------------------------------------------
def preparar_animacion(fig, res, j):
    """
    Dibuja la escena del modo j (pórtico deformado + desplazamiento de cada piso en
    el tiempo) y devuelve una función actualizar(fase), con fase de 0 a 1 en un periodo.
    """
    fig.clear()
    n, h = res["n_pisos"], res["h_piso"]
    Tj, wj = res["periodos"][j], res["W"][j]
    u_pisos = res["u_modal"][::-1, j]
    vano = 1.5 * h
    ancho = 2 * vano
    escala = 0.30 * ancho / np.abs(u_pisos).max()
    alturas = np.arange(n + 1) * h
    hn = alturas[-1]
    colores = rampa_azul(n)

    axA, axB = fig.subplots(1, 2, gridspec_kw={"width_ratios": [1, 1.45]})
    fig.suptitle(f"Modo {j + 1}   ·   T = {Tj:.3f} s   ·   ω = {wj:.2f} rad/s   ·   "
                 f"Γ = {res['gamma'][j]:+.3f}   ·   {res['pct_masa'][j]:.2f} % de masa",
                 fontsize=12.5, color=TEXTO)

    # pórtico sin deformar
    for k in range(1, n + 1):
        for xc in (0, vano, ancho):
            axA.plot([xc, xc], [alturas[k - 1], alturas[k]], color="#C9C9C9", lw=1.0,
                     ls=(0, (3, 2)), zorder=2)
        axA.plot([-0.06 * ancho, 1.06 * ancho], [alturas[k]] * 2, color="#C9C9C9", lw=1.0,
                 ls=(0, (3, 2)), zorder=2)
    base_empotrada(axA, -0.4 * ancho, 1.4 * ancho, 0.035 * hn)

    lw_losa = 6 if n <= 8 else (4 if n <= 15 else 2.5)
    columnas = [[axA.plot([], [], color=AZUL, lw=2.0, zorder=4)[0] for _ in range(3)]
                for _ in range(n)]
    losas = [axA.plot([], [], color=AZUL_OSCURO, lw=lw_losa, solid_capstyle="butt", zorder=5)[0]
             for _ in range(n)]
    masas, = axA.plot([], [], ls="none", marker="o", ms=8 if n <= 8 else 5, mfc=NARANJA,
                      mec="white", mew=1.0, zorder=6)
    texto_t = axA.text(0.02, 0.98, "", transform=axA.transAxes, fontsize=9, color=TEXTO,
                       va="top", ha="left",
                       bbox=dict(boxstyle="square,pad=0.35", fc="white", ec=CUADRICULA, lw=0.8))
    paso = 1 if n <= 12 else 2
    axA.set_yticks(alturas[1::paso])
    axA.set_yticklabels([f"Piso {k}" for k in range(1, n + 1, paso)])
    axA.set_xticks([])
    axA.grid(False)
    for lado in axA.spines.values():
        lado.set_visible(False)
    axA.tick_params(length=0)
    axA.set_xlim(-0.45 * ancho, 1.45 * ancho)
    axA.set_ylim(-0.08 * hn, hn * 1.17)
    axA.set_title(f"Deformada  (escala ×{escala:,.0f})", fontsize=11.5)

    t_curva = np.linspace(0, Tj, 300)
    for i in range(n):
        nombre = f"Piso {i + 1}" if (n <= 6 or i in (0, n - 1)) else None
        axB.plot(t_curva, u_pisos[i] * np.cos(wj * t_curva) * 1000, color=colores[i], lw=1.8,
                 label=nombre, zorder=3)
    puntos = axB.scatter(np.zeros(n), u_pisos * 1000, s=28, c=colores, edgecolors="white",
                         linewidths=0.8, zorder=6)
    linea_t = axB.axvline(0, color=TEXTO, lw=1.0, ls=(0, (4, 3)), zorder=5)
    ejes_excel(axB, "y")
    axB.axhline(0, color=GRIS, lw=0.9, zorder=2)
    lim_y = np.abs(u_pisos).max() * 1000 * 1.25
    axB.set_xlim(0, Tj)
    axB.set_ylim(-lim_y, lim_y)
    axB.set_xlabel("Tiempo (s)")
    axB.set_ylabel("Desplazamiento (mm)")
    axB.set_title("Desplazamiento de cada piso en el tiempo", fontsize=11.5)
    # la leyenda va 36 puntos debajo del eje, sin importar el tamaño del lienzo
    debajo = axB.transAxes + ScaledTranslation(0, -36 / 72, fig.dpi_scale_trans)
    axB.legend(loc="upper center", bbox_to_anchor=(0.5, 0), bbox_transform=debajo,
               ncol=min(n, 6), fontsize=8.5, handlelength=1.6, columnspacing=1.2)

    def actualizar(fase):
        t = (fase % 1.0) * Tj
        u = np.concatenate(([0.0], escala * u_pisos * np.cos(wj * t)))
        for k in range(1, n + 1):
            for c, xc in enumerate((0, vano, ancho)):
                x, yy = curva_columna(xc + u[k - 1], alturas[k - 1], xc + u[k], alturas[k])
                columnas[k - 1][c].set_data(x, yy)
            losas[k - 1].set_data([u[k] - 0.06 * ancho, u[k] + 1.06 * ancho], [alturas[k]] * 2)
        masas.set_data(u[1:] + vano, alturas[1:])
        puntos.set_offsets(np.column_stack([np.full(n, t), u_pisos * np.cos(wj * t) * 1000]))
        linea_t.set_xdata([t, t])
        texto_t.set_text(f"t = {t:.3f} s  ({t / Tj:.2f} T)")
        return [masas, puntos, linea_t, texto_t] + losas + [c for fila in columnas for c in fila]

    actualizar(0.0)
    return actualizar


def ajustar_animacion(fig):
    """Acomoda los ejes de la animación dejando espacio para el título."""
    fig.tight_layout(rect=[0, 0, 1, 0.94])


def exportar_gif(res, j, ruta, n_cuadros=24, fps=12):
    """Guarda la animación del modo j como GIF, armándolo cuadro por cuadro con Pillow."""
    fig = Figure(figsize=(10.0, 5.0), dpi=85)
    lienzo = FigureCanvasAgg(fig)
    actualizar = preparar_animacion(fig, res, j)
    ajustar_animacion(fig)
    cuadros = []
    for k in range(n_cuadros):
        actualizar(k / n_cuadros)
        lienzo.draw()
        cuadros.append(Image.fromarray(np.asarray(lienzo.buffer_rgba())).convert("RGB"))
    # una sola paleta para todos los cuadros: mucho más rápido que cuantizar cada uno
    paleta = cuadros[0].quantize(colors=128, method=Image.Quantize.FASTOCTREE)
    cuadros = [c.quantize(palette=paleta, dither=Image.Dither.NONE) for c in cuadros]
    cuadros[0].save(ruta, save_all=True, append_images=cuadros[1:],
                    duration=int(1000 / fps), loop=0)


# ---------------------------------------------------------------------------
# Figuras para el reporte
# ---------------------------------------------------------------------------
FIGURAS_REPORTE = [
    ("figura1_espectro", "Espectro de diseño", grafico_espectro, (10.0, 5.6), {}),
    ("figura2_formas_modales", "Formas de modo", grafico_formas_modo, (11.0, 5.8),
     {"separado": True}),
    ("figura3_cortantes_por_modo", "Cortantes por modo", grafico_cortantes_modo, (10.0, 6.0),
     {"etiquetas": True}),
    ("figura4_combinaciones", "Combinación modal", grafico_combinaciones, (12.0, 6.0), {}),
    ("figura5_cortante_real", "Cortante real", grafico_cortante_real, (12.0, 6.2),
     {"completo": True}),
    ("figura6_derivas", "Desplazamientos y derivas", grafico_derivas, (11.5, 5.6), {}),
]


def guardar_figuras(res, carpeta, dpi=170):
    """Guarda todas las figuras del reporte en PNG y devuelve sus rutas."""
    rutas = {}
    for nombre, _, funcion, tamano, opciones in FIGURAS_REPORTE:
        fig = Figure(figsize=tamano, layout="constrained")
        FigureCanvasAgg(fig)
        funcion(fig, res, **opciones)
        ruta = os.path.join(carpeta, nombre + ".png")
        fig.savefig(ruta, dpi=dpi)
        rutas[nombre] = ruta
    return rutas
