# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Spanish (Español): the pages of :mod:`yispm.gui.manual.ch_reference`.
Each page: (the fingerprint of the English page, title, summary, body) — see
:mod:`yispm.gui.manual.translation`."""

PAGES = {
    'reference': (
        'b14d17e925',
        'Referencia',
        'Listas y consultas: cada elemento de menú y cada botón, atajos, unidades, tipos de archivo, solución de problemas, un glosario, cómo está construido el programa, la licencia y cómo citar el programa.',
        """
<p>Páginas para consultar más que para leer de corrido.  Las dos primeras se generan a partir del programa en ejecución cada vez que
se muestran, de modo que siempre coinciden exactamente con él.</p>
"""),
    'reference.menus': (
        'bda96edbbd',
        'Todos los elementos de menú',
        'Cada elemento de cada menú, con su icono, su atajo, su descripción y la página que lo explica.',
        """
<p>Cada elemento de los menús de este programa, tal como está ahora: su icono de la barra de herramientas (si lo tiene), su atajo de teclado, lo que
hace (la descripción del propio programa, que también aparece en la barra de estado al señalarlo) y la página de este manual que
lo explica.</p>
"""),
    'reference.toolbars': (
        '27405be303',
        'Las barras de herramientas',
        'Cada botón de las barras de herramientas principal, de imagen y de curvas, grupo por grupo, con su icono y su descripción.',
        """
<p>Los botones de la barra de herramientas principal y de las dos barras de herramientas contextuales ([[windows.toolbars]]), en el orden y los
grupos del programa (Ver ▸ Personalizar barras de herramientas permite cambiar ambos).  Un botón con lista desplegable muestra su primera herramienta; las demás de
su lista están marcadas con ↳.</p>
"""),
    'reference.shortcuts': (
        '45ddc78984',
        'Atajos de teclado',
        'Todas las combinaciones de teclas del programa y de este manual.',
        """
<h3>Ventana principal</h3>
<table cellspacing="0" cellpadding="4">
<tr><td><k>Ctrl+O</k></td><td>Archivo ▸ Abrir</td></tr>
<tr><td><k>Ctrl+Shift+O</k></td><td>Archivo ▸ Apertura heurística</td></tr>
<tr><td><k>Ctrl+Shift+S</k></td><td>Archivo ▸ Guardar como</td></tr>
<tr><td><k>Ctrl+B</k></td><td>Archivo ▸ Explorador de datos (uno más)</td></tr>
<tr><td><k>Ctrl+C</k></td><td>Edición ▸ Copiar</td></tr>
<tr><td><k>Ctrl+V</k></td><td>Edición ▸ Pegar (una ventana copiada)</td></tr>
<tr><td><k>Ctrl+Shift+V</k></td><td>Edición ▸ Pegar perfil</td></tr>
<tr><td><k>Ctrl+D</k></td><td>Procesar ▸ Duplicar</td></tr>
<tr><td><k>Ctrl+Z</k></td><td>Procesar ▸ Deshacer último proceso</td></tr>
<tr><td><k>F1</k></td><td>Ayuda ▸ Manual del usuario</td></tr>
</table>
<h3>Mientras se trabaja</h3>
<table cellspacing="0" cellpadding="4">
<tr><td><k>Esc</k></td><td>cancelar la herramienta de ratón en curso (zoom, perfil, plano local, seleccionar puntos…)</td></tr>
<tr><td><k>Backspace</k></td><td>eliminar la última área o el último punto dibujados (plano local, seleccionar puntos / áreas, eliminar manchas, filtrar
áreas de la FFT 2D)</td></tr>
<tr><td><k>Shift</k> + arrastrar</td><td>un área cuadrada (zoom) o una línea horizontal / vertical (perfil)</td></tr>
<tr><td><k>Delete</k></td><td>eliminar el texto, el perfil o la marca de localización elegidos en un mapa; un texto o una flecha en un gráfico</td></tr>
<tr><td><k>Arrow keys</k></td><td>mover la línea de perfil dibujada o pulsada en último lugar en un mapa (o su punto pulsado) un píxel de
la imagen, diez con <k>Shift</k>; el cursor o el corte elegido de un mapa de línea / de puerta; recorrer las paletas de la Configuración de la
paleta</td></tr>
<tr><td><k>F2</k></td><td>editar el nombre elegido en la lista de la leyenda (Configuración de dibujo de curvas)</td></tr>
<tr><td><k>F5</k></td><td>explorador de datos: actualizar las carpetas y la lista de archivos</td></tr>
<tr><td><k>Enter</k></td><td>explorador de datos: abrir los archivos seleccionados</td></tr>
</table>
<h3>Este manual</h3>
<table cellspacing="0" cellpadding="4">
<tr><td><k>Ctrl+F</k></td><td>buscar</td></tr>
<tr><td><k>Esc</k></td><td>borrar la búsqueda (en el campo de búsqueda)</td></tr>
<tr><td><k>Alt+Left</k> / <k>Alt+Right</k></td><td>atrás / adelante</td></tr>
<tr><td><k>Ctrl+Page Up</k> / <k>Ctrl+Page Down</k></td><td>página anterior / siguiente del índice</td></tr>
<tr><td><k>Ctrl++</k> / <k>Ctrl+−</k>, <k>Ctrl</k> + rueda</td><td>texto más grande / más pequeño</td></tr>
</table>
"""),
    'reference.units': (
        '32d9408cc4',
        'Unidades, números y escritura de valores',
        'Unidades y prefijos SI, ångström para longitudes cortas, escribir valores con sus unidades, unidades arbitrarias.',
        """
<ul>
<li>Los valores se guardan en <b>unidades SI</b> — m, V, A, S (siemens), Hz, N, s —, convertidos por los lectores de archivos, y se escriben con el
prefijo que les corresponde: f, p, n, µ, m, k, M, G (p. ej. 340 pS, 1.1 mV, 200 nA).</li>
<li><b>Las longitudes por debajo de 1 nm se escriben en ångström</b> (1 Å = 0.1 nm): 0.2125 nm → 2.125 Å, mientras que 2.2 nm sigue en nm; las longitudes
por debajo de 1 µm, en nm.</li>
<li>Donde usted escribe un valor puede añadir su unidad y su prefijo: <i>500 pS</i>, <i>0.7 mV</i>, <i>700 µV</i>, <i>2 nm</i>; escriba
<b>u</b> por µ.  Un número solo está en la unidad mostrada junto al campo (en los gráficos: la unidad que muestra el eje, p. ej. nS).  Un
valor que no se entiende se muestra en rojo.</li>
<li>Una unidad que el programa no conoce (p. ej. una salida de lock-in en unidades arbitrarias) se escribe <b>a.u.</b>; los espectros normalizados
también están en a.u.</li>
<li>Las energías en las ventanas QPI están en meV; los vectores de onda en 1/Å (imágenes pequeñas) o 1/nm, con la convención elegida (2π/λ, 1/λ
o π/λ).</li>
<li>El cuanto de conductancia G₀ = 2e²/h = 77.48 µS; k<sub>B</sub> = 86.17 µeV/K (FWHM del ensanchamiento térmico ≈ 3.5 k<sub>B</sub>T,
p. ej. 1.2 meV a 4 K).</li>
<li>Las alturas se muestran <b>relativas a su mínimo</b> por defecto ([[start.concepts]]).</li>
</ul>
"""),
    'reference.files': (
        '940b8d959e',
        'Archivos que escribe el programa',
        'Los tipos de archivo propios del programa y lo que contiene cada uno.',
        """
<table cellspacing="0" cellpadding="4">
<tr><th align="left">Archivo</th><th align="left">Qué contiene</th><th align="left">Creado por</th></tr>
<tr><td valign="top"><code>Name.yisession</code> + <code>Name_files/</code></td><td>una sesión: la lista de ventanas (texto) y,
en la carpeta, un <code>.yidata</code> por ventana más su cabecera y su configuración como <code>.json</code> legible</td>
<td valign="top">Archivo ▸ Sesión ▸ Guardar</td></tr>
<tr><td valign="top"><code>.yidata</code></td><td>una ventana: sus datos (exactos), la cabecera del archivo y toda la configuración</td>
<td valign="top">Guardar como ▸ Datos SPM procesados; sesiones</td></tr>
<tr><td valign="top"><code>.mpp</code></td><td>una película: sus fotogramas y la configuración de la ventana</td><td valign="top">Crear película;
Guardar como ▸ Película</td></tr>
<tr><td valign="top"><code>.txt</code> / <code>.dat</code> / <code>.matrix</code></td><td>una matriz de datos (con o sin una
cabecera <code>#</code>) o columnas de curvas</td><td valign="top">Guardar como; Exportación por lotes</td></tr>
<tr><td valign="top"><code>.png</code> <code>.tif</code> <code>.jpg</code></td><td>imágenes, con su resolución en ppp</td>
<td valign="top">Guardar como; Exportación por lotes</td></tr>
<tr><td valign="top"><code>.svg</code> <code>.pdf</code></td><td>gráficos vectoriales</td><td valign="top">Guardar como; Exportación por lotes</td></tr>
<tr><td valign="top"><code>.lut</code></td><td>una paleta (puntos de control de rojo, verde, azul)</td><td valign="top">Configuración de la
paleta; Generador de paletas de colores</td></tr>
<tr><td valign="top"><code>.pal</code> <code>.cpal</code></td><td>paletas para otros programas</td><td valign="top">Generador de
paletas</td></tr>
<tr><td valign="top"><code>.yistyle</code></td><td>el aspecto de los gráficos (Configuración de dibujo de curvas)</td><td valign="top">Configuración de dibujo
de curvas ▸ Guardar…</td></tr>
<tr><td valign="top"><code>.yiimagestyle</code></td><td>el aspecto de los mapas (Configuración de dibujo de imagen)</td><td valign="top">Configuración de dibujo
de imagen ▸ Guardar…</td></tr>
<tr><td valign="top"><code>.yifit</code></td><td>sus funciones de ajuste propias</td><td valign="top">Ajuste definido por el usuario ▸ Exportar…</td></tr>
<tr><td valign="top"><code>.stl</code></td><td>un sólido para impresión 3D</td><td valign="top">Configuración 3D ▸ Salida ▸ Guardar STL…</td></tr>
<tr><td valign="top"><code>.csv</code></td><td>un corte de una espectroscopía en línea</td><td valign="top">clic derecho en un gráfico ▸ Exportar</td></tr>
</table>
<p>La configuración del programa (posiciones de las ventanas, últimas elecciones, las opciones de <m>Archivo ▸ Configuración</m>) se guarda en el almacén de configuración del usuario
del sistema operativo, no en archivos junto a los datos.  Las vistas previas del explorador de datos conservadas en disco son pequeños archivos <code>.png</code>
en la carpeta de caché de <m>Configuración ▸ Caché de vistas previas</m> (por defecto, la carpeta de caché local del usuario) —
ninguno de ellos es necesario: borrarlos solo significa volver a dibujar las vistas previas ([[files.representation]]).</p>
<how>
<p>Los archivos <code>.yidata</code> contienen matrices de NumPy y texto JSON — nunca código ejecutable —, por lo que un archivo recibido de otra persona
se puede abrir con seguridad.  El mismo formato lleva las ventanas en el portapapeles (Copiar / Pegar entre instancias del programa en ejecución).</p>
</how>
"""),
    'reference.troubleshooting': (
        '6ce2604169',
        'Solución de problemas y preguntas',
        'Sorpresas frecuentes y qué hacer con ellas.',
        """
<h3>Una herramienta aparece en gris</h3>
<p>No se aplica a la ventana activa ni al gráfico en el que se hizo clic por último: p. ej. herramientas de curvas mientras hay un mapa elegido, herramientas de imagen
sobre un gráfico, herramientas de película fuera de una ventana de película, ajustes sin curvas.  Haga clic en el gráfico adecuado (la barra de herramientas mostrada — de imagen o
de curvas — indica qué tipo está elegido).  La barra de estado suele decir lo que hace falta.</p>
<h3>El mapa es todo de un color</h3>
<p>Unos pocos píxeles extremos estiran la escala de colores.  Doble clic en la barra de color ▸ <i>Saturar cada extremo</i> ([[display.zscale]]),
o elimine los picos ([[process.nonlinear]] ▸ Mediana, [[process.mask]] ▸ valores atípicos), o [[process.equalize]].</p>
<h3>La imagen está inclinada, curvada o con bandas</h3>
<p>[[process.plane]] (inclinación), Ajustar 2.º orden (curvatura), [[process.flatten]] (bandas a lo largo de las líneas de escaneo), Eliminar cicatrices (rayas
cortas).</p>
<h3>El gap de mi espectro no está centrado en 0 V</h3>
<p>Marque <i>Bias auto offset</i> ([[curves.offset]]).  Necesita la corriente registrada con el espectro.</p>
<h3>El ajuste no converge o da resultados absurdos</h3>
<p>Vuelva a <i>Inicializar</i>; reduzca el rango a la característica; fije los parámetros que conozca (temperatura, fondo); añada límites;
revise las dependencias (cerca de 1: fije uno de los parámetros implicados).  Para gaps y resonancias Kondo, pruebe <i>Mejor ajuste</i>.  Vea
[[advanced.fit-results]].</p>
<h3>Una copia vectorial se ve mal en una presentación</h3>
<p>Pegue con Copiar metarchivo mejorado (con escala); desagrúpela para editarla; fije el tamaño del gráfico en cm antes de copiar, en lugar de
escalar la imagen después ([[display.figures]]).</p>
<h3>Pegar aparece en gris</h3>
<p>El portapapeles no contiene una ventana del programa: copie una primero (cualquier orden Copiar lleva su ventana).</p>
<h3>Las vistas previas son lentas</h3>
<p>Los archivos que una carpeta en la nube conserva solo en línea se descargan al previsualizarlos; <i>Detener</i> detiene la lectura; las vistas previas más pequeñas leen los
mismos archivos (lo que lleva tiempo es la lectura).  Una unidad de red inaccesible solo retrasa su propia carpeta.</p>
<h3>Un archivo no se abre</h3>
<p>Consulte <m>Ayuda ▸ Formatos de archivo compatibles</m>.  Si el formato no figura, descríbalo en [[files.heuristic]].  Si
figura y aun así falla, el mensaje tras la carga dice por qué — por favor, comuníqueselo al autor ([[reference.about]]).</p>
<h3>Una sesión se abre sin algunas ventanas</h3>
<p>El archivo <code>.yisession</code> y su carpeta <code>Name_files</code> deben permanecer juntos (misma carpeta, mismo nombre).  Los
archivos de ventana que faltan se enumeran al abrir la sesión.</p>
<h3>Zoom o Perfil rechazan la imagen</h3>
<p>La imagen tiene un eje log10 (Configuración de dibujo de imagen): las herramientas de ratón que dibujan sobre la imagen necesitan ejes lineales.</p>
"""),
    'reference.glossary': (
        'b3167a318b',
        'Glosario',
        'Las palabras físicas y técnicas que se usan en el programa y en este manual.',
        """
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><b>STM</b></td><td>Microscopía de efecto túnel: una punta afilada que recorre una superficie conductora; la corriente
túnel I entre ambas, a un voltaje bias V, depende exponencialmente de su distancia.</td></tr>
<tr><td valign="top"><b>Topografía</b></td><td>la altura Z de la punta registrada mientras la realimentación mantiene constante la corriente
(modo de corriente constante): una imagen de la altura de la superficie convolucionada con sus estados electrónicos.</td></tr>
<tr><td valign="top"><b>Altura constante</b></td><td>la realimentación desactivada y la corriente registrada: una imagen de corriente.</td></tr>
<tr><td valign="top"><b>Voltaje bias (de la muestra)</b></td><td>el voltaje entre la muestra y la punta; un voltaje bias positivo en la muestra sondea los
estados vacíos, uno negativo los estados ocupados.</td></tr>
<tr><td valign="top"><b>Punto de consigna</b></td><td>el voltaje bias y la corriente a los que el lazo de realimentación mantiene la punta antes de un espectro (y
durante un escaneo).</td></tr>
<tr><td valign="top"><b>STS</b></td><td>Espectroscopía de efecto túnel: la corriente o dI/dV medidos mientras se barre el voltaje bias,
con la realimentación abierta — una sonda de la densidad local de estados.</td></tr>
<tr><td valign="top"><b>dI/dV</b>, <b>LDOS</b></td><td>la conductancia diferencial, aproximadamente proporcional a la densidad local de
estados (LDOS) de la muestra a la energía eV.</td></tr>
<tr><td valign="top"><b>Amplificador lock-in</b></td><td>mide dI/dV directamente: se añade al voltaje bias una pequeña modulación sinusoidal (amplitud V<sub>mod</sub>)
y se detecta la componente de la corriente a esa frecuencia.  Ensancha las características aproximadamente en
V<sub>mod</sub>.</td></tr>
<tr><td valign="top"><b>CITS</b>, <b>espectroscopía en rejilla</b></td><td>un espectro en cada punto de una rejilla: mapas de dI/dV a cada
voltaje bias.</td></tr>
<tr><td valign="top"><b>Espectroscopía en línea</b></td><td>espectros a lo largo de una línea: un mapa de la señal frente a la posición y el voltaje bias.</td></tr>
<tr><td valign="top"><b>Ida / vuelta</b></td><td>los dos sentidos de una línea de escaneo o de un barrido.</td></tr>
<tr><td valign="top"><b>Deriva, fluencia</b></td><td>movimientos lentos de la punta respecto a la muestra (deriva térmica, la respuesta retardada
del piezo) que deforman las imágenes.</td></tr>
<tr><td valign="top"><b>AFM</b>, <b>ncAFM (FM-AFM)</b></td><td>Microscopía de fuerza atómica; en su modo de modulación de frecuencia (sin
contacto), el desplazamiento de frecuencia Δf de un cantilever oscilante mide el gradiente de la fuerza.</td></tr>
<tr><td valign="top"><b>KPFM</b>, <b>CPD</b></td><td>Microscopía de fuerza de sonda Kelvin: la diferencia de potencial de contacto entre la punta y la
muestra, el voltaje bias al que la fuerza electrostática es mínima.</td></tr>
<tr><td valign="top"><b>FFT</b></td><td>transformada rápida de Fourier: el contenido de una imagen como frecuencias espaciales; los patrones periódicos dan
puntos.</td></tr>
<tr><td valign="top"><b>Pico de Bragg</b></td><td>un punto de la transformada de Fourier debido a la red atómica (un vector de la red
recíproca).</td></tr>
<tr><td valign="top"><b>QPI</b></td><td>interferencia de cuasipartículas: ondas estacionarias de electrones dispersados por defectos, visibles en mapas
dI/dV; su transformada de Fourier revela la estructura de bandas.</td></tr>
<tr><td valign="top"><b>CDW</b>, <b>PDW</b></td><td>onda de densidad de carga (una modulación periódica de la densidad electrónica, a menudo con una
distorsión de la red); onda de densidad de pares (una modulación periódica del gap superconductor).</td></tr>
<tr><td valign="top"><b>Moiré</b></td><td>el patrón de periodo largo de dos redes ligeramente desajustadas o giradas (p. ej. bicapas
giradas).</td></tr>
<tr><td valign="top"><b>Conmensurado</b></td><td>una modulación cuyo vector de onda es una fracción simple de un vector de la red (Q =
(m/n)·G).</td></tr>
<tr><td valign="top"><b>Gap superconductor Δ</b></td><td>la brecha de energía alrededor del nivel de Fermi de un superconductor, bordeada por
<b>picos de coherencia</b> en ±Δ.</td></tr>
<tr><td valign="top"><b>Γ de Dynes</b></td><td>un ensanchamiento de la densidad de estados BCS debido a la vida media finita de las
cuasipartículas.</td></tr>
<tr><td valign="top"><b>Resonancia Kondo</b></td><td>un pico o valle estrecho en el nivel de Fermi debido al apantallamiento del espín de una impureza magnética
por los electrones de conducción; su anchura da la temperatura Kondo T<sub>K</sub>.</td></tr>
<tr><td valign="top"><b>Factor de Fano q</b></td><td>el cociente entre el efecto túnel hacia un estado discreto y el efecto túnel hacia el continuo: fija
la forma (pico, valle, asimétrica) de una resonancia.</td></tr>
<tr><td valign="top"><b>G₀</b></td><td>el cuanto de conductancia 2e²/h = 77.48 µS.</td></tr>
<tr><td valign="top"><b>RMS</b></td><td>valor cuadrático medio: √(media de los cuadrados) de las desviaciones respecto a la media.</td></tr>
<tr><td valign="top"><b>PSD</b></td><td>densidad espectral de potencia: cómo se reparte la varianza de las alturas entre las frecuencias espaciales.</td></tr>
<tr><td valign="top"><b>Nivel de Otsu</b></td><td>el umbral que mejor separa los valores en dos grupos (varianza máxima entre
ellos).</td></tr>
<tr><td valign="top"><b>Watershed</b></td><td>una segmentación que hace crecer regiones a partir de semillas (cimas) y las separa a lo largo de los
valles.</td></tr>
<tr><td valign="top"><b>Levenberg–Marquardt</b></td><td>el algoritmo iterativo estándar para los ajustes no lineales por mínimos cuadrados.</td></tr>
<tr><td valign="top"><b>χ² reducido</b></td><td>la suma ponderada de los residuos al cuadrado por grado de libertad (vea
[[advanced.fit-results]]).</td></tr>
<tr><td valign="top"><b>a.u.</b></td><td>unidades arbitrarias.</td></tr>
</table>
"""),
    'reference.code': (
        'a68549dba0',
        'Cómo está construido el programa',
        'Para quienes trabajan en el programa: sus partes, sus reglas de diseño, el modelo de datos, dónde está cada función, cómo usarlo desde scripts y cómo mantener al día este manual.',
        """
<p>El programa está escrito en Python con el toolkit Qt (PySide6), pyqtgraph para los gráficos, NumPy y SciPy para los cálculos,
Matplotlib para las fórmulas compuestas y los mapas de colores, y h5py para los archivos HDF5.  Su código está en cuatro partes:</p>
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><code>yispm/core/</code></td><td>el modelo de datos (<code>data.py</code>: ImageData, SpectrumData, GridData, Channel,
Axis), las unidades (<code>units.py</code>), los conjuntos de datos a bytes (<code>serialize.py</code>), las sesiones (<code>session.py</code>).  Sin
código de interfaz.</td></tr>
<tr><td valign="top"><code>yispm/io/</code></td><td>los lectores de archivos, una carpeta por formato de archivo, registrados en
<code>registry.py</code> (detección del formato, <code>load_file</code>); los archivos de este programa (<code>native.py</code>); la Apertura heurística
(<code>heuristic.py</code>).</td></tr>
<tr><td valign="top"><code>yispm/processing/</code></td><td>todos los cálculos, como funciones simples sobre matrices: nivelado y filtros
(<code>image.py</code>, <code>filters.py</code>, <code>defects.py</code>, <code>masks.py</code>), espectros (<code>spectra.py</code>,
<code>lockin.py</code>), Fourier (<code>fourier2d.py</code>), geometría, perfiles, análisis, granos, terrazas, curvatura,
herramientas de gráficos (<code>graphs.py</code>), ajustes
(<code>fitting.py</code>, <code>nonlinear.py</code>, <code>custom_fit.py</code>), picos, gap, Kondo, puerta, QPI, deriva,
Lawler–Fujita, GPA, mapas espectrales, deconvolución de fuerza, KPFM, películas, rejillas.  Sin código de interfaz.</td></tr>
<tr><td valign="top"><code>yispm/gui/</code></td><td>las ventanas: <code>main_window.py</code> (menús, barras de herramientas, área de trabajo),
<code>data_windows.py</code> y <code>line_window.py</code> (las ventanas de datos), un módulo por ventana de herramienta, el portapapeles y la
exportación, las paletas y este manual (<code>manual/</code>).</td></tr>
</table>
<p>Cada página de este manual nombra, en <b>En el código</b>, los módulos de su herramienta.</p>
<h3>Reglas de diseño</h3>
<ol>
<li>Los lectores devuelven los mismos objetos sea cual sea el instrumento; la interfaz y el análisis nunca miran los detalles de un
formato.</li>
<li>Unidades SI en todas partes, convertidas por el lector; las unidades desconocidas son <i>a.u.</i></li>
<li>Imágenes: <code>data[0, 0]</code> es el píxel superior izquierdo tal como se muestra; los escaneos de vuelta ya están reflejados.  Las rejillas son
<code>[y, x, sweep]</code>.</li>
<li>La cabecera completa del archivo se conserva con los datos.</li>
<li><code>core/</code> e <code>io/</code> no usan Qt, por lo que funcionan en scripts.</li>
</ol>
<h3>Desde un script o un cuaderno</h3>
<p><code>from yispm.io import load_file</code><br>
<code>from yispm.processing import subtract_plane, flatten_simple</code><br>
<code>for dataset in load_file("scan.sxm"):</code><br>
<code>&nbsp;&nbsp;&nbsp;&nbsp;print(dataset.summary())</code><br>
<code>&nbsp;&nbsp;&nbsp;&nbsp;z = flatten_simple(subtract_plane(dataset.channels[0].data), "median")</code></p>
<h3>Cómo funciona el historial de procesamiento</h3>
<p>Una ventana de imagen guarda <code>history</code>, la lista de pasos (claves de <code>IMAGE_STEPS</code> en
<code>processing/image.py</code>); <code>apply_history</code> calcula lo que se muestra.  Un nuevo proceso de imagen es una función en
<code>processing/</code>, una entrada en <code>IMAGE_STEPS</code> y una acción de menú en
<code>MainWindow._build_process_menu</code>.  Las ventanas guardan su configuración de visualización en <code>view_state()</code> y la restauran
en <code>apply_view_state()</code>, que usan las copias y las sesiones.</p>
<h3>Mantener al día este manual</h3>
<p>El manual forma parte del programa (<code>yispm/gui/manual/</code>): un módulo por capítulo (<code>ch_*.py</code>), páginas
escritas en HTML con algunos añadidos (<code>markup.py</code>), imágenes de ejemplo creadas con las propias funciones del programa
(<code>figures.py</code>).  <b>Cada cambio del programa actualiza su página</b>: una herramienta nueva recibe su explicación (qué hace,
cómo usarla, cómo funciona, un ejemplo), y cada nuevo elemento de menú se incluye en el <code>where</code> de su página — las pruebas
fallan cuando un elemento de menú no tiene página, cuando un enlace no lleva a ninguna parte o cuando una página nombra otro software.</p>
<p>El manual también está escrito en español y en chino simplificado (<code>translations/es/</code>, <code>translations/zh_CN/</code>,
leídos por <code>translation.py</code>): cada página allí guarda la huella de la página inglesa que traduce.  Una página cuyo
inglés ha cambiado desde entonces se muestra en inglés hasta que se vuelve a traducir — las pruebas enumeran esas páginas, de modo que cada cambio
llega también a las traducciones.</p>
"""),
    'reference.about': (
        '6672c6a39d',
        'Licencia, cita, versión y contacto',
        'Quién hizo el programa y cómo, su licencia de código abierto, cómo citarlo, el software de terceros que utiliza y cómo contactar con el autor.',
        """<p><b>YiSPM</b> {{VERSION}} — Un software para el análisis y procesamiento de datos SPM.</p><p><credit>YiSPM está inspirado en el software WSxM, de renombre mundial (<a href='{{WSXM_URL}}'>{{WSXM_URL}}</a>).</credit></p><p><b>Autor:</b> {{AUTHOR}} ({{AUTHOR_AFFILIATION}})<br><b>Correo electrónico:</b> <a href='mailto:{{AUTHOR_EMAIL}}'>{{AUTHOR_EMAIL}}</a><br><b>Código fuente y actualizaciones:</b> <a href='{{REPOSITORY_URL}}'>{{REPOSITORY_URL}}</a><br><b>DOI:</b> <a href='{{DOI_URL}}'>{{DOI}}</a><br>{{COPYRIGHT}}</p><h3>Licencia</h3><p>YiSPM es <b>software de código abierto</b>, distribuido bajo la <b>{{LICENSE_NAME}}</b>.  Es <i>software libre</i>: puede usarlo para cualquier fin, estudiar cómo funciona, modificarlo y compartirlo, modificado o
no.  Si lo distribuye, o una versión modificada de él, a otras personas:</p>
<ul>
<li>debe seguir bajo la misma licencia (la GNU GPL, versión 3 o cualquier versión posterior), y su código fuente debe ponerse
a disposición junto con él — una versión modificada no puede convertirse en código cerrado;</li>
<li>los avisos de copyright y de licencia deben conservarse intactos: el archivo LICENSE, el aviso al principio de cada archivo fuente y los
avisos que muestra <m>Ayuda ▸ Acerca de</m>;</li>
<li>una versión modificada debe indicar que fue modificada, y cuándo.</li>
</ul>
<p>El autor conserva la autoría del programa: el aviso de copyright con el nombre del autor permanece en cada copia, y cada versión
modificada sigue mostrándolo en su ventana Acerca de.  El autor pide que las versiones modificadas se distribuyan con otro nombre, o que se
identifiquen claramente como versiones modificadas del programa.</p>
<p>El programa se proporciona <b>«tal cual», sin garantía de ningún tipo</b>; en la medida en que lo permita la ley, el autor no es responsable
de ningún daño derivado de su uso.  Compruebe los resultados antes de confiar en ellos, en particular en publicaciones.  Los datos que usted analiza y los resultados que obtiene son suyos y pueden publicarse libremente.  Los términos completos:
<m>Ayuda ▸ Licencia y avisos de terceros</m>.</p>
<h3>Citar el programa</h3>
<p>Si el programa contribuye a su investigación publicada — un artículo, una tesis, un informe, una presentación —, por favor
reconózcalo citando el software (con la versión que utilizó, que muestra <m>Ayuda ▸ Acerca de</m>):</p>
<p style='margin-left:20px'><i>{{CITATION}}</i></p><p><credit>YiSPM está inspirado en el software WSxM, de renombre mundial (<a href='{{WSXM_URL}}'>{{WSXM_URL}}</a>).  Cite también el software WSxM:</credit></p><p style='margin-left:20px'><credit><i>{{WSXM_CITATION}}</i>, DOI: <a href='https://doi.org/{{WSXM_DOI}}'>{{WSXM_DOI}}</a>.</credit></p>
<p>Una cita permite que otros investigadores encuentren el programa y apoya su desarrollo.  La misma petición se muestra cuando el
programa se inicia (<i>Acepto</i> abre el programa, <i>No acepto</i> lo cierra) y, en todo momento, abajo a la izquierda del
área de trabajo.</p>
<h3>Cómo se hizo el programa</h3>
<p>El código fuente de YiSPM se escribió con Claude Code, el asistente de programación con IA de Anthropic (modelo Claude Opus 5.5), bajo la dirección del autor. Las ideas, el diseño y la lógica del software — lo que hace, los métodos científicos que implementa y cómo funciona — son del propio autor.</p>
<h3>Software de terceros</h3>
<p>Python, Qt for Python (PySide6) y Qt, pyqtgraph, NumPy, SciPy, Matplotlib, h5py y sus dependencias no forman parte
del programa y siguen bajo sus propias licencias (enumeradas en la misma ventana).  Los nombres de software, instrumentos y empresas de
<m>Ayuda ▸ Formatos de archivo compatibles</m> pertenecen a sus propietarios y solo identifican los formatos de archivo que se leen.</p>
<h3>Versión</h3>
<p>La versión tiene dos números, x.y (p. ej. «1.0»).  <m>Ayuda ▸ Acerca de</m> la muestra.</p>
<h3>Sugerencias, preguntas e informes de errores</h3>
<p>Son muy bienvenidos — el autor lee cada mensaje: véase [[reference.feedback]] (<m>Ayuda ▸ Comentarios e informes de errores</m>).</p>
"""),
    'reference.feedback': (
        '0e941a9c64',
        'Sugerencias, preguntas e informes de errores',
        'Sus sugerencias, preguntas e informes de errores son muy bienvenidos: cómo enviarlos y qué ayuda más.',
        """<p>Las sugerencias, preguntas e informes de errores son <b>muy bienvenidos</b> y ayudan a mejorar aún más el programa: el autor lee cada mensaje.  Escriba a <a href='mailto:{{AUTHOR_EMAIL}}'>{{AUTHOR_EMAIL}}</a>, o use <m>Ayuda ▸ Comentarios e informes de errores</m>: abre su programa de correo con un mensaje listo para escribir — dirigido al autor, con un esquema para rellenar, la versión del programa y los datos de su ordenador y, tras archivos que no se pudieron abrir, sus mensajes de error.</p>
<h3>Un informe de error</h3>
<ul>
<li>qué hizo (los elementos de menú, los ajustes), qué esperaba y qué ocurrió en su lugar;</li>
<li>un <b>archivo de datos</b> que muestre el problema, si puede compartirlo: un archivo que no se abre, o que se abre con
valores erróneos, es el informe más útil de todos — así se puede corregir el lector de su formato;</li>
<li>una captura de pantalla de la ventana, y el texto de cualquier mensaje de error (<k>Ctrl+C</k> copia el texto de una
ventana de mensaje);</li>
<li>la versión y su sistema — <m>Ayuda ▸ Comentarios e informes de errores</m> los escribe por usted (la versión también
aparece en <m>Ayuda ▸ Acerca de</m>).</li>
</ul>
<h3>Una sugerencia</h3>
<p>Una herramienta, un formato de archivo, un análisis o una mejora que le gustaría: descríbala y explique cómo ayudaría a
su trabajo.  Un ejemplo — una figura de un artículo, un archivo, la referencia de un método — ayuda a hacerlo bien.</p>
<h3>Una pregunta</h3>
<p>Cualquier cosa sobre el uso del programa, sus herramientas o los métodos en los que se basan.  Puede que este manual ya
la responda: pruebe su búsqueda (<k>Ctrl+F</k>), y [[reference.troubleshooting]].</p>
<tip>Los informes de errores y las sugerencias también pueden publicarse en la página de GitHub del programa, donde otros pueden seguirlos: <a href='{{REPOSITORY_URL}}/issues'>{{REPOSITORY_URL}}/issues</a>.</tip><note>Si no se abre ningún programa de correo (p. ej. con un correo web), <i>Copiar mensaje</i> copia la dirección, el asunto y el mensaje: péguelos en un correo nuevo.</note>"""),
}
