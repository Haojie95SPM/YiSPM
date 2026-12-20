# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Spanish (Español): the pages of :mod:`yispm.gui.manual.ch_start`.
Each page: (the fingerprint of the English page, title, summary, body) — see
:mod:`yispm.gui.manual.translation`."""

PAGES = {
    'start': (
        'b8de602a6a',
        'Primeros pasos',
        'La ventana principal, tres ejemplos prácticos desde el archivo hasta el resultado y las ideas que hay detrás de cada herramienta.',
        """
<p>Este capítulo es la forma más rápida de entrar en el programa.  [[start.window]] nombra las partes de la pantalla; los tres
ejemplos muestran cada uno un trabajo completo: usan las herramientas que más necesitará y enlazan con sus páginas para los
detalles.  [[start.concepts]] explica las pocas ideas que sigue toda herramienta (el historial de procesamiento, «tal como se
muestra», las ventanas nuevas, las unidades): léalo una vez y el resto del programa se comportará como usted espera.</p>
"""),
    'start.window': (
        'a77b6826c9',
        'La ventana principal',
        'Menús, barras de herramientas, el área de trabajo con sus ventanas y la barra de estado.',
        """
<p>La ventana principal lo contiene todo; las ventanas de datos viven dentro de ella, en el <b>área de trabajo</b> gris.</p>
<h3>De arriba abajo</h3>
<ol>
<li><b>La barra de menús</b>:
<ul>
<li><m>Archivo</m> — abrir archivos ([[files.open]], [[files.heuristic]]), el [[files.browser]], [[files.save-as]],
[[files.batch]], [[files.sessions]], [[files.representation]];</li>
<li><m>Edición</m> — copiar el último gráfico en el que se hizo clic como imagen, como gráficos vectoriales o como números, y pegar
ventanas ([[files.clipboard]]);</li>
<li><m>Ver</m> — el tamaño de las vistas previas del explorador, y qué barras de herramientas y qué barra de estado se muestran;</li>
<li><m>Procesar</m> — todas las herramientas de imágenes y de curvas ([[process]], [[analysis]], [[curves]], [[display]]);</li>
<li><m>Procesamiento avanzado</m> — ajuste, picos, gaps superconductores, resonancias Kondo, STS e imágenes dependientes de la
puerta, QPI, análisis de fase geométrica, mapas espectroscópicos, ncAFM, paletas ([[advanced]]);</li>
<li><m>Ventana</m> — organizar las ventanas ([[windows.arrange]]);</li>
<li><m>Ayuda</m> — este manual, los formatos de archivo compatibles, la licencia, Acerca de (con la forma de citar el programa).</li>
<li>Justo después del menú <m>Ayuda</m>, el <b>cuadro de búsqueda</b> (<k>Ctrl+F</k>): escriba unas letras del nombre de una herramienta,
o de lo que hace — «gauss», «deriva», «altura de escalón» — y los elementos de menú y las páginas de este manual que coinciden se
despliegan al instante (primero los nombres que empiezan por lo que escribió; una herramienta no disponible para la ventana activa
aparece atenuada).  <k>Enter</k> o un clic ejecuta la herramienta o abre la página; <k>Esc</k> borra el cuadro.</li>
</ul></li>
<li><b>La barra de herramientas principal</b>: Abrir, Apertura heurística, Guardar como, Cargar sesión, Guardar sesión, Explorador de
datos y los cuatro tamaños de vista previa del explorador.</li>
<li><b>Las barras de herramientas contextuales</b>: la barra de herramientas <b>Imagen:</b> aparece cuando el último gráfico en el que se
hizo clic es una imagen o un mapa, y la barra <b>Curva:</b> cuando es un gráfico de curvas.  Contienen las herramientas del menú
Procesar como botones con icono, agrupadas por finalidad ([[windows.toolbars]]).</li>
<li><b>El área de trabajo</b>: los exploradores de datos y una ventana por cada conjunto de datos.  Las ventanas se pueden mover,
redimensionar, minimizar, maximizar y organizar en mosaico o en cascada.</li>
<li><b>La barra de estado</b> (abajo): mensajes — lo que una herramienta espera que haga a continuación («arrastre el área…»), lo que
se ha hecho, los valores medidos, los errores.</li>
</ol>
<tip>Sitúe el puntero sobre cualquier botón o elemento de menú: su descripción emergente y la barra de estado dicen lo que hace.  Los
elementos atenuados no se aplican a la ventana activa (p. ej. una herramienta de curvas mientras hay una imagen activa).</tip>
<h3>El menú Ver</h3>
<ul>
<li><m>Ver ▸ Tamaño de la vista previa</m>: vistas previas Pequeño (64 px), Mediano (128 px), Grande (256 px, al inicio) o Extragrande
(512 px) en cada explorador de datos abierto — también con los cuatro botones de cuadrícula de la barra de herramientas principal.</li>
<li><m>Ver ▸ Tamaño de los iconos</m>: iconos Extrapequeño (16 px), Pequeño (20 px), Mediano (24 px, al principio), Grande (32 px) o
Extragrande (40 px) en las barras de herramientas de imagen y de curvas (se conservan para el próximo inicio).  Las herramientas se
distribuyen de nuevo según el ancho de la ventana: con iconos más pequeños pueden caber todas en una sola fila, y con iconos más
grandes hacen falta más filas (las herramientas de imagen con <m>Ver ▸ Barra de herramientas de imagen completa</m>; véase
[[windows.toolbars]]).</li>
<li><m>Ver ▸ Tema</m>: <b>Auto</b> (claro u oscuro según la configuración del sistema, y lo sigue cuando esta cambia),
<b>Claro</b> (al principio), <b>Oscuro</b>, <b>Horario claro / oscuro</b> o <b>Diseño personalizado</b>: los colores de las ventanas, los menús, las
barras de herramientas y los cuadros de diálogo (se conservan para el próximo inicio).  <b>Horario claro / oscuro</b> pide un horario
— la hora a la que empieza el tema claro y la hora a la que empieza el oscuro (p. ej. 07:00 y 19:00; cada uno rige hasta que empieza
el otro, también pasada la medianoche) — y lo sigue mientras el programa se ejecuta; si se elige de nuevo, vuelve a pedir el horario.
Los gráficos y los mapas lo siguen con colores propios — oscuros con el tema oscuro, claros en sus copias
(<m>Ver ▸ Tema ▸ Colores de los gráficos</m>) —, y el manual conserva su página blanca; las indicaciones grises y las notas de colores se aclaran sobre un fondo
oscuro.</li>
<li><m>Ver ▸ Tema ▸ Diseño personalizado</m>: el color de cada parte del programa, elegido una por una — el programa conserva su aspecto
y su disposición (su estilo, espaciado, tamaños y fuentes, como con Claro y Oscuro): solo cambian sus colores.  Parta de un diseño —
los clásicos (Light, Dark, Midnight, Graphite, Ocean, Forest, Sand, Rose, Lavender, High contrast), los suaves y pastel (Blossom, Candy,
Peach, Mint, Baby blue), los atrevidos y oscuros (Steel, Carbon, Navy, Olive, Leather) o uno con los colores de la bandera de un país
(China, India, Spain, Japan, France, USA, United Kingdom, Germany, Italy, Finland, Brazil, South Korea) — y haga clic en cualquier color
para cambiarlo:
<ul>
<li><i>Windows and controls</i>: el fondo y el texto de las ventanas y los cuadros de diálogo, los campos, las listas y las tablas (y
su texto, sus filas alternas, las sugerencias de los campos vacíos), los botones y su texto, el texto no disponible; la selección y el
texto seleccionado, el color de énfasis (casillas marcadas, controles deslizantes, barras de progreso), los vínculos; los bordes
claros y oscuros, los marcos y las sombras.</li>
<li><i>Menus and bars</i>: la barra de menús (fondo, texto), los menús (fondo, texto, elementos no disponibles), las barras de
herramientas (fondo, texto, el botón señalado y el elegido), la barra de estado (fondo, texto).</li>
<li><i>Headers and tips</i>: los encabezados de las tablas y las descripciones emergentes (fondo, texto).</li>
<li><i>Área de trabajo</i>: el color del área de trabajo detrás de las ventanas de datos, o una <b>imagen</b> propia (PNG, JPEG, BMP,
GIF, TIFF, WebP) — que llene el área de trabajo, que quepa en ella, estirada, centrada o en mosaico, tan tenue como se desee (su
opacidad sobre el color), con una pequeña vista previa.  Si está marcada, <i>Conservar este fondo del área de trabajo también con los
otros temas</i> mantiene el color y la imagen con Auto, Claro, Oscuro y el horario.</li>
</ul>
<b>Aplicar</b> muestra el diseño en todo el programa de una vez; <b>Aceptar</b> lo conserva y <b>Cancelar</b> vuelve al tema tal como
estaba.  <b>Guardar diseño...</b> y <b>Cargar diseño...</b> llevan un diseño a otro equipo (un archivo .json).  Las partes que el
sistema dibuja con tonos propios — las pestañas, las barras de desplazamiento, el elemento señalado en un menú, las barras de título
de las ventanas — conservan esos tonos, sobre los colores de las ventanas.  Si se elige de nuevo, abre el diseño para modificarlo.</li>
<li><m>Ver ▸ Tema ▸ Colores de los gráficos</m>: los colores del programa para gráficos y mapas — fondo, líneas del eje y marcas,
números, títulos, líneas de cuadrícula — para el tema claro y para el oscuro, cada uno elegido con un clic (<i>Colores
predeterminados</i>: blanco y negro, gris oscuro y gris claro).  <i>Gráficos y mapas oscuros con el tema oscuro</i> (activado al
principio; desactivado: los colores claros con cualquier tema); <i>Copias e imágenes guardadas con los colores claros</i> (activado al
principio: Edición ▸ Copiar, Guardar como y la exportación por lotes dan figuras blancas para artículos sea cual sea el tema;
desactivado: tal como se muestran).  Solo siguen los colores que nadie ha elegido: los fijados en la configuración de dibujo de curvas o
de imagen se quedan como se fijaron.  Los gráficos y mapas abiertos siguen cada cambio.</li>
<li><m>Ver ▸ Principal</m>: mostrar u ocultar la barra de herramientas principal; <m>Ver ▸ Barra de estado</m>: mostrar u ocultar la
barra de estado.</li>
<li><m>Ver ▸ Posición de la barra de herramientas</m>: todas las barras de herramientas <i>Arriba</i> (al principio) o <i>Abajo</i> del
área de trabajo, en horizontal, o a la <i>Izquierda</i> o a la <i>Derecha</i>, en vertical (véase [[windows.toolbars]]).</li>
<li><m>Ver ▸ Barra de herramientas de imagen completa</m>: cuando la barra de herramientas de imagen es más ancha que la ventana, sus
últimas herramientas pasan a las filas inferiores — tantas como hagan falta — en lugar de ocultarse tras el botón » (marcada al
principio; véase [[windows.toolbars]]).</li>
</ul>
"""),
    'start.first-image': (
        '72f6b8f4ca',
        'Ejemplo 1: de una imagen en bruto a una figura',
        'Abra una topografía, nivélela, mida un escalón con un perfil y cópiela en una presentación.',
        """
<p>Un primer uso típico: una imagen de topografía de una superficie con escalones, inclinada tal como se midió.</p>
<example title="La altura de un escalón, paso a paso">
<ol>
<li><b>Encuentre el archivo.</b>  El [[files.browser]] se abre al iniciar el programa (o con <m>Archivo ▸ Explorador de datos</m>,
<k>Ctrl+B</k>).  Elija la carpeta en el árbol de su izquierda: los archivos aparecen en la lista y sus vistas previas a la derecha.
Marque <i>Plano</i> bajo las vistas previas para verlas niveladas.</li>
<li><b>Ábralo.</b>  Haga doble clic en el archivo (o selecciónelo y pulse <k>Enter</k> / <i>Cargar</i>).  Se abre una ventana de imagen,
en el primer canal (normalmente Z, la topografía): el cuadro de canal de la parte superior lo cambia.</li>
<li><b>Nívelo.</b>  <m>Procesar ▸ Plano ▸ Plano global</m> (barra de herramientas de imagen: el primer botón): se resta el mejor plano
que pasa por la imagen y el resultado se abre en una <b>ventana nueva</b> «… (global plane)».  La barra de procesamiento de la parte
superior de la ventana dice ahora <i>global plane subtracted</i>.  Si las terrazas siguen sin ser planas a causa de los escalones,
utilice en su lugar <i>Plano local</i> sobre una terraza, véase [[process.plane]].</li>
<li><b>Elimine los saltos entre líneas</b> (si las líneas de escaneo están desplazadas unas respecto a otras): <m>Procesar ▸ Aplanar</m>
— elija <i>Median</i>, mire la vista previa y pulse <i>Aceptar</i> ([[process.flatten]]).</li>
<li><b>Trace un perfil a través del escalón.</b>  <m>Procesar ▸ Perfil</m> (barra de herramientas de imagen ▸ Perfil), haga clic en el
inicio de una línea sobre la imagen y luego en su final (mantenga pulsada <k>Shift</k> para una línea horizontal o vertical).  El
perfil se abre en una ventana de curvas junto a la imagen ([[process.profile]]).</li>
<li><b>Mida el escalón.</b>  En la ventana del perfil, barra de herramientas de curvas ▸ <i>Medir dos puntos</i>: arrastre la línea 1 a
la terraza inferior y la línea 2 a la superior; la línea inferior de la ventana da ΔY, la altura del escalón
([[curves.measure]]).</li>
<li><b>Dé a la imagen el aspecto adecuado.</b>  <m>Procesar ▸ Configuración de la paleta</m> elige los colores ([[display.palette]]);
haga doble clic en la barra de color para el rango de color ([[display.zscale]]); la barra de escala ya está ahí
([[display.scale-bar]]).</li>
<li><b>Cópiela.</b>  Haga clic en la imagen, luego en <m>Edición ▸ Copiar metarchivo mejorado con escala</m> y pegue en una
presentación: los ejes, los números y la barra de escala siguen siendo gráficos vectoriales nítidos ([[files.clipboard]]).  O bien
<m>Archivo ▸ Guardar como</m> ▸ PNG a 300 dpi ([[files.save-as]]).</li>
<li><b>Conserve el trabajo.</b>  <m>Archivo ▸ Sesión ▸ Guardar</m> guarda todas las ventanas con su procesamiento; <i>Cargar</i> lo
recupera exactamente igual ([[files.sessions]]).</li>
</ol>
</example>
<tip>Nada de lo que haga cambia el archivo del disco.  Cada paso de procesamiento se puede deshacer (<k>Ctrl+Z</k>), y
<m>Procesar ▸ Restaurar datos originales</m> los elimina todos.</tip>
"""),
    'start.first-spectrum': (
        '8cf458d65e',
        'Ejemplo 2: análisis de un espectro',
        'Abra un espectro dI/dV, corrija el desplazamiento del voltaje bias, calíbrelo en siemens, normalícelo y ajuste un gap superconductor.',
        """
<example title="Un gap superconductor a partir de un espectro dI/dV">
<ol>
<li><b>Abra el espectro</b> desde el explorador (doble clic).  Se abre una <b>ventana de curvas</b> con la señal dI/dV cuando el archivo
la tiene (una salida lock-in como «Lock-in X» o «LI Demod 1 X»), con los barridos de ida y de vuelta (el de vuelta, discontinuo); en
caso contrario, con su primer canal.  Marque otros canales a la izquierda para añadirlos ([[windows.curves]]).</li>
<li><b>Corrija el desplazamiento del voltaje bias</b>: marque <i>Bias auto offset</i>.  El voltaje bias en el que la corriente registrada
cruza el cero se resta del eje del voltaje bias, de modo que el gap quede centrado en 0 V ([[curves.offset]]).</li>
<li><b>Calibre dI/dV en siemens</b>: marque <i>Calibración del lock-in (S)</i>; en la ventana que se abre elija
<i>Integral fitted to the current</i> y <i>Aceptar</i> ([[curves.lockin]]).</li>
<li><b>Normalice</b> (opcional): en el cuadro <i>Normalizar</i> elija «÷ its value at the sweep ends» — la conductancia lejos del gap
pasa a ser 1 ([[curves.normalise]]).</li>
<li><b>Ajuste el gap</b>: <m>Procesamiento avanzado ▸ Gap superconductor ▸ Ajuste del gap SC</m>.  Elija el modelo (p. ej.
<i>Dynes</i>), escriba la temperatura de la medida y luego <i>Mejor ajuste</i>.  Lea Δ, Γ y sus errores en los resultados;
<i>Crear ventana</i> abre los datos con el ajuste ([[advanced.gap]]).</li>
<li><b>Comparta los números</b>: haga clic en el gráfico, elija <m>Edición ▸ Copiar</m> y pegue en una hoja de cálculo — se pegan las
columnas X-Y; en una presentación, la imagen ([[files.clipboard]]).</li>
</ol>
</example>
<note>El orden en que marque las opciones no importa: se aplican cada vez que se dibuja la curva, siempre en el mismo orden — primero el
desplazamiento del voltaje bias (un desplazamiento del eje del voltaje bias), después la calibración del lock-in, luego el procesamiento
de la curva (derivada, suavizado…) y por último la normalización.  La barra de procesamiento enumera lo que se ha aplicado.</note>
"""),
    'start.first-grid': (
        '8e3e8de9cd',
        'Ejemplo 3: explorar una espectroscopía en rejilla',
        'Mapas a cada voltaje bias, el espectro de cualquier punto, curvas de puntos elegidos y una pila QPI.',
        """
<example title="Una espectroscopía en rejilla (CITS)">
<ol>
<li><b>Abra el archivo</b> de la rejilla.  La ventana de rejilla muestra el <b>mapa</b> de la señal a un voltaje bias y, a su lado, el
<b>espectro</b> del punto en el que se hizo clic ([[windows.grid]]).</li>
<li><b>Cambie el voltaje bias</b> con el control deslizante, o arrastre la línea roja sobre el espectro: el mapa lo sigue.</li>
<li><b>Observe un punto</b>: haga clic en el mapa — se dibuja su espectro.  <i>Crear ventana</i> (abajo a la izquierda del gráfico,
cuando el ratón está sobre él) abre ese espectro en una ventana de curvas.</li>
<li><b>Curvas de varios puntos</b>: <m>Procesar ▸ Espectroscopía en rejilla ▸ Seleccionar puntos</m>, haga clic en puntos del mapa
y después clic derecho: sus espectros se abren juntos; <i>Mostrar promedio</i> añade su media.  <i>Seleccionar áreas</i> toma todos los
espectros dentro de rectángulos.</li>
<li><b>Muchos mapas a la vez</b>: <m>Procesar ▸ Espectroscopía en rejilla ▸ Modo expandido</m> muestra 9 mapas (hasta 64) a
distintos voltajes bias uno junto a otro, la topografía en el centro y el espectro del punto en el que se hizo clic a la derecha;
<i>Crear ventana</i> bajo un mapa (con el ratón sobre él) abre ese mapa como ventana de imagen.</li>
<li><b>Procese los mapas</b>: <m>Procesar ▸ Plano ▸ Plano global</m>, Suavizar, Aplanar, Ecualizar, Derivada y los
Filtros no lineales actúan sobre todos los mapas (los espectros no cambian).  <i>Crear ventana</i> abajo a la izquierda del mapa
abre el mapa mostrado como una ventana de imagen normal.</li>
<li><b>Vaya más allá</b>: el espectro promedio total (<m>Procesar ▸ Curvas ▸ Espectro promedio</m>), mapas de gap y ajustes de
todos los espectros ([[advanced.maps]]), o un análisis QPI — <m>Procesamiento avanzado ▸ Análisis de datos QPI</m>, <i>Make
stack</i> y luego <i>Fourier transform (QPI)</i> ([[advanced.qpi]]).</li>
</ol>
</example>
<tip>En las ventanas de rejilla, la escala de color deja fuera el 0.5 % de los valores más extremos, para que un solo pico no convierta el
mapa en un único color.  Haga doble clic en la barra de color para fijar usted mismo el rango.</tip>
"""),
    'start.concepts': (
        '86349ad0d9',
        'Ideas clave: procesamiento, «tal como se muestra», unidades',
        'Las reglas que siguen todas las herramientas: los archivos nunca cambian, los pasos forman un historial, las herramientas toman los datos tal como se muestran, los valores se guardan en unidades SI.',
        """
<h3>1. Los archivos nunca se modifican</h3>
<p>El programa lee un archivo una sola vez en un <b>conjunto de datos</b> (sus canales, ejes y la cabecera completa).  Todo
lo que usted hace trabaja sobre copias; el archivo del disco queda tal como se midió.  Para conservar los datos procesados, guárdelos
([[files.save-as]] ▸ Datos SPM procesados, o [[files.sessions]]).</p>
<h3>2. El procesamiento es un historial de pasos</h3>
<p>Cada ventana de datos guarda la lista de los pasos que se le han aplicado — p. ej. <i>plano global restado → líneas aplanadas →
suavizado (3 × 3)</i> — y calcula lo que muestra a partir de los datos originales y de esa lista.  Por tanto:</p>
<ul>
<li>la <b>barra de procesamiento</b> en la parte superior de la ventana siempre indica lo que se hizo, en orden (repeticiones incluidas);</li>
<li><m>Procesar ▸ Deshacer último proceso</m> (<k>Ctrl+Z</k>) elimina el último paso, <m>Procesar ▸ Restaurar datos originales</m>
todos ellos;</li>
<li>las copias, los duplicados, las sesiones y los archivos guardados llevan consigo el historial.</li>
</ul>
<h3>3. Ventana nueva o en el sitio</h3>
<p>Las herramientas que hacen una imagen distinta de los datos abren su resultado en una <b>ventana nueva</b> y dejan la primera
como estaba: Plano global / local, Ajustar 2.º orden, Suavizar, Zoom, Redimensionar, Espejo, Rotar, Recalibrar, Fusionar,
Correlación, Imagen a curva, los perfiles, Duplicar, y las herramientas de curvas Zoom, Recalibrar, Fusionar curvas, Línea /
espectro promedio, Extraer línea, Curva a imagen.  Las herramientas con una ventana de configuración suelen ofrecer ambas cosas: <i>Aceptar</i> (o
<i>Aplicar</i>) modifica la propia ventana, <i>Crear ventana</i> abre el resultado en una nueva (Aplanar, Ecualizar,
Suavizado gaussiano, Filtros no lineales, Eliminar líneas, Eliminar cicatrices, Terrazas…).  Derivada, Derivada avanzada y
el procesamiento de curvas (Derivada, Suavizar, Invertir, Redimensionar) actúan en el sitio.</p>
<h3>4. «Tal como se muestra»</h3>
<p>Las herramientas toman los datos <b>tal como la ventana los muestra</b>: el canal y la dirección de escaneo elegidos, con el procesamiento
aplicado (y, para los espectros, el desplazamiento del voltaje bias, la calibración del lock-in, el procesamiento de curvas y la normalización).  Un perfil
dibujado después de un plano es un perfil de la imagen nivelada; un zoom de una imagen suavizada está suavizado.</p>
<h3>5. Unidades</h3>
<p>Los valores se guardan en <b>unidades SI</b> (m, V, A, S, Hz, N…) y se escriben con el prefijo que les corresponde (pm, nm, mV,
pA, nS…).  Las longitudes por debajo de 1 nm se escriben en ångström (2.125 Å), como es habitual para las distancias atómicas.  Donde usted escribe un
valor, puede escribir también su unidad: <i>500 pS</i>, <i>0.7 mV</i>, <i>2 nm</i> (u por µ) — vea
[[reference.units]].</p>
<h3>6. Z relativo</h3>
<p>La topografía se muestra <b>relativa a su punto más bajo</b> por defecto (el mínimo es 0): la altura absoluta de un
piezo rara vez tiene sentido.  <m>Archivo ▸ Configuración</m> ▸ <i>Valor Z relativo</i> la fija en el mínimo, el centro,
el máximo o ninguno, y para qué canales ([[files.representation]]).</p>
<h3>7. Direcciones y barridos</h3>
<p>Los escaneos suelen contener una imagen de ida y otra de vuelta de cada canal (la de vuelta ya reflejada para que coincida).
Los espectros barridos en ambos sentidos se dividen en un canal de ida y otro de vuelta sobre un mismo eje de barrido creciente
([[curves.sweeps]]).</p>
<h3>8. La ventana activa y el gráfico en el que se hizo clic por último</h3>
<p>Los menús y las barras de herramientas actúan sobre la <b>ventana activa</b>; dentro de ella, sobre el <b>gráfico en el que se hizo clic por último</b> (el mapa o el
espectro de una rejilla, uno de los cortes de una espectroscopía en línea…).  La barra de herramientas mostrada (Imagen o Curva) le indica qué
tipo de gráfico es.</p>
<h3>9. La configuración se recuerda</h3>
<p>La mayoría de las ventanas recuerdan su última configuración (filtros, ajustes, opciones de exportación) para la próxima vez, también después de
cerrar el programa.  El aspecto predeterminado de los mapas y gráficos nuevos se puede fijar en [[display.image-style]] y
[[display.curve-style]].</p>
"""),
    'start.mouse-keys': (
        'bea5cf1e98',
        'Ratón y teclado',
        'Lo que hace el ratón sobre mapas y gráficos, y las teclas que conviene conocer.',
        """
<h3>Sobre mapas y gráficos</h3>
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><b>Rueda del ratón</b></td><td>acercar y alejar (imágenes, mapas, gráficos).</td></tr>
<tr><td valign="top"><b>Arrastrar</b></td><td>mover la vista (cuando no hay ninguna herramienta de ratón activa).</td></tr>
<tr><td valign="top"><b>Botón «A»</b></td><td>(abajo a la izquierda, visible mientras el ratón está sobre el gráfico) — de nuevo toda la imagen
o todas las curvas después de hacer zoom.</td></tr>
<tr><td valign="top"><b>Botón de cuadrícula</b></td><td>(junto a «A» en los gráficos) — activa y desactiva las líneas de cuadrícula.</td></tr>
<tr><td valign="top"><b>Crear ventana</b></td><td>(junto a ellos en los gráficos de rejillas, líneas y mapas de puerta) — la(s) curva(s)
de ese gráfico en una ventana de curvas.</td></tr>
<tr><td valign="top"><b>Doble clic en la barra de color</b></td><td>el control de la escala Z: el rango de colores, el aspecto de la
barra ([[display.zscale]]).</td></tr>
<tr><td valign="top"><b>Doble clic en un eje</b></td><td>Configuración de dibujo de imagen (mapas) o Configuración de dibujo de curvas (gráficos) en
ese eje ([[display.image-style]], [[display.curve-style]]).</td></tr>
<tr><td valign="top"><b>Doble clic en la leyenda</b></td><td>editar el nombre de una curva.</td></tr>
<tr><td valign="top"><b>Clic en una entrada de la leyenda</b></td><td>ocultar o mostrar esa curva.</td></tr>
<tr><td valign="top"><b>Clic en la leyenda y luego Supr</b></td><td>quitar la leyenda del gráfico (oculta, no eliminada);
<b>Mostrar leyenda</b> (junto al botón de cuadrícula) la recupera, con las curvas dibujadas hasta entonces.</td></tr>
<tr><td valign="top"><b>Clic en la leyenda y luego las teclas de flecha</b></td><td>mover la leyenda píxel a píxel (diez con
<k>Shift</k>); también se mueve arrastrándola.  Las sesiones la conservan donde se colocó.</td></tr>
<tr><td valign="top"><b>Clic derecho</b></td><td>sobre una línea de perfil: su menú ([[process.profile]]); sobre un mapa de línea o de puerta:
añadir un corte (cortes múltiples); mientras se dibujan áreas o puntos: terminar.</td></tr>
<tr><td valign="top"><b>Shift</b> mientras se dibuja</td><td>un cuadrado (áreas de zoom) o una línea horizontal / vertical
(perfiles).</td></tr>
</table>
<h3>Teclas</h3>
<table cellspacing="0" cellpadding="4">
<tr><td><k>Ctrl+O</k></td><td>abrir archivos</td><td><k>Ctrl+B</k></td><td>un explorador de datos más</td></tr>
<tr><td><k>Ctrl+Shift+O</k></td><td>Apertura heurística</td><td><k>Ctrl+Shift+S</k></td><td>Guardar como</td></tr>
<tr><td><k>Ctrl+C</k></td><td>copiar el gráfico en el que se hizo clic por último</td><td><k>Ctrl+V</k></td><td>pegar una ventana copiada</td></tr>
<tr><td><k>Ctrl+Shift+V</k></td><td>pegar un perfil copiado</td><td><k>Ctrl+D</k></td><td>duplicar la ventana</td></tr>
<tr><td><k>Ctrl+Z</k></td><td>deshacer el último paso de procesamiento</td><td><k>F1</k></td><td>este manual</td></tr>
<tr><td><k>F5</k></td><td>actualizar las carpetas y archivos del explorador</td><td><k>Delete</k></td><td>eliminar el texto, el perfil
o la marca elegidos en un mapa</td></tr>
<tr><td><k>Esc</k></td><td>cancelar la herramienta de ratón en curso</td><td><k>Backspace</k></td><td>eliminar la última área o el último punto
dibujados</td></tr>
<tr><td><k>Arrow keys</k></td><td colspan="3">mover la línea de perfil dibujada o pulsada en último lugar (o su punto pulsado) un
píxel de la imagen; mover el cursor o el corte elegido de un mapa de línea o de puerta; recorrer las paletas en
Configuración de la paleta</td></tr>
</table>
<p>La lista completa está en [[reference.shortcuts]].</p>
"""),
}
