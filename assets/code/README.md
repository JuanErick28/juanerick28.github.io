# Análisis sísmico modal espectral y tiempo-historia — interfaz PyQt5

**Alumno:** Juan Erick Castro Cornejo
**Curso:** Python + IA para Programación — Entregable N° 2, Caso N° 1 (Interfaces GUI)
**Norma:** NTE E.030 Diseño Sismorresistente 2026 (RM N.° 183-2026-VIVIENDA)

Programa de escritorio para el análisis sísmico de edificios según la NTE E.030-2026. Es el
análisis del Entregable 1 llevado a una ventana diseñada en Qt Designer: se ingresan los datos a mano o desde
un archivo, se calcula, se revisan los resultados (tablas, gráficos y animación de los modos) y se exportan a
Excel, PDF, PNG y GIF.

Además tiene una pestaña de **análisis dinámico tiempo-historia** con OpenSeesPy: el edificio se somete al
registro del **sismo de Pisco del 15 de agosto de 2007** medido en Ica por el CISMID-UNI, con un modelo lineal
y otro no lineal, y se ve cómo se mueve durante el sismo.

## Cómo ejecutar

OpenSeesPy 3.8 solo trae su binario para **Python 3.12** en Windows, así que el programa se ejecuta con un
entorno de Python 3.12:

```bash
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

La ventana abre con el edificio de 5 pisos del Entregable 1 cargado; con **Calcular** (F5) se obtiene el
análisis modal espectral y con **Tiempo-historia** (F6) el análisis tiempo-historia. Probado en Windows 11 con
Python 3.12.10, PyQt5 5.15 y OpenSeesPy 3.8. Si OpenSeesPy no está instalado, el programa abre igual y solo
avisa al pedir el análisis tiempo-historia.

## Organización

- `main.py` — punto de entrada. Arma la ventana y conecta botones, menús, tablas y listas con las funciones.
- `ui/ventana_principal.ui` — diseño en Qt Designer. `ui/ventana_principal_ui.py` es el código generado con
  `pyuic5 ui/ventana_principal.ui -o ui/ventana_principal_ui.py`.
- `logica/analisis_sismico.py` — funciones del análisis modal espectral (las del Entregable 1) y `analizar()`.
- `logica/datos.py` — lectura y validación de archivos Excel/CSV.
- `logica/graficos.py` — gráficos con formato de Excel y animación de los modos.
- `logica/reportes.py` — reportes en Excel y PDF, figuras PNG y animaciones GIF.
- `logica/registro_sismico.py` — lectura del acelerograma del CISMID, espectro de Fourier, espectros de
  respuesta, intensidad de Arias y escalamiento del art. 47.5.
- `logica/tiempo_historia.py` — modelo del edificio en OpenSeesPy y análisis tiempo-historia lineal y no lineal.
- `logica/graficos_th.py` — gráficos del análisis tiempo-historia y animación del edificio durante el sismo.
- `estilos.qss` y `recursos/` — tema visual, logo e íconos.
- `datos/` — edificios de ejemplo (5 pisos en Excel y CSV, 8 pisos en Excel).
- `datos/registros/` — registro del sismo de Pisco 2007 (archivo original del CISMID) y su ficha de fuente.
- `resultados/` — reportes exportados con el programa: análisis modal espectral de los dos edificios y
  análisis tiempo-historia del edificio de 5 pisos.
- `infografia/` — láminas con el funcionamiento del código y los resultados.

## Entradas

- Listas desplegables de zona, categoría, suelo y sistema estructural, que llenan Z, U, S, Tp, TL, R0, CT y la
  deriva límite con los valores de la norma (se pueden corregir a mano).
- Factores Ia e Ip (R = R0·Ia·Ip), número de pisos y de modos, altura de entrepiso.
- Tabla editable con las formas de modo, masas y periodos, o el botón **Cargar datos desde archivo**.

El archivo de datos (hoja `Modos` en Excel, o un CSV) tiene una fila por piso, del último al primero, con las
columnas `Piso`, `Masa (t·s²/m)`, `Modo 1`, `Modo 2`… y una última fila `T (s)` con los periodos. En Excel se
puede agregar una hoja `Parametros` con Z, U, S, Tp, TL, R0, Ia, Ip, CT, h_piso y deriva_lim.

### Valores de la NTE E.030-2026

- Perfiles de suelo S0 a S4 (art. 14, Tabla N° 2). Para S2 y S3, sin el dato de Vs30, se usan el mayor S del
  intervalo y TP = 0.6 s, TL = 2.0 s (S2) o TP = 0.9 s, TL = 1.6 s (S3), como indica la nota de las Tablas N° 4
  y 5. En la zona 4 el suelo S4 exige un análisis de respuesta de sitio y el programa pide ingresar S a mano.
- Factor C de la Tabla N° 6 con el tramo nuevo C = 1 + 7.5·T/TP para T < 0.2·TP, y C = 2.5 hasta TP en el
  análisis estático (arts. 18.3 y 34.1).

## Resultados del edificio de 5 pisos

| Resultado | Valor |
|:--|--:|
| Cortante real en la base | 850.92 tonf |
| Cortante dinámica en la base (Vrnc_h) | 141.82 tonf |
| Masa participativa (3 modos) | 98.82 % |
| Deriva máxima (piso 1) | 0.00593 ≤ 0.007 |
| Desplazamiento de la azotea | 5.99 cm |
| Factor de escala por cortante mínima | 1.124 |

Son los mismos valores del Entregable 1 (sus tres periodos caen fuera del tramo nuevo T < 0.2·TP). El edificio
de 8 pisos (dual, irregular en planta, 4 modos) da una cortante real en la base de 3 127.24 tonf y una deriva
máxima de 0.00522; sus modos 3 y 4 sí caen en el tramo nuevo de la Tabla N° 6.

---

## Trabajo extra: análisis tiempo-historia con el registro del sismo de Pisco 2007

### Registro sísmico y fuente

| Dato | Valor |
|:--|:--|
| Sismo | Pisco, 15 de agosto de 2007, 18:40:58 hora local, Mw 7.9 |
| Estación | ICA002 — Universidad Nacional San Luis Gonzaga de Ica (a unos 120 km del epicentro) |
| Componentes | NS (PGA 333.66 cm/s² = 0.340 g), EW (272.82 cm/s²) y UD (192.04 cm/s²) |
| Datos | 21 807 aceleraciones cada 0.01 s (218 s), corregidas por línea base y filtradas por el CISMID |
| Fuente | Red Acelerográfica del CISMID-UNI (REDACIS) |
| Página del sismo | https://www.cismid.uni.edu.pe/ceois/redacis/red/sismo.php?event=2OfGDaX9Cl |

El archivo `datos/registros/ICA002_20070815184058.txt` es el mismo que se descarga de esa página, sin cambios.
En `datos/registros/FUENTE_DEL_REGISTRO.md` están los pasos para encontrarlo en la base de datos del CISMID,
el enlace de descarga directa y la huella SHA-256 del archivo. Con **Cargar registro** se puede usar cualquier
otro registro de la misma base de datos (por ejemplo, las estaciones de Lima del mismo sismo).

### Qué hace la pestaña «Tiempo-historia · Pisco 2007»

| Subpestaña | Contenido |
|:--|:--|
| Registro sísmico | Acelerogramas de las tres componentes con el PGA y la duración significativa, espectro de Fourier con las frecuencias del edificio, espectros de respuesta (ξ = 5 %) frente al espectro de la E.030-2026, y la ficha del registro con su fuente |
| Respuesta del edificio | Desplazamiento de la azotea en el tiempo, lazo histerético de cada entrepiso, derivas y cortantes máximas comparadas con los límites de la norma y con el análisis modal espectral |
| Animación del sismo | El pórtico moviéndose en tiempo real (o más lento o más rápido) junto con el acelerograma y el desplazamiento de la azotea. El suelo y la base del edificio se desplazan con el movimiento del terreno, el edificio se deforma respecto a su base y las columnas cambian de color cuando el entrepiso fluye |
| Resultados y verificación E.030-2026 | Resumen lineal y no lineal, verificaciones de los arts. 47 a 51 y respuesta máxima de cada entrepiso |
| Modelo y método numérico | Parámetros del análisis, método de integración, periodos del modelo frente a los datos y dibujo del modelo |

Las seis tarjetas de arriba muestran los resultados principales y **Exportar** guarda el reporte en Excel y PDF,
las figuras, la animación del edificio en GIF y una copia del registro original.

### Modelo en OpenSeesPy

- **Edificio de cortante:** una masa por piso (diafragma rígido, art. 30.3) y un resorte `zeroLength` por
  entrepiso, en unidades de tonf, m y s.
- **Rigidez de cada entrepiso, deducida del modo 1:** las fuerzas de inercia del modo, ω1²·m·φ, sumadas desde el
  piso hacia arriba dan la cortante del entrepiso. Dividida entre el desplazamiento relativo del modo da su
  rigidez:

  ```
  k_i = ω1² · Σ(j ≥ i) m_j·φ_j  /  (φ_i − φ_i-1)
  ```

  El análisis de autovalores de OpenSees da después 0.556, 0.193 y 0.124 s, frente a 0.556, 0.193 y 0.126 s de
  los datos, así que el modelo representa bien al edificio.
- **Análisis lineal:** resortes elásticos (`Elastic`).
- **Análisis no lineal:** resortes bilineales `Steel01`. La resistencia de cada entrepiso es Vy = Ω·V diseño,
  con V diseño la cortante del análisis modal espectral escalada a la cortante mínima (art. 44) y la
  sobrerresistencia Ω = 2.5. La rigidez después de la fluencia es α·k, con α = 0.03.
- **Amortiguamiento:** de Rayleigh, con ξ = 5 % en los modos 1 y 3, que es el máximo del art. 48.5.

### Método numérico

| Paso | Método |
|:--|:--|
| Integración en el tiempo (art. 46.2) | **Método de Newmark de aceleración promedio** (γ = 1/2, β = 1/4), incondicionalmente estable, con Δt = 0.01 s (el del registro): 21 806 pasos. Se puede elegir también Newmark de **aceleración lineal** (β = 1/6), estable si Δt ≤ 0.551·Tmín; aquí Δt/Tmín = 0.118 |
| Iteración en cada paso | **Newton-Raphson** hasta que el incremento de desplazamientos sea menor que 1e-8 m (`NormDispIncr`); si no converge, el paso se divide en 10 o 20 subpasos |
| Espectros de respuesta | Método exacto para una excitación lineal por tramos (Chopra, *Dinámica de estructuras*, cap. 5), para todos los periodos a la vez con NumPy |
| Espectro de Fourier | Transformada rápida de Fourier (`numpy.fft`), suavizada con un promedio móvil de 0.2 Hz |
| Intensidad de Arias | Ia = π/(2g)·∫a² dt; la duración significativa es el tiempo entre el 5 % y el 95 % de Ia |
| Velocidad y desplazamiento del suelo | Doble integración (regla del trapecio) con un filtro pasa altos de 0.1 Hz que corrige la línea base: PGV = 63.1 cm/s y PGD = 25.3 cm en NS. Este desplazamiento mueve la base en la animación |
| Escalamiento (art. 47.5) | Factor con el que el espectro SRSS de las componentes NS y EW no queda por debajo del espectro de la E.030 con R = 1 entre 0.2·T1 y 1.5·T1 |

Los espectros de respuesta del programa coinciden con los que publica el CISMID para la misma estación (pico
NS ≈ 1.30 g en T ≈ 0.49 s y EW ≈ 0.91 g en T ≈ 0.72 s). Los dos métodos de Newmark dan prácticamente los mismos
resultados.

### Resultados con el registro real (componente NS)

| Resultado | Lineal | No lineal |
|:--|--:|--:|
| Desplazamiento máximo de la azotea | 10.85 cm | 5.53 cm |
| Cortante basal máxima | 1 474 tonf (0.97 P) | 415 tonf (0.27 P) |
| Deriva máxima | 0.01026 (piso 1) | 0.00658 (piso 1) |
| Ductilidad máxima μ | — | 2.54 (entrepiso 2) |
| Desplazamiento residual de la azotea | 0.05 cm | 1.54 cm |

- **Verificación de la norma:** la deriva no lineal, 0.00658, cumple el límite del tiempo-historia,
  1.25 × 0.007 = 0.00875 (art. 49.2).
- **Fluencia:** los cinco entrepisos fluyen. Sin esa fluencia, el edificio tendría que resistir 3.6 veces más
  cortante.
- **Registro frente al espectro de diseño:** en el periodo del edificio (0.556 s), la componente NS del registro
  de Ica (Sa = 1.05 g) supera en 30 % al espectro elástico de diseño de la E.030-2026 para suelo S1 (0.81 g).
- **Componente EW:** pasa lo contrario que con la NS. La respuesta no lineal es mayor que la lineal (deriva
  0.0131, μ = 4.7), porque al fluir el periodo del edificio se alarga hacia el pico del espectro EW
  (T ≈ 0.72 s). Por eso no basta con suponer que los desplazamientos lineales y no lineales son iguales.
- **Registro escalado según el art. 47.5:** el factor es 1.677. Lo controla un valle del espectro en T = 0.12 s,
  así que en el periodo del edificio el registro queda mucho más exigente que el espectro. Con él la deriva no
  lineal llega a 0.0189 y no cumple.

### Alcance y limitaciones

- **Un solo registro:** se usa un par de componentes. Para fines de diseño la norma pide como mínimo siete pares
  de registros (art. 47.1) y el promedio de sus resultados (art. 49.1). Este análisis es de verificación y
  complementa al modal espectral; no lo reemplaza (arts. 32.3 y 46.1).
- **Modelo plano:** cada componente se aplica sola en la dirección de análisis. En un modelo 3D las dos
  componentes actúan a la vez (art. 28.6).
- **Ley bilineal simple:** el modelo `Steel01` no representa la degradación de rigidez y resistencia ni el
  estrechamiento de los lazos que pide el art. 48.2. Tampoco se considera el efecto P-Δ.
- **Resistencia estimada:** Ω es una estimación. La resistencia real sale del diseño de los elementos.

## Referencias

- NTE E.030 Diseño Sismorresistente, Reglamento Nacional de Edificaciones (RM N.° 183-2026-VIVIENDA).
- Chopra, A. K. *Dynamics of Structures*. Pearson.
- CISMID-UNI, Red Acelerográfica (REDACIS): https://www.cismid.uni.edu.pe/ceois/redacis/red/
- McKenna, F. et al. OpenSees / OpenSeesPy: https://openseespydoc.readthedocs.io
