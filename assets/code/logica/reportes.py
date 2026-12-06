"""
Exportación de resultados: reporte en Excel, reporte en PDF, figuras en PNG
y animaciones de los modos en GIF. También el reporte del análisis
tiempo-historia (Excel, PDF, figuras y la animación del edificio durante el sismo).
"""
import os
import shutil
from datetime import datetime

import matplotlib.image as mpimg
import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.drawing.image import Image as ImagenExcel
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import analisis_sismico as sis
from . import graficos, graficos_th

AUTOR = "Juan Erick Castro Cornejo"
CURSO = "Python + IA para Programación — Entregable N° 2"

# Colores del estilo de tabla de Excel (tema Office)
AZUL, AZUL_OSCURO, AZUL_CLARO = "4472C4", "1F3864", "D9E1F2"
NARANJA_CLARO, NARANJA_OSCURO = "FCE4D6", "833C0B"
ESTADOS_EXCEL = {"CUMPLE": ("C6EFCE", "006100"), "NO CUMPLE": ("FFC7CE", "9C0006"),
                 "SE ESCALA": ("FFEB9C", "9C5700"), "REVISAR": ("FFEB9C", "9C5700"),
                 "REFERENCIAL": ("FFEB9C", "9C5700"), "SIN ESCALAR": ("FFEB9C", "9C5700"),
                 "FLUYE": ("FFEB9C", "9C5700"), "ELÁSTICO": ("C6EFCE", "006100")}
linea = Side(style="thin", color="B4C6E7")
BORDE = Border(left=linea, right=linea, top=linea, bottom=linea)


# ---------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------
def titulo_excel(ws, fila, col_ini, col_fin, texto, size=14):
    """Escribe un título de sección y devuelve la fila siguiente."""
    for c in range(col_ini, col_fin + 1):
        ws.cell(fila, c).border = Border(bottom=Side(style="medium", color=AZUL))
    ws.merge_cells(start_row=fila, start_column=col_ini, end_row=fila, end_column=col_fin)
    celda = ws.cell(fila, col_ini)
    celda.value = texto
    celda.font = Font(bold=True, size=size, color=AZUL_OSCURO)
    celda.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[fila].height = 24
    return fila + 1


def tabla_excel(ws, df, fila, col=2, titulo=None, dec=3, nombre_indice="PISO",
                destacar=None, ancho_indice=26, ancho_col=15):
    """Escribe un DataFrame con el estilo de tabla de Excel y devuelve la fila siguiente."""
    n_col = len(df.columns) + 1
    if titulo:
        celda = ws.cell(fila, col, titulo)
        celda.font = Font(bold=True, size=11, color=AZUL_OSCURO)
        ws.row_dimensions[fila].height = 20
        fila += 1

    encabezado = fila
    for k, nombre in enumerate([nombre_indice] + [str(c) for c in df.columns]):
        celda = ws.cell(fila, col + k, nombre)
        celda.font = Font(bold=True, size=10, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor=AZUL)
        celda.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        celda.border = BORDE
    ws.row_dimensions[fila].height = 30
    fila += 1

    for n, (indice, datos_fila) in enumerate(df.iterrows()):
        fondo = AZUL_CLARO if n % 2 else "FFFFFF"
        celda = ws.cell(fila, col, str(indice))
        celda.font = Font(bold=True, size=10, color=AZUL_OSCURO)
        celda.fill = PatternFill("solid", fgColor=fondo)
        celda.alignment = Alignment(horizontal="left", vertical="center", indent=1)
        celda.border = BORDE
        for k, valor in enumerate(datos_fila, start=1):
            celda = ws.cell(fila, col + k)
            celda.fill = PatternFill("solid", fgColor=fondo)
            celda.font = Font(size=10)
            celda.border = BORDE
            if isinstance(valor, (int, float, np.integer, np.floating)):
                if np.isnan(float(valor)):
                    celda.value = "—"
                    celda.alignment = Alignment(horizontal="center", vertical="center")
                else:
                    celda.value = float(valor)
                    decimales = 5 if 0 < abs(float(valor)) < 0.01 else dec
                    celda.number_format = "#,##0." + "0" * decimales
                    celda.alignment = Alignment(horizontal="right", vertical="center")
            else:
                celda.value = str(valor)
                celda.alignment = Alignment(horizontal="center", vertical="center",
                                            wrap_text=True)
            nombre_col = str(df.columns[k - 1])
            if nombre_col == destacar:
                celda.fill = PatternFill("solid", fgColor=NARANJA_CLARO)
                celda.font = Font(size=10, bold=True, color=NARANJA_OSCURO)
            if nombre_col == "Estado":
                relleno, letra = ESTADOS_EXCEL.get(str(valor), ("FFFFFF", "000000"))
                celda.fill = PatternFill("solid", fgColor=relleno)
                celda.font = Font(size=10, bold=True, color=letra)
        fila += 1

    ws.column_dimensions[get_column_letter(col)].width = ancho_indice
    for k in range(1, n_col):
        ws.column_dimensions[get_column_letter(col + k)].width = ancho_col
    return fila + 1, encabezado


def insertar_imagen(ws, ruta, celda, ancho):
    """Inserta una figura en la hoja manteniendo su proporción."""
    imagen = ImagenExcel(ruta)
    proporcion = imagen.height / imagen.width
    imagen.width, imagen.height = ancho, int(ancho * proporcion)
    ws.add_image(imagen, celda)
    return int(ancho * proporcion / 20) + 2


def nueva_hoja(wb, nombre, primera=False):
    """Crea una hoja sin líneas de cuadrícula."""
    ws = wb.active if primera else wb.create_sheet()
    ws.title = nombre
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 2.5
    return ws


def tabla_datos_entrada(res):
    """Formas de modo, masas y periodos en un solo DataFrame."""
    datos = pd.DataFrame(res["phi"], index=res["etiquetas"], columns=res["modos"])
    datos["Masa (t·s²/m)"] = res["masas"]
    datos.loc["Periodo (s)"] = list(res["periodos"]) + [np.nan]
    return datos


def tabla_parametros(res):
    p = res["param"]
    return pd.DataFrame({
        "Valor": [p["Z"], p["U"], p["S"], p["Tp"], p["TL"], p["R0"], p["Ia"], p["Ip"],
                  res["R"], p["CT"], res["g"], res["hn"], res["h_piso"], p["deriva_lim"]],
        "Descripción": ["Factor de zona", "Factor de uso", "Factor de suelo",
                        "Periodo Tp del suelo (s)", "Periodo TL del suelo (s)",
                        "Coeficiente básico de reducción", "Factor de irregularidad en altura",
                        "Factor de irregularidad en planta", "Coeficiente de reducción R = R0·Ia·Ip",
                        "Coeficiente para el periodo aproximado",
                        "Aceleración de la gravedad (m/s²)", "Altura total del edificio (m)",
                        "Altura de entrepiso (m)", "Deriva máxima permitida"]},
        index=["Z", "U", "S", "Tp", "TL", "R0", "Ia", "Ip", "R", "CT", "g", "hn", "hei",
               "Δ lím"])


def exportar_excel(res, ruta, figuras, origen=""):
    """Arma el libro de Excel con datos, resultados y figuras."""
    t = res["tablas"]
    p = res["param"]
    libro = Workbook()

    # Las tablas que van en la misma fila se ponen lado a lado para que cada una
    # tenga sus propios anchos de columna
    ws = nueva_hoja(libro, "Resumen", primera=True)
    f = titulo_excel(ws, 2, 2, 7, "ANÁLISIS SÍSMICO DINÁMICO MODAL ESPECTRAL", size=15)
    ws.cell(f, 2, f"Edificio de {res['n_pisos']} pisos — NTE E.030 Diseño Sismorresistente"
            ).font = Font(size=11, color="595959")
    f += 2
    identificacion = pd.DataFrame({"Descripción": [
        AUTOR, CURSO,
        f"{res['n_pisos']} pisos de {res['h_piso']:.2f} m — altura total {res['hn']:.2f} m",
        f"Z = {p['Z']:.2f} · U = {p['U']:.2f} · S = {p['S']:.2f} · Tp = {p['Tp']:g} s · "
        f"TL = {p['TL']:g} s · R = {res['R']:g}",
        f"{'Regular' if res['regular'] else 'Irregular'} — factor {res['factor_r']:.2f}·R",
        f"Análisis dinámico modal espectral con {res['n_modos']} modos",
        origen or "Datos ingresados manualmente",
        datetime.now().strftime("%d/%m/%Y %H:%M")]},
        index=["Alumno", "Curso", "Geometría", "Parámetros sísmicos", "Configuración",
               "Procedimiento", "Origen de los datos", "Fecha del análisis"])
    tabla_excel(ws, identificacion, f, 2, "Datos generales",
                nombre_indice="CONCEPTO", ancho_indice=22, ancho_col=58)
    ws.column_dimensions["D"].width = 3
    tabla_excel(ws, t["Resultados principales"], f, 5, "Resultados principales", dec=3,
                nombre_indice="PARÁMETRO", destacar="Valor", ancho_indice=40, ancho_col=13)

    ws = nueva_hoja(libro, "Datos")
    datos_entrada = tabla_datos_entrada(res)
    col_param = len(datos_entrada.columns) + 4
    f = titulo_excel(ws, 2, 2, col_param + 2, "DATOS DE ENTRADA") + 1
    tabla_excel(ws, datos_entrada, f, 2, "Formas de modo, masas y periodos",
                dec=5, ancho_indice=14, ancho_col=14)
    ws.column_dimensions[get_column_letter(col_param - 1)].width = 3
    tabla_excel(ws, tabla_parametros(res), f, col_param, "Parámetros sísmicos", dec=3,
                nombre_indice="SÍMBOLO", ancho_indice=11, ancho_col=12)
    ws.column_dimensions[get_column_letter(col_param + 2)].width = 40

    ws = nueva_hoja(libro, "Espectro")
    f = titulo_excel(ws, 2, 2, 8, "PARÁMETROS ESPECTRALES Y PARTICIPACIÓN DE MASA") + 1
    f, _ = tabla_excel(ws, t["Parámetros espectrales"].T, f, 2, "Parámetros espectrales por modo",
                       dec=5, nombre_indice="PARÁMETRO", ancho_indice=24, ancho_col=17)
    f, _ = tabla_excel(ws, t["Participación de masa"].T, f, 2, "Factor de participación de masa",
                       dec=5, nombre_indice="PARÁMETRO", ancho_indice=24, ancho_col=17)
    f += insertar_imagen(ws, figuras["figura1_espectro"], f"B{f}", 860)
    insertar_imagen(ws, figuras["figura2_formas_modales"], f"B{f}", 860)

    ws = nueva_hoja(libro, "Cortantes")
    ancho = len(t["Combinación modal y cortante real (tonf)"].columns) + 2
    f = titulo_excel(ws, 2, 2, ancho, "FUERZAS, CORTANTES Y COMBINACIÓN MODAL") + 1
    f, _ = tabla_excel(ws, t["Fuerzas sísmicas por modo (tonf)"], f, 2,
                       "Fuerzas sísmicas por modo  F = M·Û  (tonf)", dec=4,
                       ancho_indice=14, ancho_col=15)
    f, _ = tabla_excel(ws, t["Cortantes por modo (tonf)"], f, 2,
                       "Fuerzas cortantes por modo (tonf)", dec=4, ancho_indice=14, ancho_col=15)
    combinacion = t["Combinación modal y cortante real (tonf)"]
    f, encabezado = tabla_excel(ws, combinacion, f, 2, "Combinación modal y cortante real (tonf)",
                                dec=3, destacar="Vreal", ancho_indice=14, ancho_col=15)

    grafico = BarChart()
    grafico.type = "bar"
    grafico.title = "Cortante real por piso, Vreal (tonf)"
    grafico.title.overlay = False
    grafico.y_axis.number_format = "0"
    grafico.x_axis.delete = False
    grafico.y_axis.delete = False
    grafico.x_axis.scaling.orientation = "maxMin"      # piso más alto arriba
    grafico.y_axis.crosses = "max"                     # eje de valores abajo
    grafico.legend = None
    grafico.varyColors = False
    columna_vreal = 2 + len(combinacion.columns)
    datos_grafico = Reference(ws, min_col=columna_vreal, min_row=encabezado,
                              max_row=encabezado + len(combinacion))
    categorias = Reference(ws, min_col=2, min_row=encabezado + 1,
                           max_row=encabezado + len(combinacion))
    grafico.add_data(datos_grafico, titles_from_data=True)
    grafico.set_categories(categorias)
    grafico.series[0].graphicalProperties.solidFill = AZUL
    grafico.series[0].graphicalProperties.line.solidFill = AZUL
    grafico.height, grafico.width = 9, 16
    ws.add_chart(grafico, f"{get_column_letter(ancho + 2)}{encabezado}")

    f = titulo_excel(ws, f, 2, ancho, "DIAGRAMAS DE CORTANTE", size=12) + 1
    f += insertar_imagen(ws, figuras["figura5_cortante_real"], f"B{f}", 960)
    f += insertar_imagen(ws, figuras["figura3_cortantes_por_modo"], f"B{f}", 820)
    insertar_imagen(ws, figuras["figura4_combinaciones"], f"B{f}", 960)

    ws = nueva_hoja(libro, "Verificaciones")
    f = titulo_excel(ws, 2, 2, 9, "VERIFICACIONES Y DESPLAZAMIENTOS") + 1
    f, _ = tabla_excel(ws, t["Verificaciones"], f, 2, "Verificaciones del análisis",
                       nombre_indice="VERIFICACIÓN", ancho_indice=30, ancho_col=18)
    f, _ = tabla_excel(ws, t["Desplazamientos y derivas"], f, 2,
                       "Desplazamientos y derivas de entrepiso", dec=5,
                       ancho_indice=30, ancho_col=18)
    insertar_imagen(ws, figuras["figura6_derivas"], f"B{f}", 900)

    libro.save(ruta)


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------
A4 = (11.69, 8.27)


def pagina_pdf(titulo, pagina, total):
    """Hoja A4 horizontal con título, línea azul y pie de página."""
    fig = Figure(figsize=A4)
    FigureCanvasAgg(fig)
    fig.text(0.05, 0.935, titulo, fontsize=16, fontweight="bold", color="#1F3864", va="center")
    fig.add_artist(_linea(fig, 0.05, 0.95, 0.905, "#4472C4", 1.5))
    fig.add_artist(_linea(fig, 0.05, 0.95, 0.055, "#BFBFBF", 0.6))
    fig.text(0.05, 0.035, f"{AUTOR}  ·  {CURSO}", fontsize=8, color="#7F7F7F", va="center")
    fig.text(0.95, 0.035, f"Página {pagina} de {total}", fontsize=8, color="#7F7F7F",
             va="center", ha="right")
    return fig


def _linea(fig, x0, x1, y, color, lw):
    return Line2D([x0, x1], [y, y], transform=fig.transFigure, color=color, lw=lw)


def formato(v, dec=None):
    """Número con decimales razonables para el reporte."""
    if not isinstance(v, (int, float, np.integer, np.floating)):
        return str(v)
    if np.isnan(v):
        return "—"
    if dec is not None:
        return f"{v:,.{dec}f}"
    return f"{v:.5f}" if abs(v) < 0.1 else f"{v:,.3f}"


def tabla_pdf(fig, x, y_sup, ancho, df, titulo, nombre_indice="", dec=None,
              col_estado=None, anchos=None, alto_max=0.36):
    """Dibuja un DataFrame como tabla. El índice va como primera columna. Devuelve y inferior."""
    filas = len(df) + 1
    alto_fila = min(0.032, alto_max / filas)
    alto = alto_fila * filas
    ax = fig.add_axes([x, y_sup - alto, ancho, alto])
    ax.axis("off")
    ax.set_title(titulo, loc="left", fontsize=10.5, fontweight="bold", color="#1F3864", pad=6)
    celdas = [[str(i)] + [formato(v, dec) for v in fila] for i, fila in df.iterrows()]
    tabla = ax.table(cellText=celdas, colLabels=[nombre_indice] + [str(c) for c in df.columns],
                     cellLoc="center", bbox=[0, 0, 1, 1], colWidths=anchos)
    tabla.auto_set_font_size(False)
    tabla.set_fontsize(8)
    for (r, c), celda in tabla.get_celld().items():
        celda.set_edgecolor("#B4C6E7")
        celda.set_linewidth(0.6)
        if r == 0:
            celda.set_facecolor("#4472C4")
            celda.set_text_props(fontweight="bold", color="white")
        else:
            celda.set_facecolor("#D9E1F2" if r % 2 == 0 else "white")
            if c == 0:
                celda.set_text_props(fontweight="bold", color="#1F3864", ha="left")
                celda.PAD = 0.04
        if col_estado is not None and r > 0 and c == col_estado + 1:
            texto = celda.get_text().get_text()
            relleno, letra = ESTADOS_EXCEL.get(texto, ("FFFFFF", "000000"))
            celda.set_facecolor("#" + relleno)
            celda.set_text_props(fontweight="bold", color="#" + letra)
    return y_sup - alto


def exportar_pdf(res, ruta, figuras):
    """Reporte en PDF: resumen en la primera hoja y luego una figura por página."""
    total = 1 + len(graficos.FIGURAS_REPORTE)
    p = res["param"]
    with PdfPages(ruta) as pdf:
        fig = pagina_pdf("Análisis sísmico modal espectral — Resumen de resultados", 1, total)
        fig.text(0.05, 0.875, f"Edificio de {res['n_pisos']} pisos ({res['hn']:.2f} m)   ·   "
                              f"Z = {p['Z']:.2f}   U = {p['U']:.2f}   S = {p['S']:.2f}   "
                              f"Tp = {p['Tp']:g} s   TL = {p['TL']:g} s   R = {res['R']:g}   ·   "
                              f"{'Estructura regular' if res['regular'] else 'Estructura irregular'}"
                              f"   ·   {res['n_modos']} modos",
                 fontsize=9.5, color="#404040")
        principales = sis.formatear_principales(res["tablas"]["Resultados principales"])
        tabla_pdf(fig, 0.05, 0.80, 0.40, principales, "Resultados principales", "Parámetro",
                  anchos=[0.62, 0.22, 0.16], alto_max=0.42)
        y = tabla_pdf(fig, 0.50, 0.80, 0.45, res["tablas"]["Verificaciones"],
                      "Verificaciones de la norma", "Verificación", col_estado=2,
                      anchos=[0.38, 0.22, 0.22, 0.18])
        comb = res["tablas"]["Combinación modal y cortante real (tonf)"]
        comb = comb[["Vsum_abs", "Vrcsc", "Vrnc_h", "F real", "Vreal"]]
        tabla_pdf(fig, 0.50, y - 0.07, 0.45, comb, "Combinación modal y cortante real (tonf)",
                  "Nivel", dec=2, alto_max=y - 0.16)
        pdf.savefig(fig)

        for k, (nombre, titulo, *_resto) in enumerate(graficos.FIGURAS_REPORTE, start=1):
            fig = pagina_pdf(f"Figura {k}. {titulo}", k + 1, total)
            imagen = mpimg.imread(figuras[nombre])
            alto_img, ancho_img = imagen.shape[:2]
            ancho_max, alto_max = 0.90, 0.78
            proporcion = (alto_img / ancho_img) * (A4[0] / A4[1])
            ancho = min(ancho_max, alto_max / proporcion)
            alto = ancho * proporcion
            ax = fig.add_axes([(1 - ancho) / 2, 0.09 + (alto_max - alto) / 2, ancho, alto])
            ax.imshow(imagen)
            ax.axis("off")
            pdf.savefig(fig)


# ---------------------------------------------------------------------------
# Exportación completa
# ---------------------------------------------------------------------------
def exportar_todo(res, carpeta_base, origen="", con_gif=True, avance=None):
    """
    Crea una carpeta con todos los resultados y devuelve su ruta.
    avance(paso, texto) se llama en cada paso para actualizar la barra de progreso.
    """
    def informar(paso, texto):
        if avance is not None:
            avance(paso, texto)

    nombre = "Analisis_" + datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    carpeta = os.path.join(carpeta_base, nombre)
    dir_fig = os.path.join(carpeta, "figuras")
    os.makedirs(dir_fig, exist_ok=True)

    informar(1, "Guardando figuras...")
    figuras = graficos.guardar_figuras(res, dir_fig)

    informar(2, "Armando el reporte de Excel...")
    exportar_excel(res, os.path.join(carpeta, "Reporte_analisis_sismico.xlsx"), figuras, origen)

    informar(3, "Armando el reporte en PDF...")
    exportar_pdf(res, os.path.join(carpeta, "Reporte_analisis_sismico.pdf"), figuras)

    if con_gif:
        dir_ani = os.path.join(carpeta, "animaciones")
        os.makedirs(dir_ani, exist_ok=True)
        for j in range(res["n_modos"]):
            informar(4 + j, f"Generando animación del modo {j + 1}...")
            graficos.exportar_gif(res, j, os.path.join(dir_ani, f"modo_{j + 1}.gif"))

    informar(4 + (res["n_modos"] if con_gif else 0), "Listo")
    return carpeta


# ---------------------------------------------------------------------------
# Reporte del análisis tiempo-historia
# ---------------------------------------------------------------------------
def tabla_espectros(sismo):
    """Espectros de respuesta del registro y espectros de la E.030-2026 (en g)."""
    proc, g = sismo["proc"], sis.G
    f = sismo["factor"]
    tabla = pd.DataFrame({
        "Sa NS (g)": proc["NS"]["Sa"] * f / g,
        "Sa EW (g)": proc["EW"]["Sa"] * f / g,
        "Sa SRSS (g)": proc["Sa_srss"] * f / g,
        "E.030 R = 1 (g)": sismo["Sa_objetivo"] / g,
    }, index=[f"{T:.2f}" for T in proc["periodos"]])
    if sismo["Sa_diseno"] is not None:
        tabla[f"E.030 R = {sismo['R']:g} (g)"] = sismo["Sa_diseno"] / g
    return tabla


def exportar_excel_th(th, ruta, figuras):
    """Libro de Excel del análisis tiempo-historia, con el mismo formato del reporte modal."""
    from . import registro_sismico
    t = th["tablas"]
    sismo, reg = th["sismo"], th["sismo"]["reg"]
    libro = Workbook()

    ws = nueva_hoja(libro, "Resumen", primera=True)
    f = titulo_excel(ws, 2, 2, 8, f"ANÁLISIS TIEMPO-HISTORIA — SISMO DE {reg['evento'].upper()}", size=15)
    ws.cell(f, 2, f"Edificio de {th['n_pisos']} pisos — NTE E.030-2026 (arts. 46 a 49) — "
                  f"OpenSeesPy").font = Font(size=11, color="595959")
    f += 2
    identificacion = pd.DataFrame({"Descripción": [
        AUTOR, CURSO,
        f"{reg['evento']} ({reg['fecha']}, {reg['magnitud']}) · estación {reg['codigo']} "
        f"({reg['estacion']}) · componente {sismo['componente']}",
        f"Red Acelerográfica del CISMID-UNI (REDACIS): {reg['pagina']}",
        t["Datos del análisis"].loc["Escalamiento", "Descripción"],
        t["Datos del análisis"].loc["Integración en el tiempo", "Descripción"],
        t["Datos del análisis"].loc["Iteración", "Descripción"],
        t["Datos del análisis"].loc["Comportamiento no lineal", "Descripción"],
        datetime.now().strftime("%d/%m/%Y %H:%M")]},
        index=["Alumno", "Curso", "Registro sísmico", "Fuente del registro", "Escalamiento",
               "Método de integración", "Iteración", "Modelo no lineal", "Fecha del análisis"])
    tabla_excel(ws, identificacion, f, 2, "Datos generales", nombre_indice="CONCEPTO",
                ancho_indice=22, ancho_col=88)
    ws.column_dimensions["D"].width = 3
    f2, _ = tabla_excel(ws, t["Resumen lineal y no lineal"], f, 5, "Resumen: análisis lineal y no lineal",
                        dec=2, nombre_indice="RESULTADO", destacar="No lineal", ancho_indice=40, ancho_col=26)
    tabla_excel(ws, t["Verificación E.030-2026"], f2, 5, "Verificación NTE E.030-2026",
                nombre_indice="VERIFICACIÓN", ancho_indice=40, ancho_col=26)

    ws = nueva_hoja(libro, "Registro")
    f = titulo_excel(ws, 2, 2, 8, f"REGISTRO SÍSMICO — {reg['codigo']} · {reg['evento']}") + 1
    f, _ = tabla_excel(ws, registro_sismico.ficha_registro(sismo), f, 2, "Datos del registro",
                       nombre_indice="DATO", ancho_indice=30, ancho_col=90)
    f += insertar_imagen(ws, figuras["th1_acelerogramas"], f"B{f}", 960)
    f += insertar_imagen(ws, figuras["th2_espectro_fourier"], f"B{f}", 860)
    f += insertar_imagen(ws, figuras["th3_espectros_respuesta"], f"B{f}", 860)
    tabla_excel(ws, tabla_espectros(sismo), f, 2, "Espectros de respuesta (ξ = 5 %) y espectros de la "
                "E.030-2026", dec=4, nombre_indice="T (s)", ancho_indice=30, ancho_col=16)

    ws = nueva_hoja(libro, "Respuesta")
    por_piso = t["Respuesta por entrepiso"]
    ancho = len(por_piso.columns) + 2
    f = titulo_excel(ws, 2, 2, ancho, "RESPUESTA DEL EDIFICIO — ANÁLISIS LINEAL Y NO LINEAL") + 1
    f, encabezado = tabla_excel(ws, por_piso, f, 2, "Respuesta máxima por entrepiso", dec=3,
                                destacar="Δ/h no lineal", ancho_indice=12, ancho_col=14)

    grafico = BarChart()
    grafico.type = "bar"
    grafico.title = "Derivas máximas de entrepiso"
    grafico.title.overlay = False
    grafico.y_axis.number_format = "0.000"
    grafico.x_axis.delete = False
    grafico.y_axis.delete = False
    grafico.x_axis.scaling.orientation = "maxMin"
    grafico.y_axis.crosses = "max"
    columnas = list(por_piso.columns)
    for nombre, color in (("Δ/h AME", "7030A0"), ("Δ/h lineal", "C55A11"), ("Δ/h no lineal", AZUL)):
        col = 3 + columnas.index(nombre)
        serie = Reference(ws, min_col=col, min_row=encabezado, max_row=encabezado + len(por_piso))
        grafico.add_data(serie, titles_from_data=True)
        grafico.series[-1].graphicalProperties.solidFill = color
        grafico.series[-1].graphicalProperties.line.solidFill = color
    grafico.set_categories(Reference(ws, min_col=2, min_row=encabezado + 1,
                                     max_row=encabezado + len(por_piso)))
    grafico.height, grafico.width = 9, 16
    ws.add_chart(grafico, f"B{f}")
    f += 20
    f = titulo_excel(ws, f, 2, ancho, "GRÁFICOS DE LA RESPUESTA", size=12) + 1
    f += insertar_imagen(ws, figuras["th4_desplazamiento_azotea"], f"B{f}", 980)
    f += insertar_imagen(ws, figuras["th6_derivas"], f"B{f}", 760)
    f += insertar_imagen(ws, figuras["th7_cortantes"], f"B{f}", 760)
    insertar_imagen(ws, figuras["th5_histeresis"], f"B{f}", 720)

    ws = nueva_hoja(libro, "Modelo y método")
    f = titulo_excel(ws, 2, 2, 5, "MODELO EN OPENSEESPY Y MÉTODO NUMÉRICO") + 1
    f, _ = tabla_excel(ws, t["Datos del análisis"], f, 2, "Método numérico y datos del análisis",
                       nombre_indice="CONCEPTO", ancho_indice=28, ancho_col=100)
    f, _ = tabla_excel(ws, t["Periodos: datos y OpenSees"], f, 2,
                       "Periodos del modelo dinámico (datos) y del modelo de OpenSees", dec=4,
                       nombre_indice="MODO", ancho_indice=28, ancho_col=18)
    ws.column_dimensions["C"].width = 100
    insertar_imagen(ws, figuras["th8_modelo_opensees"], f"B{f}", 560)

    # historias en el tiempo, sin formato para que el archivo no pese demasiado
    ws = nueva_hoja(libro, "Historias")
    historias = t["Historias en el tiempo"]
    titulo_excel(ws, 2, 2, len(historias.columns) + 1, "HISTORIAS EN EL TIEMPO (cada Δt del registro)")
    for k, nombre in enumerate(historias.columns):
        celda = ws.cell(4, 2 + k, nombre)
        celda.font = Font(bold=True, size=10, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor=AZUL)
        celda.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(2 + k)].width = 17
    ws.row_dimensions[4].height = 30
    for fila in historias.itertuples(index=False):
        ws.append([None] + [round(float(v), 5) for v in fila])
    ws.freeze_panes = "B5"

    libro.save(ruta)


def exportar_pdf_th(th, ruta, figuras):
    """Reporte en PDF: resumen, método numérico y una figura por página."""
    from . import tiempo_historia
    t = th["tablas"]
    sismo, reg = th["sismo"], th["sismo"]["reg"]
    total = 2 + len(graficos_th.FIGURAS_TH)
    with PdfPages(ruta) as pdf:
        fig = pagina_pdf(f"Análisis tiempo-historia — {reg['evento']} ({reg['codigo']})", 1, total)
        fig.text(0.05, 0.875, f"Edificio de {th['n_pisos']} pisos  ·  componente {sismo['componente']}  ·  "
                              f"{t['Datos del análisis'].loc['Escalamiento', 'Descripción']}  ·  "
                              f"Ω = {th['omega']:.2f}, α = {th['alfa']:.3f}, ξ = {100 * th['xi']:.1f} %",
                 fontsize=9, color="#404040")
        fig.text(0.05, 0.848, f"{th['metodo']} · Δt = {th['dt']:.3f} s · Newton-Raphson · OpenSeesPy  ·  "
                              f"Fuente: CISMID-UNI (REDACIS)", fontsize=9, color="#404040")
        resumen = tiempo_historia.formatear_resumen(t["Resumen lineal y no lineal"])
        tabla_pdf(fig, 0.05, 0.79, 0.42, resumen, "Resumen: análisis lineal y no lineal", "Resultado",
                  anchos=[0.52, 0.18, 0.18, 0.12], alto_max=0.33)
        tabla_pdf(fig, 0.51, 0.79, 0.44, t["Verificación E.030-2026"], "Verificación NTE E.030-2026",
                  "Verificación", col_estado=2, anchos=[0.36, 0.2, 0.28, 0.16], alto_max=0.22)
        por_piso = t["Respuesta por entrepiso"]
        anchos = [0.07] + [0.083] * (len(por_piso.columns) - 1) + [0.10]
        tabla_pdf(fig, 0.05, 0.36, 0.90, por_piso, "Respuesta máxima por entrepiso", "Nivel",
                  col_estado=len(por_piso.columns) - 1, anchos=anchos, alto_max=0.24)
        pdf.savefig(fig)

        fig = pagina_pdf("Modelo en OpenSeesPy y método numérico", 2, total)
        y = tabla_pdf(fig, 0.05, 0.84, 0.90, t["Datos del análisis"], "Método numérico y datos del análisis",
                      "Concepto", anchos=[0.22, 0.78], alto_max=0.40)
        tabla_pdf(fig, 0.05, y - 0.08, 0.50, t["Periodos: datos y OpenSees"],
                  "Periodos: modelo dinámico (datos) y OpenSees", "Modo", dec=4, alto_max=0.22)
        fig.text(0.58, y - 0.10, "Fuente del registro sísmico:\n"
                                 f"{reg['codigo']} · {reg['estacion']} · {reg['ubicacion']}\n"
                                 "Red Acelerográfica del CISMID-UNI (REDACIS)\n"
                                 f"{reg['pagina']}\nArchivo: {reg['archivo']}",
                 fontsize=8.5, color="#404040", va="top", linespacing=1.6)
        pdf.savefig(fig)

        for k, (nombre, titulo, *_resto) in enumerate(graficos_th.FIGURAS_TH, start=1):
            fig = pagina_pdf(f"Figura {k}. {titulo}", k + 2, total)
            imagen = mpimg.imread(figuras[nombre])
            alto_img, ancho_img = imagen.shape[:2]
            ancho_max, alto_max = 0.90, 0.78
            proporcion = (alto_img / ancho_img) * (A4[0] / A4[1])
            ancho = min(ancho_max, alto_max / proporcion)
            alto = ancho * proporcion
            ax = fig.add_axes([(1 - ancho) / 2, 0.09 + (alto_max - alto) / 2, ancho, alto])
            ax.imshow(imagen)
            ax.axis("off")
            pdf.savefig(fig)


def exportar_tiempo_historia(th, carpeta_base, avance=None):
    """
    Crea una carpeta con el reporte del análisis tiempo-historia y devuelve su ruta.
    avance(paso, texto) se llama en cada paso para la barra de progreso (5 pasos).
    """
    def informar(paso, texto):
        if avance is not None:
            avance(paso, texto)

    nombre = "TiempoHistoria_" + datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    carpeta = os.path.join(carpeta_base, nombre)
    dir_fig = os.path.join(carpeta, "figuras")
    dir_reg = os.path.join(carpeta, "registro")
    os.makedirs(dir_fig, exist_ok=True)
    os.makedirs(dir_reg, exist_ok=True)
    shutil.copy2(th["sismo"]["reg"]["ruta"], dir_reg)      # archivo original del CISMID

    informar(1, "Guardando figuras...")
    figuras = graficos_th.guardar_figuras_th(th, dir_fig)

    informar(2, "Armando el reporte de Excel...")
    exportar_excel_th(th, os.path.join(carpeta, "Reporte_tiempo_historia.xlsx"), figuras)

    informar(3, "Armando el reporte en PDF...")
    exportar_pdf_th(th, os.path.join(carpeta, "Reporte_tiempo_historia.pdf"), figuras)

    informar(4, "Generando la animación del sismo (GIF)...")
    graficos_th.exportar_gif_th(th, os.path.join(carpeta, "animacion_sismo.gif"))

    informar(5, "Listo")
    return carpeta
