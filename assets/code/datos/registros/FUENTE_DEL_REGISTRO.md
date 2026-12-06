# Fuente del registro sísmico

El análisis tiempo-historia usa el acelerograma del **sismo de Pisco del 15 de agosto de 2007**
registrado en la estación **ICA002** de la Red Acelerográfica del CISMID-UNI. El archivo se
descargó de la base de datos pública del CISMID y se guarda en esta carpeta **sin ningún cambio**.

| Dato | Valor |
|:--|:--|
| Sismo | Pisco, 15/08/2007, 18:40:58 hora local, Mw 7.9 (IGP) |
| Epicentro (según el archivo) | −13.67°, −76.76° · profundidad 40 km |
| Estación | ICA002 — UNICA, Universidad Nacional San Luis Gonzaga de Ica (−14.088°, −75.732°, 409 m s. n. m.) |
| Distancia epicentral | 120 km aproximadamente |
| Instrumento | RION SM-10B · 100 muestras por segundo (Δt = 0.01 s) |
| Archivo | `ICA002_20070815184058.txt` · 21 807 datos · 218.06 s · componentes EW, NS y UD en cm/s² |
| Aceleraciones máximas | EW −272.82 · NS 333.66 · UD 192.04 cm/s² |
| Procesamiento (según el archivo) | Corregido por línea base y filtrado pasa banda de 0.01 a 25 Hz |
| Institución | Centro Peruano Japonés de Investigaciones Sísmicas y Mitigación de Desastres (CISMID), Facultad de Ingeniería Civil, Universidad Nacional de Ingeniería |
| Red | Red Acelerográfica del CISMID (REDACIS) |
| Página del sismo | https://www.cismid.uni.edu.pe/ceois/redacis/red/sismo.php?event=2OfGDaX9Cl |
| Descarga directa | https://www.cismid.uni.edu.pe/ceois/redacis/red/newdownload.php?download1=2OfGDaX9Cl&download2=ICA002_20070815184058 |
| Fecha de descarga | 2 de diciembre de 2026 |
| SHA-256 del archivo | `b597bdd5e5f658b1883716aa9c8bccfd5332ee0aeab0cbb745ab0630d500a0d3` |

## Cómo llegar al registro desde la página del CISMID

1. Entrar a la base de datos de la red: https://www.cismid.uni.edu.pe/ceois/redacis/red/
2. Abrir la pestaña **Registros de aceleración** y escribir `2007-08-15` en el filtro.
3. En el sismo del 15/08/2007 (18:40:58, Mw 7.9) aparecen las estaciones que lo registraron.
   En **Universidad Nacional San Luis Gonzaga de Ica - UNICA (ICA002)** está el enlace
   «Descargar archivo de datos».

En la misma página están los registros de CAL001 (Callao), LIM001 (CISMID, Rímac),
LIM004 (La Molina) y AQP002 (Arequipa), y un ZIP con todas las estaciones (incluye además
LIM003, San Isidro). Cualquiera de esos archivos se puede abrir en el programa con el botón
**Cargar registro...** porque tienen el mismo formato.

## Archivos de esta carpeta

- `ICA002_20070815184058.txt` — registro original del CISMID (cabecera con los datos de la
  estación y del sismo, y cuatro columnas: T, EW, NS, UD).
- `ICA002_20070815184058_ACC.png` — figura que el CISMID publica junto con el registro
  (acelerogramas, espectros de Fourier y espectros de respuesta con 5 % de amortiguamiento).
  Sirve para comparar con los gráficos del programa: el pico del espectro NS (≈ 1 300 cm/s² en
  T ≈ 0.5 s) y el del EW (≈ 900 cm/s² en T ≈ 0.7 s) coinciden con los que calcula el programa.

## Notas

- La cabecera del archivo indica magnitud 7.0 ML, que fue el valor preliminar del IGP; la base de
  datos del CISMID lista el evento como Mw 7.9.
- El análisis usa el registro tal como viene. Para obtener la velocidad y el desplazamiento del suelo
  se integra la aceleración con un filtro pasa altos de 0.1 Hz, que corrige la deriva de la línea
  base: PGV = 63.1 cm/s y PGD = 25.3 cm en NS; 38.7 cm/s y 12.6 cm en EW. El desplazamiento del suelo
  se usa en la animación para mover la base del edificio.
