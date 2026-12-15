# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Spanish (Español): the pages of :mod:`yispm.gui.manual.ch_analysis`.
Each page: (the fingerprint of the English page, title, summary, body) — see
:mod:`yispm.gui.manual.translation`."""

PAGES = {
    'analysis': (
        'ff0933e063',
        'Análisis de imágenes',
        'Números a partir de imágenes: valores bajo el ratón y entre dos puntos, extremos, rugosidad, huecos y colinas, granos, terrazas y alturas de escalón, curvatura, correlaciones.',
        """
<p>Estas herramientas miden una imagen en lugar de cambiarla (Terrazas y altura de escalón también puede nivelarla).  Toman la
imagen <b>tal como se muestra</b>: nivélela primero (una inclinación falsea todas las estadísticas), y recuerde que el Z relativo
([[start.concepts]]) solo desplaza el cero de las alturas.</p>
"""),
    'analysis.readout': (
        '8f160878fa',
        'Lectura de datos y medir datos',
        'Los valores del punto de datos bajo el ratón, y de dos puntos arrastrados sobre un mapa con sus diferencias, distancia o pendiente — sobre cualquier mapa.',
        """
<p>Dos herramientas de la barra de herramientas de imagen que funcionan sobre <b>cualquier mapa</b>: una imagen (topografía, corriente, dI/dV…), el mapa de una espectroscopía en línea o
en rejilla, un mapa de puerta ([[advanced.gate]]), una pila QPI o de imágenes de puerta y su dispersión.</p>
<ul>
<li><m>Procesar ▸ Lectura de datos</m> (un mapa con una cruz y un recuadro de valores): mueva el ratón sobre un mapa — una <b>cruz</b> sobre el
punto de datos que está debajo y, a su lado, su <b>X, Y y valor</b> (un mapa de puerta: el voltaje bias, el voltaje de puerta del espectro — no
la posición de su fila cuando los voltajes de puerta no están equiespaciados — y el segundo eje de puerta).  En todos los mapas de la ventana;
al activarla, el puntero del ratón se sitúa en el centro del mapa (como para Zoom y Perfil; una imagen mostrada en 3D
vuelve a su vista superior); el botón de nuevo o <k>Esc</k> termina (como para Zoom y Perfil; con Zoom también activo, <k>Esc</k> termina primero el
zoom).  Se conserva con la ventana (copias, sesiones, ventanas creadas a partir de ella).</li>
<li><m>Procesar ▸ Medir datos</m> (dos puntos numerados): dos puntos <b>1</b> y <b>2</b> que se arrastran sobre el mapa en el que se hizo clic por último, cada uno
sujeto a un punto de datos al soltarlo.  La línea inferior de la ventana da sus valores, las diferencias <b>ΔX, ΔY y Δvalor</b>
y — con X e Y en una misma unidad (el marco de una imagen, el espacio q) — la <b>distancia</b> entre ellos y su dirección; si no, la
<b>pendiente ΔY/ΔX</b> (un mapa de puerta: <b>ΔBias/ΔGate</b>, un brazo de palanca, sea cual sea el eje a lo largo del cual está cada uno).  Comparte la línea inferior
con Medir y Medir dos puntos de las herramientas de curvas: una cada vez; el botón de nuevo termina.</li>
</ul>
<how>
<p><b>Datos usados</b>: el mapa tal como se muestra (procesamiento, canal y Z relativo incluidos).  La posición del ratón se
ajusta al punto de datos (píxel) que está debajo — sin interpolación: el valor leído es el valor guardado
<i>z</i><sub>i,j</sub> de ese píxel, y X, Y son los valores de los ejes en el <b>centro</b> del píxel.</p>
<p><b>Medir datos</b>, con los puntos 1 = (<i>x</i><sub>1</sub>, <i>y</i><sub>1</sub>, <i>z</i><sub>1</sub>) y 2 =
(<i>x</i><sub>2</sub>, <i>y</i><sub>2</sub>, <i>z</i><sub>2</sub>):</p>
<formula>ΔX = x<sub>2</sub> − x<sub>1</sub>, &nbsp; ΔY = y<sub>2</sub> − y<sub>1</sub>, &nbsp; Δvalor = z<sub>2</sub> −
z<sub>1</sub></formula>
<formula>X, Y en una misma unidad: d = √(ΔX² + ΔY²), &nbsp; ángulo = atan2(ΔY, ΔX) &nbsp;&nbsp;&nbsp; si no: pendiente = ΔY / ΔX</formula>
<p>(el ángulo en grados, en sentido antihorario desde +X; en un mapa de puerta la pendiente es ΔBias/ΔGate).</p>
</how>
"""),
    'analysis.lattice': (
        '048de66e34',
        'Red',
        'Una red artificial sobre la imagen — hexagonal, cuadrada, rectangular, panal de abeja… — arrastrada, redimensionada y girada sobre ella, para comparar sus átomos con una red.',
        """
<p><m>Procesar ▸ Red</m> (un hexágono de círculos verdes) dibuja una red 2D artificial sobre la
imagen de la ventana activa (una imagen o una película) y abre la ventana <b>Lattice</b> para configurarla.  La primera vez aparece una
red hexagonal en el centro de la imagen.</p>
<ul>
<li><b>Type</b>: <i>Hexagonal</i> (triangular), <i>Square</i>, <i>Rectangular</i>, <i>Centred rectangular</i>,
<i>Oblique</i> (dos vectores propios: cualquier red 2D), <i>Honeycomb</i> (grafeno, h-BN: dos sitios por celda) o
<i>Kagome</i> (tres).  <b>Material</b> fija a la vez el tipo y la constante de red de una superficie — Au(111), Ag(111),
Cu(111), Pt(111), Si(111)-(1×1) y (7×7), grafito (sus sitios β), grafeno, h-BN, MoS₂, WSe₂, NbSe₂, Bi₂Se₃,
Bi₂Te₃, Cu(100), NaCl(100), Si(100)-(2×1) — en una imagen cuyas X e Y son longitudes.</li>
<li><b>a</b> (|V1|, la constante de red), <b>b</b> (|V2|: rectangular, rectangular centrada, oblicua), el <b>ángulo
V1–V2</b> (oblicua), la <b>rotación</b> (la dirección de V1, en sentido antihorario desde +X) y el <b>centro</b> (un
sitio).  <i>Centrar en la imagen</i> la devuelve al centro.</li>
<li><b>Sobre la imagen</b>, mientras la ventana Lattice está abierta: arrastre la red por cualquiera de sus círculos, puntos o líneas (un
arrastre en otro lugar mueve la vista como de costumbre); el asa <b>blanca</b> la mueve, la <b>roja</b> (la punta de V1) fija
la constante de red y gira la red, la <b>azul</b> (la punta de V2) fija el segundo vector — su longitud
(rectangular), su longitud y dirección (oblicua), o, para las redes de lados iguales, la red como hace la
roja.  <k>Alt</k> + teclas de flecha mueven la red un píxel de la imagen (<k>Alt</k>+<k>Shift</k>: diez).</li>
<li><b>Buscar</b>: <i>Maximum</i> o <i>Minimum</i> — un asa soltada, o la red soltada, queda sujeta
al punto más alto o más bajo de la imagen dentro de la distancia elegida (p. ej. sobre un átomo), con precisión de una fracción de píxel.
Ponga el centro sobre un átomo y las asas roja y azul sobre otros dos: la red sigue entonces a los átomos de la
imagen.</li>
<li><b>Dibujar</b>: los sitios desde el centro a lo largo de cada vector o la <i>whole image</i>; círculos
(su diámetro en % de la distancia a los primeros vecinos: 100 %, tocándose), puntos, líneas (la malla de V1 y V2, los triángulos de una red
hexagonal; panal de abeja y kagome: los enlaces), la celda unidad, los vectores, las <i>Bragg rows</i> (una red creada
con Snap lattice: vea el consejo más abajo); el color y el ancho de las líneas; <i>Mostrar</i> oculta una red sin
eliminarla.</li>
<li><b>Varias redes</b> sobre una imagen (<i>Añadir</i>; p. ej. un sustrato y su capa superior, un moiré), cada una con su
color; <i>Eliminar</i> quita la elegida.</li>
</ul>
<p>La parte inferior de la ventana da la distancia a los primeros vecinos, el área de la celda unidad y la densidad de sitios.
Al cerrar la ventana, las redes permanecen sobre la imagen, sin sus asas; Red de nuevo las abre.  Se conservan
con la ventana (sesiones, copias de la ventana — sobre el mismo marco: no sobre un zoom ni otra calibración de la
imagen) y se dibujan en sus copias e imágenes guardadas (Edición ▸ Copiar, Copiar metarchivo mejorado, Guardar como), como su barra de escala
y sus textos; sus asas no.  Corregir la distorsión de la imagen con la red no se hace (todavía).</p>
<tip>Una red medida sobre la propia imagen: en la ventana [[process.fft|FFT 2D]] elija <i>Snap lattice</i> y dibuje
alrededor de dos o tres picos de Bragg — la ventana que abre tiene la red de esos picos, con su constante y su rotación
medidas, lista para moverla aquí sobre los átomos.  Esa red conserva sus picos de Bragg: <b>Bragg rows</b> dibuja las
filas de átomos de cada uno en el color de su círculo en la FFT (perpendiculares al pico, separadas su periodo λ), y la
ventana indica cada color con su λ; las filas siguen a la red cuando se mueve, se redimensiona o se gira.</tip>
<how>
<p>Con V1 = a (cos θ, sin θ) y V2 = b (cos(θ + γ), sin(θ + γ)) — b = a y γ = 60° (hexagonal, panal de abeja, kagome)
o 90° (cuadrada), γ = 90° (rectangular, rectangular centrada) —, los sitios son</p>
<formula>r = C + (i + u) V1 + (j + v) V2</formula>
<p>para las celdas i, j y los sitios (u, v) de una celda: (0, 0); la rectangular centrada también (½, ½); el panal de abeja (0, 0) y
(⅓, ⅓); kagome (0, 0), (½, 0) y (0, ½).  La distancia a los primeros vecinos es a (hexagonal, cuadrada), a/√3
(panal de abeja), a/2 (kagome); la densidad es el número de sitios de una celda entre |V1 × V2|.  <b>Bragg rows</b>:
un pico guardado como (h, k) es el vector de onda <b>k</b> = h V1* + k V2* (V<sub>i</sub>* · V<sub>j</sub> = 1 si i = j,
si no 0), y sus filas son las rectas <b>k</b> · (r − C) = n para todo entero n, separadas 1/|<b>k</b>|.
<b>Buscar</b>: el punto de datos más alto (más bajo)
dentro de la distancia elegida, y luego una parábola a través de él y de sus dos vecinos a lo largo de las filas y a lo largo de las
columnas da la posición de la cima con precisión de una fracción de píxel.</p>
</how>
"""),
    'analysis.extremes': (
        'deed9bb0f5',
        'Buscar máximo y mínimo',
        'El valor más alto y el más bajo dentro de un área que usted arrastra, y dónde están.',
        """
<p><m>Procesar ▸ Buscar máximo y mínimo</m> (un ▲ verde y un ▼ rojo): arrastre un área sobre la imagen — sus valores <b>más alto</b>
(▲ verde) y <b>más bajo</b> (▼ rojo) quedan marcados y se dan en la barra de estado con su posición y su
diferencia.  Arrastre otra área para volver a medir; <k>Esc</k>, un clic derecho o el botón de nuevo termina.</p>
<how>
<p><b>Datos usados</b>: la imagen tal como se muestra, los píxeles <i>A</i> cuyos centros están dentro del área arrastrada (los píxeles
sin datos quedan fuera).</p>
<p><b>Cálculo</b>: una búsqueda exacta, sin interpolación ni ajuste:</p>
<formula>z<sub>max</sub> = max<sub>(i,j) ∈ A</sub> z<sub>i,j</sub>, &nbsp;&nbsp; z<sub>min</sub> = min<sub>(i,j) ∈ A</sub>
z<sub>i,j</sub>, &nbsp;&nbsp; diferencia = z<sub>max</sub> − z<sub>min</sub></formula>
<p><b>Resultado</b>: los dos valores, la X y la Y de los centros de sus píxeles y la diferencia, en la unidad de la imagen.</p>
</how>
<example title="La altura de un adátomo">
<p>Arrastre un área alrededor del adátomo y de un poco de la superficie plana: la diferencia entre el máximo y el mínimo es
su altura aparente (en una imagen nivelada).</p>
</example>
"""),
    'analysis.roughness': (
        '36f5f1d61f',
        'Análisis de rugosidad',
        'Rugosidad RMS, rugosidad media, asimetría, curtosis, el área de la superficie y el histograma de alturas.',
        """
<p><m>Procesar ▸ Análisis de rugosidad</m> (una montaña verde) da las estadísticas de las alturas tal como se muestran: rugosidad RMS,
mínimo, máximo, pico a pico, rugosidad media (Ra), altura media, asimetría, curtosis, desplazamiento del plano, la
<i>superficie alisada</i> (el área propia de la superficie) y el <b>histograma</b> en <i>Número de intervalos</i>.  <i>Unidades
de altura</i>; <i>Límites</i>: Auto o Customize (solo las alturas entre Min y Max); <i>Copiar al portapapeles</i> (los números
y el histograma); <i>Aplicar</i>.</p>
<how>
<p><b>Datos usados</b>: las alturas <i>z</i><sub>i,j</sub> de la imagen tal como se muestra, los <i>N</i> píxeles con datos (con
<i>Límites ▸ Customize</i>: solo aquellos con Min ≤ <i>z</i> ≤ Max).  Con <i>z̄</i> = (1/<i>N</i>) Σ <i>z</i> su media
(<i>Altura media</i>):</p>
<table cellspacing="0" cellpadding="3">
<tr><td><b>Rugosidad RMS</b> (Rq)</td><td>√( (1/N) Σ (z − z̄)² ) — la desviación estándar de las alturas</td></tr>
<tr><td><b>Rugosidad media</b> (Ra)</td><td>(1/N) Σ |z − z̄|</td></tr>
<tr><td><b>Asimetría</b></td><td>(1/N) Σ (z − z̄)³ / Rq³ — &gt; 0: unos pocos picos altos; &lt; 0: unos pocos huecos profundos</td></tr>
<tr><td><b>Curtosis</b></td><td>(1/N) Σ (z − z̄)⁴ / Rq⁴ — 3 para una distribución normal (gaussiana); mayor: picos o
huecos agudos</td></tr>
<tr><td><b>Mínimo, máximo, pico a pico</b></td><td>min <i>z</i>, max <i>z</i>, max − min</td></tr>
<tr><td><b>Histograma</b></td><td>el número de alturas en cada una de las <i>Número de intervalos</i> clases iguales entre los
límites (altura más baja y más alta para Auto)</td></tr>
</table>
<p><b>Superficie alisada</b> (solo alturas en una unidad de longitud): cada celda de cuatro centros de píxel vecinos se corta en dos
triángulos cuyas áreas son la mitad de los productos vectoriales de sus aristas,</p>
<formula>A<sub>△</sub> = ½ √( (Δz<sub>x</sub>·Δy)² + (Δz<sub>y</sub>·Δx)² + (Δx·Δy)² )</formula>
<p>con Δ<i>z</i><sub>x</sub>, Δ<i>z</i><sub>y</sub> las diferencias de altura a lo largo de las aristas X e Y del triángulo (primer
triángulo: <i>z</i><sub>i+1,j</sub> − <i>z</i><sub>i,j</sub> y <i>z</i><sub>i,j+1</sub> − <i>z</i><sub>i,j</sub>; segundo:
desde la esquina opuesta).  La suma sobre las celdas (las celdas con un píxel sin datos se sustituyen por la celda media) se escala
de las (<i>N</i><sub>x</sub> − 1)(<i>N</i><sub>y</sub> − 1) celdas a todo el marco, × <i>N</i><sub>x</sub><i>N</i><sub>y</sub>
/ ((<i>N</i><sub>x</sub> − 1)(<i>N</i><sub>y</sub> − 1)), y se compara con el área proyectada
<i>N</i><sub>x</sub><i>N</i><sub>y</sub>Δ<i>x</i>Δ<i>y</i>.</p>
</how>
<note>La rugosidad depende del tamaño del escaneo y del número de píxeles (una superficie es más rugosa a escalas grandes y la
resolución limita lo que se ve).  Compare imágenes del mismo tamaño y número de píxeles; para la dependencia con la escala, use la densidad
espectral de potencia ([[process.fft]]).</note>
"""),
    'analysis.flooding': (
        'fcc6d88543',
        'Inundación',
        'Los huecos, colinas o intervalos de alturas de una imagen: su número, áreas, volúmenes, perímetros, histogramas y dimensión fractal.',
        """
<p><m>Procesar ▸ Inundación</m> (puntos negros; la ventana permanece abierta) inunda las alturas tal como se muestran hasta <i>Max. Height</i>:</p>
<ul>
<li><i>Find Holes</i>: las regiones por debajo; <i>Find Hills</i>: por encima; <i>Find Intervals</i>: entre <i>Min. Height</i>
y <i>Max. Height</i>.</li>
<li><i>Min. Size</i> (un píxel al principio), <i>Ignore borders</i> (las regiones que tocan el borde quedan fuera), <i>Include hills in
holes</i> (lo que una región encierra le pertenece), <i>View centers</i>, <i>View perimeters</i>.</li>
<li><i>Aplicar</i> rellena la imagen <i>Flooded</i> y la <i>Información</i>: el número de regiones, la distancia a los primeros vecinos
(entre centros), su área, volumen y perímetro, el cociente área / perímetro y el índice de portancia (la fracción de la
imagen cubierta).</li>
<li><i>Volume / Perimeter / Maximum Height / Average Height / Area Histogram</i> y <i>Análisis fractal</i> se abren como
curvas; <i>Copiar datos al portapapeles</i> / <i>Mostrar todos los huecos</i> dan la tabla; <i>Crear mapa de centros</i>, una imagen de sus
centros; <i>Crear ventana</i>, la imagen inundada.</li>
</ul>
<how>
<p><b>Datos usados</b>: las alturas <i>z</i><sub>i,j</sub> de la imagen tal como se muestra y el nivel <i>L</i> = <i>Max.
Height</i> (y <i>L</i><sub>0</sub> = <i>Min. Height</i> para los intervalos).</p>
<p><b>Marcado</b> y <b>profundidad</b> <i>d</i> de cada píxel marcado:</p>
<formula>huecos: z &lt; L, d = L − z; &nbsp;&nbsp; colinas: z &gt; L, d = z − L; &nbsp;&nbsp; intervalos: L<sub>0</sub> ≤ z ≤ L,
d = z − L<sub>0</sub></formula>
<p>Los píxeles marcados se agrupan en <b>regiones conexas</b> (vecinos a lo largo de X y de Y).  <i>Include hills in holes</i>
añade las partes no marcadas que una región encierra (que no tocan el borde de la imagen).  Las regiones con área &lt; <i>Min. Size</i>
quedan fuera, y con <i>Ignore borders</i> las que tocan el borde.</p>
<p><b>Cada región R</b> (<i>n</i><sub>R</sub> píxeles, área de píxel <i>a</i> = Δ<i>x</i>Δ<i>y</i>):</p>
<formula>área A = n<sub>R</sub> · a, &nbsp;&nbsp; volumen V = a · Σ<sub>R</sub> d, &nbsp;&nbsp; altura máxima = max<sub>R</sub>
d, &nbsp;&nbsp; altura media = V / A</formula>
<formula>centro = ( (1/n<sub>R</sub>) Σ<sub>R</sub> x<sub>i</sub>, &nbsp; (1/n<sub>R</sub>) Σ<sub>R</sub> y<sub>j</sub> )</formula>
<p><b>Perímetro</b> P: el número de aristas de píxel entre la región y el resto, las que cruzan X contadas con longitud Δ<i>y</i>
y las que cruzan Y con longitud Δ<i>x</i>.  <b>Distancia a los primeros vecinos</b>: la media sobre las regiones de la distancia de su
centro al centro más cercano de otra región.  <b>Índice de portancia</b>: Σ <i>A</i> / (área de la imagen).</p>
<p><b>Análisis fractal</b>: la recta log₁₀ <i>P</i> = <i>c</i> + <i>s</i> log₁₀ <i>A</i> ajustada por mínimos cuadrados
a las regiones de más de 2 píxeles; a partir de <i>P</i> ∝ <i>A</i><sup>D/2</sup>, la dimensión fractal es <i>D</i> = 2<i>s</i>
(1 para contornos suaves, hacia 2 para contornos muy irregulares).</p>
</how>
"""),
    'analysis.grains': (
        'e564cbdcb3',
        'Análisis de granos',
        'Partículas, islas o huecos marcados por un nivel, los que se tocan separados, cada uno medido; cobertura, densidad y estadísticas.',
        """
<p><m>Procesar ▸ Análisis de granos</m> (granos de colores; la ventana permanece abierta) marca los <b>granos</b> — <i>Hills</i> por encima del
<i>Nivel</i> (partículas, islas, cúmulos) o <i>Holes</i> por debajo (fosas, islas de vacantes) — los cuenta y mide
cada uno.  El botón <i>Ayuda</i> de la ventana resume los pasos.</p>
<ol>
<li><b>Nivele primero la imagen</b>, para que el fondo entre los granos sea plano.</li>
<li>Elija Hills o Holes y el <i>Nivel</i> (<i>Otsu</i> propone uno), <i>Aplicar</i>: los granos se tiñen.</li>
<li><i>Separar granos en contacto</i> corta los granos que se tocan a lo largo de los valles entre sus cimas (cimas separadas al menos
<i>Distancia entre cimas</i> píxeles).  Los huecos dentro de los granos se rellenan.</li>
<li>Limpieza: <i>Área mínima</i> (motas de ruido), granos que tocan el borde de la imagen (su tamaño es erróneo), <i>Conservar</i>
solo un rango de cualquier magnitud.  <i>Usar la máscara de la imagen</i> toma las partes de una máscara como granos ([[process.mask]]).</li>
<li>Lea el <b>resumen</b>: número, cobertura, densidad, media ± desviación estándar del área, del diámetro equivalente, de la altura y del
volumen.  <b>Haga clic en un grano</b> para ver sus valores; <i>Mostrar tabla</i> / <i>Copiar tabla</i> enumera todos los granos; <i>Histograma</i>
de la magnitud elegida; <i>Establecer como máscara</i> da los granos a la imagen como su máscara; <i>Crear ventana</i> abre los
valores dentro de los granos y sus números como imagen.</li>
</ol>
<how>
<p><b>Datos usados</b>: las alturas <i>z</i><sub>i,j</sub> de la imagen tal como se muestra y el nivel <i>L</i> (escrito, o el
nivel de Otsu — la división del histograma que maximiza la varianza entre los dos grupos, vea
[[process.mask]]).</p>
<p><b>Marcado</b>: las colinas son los píxeles con <i>z</i> &gt; <i>L</i>, los huecos aquellos con <i>z</i> &lt; <i>L</i>; los huecos
dentro de un grano se rellenan; las partes conexas (vecinos a lo largo de X y de Y) son los granos; los de menos de <i>Área mínima</i>
píxeles se descartan.</p>
<p><b>Separación</b> (una <b>segmentación watershed</b>): las alturas se suavizan con una gaussiana de σ = 1 píxel; las <b>cimas</b> son
los píxeles marcados iguales al máximo de los (2<i>D</i> + 1) × (2<i>D</i> + 1) píxeles que los rodean (<i>D</i> = <i>Distancia entre
cimas</i>); a partir de estas semillas los granos crecen cuesta abajo, los niveles más bajos al final, de modo que los granos que se tocan se encuentran — y se
cortan — a lo largo de los valles entre sus cimas.</p>
<p><b>Cada grano G</b> (<i>n</i><sub>G</sub> píxeles, área de píxel <i>a</i> = Δ<i>x</i>Δ<i>y</i>; para los huecos lea <i>L</i> −
<i>z</i> en lugar de <i>z</i> − <i>L</i>):</p>
<formula>A = n<sub>G</sub> a, &nbsp;&nbsp; D<sub>eq</sub> = 2√(A/π), &nbsp;&nbsp; altura = max<sub>G</sub> z − L, &nbsp;&nbsp; V = a ·
Σ<sub>G</sub> max(z − L, 0)</formula>
<p>con el valor medio, el más alto y el más bajo, el centro (<i>x̄</i>, <i>ȳ</i>) (media de los centros de píxel) y la longitud del
contorno (aristas de píxel hacia el exterior, como en [[analysis.flooding]]).  La <b>forma</b> es la elipse con los mismos segundos
momentos:</p>
<formula>s<sub>xx</sub> = ⟨(x − x̄)²⟩ + Δx²/12, &nbsp; s<sub>yy</sub> = ⟨(y − ȳ)²⟩ + Δy²/12, &nbsp; s<sub>xy</sub> = ⟨(x −
x̄)(y − ȳ)⟩</formula>
<formula>λ<sub>±</sub> = (s<sub>xx</sub> + s<sub>yy</sub>)/2 ± √( ((s<sub>xx</sub> − s<sub>yy</sub>)/2)² + s<sub>xy</sub>² ), &nbsp;&nbsp;
mayor = 4√λ<sub>+</sub>, &nbsp; menor = 4√λ<sub>−</sub>, &nbsp; θ = ½ atan2(2s<sub>xy</sub>, s<sub>xx</sub> − s<sub>yy</sub>)</formula>
<p>(los ejes completos; Δ²/12 es la dispersión propia de un píxel; θ es el ángulo del eje mayor respecto a X, en sentido antihorario).  Un
disco uniforme de diámetro <i>D</i> da mayor = menor = <i>D</i>.</p>
<p><b>Resumen</b>: cobertura = Σ<i>A</i> / área de la imagen; densidad = número / área de la imagen; para cada magnitud, la media y la
desviación estándar sobre los granos (con <i>n</i> − 1), la más baja y la más alta.</p>
</how>
<tip>Un grano debe abarcar varios píxeles para medirse bien; en los granos pequeños domina el tamaño del píxel.</tip>
"""),
    'analysis.terraces': (
        'ab67390702',
        'Terrazas y altura de escalón',
        'Cortar una superficie escalonada en terrazas, ajustar un fondo común a todas, medir la altura de escalón con su incertidumbre y nivelar la imagen.',
        """
<p><m>Procesar ▸ Terrazas y altura de escalón</m> (una escalera) corta la imagen en sus <b>terrazas</b> planas a lo largo de los bordes
de escalón, ajusta <b>un fondo</b> común a todas ellas (la inclinación, la curvatura del escáner) con una altura para cada terraza,
y mide la <b>altura de escalón</b>.  El botón <i>Ayuda</i> de la ventana resume los pasos.</p>
<ul>
<li><i>Terraces found</i>: cada terraza teñida con su color; los bordes y las piezas pequeñas, sin teñir.  <i>Umbral de borde</i>: cuán
pronunciada debe ser la pendiente de un píxel para contar como borde (más bajo: más bordes); <i>Ancho del borde</i> ensancha los bordes para que la pendiente de un
escalón quede fuera de las terrazas; <i>Área mínima</i> omite las piezas pequeñas.</li>
<li><i>Grado del fondo</i> 0 … 3: 1 para un plano inclinado, 2 o 3 cuando la curvatura del escáner curva la imagen.</li>
<li><i>Alturas</i>: <b>Common step height</b> — cada terraza, un número entero de una misma altura de escalón <b>h</b> (hallada a partir de las
terrazas, o a partir de una <i>Altura de escalón inicial</i>, p. ej. el escalón monoatómico del cristal); o <b>Independent heights</b>.</li>
<li>El resultado: <b>h ± su error estándar</b>, los niveles, el RMS residual y una tabla de las terrazas (área, nivel,
altura); las imágenes muestran las terrazas y la imagen sin el fondo.</li>
<li><i>Aceptar</i> nivela la imagen (cada terraza plana a su propia altura; Deshacer: <k>Ctrl+Z</k>), <i>Crear ventana</i> la abre en
una ventana nueva; <i>Copiar resultados</i>, <i>Histograma de alturas</i> (un pico en cada terraza).</li>
</ul>
<how>
<p><b>Datos usados</b>: las alturas <i>z</i><sub>i,j</sub> de la imagen tal como se muestra.</p>
<p><b>1. Bordes.</b>  La imagen menos su mejor plano se suaviza con una gaussiana de σ = 0.7 píxeles, y su pendiente local
es <i>s</i> = √((∂<i>z</i>/∂<i>x</i>)² + (∂<i>z</i>/∂<i>y</i>)²) por píxel (diferencias centrales).  Un píxel es un borde cuando</p>
<formula>s &gt; med s + T · 1.4826 · med | s − med s | &nbsp;&nbsp; (T = Umbral de borde)</formula>
<p>Los bordes se ensanchan en <i>Ancho del borde</i> píxeles (dilatación binaria); las regiones conexas restantes que tienen al menos
<i>Área mínima</i> píxeles son las terrazas <i>t</i> = 1 … <i>K</i> (la mayor primero).</p>
<p><b>2. Ajuste</b>, por mínimos cuadrados lineales sobre los píxeles de las terrazas (uno de cada <i>m</i> píxeles cuando hay más de
250 000), con <i>x</i>, <i>y</i> escaladas de −1 a 1 como en [[process.plane]]:</p>
<formula>Alturas independientes: z = Σ<sub>1 ≤ p+q ≤ d</sub> b<sub>pq</sub> x<sup>p</sup> y<sup>q</sup> + H<sub>t</sub></formula>
<formula>Altura de escalón común: z = Σ<sub>1 ≤ p+q ≤ d</sub> b<sub>pq</sub> x<sup>p</sup> y<sup>q</sup> + c<sub>0</sub> + n<sub>t</sub>
· h</formula>
<p>(<i>d</i> = <i>Grado del fondo</i>; <i>H</i><sub>t</sub> una constante libre por terraza; <i>n</i><sub>t</sub> un número entero
de escalones, la terraza más baja en 0).  Para la altura de escalón común, las alturas libres <i>H</i><sub>t</sub> (del
primer ajuste, relativas a la más baja) dan una primera <i>h</i>: el menor salto entre alturas ordenadas que sea mayor que ¼ del
mayor salto, refinado sobre 0.5 … 1.5 × ese valor hasta la <i>h</i> que minimiza Σ<sub>t</sub> <i>A</i><sub>t</sub>
(<i>H</i><sub>t</sub> − <i>h</i>·round(<i>H</i><sub>t</sub>/<i>h</i>))² (<i>A</i><sub>t</sub>: áreas de las terrazas); se conserva 2<i>h</i> o 3<i>h</i>
en su lugar si se ajusta igual de bien dentro de un factor 1.5 (la mitad o un tercio del escalón verdadero también se ajusta).  O <i>h</i> parte de la
<i>Altura de escalón inicial</i>.  Luego, repetidamente: <i>n</i><sub>t</sub> = round(<i>H</i><sub>t</sub>/<i>h</i>), y el
fondo, <i>c</i><sub>0</sub> y <i>h</i> se ajustan juntos, hasta que los <i>n</i><sub>t</sub> dejan de cambiar (20 veces
como máximo).</p>
<p><b>3. Incertidumbre</b>: la recta <i>H</i><sub>t</sub> = α + <i>h</i>′ <i>n</i><sub>t</sub> a través de las alturas
libres (un punto por terraza) da</p>
<formula>σ<sub>h</sub> = √( Σ<sub>t</sub> r<sub>t</sub>² / (K − 2) / Σ<sub>t</sub> (n<sub>t</sub> − n̄)² ), &nbsp;&nbsp;
r<sub>t</sub> = H<sub>t</sub> − α − h′ n<sub>t</sub></formula>
<p>(al menos tres terrazas en dos niveles).  RMS residual = √⟨(<i>z</i> − modelo)²⟩ sobre los píxeles ajustados.</p>
<p><b>Resultado</b>: <i>h</i> ± σ<sub>h</sub>, el nivel y la altura de cada terraza; Aceptar resta el fondo
Σ <i>b</i><sub>pq</sub><i>x</i><sup>p</sup><i>y</i><sup>q</sup> + <i>c</i><sub>0</sub> de cada píxel, de modo que cada terraza queda
plana a su altura <i>n</i><sub>t</sub><i>h</i>.</p>
</how>
<note>Corrija primero los saltos entre líneas de escaneo (Eliminar cicatrices, Aplanar): parecen bordes de escalón.  Una imagen sin escalones da una
terraza y ninguna altura de escalón.</note>
"""),
    'analysis.curvature': (
        'e33f91a4ff',
        'Curvatura',
        'Ajustar la imagen con una cúpula, una hondonada, una silla de montar o un cilindro: su centro, sus dos curvaturas principales y radios de curvatura, sus direcciones y los perfiles a lo largo de ellas.',
        """
<p><m>Procesar ▸ Curvatura</m> (curvas de nivel de una cúpula cruzadas por una línea roja y una azul) ajusta la imagen con una
<b>superficie cuádrica</b> y da sus dos <b>curvaturas principales</b> con sus <b>radios de curvatura</b>, sus
<b>direcciones</b> y su <b>centro</b>, el punto donde la superficie está nivelada.  La ventana permanece abierta junto a las demás;
su botón <i>Ayuda</i> resume los pasos.</p>
<ul>
<li><i>Píxeles ajustados</i>: todos los píxeles, o solo los que están <b>dentro</b> o <b>fuera</b> de la máscara de la imagen
([[process.mask]]): p. ej. la parte superior de una partícula, o el sustrato que la rodea.</li>
<li>Los resultados: el centro <b>x0, y0</b> (en los ejes de la imagen) y el valor de la superficie <b>z0</b> en él; las curvaturas
<b>κ1 ≤ κ2</b>, sus radios <b>R = 1/κ</b> y sus direcciones <b>φ1, φ2</b> (ángulo respecto al eje X, en sentido antihorario,
de −90° a 90°).  κ &gt; 0: la superficie se curva hacia arriba en esa dirección (una hondonada); κ &lt; 0: se curva hacia abajo (una cúpula); una
silla de montar tiene una de cada, un cilindro una κ = 0 (R = ∞).</li>
<li>La imagen muestra las dos direcciones a través del centro (rojo: κ1, azul: κ2) y el centro (una cruz, cuando está sobre la
imagen); el gráfico, los <b>perfiles</b> de la imagen a lo largo de ellas (continuos) y la superficie ajustada (discontinua).</li>
<li><i>Crear ventana</i> abre los dos perfiles (y, sin mostrarla, la superficie ajustada a lo largo de ellos) como curvas frente a la
distancia al centro; <i>Copiar resultados</i> copia los números y los coeficientes de la superficie.</li>
</ul>
<how>
<p><b>Datos usados</b>: los valores <i>z</i><sub>i,j</sub> de la imagen tal como está procesada (en unidades SI), en los centros de sus píxeles
(<i>x</i><sub>j</sub>, <i>y</i><sub>i</sub>) en los ejes de la imagen (fila 0 arriba) — los píxeles con valor, dentro o
fuera de la máscara si se pide; al menos seis.</p>
<p><b>Ajuste</b>: con <i>x</i>, <i>y</i> medidas desde el centro del marco, el ajuste lineal por mínimos cuadrados de</p>
<formula>z = a<sub>0</sub> + a<sub>1</sub> x + a<sub>2</sub> y + a<sub>3</sub> x² + a<sub>4</sub> x y + a<sub>5</sub> y²</formula>
<p>(calculado con <i>x</i>, <i>y</i> divididas por la mitad del lado mayor del marco y <i>z</i> centrada en su media y
dividida por su desviación estándar, y luego reescalado).  Sus segundas derivadas forman la matriz constante</p>
<formula>H = ( 2a<sub>3</sub> &nbsp; a<sub>4</sub> ; a<sub>4</sub> &nbsp; 2a<sub>5</sub> )</formula>
<p><b>Curvaturas</b>: los valores propios de <i>H</i>, κ<sub>1</sub> ≤ κ<sub>2</sub>, con sus vectores propios unitarios
<b>e</b><sub>1</sub>, <b>e</b><sub>2</sub> (perpendiculares); φ<sub>k</sub> = atan2(e<sub>k,y</sub>, e<sub>k,x</sub>), llevado
a (−90°, 90°]; R<sub>k</sub> = 1/κ<sub>k</sub>.  Una κ cuyo tamaño es inferior a 10<sup>−9</sup> de la dispersión de los valores
sobre la mitad del marco cuenta como 0 (sin curvatura: R = ∞).</p>
<p><b>Centro</b>: donde el gradiente (a<sub>1</sub> + 2a<sub>3</sub>x + a<sub>4</sub>y, a<sub>2</sub> + a<sub>4</sub>x +
2a<sub>5</sub>y) es cero, es decir <b>p</b> = −H<sup>−1</sup>(a<sub>1</sub>, a<sub>2</sub>), resuelto a lo largo de cada vector propio:</p>
<formula>p = Σ<sub>k</sub> t<sub>k</sub> e<sub>k</sub>, &nbsp;&nbsp; t<sub>k</sub> = −(e<sub>k</sub> · (a<sub>1</sub>, a<sub>2</sub>)) / κ<sub>k</sub> &nbsp; (t<sub>k</sub> = 0 cuando κ<sub>k</sub> = 0)</formula>
<p>de modo que, a lo largo de una dirección sin curvatura, el centro es el punto más cercano al centro del marco.  (x0, y0) = centro del
marco + <b>p</b>; z0 = la superficie ajustada allí.  En el centro el gradiente es cero, por lo que κ<sub>1</sub>, κ<sub>2</sub> son
exactamente las curvaturas principales de la superficie ajustada allí (en general κ = H/(1 + |∇z|²)<sup>3/2</sup>).</p>
<p><b>Perfiles</b>: a lo largo de la recta (x0, y0) + t <b>e</b><sub>k</sub>, cortada en los centros de píxel más externos, con puntos
separados aproximadamente un píxel (el menor de los dos tamaños de píxel); el valor de la imagen en cada punto por interpolación bilineal
entre los cuatro píxeles que lo rodean (ninguno junto a un píxel sin valor), y el valor de la superficie ajustada; abscisa
<i>t</i>, la distancia con signo al centro.  Una recta que no corta la imagen (centro muy fuera de ella) no da
perfil.</p>
<p><b>Unidades</b>: las curvaturas están en 1/longitud (mostradas con un prefijo adecuado al radio) y los radios son longitudes cuando
los valores de la imagen son alturas en la unidad de sus ejes (topografía); si no, κ está en unidad del valor por longitud² y no se da
radio.  Un mapa frente a dos magnitudes distintas (p. ej. voltaje bias y puerta) no tiene curvatura geométrica.</p>
</how>
<tip>Una inclinación no cambia las curvaturas (un plano no tiene ninguna) pero desplaza el centro: a lo largo de una dirección en la que la superficie
apenas se curva, el centro puede quedar muy fuera de la imagen.  Use la máscara para ajustar solo la característica (o solo su
entorno).</tip>
"""),
    'analysis.correlation': (
        '6091895db6',
        'Correlación',
        'La autocorrelación de una imagen (sus periodicidades, su longitud de correlación), la correlación cruzada de dos imágenes (su desplazamiento) y el histograma de intensidad de dos imágenes (¿van juntos sus valores?).',
        """
<ul>
<li><m>Procesar ▸ Correlación ▸ Autocorrelación</m>: la imagen correlacionada consigo misma frente al desplazamiento (ΔX, ΔY), como una
imagen con 0 en su centro — una red da una red de picos; una superficie desordenada, un solo pico cuya anchura es la
longitud de correlación.</li>
<li><m>Procesar ▸ Correlación ▸ Correlación cruzada</m>: la imagen correlacionada con otra imagen; la posición de su pico
es el <b>desplazamiento entre ellas</b> (p. ej. la deriva entre dos escaneos de la misma zona).</li>
<li><m>Procesar ▸ Correlación ▸ Histograma de intensidad</m>: los valores de la imagen (X) frente a los de otra imagen de la
<b>misma zona</b> (Y), píxel a píxel, como un histograma 2D — ¿un lugar brillante de un mapa va con un lugar brillante (u oscuro)
del otro?  P. ej. un mapa dI/dV frente a la topografía, o dos energías de una rejilla.  Elija la segunda imagen, el
número de <i>Clases</i> y el rango: <i>only the values within ± σ</i> de la media de cada imagen (picos excluidos) o todos.  La
vista previa muestra el logaritmo de las cuentas, con el <b>coeficiente de correlación r</b> (+1: juntos, −1: opuestos, 0: sin
relación) y la recta de mínimos cuadrados Y = a·X + b; <i>Crear ventana</i> abre el histograma como una imagen de las cuentas
frente a los dos valores (r y la recta en su Info).  Una segunda imagen con otro número de píxeles se redimensiona al de la
primera.</li>
</ul>
<p><i>Correlation settings</i>: <i>Duplicar el tamaño con ceros</i> (Yes: cada desplazamiento una vez, el resultado el doble de grande; No: los
desplazamientos se pliegan periódicamente), <i>Relleno para imágenes no cuadradas</i> (Zeros / Imagen (periódica)), <i>Normalizar</i> (1 sin desplazamiento).  El
resultado se abre en una ventana nueva.</p>
<how>
<p><b>Datos usados</b>: la imagen <i>a</i> tal como se muestra (y la imagen <i>b</i>, con los mismos píxeles, para la correlación cruzada;
<i>b</i> = <i>a</i> para la autocorrelación).  Se restan sus medias y los píxeles sin datos cuentan como la media
(0 tras la resta).</p>
<p><b>Cálculo</b>:</p>
<formula>C(Δx, Δy) = Σ<sub>x,y</sub> (a − ā)(x, y) · (b − b̄)(x + Δx, y + Δy)</formula>
<p>calculada con transformadas de Fourier mediante el teorema de correlación, <i>C</i> = FFT<sup>−1</sup>[ FFT(<i>a</i> − <i>ā</i>)* ·
FFT(<i>b</i> − <i>b̄</i>) ].  Una imagen no cuadrada se hace primero cuadrada, <i>S</i> = max(<i>N</i><sub>x</sub>,
<i>N</i><sub>y</sub>), con ceros o repitiéndola (<i>Imagen (periódica)</i>).  <i>Duplicar el tamaño con ceros</i> = Yes rellena
hasta 2<i>S</i> × 2<i>S</i> con ceros: cada desplazamiento se cuenta una vez (una correlación lineal); No: los desplazamientos se pliegan sobre la
imagen (una correlación periódica).  <i>Normalizar</i>:</p>
<formula>C<sub>n</sub> = C / √( Σ (a − ā)² · Σ (b − b̄)² ) &nbsp;&nbsp; (la autocorrelación vale 1 en Δ = 0)</formula>
<p><b>Resultado</b>: una imagen de <i>C</i> frente al desplazamiento, Δ = 0 en su centro (el desplazamiento en píxeles × Δ<i>x</i>,
Δ<i>y</i>); para una correlación cruzada, la posición del pico es el desplazamiento de <i>b</i> respecto a <i>a</i>.</p>
<p><b>Histograma de intensidad</b>: los píxeles en los que ambas imágenes tienen valor (y, con el rango, |<i>a</i> − <i>ā</i>| ≤
<i>k</i>σ<sub>a</sub> y |<i>b</i> − <i>b̄</i>| ≤ <i>k</i>σ<sub>b</sub>) contados en <i>B</i> × <i>B</i> celdas desde el
valor más bajo hasta el más alto de cada una; el coeficiente de correlación de esos píxeles</p>
<formula>r = Σ (a − ā)(b − b̄) / √( Σ (a − ā)² · Σ (b − b̄)² )</formula>
<p>y la recta ajustada a ellos por mínimos cuadrados.</p>
</how>
"""),
    'analysis.image-to-curve': (
        'c2d6c947f1',
        'Imagen a curva',
        'Cada línea de una imagen como una curva, en una ventana de curvas.',
        """
<p><m>Procesar ▸ Imagen a curva</m>: cada línea de la imagen tal como se muestra se convierte en una curva frente a X, en una nueva ventana de curvas
(la primera curva es la línea inferior; sin leyenda cuando hay muchas curvas).  Entonces se aplican las herramientas de curvas: promediarlas (Mostrar
promedio), derivarlas, ajustarlas, copiar las columnas a una hoja de cálculo.</p>
<p>Lo inverso — curvas convertidas en las filas de una imagen — es [[curves.combine]] ▸ Curva a imagen.</p>
<how>
<p><b>Datos usados</b>: la imagen tal como se muestra, <i>z</i><sub>i,j</sub>.  <b>Cálculo</b>: ninguno — un cambio de
representación: la curva <i>j</i> (líneas contadas desde abajo) es el conjunto de puntos (<i>x</i><sub>i</sub>,
<i>z</i><sub>i,j</sub>), <i>i</i> = 0 … <i>N</i><sub>x</sub> − 1, con <i>x</i><sub>i</sub> la X de los centros de píxel (o
el propio eje X de la imagen).  <b>Resultado</b>: <i>N</i><sub>y</sub> curvas en la unidad de la imagen.</p>
</how>
<example title="Una imagen hecha de espectros">
<p>Una imagen cuyas líneas son espectros (p. ej. voltaje bias frente al número de línea) vuelve a ser una ventana de espectros; Configuración de dibujo
de curvas ▸ cascada los apila.</p>
</example>
"""),
}
