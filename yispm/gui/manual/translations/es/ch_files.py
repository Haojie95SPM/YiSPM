# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Spanish (Español): the pages of :mod:`yispm.gui.manual.ch_files`.
Each page: (the fingerprint of the English page, title, summary, body) — see
:mod:`yispm.gui.manual.translation`."""

PAGES = {
    'files': (
        '709d7c4eb6',
        'Archivos y datos',
        'Leer datos, explorar carpetas, guardar, exportar, sesiones, copiar y pegar, y la configuración del programa.',
        """
<p>Cómo entran los datos (el explorador, Archivo ▸ Abrir, Apertura heurística), cómo salen los resultados (Guardar como, Exportación por lotes, el
portapapeles) y cómo se conserva todo un trabajo (sesiones).  La última página trata de la configuración que decide cómo
se muestran los datos al abrirse.</p>
"""),
    'files.formats': (
        'edc5998fc2',
        'Datos compatibles',
        'Los tipos de datos que lee el programa y dónde encontrar la lista de formatos de archivo.',
        """
<p>El programa lee los archivos de los programas de adquisición y de análisis de muchos microscopios de sonda de barrido; la
lista completa — el software, el tipo de datos y las extensiones de archivo — está en <m>Ayuda ▸ Formatos de archivo compatibles</m>,
una fila por software con cada uno de sus formatos en una línea.  Los formatos marcados como <i>experimental</i> se escribieron a
partir de su documentación sin suficientes archivos de ejemplo para comprobar todos los casos.  Los formatos menos comunes solo
figuran allí por sus extensiones de archivo, bajo la tabla (<code>.asd</code>, <code>.bcr</code>, <code>.gsf</code>,
<code>.gwy</code>, <code>.nc</code>, <code>.pxp</code>, <code>.1fl</code> / <code>.tfr</code>…): sus lectores también son
experimentales — abra esos archivos como cualquier otro y compruebe el resultado (tamaños, unidades) con el software que los
escribió.</p>
<h3>Mapas de fuerza guardados punto a punto</h3>
<p>Algunos programas de AFM guardan un mapa de fuerza como un archivo de texto por punto (curvas fuerza–distancia separadas por
comas, cada una con su número de punto y su X, Y).  Cada uno de esos archivos se abre como una curva de fuerza; para ver el
<b>mapa</b>, ponga los archivos del mapa en un mismo archivo <code>.zip</code> (cualquier nombre, se admiten carpetas) y abra ese
archivo: se abre como una ventana de rejilla — las curvas colocadas según sus posiciones (la fila de arriba en la Y más alta),
sobre un eje Z común, y los puntos nunca medidos quedan vacíos.  La calibración escrita en los archivos (constante elástica,
sensibilidad de deflexión) pasa a [[advanced.nanomechanics|Análisis nanomecánico]], salvo si es el valor por defecto 1 del
programa de adquisición (sin calibrar): entonces indique allí la suya.</p>
<h3>Matrices e imágenes</h3>
<p>También se leen como datos: las <b>matrices</b> guardadas por programas numéricos — archivos <code>.npy</code> (una matriz), <code>.npz</code> (varias,
cada una con nombre) y <code>.mat</code> (versiones 5 a 7.2; los archivos de la versión 7.3 se distinguen: guárdelos como versión 7) —
y las <b>imágenes corrientes</b>: <code>.png</code>, <code>.jpg</code>, <code>.tif</code>, <code>.bmp</code>,
<code>.webp</code>, <code>.gif</code>.  No llevan calibración: longitudes en píxeles (o puntos), valores tal como están guardados.  Una
matriz de un eje da curvas (frente a una matriz de la misma longitud con nombre de X — <i>x</i>, <i>bias</i>,
<i>v</i>, <i>energy</i>, <i>z</i>… — cuando la hay), de dos ejes una imagen (o curvas, cuando solo tiene unas pocas columnas:
la primera es su X), de tres una pila de mapas (el eje más corto, primero o último, son las capas); una matriz compleja,
sus partes real e imaginaria; los campos de una estructura se llaman <i>s.field</i>, y los números y textos sueltos van a la pestaña
Info.  Una imagen conserva sus valores de <b>16 bits</b> (0 … 65535), una en escala de grises da <i>Intensity</i>, una en color
<i>Grey</i>, <i>Red</i>, <i>Green</i> y <i>Blue</i>; se aplica la <b>orientación</b> (EXIF) de una fotografía; un TIFF de
números de 32 o 64 bits (el de un programa de medida) se lee exactamente; un GIF animado o un TIFF de varias páginas se abre como
película.  <code>.1fl</code> / <code>.tfr</code>: los mapas dI/dV (una capa por voltaje bias) y las topografías de un laboratorio, en cuentas
brutas.  <code>.uds</code>, <code>.apws</code>, <code>.scplot</code>: los datos, espacios de trabajo y gráficos de otro programa de
análisis — una pila de mapas se abre como rejilla (sus capas a lo largo del voltaje bias), una capa como imagen, las curvas en una ventana de
curvas, cada elemento de un espacio de trabajo en su propia ventana.  Los archivos binarios <code>.uds</code> más antiguos se abren tal cual;
los más recientes son archivos HDF5, leídos con el paquete <i>h5py</i> de Python (instalado con el programa; cuando
falta, el programa lo indica).</p>
<h3>Datos de texto genéricos</h3>
<p>Los archivos <code>.dat</code> y <code>.txt</code> de <b>números en columnas</b>, escritos por cualquier programa — un programa de
medida, una hoja de cálculo, un script — se abren como <b>curvas</b>, con o sin cabecera (en <m>Ayuda ▸ Formatos de archivo compatibles</m> por sus extensiones, bajo la tabla).  Los archivos de los programas de los microscopios con estas extensiones se
reconocen primero, por cómo empiezan; este lector toma los demás.</p>
<ul>
<li><b>Los números</b>: la serie más larga de líneas de números, con la misma cantidad en cada línea.  Los tabuladores, puntos y coma, comas o espacios
entre ellos se detectan solos, y también una <b>coma decimal</b> (<code>0,25;1,5</code>).  Un campo vacío es un
valor ausente; una columna sin ningún número se omite.</li>
<li><b>La cabecera</b>: las líneas anteriores a los números (se quitan las marcas de comentario <code>#</code>, <code>%</code>, <code>!</code>, <code>;</code>,
<code>//</code>).  La última nombra las columnas cuando tiene un nombre por columna, con sus
<b>unidades entre paréntesis o corchetes</b> — <code>Bias (V)</code>, <code>Current [nA]</code> — o en una línea propia bajo los nombres
(<code>V  A</code>).  Las líneas <code>key: value</code> y <code>key = value</code>, las demás líneas y las que siguen a
los números van a la pestaña Info.</li>
<li><b>Las curvas</b>: la primera columna es su X cuando va en un solo sentido, o de ida y vuelta (el barrido de ida y el de
vuelta, divididos como en cualquier espectro), o tiene nombre de X (<i>Bias</i>, <i>Voltage</i>, <i>Energy</i>,
<i>Z</i>, <i>Distance</i>, <i>Time</i>…); si no, cada columna es una curva frente al número de punto.  Los valores con una
unidad con prefijo se guardan en la unidad propiamente dicha (nA → A), para que los ejes los escriban con el prefijo que les corresponde.
Las columnas sin nombre se llaman <i>Column 1</i>, <i>Column 2</i>…</li>
<li>Unas pocas <b>filas</b> largas de números sin nombres (<code>x1 x2 x3…</code> y luego <code>y1 y2 y3…</code>): cada fila es una
curva.  Una tabla ancha de números solos (más de 64 columnas y 8 filas, sin nombres) es una <b>matriz de datos</b>: se abre como
imagen, con su primera fila arriba y longitudes en píxeles.</li>
<li>Los datos de curvas propios del programa (<m>Archivo ▸ Guardar como</m> ▸ datos con cabecera) se vuelven a abrir así, con sus nombres
y unidades.</li>
</ul>
<tip>Un archivo de texto que el programa no entiende por sí solo (números mezclados con palabras, varias tablas…): <m>Archivo ▸ Apertura heurística</m> lo lee a partir de la estructura que usted describa.</tip>
<h3>Tipos de datos</h3>
<table cellspacing="0" cellpadding="4">
<tr><th align="left">Tipo</th><th align="left">Ejemplos</th><th align="left">Se abre en</th></tr>
<tr><td valign="top">Imágenes</td><td>topografía (Z), corriente, mapas dI/dV, altura AFM, amplitud, fase, error, fuerza
lateral, desplazamiento de frecuencia…; ida y vuelta; un escaneo detenido muestra las líneas escaneadas</td><td valign="top">[[windows.image]]</td></tr>
<tr><td valign="top">Espectros</td><td>I(V), dI/dV(V), Z(V), I(z), el desplazamiento de frecuencia del AFM sin contacto frente al voltaje bias
(Δf(V), para KPFM) y la distancia (Δf(z), para la fuerza), curvas de fuerza, barridos de otras magnitudes, series
temporales</td><td valign="top">[[windows.curves]]</td></tr>
<tr><td valign="top">Espectroscopía en rejilla</td><td>un espectro en cada punto de una rejilla (CITS), mapas de fuerza</td>
<td valign="top">[[windows.grid]]</td></tr>
<tr><td valign="top">Espectroscopía en línea</td><td>espectros a lo largo de una línea (un archivo, o un archivo por espectro combinados)</td>
<td valign="top">[[windows.line]]</td></tr>
<tr><td valign="top">Películas</td><td>series de imágenes</td><td valign="top">[[movies.window]]</td></tr>
<tr><td valign="top">Sesiones</td><td>las de este programa, y las guardadas por otro programa de SPM</td>
<td valign="top">[[files.sessions]]</td></tr>
<tr><td valign="top">Cualquier otra cosa</td><td>datos binarios brutos, matrices de texto, tablas XYZ, columnas de curvas</td>
<td valign="top">[[files.heuristic]]</td></tr>
</table>
<h3>Qué hace un lector</h3>
<p>Cada formato tiene su propio lector, que convierte el archivo en el mismo tipo de objeto sea cual sea el instrumento: los
canales con sus nombres y unidades, los ejes (tamaño del escaneo, valores del barrido) y la <b>cabecera completa</b> del archivo
(mostrada en la pestaña Info de la ventana).  El lector convierte los valores a unidades SI; una unidad que no conoce se
escribe <i>a.u.</i>.  Las imágenes se guardan con su primera fila arriba tal como se muestran, y los escaneos de vuelta reflejados para
coincidir con los de ida.</p>
<h3>Los archivos propios del programa</h3>
<p><code>.yidata</code> (una ventana con sus datos y su configuración), <code>.yisession</code> (una sesión),
<code>.mpp</code> (una película), <code>.lut</code> (una paleta), matrices de datos con cabecera — vea
[[reference.files]].</p>
"""),
    'files.browser': (
        '98f44dd586',
        'El Explorador de datos',
        'Carpetas, la lista de archivos, vistas previas (niveladas si se desea), marcas de dónde se midieron los espectros, y carga.',
        """
<p>El explorador de datos se abre al iniciar el programa.  <m>Archivo ▸ Explorador de datos</m> (<k>Ctrl+B</k>) abre <b>uno más</b>
cada vez, en la carpeta explorada por última vez, para poder cargar datos de varias carpetas sin ir y venir.
Su título empieza por el nombre de la carpeta.</p>
<h3>El árbol de carpetas y la lista de archivos</h3>
<ul>
<li>Elija una carpeta en el árbol (izquierda).  Las carpetas se leen en segundo plano, cada una por separado, de modo que una unidad de red
inaccesible solo se retrasa a sí misma.  <k>F5</k> muestra las carpetas y archivos nuevos o eliminados.</li>
<li>La lista muestra los archivos del <i>Tipo de archivo</i> elegido, filtrados por la <i>Máscara de archivos</i> (p. ej.
<code>*0012*</code>; pulse <k>Enter</k> para aplicarla — mientras el campo está <b>amarillo</b>, la máscara escrita aún no se ha
aplicado) — sin los tipos de archivo ignorados (al principio las imágenes JPEG:
[[files.representation|Configuración ▸ Tipos de archivo]]; <i>All Files (*.*)</i> también los incluye).  Se abre <b>ordenada por fecha, la más antigua primero</b> — el orden de las medidas — y se ordena por
cualquier columna al hacer clic en su encabezado.  Las carpetas muy grandes (100 000 archivos) se listan en un segundo aproximadamente.</li>
<li><b>Incluir subcarpetas</b>: los archivos de la carpeta <b>y de todas sus subcarpetas</b> (sin las ocultas), cada uno
nombrado por su ruta bajo la carpeta (<i>2026-11\\scan001.sxm</i>) — todas las medidas de un proyecto a la vez, para previsualizarlas,
ordenarlas por fecha o cargarlas.  Un árbol enorme deja de listarse tras 200 000 archivos o 20 s (la línea de estado lo indica).</li>
<li><b>Favoritos</b>: sus carpetas raíz (la carpeta de cada instrumento, de cada proyecto…), conservadas entre sesiones —
elija una en la lista para ir allí; <b>+</b> añade la carpeta mostrada, <b>−</b> elimina el favorito elegido.</li>
<li>Clic derecho ▸ <i>Actualizar lista de archivos</i> (o <k>F5</k>) vuelve a listar la carpeta, conservando la selección.</li>
</ul>
<h3>Vistas previas</h3>
<ul>
<li><b>Mostrar</b> rellena el área de vistas previas: sin nada seleccionado — todos los archivos listados; un archivo — ese archivo y los que le
siguen; varios — solo esos.  Las vistas previas se leen a medida que se desplaza (primero los mosaicos en pantalla) y se conservan en memoria, de modo que
volver atrás es instantáneo.  <b>Detener</b> detiene la lectura.</li>
<li>Las vistas previas también se <b>conservan en disco</b>: una carpeta vista antes se muestra al instante, también después de cerrar el programa — y
un <b>explorador en segundo plano</b> puede dibujar las vistas previas de las carpetas elegidas antes de que usted las abra.  Un archivo cambiado desde entonces, otras
opciones de vista previa, otra paleta u otros colores de curva: su vista previa se vuelve a dibujar.  Ambas cosas se configuran en
[[files.representation|Configuración ▸ Caché de vistas previas]].</li>
<li>Las imágenes muestran su primer canal, las rejillas su topografía (o un mapa), los espectros su curva — <b>la curva dI/dV cuando
se midió una</b>, si no la corriente.  El pie indica cuál (p. ej. <i>Lock-in X vs Bias</i>).  Las curvas, las espectroscopías
en línea y las rejillas se dibujan <b>dentro de sus ejes</b>: el nombre y la unidad de cada eje (el vertical girado a lo largo
de él, p. ej. <i>LI Demod 1 X [pA]</i>) y los números en sus extremos (los valores más bajo y más alto, con el prefijo que
les corresponde) — una espectroscopía en línea, la distancia a lo largo de la línea frente al barrido; una rejilla, X e Y sobre su marco — de modo que las
curvas que abrir se distinguen de un vistazo; las vistas previas más pequeñas muestran solo la curva o el mapa.  Los colores de
los mapas son los de las ventanas en que se abren los archivos; la curva de un espectro es azul y su barrido de vuelta naranja, salvo que
se elijan otros colores en [[files.representation|Configuración ▸ General ▸ Curvas de las
vistas previas]].</li>
<li>Bajo cada imagen: el nombre del archivo, su tamaño y el voltaje bias de la muestra.  La descripción emergente da el formato, el tamaño, el voltaje bias,
el punto de consigna y la fecha.</li>
<li><b>Plano</b>, <b>Aplanar</b>, <b>Ecualizar</b>, <b>Derivada</b>, <b>Inverso</b> se aplican a las vistas previas de imagen
(Aplanar: una parábola restada de cada línea; Ecualizar: la ecualización predeterminada de [[process.equalize]]).  Las
mismas opciones marcadas se aplican a las imágenes que usted abre (en el orden Plano, Aplanar, Derivada, Ecualizar).</li>
<li><b>Tamaño de la vista previa</b>: los cuatro botones de cuadrícula de la barra de herramientas principal, o <m>Ver ▸ Tamaño de la vista previa</m>.</li>
<li><b>Buscar</b> marca en las vistas previas de imagen <b>dónde se midieron los datos de espectroscopía</b>: una cruz cian para un
espectro, la línea de una espectroscopía en línea, el recuadro de una rejilla — cada uno dibujado una vez, sobre la imagen que nombra el archivo, o si no sobre
la imagen medida justo antes.  Las marcas de los archivos seleccionados en la lista son de color <b>magenta</b>, así
se ve dónde se midió el espectro elegido.  Para ello se lee en segundo plano cada archivo mostrado.</li>
</ul>
<h3>Carga</h3>
<ul>
<li><b>Cargar</b>, un doble clic o <k>Enter</k> abre los archivos seleccionados, cada uno en su ventana.</li>
<li>Una espectroscopía en línea guardada como un archivo por espectro (<code>…L0001.VERT</code>, <code>…L0002.VERT</code>…) y
seleccionada en conjunto se abre como <b>una espectroscopía en línea</b>; clic derecho ▸ <i>Cargar como espectros separados</i> los abre
uno por uno.</li>
<li>Clic derecho ▸ <i>Cargar como espectroscopía en línea</i> combina otros espectros sueltos en una espectroscopía en línea;
<i>Cargar como STS dependiente de la puerta…</i> los abre en [[advanced.gate]]; <i>Apertura heurística…</i> abre un archivo
describiendo su estructura ([[files.heuristic]]).</li>
</ul>
<note>Previsualizar archivos que una carpeta en la nube conserva solo en línea los descarga.</note>
"""),
    'files.open': (
        '544a42e1e5',
        'Abrir archivos',
        'Archivo ▸ Abrir, archivos arrastrados a la ventana o abiertos con el programa, archivos con varias imágenes, y '
        'cerrar el programa.',
        """
<p><m>Archivo ▸ Abrir</m> (<k>Ctrl+O</k>) abre uno o varios archivos; el filtro de archivos enumera todos los tipos compatibles salvo los ignorados
(al principio las imágenes JPEG: [[files.representation|Configuración ▸ Tipos de archivo]]) — <i>All files</i> también los
muestra, y un archivo de un tipo ignorado que se elija se abre.  El
tipo del archivo decide la ventana ([[files.formats]]).  También abre los archivos propios del programa: una ventana guardada como datos SPM
procesados (<code>.yidata</code>), una sesión (<code>.yisession</code>), una película (<code>.mpp</code>) y matrices de datos
guardadas con su cabecera.</p>
<ul>
<li><b>Archivos con varias imágenes</b> (p. ej. varios canales o una serie): <m>Archivo ▸ Configuración</m> ▸
<i>Acción al abrir archivos de imágenes múltiples</i> elige una ventana con una casilla de canal (predeterminado), una ventana por
imagen, o preguntar.</li>
<li>Un archivo que <b>ningún lector reconoce</b>: el programa ofrece abrirlo con [[files.heuristic]].</li>
<li>Los errores se enumeran en un mensaje tras la carga (los demás archivos se abren igualmente).</li>
<li><b>Desde fuera del programa</b>: los archivos <b>arrastrados a la ventana del programa</b> se abren de la misma manera
(varios a la vez; una carpeta arrastrada allí se muestra en el [[files.browser|Explorador de datos]]), y también los archivos
abiertos con el programa desde el explorador de archivos del sistema (<i>Abrir con</i>, o un doble clic en un archivo de un tipo
asociado al programa) o nombrados en la línea de comandos.  Un archivo abierto con el programa mientras este se ejecuta se abre
en el programa que ya está en marcha — un solo programa para todos, sin una segunda ventana de bienvenida.</li>
</ul>
<p><m>Archivo ▸ Salir</m> cierra el programa.  Con <i>Ask before discarding modified files</i> marcado
([[files.representation]]), primero pregunta si cerrar las ventanas cuyos datos se procesaron.</p>
"""),
    'files.heuristic': (
        'e6caa42385',
        'Apertura heurística (cualquier archivo)',
        'Abrir datos binarios brutos, matrices de texto, tablas XYZ o columnas de curvas describiendo cómo están guardados — con sugerencias automáticas.',
        """
<p><m>Archivo ▸ Apertura heurística</m> (<k>Ctrl+Shift+O</k>, el botón de la carpeta con bombilla) abre <b>cualquier archivo</b> cuyos números
usted pueda describir.  Los datos se abren entonces en una ventana normal, con todas las herramientas.</p>
<h3>Describir el archivo</h3>
<ul>
<li><b>Estructura del archivo</b>: el tamaño de la cabecera (bytes, o líneas para archivos de texto), los números de columnas, filas e imágenes,
<i>Imagen</i> o <i>Curva</i>.</li>
<li><b>Tipo de datos</b>: enteros de 8 / 16 / 32 bits, flotantes de 32 / 64 bits o ASCII; <i>Sin signo</i>, <i>Big endian</i>;
<i>Invertir X / Y</i> (la primera fila del archivo es la parte superior de la imagen; marque Invertir Y cuando es la inferior).</li>
<li><b>ASCII</b>: <i>Matrix</i> (una fila por línea), <i>XYZ</i> (columnas x, y, z sobre una rejilla) o <i>Raw</i> (todos los números en
orden de lectura).</li>
<li><b>Amplitudes reales</b>: los tamaños y unidades X / Y; la amplitud Z (desmarcada: los valores brutos).</li>
<li><b>Avanzado</b>: bytes entre imágenes, la conversión de Z (<i>0 to Z amplitude</i>, o <i>value × Z amplitude</i>,
p. ej. 1 nm para un archivo escrito en nm), el nombre de la señal, coma decimal, primera columna = X para curvas ASCII.</li>
</ul>
<h3>Sugerencias</h3>
<p>Las <b>bombillas</b> sugieren la cabecera, el tamaño o el número de imágenes; <b>Sugerir todo</b> lo adivina
todo.  Esto se hace automáticamente al elegir un archivo.  La <b>vista previa</b> sigue cada cambio,
<code>&lt;&lt; 0 &gt;&gt;</code> recorre las imágenes, y la línea de debajo indica cuántos bytes se usan y cuántos
sobran.</p>
<how>
<p><b>Texto o binario</b>: a partir de los bytes del archivo.  <b>Tipo de datos y orden de bytes</b>: se lee cada candidato y
gana aquel cuyos valores cambian más suavemente de uno al siguiente (las imágenes reales son suaves; un orden de bytes erróneo da
ruido); entre candidatos igual de suaves se toma el tipo más pequeño.  <b>Ancho de la imagen</b>: las filas de una imagen
se parecen entre sí, de modo que los pasos entre valores vecinos se correlacionan consigo mismos una fila después — la
correlación tiene su pico en el ancho de la imagen.  <b>Cabecera</b>: archivos de texto — las líneas anteriores a los números; archivos binarios — se
supone que los datos terminan el archivo, de modo que la cabecera es el tamaño del archivo menos el tamaño de los datos (<i>Fijo</i> conserva el tamaño
que usted escribió).  Las suposiciones pueden ser erróneas — compruebe siempre la vista previa.</p>
</how>
<p><b>Configuraciones</b>: guarde con un nombre la estructura de un formato que abre a menudo (botón del disco), úsela de nuevo (botón de la
carpeta) o elimínela (✕).  La Apertura heurística también está en el menú contextual del explorador, y Archivo ▸ Abrir la ofrece para
los archivos que ningún lector reconoce.</p>
"""),
    'files.save-as': (
        'cf11394dcf',
        'Guardar como',
        'Guardar el gráfico en el que se hizo clic por último como imagen (con su resolución), gráficos vectoriales, números o toda la ventana procesada.',
        """
<p><m>Archivo ▸ Guardar como</m> (<k>Ctrl+Shift+S</k>) guarda el <b>gráfico en el que se hizo clic por último</b> en la ventana activa (el mapa o un
gráfico).  Elija el tipo en el cuadro de diálogo, o escriba la extensión.</p>
<table cellspacing="0" cellpadding="4">
<tr><th align="left">Tipo</th><th align="left">Qué se guarda</th></tr>
<tr><td valign="top"><b>PNG, TIFF, JPEG</b></td><td>Una imagen.  Una segunda ventana fija la <b>resolución (ppp)</b> y muestra
el tamaño en cm y en píxeles; para los mapas, el contenido: <i>Solo el mapa</i> (cada punto de datos, un bloque nítido de píxeles) o <i>As
displayed, with axes and colour bar</i>.  La imagen conserva su tamaño en pantalla en cm (96 píxeles por pulgada): a 300
ppp tiene 300/96 veces más píxeles, con las fuentes y las líneas ampliadas por igual; los ppp se guardan en el archivo.  JPEG:
ajuste de calidad.  PNG y TIFF: <b>Fondo transparente</b> — el gráfico tal como se muestra sin el blanco alrededor y
detrás de él (ejes, textos, curvas y mapa sobre una página transparente: sobre una diapositiva de color); un mapa solo no tiene fondo
(sus puntos sin datos son transparentes de todos modos).  La elección se conserva para la próxima vez.</td></tr>
<tr><td valign="top"><b>SVG, PDF, EMF</b></td><td>Gráficos vectoriales al tamaño en pantalla: los ejes, las marcas y las etiquetas son objetos
vectoriales, un mapa una imagen incrustada.  La misma elección de contenido para los mapas.  <b>EMF</b> (Enhanced Metafile, en Windows):
la imagen que copia <m>Edición ▸ Copiar metarchivo mejorado</m>, como archivo — los programas de ofimática y de dibujo la insertan como formas
y textos editables.</td></tr>
<tr><td valign="top"><b>Matriz de datos</b> con / sin cabecera</td><td>El mapa tal como se muestra, como matriz separada por tabulaciones
(<code>.txt</code>, <code>.dat</code>, <code>.matrix</code>): la primera fila es la parte superior de la imagen, 9 cifras
significativas en la unidad de la barra de color (p. ej. pm).  Las líneas de cabecera empiezan por <code>#</code> y dan el archivo de origen,
el canal, el procesamiento, el tamaño y la unidad; esos archivos se vuelven a abrir con Archivo ▸ Abrir.</td></tr>
<tr><td valign="top"><b>Datos de curvas</b> con / sin cabecera</td><td>Las curvas de un gráfico como columnas (<code>.dat</code>,
<code>.txt</code>): con cabecera, líneas <code>#</code> y una línea de nombres de columna con unidades; sin ella, solo los
números (la barra de estado indica las columnas y las unidades).</td></tr>
<tr><td valign="top"><b>Datos SPM procesados</b> (<code>.yidata</code>)</td><td>Toda la ventana en el formato de este programa
<b>con su procesamiento aplicado a los datos</b> (imágenes: todos los canales; espectroscopía en línea: la señal mostrada añadida como
primer canal), sus colores y configuración, y la cabecera del archivo.  Se abre como la ventana que usted guardó.</td></tr>
<tr><td valign="top"><b>HDF5 / NeXus</b> (<code>.nxs</code>, <code>.h5</code>)</td><td>Los datos de la ventana, con su
procesamiento aplicado, para otros programas (MATLAB, Python, Origin…): cada canal sobre sus ejes con sus unidades, la cabecera
del archivo y los pasos de procesamiento — no sus colores ni su configuración (solo los datos SPM procesados los conservan).
Vea [[files.hdf5]].</td></tr>
<tr><td valign="top"><b>Película</b> (<code>.mpp</code>)</td><td>Una ventana de película: sus fotogramas y su configuración.</td></tr>
</table>
<tip>Para una figura, fije primero el tamaño del gráfico en cm (Configuración de dibujo de curvas ▸ <i>Fuentes, tamaño y configuración
guardada</i>, o Configuración de dibujo de imagen ▸ <i>Tamaño de la imagen</i>): la imagen guardada tiene entonces exactamente ese tamaño y las
fuentes su tamaño real en puntos — vea [[display.figures]].</tip>
"""),
    'files.batch': (
        'bbc7212f59',
        'Exportación por lotes',
        'Guardar todas las ventanas de datos a la vez, en un formato, en una carpeta — con nombres de archivo formados por la información de la medida si se desea.',
        """
<p><m>Archivo ▸ Exportación por lotes</m> guarda <b>todas las ventanas de datos</b> del área de trabajo — imágenes, curvas, rejillas, espectroscopías
en línea, mapas de puerta, ventanas QPI, películas — de una vez, en lugar de un Guardar como por ventana.</p>
<ol>
<li>Elija el <b>formato</b> (los tipos de Guardar como que ofrece al menos una ventana) y la <b>carpeta</b> (si no
existe, se crea).  Para las imágenes, las mismas opciones que en Guardar como (solo el mapa o tal como se muestra, resolución, calidad
JPEG).</li>
<li>La lista muestra cada ventana con su tipo, su <b>parte</b> (lo que guardaría Guardar como: el mapa, un gráfico; las ventanas con
varios gráficos — rejilla: Map / Spectrum; línea y puerta: Map / Spectrum / Profile; QPI: Map / Dispersion / Spectrum —
tienen una lista), su <b>nombre de archivo</b> y adónde va.  Marque las ventanas que exportar (<i>Seleccionar todo</i> / <i>Anular
selección</i>).</li>
<li>Haga doble clic en un nombre para cambiarlo; <i>Restablecer nombres</i> vuelve a los nombres de las ventanas.  Dos ventanas con el mismo
nombre reciben «_2», «_3»…; un nombre que coincide con otro, no es un nombre de archivo válido o sustituiría un archivo medido se muestra en rojo
y debe cambiarse.  Los archivos que ya están en la carpeta se muestran en naranja: Exportar pregunta si sustituirlos.</li>
<li><i>Exportar</i>: una ventana de progreso (puede detener la exportación); los archivos que no se pudieron guardar se enumeran al
final.</li>
</ol>
<h3>Nombres de archivo con metadatos</h3>
<p><b>Campos de metadatos…</b> abre una ventana en la que marca la información de cada medida que incluir en su nombre de archivo,
y la arrastra a su orden: <i>Window name</i>, el <i>Bias</i> y la <i>Current</i> del punto de consigna, <i>Tunnelling
resistance</i>, <i>Conductance</i> (S y G₀), <i>Lock-in modulation</i> y <i>frequency</i>, <i>Current amplifier
gain</i>, <i>Temperatura</i>, <i>Magnetic field</i>, <i>Date</i>, <i>Time</i>, <i>Canal</i>, <i>Scan size</i>,
<i>Píxeles</i>, <i>Sweep range</i>, <i>Sweep points</i>, <i>Tip position</i>, <i>Comment</i>.  Cada campo muestra un ejemplo
de la primera ventana y en cuántas ventanas existe.  Opciones: el separador, etiquetas antes de los valores (V1.1mV,
I200nA…), solo caracteres simples (u por µ, Ohm por Ω).</p>
<example title="Un nombre formado por metadatos">
<p>Nombre de la ventana + Bias + Current + Tunnelling resistance, guion bajo, con etiquetas:<br>
<code>PS_Al(111)_241111_340mK_00049_V1.1mV_I200nA_R5.5kOhm.png</code></p>
</example>
"""),
    'files.video': (
        'aacb5ccdbb',
        'Exportar vídeo',
        'Una película, o los mapas de una rejilla o de una pila QPI a lo largo de su barrido, como vídeo MP4, GIF animado o AVI.',
        """
<p><m>Archivo ▸ Exportar vídeo</m> (una ventana de película, una espectroscopía en rejilla o una pila QPI) escribe los fotogramas de la película — o
los mapas de la rejilla a cada valor del barrido, p. ej. los mapas dI/dV a lo largo del voltaje bias — como vídeo:</p>
<ul>
<li><b>Formato</b>: MP4 (H.264), GIF animado (en bucle indefinido si se desea), AVI (Motion JPEG).</li>
<li><b>Desde el fotograma … Hasta el fotograma</b> (el valor de cada uno a su lado; el último antes que el primero: hacia atrás), la <b>velocidad de
fotogramas</b>.</li>
<li><b>Cada fotograma</b>: el mapa tal como se muestra — paleta, contraste, barra de escala, textos y líneas de contorno, como lo da Copiar — o
el gráfico con sus ejes y su barra de color; su <b>anchura</b> (la altura según las proporciones del mapa).</li>
<li>El <b>voltaje bias</b> (una película: el nombre del fotograma) escrito en la esquina superior izquierda de cada fotograma; la <b>calidad</b> (MP4,
AVI).</li>
</ul>
<p>La ventana muestra cada fotograma por turno mientras se dibuja el vídeo, y luego de nuevo su propio fotograma.  El GIF tiene una paleta para
todos los fotogramas (por corte de mediana); el AVI, una imagen JPEG por fotograma; el MP4 lo codifica Qt Multimedia (con su tamaño hecho
par).  La configuración se conserva.</p>
"""),
    'files.sessions': (
        'affc0264e7',
        'Sesiones',
        'Guardar todas las ventanas con sus datos y su configuración, y volver a abrirlas exactamente como estaban.',
        """
<p><m>Archivo ▸ Sesión ▸ Guardar</m> pide un nombre y guarda <b>todas las ventanas de datos</b>: los datos, la cabecera completa del
archivo, toda la configuración de visualización y de procesamiento (canal, paleta, contraste, procesamiento, zoom, valor del barrido, cortes…), la
posición y el tamaño de cada ventana, y cuál estaba activa.</p>
<p><code>Name.yisession</code> — la sesión (un archivo de texto que enumera las ventanas, con una imagen de vista previa)<br>
<code>Name_files/</code> — un archivo <code>.yidata</code> por ventana (datos + cabecera + configuración) y la misma cabecera
y configuración como texto <code>.json</code> legible.</p>
<p>Los archivos originales no son necesarios para volver a abrir la sesión.  <b>Mueva o copie juntos el archivo <code>.yisession</code> y
su carpeta <code>_files</code>.</b>  Volver a guardar con el mismo nombre sustituye los archivos del guardado
anterior; los demás archivos que usted ponga en la carpeta no se tocan.</p>
<p><m>Archivo ▸ Sesión ▸ Cargar</m> abre una sesión; si hay ventanas de datos abiertas, pregunta si cerrarlas antes.  Un
archivo de ventana dañado o ausente se notifica y las demás ventanas se abren igualmente.  Archivo ▸ Abrir y el explorador de datos
también abren sesiones.  <i>Cargar sesión</i> y <i>Guardar sesión</i> también son botones de la barra de herramientas principal.</p>
<h3>Sesiones de otro programa</h3>
<p>Las sesiones guardadas por otro programa de SPM (<code>Name.wsxm</code> con su carpeta <code>Name_files</code>) se abren del mismo
modo: cada documento se abre donde estaba su ventana, con la paleta, la barra de escala, la vista superior o 3D, el título y el procesamiento
guardados para él; las curvas con su configuración de dibujo.  Los archivos que faltan se enumeran.  Al volver a guardarla, la sesión pasa a ser de este
programa.</p>
"""),
    'files.clipboard': (
        'ca60c2bf3a',
        'Copiar y pegar (menú Edición)',
        'Copiar un gráfico como imagen, como gráficos vectoriales o como números; pegar ventanas completas, también entre dos instancias del programa en ejecución.',
        """
<p>El menú Edición actúa sobre el <b>gráfico en el que se hizo clic por último</b> en la ventana activa (p. ej. el mapa o el espectro de una ventana de
rejilla).</p>
<table cellspacing="0" cellpadding="4">
<tr><th align="left">Orden</th><th align="left">Qué copia</th><th align="left">Dónde pegarlo</th></tr>
<tr><td valign="top"><b>Copiar</b> <k>Ctrl+C</k></td><td>Mapas: solo el mapa 2D, con sus colores, contraste e
interpolación (≥ 1024 px).  Gráficos: el gráfico como imagen <b>y sus números</b> (como libro de cálculo).</td>
<td valign="top">Las hojas de cálculo reciben las columnas X-Y de un gráfico; las presentaciones y los textos, la imagen.</td></tr>
<tr><td valign="top"><b>Copiar con escala</b></td><td>El gráfico tal como se muestra, con ejes y barra de color, como imagen
(el doble de la resolución de la pantalla).</td><td valign="top">Cualquier programa.</td></tr>
<tr><td valign="top"><b>Copiar metarchivo mejorado</b></td><td><b>Gráficos vectoriales</b>.  Mapas: solo el mapa (una imagen
dentro) con su barra de escala como líneas y texto vectoriales.  Gráficos: ejes, números, etiquetas, curvas y leyenda, todo
vectorial.</td><td valign="top">Programas de presentaciones, de texto y de dibujo (desagrupe para editar las formas y el texto).</td></tr>
<tr><td valign="top"><b>Copiar metarchivo mejorado con escala</b></td><td>El gráfico tal como se muestra — ejes, números, etiquetas,
barra de escala — como gráficos vectoriales sin fondo; un mapa queda como imagen dentro (sin su barra de color: use Copiar
barra de escala).</td><td valign="top">Presentaciones, dibujos.</td></tr>
<tr><td valign="top"><b>Copiar matriz de datos</b></td><td>Los números como texto separado por tabulaciones: el mapa como matriz, o columnas x + y
de curvas, en una unidad legible (indicada en la barra de estado).</td><td valign="top">Hojas de cálculo, editores de
texto.</td></tr>
<tr><td valign="top"><b>Copiar barra de escala</b></td><td>Solo la barra de color de un mapa, como gráficos vectoriales (marcas, números
y etiqueta editables), tan alta como Copiar metarchivo mejorado con escala: alinee sus bordes superiores para colocarla junto al mapa.</td>
<td valign="top">Dibujos, presentaciones.</td></tr>
<tr><td valign="top"><b>Pegar</b> <k>Ctrl+V</k></td><td colspan="2">Cada copia lleva también la ventana completa (sus datos
y su configuración de visualización).  Pegar abre una ventana idéntica — también en <b>otra instancia del programa en ejecución</b>.  Está
activo cuando el portapapeles contiene una ventana así.</td></tr>
</table>
<p><b>Pegar perfil</b> (<k>Ctrl+Shift+V</k>) se explica en [[process.profile]].</p>
<how>
<p>Las copias vectoriales se escriben como Enhanced Metafiles en Windows (como PDF en macOS y como SVG en Linux): el programa dibuja el gráfico
como SVG y lo convierte él mismo en órdenes de dibujo GDI, cada elemento una vez, sin fondo, para que se pegue
limpiamente y pueda desagruparse.  Los números de un gráfico viajan como un pequeño libro de hoja de cálculo en lugar de como texto,
porque los programas de presentaciones pegan texto en lugar de una imagen siempre que el portapapeles contiene texto — por eso los editores de
texto plano no reciben nada de Copiar: use Copiar matriz de datos para ellos.</p>
</how>
<tip>Las copias de los mapas incluyen las marcas de localización dibujadas sobre ellos — cruces, líneas, recuadros, puntos medidos — sin
sus asas ni nombres de archivo ([[curves.localize]]), y la barra de color exactamente como en pantalla (el aspecto fijado en el control de la escala
Z).</tip>
"""),
    'files.representation': (
        'ddb5427005',
        'Configuración',
        'Cómo se muestran los datos al abrirse: el idioma de las ventanas, la interpolación, la carpeta de paletas y la paleta predeterminada, el Z relativo, los rangos de colores, los filtros del explorador, los tipos de archivo ignorados, la fuente del programa, los perfiles y las vistas previas del explorador conservadas en disco.',
        """
<p><m>Archivo ▸ Configuración</m> contiene la configuración que lee cada ventana nueva al abrirse.  Se conserva
entre sesiones.</p>
<h3>General</h3>
<ul>
<li><b>Ask before discarding modified files</b>: cerrar una ventana cuyos datos se procesaron (o salir) pide confirmación
antes.</li>
<li><b>Idioma</b>: el idioma de las ventanas del programa — <i>English</i> (al principio), <i>Español</i>, <i>简体中文</i>
(chino simplificado), <i>Français</i>, <i>Deutsch</i>, <i>Suomi</i> (finés), <i>हिन्दी</i> (hindi), <i>Português
(Brasil)</i>, <i>日本語</i> (japonés), <i>한국어</i> (coreano), <i>Čeština</i> (checo), <i>Italiano</i>, <i>Русский</i>
(ruso), <i>Polski</i> (polaco), <i>العربية</i> (árabe), <i>Қазақша</i> (kazajo), <i>తెలుగు</i> (telugu),
<i>Tiếng Việt</i> (vietnamita), <i>Nederlands</i> (neerlandés), <i>Українська</i> (ucraniano), <i>Ελληνικά</i> (griego),
<i>ไทย</i> (tailandés), <i>Română</i> (rumano), <i>Svenska</i> (sueco) o <i>Magyar</i> (húngaro).  Los menús, los botones,
las etiquetas, los títulos de las ventanas, las pestañas y las indicaciones de los campos vacíos cambian al instante, también en las ventanas ya abiertas, y lo mismo
la ventana de bienvenida, la marca de agua del área de trabajo y los botones y cuadros de diálogo estándar (Aceptar, Cancelar, abrir un archivo… — en inglés en
hindi, kazajo, telugu, vietnamita, griego, tailandés y rumano).  En árabe, las ventanas se disponen de derecha a izquierda, mientras que
las imágenes y los gráficos conservan su eje x creciendo hacia la derecha.  <b>Este manual</b> está escrito en inglés, español y
chino simplificado: con <i>Español</i> o <i>简体中文</i> elegido se muestra en ese idioma — sus páginas, su índice, su
búsqueda y sus imágenes, con los elementos de menú nombrados como los muestran los menús — y en inglés con los demás idiomas.  Lo que
permanece igual: las descripciones emergentes y las descripciones de la barra de estado, las listas de opciones y los datos — los nombres de
archivos, ventanas y canales, unidades y valores — así como los nombres y símbolos de la ciencia (BCS, dI/dV, FFT, QPI,
KPFM…).  Un texto escrito por una herramienta mientras
se ejecuta (un resultado, un mensaje) puede quedar en inglés; vuelva a abrir la ventana para verlo en el idioma elegido.  La búsqueda
de menús también encuentra las herramientas por sus nombres en inglés, de modo que los nombres usados en este manual siempre funcionan.</li>
<li><b>Default extension for browser</b>: el Tipo de archivo con el que empieza el explorador de datos.</li>
<li><b>Filtros para miniaturas</b>: cuáles de Plano, Aplanar, Ecualizar, Derivada, Inverso están marcados en el
explorador.</li>
<li><b>Curves of the previews</b>: los colores de los espectros dibujados en las vistas previas del explorador de datos — <i>Curva</i>: la
curva de un espectro (su barrido de ida; azul al principio) y <i>Segunda curva (vuelta)</i>: su barrido de vuelta, cuando lo
tiene (naranja al principio).  Haga clic en una muestra para elegir un color; <i>Colores predeterminados</i> vuelve al azul y al naranja.  Las
vistas previas mostradas se vuelven a dibujar al instante con los colores nuevos.</li>
<li><b>Fuente del programa</b>: la <i>Familia</i> y el <i>Tamaño</i> (7–24 pt) de los textos de todas las ventanas del programa —
menús, barras de herramientas, paneles, cuadros de diálogo, las listas de este manual — cada uno <i>Del sistema</i> salvo que se desmarque; la línea de muestra lo
enseña.  Cambia al instante, también en las ventanas abiertas.  Los ejes, números y títulos de los gráficos conservan sus propias fuentes, fijadas en
la <i>Configuración de dibujo de imagen</i> y la <i>Configuración de dibujo de curvas</i> ([[display.image-style]], [[display.curve-style]]).</li>
</ul>
<h3>Tipos de archivo</h3>
<p>Los tipos de archivo compatibles que el programa <b>ignora</b> — al principio solo las imágenes JPEG (<code>*.jpg</code>,
<code>*.jpeg</code>), que a menudo se guardan junto a los datos.  Marque un tipo para ignorarlo:</p>
<ul>
<li>el [[files.browser|Explorador de datos]] no lo lista (solo lo hace su Tipo de archivo <i>All Files (*.*)</i>), y su
formato sale de la lista de Tipos de archivo cuando no queda ninguno de sus tipos;</li>
<li><m>Archivo ▸ Abrir</m> lo omite de los archivos compatibles (elija <i>All files</i> para verlo);</li>
<li>el explorador en segundo plano (Caché de vistas previas, más abajo) no dibuja ninguna vista previa de él;</li>
<li>una rutina que lee <i>every file of a folder</i> lo omite, salvo que su máscara nombre el tipo (p. ej. <code>*.jpg</code>)
— el bloque Files indica cuántos archivos omitió ([[programming.run]]).</li>
</ul>
<p>Un archivo de un tipo ignorado <b>se abre igualmente cuando se elige por sí solo</b>.  <i>Read as</i> da los formatos de cada tipo:
ignorar <code>*.dat</code> los omite todos (espectros, imágenes, datos de texto…).  <i>Buscar</i> encuentra un tipo o un
formato; <i>JPEG only (default)</i>, <i>Imágenes</i> (<code>*.bmp</code>, <code>*.gif</code>, <code>*.jpeg</code>,
<code>*.jpg</code>, <code>*.png</code>, <code>*.webp</code> — las imágenes que solo se leen como imágenes; los archivos TIFF pueden ser
datos) y <i>Ninguno</i> marcan esos de una vez.</p>
<h3>Imagen y película</h3>
<ul>
<li><b>Interpolación</b> de los mapas en pantalla y en las copias: <i>None</i> (puntos de datos nítidos), <i>Linear</i> (predeterminada),
<i>Spline</i> (cúbica).  Un mapa dibujado más pequeño que sus datos siempre se promedia hasta los píxeles de la pantalla, de modo que una red
atómica fina no muestra bandas falsas (moiré).</li>
<li><b>Show scalebar by default</b>.</li>
<li><b>Carpeta de paletas</b>: la única carpeta de la que proceden todos los mapas de colores (<i>Predeterminado</i>: la propia carpeta
<code>palettes</code> del programa; también sirve la carpeta de paletas de otro programa) y <b>Default palette</b>: el mapa de colores
de las ventanas nuevas.</li>
<li><b>Valor Z relativo</b> con <b>Auto Z-Scale</b>: imágenes mostradas relativas a su mínimo (predeterminado), centro o
máximo — <i>Auto</i>: solo la topografía, <i>Always</i>, <i>Never</i>.  La barra de procesamiento indica «relative Z (minimum =
0)»; las copias y los archivos de datos son tal como se muestran, mientras que los datos SPM procesados conservan los valores medidos.</li>
<li><b>Rango de la paleta</b> de los mapas de rejilla y las películas: <i>Fit to frame</i> — cada voltaje bias (fotograma) con su propio rango (predeterminado);
<i>Fit to movie</i> — un rango para todos, de modo que el contraste se mantiene al cambiar el voltaje bias.</li>
<li><b>Acción al abrir archivos de imágenes múltiples</b>: una ventana con una casilla de canal (predeterminado), una ventana por imagen, o
preguntar.</li>
</ul>
<h3>Configuración del perfil</h3>
<p>El ancho y los colores de las líneas de perfil (activa y predeterminada), el <b>radio de influencia</b> (cada punto de un perfil
toma el máximo, el mínimo o el promedio de los píxeles dentro del radio) y <i>Mostrar puntos seleccionados</i>, <i>Autotile
for multiple profiles</i> — vea [[process.profile]].</p>
<h3>Caché de vistas previas</h3>
<p>Las vistas previas del [[files.browser|Explorador de datos]], conservadas en disco y dibujadas en segundo plano.</p>
<ul>
<li><b>Conservar en disco las vistas previas del explorador de datos</b> (desactivado al principio: márquelo para usarlo): cada vista previa dibujada se guarda en
la <b>carpeta
de caché</b>, de modo que una carpeta vista antes se muestra al instante, también tras reiniciar.  Una vista previa solo se reutiliza para el mismo
archivo tal como estaba (un archivo cambiado desde entonces: se vuelve a dibujar), las mismas opciones de vista previa (Plano, Aplanar…), tamaño, paleta y colores de curva.  La
carpeta es por defecto la carpeta de caché local del usuario — en el ordenador, sin sincronizar; <i>Examinar</i> elige otra,
<i>Predeterminado</i> vuelve a la original, <i>Abrir</i> la muestra.  Nada de lo que contiene es necesario: borrarla solo significa volver a dibujar las vistas previas.</li>
<li><b>Tamaño máximo</b>: por encima de él, se eliminan las vistas previas usadas hace más tiempo.  La línea de debajo cuenta las vistas previas
conservadas; <b>Actualizar</b> vuelve a contar, <b>Clean</b> elimina las vistas previas de archivos que ya no existen o que han cambiado, <b>Re-render
all</b> elimina todas las vistas previas (se pregunta antes) — se vuelven a dibujar cuando se muestran.</li>
<li><b>Explorador en segundo plano</b>: <i>Dibujar en segundo plano las vistas previas de las carpetas vigiladas</i> — añada las carpetas con
<b>Add…</b> (con sus subcarpetas si <i>Incluir subcarpetas</i>).  El programa las recorre con la prioridad más baja,
un archivo cada vez con una <b>pausa entre dos archivos</b>, en el <b>orden</b> elegido (archivos más recientes primero, más antiguos primero, por
nombre), con las opciones y el tamaño de vista previa del explorador y la paleta predeterminada; luego <b>vuelve a buscar</b> archivos nuevos o cambiados
tras el tiempo elegido.  Los archivos que OneDrive (u otra carpeta en la nube) conserva solo en línea se omiten — leer uno
lo descargaría — salvo que se desmarque <i>Excluir archivos guardados solo en línea</i>.  La línea de abajo indica lo que está
haciendo.</li>
</ul>
<tip>Dirija el explorador a la carpeta donde el microscopio guarda sus archivos: cuando abra el Explorador de datos, las
vistas previas del día ya estarán listas.</tip>
"""),
    'files.hdf5': (
        '5598d179af',
        'Archivos HDF5 / NeXus',
        'Guarde los datos procesados para otros programas — MATLAB, Python, Origin… — como archivos HDF5 / NeXus, además del formato propio del programa.',
        r"""
<p>Además del formato propio del programa (datos SPM procesados, <code>.yidata</code>: la ventana tal como la guardó),
[[files.save-as]], [[files.batch]] y el bloque <i>Guardar datos</i> de las rutinas escriben archivos <b>HDF5 / NeXus</b>
(<code>.nxs</code>, <code>.h5</code>): los datos para otros programas.  HDF5 es un contenedor estándar que leen MATLAB,
Python, Origin, Fiji y HDFView; NeXus es una convención para organizar en él los datos científicos — cada matriz con sus ejes
y unidades —, usada por las grandes instalaciones y por el repositorio NOMAD.</p>
<p>El archivo contiene los datos de la ventana con su procesamiento aplicado: cada canal, los ejes con sus valores (los pasos
desiguales se conservan, p. ej. los voltajes de puerta de un mapa de puerta), las unidades, los mapas de incertidumbre de los
ajustes (σ(X) escrito como X_errors, como los nombra NeXus), la topografía y las posiciones de la punta de una rejilla, la
cabecera del archivo y los pasos de procesamiento.  No contiene los colores, el contraste ni la configuración de la ventana:
solo los datos SPM procesados los conservan.  Archivo ▸ Abrir vuelve a leer estos archivos, y los NXdata de los archivos
HDF5 / NeXus de otros programas.</p>
<h3>Qué hay y dónde</h3>
<table cellspacing="0" cellpadding="4">
<tr><th align="left">Datos</th><th align="left">En el archivo</th></tr>
<tr><td valign="top">Imagen</td><td><code>/entry/data</code>: una matriz por canal [y, x], la primera fila abajo (y creciente),
sobre los ejes <code>x</code> e <code>y</code> (centros de los píxeles, en m)</td></tr>
<tr><td valign="top">Curvas</td><td><code>/entry/data</code>: una matriz por canal sobre el eje del barrido (p. ej.
<code>Bias</code>)</td></tr>
<tr><td valign="top">Espectroscopía en rejilla</td><td><code>/entry/data</code>: [y, x, barrido] por canal;
<code>/entry/topography</code>, <code>/entry/parameters</code>, <code>/entry/positions</code></td></tr>
<tr><td valign="top">Espectroscopía de línea, STS dependiente de la puerta</td><td><code>/entry/data</code>: [punto, barrido]
sobre el eje propio de la línea (la distancia, el voltaje de puerta)</td></tr>
<tr><td valign="top">Película</td><td><code>/entry/data/frames</code>: [fotograma, y, x]</td></tr>
<tr><td valign="top">Cabecera, procesamiento</td><td><code>/entry/original_header</code>, <code>/entry/process</code></td></tr>
</table>
<example title="Leer un archivo en otros programas">MATLAB: <code>z = h5read('scan.nxs', '/entry/data/Z_forward');</code> (MATLAB
lista las dimensiones en orden inverso: una imagen llega traspuesta).  Python:
<code>h5py.File('scan.nxs')['entry/data/Z_forward'][()]</code>.  Origin: su conector HDF5.</example>
<tip>Siga guardando datos SPM procesados para su propio trabajo — se vuelven a abrir exactamente como los dejó — y guarde
HDF5 / NeXus para compartir datos o analizarlos en otros programas.</tip>
"""),
}
