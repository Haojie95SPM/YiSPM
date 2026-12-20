# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Spanish (Español): the pages of :mod:`yispm.gui.manual.ch_display`.
Each page: (the fingerprint of the English page, title, summary, body) — see
:mod:`yispm.gui.manual.translation`."""

PAGES = {
    'display': (
        '5db1bdf832',
        'Visualización y figuras',
        'Colores, escalas de color, ejes, textos, barras de escala, vistas 3D y el aspecto de los gráficos, hasta llegar a figuras para revistas.',
        """
<p>Ninguna de estas herramientas modifica los datos: cambian el aspecto de un mapa o de un gráfico en pantalla, en las
copias y en las imágenes guardadas.  El aspecto se conserva con la ventana (copias, duplicados, sesiones).</p>
"""),
    'display.palette': (
        'a0a86d6ecf',
        'Configuración de la paleta',
        'Elija o edite la paleta de colores de un mapa; invierta los colores; de dónde proceden las paletas.',
        """
<p><m>Procesar ▸ Configuración de la paleta</m> (barra de herramientas de imagen: las bandas roja, verde y azul) abre la
ventana <i>Configuración de la paleta</i> del mapa activo: una imagen, una rejilla o un mapa de línea.  <b>Es el único
lugar donde se cambian los colores de un mapa.</b></p>
<h3>La ventana</h3>
<ul>
<li>El mapa con la paleta y las <b>curvas roja, verde y azul</b> de la paleta (entradas 0 … 255 de izquierda a derecha,
intensidad hacia arriba).  Elija un color (<i>Selección de color</i>), <b>arrastre sus puntos de control</b>, haga clic
para añadir un punto, haga clic derecho en un punto para eliminarlo; <i>Invertir</i>, <i>Deshacer</i>, <i>Rehacer</i>.</li>
<li><i>Brillo</i> y <i>Contraste</i>; <i>Suavizar</i> (la curva seleccionada como spline, con los extremos con la pendiente
de sus segmentos —<i>Derivar automático</i>— o planos —<i>Cero</i>); <i>Reemplazar una posición de la paleta por otro
color</i>; <i>Modo de paleta</i> Continuo o Discreto (bandas de color).</li>
<li>A la derecha, la paleta como barra de color con el rango del mapa; <i>Copiar al portapapeles</i> la copia como
<b>gráficos vectoriales</b> (un rectángulo relleno con el degradado de la paleta, y las marcas y los valores como líneas
y texto).</li>
<li>Debajo, la <b>lista de paletas</b>: un clic o las teclas de flecha muestran una al instante.  La ventana se abre con
la paleta del mapa (una paleta editada y no guardada aparece la primera de la lista, en cursiva, para poder volver a
ella).</li>
<li><i>Guardar paleta</i> (disquete) la guarda como archivo <code>.lut</code> en la carpeta de paletas; <i>Crear nueva
paleta fusionada</i> une dos paletas en una entrada elegida.  <i>Aceptar</i> entrega la paleta a la ventana (una paleta
editada y no guardada se llama “… (edited)”).</li>
</ul>
<h3>De dónde proceden las paletas</h3>
<p>Todas las paletas proceden de <b>una carpeta de paletas</b>: aquí <i>Carpeta seleccionada</i>, el mismo ajuste que
<m>Archivo ▸ Configuración</m> ▸ <i>Carpeta de paletas</i>.  Al principio es la carpeta <code>palettes</code> del programa
(Default, Nanox, Gray, Blue-White-Red, viridis, inferno, plasma, magma y otras); también puede elegirse la carpeta de
paletas de otro programa SPM (sus archivos <code>.lut</code> se leen tal cual; dos archivos con el mismo nombre se listan
una sola vez).  <b>Default</b> es la paleta predeterminada del programa.  Pueden crearse paletas nuevas a partir de una
imagen de una barra de color o de los mapas de colores de Matplotlib: [[advanced.palette-gen]].</p>
<h3>Inverso</h3>
<p><m>Procesar ▸ Inverso</m> (el botón “-Z”, pulsado mientras está activo) invierte los colores del mapa: los valores altos
toman los colores de los bajos.  La barra de procesamiento dice <i>Display: reversed colours</i>.</p>
<how>
<p>Una paleta es una lista de puntos de control (entrada, intensidad) para cada uno de los canales rojo, verde y azul;
los 256 colores se interpolan entre ellos (líneas rectas, o un spline tras <i>Suavizar</i>).  Un valor <i>z</i> del mapa
toma la entrada 255 × (<i>z</i> − bajo) / (alto − bajo), siendo bajo y alto los extremos de la escala de color
([[display.zscale]]).  Los archivos <code>.lut</code> del programa empiezan con la cabecera <code>YiSPM palette file</code>,
seguida de los puntos de control de cada color (<code>[Red Info]</code>, <code>[Green Info]</code>,
<code>[Blue Info]</code>…).</p>
</how>
"""),
    'display.zscale': (
        '61d3d466fa',
        'Escala de color y control de la escala Z',
        'La barra de color de un mapa, su rango (contraste), la saturación, la simetría respecto a 0 y el aspecto de la barra.',
        """
<p><m>Procesar ▸ Barra de escala de color</m> muestra u oculta la barra de color del mapa.  La escala de color va del
<b>valor más bajo al más alto</b> de la imagen tal como se muestra (tras el procesamiento), y la barra numera ambos
extremos.  Sus dos tiradores descansan en los extremos: arrastre uno hacia dentro para repartir los colores sobre una
parte del rango (el otro extremo conserva su valor).  Los mapas de rejilla y de línea excluyen el 0.5 % de los valores
más extremos.</p>
<h3>El control de la escala Z (doble clic en la barra de color)</h3>
<ul>
<li><i>Escala Z de la imagen</i>: el rango propio del mapa (solo lectura); <i>Escala Z del usuario</i>: el rango sobre el
que se reparten los colores; <i>Desplazamiento Z del usuario</i>: dónde empieza, por encima del inicio del rango de la
imagen.  Se indican los valores más bajo y más alto del mapa, de modo que se advierte un pico espurio fuera del rango de
color.</li>
<li><i>Escala Z final</i>: la misma barra de color que junto al mapa: arrastre sus flechas o escriba sus dos extremos.
Los números están en la unidad de la barra de color del mapa (p. ej. fA).</li>
<li><b>Saturar cada extremo</b> (+ <i>Aplicar</i>): los colores se reparten sobre los valores, excepto el porcentaje
indicado de los más bajos y de los más altos (0 %: del más bajo al más alto).  <b>Simétrico respecto a 0</b>: −m … +m, con
m el extremo mayor; el cero queda en el centro de la barra, para mapas de diferencia o de fase.</li>
<li>Grupo <b>Barra de color</b>: el aspecto de la barra: <i>Marcas numeradas</i> (Auto: valores redondos y los dos
extremos; 2 … 21 equiespaciadas), <i>Decimales</i>, <i>Tamaño de fuente</i>, <i>Ancho de la barra</i>, la <i>Unidad</i> de
los números (Auto, o una elegida, p. ej. nm para alturas de unos cientos de pm), la <i>Etiqueta</i> (la magnitud del
mapa, o su propio texto, o ninguna); <i>Predeterminado</i>.</li>
<li><i>Restaurar la escala Z de la imagen</i> vuelve al rango propio del mapa (es el único lugar para ello).
<i>Copiar al portapapeles</i> copia la escala de color con sus valores como gráficos vectoriales.  <i>Aceptar</i>
conserva los cambios, <i>Cancelar</i> restituye los colores y la barra.  El mapa sigue cada cambio.</li>
</ul>
<how>
<p><b>Datos usados</b>: los valores del mapa tal como se muestra (tras el procesamiento), <i>z</i><sub>i,j</sub>; la escala
de color nunca modifica los propios datos.  <b>Asignación</b>: con los extremos <i>z</i><sub>lo</sub>, <i>z</i><sub>hi</sub>
del rango de color,</p>
<formula>t = min( max( (z − z<sub>lo</sub>) / (z<sub>hi</sub> − z<sub>lo</sub>), 0 ), 1 ), &nbsp;&nbsp; color = paleta(t)</formula>
<p>— los valores por debajo del extremo inferior toman el primer color y los que están por encima del extremo superior,
el último; entre ambos, las 256 entradas de la paleta se reparten linealmente sobre el rango (la propia paleta interpola
linealmente entre sus puntos de control: [[display.palette]]).  <b>Rango predeterminado</b>: imágenes:
<i>z</i><sub>lo</sub> = mín <i>z</i>, <i>z</i><sub>hi</sub> = máx <i>z</i>; mapas de rejilla y de línea: los percentiles 0.5
y 99.5.  <b>Escala Z / Desplazamiento Z del usuario</b>: <i>z</i><sub>lo</sub> = mín <i>z</i> + desplazamiento,
<i>z</i><sub>hi</sub> = <i>z</i><sub>lo</sub> + escala.  <b>Saturar cada extremo</b> <i>p</i> %: <i>z</i><sub>lo</sub>,
<i>z</i><sub>hi</sub> = los percentiles <i>p</i> y (100 − <i>p</i>) de los valores.  <b>Simétrico respecto a 0</b>:
±<i>m</i>, <i>m</i> = máx(|<i>z</i><sub>lo</sub>|, |<i>z</i><sub>hi</sub>|).  Con Z relativo ([[start.concepts]]) los
valores mostrados son <i>z</i> − <i>z</i><sub>ref</sub>, siendo <i>z</i><sub>ref</sub> el valor más bajo (o el central o el
más alto, según se elija).</p>
</how>
<example title="Un pico espurio oculta el contraste">
<p>Un mapa de lock-in de −10 … 380 fA con un pico espurio de 38 pA parece uniforme: los colores se reparten hasta 38 pA.
Haga doble clic en la barra de color, <i>Saturar cada extremo</i> 0.5 %, <i>Aplicar</i>: ahora los colores se reparten
sobre la señal real y el pico espurio simplemente queda saturado.  (O repare antes el pico espurio:
[[process.nonlinear]], [[process.remove-lines]].)</p>
</example>
"""),
    'display.image-style': (
        '0233f456a9',
        'Configuración de dibujo de imagen (ejes, títulos, tamaño de imagen)',
        'Los cuatro ejes de un mapa, sus números, marcas, títulos y fuentes, las escalas logarítmicas, el tamaño exacto de la imagen y los aspectos guardados.',
        """
<p><m>Procesar ▸ Configuración de dibujo de imagen</m> (el lápiz sobre una imagen; también un <b>doble clic en un eje</b>
del mapa) establece el aspecto de los ejes de las imágenes y de los mapas de rejilla y de línea.</p>
<h3>Pestaña Ejes</h3>
<ul>
<li>Para <b>cada uno de los cuatro ejes</b> (inferior, superior, izquierdo, derecho): si se muestra, sus <b>números</b>,
las marcas numeradas (Auto: valores redondos y los dos extremos; 2 … 21 equiespaciadas) o un <b>espaciado de marcas</b>
("2", "500 pm"), si se numeran los dos extremos, los decimales, los números girados (0°, 90°, 180°, 270°), las marcas
pequeñas entre las numeradas (0 … 9), las marcas hacia fuera, hacia dentro, a ambos lados o ninguna.</li>
<li>Una <b>escala log10</b> de X o de Y (solo para ejes cuyos valores son todos mayores que 0, p. ej. imágenes de
frecuencia × voltaje bias).</li>
<li><b>Tamaño de la imagen</b>: la imagen sola —sin ejes, números, títulos ni barra de color— exactamente
<i>ancho × alto</i>, en px o en <b>cm tal como se copia y se guarda</b> (96 píxeles por pulgada); la ventana se
redimensiona a ese tamaño.  Una imagen que conserva sus proporciones reales vincula el alto y el ancho.</li>
</ul>
<p>Al principio los ejes inferior e izquierdo llevan números y títulos; el superior y el derecho son simples líneas que
enmarcan la imagen.</p>
<h3>Pestaña Títulos, líneas, colores y fuente</h3>
<ul>
<li>Los <b>títulos</b> de los cuatro ejes (vacío: el propio de la ventana), siempre centrados en su lado; los botones
<b>B</b>, <b>I</b>, <b>U</b>, <b>X₂</b>, <b>X²</b> ponen las letras elegidas en negrita, cursiva, subrayado, subíndice o
superíndice (p. ej. <i>V</i><sub>g</sub>), <b>Ω</b> inserta letras griegas y símbolos (Δ, µ, °, ±, Å, ħ…); también
funcionan las etiquetas HTML.</li>
<li>La <b>fuente</b> (títulos, números, textos y barra de color), el tamaño de los números y de los títulos, títulos en
negrita o cursiva, la <b>unidad en los títulos</b>: X (nm), X [nm] o X / nm.</li>
<li>Ancho de la línea del eje, ancho y longitud de las marcas; los colores de las líneas, de los números y de los
títulos, y el del <b>fondo</b> alrededor y detrás del mapa (sus márgenes, ejes y barra de color; p. ej. oscuro para
diapositivas o pantallas).  En <i>Auto</i> son los del programa — claros u oscuros según el tema, claros en las copias
(<m>Ver ▸ Tema ▸ Colores de los gráficos</m>); sobre un fondo elegido, las líneas, números y títulos que siguen en <i>Auto</i>
contrastan con él (claros sobre uno oscuro) y siguen siendo legibles.  Un fondo elegido aparece en las copias como imagen; las
copias vectoriales quedan transparentes alrededor del mapa, como en los gráficos.</li>
</ul>
<h3>Pestaña Configuración guardada</h3>
<p><b>Estilo de revista</b> (negro sobre blanco, números en Arial de 9 pt y títulos de 10 pt, números redondos, marcas hacia fuera en
los ejes inferior e izquierdo); <b>Guardar… / Cargar…</b> el aspecto en un archivo; <b>Establecer como predeterminado para
mapas nuevos</b> / <b>Aspecto del programa para mapas nuevos</b>.  <b>Aceptar para todos</b> da el aspecto a todos los
mapas del área de trabajo.  Cada mapa conserva sus propios títulos, escalas logarítmicas, textos y tamaño de imagen.</p>
<p>El mapa sigue cada cambio; <i>Cancelar</i> lo restituye; <i>Predeterminado</i> da el aspecto inicial.</p>
<note>Las herramientas del ratón que dibujan sobre la imagen (Zoom, Perfil, Plano local, Buscar máximo y mínimo,
Seleccionar puntos / áreas, Localizar adquisición) rechazan una imagen con un eje log10: desactívelo para usarlas.</note>
"""),
    'display.copy-design': (
        'a0ddadd691',
        'Copiar y pegar un diseño',
        'Dé a un mapa o a un gráfico todo el aspecto de otro.',
        """
<h3>Mapas: Copiar / Pegar diseño de imagen</h3>
<p><m>Procesar ▸ Copiar diseño de imagen</m> (en la lista del botón Configuración de dibujo de imagen) copia todo el
diseño del mapa seleccionado: su configuración de dibujo de imagen con los títulos, los textos escritos sobre él y el
tamaño de imagen, el aspecto de su barra de color y si se muestra, su barra de escala (posición, longitud, color) y su
paleta, invertida o no.  Seleccione otro mapa y <m>Procesar ▸ Pegar diseño de imagen</m>: toma ese diseño; sus datos, su
escala Z y su zoom siguen siendo suyos.</p>
<h3>Gráficos: Copiar / Pegar configuración de dibujo</h3>
<p><m>Procesar ▸ Curvas ▸ Copiar configuración de dibujo</m> (en la lista del botón Configuración de dibujo de curvas)
toma todo el aspecto del gráfico en el que se hizo clic por última vez: los colores; curva por curva, las líneas, los
símbolos, los nombres y los desplazamientos; las fuentes y los tamaños, los títulos de los ejes, las unidades y las
escalas, la cuadrícula, la leyenda y su orden, la etiqueta del panel, los textos y las flechas, el tamaño del gráfico.
Haga clic en otro gráfico y <m>Procesar ▸ Curvas ▸ Pegar configuración de dibujo</m>; sus curvas siguen siendo
suyas.</p>
<note>Lo que se escribe en la unidad de un eje (su rango y el paso de sus marcas, la unidad de sus números, los
desplazamientos, las barras de error constantes) solo se pega en un eje con la misma unidad: dI/dV en S (0 … 6 nS) pegado
en curvas normalizadas (u. a.) deja su rango en Y como estaba, mientras que se pega el rango en X (V en ambas).</note>
<tip>La copia permanece hasta la siguiente: péguela en tantos mapas o gráficos como quiera, p. ej. en todos los paneles de
una figura.</tip>
"""),
    'display.texts': (
        '16ed1db2e8',
        'Insertar textos',
        'Escriba etiquetas como (a) o nombres sobre un mapa y colóquelas con el ratón.',
        """
<p><m>Procesar ▸ Insertar textos</m> (cualquier mapa: imagen, rejilla o mapa de línea) lista los textos escritos sobre el
mapa.</p>
<ul>
<li><i>Añadir</i> escribe un texto nuevo (arriba a la izquierda del mapa: arrástrelo a su sitio); <i>Eliminar</i> elimina
el elegido.</li>
<li>Para cada texto: el texto mismo (<b>X₂</b> / <b>X²</b>: los caracteres elegidos como subíndice / superíndice, p. ej.
E<sub>F</sub>), su tamaño, color, negrita, cursiva, subrayado.</li>
<li>En el mapa: <b>arrastre</b> un texto con el ratón, haga <b>doble clic</b> en él para cambiarlo, haga clic en él y
pulse <k>Delete</k> para eliminarlo.</li>
</ul>
<p>El mapa sigue cada cambio; <i>Cancelar</i> lo restituye.  Los textos forman parte del diseño del mapa: se dibujan en las
copias y en las imágenes guardadas, se conservan en las sesiones y se copian con Copiar diseño de imagen.</p>
"""),
    'display.contours': (
        'a0534ef046',
        'Líneas de contorno',
        'Dibuje sobre un mapa las líneas de igual valor: niveles equiespaciados, cada cierto paso o los que usted escriba.',
        """
<p><m>Procesar ▸ Líneas de contorno</m> (también el botón situado justo a la izquierda de <i>2D FFT</i> en la barra de
herramientas de imagen; cualquier mapa: imagen, rejilla o mapa de línea) dibuja sobre el mapa sus <b>líneas de
contorno</b>, es decir, donde el mapa iguala un nivel: <i>Niveles</i> equiespaciados entre sus valores más bajo y más
alto (su número), cada cierto paso a partir de un nivel, o los niveles escritos (en la unidad mostrada); su color, ancho
y estilo (continuo, discontinuo, punteado); un <i>Suavizado</i> previo del mapa (gaussiano, en píxeles) para mapas
ruidosos.  La ventana lista cada nivel con la longitud total de sus líneas.  El mapa sigue cada cambio; <i>Cancelar</i>
lo restituye.  Las líneas forman parte del diseño del mapa: se dibujan en las copias y en las imágenes guardadas, y se
conservan en las sesiones.</p>
<how>
<p><b>Marching squares</b>: en cada celda de cuatro píxeles vecinos, el nivel cruza las aristas entre un píxel por encima
de él y otro por debajo, en el lugar que da la interpolación lineal; una celda cuyas esquinas diagonales están en lados
opuestos (una silla) se decide por la media de sus cuatro esquinas; las celdas con un valor ausente se omiten.  Un píxel
exactamente en el nivel cuenta como justo por encima de él (las líneas nunca se bifurcan).</p>
</how>
"""),
    'display.text-generator': (
        '843ab3f3f3',
        'Generador de texto',
        'Escriba los metadatos de una ventana (voltaje bias, corriente, tamaño, fecha, cualquier entrada de su archivo) como texto sobre su mapa o su gráfico, en el orden y con las etiquetas que usted elija.',
        """
<p><m>Procesar ▸ Generador de texto</m> (el botón junto a Insertar textos en la barra de herramientas de imagen, y en la
barra de herramientas de curvas) forma un texto con los metadatos de la ventana activa —una imagen, una película,
curvas, una espectroscopía en rejilla o en línea, un mapa de puerta o QPI— y lo escribe sobre la representación en la que
se hizo clic por última vez: su mapa o su gráfico de curvas.  P. ej.
<i>V<sub>s</sub> = 500 mV, I<sub>t</sub> = 100 pA, T = 4.3 K</i>.</p>
<h3>Cómo se forma el texto</h3>
<ol>
<li><b>Marque</b> los metadatos de la izquierda (<i>Buscar</i> encuentra un campo por su nombre o por su valor).  Cada
campo marcado va al final del texto: el texto sigue el <b>orden en que usted los marca</b>.  A la derecha, arrastre un
campo (o use <i>Arriba</i> / <i>Abajo</i>) para ponerlo en otro lugar; <i>Eliminar</i> / <i>Limpiar</i> dejan campos
fuera.</li>
<li><b>Etiqueta</b>: el nombre que se escribe antes del valor del campo elegido; el suyo propio si lo desea.  <b>X₂</b>
baja las letras elegidas (un subíndice, V<sub>s</sub> para el voltaje bias de la muestra, I<sub>t</sub> para la corriente
de túnel), <b>X²</b> las sube (un superíndice); B, I, U: negrita, cursiva, subrayado; Ω: letras griegas y símbolos.  Una
etiqueta vacía escribe solo el valor; <i>Predeterminado</i> devuelve la etiqueta inicial.</li>
<li><b>Separador</b> entre dos campos (una coma al principio; punto y coma, espacio, barra vertical, barra oblicua,
<i>Nueva línea</i> —un campo por línea— o su propio texto), lo que va <b>entre una etiqueta y su valor</b> (=, dos puntos,
un espacio o nada), las <b>cifras</b> significativas de los números, el <b>tamaño</b> del texto.  La vista previa muestra
el texto tal como se escribirá.</li>
<li><i>Escribir en el mapa</i> / <i>Escribir en el gráfico</i>: el texto arriba a la izquierda; en un mapa, un texto de
[[display.texts]] (blanco); en un gráfico, un texto de su configuración de dibujo (del color de los títulos de los
ejes).  Arrástrelo a su sitio, haga doble clic en él para cambiarlo, haga clic en él y pulse <k>Delete</k> para eliminarlo.
<i>Copiar</i> pone el texto en el portapapeles (con sus subíndices y superíndices, para los programas que los
conservan).</li>
</ol>
<p>Los metadatos, en tres grupos:</p>
<ul>
<li><b>Medición</b>: lo que puede tener cualquier ventana, obtenido de sus datos sea cual sea el formato de archivo: el
punto de consigna (voltaje bias, corriente, resistencia de túnel R = |V/I|, conductancia, G/G₀), el lock-in (modulación,
frecuencia), la ganancia del amplificador de corriente, la temperatura, el campo magnético, el voltaje de puerta, la fecha
y la hora, el nombre de la ventana, el archivo, la carpeta, el formato, el contenido, el canal, el tamaño del escaneo, los
píxeles, el ángulo de escaneo, el centro del marco, el barrido (señal, rango, puntos, paso), el número de espectros o de
curvas, la longitud de una línea, la posición de la punta, los fotogramas de una película, el procesamiento aplicado, el
comentario.</li>
<li><b>General</b>: cada entrada de Metadatos ▸ General de la ventana.</li>
<li><b>Cabecera del archivo</b>: cada entrada de la cabecera de su archivo; un número cuya unidad indica su nombre
(<i>Bias (V)</i>) se escribe con el prefijo de su tamaño (500 mV).</li>
</ul>
<p>Un campo que la ventana no tiene aparece atenuado y queda fuera de su texto: una misma elección sirve para todos los
tipos de ventana.  La elección —los campos, su orden, sus etiquetas, el separador, las cifras, el tamaño— se
<b>conserva</b> para el próximo inicio del programa y se guarda con las sesiones (al cargar una sesión se recupera su
elección).</p>
"""),
    'display.scale-bar': (
        '589b6a3948',
        'Barra de escala',
        'La barra con su longitud en imágenes y mapas: mostrar, ocultar, colocar, longitud, color y diseño.',
        """
<p>Toda imagen y todo mapa muestra una <b>barra de escala</b> blanca abajo a la izquierda: una línea con su longitud
escrita encima, p. ej. <i>2.8 nm</i> (el 20 % del ancho de la imagen, redondeado a dos cifras), en la unidad del eje X:
una longitud, una longitud recíproca en una 2D FFT (<i>1.3 1/Å</i>), un voltaje en una imagen formada por curvas,
píxeles en una imagen sin tamaño.  Mide la muestra cuando se hace zoom en la imagen.</p>
<ul>
<li><m>Procesar ▸ Mostrar barra de escala</m> (“S” azul) la oculta o la muestra.</li>
<li><m>Procesar ▸ Editar barra de escala</m> (“S” amarilla, en la lista del mismo botón): las flechas exteriores colocan
la barra en una esquina, el círculo en el centro, las flechas interiores la mueven un paso;
<i>Usar color predeterminado</i> (blanco) o <i>Cambiar color</i>; <i>La escala mide</i>: <i>Porcentaje</i> del eje X o una
<i>Longitud</i> (p. ej. en nm); su <b>diseño</b> (más abajo).</li>
</ul>
<h3>Diseños</h3>
<p>La galería <i>Diseño</i> de Editar barra de escala muestra las formas en que se dibujan las barras de escala en las
figuras de microscopía y de SPM: haga clic en una; el diseño elegido se enmarca en azul, con una ✓:</p>
<table cellspacing="0" cellpadding="3">
<tr><td><b>Línea</b> (predeterminado)</td><td>una barra simple con su longitud encima: la más habitual en los artículos de
STM / AFM</td></tr>
<tr><td><b>Etiqueta debajo</b>, <b>Etiqueta a la derecha</b>, <b>Etiqueta a la izquierda</b></td><td>la longitud bajo la
barra o a su lado (compacto, para una esquina)</td></tr>
<tr><td><b>Fina</b>, <b>Redondeada</b></td><td>una línea fina y una etiqueta pequeña para paneles pequeños; una barra
gruesa de extremos redondos</td></tr>
<tr><td><b>Con remates</b>, <b>Flechas</b></td><td>una línea de cota |—| o una flecha doble ←→: los dos extremos de la
longitud quedan marcados</td></tr>
<tr><td><b>Regla</b></td><td>marcas bajo la barra cada cuarto de ella (el aspecto anterior de YiSPM)</td></tr>
<tr><td><b>Discontinua</b>, <b>Punteada</b>, <b>En trozos</b></td><td>una línea discontinua, una línea punteada, una barra
gruesa en tres trozos —los huecos transparentes—; un guion, un punto o un trozo en cada extremo, de modo que la longitud
sigue marcada</td></tr>
<tr><td><b>Barra en negrita</b>, <b>Etiqueta grande</b></td><td>una barra gruesa, con su longitud en negrita y sin serifas
—las revistas piden Arial / Helvetica en las figuras—, o 1.5 × mayor para diapositivas y pósteres</td></tr>
<tr><td><b>Sobre recuadro</b>, <b>Recuadro sólido</b>, <b>Con contorno</b></td><td>sobre un recuadro translúcido o
uno opaco, o bordeada del color contrastante: legible tanto en las partes claras como en las oscuras de una
imagen</td></tr>
<tr><td><b>Solo barra</b></td><td>sin etiqueta: indique su longitud en el pie de la figura</td></tr>
</table>
<p>Debajo de la galería, cada parte puede cambiarse por separado: <i>Barra</i> (línea, extremos redondos, remates,
flechas, regla, discontinua, punteada, en trozos), <i>Etiqueta</i> (encima, debajo, a la derecha, a la izquierda,
ninguna), <i>Espesor</i> y <i>Tamaño del texto</i> (× el del programa), <i>Fuente</i> (cualquier fuente del ordenador,
cada una mostrada con sus propias letras), <i>Negrita</i>, <i>Cursiva</i>, <i>Contorno</i>, <i>Recuadro de fondo</i> y su
<i>Opacidad del recuadro</i>.  Todo diseño abarca exactamente la longitud escrita: los extremos redondos, las puntas de
flecha, el primer y el último guion o punto quedan sobre sus extremos.  Una barra situada en una esquina permanece en
ella cuando cambia su diseño, y toda ella —etiqueta y recuadro incluidos— queda siempre dentro de la imagen.
<b>Establecer como predeterminado para imágenes nuevas</b> conserva el diseño para la barra de escala de las imágenes que
se abran a partir de entonces; <i>Predeterminado del programa</i> vuelve a la línea.  El recuadro y el contorno toman el
color que contrasta con el de la barra (negro para una barra clara).</p>
<p>Se dibuja en las copias y en las imágenes guardadas (como formas y texto vectoriales en las copias vectoriales), se
conserva en las sesiones y en los duplicados, y se dibuja en la vista 3D sobre el plano del punto más bajo de la
superficie, con su diseño.  <i>Mostrar la barra de escala de forma predeterminada</i>: [[files.representation]].</p>
<tip>Para una figura: una longitud redonda (1, 2, 5, 10 nm…: <i>La escala mide ▸ Longitud</i>), el mismo diseño en todos
los paneles (<i>Establecer como predeterminado para imágenes nuevas</i>) y un color que destaque sobre la paleta, o un
recuadro o un contorno cuando la imagen es a la vez clara y oscura.</tip>
"""),
    'display.3d': (
        '009cca547f',
        'Vista 3D y configuración 3D',
        'Una imagen dibujada como una superficie iluminada en la tarjeta gráfica — sombras, oclusión ambiental, curvas de nivel, ejes, barra de colores — y guardada como imagen, como animación giratoria o como archivo STL para la impresión 3D.',
        """
<p>Las imágenes se abren en la <b>vista superior</b> (2D).  <m>Procesar ▸ Vista 3D</m> (barra de herramientas de imagen: el
botón <i>2d / 3d</i>; un clic cambia a la otra vista) dibuja la imagen como una <b>superficie sólida iluminada</b>, con la
paleta y el contraste de la ventana como textura.  <m>Procesar ▸ Vista superior</m> vuelve atrás.</p>
<ul>
<li>Ratón: arrastre con el botón izquierdo para <b>rotar</b> (hacia los lados) e <b>inclinar</b> (hacia arriba y hacia
abajo), la rueda hace <b>zoom</b>, arrastre con el botón derecho para <b>mover</b> la imagen.</li>
<li>Se dibuja en la <b>tarjeta gráfica</b> (OpenGL 3.3), al ritmo de la pantalla y con bordes suaves; en un ordenador sin
ella (un escritorio remoto, una máquina virtual), con el renderizador propio del programa, con la misma configuración y
más despacio.</li>
</ul>
<h3>Configuración 3D</h3>
<p><m>Procesar ▸ Configuración 3D</m> muestra una <b>vista previa en vivo</b> — se gira, se amplía y se mueve con el ratón
como la vista — junto a la configuración en cinco pestañas; <i>Aspecto</i>, encima de ellas, da una luz y un fondo listos
en un clic (Default, Soft studio, Grazing light para los detalles finos, Glossy, Publication sobre blanco, Classic sin
sombras).</p>
<ul>
<li><i>Cámara</i>: la proyección (ortogonal, o en perspectiva con su <i>campo de visión</i>), la rotación y la
inclinación, las vistas <i>Arriba</i>, <i>Frente</i>, <i>Lateral</i> e <i>Isométrica</i>, las escalas Z y X-Y (escala Z
1: el rango de alturas es el 30 % del ancho), <i>Centrar y ajustar</i>.  Bajo la vista previa, la <b>exageración
vertical</b>: cuántas veces más alto se dibuja el relieve de lo que es (alturas y tamaños, ambos longitudes) — para el pie
de una figura.</li>
<li><i>Superficie</i>: colores e iluminación, solo iluminación (gris) o solo colores; la textura — los colores propios de
la imagen, <b>otra imagen abierta</b> (p. ej. un mapa de corriente o de dI/dV sobre la topografía) o un archivo de imagen;
las alturas dibujadas — su <b>rango completo</b> o <b>sin valores atípicos</b> (0.5 … 99.5 %: un pico o un cambio de
punta ya no aplana el resto), suavizadas, o sobre una malla <b>cúbica</b> más fina para las imágenes pequeñas (los datos
no se modifican); <b>curvas de nivel</b> y una <b>cuadrícula</b> cuadrada sobre la superficie, sus colores y su
grosor.</li>
<li><i>Iluminación</i>: de dónde viene la luz (o arrastre sobre la esfera) y su color; ambiente, difusa y <b>luz de
relleno</b> (una luz más débil desde el otro lado: las pendientes en sombra no quedan negras); <b>brillos</b> y su lustre;
<b>sombras proyectadas</b> y su suavidad (el tamaño de la luz); <b>oclusión ambiental</b> (los huecos, el pie de los
escalones y los espacios entre átomos reciben menos luz), su fuerza y su radio.</li>
<li><i>Escena</i>: un fondo liso o en <b>degradado</b>; la base (paredes hasta una base), su color y su grosor, la
superficie elevada sobre ella; los <b>ejes</b> — con marcas y valores redondos, o tres líneas con los tamaños —, la
información de amplitud, la <b>barra de colores</b> (la paleta y su rango), el tamaño de los textos.</li>
<li><i>Salida</i>: <b>suavizado de bordes</b> (bordes y líneas suaves); <b>Guardar imagen…</b> a cualquier tamaño, sobre
un fondo transparente en PNG y TIFF; <b>Guardar animación…</b>: una <b>animación giratoria</b> — la superficie da una vuelta
alrededor del eje vertical — en GIF animado, MP4 o AVI, para presentaciones; <b>Impresión 3D</b>: <i>Vista previa</i>
muestra el sólido tal como se imprimirá, <i>Guardar STL…</i> lo escribe (superficie, paredes y fondo; el lado mayor, de
100 mm).</li>
<li><i>Aceptar</i> muestra la imagen en 3D; <i>Aplicar</i> muestra la configuración en su ventana y deja abierta la
configuración; <i>Establecer como predeterminado</i> la conserva para todas las imágenes que se abran a partir de ahora;
<i>Restaurar</i> vuelve a la del programa.</li>
</ul>
<p>Edición ▸ Copiar y Guardar como ▸ PNG / TIFF / JPEG toman la imagen 3D (Guardar como: sobre un fondo transparente si
se elige); los formatos vectoriales y las matrices de datos siguen siendo los de la imagen.</p>
<how>
<p>La superficie es una malla de triángulos que pasa por las alturas (tarjeta gráfica) o las alturas muestreadas al menos
tan finamente como los píxeles de la pantalla con un <b>búfer de profundidad</b> (el renderizador del programa); en ambos
casos cada píxel se ilumina a partir de las pendientes de las alturas a la resolución completa de la imagen.  Con la
normal <b>n̂</b> ∝ (−∂<i>z</i>/∂<i>x</i>, −∂<i>z</i>/∂<i>y</i>, 1) (diferencias centrales de las alturas dibujadas),
<b>l̂</b> hacia la luz, <b>f̂</b> hacia la luz de relleno (desde el otro lado, a 60° de la vertical como mucho) y <b>ĥ</b> a
medio camino entre <b>l̂</b> y el ojo, cada color se ilumina en luz lineal (<i>c</i><sup>2.2</sup>):</p>
<formula>color′ = color · (k<sub>a</sub> V + k<sub>d</sub> S max(0, n̂·l̂) + k<sub>f</sub> V max(0, n̂·f̂)) /
(k<sub>a</sub> + k<sub>d</sub> + k<sub>f</sub>) + k<sub>s</sub> S max(0, n̂·ĥ)<sup>s</sup></formula>
<p>(<i>k</i><sub>a</sub>, <i>k</i><sub>d</sub>, <i>k</i><sub>f</sub>, <i>k</i><sub>s</sub>: Ambiente, Difusa, Luz de relleno,
Brillos; <i>s</i>: Lustre; todo multiplicado por el color de la luz).  <b>Oclusión ambiental</b>: en 8 direcciones, la
subida más pronunciada <i>t</i> hasta un punto dentro del radio oculta sin(atan <i>t</i>) del cielo; <i>V</i> = 1 − fuerza
× su media.  <b>Sombras</b>: a lo largo de cada rayo hacia la luz, un punto queda en sombra cuando un punto más cercano a la
luz se eleva por encima del rayo, <i>h</i>(<i>u</i>′) + <i>u</i>′ cot θ &gt; <i>h</i>(<i>u</i>) + <i>u</i> cot θ (θ: la
inclinación de la luz) — un máximo acumulado; para una luz de cierto tamaño <i>S</i> pasa de 1 a 0 a medida que la altura
del horizonte atraviesa el disco de la luz, de modo que las penumbras se ensanchan con la distancia a lo que las proyecta.
La oclusión y las sombras se calculan una vez por imagen, escala y luz.  Los datos no se modifican.</p>
</how>
"""),
    'display.curve-style': (
        'ccb9f0fc4d',
        'Configuración de dibujo de curvas (el aspecto de los gráficos)',
        'Colores, líneas, símbolos, barras de error, ejes, marcas, leyenda, textos y flechas, fuentes y el tamaño del gráfico en cm.',
        """
<p><m>Procesar ▸ Curvas ▸ Configuración de dibujo de curvas</m> (lápiz; también un <b>doble clic en un eje o en la
leyenda</b> —en ese eje, en la leyenda— o <b>en una curva</b>: en la pestaña <i>Curvas</i>, esa curva elegida) establece
el aspecto del gráfico en el que se hizo clic por última vez, en seis pestañas.  El gráfico muestra cada cambio al
instante; <i>Aceptar</i> lo conserva, <i>Cancelar</i> restituye el aspecto, <i>Aceptar para todos</i> lo da a todos los
gráficos, <i>Predeterminado</i> muestra el aspecto del programa.</p>
<h3>Color y configuración general</h3>
<p>Colores del fondo, del marco, de los títulos, de la cuadrícula y de los números — cada uno en <i>Auto</i> al principio: los
del programa, claros u oscuros según el tema (<i>Colores predeterminados</i>: todos en Auto de nuevo; <i>Colores de impresión</i>:
negro sobre blanco); líneas / círculos / líneas y círculos / barras (su <b>ancho</b>, en % del espaciado de los puntos: 100 % para barras que se tocan); el
<b>gráfico en cascada</b>: cada curva desplazada
respecto a la anterior en un paso a lo largo de X y / o de Y (escrito con su unidad, p. ej. <i>0.5 nA</i>), para espectros
apilados.  <b>Curvas coloreadas con una paleta</b>: cualquier paleta de la carpeta de paletas (como en
<i>Configuración de la paleta</i>), invertida o no: <i>un color por curva</i>, del extremo bajo al extremo alto de la
paleta en el orden de las curvas (p. ej. espectros a lo largo de una línea, de azul a rojo), o <i>cada punto coloreado
según su valor</i> (Y) entre el valor más bajo y el más alto de todas las curvas juntas, o de cada curva (la leyenda
muestra el color medio de la paleta).  <b>Colores usados</b>: solo una parte de la paleta, <i>desde</i> … <i>hasta</i> …
% de ella según la muestra su lista (p. ej. del 20 % al 80 %: se recorta una quinta parte de sus colores en cada extremo,
y se excluyen los demasiado oscuros o demasiado pálidos), y la tira contigua muestra los colores que toman las curvas
(invertidos después, si se ha elegido).  La leyenda, la lista de canales de la ventana y la lista de nombres de
<i>Cuadrícula, leyenda y etiqueta</i> muestran también los colores de la paleta; mientras tanto, el color de la pestaña
<i>Curvas</i> aparece atenuado y vuelve con <i>Off</i>.</p>
<h3>Curvas</h3>
<p>Para cada curva (<i>Igual para todas las curvas</i> copia la configuración salvo el color y el nombre): si se muestra,
color, estilo de línea, ancho, opacidad; <i>Recta</i>, <b>Spline</b> o <b>Escalones</b>; su <b>eje Y</b>: <i>Izquierda</i> o
<i>Derecha</i> (un segundo eje Y con su propia escala, p. ej. dI/dV junto a la corriente); <b>símbolos</b> (círculo,
cuadrado, triángulos, rombo…; tamaño; huecos) en cada n-ésimo punto; <b>barras de error</b>: ± un valor, ± un porcentaje,
± otra curva del gráfico (p. ej. una desviación estándar) o ± sus propios errores (la columna de error Y de un libro de datos:
[[windows.data-book]]), con remates; el <b>área bajo la curva rellena</b>;
desplazamientos en X y en Y; su propio <b>tipo de gráfico</b> (<i>Dibujada como</i>: como el gráfico, línea,
símbolos, línea + símbolos, barras, barras horizontales o una alfombra — una marca hacia arriba desde cada punto —, como
los usan los histogramas de un libro de datos: [[windows.data-book]]) y sus valores escritos en sus puntos
(<i>Escribir sus valores</i>).</p>
<h3>Configuración de escala y ejes</h3>
<p>Para cada eje: si se muestra, números, marcas, marcador de cero; su <b>título</b> (renombrado, HTML y los botones B, I,
U, X₂, X², Ω; <i>Restaurar original</i>); su <b>unidad</b>: el prefijo de sus números, al principio el que muestra el eje
(puede elegirse otro: nS en lugar de pS) y que se mantiene sea cual sea el rango elegido (un rango de 0.8 mV sigue en mV,
no en 800 µV) o, para unidades arbitrarias (escritas <i>a. u.</i>), ninguna o su propio texto; anchos de línea y de marcas,
longitud de las marcas, marcas secundarias, marcas hacia dentro / hacia fuera; notación y precisión (números <i>sin su signo</i>, p. ej. a
ambos lados de una pirámide de población); el rango
—<i>Max-Min</i>, <i>Auto</i> (valores redondos, que terminan en marcas) o <i>Usuario</i>—, lineal o <b>Log10</b>,
<b>invertido</b>; las marcas numeradas: <i>Automático</i>, <b>Primera marca + paso</b> (p. ej. 50 mV y luego cada 100 mV)
o <b>Posiciones personalizadas</b> (p. ej. <i>-300, -150, 0, 150, 300</i>).  Los valores se escriben en las unidades que
muestra el gráfico (p. ej. nS, mV), o con una unidad (<i>500 pS</i>).</p>
<p>Un gráfico elige el prefijo de los números de cada eje al abrirse (y con el rango <i>Auto</i>); al ampliar con zoom o
con un rango escrito aquí, se mantiene: para mostrar los valores en otra unidad, elíjala en <i>Unidad</i> (o recalibre las
curvas).</p>
<h3>Cuadrícula, leyenda y etiqueta</h3>
<p>Líneas de cuadrícula (verticales / horizontales, también en las marcas secundarias, estilo, ancho, opacidad); la
<b>leyenda</b>: si se muestra, esquina, tamaño del texto, marco, fondo, columnas, y sus <b>nombres y orden</b>: haga doble
clic en un nombre (o pulse <k>F2</k>) para editarlo en su sitio (B, I, U, X₂, X², Ω), arrastre una curva a su lugar o use
<i>Arriba</i>, <i>Abajo</i>, <i>Inverso</i>, <i>Ordenar A→Z</i>; una <b>etiqueta del panel</b> como <i>(a)</i>.  La leyenda
puede arrastrarse sobre el gráfico, o seleccionarse con un clic y moverse con las teclas de flecha (<k>Shift</k>: diez
píxeles cada vez); permanece allí hasta que aquí se elija otra esquina.</p>
<h3>Textos y flechas</h3>
<p><b>Textos</b> y <b>flechas</b> libres colocados en las unidades de los ejes (<i>Añadir texto</i>, <i>Añadir flecha</i>,
<i>Eliminar</i>); en el gráfico, arrastre un texto, o una flecha por su cabeza, su cola o su línea; haga doble clic en un
texto para editarlo.</p>
<h3>Fuentes, tamaño y configuración guardada</h3>
<p>La <b>fuente</b> de todos los textos, los tamaños de los números y de los títulos, los títulos en negrita, el margen;
el <b>tamaño del gráfico en cm</b> —de todo el gráfico o solo del área de trazado— de modo que Copiar y Guardar como den
exactamente ese tamaño con las fuentes a su tamaño real en puntos (p. ej. 8.5 cm para una columna de revista);
<b>Estilo de revista</b>; <b>Guardar… / Cargar…</b> como archivo <code>.yistyle</code>; <b>Establecer como predeterminado
para gráficos nuevos</b> / <i>Aspecto del programa para gráficos nuevos</i>.</p>
"""),
    'display.figures': (
        '26ab81393d',
        'Cómo hacer figuras para publicaciones',
        'Una receta para figuras coherentes y nítidas: tamaños en cm, estilo de revista, copias vectoriales, resolución.',
        """
<p>Las herramientas anteriores bastan para hacer figuras que pasen directamente a un artículo.  Una receta:</p>
<example title="Una figura de dos paneles: una topografía y sus espectros">
<ol>
<li><b>Gráfico</b>: Configuración de dibujo de curvas ▸ <i>Fuentes, tamaño y configuración guardada</i> ▸
<i>Estilo de revista</i>, tamaño 8.5 cm × 6 cm (una columna), <i>Tamaño de</i>: gráfico completo.  Cambie el nombre de los
ejes (p. ej. d<i>I</i>/d<i>V</i> (nS)) y los nombres de la leyenda, y añada la etiqueta de panel <i>(b)</i>.
<i>Guardar…</i> el aspecto como archivo <code>.yistyle</code> para reutilizarlo.</li>
<li><b>Mapa</b>: Configuración de dibujo de imagen ▸ <i>Estilo de revista</i>; <i>Tamaño de la imagen</i> 6 cm × 6 cm;
Insertar textos ▸ <i>(a)</i>; Editar barra de escala con una longitud redonda; el rango de color fijado en el control de la
escala Z.</li>
<li><b>Copiar</b>: <m>Edición ▸ Copiar metarchivo mejorado con escala</m> para cada uno (vectorial: el texto sigue siendo
editable y nítido), y <m>Edición ▸ Copiar barra de escala</m> para la barra de color del mapa (tan alta como la copia del
mapa: alinee sus bordes superiores).  O <m>Archivo ▸ Guardar como</m> ▸ PDF / SVG, o PNG / TIFF a 300–600 ppp.</li>
<li><b>El mismo aspecto en todas partes</b>: Copiar configuración de dibujo / Copiar diseño de imagen, y péguelo luego en
los demás paneles; o Aceptar para todos.</li>
</ol>
</example>
<tip>Fije el tamaño <i>antes</i> de copiar: las copias tienen exactamente el tamaño y los tamaños de fuente que usted eligió,
de modo que luego no hay que escalar nada (escalar una figura cambia sus tamaños de fuente).</tip>
<note>En un programa de presentaciones, un metarchivo mejorado pegado como imagen se desagrupa (una o dos veces) para
editar sus formas y su texto.</note>
"""),
    'display.latex': (
        '239093885a',
        'Matemáticas LaTeX en los textos',
        'Escriba $V_\\mathrm{bias}$, $\\Delta E$ o $10^{12}$ en títulos de ejes, leyendas, textos y etiquetas: se dibujan como impresos, con subíndices, superíndices, letras griegas y símbolos.',
        r"""
<p>Todo texto dibujado en un gráfico o un mapa — los títulos de los ejes ([[display.image-style]],
[[display.curve-style]]), el título de la barra de colores, los nombres de la leyenda, los textos y la etiqueta de panel
de un gráfico, los textos de un mapa ([[display.texts]], [[display.text-generator]]) — puede contener <b>matemáticas
LaTeX entre signos de dólar</b>.  Se dibujan como impresas: letras en cursiva (los números, los nombres de funciones y
las letras griegas mayúsculas en redonda), subíndices y superíndices, letras griegas y símbolos, espacios alrededor de
las relaciones y los operadores.  Siguen siendo texto, en la fuente del propio gráfico: las copias y las imágenes
guardadas (PNG, SVG, PDF, metarchivo mejorado) las conservan como texto.</p>
<p>El botón <b>$x$</b> junto a un campo de texto (después de B, I, U, X₂, X², Ω) pone las letras elegidas entre signos de
dólar; sin nada elegido: dos signos de dólar en el cursor, para lo que se escriba a continuación.  El campo conserva lo
escrito; el gráfico lo dibuja como impreso.</p>
<table cellpadding="4">
<tr><th>Escrito</th><th>Dibujado</th></tr>
<tr><td><code>$V_\mathrm{bias}$ (mV)</code></td><td><i>V</i><sub>bias</sub> (mV)</td></tr>
<tr><td><code>$dI/dV$ (a.u.)</code></td><td><i>dI</i>/<i>dV</i> (a.u.)</td></tr>
<tr><td><code>$2\Delta/k_\mathrm{B}T_c$</code></td><td>2Δ/<i>k</i><sub>B</sub><i>T</i><sub><i>c</i></sub></td></tr>
<tr><td><code>$n$ ($10^{12}$ cm$^{-2}$)</code></td><td><i>n</i> (10<sup>12</sup> cm<sup>−2</sup>)</td></tr>
<tr><td><code>$k_x$ ($\mathrm{\AA}^{-1}$)</code></td><td><i>k</i><sub><i>x</i></sub> (Å<sup>−1</sup>)</td></tr>
<tr><td><code>$E - E_\mathrm{F} \approx \pm 5$ meV</code></td><td><i>E</i> − <i>E</i><sub>F</sub> ≈ ±5 meV</td></tr>
<tr><td><code>$\sqrt{T/T_c}$</code></td><td>√(<i>T</i>/<i>T</i><sub><i>c</i></sub>)</td></tr>
</table>
<h3>Lo que se entiende</h3>
<ul>
<li><code>^</code>, <code>_</code>: el superíndice, el subíndice de un carácter o de un <code>{group}</code>.</li>
<li>Letras griegas <code>\alpha</code> … <code>\omega</code>, <code>\Gamma</code> … <code>\Omega</code>,
<code>\varepsilon</code>, <code>\varphi</code>.</li>
<li>Fuentes: <code>\mathrm{}</code> (redonda), <code>\text{}</code> (redonda, con los espacios), <code>\mathit{}</code>,
<code>\mathbf{}</code>, <code>\boldsymbol{}</code>.</li>
<li><code>\frac{a}{b}</code>, escrito a/b (entre paréntesis cuando una parte contiene un operador); <code>\sqrt{x}</code>,
<code>\sqrt[n]{x}</code>; acentos <code>\hat</code>, <code>\bar</code>, <code>\tilde</code>, <code>\vec</code>,
<code>\dot</code>, <code>\ddot</code>, <code>\overline</code>.</li>
<li>Nombres de funciones <code>\sin</code>, <code>\cos</code>, <code>\exp</code>, <code>\ln</code>, <code>\log</code>,
<code>\max</code>…; relaciones y operadores <code>\pm</code>, <code>\times</code>, <code>\cdot</code>, <code>\approx</code>,
<code>\sim</code>, <code>\propto</code>, <code>\leq</code>, <code>\geq</code>, <code>\neq</code>, <code>\to</code> y otras flechas;
símbolos <code>\infty</code>, <code>\partial</code>, <code>\nabla</code>, <code>\hbar</code>, <code>\AA</code>, <code>\circ</code>,
<code>\langle</code>, <code>\rangle</code>, <code>\sum</code>, <code>\int</code>.</li>
<li>Espacios <code>\,</code>, <code>\;</code>, <code>\quad</code>; <code>\left</code> y <code>\right</code> se omiten.</li>
</ul>
<note>Una fracción se escribe en una línea, y un subíndice y un superíndice de una letra uno al lado del otro: los gráficos
dibujan texto, no fórmulas compuestas.  Un comando que no se entiende se escribe tal como se tecleó, para que se vea.
<code>\$</code> escribe un signo de dólar; un signo de dólar sin su pareja se queda como se escribió.</note>
"""),
}
