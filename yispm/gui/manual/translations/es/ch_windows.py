# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Spanish (Español): the pages of :mod:`yispm.gui.manual.ch_windows`.
Each page: (the fingerprint of the English page, title, summary, body) — see
:mod:`yispm.gui.manual.translation`."""

PAGES = {
    'windows': (
        'a714ac9566',
        'Ventanas de datos',
        'Los tipos de ventanas en que se abren los datos, sus controles, las barras de herramientas que las acompañan y cómo organizarlas.',
        """
<p>Cada conjunto de datos se abre en una ventana de su tipo: una <b>ventana de imagen</b> (un mapa), una <b>ventana de curvas</b> (espectros,
perfiles), una <b>ventana de espectroscopía en rejilla</b> (un mapa a cada valor del barrido y el espectro de cada punto), una <b>ventana de
espectroscopía en línea</b> (un mapa de espectros a lo largo de una línea, con cortes) — y, creadas por el programa, ventanas de puerta
([[advanced.gate]]), ventanas QPI ([[advanced.qpi]]) y ventanas de película ([[movies.window]]).</p>
"""),
    'windows.common': (
        '17cc56d51a',
        'Lo que tiene toda ventana de datos',
        'La barra de procesamiento, la pestaña Info, cerrar y duplicar ventanas.',
        """
<h3>La barra de procesamiento</h3>
<p>Una línea en la parte superior de cada ventana de datos enumera el <b>procesamiento aplicado</b> a los datos mostrados, en orden y con
repeticiones — p. ej. <i>plano global restado → plano global restado → líneas aplanadas · Visualización: colores
invertidos</i> — o indica que los datos se muestran tal como se leyeron del archivo.  Las ventanas creadas a partir de otra indican lo que se hizo
antes: <i>Procesado antes: plano global restado → zoom 133×126 px en la columna 119, fila 124</i>.  Cuando la lista
ocupa más líneas (muchos pasos), la <b>ventana crece</b> otro tanto — y vuelve a encogerse al deshacer — para que sus gráficos y
mapas conserven su tamaño y sus proporciones en lugar de quedar comprimidos (no mientras la ventana está maximizada; una ventana que llega
al borde inferior del área de trabajo se desplaza hacia arriba).</p>
<h3>Las pestañas Data e Info</h3>
<p>La pestaña <b>Info</b> muestra los parámetros principales de la medida (tamaño, voltaje bias, punto de consigna, fecha, configuración del lock-in…),
la lista de canales con sus unidades y la <b>cabecera completa del archivo</b>, cada entrada tal como está escrita allí.
Las ventanas creadas por una herramienta añaden lo que se hizo (p. ej. la configuración de un ajuste, el número de espectros promediados).</p>
<h3>Título y tamaño</h3>
<p>La barra de título de las ventanas de imagen y de rejilla da el nombre del archivo y el tamaño del escaneo (p. ej. <i>scan.dat — 9.87 nm × 9.87
nm</i>); las ventanas del área de trabajo no tienen icono en ella, ni los cuadros de diálogo en las suyas (el logotipo del programa solo está en la ventana principal).  Una ventana de imagen se abre con 605 × 632 píxeles, una ventana de curvas con 850 × 540, las ventanas de rejilla y de línea con el tamaño suficiente
para mostrar todos sus controles (todas más pequeñas si el área de trabajo lo es).</p>
<h3>Tabla de datos</h3>
<p><m>Edición ▸ Tabla de datos</m> muestra los <b>números</b> de la ventana activa en una tabla, en una unidad legible (nm, pA… —
escrita encima), para leerlos, copiarlos (<i>Copiar</i>: las celdas seleccionadas, o todas, como texto separado por tabulaciones para una hoja de cálculo) o
cambiarlos a mano:</p>
<ul>
<li>una <b>imagen</b> (el canal mostrado, con su procesamiento aplicado): una celda por píxel, la fila 0 arriba, la X y la Y de
cada columna y fila en los encabezados.  Escriba valores nuevos (una celda vacía: sin datos) y luego <i>Aplicar a la ventana</i>: se
convierten en un <b>paso de procesamiento</b> — <i>valores editados a mano (3 puntos)</i> en la barra de procesamiento — que se deshace con
<k>Ctrl+Z</k> y se conserva en las sesiones;</li>
<li>un <b>gráfico de curvas</b>: X y cada curva dibujada, una columna cada una; <i>Crear ventana</i> abre las curvas con los
valores escritos en una ventana nueva «… (edited)» (las medidas se conservan);</li>
<li>el mapa de una <b>rejilla, línea o película</b>: solo para leer y copiar (un valor escrito no significaría lo mismo para cada mapa
o fotograma).</li>
</ul>
<h3>Cerrar</h3>
<p>Al cerrar una ventana vuelve la ventana usada antes que ella (al cerrar un zoom o una ventana de ajuste se muestra de nuevo la ventana de la que
procedía).  Con <i>Ask before discarding modified files</i> ([[files.representation]]), cerrar una ventana cuyos
datos se procesaron pide confirmación antes.</p>
<h3>Duplicar</h3>
<p><m>Procesar ▸ Duplicar</m> (<k>Ctrl+D</k>, en ambas barras de herramientas) vuelve a abrir la ventana activa, <b>tal como está ahora</b> —
procesamiento, colores, zoom, canal — en una ventana nueva «… (duplicate)», un poco más abajo y a la derecha.  Las dos
ventanas son independientes: cambiar o cerrar una no afecta a la otra.  Útil para probar un procesamiento sin dejar
de ver el original.</p>
"""),
    'windows.toolbars': (
        '5dc1b02fe0',
        'Las barras de herramientas',
        'Las barras de herramientas de imagen y de curvas acompañan a la ventana activa; sus botones están agrupados por finalidad.',
        """
<p>Dos barras de herramientas aparecen y desaparecen con la ventana activa: <b>Image:</b> cuando el gráfico en el que se hizo clic por último es una imagen o
un mapa, <b>Curve:</b> cuando es un gráfico de curvas (en una ventana de rejilla o de línea, el de la parte en la que hizo clic).  Contienen
las herramientas del menú Procesar como botones con icono; señale un botón para ver su nombre y su descripción.</p>
<ul>
<li>Los botones están <b>agrupados por finalidad</b>, separados por líneas.  Barra de herramientas de imagen: visualización (paleta, barra de color, configuración de
dibujo, textos | barra de escala | 2D / 3D) · nivelado (plano, aplanar, ecualizar) · filtros (suavizar, gaussiano, derivada,
convolución, no lineales) · geometría (zoom, perfil, redimensionar, espejo, rotar, invertir, recalibrar, desplazamiento del voltaje bias,
lock-in) · medidas y análisis (lectura de datos, medir datos, red, extremos, rugosidad, inundación, granos,
terrazas, correlación, máscara, eliminar
líneas, FFT 2D) · ventanas nuevas (fusionar, imagen a curva, espectro promedio, duplicar) · espectroscopía en rejilla (seleccionar puntos,
seleccionar áreas, modo expandido, localizar) · películas.  Barra de herramientas de curvas, en el mismo orden: visualización ·
procesamiento · ejes · medidas · ventanas nuevas.</li>
<li>Un botón con una pequeña flecha tiene una <b>lista desplegable</b> de herramientas relacionadas (p. ej. Plano: Plano global, Plano local,
Ajustar 2.º orden (global), Ajustar 2.º orden (local), Ajuste polinómico (global), Ajuste polinómico (local)).  El botón siempre muestra la primera herramienta de su lista — el orden nunca
cambia.</li>
<li>Las herramientas que hacen con las curvas lo que una herramienta de imagen hace con las imágenes tienen el mismo icono en ambas barras de herramientas (Suavizar,
Derivada, Zoom, Redimensionar, Recalibrar).</li>
<li>Las herramientas que no caben en el ancho de la ventana pasan a las <b>filas de debajo</b> — cada fila llena hasta su final (un grupo
que llega al final de una fila continúa al principio de la siguiente; los separadores siguen marcando los grupos), tantas
filas como haga falta, y vuelven a ser menos filas cuando se ensancha la ventana: una herramienta añadida en una versión posterior empuja a las demás
hacia abajo en lugar de ocultarlas.  La barra de herramientas de curvas siempre
lo hace; la barra de herramientas de imagen, con <m>Ver ▸ Barra de herramientas de imagen completa</m> (marcada al principio, se conserva para el próximo inicio) — sin ella, las herramientas de imagen
que no caben se ocultan tras un botón <b>»</b> al final de la única fila.</li>
<li><m>Ver ▸ Tamaño de los iconos</m> (de Extrapequeño a Extragrande; Mediano al principio) fija el tamaño de los iconos de ambas barras de herramientas;
las filas se reorganizan al instante — menos filas con iconos pequeños, más con iconos grandes.</li>
<li><m>Ver ▸ Posición de la barra de herramientas</m> coloca <b>todas las barras de herramientas</b> (la principal, la de imagen y la de curvas): <i>Arriba</i> (al principio)
o <i>Abajo</i> del área de trabajo, en horizontal, o a la <i>Izquierda</i> o a la <i>Derecha</i> de ella, en vertical.  A
la izquierda o a la derecha las herramientas van en <b>columnas</b> en lugar de filas — tantas como requiera la altura del área de trabajo — y
se omiten los títulos «Image:» y «Curve:», para que las columnas sean tan estrechas como los botones.  Las filas (o
columnas) posteriores a la primera crecen hacia el área de trabajo.  Se conserva para el próximo inicio.</li>
<li><m>Ver ▸ Personalizar barras de herramientas</m>: organice la barra de herramientas principal (Abrir, Guardar como, sesiones, Explorador de datos, tamaños de
vista previa…) y las barras de herramientas de imagen y de curvas <b>como desee</b> (una pestaña cada una).  Las herramientas
se enumeran en sus grupos — un separador se sitúa entre dos grupos en la barra de herramientas.  Elija una herramienta y <i>Subir</i> /
<i>Bajar</i> (al pasar el final de su grupo entra en el siguiente), o elija un grupo para moverlo entero; <i>Nuevo
grupo</i> empieza un grupo en la herramienta elegida; desmarque una herramienta para <b>ocultarla</b> de la barra de herramientas (sigue en los menús);
<i>Predeterminado</i> recupera el orden del programa.  Se conserva para el próximo inicio.</li>
</ul>
<p>La lista completa de los botones, con sus iconos tal como aparecen en su programa, está en [[reference.toolbars]].</p>
"""),
    'windows.image': (
        '8c2c222f0e',
        'Ventanas de imagen',
        'Un mapa con su canal, su barra de color y su barra de escala; zoom, lectura de valores, vista superior y 3D.',
        """
<ul>
<li><b>Canal y dirección</b>: las casillas de arriba eligen el canal (Z, corriente, dI/dV…) y la dirección de escaneo
(ida / vuelta) mostrados.</li>
<li><b>El mapa</b> conserva las proporciones reales de la imagen (los píxeles no cuadrados se dibujan como tales).  La <b>rueda del ratón</b>
hace zoom, arrastrar mueve la vista, el <b>botón «A»</b> (abajo a la izquierda, mientras el ratón está sobre el mapa) vuelve a mostrar toda la
imagen.  Los ejes enmarcan la imagen exactamente y numeran sus dos extremos.</li>
<li><b>Lectura de valores</b>: la línea inferior da la posición y el valor bajo el ratón.</li>
<li><b>La barra de color</b> va del valor más bajo al más alto de la imagen tal como se muestra (después de cualquier procesamiento).
Arrastre hacia dentro una de sus dos asas para repartir los colores sobre parte del rango; haga <b>doble clic</b> en ella para el
control de la escala Z ([[display.zscale]]).</li>
<li><b>La barra de escala</b> (abajo a la izquierda; [[display.scale-bar]]) y la vista <b>2D / 3D</b> ([[display.3d]]).</li>
<li>Las máscaras se dibujan en rojo sobre el mapa ([[process.mask]]); los perfiles, las marcas de localización y los textos dibujados sobre él siguen siendo
editables.</li>
</ul>
<p>Las herramientas de imágenes están en la barra de herramientas de imagen y en el menú Procesar: [[process]], [[analysis]], [[display]].</p>
<note>La interpolación (píxeles suaves o nítidos en pantalla) se fija en [[files.representation]].  Un mapa mostrado más pequeño que
sus datos se promedia hasta los píxeles de la pantalla, para que una red fina no muestre bandas falsas.</note>
"""),
    'windows.curves': (
        'c85f59a86b',
        'Ventanas de curvas (espectros)',
        'Canales que representar, normalización, desplazamiento del voltaje bias, calibración del lock-in, resistencia de túnel y el gráfico.',
        """
<p>Los espectros, los perfiles y toda curva creada por una herramienta se abren en una ventana de curvas: un panel a la izquierda y el gráfico.</p>
<h3>El panel</h3>
<ul>
<li><b>Canales</b>: marque los canales que representar (los barridos de vuelta, discontinuos).  La ventana se abre con la señal <b>dI/dV</b>
cuando el archivo tiene una con datos (una salida de lock-in, o un canal llamado dI/dV), de ida y de vuelta; si no,
con su primer canal.  Cada canal marcado se señala con el color de su curva.</li>
<li><b>Normalizar</b>: cada espectro dividido por su media, su máximo, sus valores extremos, un punto elegido, I/V… —
[[curves.normalise]].</li>
<li><b>Bias auto offset</b>: el eje del voltaje bias desplazado para que la corriente cruce el cero en 0 V —
[[curves.offset]].</li>
<li><b>Calibración del lock-in (S)</b>: dI/dV recalibrada como conductancia en siemens — [[curves.lockin]].</li>
<li><b>Resistencia de túnel</b>: la resistencia y la conductancia de la unión en el punto de consigna — [[curves.resistance]].
</li>
</ul>
<p>Las opciones solo se muestran cuando son aplicables (p. ej. Bias auto offset necesita curvas frente a un voltaje con su
corriente).  La ventana de un perfil se abre con el panel plegado en su borde izquierdo: arrástrelo hacia fuera.</p>
<h3>El gráfico</h3>
<ul>
<li>La rueda hace zoom, «A» vuelve a mostrar todas las curvas, el botón de cuadrícula activa y desactiva las líneas de cuadrícula.  Los gráficos se abren
sin cuadrícula y con una línea discontinua en x = 0 (no en los perfiles, cuya x es una distancia).</li>
<li>Los ejes siempre terminan en marcas numeradas, con sus números extremos dibujados enteros, haya o no líneas de cuadrícula.
<b>Haga doble clic en un eje</b> o en la leyenda para cambiar el aspecto
([[display.curve-style]]); <b>haga clic en una entrada de la leyenda</b> para ocultar o mostrar su curva.</li>
<li><b>Haga clic en la leyenda</b> (un marco discontinuo indica que está elegida) y pulse <k>Delete</k> para quitarla del gráfico — p. ej. para
una copia sin ella.  Solo queda oculta: <b>Mostrar leyenda</b>, junto al botón de cuadrícula mientras el ratón está sobre el gráfico,
la recupera con las curvas representadas hasta entonces.</li>
<li><b>Arrastre la leyenda</b> para moverla, o haga clic en ella y muévala con las <b>teclas de flecha</b> — píxel a píxel,
diez con <k>Shift</k>.  Permanece donde se colocó (también en las sesiones y en las copias de la ventana) hasta que se elija otra
<i>Posición</i> en la Configuración de dibujo de curvas.</li>
<li>La línea inferior da la posición bajo el ratón (y los valores medidos con Medir).</li>
</ul>
<p>Las herramientas de curvas están en la barra de herramientas de curvas y en <m>Procesar ▸ Curvas</m>: [[curves]]; los ajustes y los picos, en
[[advanced]].</p>
"""),
    'windows.grid': (
        '8d918cf1c8',
        'Ventanas de espectroscopía en rejilla',
        'El mapa a cada valor del barrido, el espectro de cada punto, puntos y áreas seleccionados, modo expandido y las herramientas de imagen sobre rejillas.',
        """
<p>Una espectroscopía en rejilla (CITS: un espectro medido en cada punto de una rejilla; también mapas de fuerza) se abre con el
<b>mapa</b> de la señal a un valor del barrido y el <b>espectro</b> del punto en el que se hizo clic.</p>
<h3>Controles</h3>
<ul>
<li><b>Canal</b>, <b>Barrido</b> (ida, vuelta o su promedio) y <b>Normalizar</b>; <b>Bias auto offset</b> y
<b>Calibración del lock-in (S)</b> como en las ventanas de curvas.</li>
<li><b>El valor del barrido</b>: el control deslizante (valor más bajo a la izquierda), o arrastre la línea roja sobre el espectro.</li>
<li><b>Haga clic en el mapa</b>: el espectro de ese punto (lo marca una + cian).  <i>Crear ventana</i> (abajo a la izquierda del
gráfico, mientras el ratón está sobre él) abre el espectro tal como está representado en una ventana de curvas; el propio del mapa (abajo a la izquierda
del mapa) abre el mapa mostrado como ventana de imagen, con el procesamiento de los mapas (que allí se puede deshacer), los colores,
el contraste y el zoom.</li>
<li><b>Topografía</b>: la imagen registrada con la rejilla, con el punto del espectro marcado en ella.  Su ventana tiene
<i>Reemplazar imagen…</i>: otra imagen del área de trabajo pasa a ser allí la topografía de la rejilla (situada según los marcos sobre la
muestra cuando ambas tienen uno).</li>
</ul>
<p>La escala de colores de los mapas de rejilla deja fuera el 0.5 % de los valores más extremos (un solo pico no convierte el mapa en un único
color); <i>Rango de la paleta</i> en [[files.representation]] elige un rango por voltaje bias o para toda la rejilla.</p>
<h3>Herramientas de espectroscopía en rejilla</h3>
<ul>
<li><b>Seleccionar puntos</b>: haga clic en puntos del mapa (cruces verdes; un clic sobre uno ya elegido lo quita,
<k>Backspace</k> el último, <k>Esc</k> cancela) y luego haga clic derecho: sus espectros juntos en una ventana nueva «Curve
from …», una curva por punto llamada [fila, columna], tal como se muestran (canal, barrido, procesamiento, normalización).</li>
<li><b>Seleccionar áreas</b>: arrastre rectángulos sobre el mapa y luego haga clic derecho: todos los espectros de su interior en una ventana nueva «All
curves from …».  Cada selección permanece dibujada mientras su ventana de curvas está abierta — la usada por último en verde, las
demás en azul — sobre el mapa, los mapas expandidos y la topografía.</li>
<li><b>Modo expandido</b>: la ventana crece y muestra los mapas a varios valores del barrido uno junto a otro (<i>Mapas</i>: 9 al
principio, hasta 64), cada uno cambiado con la barra que tiene debajo (arrástrela, ◀ ▶, o la rueda sobre el mapa); <i>Topografía</i>: la
topografía en el centro; <i>dI/dV curve</i> (desmarcada al principio): el espectro (p. ej. dI/dV) del punto marcado como la
última imagen, con sus herramientas (Crear ventana, la barra de herramientas de curvas); <i>Selector de curvas</i> (marcado al principio): la cruz de
ese punto en cada mapa — haga clic en cualquier mapa para moverla allí, y luego las teclas de flecha; desmarcado, no hay cruz y un clic no elige
nada.  La topografía y la curva cuentan entre las imágenes de <i>Mapas</i>.  Con el ratón sobre un mapa, <i>Crear
ventana</i> bajo él abre ese mapa como ventana de imagen, tal como está dibujado allí (su voltaje bias, procesamiento, colores y rango de colores).
De nuevo: vuelta al mapa y a su espectro.  Las ventanas QPI y de imágenes de puerta también tienen el modo expandido, solo con sus mapas
([[advanced.qpi]]).</li>
</ul>
<h3>Herramientas de imagen sobre los mapas de rejilla</h3>
<ul>
<li><b>Plano global, Suavizar, Suavizado gaussiano, Convolución matricial, Aplanar, Ecualizar, Derivada, Derivada avanzada,
Filtros no lineales</b> procesan <b>todos los mapas</b> (los espectros no cambian); Plano global y Suavizar abren una nueva ventana de
rejilla.  Una derivada es un cambio por píxel, como en una imagen («dLI Demod 1 X/dx (per pixel)»).</li>
<li><b>Rotar</b> (+90°, −90°, 180°, un ángulo — con las esquinas vacías rellenadas o no): una nueva rejilla con todos los mapas girados,
el espectro de cada punto nuevo interpolado entre los medidos; las posiciones de la punta y la topografía giran con ellos,
el marco en sentido contrario, de modo que cada espectro permanece donde se midió.  (No para una pila QPI.)</li>
<li><b>Zoom</b>: arrastre un área — sus espectros se abren como una nueva ventana de rejilla (con su topografía cuando esta cubre el
área).</li>
<li><b>Redimensionar</b> y <b>Recalibrar</b>: una nueva ventana de rejilla de la señal tal como se muestra, con otro número de puntos
o con nuevos tamaños de marco y valores (p. ej. de pS a nS).</li>
<li><b>Espejo</b> (horizontal, vertical): una nueva ventana de rejilla reflejada — sus espectros, posiciones de la punta y topografía en los
lugares reflejados (cada espectro conserva dónde se midió), con los mapas procesados como antes.</li>
<li><b>Perfil</b>: líneas sobre el mapa; cada perfil sigue el valor del barrido y el procesamiento.  <b>Buscar máximo y
mínimo</b>: arrastre un área sobre el mapa mostrado.</li>
<li><b>FFT 2D</b>: la transformada de Fourier del mapa mostrado, abierta junto a la ventana de rejilla; mueva el control deslizante y la
sigue — la transformada del mapa a cada voltaje bias, con sus filtros aplicados a cada uno ([[process.fft]]).</li>
<li><b>Espectro promedio</b> (<m>Procesar ▸ Curvas ▸ Espectro promedio</m>): la media de todos los espectros
([[curves.combine]]).  Deshacer (<k>Ctrl+Z</k>) revierte el último paso, de los mapas o de los espectros.</li>
</ul>
<how>
<p><b>Datos</b>: una rejilla es un cubo <i>g</i>(<i>i</i>, <i>j</i>, <i>V</i><sub>k</sub>) — el espectro medido en cada punto del mapa
(<i>i</i>, <i>j</i>), en el canal y la dirección de barrido elegidos (promedio: ½[<i>g</i><sub>fwd</sub> + <i>g</i><sub>bwd</sub>], el que
tiene datos donde el otro no los tiene), con el procesamiento de curvas, la normalización, el desplazamiento y la calibración del lock-in de
[[curves]] aplicados por igual a cada espectro.  <b>El mapa</b> al valor del barrido <i>V</i><sub>k</sub> es el corte
<i>z</i><sub>i,j</sub> = <i>g</i>(<i>i</i>, <i>j</i>, <i>V</i><sub>k</sub>) — sin interpolación entre valores del barrido; <b>el
espectro</b> de un punto es <i>g</i>(<i>i</i>, <i>j</i>, ·).  Las herramientas de mapas aplican sus fórmulas a cada corte por separado (los
propios espectros no cambian).  <b>Escala de colores</b>: del percentil 0.5 al 99.5 de los valores del mapa
(o de toda la rejilla con <i>Rango de la paleta</i>).  <b>Seleccionar puntos / áreas</b> copian los espectros de los píxeles elegidos, tal como
se muestran; <b>Espectro promedio</b>: ḡ(<i>V</i><sub>k</sub>) = media sobre los puntos con datos.</p>
</how>
<example title="¿Dónde vive el pico a voltaje bias cero?">
<p>Mueva el control deslizante a 0 mV; ecualice si unos pocos puntos dominan el contraste; seleccione áreas alrededor de las regiones brillantes
y alrededor de las oscuras; compare sus promedios (Mostrar promedio en cada ventana, o Fusionar curvas).</p>
</example>
"""),
    'windows.line': (
        '3ac175d0ad',
        'Ventanas de espectroscopía en línea',
        'El mapa de los espectros a lo largo de una línea, sus cortes de espectro y de perfil, los cortes múltiples, la cascada y las herramientas de imagen sobre el mapa.',
        """
<p>Una espectroscopía en línea (espectros medidos a lo largo de una línea) se abre como un <b>mapa</b> de la señal frente a la distancia a lo largo de
la línea y el voltaje bias — p. ej. dI/dV(r, V), con el canal del lock-in primero (o una dI/dV numérica a partir de la corriente) — con dos
<b>cortes</b>: el <b>espectro</b> en una posición y el <b>perfil</b> a lo largo de la línea a un voltaje bias.</p>
<h3>Controles</h3>
<ul>
<li><b>Canal</b>, <b>Barrido</b> (ida / vuelta / promedio), <b>Normalizar</b>, <b>Bias auto offset</b>, <b>Calibración
del lock-in (S)</b>, <b>Topografía</b> (la imagen sobre la que se midió la línea, cuando se conoce).</li>
<li><b>Cada punto de datos es un cuadrado</b> en pantalla: las proporciones del mapa son sus números de puntos (80 espectros de
400 puntos: 1 de ancho, 5 de alto).  Redimensionar da otras proporciones.</li>
<li><b>Cursores</b>: arrastre las líneas azul / roja, haga clic en el mapa o use las teclas de flecha.  <i>Corte del espectro: promedio ±</i>
espectros vecinos, <i>Corte del perfil: promedio ±</i> puntos de voltaje bias vecinos.  <i>Mostrar cursores</i> oculta las líneas
(siguen funcionando).</li>
<li><b>Cortes lineales</b>: <i>Off</i>, <i>Spectrum cut</i>, <i>Profile cut</i>, <i>Both</i>, o <b>cortes múltiples</b>
(<i>Multiple spectrum cuts</i>, <i>Multiple profile cuts</i>, <i>Multiple (both)</i>): varios cortes en un gráfico, cada uno
con su propio color, nombrado en la leyenda (p. ej. «Distance = 2 nm»).  <b>Haga clic derecho en el mapa</b> para añadir uno, <b>clic derecho
en un corte</b> para eliminarlo; un corte solo se mueve una vez elegido (haga clic en su línea: se vuelve más gruesa), y luego arrástrelo o use las
teclas de flecha.  Ambos gráficos permanecen en todos los modos.  <i>Off</i>: solo el mapa, con los controles propios de los cortes (promediado, Mostrar
cursores) ocultos.</li>
<li><b>Crear ventana</b> (abajo a la izquierda de cada gráfico, visible con el ratón encima): la(s) curva(s) de un corte tal como se representan en una
ventana de curvas; el mapa (junto a su botón «A»), como ventana de imagen, tal como se muestra (procesamiento, colores, contraste, zoom);
los espectros de la cascada, sin desplazar, en una ventana de curvas que los dibuja como la misma cascada.</li>
<li>La pestaña <b>Waterfall</b>: cada espectro desplazado verticalmente (<i>Desplazamiento</i> en % del rango de la señal, <i>Representar cada</i>
n espectros; el seleccionado en negro).</li>
<li>La ventana puede hacerse tan estrecha como se quiera: sus filas de controles se reparten en más líneas cuando es más estrecha que
ellas.</li>
<li>Clic derecho en un gráfico ▸ <i>Exportar</i> guarda un corte como CSV.</li>
</ul>
<h3>Herramientas de imagen sobre el mapa</h3>
<ul>
<li><b>Plano global, Suavizar, Aplanar, Ecualizar, Derivada, Derivada avanzada, Filtros no lineales</b> procesan el mapa
tal como se muestra; los cortes y la cascada lo siguen (son sus filas y columnas).  Una derivada está en las unidades del eje
a lo largo del cual se toma: d(dI/dV)/d(Bias) en S/V, d(dI/dV)/d(Distance) en S/m — no por píxel.</li>
<li><b>Zoom</b>: un área del mapa como una nueva ventana de línea (las distancias y los voltajes bias conservan sus valores).</li>
<li><b>Rotar +90° / −90°</b>: una ventana nueva con los <b>ejes intercambiados</b> (voltaje bias a lo largo de X); los cortes intercambian sus lugares.</li>
<li><b>Espejo</b> (horizontal, vertical): una nueva ventana de línea del mapa tal como se muestra, reflejado — a lo largo de la línea, los
espectros en el orden inverso (cada uno conserva dónde se midió); a lo largo del voltaje bias, los puntos de cada espectro en el orden
inverso — los ejes conservan sus valores.</li>
<li><b>Buscar máximo y mínimo</b>: arrastre un área sobre el mapa; sus valores más alto y más bajo se marcan, con su
distancia y su voltaje bias.</li>
<li><b>Redimensionar</b> (otro número de espectros y de puntos de voltaje bias), <b>Recalibrar</b> (nuevos valores de los ejes y de la señal),
<b>FFT 2D</b> (k a lo largo de la línea, 1/V a lo largo del voltaje bias), <b>Perfil</b> (horizontal: la señal a lo largo de la línea a un voltaje bias;
vertical: un espectro; oblicuo: frente a la distancia en píxeles), paleta, barra de color, invertir, barra de escala.</li>
</ul>
<how>
<p><b>Datos</b>: el mapa <i>M</i>(<i>s</i><sub>p</sub>, <i>V</i><sub>k</sub>) — espectro <i>p</i> = 0 … <i>P</i> − 1 a la distancia
<i>s</i><sub>p</sub> a lo largo de la línea, voltaje bias <i>V</i><sub>k</sub> — en el canal, la dirección de barrido y con el procesamiento de curvas y la
normalización elegidos ([[curves]]); la <i>dI/dV numérica</i> es d<i>I</i>/d<i>V</i> de cada espectro de corriente por diferencias
centrales ([[curves.processing]]).  <b>Cortes</b>, con el promediado ±<i>m</i>:</p>
<formula>corte del espectro en p: (1/(2m + 1)) Σ<sub>p′ = p−m … p+m</sub> M(s<sub>p′</sub>, V) &nbsp;&nbsp;&nbsp; corte del perfil en k: (1/(2m +
1)) Σ<sub>k′ = k−m … k+m</sub> M(s, V<sub>k′</sub>)</formula>
<p>(los índices se recortan en los extremos del mapa; los valores sin datos quedan fuera de la media).  <b>Cascada</b>: el espectro
<i>p</i> se dibuja como <i>M</i>(<i>s</i><sub>p</sub>, <i>V</i>) + <i>p</i> · δ, δ = <i>Desplazamiento</i> % × (<i>P</i><sub>99</sub> −
<i>P</i><sub>1</sub>), siendo <i>P</i><sub>1</sub> y <i>P</i><sub>99</sub> los percentiles 1 y 99 de los valores del mapa (los datos no
cambian: Crear ventana los da sin desplazar).
Las herramientas de mapas aplican sus fórmulas a <i>M</i> como a una imagen cuyas X e Y son el voltaje bias y la distancia (derivadas en las
unidades de esos ejes).</p>
</how>
"""),
    'windows.data-book': (
        'bc6f85f805',
        'Libros de datos',
        'Números en columnas sobre hojas — escritos, pegados, importados, calculados con fórmulas — representados con barras de error, con sus estadísticas.',
        """
<p><m>Ventana ▸ Abrir libro de datos</m> abre un nuevo <b>libro de datos</b>, "Data book 1", "Data book 2"…: una tabla de columnas en
una o varias <b>hojas</b>, para números escritos a mano, pegados desde una hoja de cálculo, importados de archivos de texto o calculados
a partir de otras columnas — y representados como ventanas de curvas, donde funcionan todas las herramientas de curvas.  Mientras un
libro de datos es la ventana activa, la <b>barra de herramientas del libro de datos</b> muestra sus herramientas: Deshacer y Rehacer, los
archivos de texto, ordenar, las estadísticas, el aspecto de las celdas y, por último, los gráficos.</p>
<h3>Columnas</h3>
<ul>
<li>Cada columna tiene un <b>nombre corto</b> — A, B, … Z, AA… — y una <b>función en los gráficos</b>, escrita en su encabezado: A(X),
B(Y).  Un libro nuevo tiene una columna X y una columna Y.  Clic derecho ▸ <i>Establecer como</i>: X, Y, Z, Error de X, Error de Y,
Etiqueta o Ignorar.</li>
<li>Sobre los valores, las filas <b>Nombre largo</b>, <b>Unidades</b>, <b>Comentarios</b> y <b>F(x)=</b> (la fórmula de la columna).
El nombre largo nombra la curva y su eje; las unidades son las de los valores (V, mV, nm, pA…).</li>
<li>Doble clic en el encabezado de una columna para sus propiedades; clic derecho en una celda o un encabezado para el menú:
<i>Representar</i>, <i>Estadísticas de columnas</i> / <i>de filas</i>, <i>Establecer valores de columna</i>, <i>Rellenar la columna
con</i> (números de fila, números aleatorios), <i>Añadir</i> / <i>Insertar</i> / <i>Eliminar columna</i>, <i>Insertar</i> /
<i>Eliminar filas</i>, <i>Añadir 10 filas</i>, <i>Deshacer</i>, <i>Rehacer</i>, <i>Copiar</i>, <i>Pegar</i>, <i>Borrar</i>,
<i>Importar archivos de texto</i>, <i>Exportar la hoja como texto</i>.</li>
</ul>
<h3>Escribir, pegar, deshacer</h3>
<ul>
<li>Escriba en una celda (un número o un texto); <k>Enter</k> pasa a la celda de abajo, <k>Tab</k> a la de la derecha; <k>F2</k>
edita la celda.  Al escribir en la última fila se añade una fila más debajo.</li>
<li><k>Ctrl+V</k> pega celdas copiadas de una hoja de cálculo o de un texto (columnas separadas por tabulaciones) a partir de la celda
actual, con más filas y columnas si hacen falta.  Pegada en la primera fila, una primera línea de nombres sobre los números rellena
<i>Nombre largo</i> y <i>Unidades</i>: "Bias (mV)" da el nombre largo Bias y las unidades mV.  También se leen los números con coma
decimal (1,5).</li>
<li><k>Ctrl+C</k> copia las celdas seleccionadas (columnas enteras: con una primera línea de sus nombres), <k>Ctrl+X</k> corta,
<k>Delete</k> borra.</li>
<li><b>Deshacer</b> (<k>Ctrl+Z</k>, también <m>Procesar ▸ Deshacer último proceso</m> mientras el libro es la ventana activa)
anula el último cambio del libro — un valor escrito, un pegado, una fórmula, una columna, una fila, una hoja, una importación —;
<b>Rehacer</b> (<k>Ctrl+Y</k>) lo vuelve a hacer.  Se guardan los 50 últimos cambios.</li>
</ul>
<h3>Fórmulas</h3>
<p>Escriba una fórmula en la fila <b>F(x)=</b> de una columna, o use <i>Establecer valores de columna</i> (un doble clic pone una
columna o una función en la fórmula): una expresión de las otras columnas por sus nombres cortos, calculada fila a fila —
<code>A*2 + 1</code>, <code>sqrt(B^2 + C^2)</code>, <code>where(A &gt; 0, B, 0)</code>.  Puede usar el número de fila
<code>i</code>, las funciones y constantes de los ajustes (<code>exp</code>, <code>ln</code>, <code>sin</code>,
<code>erf</code>, <code>fermi</code>, <code>pi</code>, <code>kB</code>…) y funciones de columnas enteras, que también operan
entre filas:</p>
<ul>
<li><code>diff(A)</code> cada fila menos la de arriba; <code>shift(A, 1)</code> la fila de arriba (−1: la de abajo);
<code>cumsum(A)</code> la suma acumulada;</li>
<li><code>deriv(B, A)</code> la derivada dB/dA (p. ej. dI/dV a partir de I y V); <code>integ(B, A)</code> la integral
acumulada;</li>
<li><code>mean(A)</code>, <code>sum(A)</code>, <code>std(A)</code> (de una muestra: n − 1), <code>median(A)</code>,
<code>colmin(A)</code>, <code>colmax(A)</code>, <code>count(A)</code> en cada fila; <code>rand()</code>,
<code>randn()</code> números aleatorios;</li>
<li><code>rowmean(B, C)</code>, <code>rowsum</code>, <code>rowstd</code>, <code>rowmin</code>, <code>rowmax</code>,
<code>rowcount</code>: a través de las columnas dadas, en cada fila (sin las celdas vacías).</li>
</ul>
<p>Una fórmula de otras columnas se queda con la columna (sus valores en azul): la columna se calcula de nuevo cada vez que ellas
cambian.  Una fórmula de la propia columna (<code>B*2</code> en B) o con números aleatorios se aplica una sola vez.  Se rechazan las
fórmulas que se usan entre sí en círculo; un valor escrito en una columna calculada le quita su fórmula.</p>
<h3>Estadísticas</h3>
<ul>
<li><b>Estadísticas de columnas</b>: una nueva hoja "Statistics of Sheet1", una fila por cada columna seleccionada — su nombre,
nombre largo y unidades, luego N (sus números), los valores que faltan, la media, la DE, el EE de la media (DE/√N), el mínimo, la
mediana, el máximo, el rango y la suma.  Una tabla de valores: se calcula de nuevo al volver a hacerla.</li>
<li><b>Estadísticas de filas</b> (dos columnas seleccionadas o más): columnas añadidas al final — Mean, SD, SE of mean, Minimum,
Maximum y N de cada fila de las columnas seleccionadas — como fórmulas (<code>rowmean(B, C)</code>…), que siguen a los valores.
SD es una columna de error Y justo después de Mean: al representar Mean, sus barras de error vienen con ella.</li>
</ul>
<h3>Hojas y archivos de texto</h3>
<p>Las hojas son las pestañas bajo la tabla: <b>+</b> añade una; clic derecho en una pestaña para añadirla, duplicarla, renombrarla
(también con doble clic) o eliminarla; arrastre una pestaña para moverla.  <b>Importar archivos de texto</b> lee archivos de números
en columnas — CSV, separados por tabulaciones, puntos y comas o espacios, con punto o coma decimal, una cabecera de comentarios, una
línea de nombres y otra de unidades —, una hoja por archivo, con su nombre (la hoja vacía de un libro nuevo se reemplaza).
<b>Exportar la hoja como texto</b> escribe la hoja mostrada: un archivo CSV (comas) o un archivo .txt / .dat (tabulaciones); una
primera línea con los nombres y las unidades de las columnas, y luego cada valor con todas sus cifras.</p>
<h3>Combinar, bordes, colores, ordenar</h3>
<ul>
<li><b>Combinar celdas</b> (<k>Ctrl+R</k>, también clic derecho): las celdas seleccionadas se muestran como una sola — p. ej. un
nombre largo sobre dos columnas; se conserva el valor de la primera celda y las demás se vacían (se pregunta antes).  Sobre
celdas combinadas, las separa de nuevo.</li>
<li><b>Bordes</b> (un botón con una lista, <i>Todos los bordes</i> en él): al principio se dibujan todas las líneas entre las
celdas; <i>Borrar bordes</i> omite las líneas de las celdas seleccionadas, y <i>Borde izquierdo</i>, <i>superior</i>,
<i>derecho</i>, <i>inferior</i>, <i>Bordes del contorno</i>, los interiores y los horizontales o verticales vuelven a dibujar
esas líneas — p. ej. Borrar bordes y luego Bordes del contorno: un solo recuadro alrededor de un bloque de celdas.</li>
<li><b>Color de relleno</b>: las celdas seleccionadas se rellenan con el color del botón (el último elegido), con un color
pálido de su lista o con uno elegido (<i>Elegir el color de relleno</i>); <i>Sin relleno</i> lo quita.</li>
<li><b>Ordenar</b> (una lista): <i>Ordenar la hoja de forma ascendente</i> / <i>descendente</i> pone las filas en el orden de la
columna seleccionada, con todas las columnas moviéndose con ellas; <i>Ordenar las columnas</i> ordena cada columna
seleccionada por separado; <i>Ordenar las filas seleccionadas</i> ordena las filas de las celdas seleccionadas según su
primera columna (la de la celda actual), dejando las demás columnas como están; <i>Ordenación personalizada</i> ordena las
filas según hasta tres columnas, cada una ascendente o descendente.  Los números van antes que los textos en orden
ascendente, los textos antes que los números en orden descendente, las celdas vacías al final; los valores iguales
conservan su orden.  Las columnas con fórmula se calculan de nuevo tras ordenar (ordenadas por separado, quedan como
están).</li>
</ul>
<p>Las celdas combinadas, las líneas y los colores pertenecen a los lugares de la tabla: ordenar mueve los valores, no su
aspecto; insertar o eliminar filas y columnas lo desplaza.  Se guardan con el libro (sesiones), y Deshacer los
revierte.</p>
<h3>Representar</h3>
<ul>
<li>Seleccione las columnas Y (clic en sus encabezados; <k>Ctrl</k> o <k>Shift</k> para más), luego un gráfico de la <b>barra de
herramientas del libro de datos</b>: <b>Gráfico XY</b> (líneas), <b>Gráfico de dispersión</b> (símbolos), <b>Gráfico de líneas y
símbolos</b> o <b>Gráfico de columnas</b> (también clic derecho ▸ <i>Representar</i>).  Se abre una ventana de curvas, cada columna Y
frente a su columna X, con todas las curvas mostradas.  Con celdas de algunas filas seleccionadas: solo esas filas.</li>
<li>Una <b>columna de error Y</b> justo después de una columna Y (Establecer como ▸ Error de Y) da sus <b>barras de error</b> (± sus
valores, en las unidades de la columna Y salvo que tenga las suyas).  Se dibujan mientras la curva se muestra tal como se midió (sin
procesamiento de curvas ni normalización), y se ajustan como todo el aspecto del gráfico en la Configuración de dibujo de curvas
("± sus propios errores").</li>
<li>Sin ninguna columna Y seleccionada, o con <i>Elegir las columnas a representar</i>, una ventana pide el tipo de gráfico, la columna
X (o los números de fila), las columnas Y y las filas.</li>
<li>Al revés: <b>Enviar al libro de datos</b> (barra de herramientas de curvas) pone las curvas del gráfico pulsado en último lugar,
tal como se representan, en un libro de datos — una nueva hoja del libro usado en último lugar, o un libro nuevo: una columna X y
una columna Y por curva, con sus nombres y unidades.</li>
</ul>
<h3>Varias curvas, paneles, histogramas</h3>
<p>Los demás gráficos de la barra de herramientas toman las columnas seleccionadas de la misma manera.  Cada uno abre una ventana de
curvas (o de paneles) con el aspecto de su tipo en su Configuración de dibujo de curvas, que se cambia como en cualquier gráfico.</p>
<ul>
<li><b>Doble Y</b>: la primera columna Y frente al eje izquierdo, las demás frente a un segundo eje a la derecha, con su propia
escala (dos columnas Y o más).</li>
<li><b>Cascada</b> (y su lista): cada curva desplazada a la derecha y hacia arriba respecto a la anterior.  <b>Cascada Y: mapa de
colores</b> colorea cada curva a lo largo de sus valores con una paleta; <b>Cascada Z: mapa de colores</b> da a cada curva su propio
color de la paleta, de la primera curva a la última.  <b>Líneas apiladas con desplazamiento en Y</b>: cada curva desplazada hacia
arriba la altura de la más alta, de modo que nunca se superponen.  (Configuración de dibujo de curvas ▸ Color y configuración general:
<i>Gráfico en cascada</i> y <i>Curvas coloreadas con una paleta</i>.)</li>
<li><b>2 paneles verticales</b>, <b>2 paneles horizontales</b>, <b>4 paneles</b>, <b>9 paneles</b>: una ventana de paneles, una curva
en cada uno, en orden (más curvas que paneles: repartidas en orden).  <b>Apilar</b> pide las filas y columnas de paneles; una sola
columna de paneles puede compartir su eje X — sin espacios entre ellos, los números y el título de X en el más bajo, los paneles
moviéndose juntos.  Un clic elige un panel: la Configuración de dibujo de curvas, Medir… actúan sobre él.  <m>Edición ▸ Copiar</m> y
<m>Archivo ▸ Guardar como</m> toman los paneles juntos, como imágenes o gráficos vectoriales.</li>
<li><b>Histograma</b> (y su lista) cuenta los valores de cada columna seleccionada, en intervalos compartidos por las columnas:
<b>Histograma + alfombra</b> añade una marca bajo las barras en cada valor; <b>Histograma + probabilidades</b>, el porcentaje acumulado
frente a un segundo eje; <b>Histograma de varios paneles</b> da a cada columna su panel; <b>Distribución</b> dibuja la curva normal de
la media y la desviación estándar de la columna sobre sus barras; <b>Distribución + alfombra</b>, las curvas y las alfombras sin
barras; <b>Histograma con etiquetas</b> escribe cada recuento encima de su barra; <b>Histogramas apilados</b> pone las barras de cada
columna encima de las de las columnas anteriores; <b>Pirámide de población</b> dibuja los histogramas de dos columnas a la izquierda y
a la derecha de un eje vertical de sus valores.  Las barras de varias columnas se dibujan unas sobre otras, semitransparentes.</li>
</ul>
<how>
<p><b>Histogramas</b>: el ancho de los intervalos es un número redondo (1, 2, 2,5 o 5 veces una potencia de diez) cercano a
2 × IQR / N<sup>1/3</sup> — el rango intercuartílico de todos los valores; cuando los cuartiles coinciden, su rango /
(log<sub>2</sub> N + 1) —, con los bordes en sus múltiplos (200 intervalos como máximo); un valor sobre un borde cuenta en el
intervalo de arriba.  La curva normal es N × ancho del intervalo × la densidad de su media y su desviación estándar (de una
muestra).  Las barras, alfombras y etiquetas son curvas de la ventana dibujadas así: Configuración de dibujo de curvas ▸ Curvas ▸
<i>Dibujada como</i> y <i>Escribir sus valores</i>, el ancho de las barras en Configuración general; el eje de recuentos de una
pirámide se numera sin signo (Configuración de escala y ejes ▸ Notación ▸ <i>Sin su signo</i>).</p>
<p><b>Cascadas</b>: las curvas se desplazan en total alrededor de un 30 % de su anchura hacia la derecha y el doble de la altura de
la más alta hacia arriba; las líneas apiladas, 1,1 veces esa altura cada una.</p>
<p><b>La X de una curva</b>: la columna X seleccionada con las columnas Y; si no, la columna X más cercana a la izquierda de la Y; si
no, la primera columna X de la hoja; si no, los números de fila.  Se omiten las filas sin valor de X, y las celdas vacías antes del
primer valor de una curva y después del último; una celda vacía entre ellos es un hueco en la curva.</p>
<p><b>Unidades</b>: las curvas toman los valores en unidades SI, como todas las ventanas del programa — una columna en mV se
representa en voltios, en nm en metros, en pA en amperios, y los ejes se numeran luego en la unidad que les convenga.  Las unidades
que el programa no conoce se mantienen tal cual.  Las curvas frente a columnas X en unidades diferentes se abren en ventanas
separadas.</p>
</how>
<example title="dI/dV a partir de un barrido escrito">
<p>Pegue el voltaje (mV) y la corriente (pA) en A y B, con sus nombres encima; añada una columna y escriba
<code>deriv(B, A)</code> en su fila F(x)=: C es dI/dV en pA/mV (nS: escríbalo en sus Unidades).  Seleccione B y C, luego Gráfico XY:
ambas curvas frente al voltaje, en una sola ventana.</p>
</example>
<note>Los libros de datos se guardan con las sesiones (<m>Archivo ▸ Sesión ▸ Guardar</m>), cada uno en su propio archivo en la
carpeta de la sesión.  Con <i>Preguntar antes de descartar</i> (Configuración), cerrar un libro que contiene valores pregunta
primero.</note>
"""),
    'windows.arrange': (
        '27faa80e08',
        'Organizar las ventanas',
        'Cascada, mosaico, cerrar y cambiar entre las ventanas del área de trabajo.',
        """
<ul>
<li><m>Ventana ▸ Cascada</m>: las ventanas superpuestas, con todas las barras de título visibles.</li>
<li><m>Ventana ▸ Mosaico horizontal</m>: una encima de otra, cada una con todo el ancho; <m>Ventana ▸ Mosaico vertical</m>: una junto
a otra, cada una con toda la altura.  Con muchas ventanas, los mosaicos forman una cuadrícula: 4 ventanas en 2 × 2, 6 en 3 franjas de 2, un
número impar con una ventana más en las últimas franjas (5 → 1, 2, 2).  Las ventanas minimizadas siguen minimizadas.</li>
<li><m>Ventana ▸ Cerrar la ventana activa</m>; <m>Ventana ▸ Cerrar todas las ventanas de datos</m> (los exploradores de datos permanecen).</li>
<li><m>Ventana ▸ Renombrar ventana</m> (<k>F2</k>): otro nombre para la ventana activa y sus datos — lo adoptan su barra de título, las
ventanas creadas a partir de ella («nuevo nombre (zoom)»…), las sesiones y los archivos guardados; el archivo del que se leyó no se
modifica.</li>
<li>Debajo de ellas, la lista de las ventanas abiertas: elija una para traerla al frente.</li>
</ul>
<tip>Las ventanas de curvas siempre se abren con el mismo tamaño (850 × 540), para que los gráficos copiados uno tras otro coincidan en
una presentación.</tip>
"""),
    'windows.grid_workspace': (
        'fad8c5ce5c',
        'Espacio de trabajo en cuadrícula',
        'Las ventanas fijas una junto a otra en una cuadrícula de paneles: activarla, desactivarla y editar la cuadrícula sobre el área de trabajo.',
        """
<p><m>Ver ▸ Espacio de trabajo en cuadrícula</m> divide el área de trabajo en una <b>cuadrícula de paneles</b> y coloca cada ventana — ventanas
de datos y exploradores de datos — en uno de ellos, para ver y comparar varias ventanas una junto a otra, sin moverlas ni traerlas al frente
una tras otra.</p>
<ul>
<li><m>Ver ▸ Espacio de trabajo en cuadrícula ▸ Activado</m>: las ventanas abiertas se colocan en los paneles, una por panel mientras queden
paneles — en la cuadrícula de la última vez; la primera vez, en una cuadrícula hecha para ellas (2 una junto a otra, 4 en 2 × 2, 5 en
columnas de 1, 2 y 2…).  A partir de entonces quedan <b>fijas</b> en sus paneles: sus bordes ya no las redimensionan, y los paneles siguen
el tamaño del área de trabajo.  Se conserva para el próximo inicio.</li>
<li>Arrastre una ventana por su <b>barra de título</b> sobre otro panel para ponerla allí (el panel se ilumina mientras el ratón está sobre
él): la ventana que mostraba ese panel ocupa su lugar.  Soltada en cualquier otro sitio, la ventana vuelve a su panel.</li>
<li>Una ventana abierta después va al primer panel vacío — cuando no queda ninguno, <b>junto a</b> la ventana usada por última vez, no
encima de ella: al panel de la ventana usada antes que ella, para que la ventana de la que se creó (la imagen de un perfil, la de un
zoom…) o el archivo visto por última vez sigan a la vista.  <b>Varias ventanas en un panel</b> se apilan, con una <b>pestaña</b> para cada una encima de
ellas: haga clic en una pestaña para traer su ventana al frente, en su × para cerrarla.</li>
<li>Una ventana maximizada ocupa todo el área de trabajo hasta que se restaura; una ventana minimizada deja su panel a las demás ventanas
de él.</li>
<li><m>Ver ▸ Espacio de trabajo en cuadrícula ▸ Desactivado</m>: las ventanas vuelven a estar libres, cada una donde estaba antes de
activar la cuadrícula (una ventana abierta desde entonces se queda donde está).  <m>Ventana ▸ Cascada</m>, <m>Ventana ▸ Mosaico horizontal</m>
y <m>Ventana ▸ Mosaico vertical</m> también desactivan la cuadrícula.</li>
<li><m>Ver ▸ Espacio de trabajo en cuadrícula ▸ Mostrar solo los gráficos de datos</m> (una casilla, también en la ventana de Edición):
cada ventana muestra solo sus datos, ocupando su panel — una ventana de imagen su imagen (o su vista 3D), una ventana de curvas su
gráfico, una ventana de rejilla, de línea, QPI o de puerta su mapa (no su espectro, sus cortes ni su vista 3D) —, con sus controles,
paneles laterales, barra de procesamiento y pestañas fuera de la vista, para que los paneles contengan solo lo que se compara.  La
configuración de las ventanas no cambia: desmárquela (o desactive la cuadrícula) para volver a verlas completas.  Marcada con la
cuadrícula desactivada, la activa.  Se conserva para el próximo inicio.</li>
</ul>
<h3>Editar la cuadrícula</h3>
<p><m>Ver ▸ Espacio de trabajo en cuadrícula ▸ Edición</m> (que activa la cuadrícula si estaba desactivada) dibuja los paneles sobre el área
de trabajo, con sus números y los nombres de sus ventanas, y abre una pequeña ventana de herramientas:</p>
<ul>
<li><b>Tamaños</b>: arrastre una línea entre dos paneles — las ventanas la siguen al instante.  <i>Igualar tamaños</i> vuelve a dar a
todas las columnas el mismo ancho y a todas las filas la misma altura.</li>
<li><b>Ventanas</b>: arrastre el nombre de una ventana sobre otro panel para moverla allí (la ventana mostrada allí ocupa su lugar cuando su
propio panel quedaría vacío).</li>
<li><b>Paneles</b>: haga clic en un panel para elegirlo (<k>Ctrl</k>+clic: varios; clic derecho: el menú de herramientas) y luego
<i>Dividir lado a lado</i> o <i>Dividir arriba y abajo</i> — un nuevo panel junto a él, que toma una de sus ventanas cuando tiene
varias —, <i>Fusionar paneles</i> — los paneles elegidos se convierten en uno, con todas sus ventanas — o <i>Eliminar panel</i> (o
pulse <k>Delete</k>; en un teclado Mac, la tecla delete) — el panel situado junto a él a lo largo de todo un lado ocupa su lugar y
recibe sus ventanas.</li>
<li><b>Diseños</b>: un diseño predefinido (dos lado a lado, 2 × 2, 3 × 3, un panel grande con dos o tres pequeños…), o el número de
<i>Filas</i> y <i>Columnas</i> — una fila o una columna añadida al final, o la última eliminada, conservando los demás paneles.</li>
<li><b>Mostrar solo los gráficos de datos</b>: la misma casilla que en el menú (arriba).</li>
<li><i>Aceptar</i> conserva la cuadrícula (también para el próximo inicio); <i>Cancelar</i> restaura la cuadrícula y las ventanas tal como
estaban antes de editar.</li>
</ul>
<tip>Una sesión guardada con la cuadrícula activada (<m>Archivo ▸ Sesión ▸ Guardar</m>) conserva la cuadrícula y el panel de cada ventana:
al cargarla, el área de trabajo vuelve a quedar como estaba.</tip>
<how>
<p>La cuadrícula está formada por columnas y filas, cada una una fracción del ancho o de la altura del área de trabajo.  Un panel cubre un
rectángulo de celdas enteras — puede abarcar varias filas y columnas — y entre todos los paneles cubren cada celda una vez.  Arrastrar una
línea mueve la línea de la cuadrícula entre dos columnas (o filas): las dos contiguas cambian de tamaño y las demás conservan el suyo.
Dividir un panel de una celda de ancho añade una columna (o fila) por su centro, que los demás paneles que la cruzan pasan a abarcar; una
línea que ya no separa dos paneles se elimina.</p>
</how>
"""),
}
