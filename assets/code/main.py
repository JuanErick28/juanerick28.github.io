"""
Análisis sísmico modal espectral y tiempo-historia (NTE E.030-2026) - Interfaz gráfica.

main.py es el punto de entrada del programa. Carga la ventana diseñada en
Qt Designer (ui/ventana_principal.ui, convertida a Python con pyuic5) y la
conecta con las funciones de la carpeta logica/:

    logica/datos.py             carga, validación y guardado de los datos
    logica/analisis_sismico.py  cálculos del análisis modal espectral
    logica/graficos.py          gráficos y animación de los modos
    logica/reportes.py          exportación a Excel, PDF, PNG y GIF
    logica/registro_sismico.py  lectura del acelerograma del CISMID, Fourier y espectros
    logica/tiempo_historia.py   análisis tiempo-historia lineal y no lineal con OpenSeesPy
    logica/graficos_th.py       gráficos y animación del análisis tiempo-historia

Para ejecutar:  python main.py   (con Python 3.12, que es el que soporta OpenSeesPy)
"""
import os
import sys
import time
import traceback
import warnings

import matplotlib
matplotlib.use("Qt5Agg")
import numpy as np
import pandas as pd
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PyQt5 import QtCore, QtGui, QtWidgets

from logica import analisis_sismico as sis
from logica import datos, graficos, graficos_th, registro_sismico, reportes
from ui.ventana_principal_ui import Ui_VentanaPrincipal

# OpenSeesPy solo trae su binario para Python 3.12 en Windows. Si no se puede importar,
# el programa abre igual y avisa recién cuando se pide el análisis tiempo-historia.
try:
    from logica import tiempo_historia
    ERROR_OPENSEES = ""
except ImportError as error:
    tiempo_historia = None
    ERROR_OPENSEES = str(error)

RAIZ = os.path.dirname(os.path.abspath(__file__))
DIR_RECURSOS = os.path.join(RAIZ, "recursos")
DIR_ICONOS = os.path.join(DIR_RECURSOS, "iconos")
DIR_DATOS = os.path.join(RAIZ, "datos")
DIR_REGISTROS = os.path.join(DIR_DATOS, "registros")
DIR_RESULTADOS = os.path.join(RAIZ, "resultados")

# matplotlib avisa cuando un lienzo todavía es muy pequeño para acomodar los ejes
warnings.filterwarnings("ignore", message=".*layout.*")

# Gráficos que se pueden ampliar con doble clic: función, opciones y título
AMPLIADOS = {
    "espectro": (graficos.grafico_espectro, {}, "Espectro de diseño"),
    "formas": (graficos.grafico_formas_modo, {"separado": True}, "Formas de modo"),
    "cortantes": (graficos.grafico_cortantes_modo, {"etiquetas": True}, "Cortantes por modo"),
    "real": (graficos.grafico_cortante_real, {"completo": True}, "Cortante real"),
    "resumen": (graficos.grafico_cortante_real, {"completo": True}, "Cortante real"),
    "derivas": (graficos.grafico_derivas, {}, "Desplazamientos y derivas"),
}

# Gráficos del análisis tiempo-historia: función, datos que recibe y título
AMPLIADOS_TH = {
    "acelerograma": (graficos_th.grafico_acelerograma, "sismo", "Acelerogramas del registro"),
    "fourier": (graficos_th.grafico_fourier, "sismo", "Espectro de Fourier"),
    "espectros": (graficos_th.grafico_espectros, "sismo", "Espectros de respuesta y E.030-2026"),
    "desplazamiento": (graficos_th.grafico_desplazamiento_azotea, "th", "Desplazamiento de la azotea"),
    "histeresis": (graficos_th.grafico_histeresis, "th", "Lazo histerético"),
    "derivas_th": (graficos_th.grafico_derivas_th, "th", "Derivas máximas de entrepiso"),
    "cortantes_th": (graficos_th.grafico_cortantes_th, "th", "Cortantes máximas por entrepiso"),
    "modelo_th": (graficos_th.grafico_modelo_th, "th", "Modelo de OpenSees"),
}
VELOCIDADES_TH = [0.5, 1.0, 2.0, 4.0, 8.0]

# Colores del formato condicional de Excel (bueno, incorrecto y neutral)
ESTADOS = {
    "CUMPLE": ("#C6EFCE", "#006100"),
    "NO CUMPLE": ("#FFC7CE", "#9C0006"),
    "SE ESCALA": ("#FFEB9C", "#9C5700"),
    "REVISAR": ("#FFEB9C", "#9C5700"),
    "REFERENCIAL": ("#FFEB9C", "#9C5700"),
    "SIN ESCALAR": ("#FFEB9C", "#9C5700"),
    "FLUYE": ("#FFEB9C", "#9C5700"),
    "ELÁSTICO": ("#C6EFCE", "#006100"),
}
DERECHA = QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter
IZQUIERDA = QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter


def icono(nombre):
    return QtGui.QIcon(os.path.join(DIR_ICONOS, nombre + ".svg"))


def texto_numero(valor, dec=4):
    """Formato de los números en las tablas de la interfaz."""
    if isinstance(valor, (int, float, np.integer, np.floating)):
        if np.isnan(valor):
            return "—"
        if valor != 0 and abs(valor) < 0.01:
            return f"{valor:.5f}"
        return f"{valor:,.{dec}f}"
    return str(valor)


def parece_numero(texto):
    """True si el texto empieza como un número o un requisito (≥ 90 %, ≈ 1.00, etc.)."""
    texto = texto.strip()
    return bool(texto) and (texto[0].isdigit() or texto[0] in "-+≥≤≈×—")


class Lienzo(FigureCanvasQTAgg):
    """Lienzo de matplotlib que se coloca dentro de un marco de la interfaz."""

    def __init__(self, marco, layout="constrained"):
        self.figura = Figure(figsize=(5, 4), dpi=100, layout=layout)
        super().__init__(self.figura)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        self.setMinimumSize(220, 170)
        marco.layout().addWidget(self)

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        # Por redondeo (4.6 pulg x 100 dpi = 459.999 px) la imagen puede salir 1 px más
        # angosta que el lienzo y ese borde queda con restos del dibujo anterior
        dpi = self.figura.dpi
        ancho = evento.size().width() * self.device_pixel_ratio
        alto = evento.size().height() * self.device_pixel_ratio
        self.figura.set_size_inches((ancho + 0.01) / dpi, (alto + 0.01) / dpi, forward=False)


class DelegadoNumerico(QtWidgets.QStyledItemDelegate):
    """Editor para las celdas de datos: solo deja escribir números."""

    def createEditor(self, parent, option, index):
        editor = QtWidgets.QLineEdit(parent)
        patron = QtCore.QRegularExpression(r"^-?\d*[.,]?\d*$")
        editor.setValidator(QtGui.QRegularExpressionValidator(patron, editor))
        editor.setAlignment(DERECHA)
        return editor


class VentanaPrincipal(QtWidgets.QMainWindow):

    def __init__(self):
        super().__init__()
        self.ui = Ui_VentanaPrincipal()
        self.ui.setupUi(self)

        self.resultados = None
        self.origen = "Ejemplo del Entregable 1 (5 pisos)"
        self.desactualizado = False
        self.cargando = False
        self.fase = 0.0
        self.actualizar_anim = None

        self.temporizador = QtCore.QTimer(self)
        self.temporizador.setInterval(40)
        self.temporizador.timeout.connect(self.avanzar_animacion)

        # análisis tiempo-historia
        self.registros = {}             # ruta del archivo → {"reg": registro, "proc": espectros}
        self.sismo = None               # registro preparado para el análisis
        self.res_th = None              # resultados de OpenSeesPy
        self.th_desactualizado = False
        self.registro_pendiente = True  # los gráficos del registro se dibujan al abrir la pestaña
        self.th_por_dibujar = set()     # subpestañas con gráficos pendientes de dibujar
        self.actualizar_anim_th = None
        self.indice_th = 0
        self.t_inicio_th = 0.0
        self.reloj_th = QtCore.QElapsedTimer()
        self.temporizador_th = QtCore.QTimer(self)
        self.temporizador_th.setInterval(40)
        self.temporizador_th.timeout.connect(self.avanzar_animacion_th)

        self.configurar_apariencia()
        self.crear_lienzos()
        self.configurar_tablas()
        self.conectar_senales()
        self.configurar_tiempo_historia()

        self.cargar_ejemplo(silencioso=True)
        self.cambiar_velocidad()
        self.ui.statusbar.showMessage("Listo. Revisa los datos y presiona Calcular (F5).")

    # ------------------------------------------------------------------
    # Preparación de la ventana
    # ------------------------------------------------------------------
    def configurar_apariencia(self):
        self.setWindowIcon(QtGui.QIcon(os.path.join(DIR_RECURSOS, "logo.png")))

        botones = {self.ui.btnCargar: "cargar", self.ui.btnEjemplo: "ejemplo",
                   self.ui.btnGuardarDatos: "guardar", self.ui.btnCalcular: "calcular_blanco",
                   self.ui.btnExportar: "exportar", self.ui.btnPlay: "play",
                   self.ui.btnCopiar: "copiar", self.ui.btnCargarRegistro: "registro",
                   self.ui.btnFuenteRegistro: "info", self.ui.btnCalcularTH: "sismo_blanco",
                   self.ui.btnExportarTH: "exportar", self.ui.btnPlayTH: "play"}
        for boton, nombre in botones.items():
            boton.setIcon(icono(nombre))
            boton.setIconSize(QtCore.QSize(16, 16))

        acciones = {self.ui.actionCargar: "cargar", self.ui.actionGuardarDatos: "guardar",
                    self.ui.actionEjemplo: "ejemplo", self.ui.actionCalcular: "calcular",
                    self.ui.actionCalcularTH: "sismo", self.ui.actionAyudaTH: "info",
                    self.ui.actionExportar: "exportar", self.ui.actionSalir: "salir",
                    self.ui.actionFormato: "formato", self.ui.actionAcerca: "info"}
        for accion, nombre in acciones.items():
            accion.setIcon(icono(nombre))

        # estado del análisis y nombre del alumno a la derecha de la barra de estado
        self.lblEstado = QtWidgets.QLabel("Sin calcular")
        self.lblEstado.setObjectName("lblEstado")
        self.ui.statusbar.addPermanentWidget(self.lblEstado)
        self.ui.statusbar.addPermanentWidget(QtWidgets.QLabel("Juan Erick Castro Cornejo"))

    def crear_lienzos(self):
        self.lienzos = {
            "espectro": Lienzo(self.ui.marcoEspectro),
            "formas": Lienzo(self.ui.marcoFormas),
            "cortantes": Lienzo(self.ui.marcoCortantes),
            "real": Lienzo(self.ui.marcoReal),
            "derivas": Lienzo(self.ui.marcoDerivas),
            "resumen": Lienzo(self.ui.marcoResumen),
        }
        for nombre, lienzo in self.lienzos.items():
            lienzo.setToolTip("Doble clic para ampliar el gráfico")
            lienzo.mpl_connect("button_press_event",
                               lambda evento, n=nombre: self.doble_clic(evento, n))

        self.lienzo_anim = Lienzo(self.ui.marcoAnimacion, layout=None)
        self.lienzo_anim.mpl_connect("resize_event", lambda evento: self.acomodar_animacion())
        self.lienzo_modelo = Lienzo(self.ui.marcoModelo)

    def configurar_tablas(self):
        delegado = DelegadoNumerico(self)
        for tabla in (self.ui.tablaModos, self.ui.tablaPeriodos):
            tabla.setItemDelegate(delegado)
            tabla.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
            tabla.verticalHeader().setMinimumWidth(70)

        for tabla in self.tablas_resultados():
            tabla.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
            tabla.horizontalHeader().setMinimumSectionSize(56)
            tabla.verticalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Fixed)
            tabla.verticalHeader().setDefaultAlignment(IZQUIERDA)
            tabla.setFocusPolicy(QtCore.Qt.NoFocus)

        # las tablas crecen hasta mostrar todas sus filas y el espacio que sobra queda debajo
        for capa, tabla in ((self.ui.layoutTablasDatos, self.ui.tablaModos),
                            (self.ui.layoutTablas, self.ui.tablaResultados)):
            capa.setStretchFactor(tabla, 1)
            capa.addStretch(0)
        self.ui.layoutResumen.setRowStretch(1, 1)

    def tablas_resultados(self):
        return (self.ui.tablaResumen, self.ui.tablaVerificaciones, self.ui.tablaModosResumen,
                self.ui.tablaCortantesResumen, self.ui.tablaDerivas, self.ui.tablaResultados)

    def ajustar_altura(self, tabla, filas_max=None, fija=True):
        """
        Deja la tabla con la altura justa para sus filas (con un máximo de filas visibles).
        Con fija=False solo limita la altura máxima y la tabla puede encogerse.
        """
        filas = tabla.rowCount() if filas_max is None else min(tabla.rowCount(), filas_max)
        alto = tabla.horizontalHeader().sizeHint().height() + 2 * tabla.frameWidth() + 2
        alto += sum(tabla.rowHeight(i) for i in range(filas))
        if tabla.horizontalScrollBar().isVisible():
            alto += tabla.horizontalScrollBar().height()
        if fija:
            tabla.setFixedHeight(alto)
        else:
            tabla.setMinimumHeight(min(alto, 140))
            tabla.setMaximumHeight(alto)

    def conectar_senales(self):
        ui = self.ui
        ui.btnCargar.clicked.connect(self.cargar_archivo)
        ui.actionCargar.triggered.connect(self.cargar_archivo)
        ui.btnEjemplo.clicked.connect(lambda: self.cargar_ejemplo())
        ui.actionEjemplo.triggered.connect(lambda: self.cargar_ejemplo())
        ui.btnGuardarDatos.clicked.connect(self.guardar_datos)
        ui.actionGuardarDatos.triggered.connect(self.guardar_datos)
        ui.btnCalcular.clicked.connect(self.calcular)
        ui.actionCalcular.triggered.connect(self.calcular)
        ui.btnExportar.clicked.connect(self.exportar)
        ui.actionExportar.triggered.connect(self.exportar)
        ui.actionFormato.triggered.connect(self.mostrar_formato)
        ui.actionAcerca.triggered.connect(self.acerca_de)

        # los combos llenan los factores con los valores de la norma
        ui.cmbZona.currentIndexChanged.connect(self.aplicar_zona_suelo)
        ui.cmbSuelo.currentIndexChanged.connect(self.aplicar_zona_suelo)
        ui.cmbCategoria.currentIndexChanged.connect(self.aplicar_categoria)
        ui.cmbSistema.currentIndexChanged.connect(self.aplicar_sistema)

        for spin in (ui.spinR0, ui.spinIa, ui.spinIp):
            spin.valueChanged.connect(self.actualizar_R)
        for spin in (ui.spinZ, ui.spinU, ui.spinS, ui.spinTp, ui.spinTL, ui.spinR0,
                     ui.spinIa, ui.spinIp, ui.spinCt, ui.spinDeriva, ui.spinAltura):
            spin.valueChanged.connect(self.marcar_cambios)
        ui.spinAltura.valueChanged.connect(self.actualizar_info_datos)
        ui.spinCt.valueChanged.connect(self.actualizar_info_datos)
        ui.spinPisos.valueChanged.connect(self.cambiar_dimensiones)
        ui.spinModos.valueChanged.connect(self.cambiar_dimensiones)
        ui.tablaModos.itemChanged.connect(self.celda_editada)
        ui.tablaPeriodos.itemChanged.connect(self.celda_editada)

        ui.cmbModoAnim.currentIndexChanged.connect(self.preparar_animacion)
        ui.btnPlay.toggled.connect(self.alternar_animacion)
        ui.sliderVelocidad.valueChanged.connect(self.cambiar_velocidad)
        ui.tabs.currentChanged.connect(self.cambio_de_pestana)
        ui.cmbTabla.currentIndexChanged.connect(self.mostrar_tabla)
        ui.btnCopiar.clicked.connect(self.copiar_tabla)

    # ------------------------------------------------------------------
    # Parámetros de la norma
    # ------------------------------------------------------------------
    def aplicar_zona_suelo(self):
        zona = self.ui.cmbZona.currentText()
        suelo = sis.SUELOS[self.ui.cmbSuelo.currentText()]
        tp, tl = sis.PERIODOS_SUELO[suelo]
        s = sis.FACTOR_SUELO[zona][suelo]
        self.ui.spinZ.setValue(sis.ZONAS[zona])
        if s is None:
            self.ui.statusbar.showMessage(
                "Zona 4 con suelo S4: la E.030-2026 exige un análisis de respuesta de sitio "
                "(Tabla N° 4). Ingrese el factor S a mano.", 10000)
        else:
            self.ui.spinS.setValue(s)
        self.ui.spinTp.setValue(tp)
        self.ui.spinTL.setValue(tl)

    def aplicar_categoria(self):
        self.ui.spinU.setValue(sis.CATEGORIAS[self.ui.cmbCategoria.currentText()])

    def aplicar_sistema(self):
        r0, ct, deriva = sis.SISTEMAS[self.ui.cmbSistema.currentText()]
        self.ui.spinR0.setValue(r0)
        self.ui.spinCt.setValue(ct)
        self.ui.spinDeriva.setValue(deriva)

    def actualizar_R(self):
        ia, ip = self.ui.spinIa.value(), self.ui.spinIp.value()
        R = self.ui.spinR0.value() * ia * ip
        regular = ia >= 1.0 and ip >= 1.0
        texto = "estructura regular" if regular else "estructura irregular"
        self.ui.lblR.setText(f"R = R0 · Ia · Ip = {R:.2f}  ({texto})")
        self.poner_estado(self.ui.lblR, "regular" if regular else "irregular")

    def leer_parametros(self):
        ui = self.ui
        return {"Z": ui.spinZ.value(), "U": ui.spinU.value(), "S": ui.spinS.value(),
                "Tp": ui.spinTp.value(), "TL": ui.spinTL.value(), "R0": ui.spinR0.value(),
                "Ia": ui.spinIa.value(), "Ip": ui.spinIp.value(), "CT": ui.spinCt.value(),
                "h_piso": ui.spinAltura.value(), "deriva_lim": ui.spinDeriva.value()}

    def escribir_parametros(self, param):
        """Pone en la interfaz los parámetros que vienen de un archivo."""
        spins = {"Z": self.ui.spinZ, "U": self.ui.spinU, "S": self.ui.spinS,
                 "Tp": self.ui.spinTp, "TL": self.ui.spinTL, "R0": self.ui.spinR0,
                 "Ia": self.ui.spinIa, "Ip": self.ui.spinIp, "CT": self.ui.spinCt,
                 "h_piso": self.ui.spinAltura, "deriva_lim": self.ui.spinDeriva}
        for clave, spin in spins.items():
            if clave in param:
                spin.setValue(float(param[clave]))
        self.sincronizar_combos()
        self.actualizar_R()

    def sincronizar_combos(self):
        """Selecciona en los combos la opción que coincide con los factores actuales."""
        p = self.leer_parametros()
        combos = [self.ui.cmbZona, self.ui.cmbSuelo, self.ui.cmbCategoria, self.ui.cmbSistema]
        for combo in combos:
            combo.blockSignals(True)
        for zona, z in sis.ZONAS.items():
            if abs(z - p["Z"]) < 1e-6:
                self.ui.cmbZona.setCurrentText(zona)
        for nombre, suelo in sis.SUELOS.items():
            tp, tl = sis.PERIODOS_SUELO[suelo]
            if abs(tp - p["Tp"]) < 1e-6 and abs(tl - p["TL"]) < 1e-6:
                self.ui.cmbSuelo.setCurrentText(nombre)
        for nombre, u in sis.CATEGORIAS.items():
            if abs(u - p["U"]) < 1e-6:
                self.ui.cmbCategoria.setCurrentText(nombre)
        for nombre, (r0, ct, deriva) in sis.SISTEMAS.items():
            if abs(r0 - p["R0"]) < 1e-6 and abs(ct - p["CT"]) < 1e-6 \
                    and abs(deriva - p["deriva_lim"]) < 1e-6:
                self.ui.cmbSistema.setCurrentText(nombre)
                break
        for combo in combos:
            combo.blockSignals(False)

    # ------------------------------------------------------------------
    # Tablas de datos del modelo
    # ------------------------------------------------------------------
    def poner_celda(self, tabla, fila, col, valor, dec):
        texto = "" if valor is None or np.isnan(valor) else f"{valor:.{dec}f}"
        item = QtWidgets.QTableWidgetItem(texto)
        item.setTextAlignment(DERECHA)
        tabla.setItem(fila, col, item)

    def llenar_tablas_datos(self, phi, masas, periodos):
        """Llena las tablas de la pestaña de datos."""
        n_pisos, n_modos = phi.shape
        self.cargando = True
        for spin in (self.ui.spinPisos, self.ui.spinModos):
            spin.blockSignals(True)
        self.ui.spinPisos.setValue(n_pisos)
        self.ui.spinModos.setMaximum(min(6, n_pisos))
        self.ui.spinModos.setValue(n_modos)
        for spin in (self.ui.spinPisos, self.ui.spinModos):
            spin.blockSignals(False)

        modos = [f"Modo {j + 1}" for j in range(n_modos)]
        t = self.ui.tablaModos
        t.clear()
        t.setRowCount(n_pisos)
        t.setColumnCount(n_modos + 1)
        t.setHorizontalHeaderLabels(["Masa (t·s²/m)"] + modos)
        t.setVerticalHeaderLabels([f"Piso {n_pisos - i}" for i in range(n_pisos)])
        for i in range(n_pisos):
            self.poner_celda(t, i, 0, masas[i], 2)
            for j in range(n_modos):
                self.poner_celda(t, i, j + 1, phi[i, j], 5)

        tp = self.ui.tablaPeriodos
        tp.clear()
        tp.setRowCount(1)
        tp.setColumnCount(n_modos)
        tp.setHorizontalHeaderLabels(modos)
        tp.setVerticalHeaderLabels(["T (s)"])
        for j in range(n_modos):
            self.poner_celda(tp, 0, j, periodos[j], 3)
        self.cargando = False
        self.ajustar_altura(t, fija=False)
        self.actualizar_info_datos()

    def leer_tablas_datos(self, estricto=True):
        """
        Lee las tablas y devuelve phi, masas y periodos.
        Con estricto=True marca en rojo las celdas vacías o inválidas y lanza ValueError.
        """
        t, tp = self.ui.tablaModos, self.ui.tablaPeriodos
        n_pisos, n_modos = t.rowCount(), t.columnCount() - 1
        valores = np.full((n_pisos, n_modos + 1), np.nan)
        malas = []
        for i in range(n_pisos):
            for j in range(n_modos + 1):
                item = t.item(i, j)
                valores[i, j] = datos.a_numero(item.text() if item else "")
                if np.isnan(valores[i, j]):
                    malas.append((t, i, j))
        periodos = np.full(n_modos, np.nan)
        for j in range(n_modos):
            item = tp.item(0, j)
            periodos[j] = datos.a_numero(item.text() if item else "")
            if np.isnan(periodos[j]):
                malas.append((tp, 0, j))

        if estricto:
            self.resaltar_celdas(malas)
            if malas:
                raise ValueError(f"Hay {len(malas)} celda(s) vacía(s) o con valores no numéricos.\n"
                                 "Se marcaron en rojo en la pestaña «Datos del modelo».")
        return valores[:, 1:], valores[:, 0], periodos

    def resaltar_celdas(self, malas):
        self.cargando = True
        for tabla in (self.ui.tablaModos, self.ui.tablaPeriodos):
            for i in range(tabla.rowCount()):
                for j in range(tabla.columnCount()):
                    item = tabla.item(i, j)
                    if item is not None:
                        item.setBackground(QtGui.QBrush())
        for tabla, i, j in malas:
            item = tabla.item(i, j)
            if item is None:
                item = QtWidgets.QTableWidgetItem("")
                item.setTextAlignment(DERECHA)
                tabla.setItem(i, j, item)
            item.setBackground(QtGui.QColor("#FFC7CE"))
        self.cargando = False

    def cambiar_dimensiones(self):
        """Agrega o quita pisos/modos manteniendo los valores que ya estaban."""
        n_pisos = self.ui.spinPisos.value()
        self.ui.spinModos.blockSignals(True)
        self.ui.spinModos.setMaximum(min(6, n_pisos))
        self.ui.spinModos.blockSignals(False)
        n_modos = self.ui.spinModos.value()
        phi_ant, masas_ant, per_ant = self.leer_tablas_datos(estricto=False)
        n_ant = len(masas_ant)

        phi = np.full((n_pisos, n_modos), np.nan)
        masas = np.full(n_pisos, np.nan)
        periodos = np.full(n_modos, np.nan)
        m = min(n_modos, phi_ant.shape[1])
        periodos[:m] = per_ant[:m]
        # los pisos se emparejan desde la base: el piso 1 sigue siendo el piso 1
        for k in range(1, min(n_pisos, n_ant) + 1):
            masas[n_pisos - k] = masas_ant[n_ant - k]
            phi[n_pisos - k, :m] = phi_ant[n_ant - k, :m]

        self.llenar_tablas_datos(phi, masas, periodos)
        self.origen = "Datos ingresados manualmente"
        self.ui.lblOrigen.setText("Origen: datos editados a mano")
        self.marcar_cambios()

    def celda_editada(self, item):
        if self.cargando:
            return
        if item.background().style() != QtCore.Qt.NoBrush and not np.isnan(datos.a_numero(item.text())):
            self.cargando = True
            item.setBackground(QtGui.QBrush())
            self.cargando = False
        self.actualizar_info_datos()
        self.marcar_cambios()

    def actualizar_info_datos(self):
        """Actualiza la línea de datos debajo de las tablas y el dibujo del modelo."""
        _, masas, _ = self.leer_tablas_datos(estricto=False)
        n = len(masas)
        hn = n * self.ui.spinAltura.value()
        if np.isnan(masas).any():
            self.ui.lblMasaTotal.setText("Masa total: faltan datos")
            self.ui.lblPesoTotal.setText("Peso: faltan datos")
        else:
            self.ui.lblMasaTotal.setText(f"Masa total: {masas.sum():,.2f} t·s²/m")
            self.ui.lblPesoTotal.setText(f"Peso: {masas.sum() * sis.G:,.1f} tonf")
        self.ui.lblAlturaTotal.setText(f"Altura total: {hn:.2f} m")
        t_aprox = sis.periodo_aproximado(hn, self.ui.spinCt.value())
        self.ui.lblPeriodoAprox.setText(f"T aprox. = hn/CT = {t_aprox:.3f} s")
        graficos.grafico_modelo(self.lienzo_modelo.figura, masas, self.ui.spinAltura.value())
        self.lienzo_modelo.draw_idle()

    # ------------------------------------------------------------------
    # Carga y guardado de datos
    # ------------------------------------------------------------------
    def cargar_ejemplo(self, silencioso=False):
        d = datos.datos_ejemplo()
        for combo, texto in ((self.ui.cmbZona, "Zona 4"), (self.ui.cmbSuelo, "S1 - Suelo muy rígido"),
                             (self.ui.cmbCategoria, "C - Edificación común"),
                             (self.ui.cmbSistema, "Pórticos de concreto armado")):
            combo.blockSignals(True)
            combo.setCurrentText(texto)
            combo.blockSignals(False)
        self.aplicar_datos(d, "Ejemplo del Entregable 1 (5 pisos)")
        if not silencioso:
            self.ui.statusbar.showMessage("Se cargó el edificio de 5 pisos del Entregable 1.", 6000)

    def aplicar_datos(self, d, origen):
        self.llenar_tablas_datos(d["phi"], d["masas"], d["periodos"])
        if d.get("param"):
            self.escribir_parametros(d["param"])
        else:
            self.actualizar_R()
        self.origen = origen
        self.ui.lblOrigen.setText(f"Origen: {origen}")
        self.resaltar_celdas([])
        self.limpiar_resultados()
        self.ui.tabs.setCurrentWidget(self.ui.tabDatos)

    def cargar_archivo(self):
        ruta, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Cargar datos del modelo", DIR_DATOS,
            "Datos (*.xlsx *.xls *.csv *.txt);;Excel (*.xlsx *.xls);;CSV o texto (*.csv *.txt)")
        if not ruta:
            return
        try:
            d = datos.leer_archivo(ruta)
        except ValueError as error:
            QtWidgets.QMessageBox.warning(self, "Archivo con problemas",
                                          f"No se pudo usar el archivo:\n\n{error}\n\n"
                                          "Revisa el formato en Ayuda → Formato del archivo de datos.")
            return
        except PermissionError:
            QtWidgets.QMessageBox.warning(self, "Archivo en uso",
                                          "No se pudo abrir el archivo. Si está abierto en Excel, "
                                          "ciérralo e inténtalo de nuevo.")
            return
        except Exception as error:
            QtWidgets.QMessageBox.warning(self, "No se pudo leer el archivo", str(error))
            return

        self.aplicar_datos(d, os.path.basename(ruta))
        n_pisos, n_modos = d["phi"].shape
        extra = " y parámetros sísmicos" if d["param"] else ""
        self.ui.statusbar.showMessage(f"Se cargaron {n_pisos} pisos y {n_modos} modos{extra} "
                                      f"desde {os.path.basename(ruta)}.", 8000)

    def guardar_datos(self):
        try:
            phi, masas, periodos = self.leer_tablas_datos()
            datos.validar(phi, masas, periodos)
        except ValueError as error:
            QtWidgets.QMessageBox.warning(self, "Datos incompletos", str(error))
            return
        ruta, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Guardar datos del modelo", os.path.join(DIR_DATOS, "mi_edificio.xlsx"),
            "Excel (*.xlsx);;CSV (*.csv)")
        if not ruta:
            return
        try:
            datos.guardar_archivo(ruta, phi, masas, periodos, self.leer_parametros())
        except PermissionError:
            QtWidgets.QMessageBox.warning(self, "Archivo en uso",
                                          "No se pudo guardar. Si el archivo está abierto en Excel, "
                                          "ciérralo e inténtalo de nuevo.")
            return
        self.ui.statusbar.showMessage(f"Datos guardados en {ruta}", 8000)

    # ------------------------------------------------------------------
    # Cálculo
    # ------------------------------------------------------------------
    def calcular(self):
        try:
            phi, masas, periodos = self.leer_tablas_datos()
            datos.validar(phi, masas, periodos)
            p = self.leer_parametros()
            if p["TL"] <= p["Tp"]:
                raise ValueError("El periodo TL debe ser mayor que Tp.")
        except ValueError as error:
            self.ui.tabs.setCurrentWidget(self.ui.tabDatos)
            QtWidgets.QMessageBox.warning(self, "Revisa los datos", str(error))
            return

        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            inicio = time.perf_counter()
            self.resultados = sis.analizar(phi, masas, periodos, p)
            self.mostrar_resultados()
            duracion = time.perf_counter() - inicio
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()

        r = self.resultados
        self.desactualizado = False
        self.lblEstado.setText("Análisis actualizado")
        self.poner_estado(self.lblEstado, "ok")
        self.ui.btnExportar.setEnabled(True)
        self.ui.actionExportar.setEnabled(True)
        self.ui.statusbar.showMessage(
            f"Análisis completado en {duracion:.2f} s  ·  {r['n_pisos']} pisos, {r['n_modos']} modos  ·  "
            f"Vreal en la base = {r['V_real'][-1]:,.2f} tonf")
        if self.ui.tabs.currentWidget() is self.ui.tabDatos:
            self.ui.tabs.setCurrentWidget(self.ui.tabResumen)

    def marcar_cambios(self):
        if self.cargando:
            return
        # el espectro de la E.030 y los periodos del registro también dependen de estos datos
        self.registro_pendiente = True
        self.marcar_th_desactualizado()
        if self.resultados is None or self.desactualizado:
            return
        self.desactualizado = True
        self.lblEstado.setText("Datos modificados: volver a calcular")
        self.poner_estado(self.lblEstado, "desactualizado")

    def poner_estado(self, widget, estado):
        """Cambia la propiedad 'estado' (usada en estilos.qss) y refresca el estilo."""
        widget.setProperty("estado", estado)
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    # ------------------------------------------------------------------
    # Mostrar resultados
    # ------------------------------------------------------------------
    def mostrar_resultados(self):
        r = self.resultados
        ui = self.ui
        t = r["tablas"]

        self.llenar_tabla(ui.tablaResumen, sis.formatear_principales(t["Resultados principales"]),
                          fila_resaltada=5)
        cabecera = ui.tablaResumen.horizontalHeader()
        cabecera.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeToContents)

        self.llenar_tabla(ui.tablaVerificaciones, t["Verificaciones"])
        cabecera = ui.tablaVerificaciones.horizontalHeader()
        cabecera.setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents)
        cabecera.setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)

        modos = pd.DataFrame({"T (s)": r["periodos"], "C": r["C_modal"], "Sa (m/s²)": r["Sa"],
                              "Sd (cm)": r["Sd"] * 100, "Γ": r["gamma"], "% masa": r["pct_masa"]},
                             index=r["modos"])
        self.llenar_tabla(ui.tablaModosResumen, modos, dec=3)

        cortantes = t["Combinación modal y cortante real (tonf)"]
        self.llenar_tabla(ui.tablaCortantesResumen,
                          cortantes[["Vsum_abs", "Vrcsc", "Vrnc_h", "F real", "Vreal"]], dec=2)
        self.llenar_tabla(ui.tablaDerivas, t["Desplazamientos y derivas"], dec=3)
        self.ajustar_altura(ui.tablaResumen)
        self.ajustar_altura(ui.tablaVerificaciones)
        self.ajustar_altura(ui.tablaModosResumen)
        self.ajustar_altura(ui.tablaCortantesResumen, filas_max=12)
        self.ajustar_altura(ui.tablaDerivas, filas_max=6)

        self.dibujar_graficos()

        ui.cmbModoAnim.blockSignals(True)
        anterior = ui.cmbModoAnim.currentIndex()
        ui.cmbModoAnim.clear()
        for j in range(r["n_modos"]):
            ui.cmbModoAnim.addItem(f"Modo {j + 1}   (T = {r['periodos'][j]:.3f} s)")
        ui.cmbModoAnim.setCurrentIndex(anterior if 0 <= anterior < r["n_modos"] else 0)
        ui.cmbModoAnim.blockSignals(False)
        self.preparar_animacion()

        ui.cmbTabla.blockSignals(True)
        anterior = ui.cmbTabla.currentText()
        ui.cmbTabla.clear()
        ui.cmbTabla.addItems(list(t.keys()))
        if anterior in t:
            ui.cmbTabla.setCurrentText(anterior)
        ui.cmbTabla.blockSignals(False)
        self.mostrar_tabla()
        self.actualizar_info_datos()

    def dibujar_graficos(self):
        r = self.resultados
        graficos.grafico_espectro(self.lienzos["espectro"].figura, r)
        graficos.grafico_formas_modo(self.lienzos["formas"].figura, r)
        graficos.grafico_cortantes_modo(self.lienzos["cortantes"].figura, r)
        graficos.grafico_cortante_real(self.lienzos["real"].figura, r)
        graficos.grafico_cortante_real(self.lienzos["resumen"].figura, r)
        graficos.grafico_derivas(self.lienzos["derivas"].figura, r)
        for lienzo in self.lienzos.values():
            lienzo.draw_idle()

    def llenar_tabla(self, tabla, df, dec=4, fila_resaltada=None):
        """
        Muestra un DataFrame en un QTableWidget con el estilo de una hoja de Excel:
        números a la derecha, textos a la izquierda y la columna 'Estado' con el
        formato condicional de Excel.
        """
        tabla.clear()
        tabla.setRowCount(len(df))
        tabla.setColumnCount(len(df.columns))
        tabla.setHorizontalHeaderLabels([str(c) for c in df.columns])
        tabla.setVerticalHeaderLabels([str(i) for i in df.index])

        # misma cantidad de decimales en toda la columna (más decimales si los valores son chicos)
        decimales = []
        for columna in df.columns:
            numeros = pd.to_numeric(df[columna], errors="coerce")
            if len(numeros) and numeros.notna().all() and df[columna].dtype != object:
                decimales.append(5 if numeros.abs().max() < 0.1 else dec)
            else:
                decimales.append(None)

        for i, (_, fila) in enumerate(df.iterrows()):
            for j, valor in enumerate(fila):
                if decimales[j] is None:
                    texto = texto_numero(valor, dec)
                else:
                    texto = f"{float(valor):,.{decimales[j]}f}"
                item = QtWidgets.QTableWidgetItem(texto)
                columna = str(df.columns[j])
                if columna == "Estado":
                    item.setTextAlignment(QtCore.Qt.AlignCenter)
                    fondo, letra = ESTADOS.get(str(valor), ("#FFFFFF", "#242424"))
                    item.setBackground(QtGui.QColor(fondo))
                    item.setForeground(QtGui.QColor(letra))
                elif columna in ("Unidad", "Tramo"):
                    item.setTextAlignment(QtCore.Qt.AlignCenter)
                elif decimales[j] is not None or parece_numero(texto):
                    item.setTextAlignment(DERECHA)
                else:
                    item.setTextAlignment(IZQUIERDA)
                if fila_resaltada == i:
                    fuente = item.font()
                    fuente.setBold(True)
                    item.setFont(fuente)
                tabla.setItem(i, j, item)
        if fila_resaltada is not None and fila_resaltada < len(df):
            encabezado = tabla.verticalHeaderItem(fila_resaltada)
            fuente = encabezado.font()
            fuente.setBold(True)
            encabezado.setFont(fuente)

    def limpiar_resultados(self):
        """Deja las pestañas de resultados vacías (antes de calcular o al cambiar los datos)."""
        self.alternar_animacion(False)
        self.resultados = None
        self.desactualizado = False
        self.actualizar_anim = None
        self.lblEstado.setText("Sin calcular")
        self.poner_estado(self.lblEstado, "pendiente")
        self.ui.btnExportar.setEnabled(False)
        self.ui.actionExportar.setEnabled(False)
        for tabla in self.tablas_resultados():
            tabla.clear()
            tabla.setRowCount(0)
            tabla.setColumnCount(0)
        self.ui.cmbModoAnim.clear()
        self.ui.cmbTabla.clear()
        mensaje = "Presione Calcular para ver este gráfico"
        for lienzo in list(self.lienzos.values()) + [self.lienzo_anim]:
            graficos.mensaje_vacio(lienzo.figura, mensaje)
            lienzo.draw_idle()
        self.limpiar_resultados_th()

    # ------------------------------------------------------------------
    # Gráficos ampliados
    # ------------------------------------------------------------------
    def doble_clic(self, evento, nombre):
        if evento.dblclick and self.resultados is not None:
            QtCore.QTimer.singleShot(0, lambda: self.ampliar(nombre))

    def ampliar(self, nombre):
        funcion, opciones, titulo = AMPLIADOS[nombre]
        self.mostrar_ampliado(funcion, self.resultados, opciones, titulo)

    def mostrar_ampliado(self, funcion, datos_grafico, opciones, titulo):
        """Ventana con el gráfico en grande y la barra de herramientas de matplotlib."""
        dialogo = QtWidgets.QDialog(self)
        dialogo.setWindowTitle(titulo)
        dialogo.resize(1250, 760)
        capa = QtWidgets.QVBoxLayout(dialogo)
        figura = Figure(layout="constrained")
        lienzo = FigureCanvasQTAgg(figura)
        capa.addWidget(NavigationToolbar2QT(lienzo, dialogo))
        capa.addWidget(lienzo)
        funcion(figura, datos_grafico, **opciones)
        lienzo.draw()
        dialogo.exec_()

    # ------------------------------------------------------------------
    # Animación
    # ------------------------------------------------------------------
    def preparar_animacion(self):
        if self.resultados is None:
            return
        j = max(self.ui.cmbModoAnim.currentIndex(), 0)
        self.actualizar_anim = graficos.preparar_animacion(self.lienzo_anim.figura,
                                                           self.resultados, j)
        self.fase = 0.0
        self.acomodar_animacion()
        self.lienzo_anim.draw_idle()

    def acomodar_animacion(self):
        if self.actualizar_anim is not None:
            try:
                graficos.ajustar_animacion(self.lienzo_anim.figura)
            except (ValueError, np.linalg.LinAlgError):
                pass

    def alternar_animacion(self, activa):
        if activa and self.actualizar_anim is not None:
            self.temporizador.start()
            self.ui.btnPlay.setText("Pausar")
            self.ui.btnPlay.setIcon(icono("pausa"))
        else:
            self.temporizador.stop()
            self.ui.btnPlay.blockSignals(True)
            self.ui.btnPlay.setChecked(False)
            self.ui.btnPlay.blockSignals(False)
            self.ui.btnPlay.setText("Reproducir")
            self.ui.btnPlay.setIcon(icono("play"))

    def segundos_por_ciclo(self):
        return 10.0 / self.ui.sliderVelocidad.value()

    def cambiar_velocidad(self):
        self.ui.lblVelValor.setText(f"1 ciclo cada {self.segundos_por_ciclo():.1f} s")

    def avanzar_animacion(self):
        if self.actualizar_anim is None:
            self.alternar_animacion(False)
            return
        self.fase = (self.fase + self.temporizador.interval() / 1000 / self.segundos_por_ciclo()) % 1.0
        self.actualizar_anim(self.fase)
        self.lienzo_anim.draw_idle()

    def cambio_de_pestana(self, indice):
        pestana = self.ui.tabs.widget(indice)
        if pestana is not self.ui.tabAnimacion:
            self.alternar_animacion(False)
        if pestana is not self.ui.tabTiempoHistoria:
            self.alternar_animacion_th(False)
        elif self.registro_pendiente:
            self.actualizar_registro()
        else:
            QtCore.QTimer.singleShot(0, self.dibujar_subpestana_th)

    # ------------------------------------------------------------------
    # Tablas de resultados
    # ------------------------------------------------------------------
    def mostrar_tabla(self):
        if self.resultados is None or not self.ui.cmbTabla.currentText():
            return
        nombre = self.ui.cmbTabla.currentText()
        df = self.resultados["tablas"][nombre]
        if nombre == "Resultados principales":
            df = sis.formatear_principales(df)
        if nombre in ("Parámetros espectrales", "Participación de masa"):
            df = df.T
        self.llenar_tabla(self.ui.tablaResultados, df, dec=4)
        self.ajustar_altura(self.ui.tablaResultados, fija=False)

    def copiar_tabla(self):
        tabla = self.ui.tablaResultados
        if tabla.rowCount() == 0:
            return
        filas = ["\t".join([""] + [tabla.horizontalHeaderItem(j).text()
                                   for j in range(tabla.columnCount())])]
        for i in range(tabla.rowCount()):
            celdas = [tabla.item(i, j).text().replace(",", "") for j in range(tabla.columnCount())]
            filas.append("\t".join([tabla.verticalHeaderItem(i).text()] + celdas))
        QtWidgets.QApplication.clipboard().setText("\n".join(filas))
        self.ui.statusbar.showMessage("Tabla copiada. Se puede pegar directamente en Excel.", 5000)

    # ------------------------------------------------------------------
    # Exportación
    # ------------------------------------------------------------------
    def exportar(self):
        if self.resultados is None:
            return
        if self.desactualizado:
            respuesta = QtWidgets.QMessageBox.question(
                self, "Resultados desactualizados",
                "Cambiaste datos después del último cálculo.\n¿Quieres recalcular antes de exportar?",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No | QtWidgets.QMessageBox.Cancel)
            if respuesta == QtWidgets.QMessageBox.Cancel:
                return
            if respuesta == QtWidgets.QMessageBox.Yes:
                self.calcular()
                if self.desactualizado or self.resultados is None:
                    return

        os.makedirs(DIR_RESULTADOS, exist_ok=True)
        carpeta = QtWidgets.QFileDialog.getExistingDirectory(
            self, "Elige la carpeta donde se guardarán los resultados", DIR_RESULTADOS)
        if not carpeta:
            return

        pasos = 4 + self.resultados["n_modos"]
        progreso = QtWidgets.QProgressDialog("Exportando resultados...", None, 0, pasos, self)
        progreso.setWindowTitle("Exportar resultados")
        progreso.setWindowModality(QtCore.Qt.WindowModal)
        progreso.setMinimumDuration(0)
        progreso.setMinimumWidth(380)
        progreso.setValue(0)

        def avance(paso, texto):
            progreso.setLabelText(texto)
            progreso.setValue(paso)
            QtWidgets.QApplication.processEvents()

        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            destino = reportes.exportar_todo(self.resultados, carpeta, origen=self.origen,
                                             con_gif=True, avance=avance)
        except PermissionError:
            QtWidgets.QMessageBox.warning(self, "No se pudo guardar",
                                          "No hay permiso para escribir en esa carpeta o algún "
                                          "archivo está abierto. Elige otra carpeta.")
            return
        except Exception as error:
            QtWidgets.QMessageBox.critical(self, "Error al exportar", str(error))
            return
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            progreso.close()

        self.ui.statusbar.showMessage(f"Resultados exportados en {destino}", 10000)
        caja = QtWidgets.QMessageBox(self)
        caja.setWindowTitle("Exportación terminada")
        caja.setIcon(QtWidgets.QMessageBox.Information)
        caja.setText("Se guardaron los resultados:")
        caja.setInformativeText("• Reporte_analisis_sismico.xlsx\n• Reporte_analisis_sismico.pdf\n"
                                "• figuras/ (6 imágenes PNG)\n"
                                f"• animaciones/ ({self.resultados['n_modos']} GIF)\n\n{destino}")
        abrir = caja.addButton("Abrir carpeta", QtWidgets.QMessageBox.AcceptRole)
        caja.addButton("Cerrar", QtWidgets.QMessageBox.RejectRole)
        caja.exec_()
        if caja.clickedButton() is abrir:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(destino))

    # ------------------------------------------------------------------
    # Análisis tiempo-historia: preparación de la pestaña
    # ------------------------------------------------------------------
    def configurar_tiempo_historia(self):
        """Lienzos, tarjetas de resultados, tablas y registros de la pestaña tiempo-historia."""
        ui = self.ui
        self.lienzos_th = {
            "acelerograma": Lienzo(ui.marcoAcelerograma),
            "fourier": Lienzo(ui.marcoFourier),
            "espectros": Lienzo(ui.marcoEspectrosTH),
            "desplazamiento": Lienzo(ui.marcoDesplTH),
            "histeresis": Lienzo(ui.marcoHisteresis),
            "derivas_th": Lienzo(ui.marcoDerivasTH),
            "cortantes_th": Lienzo(ui.marcoCortantesTH),
            "modelo_th": Lienzo(ui.marcoModeloTH),
        }
        for nombre, lienzo in self.lienzos_th.items():
            lienzo.setToolTip("Doble clic para ampliar el gráfico")
            lienzo.mpl_connect("button_press_event",
                               lambda evento, n=nombre: self.doble_clic_th(evento, n))
        self.lienzo_anim_th = Lienzo(ui.marcoAnimacionTH, layout=None)

        # tarjetas con los resultados principales, arriba de las subpestañas
        self.tarjetas = {}
        for clave, titulo in (("pga", "PGA aplicada"),
                              ("azotea", "Desplazamiento máximo de la azotea"),
                              ("deriva", "Deriva máxima (no lineal)"),
                              ("ductilidad", "Ductilidad máxima μ"),
                              ("cortante", "Cortante basal máxima"),
                              ("residual", "Desplazamiento residual")):
            self.tarjetas[clave] = self.crear_tarjeta(titulo)

        for tabla in self.tablas_th():
            tabla.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
            tabla.horizontalHeader().setMinimumSectionSize(56)
            tabla.verticalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Fixed)
            tabla.verticalHeader().setDefaultAlignment(IZQUIERDA)
            tabla.setFocusPolicy(QtCore.Qt.NoFocus)
        ui.tablaFicha.horizontalHeader().setVisible(False)
        # las tablas crecen hasta mostrar todas sus filas y el espacio que sobra queda debajo
        for capa, tabla in ((ui.layoutResumenTH, ui.tablaResumenTH), (ui.layoutVerifTH, ui.tablaVerifTH),
                            (ui.layoutPisosTH, ui.tablaPisosTH)):
            capa.setStretchFactor(tabla, 1)
        ui.sliderTiempoTH.setEnabled(False)

        self.cargar_registros_incluidos()
        self.conectar_senales_th()

    def conectar_senales_th(self):
        ui = self.ui
        ui.cmbRegistro.currentIndexChanged.connect(self.cambiar_registro)
        ui.cmbComponente.currentIndexChanged.connect(self.cambiar_opciones_registro)
        ui.cmbEscala.currentIndexChanged.connect(self.cambiar_opciones_registro)
        ui.btnCargarRegistro.clicked.connect(self.cargar_registro_archivo)
        ui.btnFuenteRegistro.clicked.connect(self.mostrar_fuente_metodo)
        ui.actionAyudaTH.triggered.connect(self.mostrar_fuente_metodo)
        ui.btnCalcularTH.clicked.connect(self.calcular_tiempo_historia)
        ui.actionCalcularTH.triggered.connect(self.calcular_tiempo_historia)
        ui.btnExportarTH.clicked.connect(self.exportar_tiempo_historia)
        for spin in (ui.spinOmega, ui.spinAlfa, ui.spinAmort):
            spin.valueChanged.connect(self.marcar_th_desactualizado)
        ui.cmbMetodo.currentIndexChanged.connect(self.marcar_th_desactualizado)
        ui.cmbPisoHist.currentIndexChanged.connect(self.dibujar_histeresis)
        ui.btnPlayTH.toggled.connect(self.alternar_animacion_th)
        ui.cmbModeloAnim.currentIndexChanged.connect(self.preparar_animacion_th)
        ui.cmbVelocidadTH.currentIndexChanged.connect(self.reiniciar_reloj_th)
        ui.sliderTiempoTH.valueChanged.connect(self.mover_tiempo_th)
        ui.tabsTH.currentChanged.connect(self.cambio_de_subpestana)

    def tablas_th(self):
        ui = self.ui
        return (ui.tablaFicha, ui.tablaResumenTH, ui.tablaVerifTH, ui.tablaPisosTH,
                ui.tablaDatosTH, ui.tablaPeriodosTH)

    def crear_tarjeta(self, titulo):
        """Tarjeta con un título, un valor grande y una nota (estilo en estilos.qss)."""
        marco = QtWidgets.QFrame()
        marco.setProperty("tipo", "tarjeta")
        capa = QtWidgets.QVBoxLayout(marco)
        capa.setContentsMargins(11, 4, 10, 5)
        capa.setSpacing(0)
        etiquetas = []
        for tipo, texto in (("tarjetaTitulo", titulo), ("tarjetaValor", "—"), ("tarjetaNota", " ")):
            etiqueta = QtWidgets.QLabel(texto)
            etiqueta.setProperty("tipo", tipo)
            capa.addWidget(etiqueta)
            etiquetas.append(etiqueta)
        self.ui.layoutTarjetasTH.addWidget(marco)
        return marco, etiquetas[1], etiquetas[2]

    def poner_tarjeta(self, clave, valor, nota, estado="normal"):
        marco, etiqueta_valor, etiqueta_nota = self.tarjetas[clave]
        etiqueta_valor.setText(valor)
        etiqueta_nota.setText(nota)
        self.poner_estado(marco, estado)
        self.poner_estado(etiqueta_nota, estado)

    # ------------------------------------------------------------------
    # Registro sísmico
    # ------------------------------------------------------------------
    def cargar_registros_incluidos(self):
        """Agrega a la lista los registros guardados en datos/registros/."""
        self.ui.cmbRegistro.blockSignals(True)
        if os.path.isdir(DIR_REGISTROS):
            for archivo in sorted(os.listdir(DIR_REGISTROS)):
                if archivo.lower().endswith(".txt"):
                    try:
                        self.agregar_registro(os.path.join(DIR_REGISTROS, archivo))
                    except (ValueError, OSError):
                        pass        # archivos de texto que no son registros del CISMID
        self.ui.cmbRegistro.blockSignals(False)
        self.cambiar_registro()

    def agregar_registro(self, ruta):
        """Lee un archivo del CISMID y lo agrega a la lista. Devuelve su posición."""
        ruta = os.path.abspath(ruta)
        for i in range(self.ui.cmbRegistro.count()):
            if self.ui.cmbRegistro.itemData(i) == ruta:
                return i
        reg = registro_sismico.leer_registro(ruta)
        self.registros[ruta] = {"reg": reg, "proc": None}
        texto = f"{reg['evento']} · estación {reg['codigo']} ({reg['estacion']})"
        self.ui.cmbRegistro.addItem(icono("registro"), texto, ruta)
        return self.ui.cmbRegistro.count() - 1

    def registro_actual(self):
        return self.registros.get(self.ui.cmbRegistro.currentData())

    def cargar_registro_archivo(self):
        ruta, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Cargar registro sísmico del CISMID", DIR_REGISTROS,
            "Registros del CISMID (*.txt);;Todos los archivos (*.*)")
        if not ruta:
            return
        try:
            indice = self.agregar_registro(ruta)
        except (ValueError, OSError) as error:
            QtWidgets.QMessageBox.warning(
                self, "Registro con problemas",
                f"No se pudo usar el archivo:\n\n{error}\n\nDescargue los registros desde la "
                f"base de datos del CISMID:\n{registro_sismico.PAGINA_REDACIS}")
            return
        self.ui.cmbRegistro.setCurrentIndex(indice)
        self.ui.statusbar.showMessage(f"Se cargó el registro {os.path.basename(ruta)}.", 8000)

    def cambiar_registro(self):
        """Llena la lista de componentes del registro elegido (por defecto, la de mayor PGA)."""
        datos_reg = self.registro_actual()
        if datos_reg is None:
            return
        reg = datos_reg["reg"]
        combo = self.ui.cmbComponente
        combo.blockSignals(True)
        combo.clear()
        pga = {c: np.abs(reg["acel"][c]).max() for c in registro_sismico.HORIZONTALES}
        for comp in registro_sismico.HORIZONTALES:
            combo.addItem(f"{comp} · PGA {pga[comp]:.1f} cm/s²", comp)
        combo.setCurrentIndex(0 if pga["NS"] >= pga["EW"] else 1)
        combo.blockSignals(False)
        indice = self.ui.tabs.indexOf(self.ui.tabTiempoHistoria)
        self.ui.tabs.setTabText(indice, f"Tiempo-historia · {reg['evento']}")
        self.cambiar_opciones_registro()

    def cambiar_opciones_registro(self):
        self.registro_pendiente = True
        self.marcar_th_desactualizado()
        if self.ui.tabs.currentWidget() is self.ui.tabTiempoHistoria:
            self.actualizar_registro()

    def actualizar_registro(self):
        """Prepara el registro elegido y dibuja el acelerograma, Fourier y los espectros."""
        datos_reg = self.registro_actual()
        if datos_reg is None:
            return
        _, _, periodos = self.leer_tablas_datos(estricto=False)
        periodos = periodos[~np.isnan(periodos)]
        if len(periodos) == 0 or np.any(periodos <= 0):
            return                      # faltan los periodos del edificio
        if datos_reg["proc"] is None:   # Fourier y espectros se calculan una sola vez
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            try:
                datos_reg["proc"] = registro_sismico.procesar(datos_reg["reg"])
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()

        p = self.leer_parametros()
        R = p["R0"] * p["Ia"] * p["Ip"]
        escalar = self.ui.cmbEscala.currentIndex() == 1
        componente = self.ui.cmbComponente.currentData() or "NS"
        self.sismo = registro_sismico.preparar_sismo(datos_reg["reg"], datos_reg["proc"], componente,
                                                     p, periodos, escalar, R)
        self.registro_pendiente = False

        tabla = self.ui.tablaFicha
        self.llenar_tabla(tabla, registro_sismico.ficha_registro(self.sismo))
        for i in range(tabla.rowCount()):
            tabla.item(i, 0).setTextAlignment(IZQUIERDA)
            tabla.item(i, 0).setToolTip(tabla.item(i, 0).text())
        reg = datos_reg["reg"]
        self.ui.lblFuenteRegistro.setText(
            f'Fuente: <a href="{reg["pagina"]}">Red Acelerográfica del CISMID-UNI (REDACIS)</a>'
            f' · archivo {reg["archivo"]} · estación {reg["codigo"]}')
        self.ui.lblFuenteRegistro.setToolTip(reg["pagina"])
        if self.res_th is None:
            self.tarjeta_pga(self.sismo)
        self.th_por_dibujar.add("registro")
        QtCore.QTimer.singleShot(0, self.dibujar_subpestana_th)

    def dibujar_subpestana_th(self):
        """
        Dibuja los gráficos de la subpestaña que se está viendo. Se dibujan recién cuando
        se ven porque un lienzo oculto todavía no tiene su tamaño final y la leyenda
        quedaría acomodada para otro ancho.
        """
        ui = self.ui
        if ui.tabs.currentWidget() is not ui.tabTiempoHistoria:
            return
        actual = ui.tabsTH.currentWidget()
        actual.layout().activate()
        if actual is ui.subRegistro and "registro" in self.th_por_dibujar and self.sismo is not None:
            graficos_th.grafico_acelerograma(self.lienzos_th["acelerograma"].figura, self.sismo)
            graficos_th.grafico_fourier(self.lienzos_th["fourier"].figura, self.sismo)
            graficos_th.grafico_espectros(self.lienzos_th["espectros"].figura, self.sismo)
            for nombre in ("acelerograma", "fourier", "espectros"):
                self.lienzos_th[nombre].draw_idle()
            self.th_por_dibujar.discard("registro")
        elif self.res_th is None:
            return
        elif actual is ui.subRespuesta and "respuesta" in self.th_por_dibujar:
            th = self.res_th
            graficos_th.grafico_desplazamiento_azotea(self.lienzos_th["desplazamiento"].figura, th)
            graficos_th.grafico_derivas_th(self.lienzos_th["derivas_th"].figura, th)
            graficos_th.grafico_cortantes_th(self.lienzos_th["cortantes_th"].figura, th)
            for nombre in ("desplazamiento", "derivas_th", "cortantes_th"):
                self.lienzos_th[nombre].draw_idle()
            self.dibujar_histeresis()
            self.th_por_dibujar.discard("respuesta")
        elif actual is ui.subMetodoTH and "modelo" in self.th_por_dibujar:
            graficos_th.grafico_modelo_th(self.lienzos_th["modelo_th"].figura, self.res_th)
            self.lienzos_th["modelo_th"].draw_idle()
            self.th_por_dibujar.discard("modelo")
        elif actual is ui.subAnimacion and "animacion" in self.th_por_dibujar:
            self.preparar_animacion_th()
            self.th_por_dibujar.discard("animacion")

    def tarjeta_pga(self, sismo):
        pga = np.abs(sismo["ag"]).max()
        self.poner_tarjeta("pga", f"{pga / (100 * sis.G):.3f} g",
                           f"{pga:.1f} cm/s² · {sismo['componente']} · factor {sismo['factor']:.3f}")

    # ------------------------------------------------------------------
    # Cálculo con OpenSeesPy
    # ------------------------------------------------------------------
    def calcular_tiempo_historia(self):
        if tiempo_historia is None:
            QtWidgets.QMessageBox.warning(
                self, "Falta OpenSeesPy",
                "Para el análisis tiempo-historia se necesita OpenSeesPy, que en Windows solo "
                "trae su binario para Python 3.12:\n\n"
                "    py -3.12 -m venv .venv\n"
                "    .venv\\Scripts\\python.exe -m pip install -r requirements.txt\n"
                "    .venv\\Scripts\\python.exe main.py\n\n"
                f"Detalle: {ERROR_OPENSEES}")
            return
        self.ui.tabs.setCurrentWidget(self.ui.tabTiempoHistoria)

        # la resistencia de los entrepisos sale de la cortante de diseño del modal espectral
        if self.resultados is None or self.desactualizado:
            self.calcular()
            if self.resultados is None or self.desactualizado:
                return
            self.ui.tabs.setCurrentWidget(self.ui.tabTiempoHistoria)
        self.actualizar_registro()
        if self.sismo is None:
            return
        self.alternar_animacion_th(False)

        progreso = QtWidgets.QProgressDialog("Preparando el modelo en OpenSeesPy...", None, 0, 100, self)
        progreso.setWindowTitle("Análisis tiempo-historia")
        progreso.setWindowModality(QtCore.Qt.WindowModal)
        progreso.setMinimumDuration(0)
        progreso.setMinimumWidth(380)
        progreso.setValue(0)

        def avance(fraccion, texto):
            progreso.setLabelText(texto)
            progreso.setValue(int(100 * fraccion))
            QtWidgets.QApplication.processEvents()

        metodo = list(tiempo_historia.METODOS)[self.ui.cmbMetodo.currentIndex()]
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            self.res_th = tiempo_historia.analizar(
                self.resultados, self.sismo, omega=self.ui.spinOmega.value(),
                alfa=self.ui.spinAlfa.value(), xi=self.ui.spinAmort.value() / 100,
                metodo=metodo, avance=avance)
        except (ValueError, RuntimeError) as error:
            QtWidgets.QMessageBox.warning(self, "No se pudo hacer el análisis", str(error))
            return
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            progreso.close()

        self.th_desactualizado = False
        self.mostrar_resultados_th()
        th = self.res_th
        self.lblEstado.setText("Análisis actualizado")
        self.poner_estado(self.lblEstado, "ok")
        self.ui.statusbar.showMessage(
            f"Tiempo-historia completado en {th['duracion']:.1f} s  ·  {len(th['t']) - 1:,} pasos de "
            f"Newmark  ·  azotea {th['no_lineal']['u_max'][-1] * 100:.2f} cm (no lineal)  ·  "
            f"deriva máxima {th['no_lineal']['deriva'].max():.5f}")
        if self.ui.tabsTH.currentWidget() is self.ui.subRegistro:
            self.ui.tabsTH.setCurrentWidget(self.ui.subRespuesta)

    def marcar_th_desactualizado(self, *_):
        if self.res_th is None or self.th_desactualizado:
            return
        self.th_desactualizado = True
        self.lblEstado.setText("Tiempo-historia desactualizado: presione F6")
        self.poner_estado(self.lblEstado, "desactualizado")

    def mostrar_resultados_th(self):
        th = self.res_th
        t = th["tablas"]
        ui = self.ui
        self.llenar_tabla(ui.tablaResumenTH, tiempo_historia.formatear_resumen(t["Resumen lineal y no lineal"]))
        ui.tablaResumenTH.horizontalHeader().setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeToContents)
        self.llenar_tabla(ui.tablaVerifTH, t["Verificación E.030-2026"])
        cabecera = ui.tablaVerifTH.horizontalHeader()
        cabecera.setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents)
        cabecera.setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
        ui.lblNotaTH.setText(
            f"Límite de deriva para el tiempo-historia: 1.25 × {th['deriva_lim']:g} = "
            f"{th['deriva_lim_th']:.5f} (art. 49.2). Con un solo registro el análisis es de "
            "verificación y referencial: para diseño la norma pide como mínimo siete pares de "
            "registros (art. 47.1) y usar el promedio de los resultados (art. 49.1). El "
            "tiempo-historia complementa al análisis modal espectral, no lo reemplaza (arts. 32.3 y 46.1).")
        por_piso = t["Respuesta por entrepiso"]
        self.llenar_tabla(ui.tablaPisosTH, por_piso, dec=2)
        # encabezados en dos líneas para que entren las 11 columnas
        ui.tablaPisosTH.setHorizontalHeaderLabels([str(c).replace(" (", "\n(") for c in por_piso.columns])
        self.llenar_tabla(ui.tablaDatosTH, t["Datos del análisis"])
        for i in range(ui.tablaDatosTH.rowCount()):
            ui.tablaDatosTH.item(i, 0).setTextAlignment(IZQUIERDA)
            ui.tablaDatosTH.item(i, 0).setToolTip(ui.tablaDatosTH.item(i, 0).text())
        self.llenar_tabla(ui.tablaPeriodosTH, t["Periodos: datos y OpenSees"], dec=3)
        for tabla in self.tablas_th()[1:]:
            self.ajustar_altura(tabla, filas_max=12, fija=False)

        # el lazo histerético empieza en el entrepiso con mayor ductilidad
        combo = ui.cmbPisoHist
        combo.blockSignals(True)
        combo.clear()
        mu = th["no_lineal"]["mu"]
        for i in range(th["n_pisos"]):
            combo.addItem(f"Entrepiso {i + 1}  (μ = {mu[i]:.2f})")
        combo.setCurrentIndex(int(np.argmax(mu)))
        combo.blockSignals(False)

        self.actualizar_tarjetas()

        ui.sliderTiempoTH.blockSignals(True)
        ui.sliderTiempoTH.setRange(0, len(th["t"]) - 1)
        ui.sliderTiempoTH.setSingleStep(10)
        ui.sliderTiempoTH.setPageStep(500)
        ui.sliderTiempoTH.setValue(0)
        ui.sliderTiempoTH.blockSignals(False)
        ui.sliderTiempoTH.setEnabled(True)
        self.indice_th = 0
        self.actualizar_anim_th = None
        ui.btnExportarTH.setEnabled(True)

        self.th_por_dibujar |= {"respuesta", "modelo", "animacion"}
        QtCore.QTimer.singleShot(0, self.dibujar_subpestana_th)

    def dibujar_histeresis(self):
        if self.res_th is None:
            return
        piso = max(self.ui.cmbPisoHist.currentIndex(), 0)
        graficos_th.grafico_histeresis(self.lienzos_th["histeresis"].figura, self.res_th, piso)
        self.lienzos_th["histeresis"].draw_idle()

    def actualizar_tarjetas(self):
        th = self.res_th
        lin, nl = th["lineal"], th["no_lineal"]
        n = th["n_pisos"]
        self.tarjeta_pga(th["sismo"])
        self.poner_tarjeta("azotea", f"{nl['u_max'][-1] * 100:.2f} cm",
                           f"lineal: {lin['u_max'][-1] * 100:.2f} cm")
        deriva, limite = nl["deriva"].max(), th["deriva_lim_th"]
        cumple = deriva <= limite
        self.poner_tarjeta("deriva", f"{deriva:.5f}",
                           f"límite {limite:.5f} · {'CUMPLE' if cumple else 'NO CUMPLE'}",
                           "ok" if cumple else "mal")
        j = int(np.argmax(nl["mu"]))
        fluyen = int(np.sum(nl["mu"] > 1))
        self.poner_tarjeta("ductilidad", f"{nl['mu'][j]:.2f}",
                           f"entrepiso {j + 1} · fluyen {fluyen} de {n}",
                           "aviso" if fluyen else "ok")
        self.poner_tarjeta("cortante", f"{nl['V_max'][0]:,.0f} tonf",
                           f"lineal: {lin['V_max'][0]:,.0f} tonf ({lin['V_max'][0] / nl['V_max'][0]:.1f} veces)")
        self.poner_tarjeta("residual", f"{abs(nl['residual'][-1]) * 100:.2f} cm",
                           "azotea, al terminar el registro")

    def limpiar_resultados_th(self):
        """Deja vacía la parte de resultados de la pestaña (la del registro se mantiene)."""
        self.alternar_animacion_th(False)
        self.res_th = None
        self.th_desactualizado = False
        self.actualizar_anim_th = None
        self.registro_pendiente = True
        self.th_por_dibujar -= {"respuesta", "modelo", "animacion"}
        for tabla in self.tablas_th()[1:]:
            tabla.clear()
            tabla.setRowCount(0)
            tabla.setColumnCount(0)
        self.ui.cmbPisoHist.clear()
        self.ui.btnExportarTH.setEnabled(False)
        self.ui.sliderTiempoTH.setEnabled(False)
        self.ui.lblTiempoTH.setText("t = 0.00 s")
        for clave in ("azotea", "deriva", "ductilidad", "cortante", "residual"):
            self.poner_tarjeta(clave, "—", "Calcular tiempo-historia (F6)")
        mensaje = "Presione Calcular tiempo-historia (F6) para ver este gráfico"
        for nombre in ("desplazamiento", "histeresis", "derivas_th", "cortantes_th", "modelo_th"):
            graficos.mensaje_vacio(self.lienzos_th[nombre].figura, mensaje)
            self.lienzos_th[nombre].draw_idle()
        graficos.mensaje_vacio(self.lienzo_anim_th.figura, mensaje)
        self.lienzo_anim_th.draw_idle()

    def doble_clic_th(self, evento, nombre):
        if evento.dblclick:
            QtCore.QTimer.singleShot(0, lambda: self.ampliar_th(nombre))

    def ampliar_th(self, nombre):
        funcion, fuente, titulo = AMPLIADOS_TH[nombre]
        datos_grafico = self.sismo if fuente == "sismo" else self.res_th
        if datos_grafico is None:
            return
        opciones = {"piso": max(self.ui.cmbPisoHist.currentIndex(), 0)} if nombre == "histeresis" else {}
        self.mostrar_ampliado(funcion, datos_grafico, opciones, titulo)

    # ------------------------------------------------------------------
    # Animación del edificio durante el sismo
    # ------------------------------------------------------------------
    def preparar_animacion_th(self):
        if self.res_th is None:
            return
        modelo = "no_lineal" if self.ui.cmbModeloAnim.currentIndex() == 0 else "lineal"
        figura = self.lienzo_anim_th.figura
        self.actualizar_anim_th = graficos_th.preparar_animacion_th(figura, self.res_th, modelo)
        figura.subplots_adjust(left=0.02, right=0.985, top=0.93, bottom=0.10)
        self.mostrar_instante_th(self.indice_th)

    def alternar_animacion_th(self, activa):
        ui = self.ui
        if activa and self.actualizar_anim_th is not None:
            if self.indice_th >= len(self.res_th["t"]) - 1:
                self.indice_th = 0          # si ya terminó, vuelve a empezar
            self.reiniciar_reloj_th()
            self.temporizador_th.start()
            ui.btnPlayTH.setText("Pausar")
            ui.btnPlayTH.setIcon(icono("pausa"))
        else:
            self.temporizador_th.stop()
            ui.btnPlayTH.blockSignals(True)
            ui.btnPlayTH.setChecked(False)
            ui.btnPlayTH.blockSignals(False)
            ui.btnPlayTH.setText("Reproducir")
            ui.btnPlayTH.setIcon(icono("play"))

    def reiniciar_reloj_th(self, *_):
        """El reloj mide el tiempo real desde que se dio Reproducir o se cambió la velocidad."""
        if self.res_th is not None:
            self.t_inicio_th = self.res_th["t"][self.indice_th]
            self.reloj_th.start()

    def avanzar_animacion_th(self):
        """Avanza al instante que corresponde según el reloj (así va en tiempo real)."""
        if self.actualizar_anim_th is None:
            self.alternar_animacion_th(False)
            return
        velocidad = VELOCIDADES_TH[self.ui.cmbVelocidadTH.currentIndex()]
        t = self.t_inicio_th + velocidad * self.reloj_th.elapsed() / 1000
        i = int(round(t / self.res_th["dt"]))
        ultimo = len(self.res_th["t"]) - 1
        if i >= ultimo:
            i = ultimo
            self.alternar_animacion_th(False)
        self.mostrar_instante_th(i)

    def mostrar_instante_th(self, i):
        self.indice_th = i
        self.actualizar_anim_th(i)
        self.lienzo_anim_th.draw_idle()
        self.ui.sliderTiempoTH.blockSignals(True)
        self.ui.sliderTiempoTH.setValue(i)
        self.ui.sliderTiempoTH.blockSignals(False)
        self.ui.lblTiempoTH.setText(f"t = {self.res_th['t'][i]:.2f} s")

    def mover_tiempo_th(self, valor):
        if self.actualizar_anim_th is None:
            return
        self.mostrar_instante_th(valor)
        if self.temporizador_th.isActive():
            self.reiniciar_reloj_th()

    def cambio_de_subpestana(self, indice):
        if self.ui.tabsTH.widget(indice) is not self.ui.subAnimacion:
            self.alternar_animacion_th(False)
        QtCore.QTimer.singleShot(0, self.dibujar_subpestana_th)

    # ------------------------------------------------------------------
    # Exportación del análisis tiempo-historia
    # ------------------------------------------------------------------
    def exportar_tiempo_historia(self):
        if self.res_th is None:
            return
        if self.th_desactualizado or self.desactualizado:
            respuesta = QtWidgets.QMessageBox.question(
                self, "Resultados desactualizados",
                "Cambiaste datos después del último análisis tiempo-historia.\n"
                "¿Quieres recalcular antes de exportar?",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No | QtWidgets.QMessageBox.Cancel)
            if respuesta == QtWidgets.QMessageBox.Cancel:
                return
            if respuesta == QtWidgets.QMessageBox.Yes:
                self.calcular_tiempo_historia()
                if self.th_desactualizado or self.res_th is None:
                    return

        os.makedirs(DIR_RESULTADOS, exist_ok=True)
        carpeta = QtWidgets.QFileDialog.getExistingDirectory(
            self, "Elige la carpeta donde se guardarán los resultados", DIR_RESULTADOS)
        if not carpeta:
            return

        progreso = QtWidgets.QProgressDialog("Exportando resultados...", None, 0, 5, self)
        progreso.setWindowTitle("Exportar tiempo-historia")
        progreso.setWindowModality(QtCore.Qt.WindowModal)
        progreso.setMinimumDuration(0)
        progreso.setMinimumWidth(380)
        progreso.setValue(0)

        def avance(paso, texto):
            progreso.setLabelText(texto)
            progreso.setValue(paso)
            QtWidgets.QApplication.processEvents()

        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            destino = reportes.exportar_tiempo_historia(self.res_th, carpeta, avance=avance)
        except PermissionError:
            QtWidgets.QMessageBox.warning(self, "No se pudo guardar",
                                          "No hay permiso para escribir en esa carpeta o algún "
                                          "archivo está abierto. Elige otra carpeta.")
            return
        except Exception as error:
            QtWidgets.QMessageBox.critical(self, "Error al exportar", str(error))
            return
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            progreso.close()

        self.ui.statusbar.showMessage(f"Resultados del tiempo-historia exportados en {destino}", 10000)
        caja = QtWidgets.QMessageBox(self)
        caja.setWindowTitle("Exportación terminada")
        caja.setIcon(QtWidgets.QMessageBox.Information)
        caja.setText("Se guardaron los resultados del análisis tiempo-historia:")
        caja.setInformativeText("• Reporte_tiempo_historia.xlsx\n• Reporte_tiempo_historia.pdf\n"
                                f"• figuras/ ({len(graficos_th.FIGURAS_TH)} imágenes PNG)\n"
                                "• animacion_sismo.gif\n• registro/ (archivo original del CISMID)"
                                f"\n\n{destino}")
        abrir = caja.addButton("Abrir carpeta", QtWidgets.QMessageBox.AcceptRole)
        caja.addButton("Cerrar", QtWidgets.QMessageBox.RejectRole)
        caja.exec_()
        if caja.clickedButton() is abrir:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(destino))

    def mostrar_fuente_metodo(self):
        """Fuente del registro sísmico y método numérico del análisis tiempo-historia."""
        datos_reg = self.registro_actual()
        if datos_reg is None:
            return
        reg = datos_reg["reg"]
        caja = QtWidgets.QMessageBox(self)
        caja.setWindowTitle("Tiempo-historia: fuente del registro y método numérico")
        caja.setTextFormat(QtCore.Qt.RichText)
        caja.setText(f"""
<h3>Registro sísmico</h3>
<p><b>{reg['evento']}</b> · {reg['fecha']}, {reg['hora']} (hora local) · {reg['magnitud']}<br>
Estación <b>{reg['codigo']}</b> ({reg['estacion']}): {reg['ubicacion']}<br>
Archivo <b>{reg['archivo']}</b>: componentes EW, NS y UD en cm/s², Δt = {reg['dt']:.3f} s.</p>
<p><b>Fuente:</b> Red Acelerográfica del CISMID (REDACIS), Centro Peruano Japonés de
Investigaciones Sísmicas y Mitigación de Desastres, Facultad de Ingeniería Civil,
Universidad Nacional de Ingeniería.<br>
<a href="{reg['pagina']}">{reg['pagina']}</a></p>
<h3>Método numérico</h3>
<ul>
<li>Modelo en <b>OpenSeesPy</b>: edificio de cortante, una masa por piso y un resorte
(zeroLength) por entrepiso. La rigidez se deduce del modo 1 y se comprueba con los periodos.</li>
<li>Integración paso a paso: <b>método de Newmark</b> de aceleración promedio
(γ = 1/2, β = 1/4, incondicionalmente estable) con Δt = {reg['dt']:.2f} s. Opción:
aceleración lineal (β = 1/6, estable si Δt ≤ 0.551·Tmín).</li>
<li>Análisis no lineal: resortes bilineales (Steel01), Vy = Ω·V diseño, e iteraciones de
<b>Newton-Raphson</b> en cada paso (tolerancia 1e-8 m).</li>
<li>Amortiguamiento de Rayleigh con ξ = 5 % en los modos 1 y 3.</li>
<li>Espectros de respuesta: método exacto para excitación lineal por tramos (Chopra, cap. 5).
Espectro de Fourier: transformada rápida de Fourier (FFT).</li>
</ul>
<p>Norma: NTE E.030-2026 (RM N.° 183-2026-VIVIENDA), capítulo IV, subcapítulo 3 (arts. 46 a 49).</p>""")
        etiqueta = caja.findChild(QtWidgets.QLabel, "qt_msgbox_label")
        if etiqueta is not None:
            etiqueta.setOpenExternalLinks(True)
        caja.exec_()

    # ------------------------------------------------------------------
    # Ayuda
    # ------------------------------------------------------------------
    def mostrar_formato(self):
        QtWidgets.QMessageBox.information(self, "Formato del archivo de datos", """
<p>El archivo puede ser <b>Excel (.xlsx)</b> o <b>CSV</b>. La hoja <b>Modos</b> (o el CSV) debe
tener esta forma:</p>
<table border="1" cellspacing="0" cellpadding="4">
<tr><th>Piso</th><th>Masa (t·s²/m)</th><th>Modo 1</th><th>Modo 2</th><th>Modo 3</th></tr>
<tr><td>5</td><td>27.50</td><td>0.10834</td><td>0.10609</td><td>0.09176</td></tr>
<tr><td>...</td><td>...</td><td>...</td><td>...</td><td>...</td></tr>
<tr><td>1</td><td>31.80</td><td>0.03112</td><td>-0.08102</td><td>0.10415</td></tr>
<tr><td>T (s)</td><td></td><td>0.556</td><td>0.193</td><td>0.126</td></tr>
</table>
<p>La última fila guarda los periodos. En Excel se puede agregar una hoja <b>Parametros</b>
(columnas Parametro y Valor) con Z, U, S, Tp, TL, R0, Ia, Ip, CT, h_piso y deriva_lim.</p>
<p>En la carpeta <b>datos/</b> hay archivos de ejemplo listos para usar.</p>""")

    def acerca_de(self):
        QtWidgets.QMessageBox.about(self, "Acerca de", """
<h3>Análisis Sísmico Modal Espectral y Tiempo-Historia</h3>
<p>Programa para el análisis sísmico de edificios según la NTE E.030-2026 Diseño
Sismorresistente: espectro de diseño, participación de masa, fuerzas y cortantes por
modo, combinación modal, cortante real, derivas y verificaciones de la norma.</p>
<p>Incluye el análisis dinámico tiempo-historia lineal y no lineal con OpenSeesPy frente
al registro del sismo de Pisco 2007 (estación ICA002, CISMID-UNI): acelerograma,
espectro de Fourier, espectros de respuesta, lazos histeréticos, derivas y animación
del edificio durante el sismo.</p>
<p><b>Alumno:</b> Juan Erick Castro Cornejo<br>
<b>Curso:</b> Python + IA para Programación — Entregable N° 2</p>
<p>Hecho con Python, PyQt5, NumPy, pandas, Matplotlib, openpyxl y OpenSeesPy.</p>""")

    def showEvent(self, evento):
        # con el estilo ya aplicado el encabezado de la tabla cambia de alto
        super().showEvent(evento)
        self.ajustar_altura(self.ui.tablaModos, fija=False)

    def closeEvent(self, evento):
        self.temporizador.stop()
        self.temporizador_th.stop()
        super().closeEvent(evento)


def manejar_error(tipo, valor, tb):
    """Muestra los errores inesperados en una ventana en lugar de cerrar el programa."""
    traceback.print_exception(tipo, valor, tb)
    QtWidgets.QMessageBox.critical(None, "Error inesperado",
                                   f"Ocurrió un error:\n\n{valor}\n\n"
                                   "El programa sigue abierto; revisa los datos e inténtalo de nuevo.")


def crear_aplicacion():
    QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling, True)
    QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_UseHighDpiPixmaps, True)
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("et2.analisis.sismico")
        except Exception:
            pass
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Análisis Sísmico Modal Espectral y Tiempo-Historia")
    app.setStyle("Fusion")
    sys.excepthook = manejar_error
    return app


def aplicar_estilos(app):
    """Carga estilos.qss. Las rutas de los íconos se completan con la carpeta recursos."""
    with open(os.path.join(RAIZ, "estilos.qss"), encoding="utf-8") as archivo:
        estilos = archivo.read().replace("@RECURSOS@", DIR_RECURSOS.replace("\\", "/"))
    app.setStyleSheet(estilos)


def main():
    app = crear_aplicacion()
    ventana = VentanaPrincipal()
    # El estilo se aplica con la ventana ya armada para que todos los widgets
    # tengan sus propiedades 'tipo' y 'rol' (definidas en el .ui) al momento de pintarse
    aplicar_estilos(app)
    ventana.showMaximized()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
