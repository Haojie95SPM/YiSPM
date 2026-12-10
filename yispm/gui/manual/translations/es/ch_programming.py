# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Spanish (Español): the pages of :mod:`yispm.gui.manual.ch_programming`.
Each page: (the fingerprint of the English page, title, summary, body) — see
:mod:`yispm.gui.manual.translation`."""

PAGES = {
    'programming': (
        '5498f80553',
        'Interfaz de programación',
        'Rutinas dibujadas como diagramas con las propias herramientas del programa — sin escribir código — y ejecutadas sobre un archivo o sobre muchos.',
        """
<p>Una <b>rutina</b> es una serie de herramientas del programa que se ejecuta sobre muchos archivos: leer una topografía, restarle su plano,
aplanarla, guardar una imagen y medir su rugosidad — para cada archivo de una carpeta, o para cada archivo seleccionado en el explorador
de datos.  Se <b>dibuja, no se escribe</b>: cada herramienta es un <b>bloque</b>, y unos <b>cables</b> llevan los datos de un bloque
al siguiente.  Los bloques son las propias herramientas del programa (el mismo procesamiento que los menús y las barras de herramientas), de modo que una rutina
da exactamente lo que dan las ventanas.</p>
<ul>
<li><m>Interfaz de programación ▸ Editor de rutinas</m> dibuja, comprueba, guarda y ejecuta rutinas ([[programming.editor]]).</li>
<li><m>Interfaz de programación ▸ Abrir rutina</m> abre en el editor una rutina guardada antes.</li>
<li><m>Interfaz de programación ▸ Ejecutar una rutina</m> ejecuta una rutina guardada sobre sus archivos sin abrir el editor
([[programming.run]]).</li>
<li><m>Interfaz de programación ▸ Rutinas de ejemplo</m> abre una rutina lista de la que partir.</li>
</ul>
<p>Además de las herramientas, una rutina puede decidir (<i>If</i>, comparaciones), repetir (<i>For loop</i>, <i>While loop</i>,
<i>For each</i>), reutilizar una parte de sí misma (<i>Subroutine</i>), pedir valores al ejecutarse (el panel frontal), calcular con
fórmulas, reunir valores de varios archivos e informar de lo que hace (sondas): [[programming.decisions]], [[programming.loops]],
[[programming.panel]], [[programming.lists]].</p>
<tip>Una rutina solo lee los archivos sobre los que se ejecuta: lo que crea se escribe en archivos nuevos (por defecto en una carpeta
<code>YiSPM results</code> junto a cada archivo), nunca sobre los archivos leídos.</tip>
"""),
    'programming.editor': (
        '287e3f7f36',
        'El editor de rutinas',
        'Arrastrar bloques al diagrama, conectar sus salidas a entradas, configurar cada bloque, guardar la rutina.',
        """
<p><m>Interfaz de programación ▸ Editor de rutinas</m> abre el editor: los bloques a la izquierda, el diagrama en el centro,
la configuración del bloque seleccionado a la derecha, con los mensajes debajo.</p>
<ol>
<li><b>Añadir bloques</b>: arrastre un bloque de la lista de la izquierda al diagrama (o haga doble clic en él).  <i>Buscar un
bloque</i> filtra la lista por nombre o por lo que hacen los bloques.</li>
<li><b>Conectarlos</b>: pulse sobre una <b>salida</b> (el puerto redondo del lado derecho de un bloque) y arrastre hasta una <b>entrada</b>
(en el lado izquierdo de otro bloque).  El cable toma el color de lo que circula por él — <b>File</b>, <b>Image</b>,
<b>Curves</b>, <b>Grid</b>, <b>Values</b> (la leyenda bajo la lista) — y una entrada que no puede aceptarlo lo rechaza,
con el motivo escrito en los mensajes.  Una entrada admite un solo cable: uno nuevo lo sustituye.  Para <b>desconectar</b>, arrastre el extremo
de entrada del cable y suéltelo en cualquier sitio.  Un cable nunca forma un bucle.</li>
<li><b>Configurar cada bloque</b>: haga clic en él; su configuración aparece a la derecha (cada cambio, al instante).  La línea inferior de
un bloque muestra su configuración principal.</li>
<li><b>Check</b> indica lo que falta para que la rutina pueda ejecutarse: un bloque <b>Files</b>, todas las entradas conectadas (algunas
entradas son opcionales), un bloque de salida.  La línea inferior del editor también lo indica.</li>
<li><b>Ejecutar</b> (<k>F5</k>) la ejecuta ([[programming.run]]).</li>
</ol>
<p>Mueva un bloque arrastrando su título; seleccione varios con un rectángulo de selección (arrastrando sobre el diagrama vacío); <k>Delete</k>
quita los bloques y cables seleccionados (los cables de un bloque se van con él); <k>Ctrl+D</k> duplica bloques con su configuración.
La <b>rueda</b> amplía alrededor del ratón, el <b>botón central</b> desplaza; en un panel táctil (macOS, Linux) dos dedos
desplazan, un pellizco o <k>Ctrl</k> con dos dedos amplía; <i>Ajuste</i> (<k>Ctrl+0</k>) muestra el diagrama entero.  Un bloque <b>Note</b> escribe un comentario en el diagrama (no se ejecuta).</p>
<p><i>New</i>, <i>Abrir...</i>, <i>Guardar</i>, <i>Guardar como...</i> (<k>Ctrl+N</k>, <k>Ctrl+O</k>, <k>Ctrl+S</k>,
<k>Ctrl+Shift+S</k>): las rutinas se guardan como archivos <code>.yiroutine</code> (texto: los bloques, su configuración, sus
posiciones y los cables).  <i>Ejemplos</i> da las rutinas de ejemplo.  Al cerrar el editor (o el programa) se pide guardar una
rutina modificada.</p>
<how>
<p><b>Datos</b>: un <b>File</b> es una ruta; una <b>Image</b> es un canal de un archivo de imagen (con su marco: tamaño, desplazamientos,
ángulo), procesado por los bloques por los que ha pasado — cada uno escribe su procesamiento en las notas de la imagen; <b>Curves</b>
son las curvas de un archivo (los canales elegidos); una <b>Grid</b> es un canal de una espectroscopía en rejilla o en línea;
<b>Values</b> son números con nombre y con sus unidades (lo que mide un bloque de análisis).  <b>Orden</b>: cada bloque se ejecuta
después de los bloques conectados a él (un orden topológico del diagrama); solo se ejecutan los bloques que conducen a un bloque de salida.</p>
</how>
"""),
    'programming.run': (
        'b47706d5e0',
        'Ejecutar una rutina',
        'Los archivos sobre los que se ejecuta, lo que escribe, el informe — y las rutinas de ejemplo.',
        """
<p><b>Los archivos</b>: los elige el bloque <b>Files</b> — <i>Selected in the data browser</i> (al pulsar Ejecutar),
<i>These files</i> (enumerados en el bloque: <i>Add files...</i>), o <i>Every file of a folder</i> (con su <i>File mask</i>,
p. ej. <code>*.sxm</code> o <code>*.sxm; *.dat</code>, con o sin sus subcarpetas).  La rutina se ejecuta sobre ellos uno
tras otro.  Su configuración muestra solo lo que necesita la opción elegida y, bajo <i>Se ejecuta sobre</i>, los archivos sobre los que se ejecutaría
ahora: los seleccionados en el explorador de datos — la lista se actualiza a medida que selecciona otros allí — o los archivos de la carpeta que acepta
su máscara (los archivos enumerados a mano: en su propia lista).  Los archivos de una carpeta de un tipo ignorado (al principio las imágenes
JPEG: [[files.representation|Configuración ▸ Tipos de archivo]]) se omiten — el bloque dice cuántos —
salvo que la máscara nombre el tipo (p. ej. <code>*.jpg</code>).</p>
<p><b>Lectura</b>: <i>Read image</i>, <i>Read curves</i> y <i>Read grid</i> toman el canal indicado (p. ej. Z, Current,
dI/dV, o parte del nombre; vacío: el primero) — una imagen, además, en la dirección de escaneo elegida.  Un archivo que no lo tiene se
indica en el informe y se sigue con el siguiente.</p>
<p><b>Salidas</b>: <i>Save picture</i> (PNG, TIFF, JPEG en una paleta; su rango de colores robusto o completo), <i>Save data</i>
(el formato propio del programa <code>.yidata</code>: se vuelve a abrir, con el procesamiento en sus notas), <i>Save as text</i> (una
imagen como matriz, las curvas en columnas, una rejilla con un espectro por fila), <i>Table of values</i> (una fila por archivo, escrita como
CSV cuando se han procesado todos los archivos), <i>Write text file</i> (textos, una línea por archivo — p. ej. valores leídos en el nombre y la
cabecera del archivo, convertidos en una línea con Format text —, escrito cuando se han procesado todos los archivos; una primera línea propia, p. ej. los nombres
de las columnas; añadido al final del archivo si se elige) y <i>Show in a window</i> (como mucho el número elegido).  Cada
bloque de guardado tiene una
<i>Carpeta</i> (vacía: <code>YiSPM results</code> junto a cada archivo) y un <i>Nombre de archivo</i> formado por {file} (el archivo
leído), {name}, {channel} y {n} (el número del archivo en la ejecución); un archivo con el mismo nombre se sustituye.</p>
<p><b>Ejecutar</b> muestra una barra de progreso (<i>Detener</i> termina la ejecución tras el bloque en curso), y luego el informe: los archivos
procesados, los que fallaron y por qué (el bloque y su mensaje), los archivos escritos — <i>Mostrar la carpeta</i> abre la
carpeta del primero.  Los mensajes conservan el informe.  <m>Interfaz de programación ▸ Ejecutar una rutina</m> ejecuta una rutina
guardada de la misma manera sin abrir el editor.</p>
<p><b>Rutinas de ejemplo</b> (<m>Interfaz de programación ▸ Rutinas de ejemplo</m>, o <i>Ejemplos</i> en el editor):
<i>Nivelar y guardar imágenes</i> (plano, aplanado, una imagen de cada imagen), <i>Tabla de rugosidad de cada imagen</i> (una
tabla de Sq, Sa, … por archivo), <i>2D FFT of every image</i> (la imagen y su transformada guardadas), <i>Espectro promedio de
cada rejilla</i> (suavizado, guardado como texto), <i>Suavizar y derivar espectros</i> (la derivada guardada, y una tabla de
los máximos, mínimos e integrales de las curvas), <i>Guardar solo las imágenes planas (If)</i> (una decisión: las rugosas se indican en los
mensajes), <i>Promedio de todas las imágenes (entre archivos)</i>, <i>Suavizar tres veces (bucle For)</i> (un bucle, con una sonda dentro),
<i>Rugosidad frente al número del archivo</i> (un valor de cada archivo como curva) y <i>Mapas de una rejilla como
GIF animado</i>, <i>Ajuste del gap superconductor de cada espectro</i> (un lote de ajustes del gap — vea abajo) y <i>Nombres de archivo
y cabeceras a un archivo de texto</i> (la temperatura escrita en el nombre de cada archivo, su polarización leída en su cabecera, una línea por
archivo de un archivo de texto; sus metadatos Bias y Set point en una tabla — vea [[programming.panel]]), y cuatro más con los
nombres y cabeceras de los archivos: <i>Imágenes con nombres según el nombre del archivo y su cabecera</i> (la muestra — la primera parte
del nombre hasta “_” —, la temperatura escrita en el nombre y la polarización de la cabecera dan nombre a cada imagen:
<code>TaSSe_340mK_900 mV.png</code>), <i>Solo los archivos por debajo de 1 K (temperatura en el nombre)</i> (Number in text en K,
Compare, Not, <i>Skip file if</i>: los demás — 4.2K, o sin temperatura en el nombre — se omiten, y el informe dice
por qué; la prueba va primero, así que un archivo omitido ni siquiera se lee), <i>Valores de cabecera de todos los archivos en una tabla</i> (Header
value Bias y Setpoint, la temperatura del nombre: Make values → Table of values) y <i>Buscar una línea en las
cabeceras</i> (Header lines → Find in list: los archivos cuya cabecera contiene una palabra — al principio Lock-in — escritos en un archivo de
texto con la línea hallada; los demás indicados en los mensajes).  Cada una se ejecuta al principio sobre los archivos seleccionados en el explorador de datos:
cambie sus bloques según convenga — p. ej. la palabra buscada, la unidad, el límite.</p>
<example title="Un lote de ajustes del gap superconductor">Interfaz de programación ▸ Rutinas de ejemplo ▸ Ajuste del gap superconductor
de cada espectro: <b>Files</b> (los espectros seleccionados en el explorador de datos) → <b>Read curves</b> →
<b>Superconducting gap fit</b> (Dynes, 4.2 K, valores iniciales Δ = 1 meV; Γ = 0.05 meV: haga clic en él para elegir el modelo,
la temperatura, la punta, el fondo, el rango, otros valores iniciales o parámetros fijos) — y luego tres salidas:
<b>Table of values</b> (Δ, Γ, G0… con sus errores, R², de cada archivo: un CSV), <b>Save as text</b> (la curva ajustada de
cada archivo) y <b>Get a value</b> (Δ) → <b>Probe</b> (cada Δ escrito en los mensajes durante la ejecución) →
<b>Collect across files</b> → <b>List to curve</b> → <b>Save as text</b> y <b>Show in a window</b> (Δ frente al
número del archivo, una vez procesados todos los archivos).  Seleccione los espectros, configure el ajuste, Ejecutar (o antes Test on the first file).
</example>
<p><i>Test on the first file</i> (<k>Shift+F5</k>) ejecuta la rutina solo sobre su primer archivo: con sondas, la manera de
ver lo que crea cada bloque antes de ejecutarla sobre cientos de archivos.</p>
"""),
    'programming.decisions': (
        'df4ab311e6',
        'Decisiones y errores',
        'If, Select, Merge branches, comparaciones, Default on error, Skip file if, Stop run if.',
        """
<p>Una rutina puede decidir, para cada archivo, qué hacer:</p>
<ul>
<li><b>If</b>: su <i>Condition</i> (un booleano: un puerto rojo) envía sus <i>Data</i> por la salida <i>True</i> o por la
<i>False</i>; los bloques conectados tras la otra salida <b>no se ejecutan</b> para este archivo (no se guarda nada, no se
cuenta nada).  <b>Merge branches</b> vuelve a unir las dos ramas: transmite la que se haya ejecutado.  <b>Select</b> da A o B
según una condición (se calculan ambas).</li>
<li>Las condiciones se crean con <b>Compare</b> (A &gt; B, ≥, &lt;, ≤, =, ≠ — B escrito cuando no está conectado, también textos), <b>In
range</b>, <b>Text matches</b> (contiene, empieza por, comodines, expresiones regulares: p. ej. el nombre del archivo), y se
combinan con <b>And / Or</b> y <b>Not</b>; <b>Yes / no</b> es una constante.</li>
<li><b>Skip file if</b>: el archivo se omite (indicado como omitido, no como fallido) cuando su condición es verdadera;
<b>Stop run if</b>: la ejecución termina tras este archivo.</li>
<li><b>Errores</b>: un bloque que no puede ejecutarse sobre un archivo (un archivo sin rejilla, un ajuste que falla…) envía su error por
sus cables en lugar de un resultado; un bloque de salida al que llega indica que el archivo falló, con ese mensaje, y se sigue con el siguiente
archivo.  <b>Default on error</b> lo captura: transmite sus <i>Data</i> cuando pudieron obtenerse, y si no su
<i>Fallback</i> (con el error escrito en los mensajes si se elige) — el archivo sigue adelante.</li>
</ul>
<example title="Guardar solo las imágenes planas">Read image → Plane → Roughness → Get a value (RMS) → Compare (&lt; 0.2 nm) → la
condición de un If cuyos Data son la imagen nivelada; su salida True va a Save picture.  Las imágenes rugosas no se guardan
(Format text y un Message, en la rama False, dicen cuáles).</example>
"""),
    'programming.loops': (
        'fa383220d8',
        'Bucles y subrutinas',
        'For loop, While loop, For each, Subroutine: diagramas propios, con el valor que pasa de una iteración a la siguiente.',
        """
<p>Un <b>For loop</b>, un <b>While loop</b>, un <b>For each</b> y una <b>Subroutine</b> son bloques con un diagrama
propio (un marco discontinuo a su alrededor): haga <b>doble clic</b> en uno (o use <i>Editar su diagrama…</i> en su configuración) y dibuje
lo que hace en la ventana que se abre, con los mismos bloques; <i>OK</i> lo conserva.  Los bucles pueden contener bucles.</p>
<ul>
<li>En el diagrama de un bucle, <b>Loop iteration</b> da el <i>Value</i> que pasa desde la iteración anterior — lo que se conectó
al <i>Start</i> del bucle la primera vez —, el <i>Item</i> (For each), <i>Extra</i> (conectado al bucle,
igual cada vez) y el <i>Index</i> (0 el primero).  <b>Loop next</b> toma el <i>Value</i> para la siguiente
iteración, un resultado que <i>Collect</i> y <i>Continue</i> (falso: el bucle se detiene).</li>
<li>Del bucle salen <i>Last</i> (el valor tras la última iteración), <i>All</i> (lo recogido, un elemento
por iteración: una lista) e <i>Iterations</i>.</li>
<li><b>For loop</b>: <i>Count</i> veces (conectado o escrito); <i>Continue</i> falso lo detiene antes.  <b>While loop</b>:
una y otra vez mientras <i>Continue</i> sea verdadero (conecte una condición a él; <i>At most</i> detiene un bucle que nunca termina,
indicado como error).  <b>For each</b>: una vez por cada elemento de su <i>List</i>.</li>
<li><b>Subroutine</b>: <i>In 1–3</i> entran en su diagrama (su bloque <b>Subroutine inputs</b>), <i>Out 1–2</i> salen
(su bloque <b>Subroutine outputs</b>) — una parte de una rutina usada como un solo bloque.  <i>Guardar diagrama…</i> la conserva en un
archivo; <i>Cargar diagrama…</i> la pone en otra rutina.</li>
<li>Un bloque de guardado dentro de un bucle escribe una vez por iteración: {i} en su nombre de archivo es la iteración (1, 2, 3…).</li>
</ul>
<example title="Suavizar hasta que sea suficientemente plana">Un While loop: el Value de Loop iteration → Gaussian smooth → el Value de Loop next;
la imagen suavizada → Roughness → Get a value (RMS) → Compare (&gt; 0.1 nm) → Continue.  Su Last: la imagen suavizada
justo lo suficiente.</example>
<how>
<p>Un bucle ejecuta su diagrama una vez por iteración, con sus bloques en el orden de sus cables; el valor de <i>Loop next</i>
pasa a ser el de <i>Loop iteration</i> en la siguiente (un registro de desplazamiento).  Los errores dentro de él hacen fallar el bucle (su error
sigue circulando).</p>
</how>
"""),
    'programming.panel': (
        'b0dfad39dd',
        'El panel frontal, números, textos y sondas',
        'Valores pedidos al ejecutar, constantes, aritmética, fórmulas, textos, información de los datos, sondas.',
        """
<ul>
<li><b>Panel frontal</b>: un <b>Number</b>, <b>Text</b>, <b>Yes / no</b>, <b>Choice</b> o <b>Folder control</b> es un
valor que se pide al pulsar Ejecutar (una ventana los enumera con sus etiquetas): p. ej. un umbral, la carpeta de los resultados
(conéctela a la entrada <i>Folder</i> de los bloques de guardado; un texto conectado a <i>Name</i> da nombre al archivo).</li>
<li><b>Números</b>: <b>Number</b> (una constante), <b>Arithmetic</b> (+ − × ÷ ^, el menor, el mayor, el resto…; B escrito
cuando no está conectado), <b>Function</b> (|A|, √, exp, ln, sin…, redondeado), <b>Formula</b> de a, b, c, d (p. ej.
<code>sqrt(a^2 + b^2) / c</code>), <b>Get a value</b> (uno de los valores de un análisis, p. ej. RMS), <b>Make values</b>
y <b>Merge values</b> (para una tabla).</li>
<li><b>Image formula</b>: una imagen nueva píxel a píxel a partir de A (y de B, c, d, y x, y la posición del píxel), p. ej.
<code>log10(abs(A))</code>, <code>A - 0.5*B</code>, <code>where(A &gt; c, A, c)</code>; <b>Curve formula</b>: la y de cada
curva a partir de x e y, p. ej. <code>y / max(y)</code>.  Las fórmulas conocen + − * / ^, las comparaciones, and, or, not,
<code>x if c else y</code>, las funciones sqrt, exp, ln, log10, log2, sin, cos, tan, asin, acos, atan, atan2, sinh,
cosh, tanh, abs, sign, floor, ceil, round, hypot, clip, where, isnan, pow, min, max, mean, median, std, sum, y pi, e;
las lee el propio programa, nunca se ejecutan como código.</li>
<li><b>Texto</b>: una constante, <b>Join texts</b>, <b>Format text</b> (campos {a} {b} {c}, {file}, {n}, {i}; números
con el formato pedido: {a:.3g}), <b>Text matches</b>, <b>Number to text</b> (con su unidad: 5.16 nm), <b>Text to
number</b>; y para descomponer textos — p. ej. las partes del nombre de un archivo: <b>Split text</b> (en un separador como
“_”, en líneas, en palabras, o en una expresión regular: una lista), <b>Part of a text</b> (la parte 2 de
“TaSSe_240206_340mK_127” en “_” es “340mK”; 0 la primera, −1 la última), <b>Scan text</b> (una plantilla leída a la inversa, lo
contrario de Format text: <code>{a}_{b}_{c}mK_{d}</code> da a = TaSSe, b = 240206, c = 340, d = 127; * omite una
parte), <b>Match pattern</b> (una expresión regular: la coincidencia, sus grupos, lo que hay antes y después — p. ej.
<code>(\\d+)mK</code>), <b>Number in text</b> (los números escritos en un texto con sus unidades: el primero, el segundo…
el último, o el que está en una unidad — “K” encuentra 340mK = 0.34 K esté donde esté, “V” encuentra 500mV; un número dentro de una
palabra, Au111, no cuenta; 1T-TaSSe contiene “1T”, un tesla, así que pida la unidad que quiera), <b>Text subset</b> (desde un
carácter, tantos), <b>Replace text</b>, <b>Change text</b> (mayúsculas o minúsculas, con mayúscula inicial, sin espacios) y
<b>Text length</b>.  Lo que no se encuentra (un patrón, un número) no es un error: su salida <i>Found</i> lo indica, para un
<i>If</i>.</li>
<li><b>Información</b>: de un archivo (su nombre sin y con su extensión, la carpeta, el nombre de su carpeta sola, la
ruta completa, la extensión, el tamaño, cuándo se modificó por última vez, su número en la ejecución), de una imagen (píxeles, tamaño, canal, unidad),
de curvas, de una rejilla; <b>Metadata value</b> (p. ej. Bias, Setpoint, Temperature de la cabecera: un número y un texto — de los
datos leídos, o del propio archivo, conectado desde Files); <b>All metadata</b> (todas las entradas de la cabecera y de la información,
o aquellas cuyo nombre contiene una de las palabras escritas, p. ej. <code>Bias; Set point</code>: sus nombres y valores como listas,
los números entre ellos como valores para una <i>Table of values</i>, todo como un texto); <b>Header lines</b> (el texto al
principio de un archivo, su cabecera, línea a línea: hasta donde empiezan sus datos, o un texto propio) y <b>Header value</b>
(la línea de la cabecera que contiene un nombre, p. ej. <code>Bias</code> o <code>Scan&gt;pixels</code>, y el valor que le sigue
— en su línea, o en la siguiente cuando el nombre está solo, como <code>:BIAS:</code> — como texto y como número).
Header lines y Header value leen cabeceras escritas como texto; una cabecera que el programa lee pero que no es texto (p. ej.
una cabecera binaria) está en Metadata value y All metadata — para decidir con ellos, o escribirlos en una tabla.</li>
<li><b>Sondas</b>: un <b>Probe</b> escribe lo que circula por su cable en los mensajes, para cada archivo y cada iteración
(un número, un texto, los píxeles y el rango de una imagen, un error, una rama no tomada), y lo transmite; un <b>Message</b>
escribe un texto.</li>
</ul>
"""),
    'programming.lists': (
        '6d7c5789c6',
        'Listas, y valores de varios archivos',
        'Rangos, los canales de un archivo, los mapas de una rejilla, herramientas de listas, Collect across files.',
        """
<p>Una <b>lista</b> (un cable doble) contiene varios elementos: números, imágenes, cualquier cosa.  <b>Range</b> (desde, hasta, paso),
<b>List of numbers</b> (escrita), <b>Channels of a file</b> (sus canales de imagen: p. ej. los fotogramas de una película, ida y
vuelta) y <b>Maps of a grid</b> crean listas; <b>Count</b>, <b>Item of a list</b> (0 el primero, −1 el último),
<b>Append</b>, <b>Join lists</b>, <b>Reverse list</b>, <b>Find in list</b> (el primer elemento que contiene, empieza
por… un patrón — p. ej. una línea de la cabecera con “Bias” — y su índice), <b>Average images</b> (media o mediana, alineadas
si se elige),
<b>Statistics of a list</b> y <b>List to curve</b> las usan; <b>For each</b> ejecuta un diagrama para cada elemento; <b>Save
animated GIF</b> y <b>Save movie</b> escriben una lista de imágenes.</p>
<p><b>Collect across files</b> reúne lo que recibe de cada archivo en una sola lista: los bloques que le siguen se ejecutan
<b>una vez, cuando se han procesado todos los archivos</b> — p. ej. el promedio de todas las imágenes, la rugosidad de cada archivo frente a su
número (List to curve, y luego Save as text o Show in a window).  Esos bloques solo pueden tomar lo que viene después del
collect (o constantes): Check lo indica en caso contrario.</p>
"""),
    'programming.fits': (
        '2d4dc9a3c5',
        'Ajustes con valores iniciales',
        'Los ajustes no lineal, fuerza-distancia, definido por el usuario, del gap superconductor y Kondo como bloques.',
        """
<p>Los ajustes de <m>Procesamiento avanzado ▸ Ajuste</m>, <m>Gap superconductor</m> y <m>Resonancia Kondo</m> también son bloques
(Fitting &amp; peaks): <b>Nonlinear curve fit</b> (una función de su biblioteca: Gauss, Lorentz, Voigt, exponenciales,
Boltzmann, Lennard-Jones, Morse…), <b>Force-distance fit</b> (van der Waals, electrostática, Hertz, DMT, Sneddon,
películas…), <b>Custom defined fit</b> (una fórmula de x escrita: cualquier otro nombre en ella es un parámetro), <b>Superconducting
gap fit</b> (BCS, Dynes, anisótropo, onda d, dos gaps, McMillan, ruptura de pares…, con la temperatura, el ensanchamiento por
lock-in, la punta y el fondo) y <b>Kondo resonance fit</b> (Fano, Frota, Lorentz, desdoblada).</p>
<ul>
<li><b>Valores iniciales</b>: pares <code>name = value</code>, separados por <code>;</code> (o en líneas propias),
un valor con su unidad si se desea — p. ej. <code>Δ = 1.2 meV; Γ = 0.05 meV</code>, <code>xc = 20 mV; w = 5 mV</code>.
Los parámetros no indicados se hallan a partir de la curva, como los halla <i>Inicializar</i> en las ventanas de ajuste.  La línea
bajo el bloque (y la lista de funciones) muestra los parámetros de cada función; los nombres griegos pueden escribirse con letras
(Delta, Gamma, nu, alpha…).</li>
<li><b>Fijo</b>: los mismos pares, con esos parámetros mantenidos en su valor (p. ej. <code>ν = 0.3; R = 20 nm</code> para un
ajuste de Hertz).  Los parámetros que una ventana de ajuste mantiene fijos al principio siguen así (p. ej. la T de un gap en la temperatura indicada, V0 en 0)
salvo que se nombren en <b>Free</b>.</li>
<li><b>Desde</b> / <b>To</b>: el rango ajustado (con su unidad; vacío: la curva entera); <b>Curves fitted</b>: la primera
curva o todas las curvas; <b>Iterations at most</b>.  Los ajustes del gap y Kondo: <i>Ajustar hasta converger</i> o el <i>Mejor
ajuste</i> (se prueban rangos, valores iniciales y fondos, y se conserva el mejor), como sus ventanas.</li>
<li>Salida: <b>Values</b> — cada parámetro con su error (en su unidad: una energía en eV para una polarización en V), R², el χ²
reducido y los puntos ajustados (todas las curvas: cada nombre precedido del de la curva) — para una tabla, una decisión (Compare) o un
gráfico entre archivos; <b>Curves</b> — las curvas ajustadas sobre el rango, para guardarlas o mostrarlas.</li>
</ul>
<example title="Un mapa de gap de muchos espectros">Files (todos los espectros de una carpeta) → Read curves → Superconducting gap fit
(Dynes, 1.3 K, valores iniciales Δ = 1 meV) → Table of values: Δ, Γ y sus errores de cada archivo en un solo CSV; con Get a
value (Δ), Collect across files y List to curve, Δ frente al número del archivo.</example>
<p>Un ajuste que no puede hacerse sobre un archivo (una curva distinta del modelo) es el error de ese archivo: <i>Default on error</i>
lo captura; si no, el archivo se indica como fallido y se sigue con el siguiente.</p>
"""),
    'programming.blocks': (
        'bc9e5a12d7',
        'Los bloques',
        'Todos los bloques del editor de rutinas: lo que entra, lo que sale, lo que hacen.',
        """<p>Los bloques por categoría (en el editor: mantenga el ratón sobre un bloque, o haga clic en él, para ver su configuración).</p>
<table cellspacing="0" cellpadding="4">
<tr><th align="left">Bloque</th><th align="left">Entrada → salida</th><th align="left">Qué hace</th></tr>
<tr><td colspan="3"><b>Entradas (Inputs)</b></td></tr>
<tr><td valign="top">Files</td><td valign="top">— → File</td><td>Los archivos sobre los que se ejecuta la rutina, uno tras otro: los seleccionados en el explorador de datos al pulsar Ejecutar, los archivos enumerados aquí, o todos los archivos de una carpeta (su máscara, sus subcarpetas si se elige).</td></tr>
<tr><td valign="top">Read image</td><td valign="top">File → Image</td><td>La imagen de un archivo: el canal indicado (p. ej. Z, Current) en la dirección de escaneo elegida.</td></tr>
<tr><td valign="top">Read curves</td><td valign="top">File → Curves</td><td>Las curvas (espectros) de un archivo: los canales indicados, o todos.</td></tr>
<tr><td valign="top">Read grid</td><td valign="top">File → Grid</td><td>La espectroscopía en rejilla (o en línea) de un archivo: el canal indicado.</td></tr>
<tr><td colspan="3"><b>Panel frontal (Front panel)</b></td></tr>
<tr><td valign="top">Number control</td><td valign="top">— → Number</td><td>Un número pedido al pulsar Ejecutar (su etiqueta y su valor en el panel frontal).</td></tr>
<tr><td valign="top">Text control</td><td valign="top">— → Text</td><td>Un texto pedido al pulsar Ejecutar.</td></tr>
<tr><td valign="top">Yes / no control</td><td valign="top">— → Boolean</td><td>Un sí / no pedido al pulsar Ejecutar.</td></tr>
<tr><td valign="top">Choice control</td><td valign="top">— → Text</td><td>Una de una lista de opciones (escritas: a; b; c), pedida al pulsar Ejecutar: un texto.</td></tr>
<tr><td valign="top">Folder control</td><td valign="top">— → Text</td><td>Una carpeta pedida al pulsar Ejecutar: conéctela a la entrada Folder de los bloques de guardado.</td></tr>
<tr><td colspan="3"><b>Estructuras (Structures)</b></td></tr>
<tr><td valign="top">For loop</td><td valign="top">Anything, Anything, Number → Anything, List, Number</td><td>Su diagrama ejecutado Count veces (doble clic para dibujarlo): el valor que pasa de una iteración a la siguiente (empezando por Start), Extra igual cada vez, y el Collect de cada iteración reunido en All.</td></tr>
<tr><td valign="top">While loop</td><td valign="top">Anything, Anything → Anything, List, Number</td><td>Su diagrama ejecutado una y otra vez mientras su Continue sea verdadero (doble clic para dibujarlo); el valor que pasa de una iteración a la siguiente, y cada Collect reunido en All.</td></tr>
<tr><td valign="top">For each</td><td valign="top">List, Anything, Anything → Anything, List, Number</td><td>Su diagrama ejecutado para cada elemento de una lista (doble clic para dibujarlo): el elemento y su índice, el valor que pasa de un elemento al siguiente, y cada Collect reunido en All.</td></tr>
<tr><td valign="top">Subroutine</td><td valign="top">Anything, Anything, Anything → Anything, Anything</td><td>Un diagrama propio usado como un solo bloque (doble clic para dibujarlo; guárdelo para usarlo en otras rutinas): In 1–3 entran en él, Out 1–2 salen.</td></tr>
<tr><td colspan="3"><b>Cuerpo de un bucle (Loop body)</b></td></tr>
<tr><td valign="top">Loop iteration</td><td valign="top">— → Anything, Anything, Anything, Number</td><td>En el diagrama de un bucle: el valor que pasa desde la iteración anterior (Start la primera vez), el elemento (For each), Extra, y el índice de la iteración (0 la primera).</td></tr>
<tr><td valign="top">Loop next</td><td valign="top">Anything, Anything, Boolean → —</td><td>En el diagrama de un bucle: el valor para la siguiente iteración (el último sale del bucle), un resultado que recoger (All: uno por iteración) y Continue (falso: el bucle se detiene).</td></tr>
<tr><td colspan="3"><b>Cuerpo de una subrutina (Subroutine body)</b></td></tr>
<tr><td valign="top">Subroutine inputs</td><td valign="top">— → Anything, Anything, Anything</td><td>En el diagrama de una subrutina: lo que entra en ella.</td></tr>
<tr><td valign="top">Subroutine outputs</td><td valign="top">Anything, Anything → —</td><td>En el diagrama de una subrutina: lo que sale de ella.</td></tr>
<tr><td colspan="3"><b>Decisiones (Decisions)</b></td></tr>
<tr><td valign="top">If</td><td valign="top">Boolean, Anything → Anything, Anything</td><td>Los datos van por la rama True o por la False según la condición: los bloques de la otra rama no se ejecutan (para este archivo).  Merge branches las vuelve a unir.</td></tr>
<tr><td valign="top">Select</td><td valign="top">Boolean, Anything, Anything → Anything</td><td>A si la condición es verdadera, si no B (se calculan ambas).</td></tr>
<tr><td valign="top">Merge branches</td><td valign="top">Anything, Anything → Anything</td><td>La que se haya ejecutado de A y B (las dos ramas de un If unidas de nuevo).</td></tr>
<tr><td valign="top">Compare</td><td valign="top">Number or Text, Number or Text → Boolean</td><td>Compara dos números (o textos): A &gt; B, A ≥ B, A = B…</td></tr>
<tr><td valign="top">In range</td><td valign="top">Number, Number, Number → Boolean</td><td>Si X está entre Low y High.</td></tr>
<tr><td valign="top">And / Or</td><td valign="top">Boolean, Boolean → Boolean</td><td>A y B, A o B, solo uno de ellos…</td></tr>
<tr><td valign="top">Not</td><td valign="top">Boolean → Boolean</td><td>Verdadero pasa a falso y viceversa.</td></tr>
<tr><td valign="top">Yes / no</td><td valign="top">— → Boolean</td><td>Una constante: verdadero o falso.</td></tr>
<tr><td valign="top">Default on error</td><td valign="top">Anything, Anything → Anything</td><td>Los datos si los bloques anteriores pudieron obtenerlos, si no Fallback (el error capturado: el archivo sigue adelante).</td></tr>
<tr><td valign="top">Skip file if</td><td valign="top">Boolean → —</td><td>Este archivo se omite cuando la condición es verdadera (no es un fallo).</td></tr>
<tr><td valign="top">Stop run if</td><td valign="top">Boolean → —</td><td>La ejecución termina tras este archivo cuando la condición es verdadera.</td></tr>
<tr><td colspan="3"><b>Números (Numbers)</b></td></tr>
<tr><td valign="top">Number</td><td valign="top">— → Number</td><td>Un número constante.</td></tr>
<tr><td valign="top">Arithmetic</td><td valign="top">Number, Number → Number</td><td>A + B, A − B, A × B, A ÷ B, A ^ B, el menor, el mayor…</td></tr>
<tr><td valign="top">Function</td><td valign="top">Number → Number</td><td>|A|, −A, √A, A², 1/A, exp, ln, log₁₀, sin, cos, tan, redondeado…</td></tr>
<tr><td valign="top">Formula</td><td valign="top">Number, Number, Number, Number → Number</td><td>Una fórmula de a, b, c, d (p. ej. sqrt(a^2 + b^2) / c, a if a &gt; 0 else -a): + − * / ^, comparaciones, and / or / not, funciones (sqrt, exp, ln, log10, sin, cos, atan2, min, max, round…), pi, e.</td></tr>
<tr><td valign="top">Get a value</td><td valign="top">Values → Number</td><td>Uno de los valores (p. ej. “RMS” de Roughness) como número.</td></tr>
<tr><td valign="top">Make values</td><td valign="top">Number, Number, Number, Number → Values</td><td>Hasta cuatro números como valores con nombre (para una tabla).</td></tr>
<tr><td valign="top">Merge values</td><td valign="top">Values, Values → Values</td><td>Los valores de A y de B juntos.</td></tr>
<tr><td colspan="3"><b>Texto (Text)</b></td></tr>
<tr><td valign="top">Text</td><td valign="top">— → Text</td><td>Un texto constante.</td></tr>
<tr><td valign="top">Join texts</td><td valign="top">Anything, Anything → Text</td><td>A y B unidos (con un separador).</td></tr>
<tr><td valign="top">Format text</td><td valign="top">Anything, Anything, Anything → Text</td><td>Un texto con campos: {a} {b} {c} (conectados), {file}, {n} (el número del archivo), {i} (la iteración); números con el formato pedido: {a:.3g}, {b:.2f}.</td></tr>
<tr><td valign="top">Text matches</td><td valign="top">Text → Boolean</td><td>Si un texto contiene, empieza por, termina en… un patrón (p. ej. un nombre de archivo con “dIdV”).</td></tr>
<tr><td valign="top">Number to text</td><td valign="top">Number → Text</td><td>Un número escrito como texto (con su unidad y su prefijo: 5.16 nm).</td></tr>
<tr><td valign="top">Text to number</td><td valign="top">Text → Number</td><td>Un texto leído como número (“5 nm” → 5e-9).</td></tr>
<tr><td valign="top">Split text</td><td valign="top">Text → List, Number</td><td>Un texto cortado en una lista de textos: en un separador (p. ej. las partes de un nombre de archivo en “_”), en líneas (una cabecera), en palabras, o en una expresión regular.</td></tr>
<tr><td valign="top">Part of a text</td><td valign="top">Text, Number → Text, Number</td><td>Una parte de un texto cortado en un separador (0 la primera, −1 la última): p. ej. la parte 2 de “TaSSe_240206_340mK_127” en “_” es “340mK”.</td></tr>
<tr><td valign="top">Scan text</td><td valign="top">Text → Text, Text, Text, Text, Boolean</td><td>Un texto leído con una plantilla (lo contrario de Format text): {a} {b} {c} {d} toman lo que hay, * omite una parte, el resto debe estar tal como está escrito — p. ej. {a}_{b}_{c}mK_{d} sobre “TaSSe_240206_340mK_127”: a = TaSSe, b = 240206, c = 340, d = 127.  Found: está escrito así.</td></tr>
<tr><td valign="top">Match pattern</td><td valign="top">Text → Boolean, Text, Text, Text, Text, Text, Text</td><td>La primera coincidencia de una expresión regular en un texto: la coincidencia, sus grupos ( … ), lo que hay antes y después; Found: hay una (p. ej. (\\d+)mK encuentra 340mK, grupo 1: 340).</td></tr>
<tr><td valign="top">Number in text</td><td valign="top">Text → Number, Number, Text, Text, Boolean, List</td><td>Un número escrito en un texto, con su unidad y su prefijo: el primero (0), el segundo (1)… el último (−1), o el que está en una unidad — “K” encuentra 340mK (0.34 K), “V” encuentra 500mV; Number en SI, Value tal como está escrito; Found: hay uno; All: todos los números del texto (SI).</td></tr>
<tr><td valign="top">Text subset</td><td valign="top">Text → Text</td><td>Parte de un texto por posición: desde un carácter (0 el primero; −3: tres desde el final), tantos caracteres (0: hasta el final).</td></tr>
<tr><td valign="top">Replace text</td><td valign="top">Text → Text, Number</td><td>Un texto con una parte sustituida por otra (todas las veces o la primera): p. ej. “_” por un espacio, “.sxm” por nada; con una expresión regular si se elige.  Count: cuántas veces.</td></tr>
<tr><td valign="top">Change text</td><td valign="top">Text → Text</td><td>Un texto en mayúsculas o minúsculas, con mayúscula inicial, sin los espacios de sus extremos o de todas partes.</td></tr>
<tr><td valign="top">Text length</td><td valign="top">Text → Number</td><td>Cuántos caracteres tiene un texto.</td></tr>
<tr><td colspan="3"><b>Listas (Lists)</b></td></tr>
<tr><td valign="top">Range</td><td valign="top">Number, Number, Number → List</td><td>Los números de Start a Stop con paso Step (p. ej. 0, 0.5 … 5).</td></tr>
<tr><td valign="top">List of numbers</td><td valign="top">— → List</td><td>Números escritos (1, 2, 5 o 10 mV; 20 mV…).</td></tr>
<tr><td valign="top">Channels of a file</td><td valign="top">File → List</td><td>Todos los canales de imagen de un archivo (con nombre, en una dirección) como lista de imágenes (p. ej. los fotogramas de una película).</td></tr>
<tr><td valign="top">Maps of a grid</td><td valign="top">Grid → List</td><td>Los mapas de una rejilla (uno por valor de barrido) como lista de imágenes.</td></tr>
<tr><td valign="top">Count</td><td valign="top">List → Number</td><td>Cuántos elementos tiene una lista.</td></tr>
<tr><td valign="top">Item of a list</td><td valign="top">List, Number → Anything</td><td>El elemento en un índice (0 el primero, −1 el último).</td></tr>
<tr><td valign="top">Append</td><td valign="top">List, Anything → List</td><td>La lista con el elemento añadido al final (sin lista: una lista de uno).</td></tr>
<tr><td valign="top">Join lists</td><td valign="top">List, List → List</td><td>Los elementos de A y luego los de B.</td></tr>
<tr><td valign="top">Reverse list</td><td valign="top">List → List</td><td>Los elementos en orden inverso.</td></tr>
<tr><td valign="top">Average images</td><td valign="top">List → Image</td><td>Las imágenes de una lista promediadas píxel a píxel (media o mediana), alineadas antes si se elige.</td></tr>
<tr><td valign="top">Statistics of a list</td><td valign="top">List → Values</td><td>Número, media, desviación típica, mínimo, máximo, mediana y suma de una lista de números.</td></tr>
<tr><td valign="top">List to curve</td><td valign="top">List, List → Curves</td><td>Una lista de números (Y; X opcional, si no 1, 2, 3…) como curva — p. ej. un valor de cada archivo frente a su número.</td></tr>
<tr><td valign="top">Collect across files</td><td valign="top">Anything → List</td><td>Reúne lo que recibe de cada archivo en una sola lista: los bloques que le siguen se ejecutan una vez, cuando se han procesado todos los archivos (p. ej. el promedio de todas las imágenes, un valor frente al número del archivo).</td></tr>
<tr><td valign="top">Find in list</td><td valign="top">List → Anything, Number, Boolean</td><td>El primer elemento de una lista que contiene, empieza por… un patrón (p. ej. la línea de una cabecera con “Bias”), y su índice; Found: hay uno (si no, índice −1).</td></tr>
<tr><td colspan="3"><b>Información (Information)</b></td></tr>
<tr><td valign="top">File information</td><td valign="top">File → Text, Text, Text, Number, Number, Text, Text, Text, Text</td><td>El nombre del archivo (sin su extensión), la carpeta, la extensión, el tamaño (bytes), su número en la ejecución, su nombre completo (con la extensión), el nombre de su carpeta sola, su ruta completa y cuándo se modificó por última vez (2026-11-30 14:15:00) — sus partes: Part of a text, Scan text, Number in text.</td></tr>
<tr><td valign="top">Image information</td><td valign="top">Image → Number, Number, Number, Number, Text, Text</td><td>Los píxeles, el tamaño, el canal y la unidad de la imagen.</td></tr>
<tr><td valign="top">Curves information</td><td valign="top">Curves → Number, Number, Number, Number</td><td>Cuántas curvas, sus puntos, su rango de X.</td></tr>
<tr><td valign="top">Grid information</td><td valign="top">Grid → Number, Number, Number, Number, Number</td><td>Los puntos y el barrido de la rejilla.</td></tr>
<tr><td valign="top">Metadata value</td><td valign="top">Image or Curves or Grid or File → Number, Text</td><td>Un valor de la cabecera o de la información del archivo (p. ej. Bias, Setpoint, Temperature, Date): como número (SI) y como texto — de los datos leídos, o de un archivo directamente desde el bloque Files.</td></tr>
<tr><td valign="top">Header lines</td><td valign="top">File → List, Text, Number</td><td>El texto al principio de un archivo — su cabecera — línea a línea: hasta donde empiezan sus datos (el final de la cabecera de los formatos habituales, los datos binarios), o hasta un texto propio.</td></tr>
<tr><td valign="top">Header value</td><td valign="top">File → Text, Number, Text, Boolean</td><td>El valor de un nombre en las líneas de cabecera de un archivo (p. ej. Bias, Scan&gt;speed, :Z-CONTROLLER:): lo que sigue al nombre en su línea, o la línea siguiente cuando el nombre está solo en la suya; como texto y como número (con su unidad si está escrita).  Found: el nombre está.</td></tr>
<tr><td valign="top">All metadata</td><td valign="top">Image or Curves or Grid or File → List, List, Values, Text, Number</td><td>Todas las entradas de la cabecera y de la información de un archivo (o solo aquellas cuyo nombre contiene una de las palabras escritas, a; b): sus nombres y valores como listas de textos, los números entre ellos como valores (para una Table of values), y todo como un texto (nombre = valor, una línea cada uno).</td></tr>
<tr><td colspan="3"><b>Procesamiento de imagen (Image processing)</b></td></tr>
<tr><td valign="top">Plane</td><td valign="top">Image → Image</td><td>Se resta el plano ajustado a toda la imagen (mínimos cuadrados).</td></tr>
<tr><td valign="top">2nd-order fit</td><td valign="top">Image → Image</td><td>Se resta la superficie de 2.º orden ajustada a toda la imagen.</td></tr>
<tr><td valign="top">Polynomial fit</td><td valign="top">Image → Image</td><td>Se resta la superficie polinómica del orden elegido.</td></tr>
<tr><td valign="top">Flatten</td><td valign="top">Image → Image</td><td>A cada línea de barrido (o columna) se le resta su desplazamiento, su recta o su parábola — o un desplazamiento robusto.</td></tr>
<tr><td valign="top">Derivative</td><td valign="top">Image → Image</td><td>La derivada de la imagen a lo largo de X o de Y, sobre un intervalo de píxeles, según el modelo elegido.</td></tr>
<tr><td valign="top">Equalize</td><td valign="top">Image → Image</td><td>El rango de colores fijado en la media ± un número de desviaciones típicas (los valores fuera de él, recortados).</td></tr>
<tr><td valign="top">Smooth 3 × 3</td><td valign="top">Image → Image</td><td>Cada píxel sustituido por el promedio de los 3 × 3 píxeles que lo rodean.</td></tr>
<tr><td valign="top">Gaussian smooth</td><td valign="top">Image → Image</td><td>Cada píxel, el promedio ponderado de los que lo rodean, con el peso cayendo a 1/e a las distancias de decaimiento (píxeles).</td></tr>
<tr><td valign="top">Matrix convolution</td><td valign="top">Image → Image</td><td>La imagen convolucionada con una de las matrices predefinidas.</td></tr>
<tr><td valign="top">Nonlinear filter</td><td valign="top">Image → Image</td><td>Mediana, eliminación conservadora de ruido, mínimo, máximo... sobre un cuadrado de píxeles.</td></tr>
<tr><td valign="top">Remove scars</td><td valign="top">Image → Image</td><td>Las rayas cortas brillantes u oscuras a lo largo de las líneas de barrido, sustituidas por las líneas contiguas.</td></tr>
<tr><td valign="top">Terrace levelling</td><td valign="top">Image → Image</td><td>Las terrazas halladas entre los bordes de escalón, niveladas con un único fondo ajustado a todas ellas.</td></tr>
<tr><td valign="top">Derivative (simple)</td><td valign="top">Image → Image</td><td>La derivada a lo largo de X a partir de los píxeles vecinos (Procesar ▸ Derivada).</td></tr>
<tr><td valign="top">Local plane / fit</td><td valign="top">Image → Image</td><td>El plano (superficie de 2.º orden o polinómica) ajustado a un área — en % de la imagen — restado de toda la imagen (Procesar ▸ Plano ▸ Plano local…).</td></tr>
<tr><td colspan="3"><b>Correcciones (Corrections)</b></td></tr>
<tr><td valign="top">Unrotate</td><td valign="top">Image → Image, Number</td><td>La imagen girada para que sus direcciones principales (bordes de escalón, filas, red) queden a lo largo de los ejes — halladas por sí mismo (Procesar ▸ Distorsión ▸ Deshacer rotación); Angle: el giro.</td></tr>
<tr><td valign="top">Line drift correction</td><td valign="top">Image → Image</td><td>Se elimina la deriva a lo largo de las líneas de barrido, hallada de línea a línea (cada línea desplazada de vuelta).</td></tr>
<tr><td valign="top">Lawler–Fujita correction</td><td valign="top">Image → Image</td><td>Se eliminan las distorsiones lentas de una red atómica (Procesamiento avanzado ▸ Corrección de Lawler–Fujita), con sus picos de Bragg hallados por sí mismo; o el campo de desplazamiento.</td></tr>
<tr><td valign="top">Recalibrate image</td><td valign="top">Image → Image</td><td>El tamaño y los valores de la imagen recalibrados: anchura, altura (escritas con su unidad; vacías: se mantienen), valores × factor + desplazamiento, y su unidad.</td></tr>
<tr><td colspan="3"><b>Máscaras (Masks)</b></td></tr>
<tr><td valign="top">Mask by level</td><td valign="top">Image → Image</td><td>Una máscara (una imagen de 1 y 0) de los píxeles por encima, por debajo, entre o fuera de unos niveles — en % del rango de la imagen, o escritos con su unidad.</td></tr>
<tr><td valign="top">Mask of scars</td><td valign="top">Image → Image</td><td>Una máscara de las cicatrices de las líneas de barrido (tal como las encuentra Eliminar cicatrices).</td></tr>
<tr><td valign="top">Combine masks</td><td valign="top">Image, Image → Image</td><td>A y B, A o B, A no B, solo uno, no A.</td></tr>
<tr><td valign="top">Interpolate masked data</td><td valign="top">Image, Image → Image</td><td>Los píxeles enmascarados sustituidos por valores interpolados a partir de su entorno (Procesar ▸ Máscara ▸ Interpolar datos enmascarados).</td></tr>
<tr><td valign="top">Plane outside the mask</td><td valign="top">Image, Image → Image</td><td>El plano (o superficie de 2.º orden) ajustado fuera (o dentro) de la máscara, restado de toda la imagen.</td></tr>
<tr><td valign="top">Keep the masked part</td><td valign="top">Image, Image → Image</td><td>Se conservan los píxeles dentro (o fuera) de la máscara, y los demás quedan sin datos (o con un valor).</td></tr>
<tr><td valign="top">Mask coverage</td><td valign="top">Image → Values</td><td>La fracción de la imagen que cubre una máscara, y sus píxeles.</td></tr>
<tr><td colspan="3"><b>Geometría (Geometry)</b></td></tr>
<tr><td valign="top">Rotate</td><td valign="top">Image → Image</td><td>La imagen girada un ángulo (en sentido antihorario) alrededor de su centro; los múltiplos de 90°, exactamente.</td></tr>
<tr><td valign="top">Mirror</td><td valign="top">Image → Image</td><td>La imagen reflejada horizontalmente (izquierda ↔ derecha) o verticalmente.</td></tr>
<tr><td valign="top">Redimension</td><td valign="top">Image → Image</td><td>La imagen remuestreada a los números de filas y columnas elegidos.</td></tr>
<tr><td valign="top">Crop</td><td valign="top">Image → Image</td><td>Se conserva una parte de la imagen: sus bordes izquierdo y superior, anchura y altura en % de la imagen.</td></tr>
<tr><td valign="top">Symmetrize</td><td valign="top">Image → Image</td><td>La imagen promediada sobre las operaciones de una simetría respecto a su centro (rotaciones, espejos).</td></tr>
<tr><td colspan="3"><b>Fourier</b></td></tr>
<tr><td valign="top">2D FFT</td><td valign="top">Image → Image</td><td>La transformada de Fourier 2D de la imagen (su módulo, potencia, fase...), frente a kx y ky.</td></tr>
<tr><td colspan="3"><b>Aritmética (Arithmetic)</b></td></tr>
<tr><td valign="top">Combine two images</td><td valign="top">Image, Image → Image</td><td>factor A · imagen A (+, × o ÷) factor B · imagen B, píxel a píxel (imágenes con los mismos píxeles): p. ej. la diferencia de dos imágenes con factor B = −1.</td></tr>
<tr><td valign="top">Scale and offset</td><td valign="top">Image → Image</td><td>Cada valor multiplicado por un factor y desplazado en una cantidad (se mantiene su unidad, o la escrita).</td></tr>
<tr><td valign="top">Image formula</td><td valign="top">Image, Image, Number, Number → Image</td><td>Una imagen nueva calculada píxel a píxel a partir de A (y de B, c, d; x, y: la posición del píxel): p. ej. log10(abs(A)), A - 0.5*B, where(A &gt; c, A, c), A * exp(-(x^2 + y^2) / d).</td></tr>
<tr><td colspan="3"><b>Análisis (Analysis)</b></td></tr>
<tr><td valign="top">Statistics</td><td valign="top">Image → Values</td><td>Media, mediana, desviación típica, mínimo, máximo y rango de los valores de la imagen.</td></tr>
<tr><td valign="top">Roughness</td><td valign="top">Image → Values</td><td>Los parámetros de rugosidad de la imagen: RMS (Sq), promedio (Sa), pico a pico, asimetría, curtosis, cociente de área superficial.</td></tr>
<tr><td valign="top">Grains (flooding)</td><td valign="top">Image → Values</td><td>Los huecos o colinas de la imagen a un nivel (en % de su rango de alturas): su número, área media, cobertura y distancia al vecino más próximo.</td></tr>
<tr><td valign="top">Maximum and minimum</td><td valign="top">Image → Values</td><td>El valor más alto y el más bajo, y dónde están.</td></tr>
<tr><td valign="top">Autocorrelation</td><td valign="top">Image → Image</td><td>La autocorrelación de la imagen (frente al desplazamiento Δx, Δy).</td></tr>
<tr><td valign="top">Cross-correlation</td><td valign="top">Image, Image → Image</td><td>La correlación cruzada de dos imágenes con los mismos píxeles.</td></tr>
<tr><td valign="top">Intensity histogram</td><td valign="top">Image, Image → Image, Values</td><td>El histograma 2D de los valores de dos imágenes píxel a píxel, con su correlación r y la recta ajustada.</td></tr>
<tr><td valign="top">Terraces &amp; step height</td><td valign="top">Image → Values, Image</td><td>Las terrazas halladas entre los bordes de escalón: la altura de escalón (y su error), su número, la imagen nivelada.</td></tr>
<tr><td valign="top">Curvature</td><td valign="top">Image → Values</td><td>Las curvaturas y los radios principales de la superficie de la imagen (ajustando una cuádrica).</td></tr>
<tr><td valign="top">Profile</td><td valign="top">Image → Curves</td><td>Los valores a lo largo de una línea desde un punto inicial hasta uno final (en % de la imagen).</td></tr>
<tr><td valign="top">Average profile</td><td valign="top">Image → Curves</td><td>La media de las columnas de la imagen a lo largo de X (o de sus filas a lo largo de Y), como curva (Procesar ▸ Imagen a curva).</td></tr>
<tr><td valign="top">Value at a point</td><td valign="top">Image → Number</td><td>El valor de la imagen en un punto (en % de la imagen).</td></tr>
<tr><td valign="top">Radial average</td><td valign="top">Image → Curves</td><td>La media (y la dispersión) de la imagen en anillos alrededor de un centro (en % de la imagen), frente al radio.</td></tr>
<tr><td colspan="3"><b>Curvas (Curves)</b></td></tr>
<tr><td valign="top">Smooth curves</td><td valign="top">Curves → Curves</td><td>Cada curva suavizada: media móvil, gaussiana o Savitzky–Golay.</td></tr>
<tr><td valign="top">Derivative of curves</td><td valign="top">Curves → Curves</td><td>La derivada de cada curva a lo largo de su eje X.</td></tr>
<tr><td valign="top">Invert curves</td><td valign="top">Curves → Curves</td><td>Cada curva invertida: y → −y, o reflejada respecto a x = 0.</td></tr>
<tr><td valign="top">Level curves</td><td valign="top">Curves → Curves</td><td>A cada curva se le resta su recta (mínimos cuadrados).</td></tr>
<tr><td valign="top">Redimension curves</td><td valign="top">Curves → Curves</td><td>Cada curva remuestreada al número de puntos elegido.</td></tr>
<tr><td valign="top">Average curves</td><td valign="top">Curves → Curves</td><td>El promedio de todas las curvas, como una sola curva.</td></tr>
<tr><td valign="top">1D FFT of curves</td><td valign="top">Curves → Curves</td><td>La transformada de Fourier de cada curva.</td></tr>
<tr><td valign="top">Curve statistics</td><td valign="top">Curves → Values</td><td>De cada curva: máximo, mínimo (y dónde), media e integral.</td></tr>
<tr><td valign="top">Integral of curves</td><td valign="top">Curves → Values</td><td>La integral de cada curva sobre un rango de X (escrito con su unidad: p. ej. −100 mV a 100 mV).</td></tr>
<tr><td valign="top">Curve formula</td><td valign="top">Curves, Number → Curves</td><td>La Y de cada curva calculada a partir de x, y (y c): p. ej. y / max(y), y - c*x, log10(abs(y)).</td></tr>
<tr><td valign="top">Recalibrate curves</td><td valign="top">Curves → Curves</td><td>X e Y × factor + desplazamiento, sus nombres y unidades.</td></tr>
<tr><td valign="top">Subtract a curve</td><td valign="top">Curves, Curves → Curves</td><td>A cada curva de A se le resta la primera curva de B (× un factor) en las mismas X (Procesar ▸ Curvas ▸ Restar).</td></tr>
<tr><td valign="top">Merge curves</td><td valign="top">Curves, Curves → Curves</td><td>Las curvas de A y de B juntas.</td></tr>
<tr><td valign="top">Pick a curve</td><td valign="top">Curves → Curves</td><td>Una curva de varias (0 la primera, −1 la última).</td></tr>
<tr><td valign="top">Align curves</td><td valign="top">Curves → Curves</td><td>Cada curva desplazada a lo largo de X sobre una de referencia (Procesar ▸ Curvas ▸ Alinear gráfico).</td></tr>
<tr><td valign="top">Curves to image</td><td valign="top">Curves → Image</td><td>Las curvas una encima de otra como una imagen (Procesar ▸ Curvas ▸ Curva a imagen).</td></tr>
<tr><td valign="top">Statistical quantities</td><td valign="top">Curves → Values</td><td>Todas las magnitudes estadísticas de las curvas (como Procesar ▸ Curvas ▸ Estadísticas).</td></tr>
<tr><td colspan="3"><b>Ajuste y picos (Fitting &amp; peaks)</b></td></tr>
<tr><td valign="top">Find peaks</td><td valign="top">Curves → Values</td><td>Los picos (o valles) más prominentes de la primera curva: su posición, valor, altura, anchura y prominencia.</td></tr>
<tr><td valign="top">Linear fit</td><td valign="top">Curves → Values, Curves</td><td>La recta ajustada a la primera curva: ordenada en el origen, pendiente, sus errores, R²; y la recta.</td></tr>
<tr><td valign="top">Polynomial fit</td><td valign="top">Curves → Values, Curves</td><td>El polinomio ajustado a la primera curva: sus coeficientes, sus errores, R²; y la curva.</td></tr>
<tr><td valign="top">Baseline</td><td valign="top">Curves → Curves</td><td>A cada curva se le resta (o divide) una línea base: polinómica, por los extremos, mínimos cuadrados asimétricos, Shirley, el mínimo.</td></tr>
<tr><td valign="top">Gap estimate</td><td valign="top">Curves → Values</td><td>El gap superconductor estimado a partir de la forma de la primera curva: Δ, su centro, Γ…</td></tr>
<tr><td valign="top">Resonance estimate</td><td valign="top">Curves → Values</td><td>Una resonancia (Kondo, Fano) estimada a partir de la primera curva: su centro, altura y semianchura.</td></tr>
<tr><td valign="top">KPFM parabola</td><td valign="top">Curves → Values</td><td>Las parábolas ajustadas a curvas Δf(V): la diferencia de potencial de contacto V_CPD (su vértice).</td></tr>
<tr><td valign="top">Force deconvolution</td><td valign="top">Curves → Curves</td><td>La fuerza punta–muestra (y la energía) de una curva Δf(z), por Sader–Jarvis o por los otros métodos.</td></tr>
<tr><td valign="top">Nonlinear curve fit</td><td valign="top">Curves → Values, Curves</td><td>Una función de la biblioteca (Gauss, Lorentz, Voigt, exponenciales, Boltzmann, Lennard-Jones, Morse…) ajustada a la curva: sus parámetros con sus errores, R², y la curva ajustada (Procesamiento avanzado ▸ Ajuste ▸ Ajuste no lineal de curvas).</td></tr>
<tr><td valign="top">Force-distance fit</td><td valign="top">Curves → Values, Curves</td><td>Un modelo de la fuerza punta–muestra (van der Waals, electrostática, Hertz, DMT, Sneddon, películas…) ajustado a una curva de fuerza (Procesamiento avanzado ▸ Ajuste ▸ Ajuste de curvas fuerza-distancia).</td></tr>
<tr><td valign="top">Custom defined fit</td><td valign="top">Curves → Values, Curves</td><td>Una fórmula de x y de parámetros escrita (p. ej. y0 + A*exp(-x/t), a*x^2 + b*x + c) ajustada a la curva (Procesamiento avanzado ▸ Ajuste ▸ Ajuste definido por el usuario).</td></tr>
<tr><td valign="top">Superconducting gap fit</td><td valign="top">Curves → Values, Curves</td><td>Un gap superconductor ajustado a un espectro dI/dV — BCS, Dynes, anisótropo, onda d, dos gaps, McMillan, ruptura de pares… con la temperatura y el ensanchamiento por lock-in, una punta normal o superconductora (Procesamiento avanzado ▸ Gap superconductor ▸ Ajuste del gap SC).</td></tr>
<tr><td valign="top">Kondo resonance fit</td><td valign="top">Curves → Values, Curves</td><td>Una resonancia Kondo (Fano, Frota, Lorentz, desdoblada) ajustada a un espectro, con la temperatura y el ensanchamiento por lock-in (Procesamiento avanzado ▸ Resonancia Kondo ▸ Ajuste Kondo).</td></tr>
<tr><td colspan="3"><b>Rejillas (Grids)</b></td></tr>
<tr><td valign="top">Map at a sweep value</td><td valign="top">Grid → Image</td><td>El mapa de la rejilla en un valor de su barrido (escrito con su unidad: p. ej. 100 mV), el registrado más cercano.</td></tr>
<tr><td valign="top">Integral map</td><td valign="top">Grid → Image</td><td>La integral de cada espectro de la rejilla sobre un rango del barrido, como mapa.</td></tr>
<tr><td valign="top">Average spectrum</td><td valign="top">Grid → Curves</td><td>El promedio de todos los espectros de la rejilla.</td></tr>
<tr><td valign="top">Spectrum at a point</td><td valign="top">Grid → Curves</td><td>El espectro de la rejilla en un punto (en % de su marco).</td></tr>
<tr><td valign="top">Average spectrum of an area</td><td valign="top">Grid → Curves</td><td>La media de los espectros de un área (en % del marco).</td></tr>
<tr><td valign="top">Feature map</td><td valign="top">Grid → Image</td><td>Un mapa de lo que se mide sobre cada espectro (Mapas espectroscópicos ▸ Mapas de características e integrales de una rejilla): el valor a una energía, la media o la integral sobre un rango, la energía, altura, prominencia, FWHM… de un pico o valle.</td></tr>
<tr><td valign="top">Ratio maps (Z, R)</td><td valign="top">Grid → Grid</td><td>Mapas de cociente sin punto de consigna: Z(E) = g(+E)/g(−E), o R = I(+E)/|I(−E)| (E de From a To).</td></tr>
<tr><td valign="top">Process every map</td><td valign="top">Grid → Grid</td><td>Un paso de procesamiento aplicado a cada mapa de la rejilla (plano, aplanado, suavizado…).</td></tr>
<tr><td colspan="3"><b>Avanzado (Advanced)</b></td></tr>
<tr><td valign="top">Geometric phase analysis</td><td valign="top">Image → Image</td><td>El análisis de fase geométrica de una imagen de red (con sus dos picos de Bragg hallados por sí mismo): la fase o la amplitud de un pico, o un mapa de deformación.</td></tr>
<tr><td valign="top">MFM force gradient</td><td valign="top">Image → Image</td><td>Una imagen de MFM de fase, desplazamiento de frecuencia o amplitud como el gradiente de fuerza sobre la punta.</td></tr>
<tr><td valign="top">Lift height shift</td><td valign="top">Image → Image</td><td>La imagen tal como se mediría más alta (&gt; 0) o más baja (&lt; 0).</td></tr>
<tr><td valign="top">Cantilever tilt correction</td><td valign="top">Image → Image</td><td>Se elimina la asimetría de una punta inclinada respecto a la normal.</td></tr>
<tr><td valign="top">Magnetic and non-magnetic signals</td><td valign="top">Image, Image → Image, Image</td><td>Dos imágenes de imantación opuesta: la parte magnética (A − B)/2 y el resto (A + B)/2.</td></tr>
<tr><td colspan="3"><b>Salidas (Outputs)</b></td></tr>
<tr><td valign="top">Save picture</td><td valign="top">Image, Text, Text → —</td><td>La imagen guardada como imagen en los colores de una paleta (con una barra de escala si se elige).</td></tr>
<tr><td valign="top">Save data</td><td valign="top">Image or Curves or Grid, Text, Text → —</td><td>Los datos guardados en el formato propio del programa (.yidata: se vuelve a abrir con su configuración y sus notas de procesamiento), o como HDF5 / NeXus (.nxs: para otros programas — MATLAB, Python, Origin…).</td></tr>
<tr><td valign="top">Save as text</td><td valign="top">Image or Curves or Grid, Text, Text → —</td><td>Los datos guardados como texto: una imagen como matriz, las curvas en columnas, una rejilla con un espectro por fila.</td></tr>
<tr><td valign="top">Table of values</td><td valign="top">Values, Values, Values → —</td><td>Los valores medidos en cada archivo reunidos en una tabla (una fila por archivo), escrita como archivo CSV cuando se han procesado todos los archivos.</td></tr>
<tr><td valign="top">Show in a window</td><td valign="top">Image or Curves or Grid → —</td><td>Los datos abiertos en una ventana del espacio de trabajo (como mucho el número elegido: una ejecución larga no llena la pantalla).</td></tr>
<tr><td valign="top">Save 3D picture</td><td valign="top">Image, Text, Text → —</td><td>La imagen dibujada en 3D (Procesar ▸ Vista 3D) en una paleta, guardada como imagen PNG.</td></tr>
<tr><td valign="top">Save 3D model (STL)</td><td valign="top">Image, Text, Text → —</td><td>La imagen como sólido para impresión 3D (STL binario).</td></tr>
<tr><td valign="top">Save animated GIF</td><td valign="top">List, Text, Text → —</td><td>Una lista de imágenes (p. ej. los mapas de una rejilla, una imagen de cada archivo) como GIF animado.</td></tr>
<tr><td valign="top">Save movie</td><td valign="top">List, Text, Text → —</td><td>Una lista de imágenes como película del programa (.mpp: se abre como ventana de película).</td></tr>
<tr><td valign="top">Write text file</td><td valign="top">Anything → —</td><td>Textos escritos en un archivo de texto, una línea por archivo (una lista: una línea por elemento) — p. ej. el nombre de un archivo y los valores leídos de su nombre y su cabecera (Format text) —, cuando se han procesado todos los archivos.</td></tr>
<tr><td colspan="3"><b>Sondas (Probes)</b></td></tr>
<tr><td valign="top">Probe</td><td valign="top">Anything → Anything</td><td>Escribe lo que circula por su cable en los mensajes (para cada archivo, cada iteración) y lo transmite.</td></tr>
<tr><td valign="top">Message</td><td valign="top">Text → —</td><td>Escribe un texto en los mensajes (p. ej. creado con Format text).</td></tr>
<tr><td colspan="3"><b>Notas (Notes)</b></td></tr>
<tr><td valign="top">Note</td><td valign="top">— → —</td><td>Una nota escrita en el diagrama (no se ejecuta).</td></tr>
</table>"""),
}
