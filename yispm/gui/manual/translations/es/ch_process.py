# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Spanish (Español): the pages of :mod:`yispm.gui.manual.ch_process`.
Each page: (the fingerprint of the English page, title, summary, body) — see
:mod:`yispm.gui.manual.translation`."""

PAGES = {
    'process': (
        'b08d8026a9',
        'Procesamiento de imágenes',
        'Nivelación, filtrado, reparación, zoom, perfiles, filtrado de Fourier y cambios geométricos de las imágenes.',
        """
<p>Las herramientas del menú <m>Procesar</m> y de la barra de herramientas de imagen que modifican los valores de una
imagen.  Actúan sobre la imagen de la ventana activa <b>tal como se muestra</b>; la mayoría actúa también sobre los
mapas de las espectroscopías en rejilla y en línea (véanse [[windows.grid]] y [[windows.line]]) y sobre cada
fotograma de una película ([[movies.window]]).  Lea primero [[process.history]]: explica qué le ocurre a la ventana
cuando se aplica una herramienta.</p>
"""),
    'process.history': (
        '0a3a448e44',
        'Cómo funciona el procesamiento',
        'Cada herramienta añade un paso al historial de la ventana: deshacer, restaurar, ventanas nuevas y los pasos que se aplican al abrir un archivo.',
        """
<p>Una ventana de imagen conserva los <b>datos originales</b> leídos del archivo y la <b>lista de pasos</b> aplicados a
ellos.  Lo que usted ve se calcula a partir de ambos cada vez que cambia la lista.  Por eso:</p>
<ul>
<li>la <b>barra de procesamiento</b> de la parte superior de la ventana enumera cada paso, en orden, con las
repeticiones incluidas (un plano aplicado dos veces se escribe dos veces);</li>
<li><m>Procesar ▸ Deshacer último proceso</m> (<k>Ctrl+Z</k>) elimina el último paso —cualquier paso, también uno
aplicado hace mucho— y <m>Procesar ▸ Restaurar datos originales</m> los elimina todos;</li>
<li>un paso se aplica a <b>todos los canales</b> de la imagen (p. ej. Z y corriente), de modo que al cambiar de canal
se ve procesado igual;</li>
<li>las copias, los duplicados, las sesiones y los datos SPM procesados conservan los pasos (Guardar como ▸ Datos SPM
procesados escribe los datos con los pasos aplicados).</li>
</ul>
<h3>En la propia ventana o en una ventana nueva</h3>
<table cellspacing="0" cellpadding="4">
<tr><th align="left">Resultado</th><th align="left">Herramientas</th></tr>
<tr><td valign="top">Una <b>ventana nueva</b>, la primera sin cambios</td><td>Plano global, Plano local, Ajustar 2.º orden
(global / local), Ajuste polinómico (global / local), Suavizar, Zoom, Zoom múltiple, Redimensionar, Fusionar, Imagen
promedio, Espejo, Rotar, Recalibrar, Correlación, Imagen a curva, Perfil, Duplicar, Convolución matricial</td></tr>
<tr><td valign="top"><b>Aceptar</b>: en la propia ventana; <b>Crear ventana</b>: una ventana nueva</td><td>Aplanar,
Ecualizar, Suavizado gaussiano (<i>Aplicar</i>), Filtros no lineales (<i>Aplicar</i>), Eliminar líneas, Eliminar líneas
automáticamente, Eliminar cicatrices, Terrazas y altura de escalón</td></tr>
<tr><td valign="top"><b>En la propia ventana</b> (Deshacer vuelve atrás)</td><td>Derivada, Derivada avanzada, Eliminar
manchas, Interpolar datos enmascarados, Plano / Ajustar 2.º orden fuera de la máscara</td></tr>
</table>
<p>La barra de procesamiento de una ventana nueva continúa la de la primera: <i>Processed before: global plane subtracted → rotated by
90° (counter-clockwise)</i>.</p>
<h3>Pasos aplicados al abrir un archivo</h3>
<p>Las opciones marcadas bajo las vistas previas del Explorador de datos (<i>Plano</i>, <i>Aplanar</i>,
<i>Derivada</i>, <i>Ecualizar</i>) se aplican a las imágenes que usted abre desde él, como pasos normales (en el orden
Plano, Aplanar (parábola), Derivada, Ecualizar (predeterminado)), y se pueden deshacer como cualquier otro.</p>
<how>
<p><b>Datos usados</b>: los valores originales <i>z</i><sup>(0)</sup> de cada canal, tal como se leen del archivo (en
unidades del SI), y la lista de pasos <i>S</i><sub>1</sub>, …, <i>S</i><sub>n</sub> con su configuración.
<b>Cálculo</b>: lo que se muestra es la composición de los pasos, en orden,</p>
<formula>z<sub>mostrado</sub> = S<sub>n</sub>( … S<sub>2</sub>( S<sub>1</sub>( z<sup>(0)</sup> ) ) … )</formula>
<p>calculada de nuevo a partir de <i>z</i><sup>(0)</sup> cada vez que cambia la lista, de modo que Deshacer es exacto
(no se acumulan redondeos), y un paso cuyo resultado depende de los datos (un plano ajustado, el rango de ecualización
predeterminado, los saltos entre líneas hallados automáticamente) se recalcula sobre los datos que recibe.  Cada paso es
la fórmula de la página de su herramienta.  Ni la Z relativa ([[start.concepts]]: una constante restada, que solo
desplaza el cero de los valores mostrados) ni la escala de color ([[display.zscale]]: solo los colores) son un paso
de la lista.</p>
</how>
<note>Los píxeles sin datos (un escaneo interrumpido antes de tiempo, una esquina enmascarada o recortada) siguen sin
datos en todas las herramientas; los ajustes y los promedios los excluyen.</note>
"""),
    'process.plane': (
        'a67ce3ce89',
        'Plano: global, local, de 2.º orden y polinómico',
        'Elimine la inclinación (y la curvatura, o cualquier fondo suave) de una imagen restando el mejor plano, o la superficie de 2.º orden o polinómica del orden que elija, ajustados a toda la imagen o a áreas que usted dibuje.',
        """
<p>Una muestra nunca está montada exactamente perpendicular a la punta: la imagen aparece inclinada, y la inclinación
oculta los rasgos pequeños.  Las herramientas de plano ajustan una superficie a las alturas y la restan.</p>
<ul>
<li><b>Plano global</b>: el mejor plano que pasa por <b>toda la imagen</b>, restado, en una ventana nueva "… (global
plane)".  En una ventana de rejilla: de cada mapa; en una ventana de línea: de su mapa.</li>
<li><b>Plano local</b>: arrastre una o más <b>áreas</b> sobre la imagen con el botón izquierdo del ratón (un rectángulo
verde discontinuo, que después queda como un rectángulo verde ajustado a los píxeles; <k>Backspace</k> elimina la
última) y luego haga <b>clic derecho</b>: el mejor plano único que pasa por todas las áreas se resta de toda la imagen,
en una ventana nueva "… (local plane)".  Úselo en una superficie con escalones: dibuje las áreas en <b>una sola
terraza</b>, para que los escalones no inclinen el ajuste.  Al empezar, su imagen pasa al frente y el puntero del ratón se
coloca sobre ella, listo para dibujar (como con Zoom y Perfil; también Ajustar 2.º orden (local) y Ajuste polinómico
(local)).  <k>Esc</k>, elegir Plano local otra vez u otra ventana lo cancela.</li>
<li><b>Ajustar 2.º orden (global)</b> y <b>Ajustar 2.º orden (local)</b>: lo mismo con una <b>superficie de 2.º
orden</b>, que también elimina una <b>curvatura</b> —p. ej. la del movimiento pendular del escáner en escaneos
grandes—.  Las áreas necesitan al menos 6 píxeles con datos.</li>
<li><b>Ajuste polinómico (global)</b> y <b>Ajuste polinómico (local)</b>: lo mismo con una superficie de <b>cualquier
orden n</b> que usted elija (de 1 a 20), para un fondo que un plano o una curvatura no siguen —p. ej. la fluencia y la
deriva térmica de un escaneo lento, o la curvatura de un rango amplio del piezo—.  La ventana <i>Ajuste polinómico</i>
muestra la imagen tal como es (<i>Real</i>) y con la superficie restada (<i>Ajuste restado</i>), que sigue cada cambio
de <i>Orden (n)</i>; a su lado, el número de coeficientes.  <b>Aceptar</b> abre el resultado en una ventana nueva "… (fit
3rd global)" o "… (fit 3rd local)"; el orden se vuelve a ofrecer la próxima vez.  Global: la ventana se abre
enseguida.  Local: dibuje las áreas como para Plano local y luego haga <b>clic derecho</b>: la ventana se abre con las
áreas en verde sobre la imagen <i>Real</i>.  Las áreas necesitan tantos píxeles con datos como coeficientes tiene la
superficie (10 para el orden 3, 21 para el orden 5): si contienen menos, la ventana lo indica y Aceptar espera a que se
elija un orden menor.  Los órdenes 1 y 2 dan los mismos resultados que el plano y Ajustar 2.º orden.</li>
</ul>
<fig name="plane">Una superficie inclinada y la misma después de Plano global (datos sintéticos procesados por el programa).</fig>
<fig name="fit2">Un escaneo con curvatura: un plano deja la curvatura, una superficie de 2.º orden la elimina.</fig>
<how>
<p><b>Datos usados</b>: la imagen tal como se muestra, <i>z</i><sub>i,j</sub>, y el conjunto Ω de píxeles al que se
ajusta la superficie: todos los píxeles con datos (global), los píxeles con datos dentro de las áreas dibujadas
(local) o los que quedan fuera de la máscara ([[process.mask]]).</p>
<p><b>Coordenadas</b>: los números de columna y de línea se escalan para que recorran aproximadamente de −1 a 1 sobre
la imagen,</p>
<formula>x<sub>i</sub> = (i − (N<sub>x</sub> − 1)/2) / (N<sub>x</sub>/2), &nbsp;&nbsp; y<sub>j</sub> = (j − (N<sub>y</sub> −
1)/2) / (N<sub>y</sub>/2)</formula>
<p><b>Modelo</b>: una superficie polinómica de orden <i>n</i> (1: plano, 2: Ajustar 2.º orden, cualquier <i>n</i>: Ajuste
polinómico),</p>
<formula>plano: S = a + b·x + c·y &nbsp;&nbsp;&nbsp; 2.º orden: S = a + b·x + c·y + d·x² + e·x·y + f·y²</formula>
<formula>orden n: S(x, y) = Σ<sub>p+q ≤ n</sub> c<sub>pq</sub> · T<sub>p</sub>(x) · T<sub>q</sub>(y) &nbsp;&nbsp;&nbsp;
((n + 1)(n + 2)/2 coeficientes)</formula>
<p>escrita con polinomios de Chebyshev, <i>T</i><sub>0</sub> = 1, <i>T</i><sub>1</sub>(<i>x</i>) = <i>x</i>,
<i>T</i><sub>p+1</sub>(<i>x</i>) = 2<i>x</i>·<i>T</i><sub>p</sub>(<i>x</i>) − <i>T</i><sub>p−1</sub>(<i>x</i>) (p. ej.
<i>T</i><sub>2</sub> = 2<i>x</i>² − 1): generan exactamente las mismas superficies que las potencias
<i>x</i><sup>p</sup><i>y</i><sup>q</sup>, pero sus términos conservan un tamaño comparable sea cual sea el orden, lo que
mantiene el ajuste bien condicionado.</p>
<p><b>Mínimos cuadrados</b>: los coeficientes minimizan</p>
<formula>χ² = Σ<sub>(i,j) ∈ Ω</sub> [ z<sub>i,j</sub> − S(x<sub>i</sub>, y<sub>j</sub>) ]²</formula>
<p>es decir, se resuelven las ecuaciones normales Σ<sub>β</sub> <i>A</i><sub>αβ</sub> <i>c</i><sub>β</sub> =
<i>b</i><sub>α</sub> con <i>A</i><sub>αβ</sub> = Σ<sub>Ω</sub> φ<sub>α</sub>φ<sub>β</sub>, <i>b</i><sub>α</sub> =
Σ<sub>Ω</sub> φ<sub>α</sub><i>z</i>, φ<sub>α</sub> = <i>T</i><sub>p</sub>(<i>x</i>)<i>T</i><sub>q</sub>(<i>y</i>).
<i>A</i> se construye a partir de los momentos 2D <i>M</i><sub>ab</sub> = Σ<sub>Ω</sub>
<i>T</i><sub>a</sub>(<i>y</i>)<i>T</i><sub>b</sub>(<i>x</i>) con <i>T</i><sub>a</sub><i>T</i><sub>b</sub> =
(<i>T</i><sub>a+b</sub> + <i>T</i><sub>|a−b|</sub>)/2 —rápido y ligero incluso para un orden alto en una imagen
grande—, se escala a diagonal unidad, se resuelve y se refina dos veces sobre los residuos (<i>c</i> ← <i>c</i> +
<i>A</i><sup>−1</sup><i>b</i>(<i>z</i> − <i>S</i>)).  Si la matriz escalada está mal condicionada (autovalor menor /
autovalor mayor por debajo de 10<sup>−12</sup>: un orden alto a través de áreas pequeñas muy separadas), los mínimos
cuadrados se resuelven en su lugar de forma exacta a partir de los píxeles (descomposición QR de la matriz de diseño).
Una potencia a lo largo de una dirección solo se ajusta si los píxeles de Ω ocupan a lo largo de ella más posiciones
que la potencia (píxeles en una sola línea: sin pendiente transversal a ella); se necesitan al menos 3 píxeles, y al
menos tantos como coeficientes.</p>
<p><b>Resultado</b>: la superficie se resta de <b>todos</b> los píxeles, también fuera de Ω:
<i>z</i>′<sub>i,j</sub> = <i>z</i><sub>i,j</sub> − <i>S</i>(<i>x</i><sub>i</sub>, <i>y</i><sub>j</sub>), en la unidad de la
imagen.  La barra de procesamiento escribe <i>global plane subtracted</i>, <i>local plane subtracted (2 areas)</i>,
<i>global 2nd-order fit subtracted</i>, <i>global 3rd-order polynomial fit subtracted</i>, <i>local 5th-order
polynomial fit subtracted (2 areas)</i>…</p>
</how>
<tip>Elija el <b>orden más bajo</b> que aplane el fondo.  Un orden alto sigue algo más que el fondo: en un ajuste global
empieza a eliminar rasgos grandes de la propia superficie (una isla alta, una depresión ancha); en un ajuste local queda
libre para curvarse sin control fuera de las áreas dibujadas, donde no tiene píxeles que seguir: reparta las áreas por
toda la imagen.</tip>
<tip>Un plano no puede nivelar una imagen con islas altas o adsorbatos: tiran del ajuste.  Use Plano local sobre el
sustrato, o una máscara: [[process.mask]] ▸ Plano fuera de la máscara.  Para superficies con escalones,
[[analysis.terraces]] nivela todas las terrazas a la vez.</tip>
"""),
    'process.flatten': (
        '5d35172745',
        'Aplanar',
        'Iguale las líneas de escaneo: reste de cada línea su desplazamiento, una recta o una parábola, de forma robusta o ajustada solo al sustrato.',
        """
<p>Cada línea de escaneo se mide en un momento ligeramente distinto: la deriva, los cambios de la punta y el lazo de
realimentación hacen que líneas enteras salten hacia arriba o hacia abajo.  <m>Procesar ▸ Aplanar</m> abre la ventana
<i>Filtro de aplanado</i> con la imagen antes (<i>Real</i>) y después (<i>Filtrada</i>).</p>
<h3>Aplanar simple</h3>
<p>De cada línea de escaneo (<i>Filas</i>) o columna, reste la función ajustada a ella:</p>
<ul>
<li><i>Desplazamiento</i> (su promedio), una <i>Línea</i> recta o una <i>Parábola</i>; o</li>
<li>una <b>corrección robusta de líneas</b>, que los adsorbatos, las islas y los picos espurios no desvían: la
<b>Mediana</b> de la línea (se ignora todo lo que cubra menos de la mitad de una línea), la <b>Mediana de las
diferencias</b> (cada línea se ajusta a la anterior mediante la mediana de sus diferencias píxel a píxel; los escalones y
rasgos que continúan de una línea a otra no mueven las líneas) o la <b>Media truncada</b> (la media sin el
<i>Recortar</i> % de los valores más altos y más bajos).</li>
</ul>
<h3>Aplanar plus</h3>
<p>La función se ajusta solo al <b>sustrato</b> —los píxeles más bajos de la imagen, <i>Área del sustrato (%)</i> de
ella (60 % al principio), fuera de las regiones que usted dibuja en la imagen de la izquierda (<i>Nueva región</i>,
<i>Eliminar región</i>, <i>Eliminar todas las regiones</i>)—.  Así las islas no proyectan sombra a lo largo de sus
líneas.  <i>Imagen del panel izquierdo ▸ Sustrato calculado</i> muestra el sustrato en blanco.</p>
<p><i>Aceptar</i> aplica el aplanado a la ventana, <i>Crear ventana</i> abre el resultado en una ventana nueva "…
(flattened)".  Se ofrece de nuevo la última configuración.</p>
<p class='small'><credit><i>Aplanar plus está adaptado de:</i> {{FLATTEN_PLUS_REFERENCE}}DOI: <a href='https://doi.org/{{FLATTEN_PLUS_DOI}}'>{{FLATTEN_PLUS_DOI}}</a>.</credit></p>
<fig name="flatten">Líneas de escaneo con saltos aleatorios y una isla: la media (Desplazamiento) es arrastrada por la isla y
deja bandas oscuras junto a ella; la mediana la ignora.</fig>
<how>
<p><b>Datos usados</b>: la imagen tal como se muestra, línea a línea: la línea de escaneo <i>j</i> es
<i>z</i><sub>0,j</sub> … <i>z</i><sub>Nx−1,j</sub> (<i>Columnas</i>: lo mismo a lo largo de cada columna).  Cada línea se
corrige con sus propios píxeles con datos.</p>
<p><b>Desplazamiento, Línea, Parábola</b>: con <i>x</i><sub>i</sub> = −1 + 2<i>i</i>/(<i>N</i><sub>x</sub> − 1) a lo largo
de la línea, el polinomio de grado <i>d</i> = 0, 1 o 2</p>
<formula>p<sub>j</sub>(x) = a<sub>j0</sub> + a<sub>j1</sub>·x + a<sub>j2</sub>·x² &nbsp;&nbsp; (términos hasta x<sup>d</sup>)</formula>
<p>se ajusta por mínimos cuadrados a la línea —min Σ<sub>i</sub> [<i>z</i><sub>i,j</sub> −
<i>p</i><sub>j</sub>(<i>x</i><sub>i</sub>)]², es decir, las ecuaciones normales Σ<sub>l</sub> (Σ<sub>i</sub>
<i>x</i><sub>i</sub><sup>k+l</sup>) <i>a</i><sub>jl</sub> = Σ<sub>i</sub> <i>z</i><sub>i,j</sub> <i>x</i><sub>i</sub><sup>k</sup>,
<i>k</i> = 0 … <i>d</i>— y se resta: <i>z</i>′<sub>i,j</sub> = <i>z</i><sub>i,j</sub> −
<i>p</i><sub>j</sub>(<i>x</i><sub>i</sub>).  <i>d</i> = 0 resta la media de la línea.  Una línea con menos de <i>d</i> + 1
píxeles con datos se deja como está.</p>
<p>Las <b>correcciones robustas</b> restan un valor por línea, <i>z</i>′<sub>i,j</sub> = <i>z</i><sub>i,j</sub> −
<i>o</i><sub>j</sub>:</p>
<formula>Mediana: o<sub>j</sub> = med<sub>i</sub> z<sub>i,j</sub></formula>
<formula>Mediana de las diferencias: o<sub>0</sub> = 0, &nbsp; o<sub>j</sub> = o<sub>j−1</sub> + med<sub>i</sub> (z<sub>i,j</sub> −
z<sub>i,j−1</sub>)</formula>
<formula>Media truncada: o<sub>j</sub> = (1/(n − 2c)) Σ<sub>m = c+1 … n−c</sub> z<sub>(m),j</sub>, &nbsp; c = ⌊n·Recortar/100⌋</formula>
<p>donde <i>z</i><sub>(1),j</sub> ≤ … ≤ <i>z</i><sub>(n),j</sub> son los <i>n</i> valores de la línea ordenados
(<i>Recortar</i> como máximo 49 %).  La mediana de las diferencias ajusta cada línea a la anterior (píxel a píxel) y
suma esos pasos desde la primera línea.</p>
<p><b>Aplanar plus</b> (el ajuste hecho solo sobre el sustrato), con <i>P</i> = <i>Área del sustrato</i> (%) y <i>A</i> los
píxeles con datos fuera de las regiones dibujadas:</p>
<ol>
<li>se ajusta <i>p</i><sub>j</sub> a los píxeles de <i>A</i> de cada línea; <i>f</i> = <i>z</i> − <i>p</i>;</li>
<li>τ = el percentil <i>P</i> de <i>f</i> sobre <i>A</i>; el sustrato es <i>S</i> = {píxeles de <i>A</i> con
<i>f</i> ≤ τ};</li>
<li>se ajusta de nuevo <i>p</i><sub>j</sub> a los píxeles de <i>S</i> de cada línea (una línea con menos de <i>d</i> + 1
píxeles de sustrato conserva su ajuste anterior); <i>f</i> = <i>z</i> − <i>p</i>;</li>
<li>se repiten 2–3 hasta que <i>S</i> deje de cambiar (10 veces como máximo).</li>
</ol>
<p><b>Resultado</b>: <i>z</i>′ = <i>z</i> − <i>p</i> (o <i>z</i> − <i>o</i>) en cada píxel, en la unidad de la imagen;
<i>Sustrato calculado</i> muestra <i>S</i>.</p>
</how>
<note>Aplanar elimina todo lo que es constante a lo largo de una línea, también un rasgo real que corra exactamente a lo
largo de la dirección de escaneo.  Compare antes y después.  La opción <i>Aplanar</i> del Explorador de datos aplica de una
vez Aplanar simple — Parábola, Filas.</note>
"""),
    'process.equalize': (
        'aafb6f0cb2',
        'Ecualizar',
        'Reparta los colores sobre las alturas que importan: la ecualización predeterminada (media ± 2.25 σ) o un rango elegido en el histograma de alturas.',
        """
<p>Unos pocos píxeles muy altos o muy bajos (picos espurios, adsorbatos, huecos) comprimen el resto de la imagen en unos
pocos colores.  <m>Procesar ▸ Ecualizar</m> recorta las alturas a un rango para que los colores se repartan sobre él.  La
ventana muestra la imagen tal como es y ecualizada, y su <i>Gráfico de distribución de alturas</i> (barras verdes, las
alturas más bajas a la izquierda).</p>
<ul>
<li>Se abre con la <b>ecualización predeterminada</b>: las alturas recortadas a su <b>media ± 2.25 desviaciones
estándar</b> (dentro de la altura mínima y la máxima); las dos líneas grises del gráfico están ahí, con las partes
recortadas sombreadas.</li>
<li>El <b>clic izquierdo</b> en el gráfico mueve el inicio del rango, el <b>clic derecho</b> su final (clic o
arrastre): p. ej. para repartir los colores sobre una terraza.  El rango se escribe bajo el gráfico.</li>
<li><i>Ecualización predeterminada</i> vuelve atrás; <i>Aceptar</i> la aplica a la ventana, <i>Crear ventana</i> abre una
ventana nueva "… (equalized)".</li>
</ul>
<fig name="equalize">Dos picos espurios dejan a todos los demás píxeles en un solo color; la ecualización predeterminada recupera las terrazas.</fig>
<how>
<p><b>Datos usados</b>: los valores con datos de la imagen tal como se muestra, <i>z</i><sub>i,j</sub>.</p>
<p><b>Cálculo</b>: cada valor se recorta al rango [bajo, alto]:</p>
<formula>z′<sub>i,j</sub> = min( max(z<sub>i,j</sub>, bajo), alto )</formula>
<p>El <b>rango predeterminado</b> se calcula a partir de la imagen a la que se aplica (de nuevo cada vez, p. ej. después
de que un paso anterior lo haya cambiado):</p>
<formula>bajo = max(⟨z⟩ − 2.25 σ, z<sub>min</sub>), &nbsp;&nbsp; alto = min(⟨z⟩ + 2.25 σ, z<sub>max</sub>)</formula>
<p>con ⟨<i>z</i>⟩ = (1/<i>N</i>) Σ <i>z</i><sub>i,j</sub> y σ = √((1/<i>N</i>) Σ (<i>z</i><sub>i,j</sub> − ⟨<i>z</i>⟩)²)
sobre los <i>N</i> píxeles con datos.  Un rango elegido en el gráfico se usa tal cual.  El gráfico es el histograma de los
valores (el número de píxeles en cada una de sus clases).</p>
<p><b>Resultado</b>: las alturas conservan su unidad (la barra de color sigue indicando nm o pA); los píxeles dentro del
rango no cambian.  La barra de procesamiento dice <i>equalized (default: mean ± 2.25 σ)</i> o <i>equalized (range 34.12 pm …
74.45 pm)</i>.</p>
</how>
<tip>Para cambiar solo los colores sin cambiar los valores, use en su lugar la escala de color ([[display.zscale]]):
Ecualizar cambia los datos (los perfiles, la rugosidad… pasan entonces a ver las alturas recortadas).</tip>
"""),
    'process.derivative': (
        '83bf1850bb',
        'Derivada y Derivada avanzada',
        'La pendiente de una imagen a lo largo de las líneas de escaneo: los bordes y los átomos destacan; la avanzada, sobre un intervalo, un modelo y una dirección a elegir.',
        """
<ul>
<li><m>Procesar ▸ Derivada</m>: la derivada convencional a lo largo de las líneas de escaneo, por píxel, a partir de los
píxeles vecinos.  Hace destacar los bordes de escalón, los átomos y las pequeñas corrugaciones (un aspecto
"sombreado"), sea cual sea la altura de la terraza en que se encuentren.</li>
<li><m>Procesar ▸ Derivada avanzada</m>: elija el <b>Ancho del intervalo</b> (Auto = los píxeles vecinos, % del ancho /
alto de la imagen, o un número de <i>Puntos</i>), el <b>Modelo</b> y la <b>Dirección</b> (X a lo largo de las líneas
de escaneo, Y a través de ellas, de abajo hacia arriba).  La configuración se recuerda y se escribe en la barra de
procesamiento, p. ej. <i>derivative advanced along x (linear fit, interval 36 points)</i>.</li>
</ul>
<fig name="derivative">Terrazas y átomos: la derivada muestra los bordes de escalón y la red de cada terraza.</fig>
<how>
<p><b>Datos usados</b>: la imagen tal como se muestra, línea a línea en la dirección elegida: X, cada línea de escaneo de
izquierda a derecha, <i>z</i><sub>i</sub> = <i>z</i><sub>i,j</sub>; Y, cada columna de abajo hacia arriba.  La posición es
el número de píxel <i>i</i> (0 … <i>N</i> − 1 a lo largo de la línea), de modo que la derivada está en unidades de la
imagen <b>por píxel</b>.</p>
<p><b>Intervalo</b>: <i>w</i> puntos, impar, al menos 3 — Auto: <i>w</i> = 3; %: <i>w</i> = round(<i>N</i> × % / 100);
Puntos: <i>w</i> tal como se escribe (un número par se hace impar sumándole 1) — y <i>h</i> = (<i>w</i> − 1)/2.</p>
<table cellspacing="0" cellpadding="3">
<tr><td valign="top"><b>Derivada</b></td><td><i>z</i>′<sub>i</sub> = (<i>z</i><sub>i+1</sub> − <i>z</i><sub>i−1</sub>) / 2
dentro de la línea; <i>z</i>′<sub>0</sub> = <i>z</i><sub>1</sub> − <i>z</i><sub>0</sub> y
<i>z</i>′<sub>N−1</sub> = <i>z</i><sub>N−1</sub> − <i>z</i><sub>N−2</sub> en los extremos.</td></tr>
<tr><td valign="top"><b>Ajuste lineal</b></td><td>la pendiente de la recta ajustada por mínimos cuadrados a los <i>n</i>
píxeles con datos del intervalo [<i>i</i> − <i>h</i>, <i>i</i> + <i>h</i>] (recortado en los extremos de la línea):
<i>z</i>′<sub>i</sub> = (<i>n</i> Σ<i>xz</i> − Σ<i>x</i> Σ<i>z</i>) / (<i>n</i> Σ<i>x</i>² − (Σ<i>x</i>)²), con las sumas sobre
esos píxeles (<i>x</i> = sus números de píxel).</td></tr>
<tr><td valign="top"><b>Diferencia central</b></td><td><i>z</i>′<sub>i</sub> = (<i>z</i><sub>b</sub> −
<i>z</i><sub>a</sub>) / (<i>b</i> − <i>a</i>), <i>a</i> = max(<i>i</i> − <i>h</i>, 0), <i>b</i> = min(<i>i</i> + <i>h</i>,
<i>N</i> − 1): (<i>z</i><sub>i+h</sub> − <i>z</i><sub>i−h</sub>) / 2<i>h</i> dentro de la línea.</td></tr>
<tr><td valign="top"><b>Ajuste cúbico (Savitzky–Golay)</b></td><td><i>w</i> ≥ 5.  El polinomio cúbico <i>c</i><sub>0</sub> +
<i>c</i><sub>1</sub><i>t</i> + <i>c</i><sub>2</sub><i>t</i>² + <i>c</i><sub>3</sub><i>t</i>³ ajustado por mínimos cuadrados a
los <i>w</i> píxeles <i>t</i> = −<i>h</i> … <i>h</i> alrededor de <i>i</i>; su pendiente en <i>t</i> = 0 es <i>c</i><sub>1</sub>,
una suma ponderada fija <i>z</i>′<sub>i</sub> = Σ<sub>t</sub> <i>s</i><sub>t</sub> <i>z</i><sub>i+t</sub> (<i>s</i><sub>t</sub>: la
segunda fila de la pseudoinversa de la matriz <i>t</i><sup>m</sup>, <i>m</i> = 0 … 3).  A menos de <i>h</i> de los
extremos: el polinomio cúbico ajustado a los primeros (últimos) <i>w</i> píxeles, tomando su pendiente en el
píxel.</td></tr>
<tr><td valign="top"><b>Suavizado gaussiano</b></td><td>la línea suavizada con una gaussiana de σ<sub>g</sub> = max(<i>w</i>/6,
0.5) píxeles, <i>z̃</i><sub>i</sub> = Σ<sub>t</sub> <i>g</i><sub>t</sub><i>z</i><sub>i+t</sub> / Σ<sub>t</sub>
<i>g</i><sub>t</sub>, <i>g</i><sub>t</sub> = exp(−<i>t</i>²/2σ<sub>g</sub>²), |<i>t</i>| ≤ ⌈3σ<sub>g</sub>⌉ (sumas sobre los
píxeles con datos), y luego derivada como en <b>Derivada</b> más arriba.</td></tr>
</table>
<p><b>Resultado</b>: una imagen nueva de pendientes en (unidad de la imagen)/píxel; divida entre Δ<i>x</i> para obtener una
pendiente por unidad de longitud.  Los píxeles sin datos siguen sin datos.  En un mapa de puerta, las derivadas se toman en
las unidades del eje (p. ej. d(dI/dV)/d(Bias) en S/V, no por píxel).</p>
</how>
"""),
    'process.smooth': (
        'fb46883745',
        'Suavizar y Suavizado gaussiano',
        'Reduzca el ruido: el promedio 3 × 3, o un promedio gaussiano con su propio ancho a lo largo de X y de Y.',
        """
<ul>
<li><m>Procesar ▸ Suavizar</m>: el <b>suavizado estándar 3 × 3</b> —cada píxel sustituido por el promedio de sí mismo y
de sus 8 vecinos— de una sola vez, en una ventana nueva "… (smoothed)".  Aplicar Suavizar otra vez en esa ventana suaviza
más.  En ventanas de rejilla: cada mapa; en ventanas de línea: el mapa.</li>
<li><m>Procesar ▸ Suavizado gaussiano</m>: la ventana <i>Suavizado gaussiano</i> con las imágenes <i>Datos sin
procesar</i> y <i>Datos filtrados</i> y la <i>Distancia de decaimiento X</i> y la <i>Y</i> (en píxeles; 0 = sin suavizado
en esa dirección, p. ej. solo a través de las líneas de escaneo).  <i>Aplicar</i> suaviza la imagen de la ventana,
<i>Crear ventana</i> abre una ventana nueva "… (Gaussian smooth)"; las distancias se recuerdan.</li>
</ul>
<fig name="smooth">Una red ruidosa, suavizada 3 × 3 y con una gaussiana de 1.5 píxeles.</fig>
<how>
<p><b>Datos usados</b>: la imagen tal como se muestra, <i>z</i><sub>i,j</sub>; distancias en píxeles.</p>
<p><b>Suavizar</b>: la media sobre los 3 × 3 píxeles alrededor de (<i>i</i>, <i>j</i>),</p>
<formula>z′<sub>i,j</sub> = (1/n) Σ<sub>k = −1…1</sub> Σ<sub>l = −1…1</sub> z<sub>i+k, j+l</sub></formula>
<p>donde la suma recorre los <i>n</i> ≤ 9 de esos píxeles que existen y tienen datos (menos en los bordes y junto a píxeles
sin datos).</p>
<p><b>Suavizado gaussiano</b>: la media ponderada</p>
<formula>z′<sub>i,j</sub> = Σ<sub>k,l</sub> w<sub>k,l</sub> z<sub>i+k, j+l</sub> / Σ<sub>k,l</sub> w<sub>k,l</sub>, &nbsp;&nbsp;
w<sub>k,l</sub> = exp(−(k/X)² − (l/Y)²)</formula>
<p>con <i>X</i>, <i>Y</i> las distancias de decaimiento en píxeles: el peso cae a 1/e en <i>k</i> = <i>X</i>.  Las sumas
recorren |<i>k</i>| ≤ ⌈3<i>X</i>⌉, |<i>l</i>| ≤ ⌈3<i>Y</i>⌉ (allí el peso es e<sup>−9</sup>) y los píxeles que existen y
tienen datos.  El peso se factoriza, <i>w</i><sub>k,l</sub> = <i>w</i><sub>k</sub><i>w</i><sub>l</sub>, de modo que se aplica
a lo largo de las líneas y luego a lo largo de las columnas (a las sumas y a los pesos por igual, lo que da exactamente la
fórmula).  <i>X</i> = 0 (o <i>Y</i> = 0): sin suavizado en esa dirección.  Para comparar con una gaussiana escrita
exp(−<i>d</i>²/2σ²): σ = <i>X</i>/√2.</p>
<p><b>Resultado</b>: una imagen en la misma unidad; los píxeles sin datos siguen sin datos.</p>
</how>
<tip>Suavizar desenfoca los átomos y los bordes.  Contra los picos espurios aislados, un filtro de mediana es mejor
([[process.nonlinear]]); contra el ruido periódico, un filtro de Fourier ([[process.fft]]).</tip>
"""),
    'process.convolution': (
        'be6ae3abe4',
        'Convolución matricial',
        'Convolucione la imagen con una matriz de hasta 5 × 5 coeficientes: laplaciano, derivadas, suavizados o la suya propia.',
        """
<p><m>Procesar ▸ Convolución matricial</m> abre la ventana <i>Convolución matricial</i>: los <i>Coeficientes de la
matriz</i> (5 × 5, el centro es el propio píxel) y la <i>Selección de matriz</i> con las matrices predefinidas
—<b>Laplacian</b> (al principio), Derivative_x (dZ/dX), Derivative_xy (dZ/dX + dZ/dY), Derivative_y (dZ/dY), Identity,
Smooth_3x3 / _normalized, Smooth_5x5 / _normalized— y las suyas.</p>
<ul>
<li>Escribir un coeficiente crea una matriz <i>definida por el usuario</i>; <i>Guardar</i> la conserva con un nombre para
la próxima vez, <i>Eliminar</i> olvida una guardada.</li>
<li><i>FILTRAR</i> muestra el resultado de los coeficientes escritos (una matriz elegida en la lista se muestra de
inmediato).</li>
<li><i>Aceptar</i> abre el resultado en una ventana nueva con el nombre de la matriz, p. ej. "… (Laplacian)".</li>
</ul>
<how>
<p><b>Datos usados</b>: la imagen tal como se muestra, <i>z</i>(<i>x</i>, <i>y</i>) con <i>x</i> la columna (hacia la
derecha) e <i>y</i> la línea contada <b>hacia arriba</b>, en píxeles; la matriz 5 × 5 <i>M</i><sub>a,b</sub> tal como está
escrita, con <i>a</i> = −2 … 2 su fila contada desde arriba y <i>b</i> = −2 … 2 su columna contada desde la izquierda (una
matriz 3 × 3 es el centro de la 5 × 5).</p>
<p><b>Cálculo</b>: una convolución bidimensional,</p>
<formula>z′(x, y) = Σ<sub>a = −2…2</sub> Σ<sub>b = −2…2</sub> M<sub>a,b</sub> · z(x − b, y − a)</formula>
<p>de modo que la <b>fila superior</b> de la matriz (<i>a</i> = −2) pondera los píxeles de <b>arriba</b> y su <b>columna
izquierda</b> (<i>b</i> = −2) los píxeles de la <b>derecha</b>: Derivative_x (columnas 1, 0, −1) da <i>z</i>(<i>x</i> + 1) −
<i>z</i>(<i>x</i> − 1) sumado sobre tres líneas, es decir +dZ/dX; Derivative_y (filas 1 / 0 / −1) da <i>z</i>(<i>y</i> + 1)
− <i>z</i>(<i>y</i> − 1), dZ/dY hacia arriba.  Las matrices predefinidas <b>no están normalizadas</b> salvo que su nombre lo
diga (Smooth_3x3 es la suma de 9 píxeles, Smooth_3x3_normalized su media).  Los coeficientes 0 se omiten (un píxel sin
datos en esa posición no importa); más allá de los bordes se repiten los píxeles del borde; un píxel sin datos bajo un
coeficiente distinto de cero da como resultado un píxel sin datos.</p>
<p><b>Resultado</b>: los valores conservan la unidad de la imagen (el canal se llama p. ej. "Z (Laplacian)"),
multiplicados por los coeficientes tal como están.</p>
</how>
<example title="Bordes con un laplaciano">
<p>La matriz predefinida Laplacian es la matriz 5 × 5 (2 2 1 2 2 / 2 0 −4 0 2 / 1 −4 −12 −4 1 / 2 0 −4 0 2 / 2 2 1 2 2):
sus coeficientes suman 0 y da 36 ∇²<i>z</i> (en unidades de píxel) sobre una superficie suave: cero en las zonas planas y de
pendiente uniforme, grande donde cambia la curvatura: los bordes de escalón, las posiciones de los átomos y los defectos
destacan sobre una imagen por lo demás gris.  Para el laplaciano clásico 3 × 3, escriba (0 1 0 / 1 −4 1 / 0 1 0) en el
centro de la matriz.</p>
</example>
"""),
    'process.nonlinear': (
        '7c4ac32c9d',
        'Filtros no lineales',
        'Filtros de mediana, de reducción conservadora de ruido, de mínimo, de máximo y de Kuwahara: se eliminan el ruido y los picos espurios conservando los bordes.',
        """
<p><m>Procesar ▸ Filtros no lineales</m> (una ventana de 3 × 3 con "M") calcula cada píxel a partir de los valores de una
ventana de <i>n</i> × <i>n</i> a su alrededor (de 3 … 21 píxeles), con vistas previas <i>Datos sin procesar</i> y
<i>Datos filtrados</i>.  <i>Aplicar</i> filtra la imagen, <i>Crear ventana</i> abre una nueva; la elección se
recuerda.</p>
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><b>Mediana</b></td><td>la mediana de la ventana: los picos espurios y el ruido de sal y pimienta
desaparecen, los bordes siguen nítidos.</td></tr>
<tr><td valign="top"><b>Reducción conservadora de ruido</b></td><td>el píxel recortado al valor más bajo … más alto de sus
vecinos: solo cambian los píxeles que destacan aislados, todo lo demás queda intacto.</td></tr>
<tr><td valign="top"><b>Mínimo</b> / <b>Máximo</b></td><td>el valor más bajo / más alto de la ventana: las alturas erosionadas /
dilatadas (los rasgos pequeños brillantes / oscuros se encogen).</td></tr>
<tr><td valign="top"><b>Kuwahara</b></td><td>la media del menos variable de los cuatro cuadrados de esquina de la ventana:
ruido suavizado, bordes conservados (un aspecto "pintado").</td></tr>
</table>
<fig name="median">Picos espurios y píxeles defectuosos eliminados por una mediana 3 × 3.</fig>
<how>
<p><b>Datos usados</b>: la imagen tal como se muestra; para cada píxel, la ventana <i>W</i> de <i>n</i> × <i>n</i> píxeles
centrada en él (<i>h</i> = (<i>n</i> − 1)/2 a cada lado).  Más allá de los bordes se repiten los píxeles del borde; un píxel
sin datos dentro de una ventana cuenta como la mediana de toda la imagen.</p>
<p><b>Cálculo</b>: estos filtros ordenan o comparan los valores en lugar de sumarlos, de modo que un solo valor extremo no
arrastra el resultado como arrastra un promedio (la mediana de 9 valores ignora hasta 4 valores atípicos).</p>
<formula>Mediana: z′<sub>i,j</sub> = med { z<sub>i+k, j+l</sub> : |k|, |l| ≤ h }</formula>
<formula>Mínimo / Máximo: z′<sub>i,j</sub> = min (max) { z<sub>i+k, j+l</sub> : |k|, |l| ≤ h }</formula>
<formula>Reducción conservadora de ruido: z′<sub>i,j</sub> = min( max(z<sub>i,j</sub>, m<sub>−</sub>), m<sub>+</sub> )</formula>
<p>con <i>m</i><sub>−</sub>, <i>m</i><sub>+</sub> el valor más bajo y el más alto de la ventana <b>sin</b> el propio
píxel: un píxel solo cambia si queda fuera del rango de todos sus vecinos.</p>
<p><b>Kuwahara</b>: los cuatro cuadrados <i>Q</i><sub>1</sub> … <i>Q</i><sub>4</sub> de <i>s</i> × <i>s</i> píxeles,
<i>s</i> = <i>h</i> + 1, que tienen el píxel como esquina (arriba a la izquierda, arriba a la derecha, abajo a la izquierda,
abajo a la derecha), cada uno con su media y su varianza</p>
<formula>μ<sub>q</sub> = (1/s²) Σ<sub>Qq</sub> z, &nbsp;&nbsp; v<sub>q</sub> = (1/s²) Σ<sub>Qq</sub> z² −
μ<sub>q</sub>², &nbsp;&nbsp; z′<sub>i,j</sub> = μ<sub>q*</sub> con q* = argmin<sub>q</sub> v<sub>q</sub></formula>
<p>— la media del cuadrado que no cruza un borde (más allá de los bordes de la imagen, los píxeles se reflejan).</p>
<p><b>Resultado</b>: una imagen en la misma unidad; los píxeles sin datos siguen sin datos.</p>
</how>
"""),
    'process.remove-lines': (
        'e4a686c083',
        'Eliminar líneas, cicatrices y manchas',
        'Reparar líneas de barrido defectuosas elegidas a mano, rayas halladas automáticamente, y manchas o polvo rodeados con el ratón.',
        """
<h3>Eliminar líneas</h3>
<p><m>Procesar ▸ Eliminar líneas ▸ Eliminar líneas</m>: el deslizador vertical a la izquierda de la imagen (o un clic sobre ella) elige la
primera línea, <i>Número de líneas</i> cuántas, y la barra superior (dos tiradores; <code>|&lt;</code> / <code>&gt;|</code>: hasta los
bordes) las columnas.  Las líneas elegidas se tiñen pero siguen visibles, y unas flechas las señalan; su color es el que
más destaca sobre la paleta de la imagen.  <i>Estilo de eliminación</i>: <b>Set Zero</b> (el cero de los valores mostrados) o
<b>Promedio</b> (las líneas de arriba y de abajo, interpoladas a través).  La imagen es una <b>vista previa en vivo</b>: las líneas teñidas
se muestran ya reparadas mientras las mueve, de modo que una línea con picos desaparece en cuanto se sitúan sobre ella — pero no se conserva nada hasta
<i>Aplicar</i>; después pueden elegirse otras; <i>Deshacer último</i> / <i>Rehacer siguiente</i>.  <i>OK</i> aplica a la imagen las eliminaciones
aplicadas (un solo paso: <k>Ctrl+Z</k> lo deshace), <i>Crear ventana</i> abre el resultado en una ventana nueva; las líneas solo
previsualizadas, nunca aplicadas, se descartan.  La imagen promedia las líneas que comparten un píxel de pantalla, como hace la ventana de
imagen, de modo que nunca se salta una única línea defectuosa.</p>
<p><m>Procesar ▸ Eliminar líneas ▸ Eliminación múltiple de líneas</m>: elija primero las imágenes; se eliminan las mismas líneas de
cada una.</p>
<h3>Eliminar líneas automáticamente</h3>
<p><m>Procesar ▸ Eliminar líneas ▸ Eliminar líneas automáticamente</m> encuentra por sí mismo los <b>saltos de línea</b> — bandas de una a unas pocas líneas
de barrido que quedan más altas o más bajas que <i>tanto</i> la línea de arriba como la de abajo (un cambio de punta durante unas pocas líneas) —
y los elimina como lo hace Eliminar líneas.  <i>Width of the jumps</i>: la banda más ancha corregida, en líneas; <i>Estilo de
eliminación</i>: <b>Set Zero</b> o <b>Promedio</b>.  <i>Observar</i>: <b>Whole lines</b> (cada línea comparada con sus
vecinas mediante la mediana sobre la línea, de modo que los átomos, adsorbatos y escalones que contiene no cuentan) o <b>Parts of lines</b>
(la mediana móvil sobre <i>Longitud mínima</i> píxeles a lo largo de cada línea: un salto que empieza o termina dentro de una línea, y solo se elimina
esa parte).  <i>Umbral</i>: cuánto deben desviarse las líneas, en unidades del <b>ruido de línea</b> mostrado bajo la
configuración; <i>Saltos</i>: hacia arriba y hacia abajo, solo hacia arriba, solo hacia abajo; <i>También la primera y la última línea</i>.  La imagen izquierda tiñe los
saltos hallados, la derecha muestra la imagen sin ellos; el gráfico da la desviación de cada línea con el umbral
en trazo discontinuo (los saltos en rojo); la lista da cada salto — desmarque uno para conservarlo, haga clic en uno para contornearlo (un clic en la
imagen elige el salto que hay allí).  OK los elimina de la imagen (un solo paso, <k>Ctrl+Z</k>), <i>Crear ventana</i> abre
el resultado en una ventana nueva; la configuración se recuerda.  <m>Procesar ▸ Eliminar líneas ▸ Eliminación automática múltiple de líneas</m>:
elija primero las imágenes; los saltos propios de cada una se buscan con la misma configuración y se eliminan.</p>
<h3>Eliminar cicatrices</h3>
<p><m>Procesar ▸ Eliminar líneas ▸ Eliminar cicatrices</m>: <b>cicatrices</b> — tramos de una a <i>Ancho máximo</i> líneas de barrido que
destacan respecto a las líneas de arriba y de abajo (un cambio momentáneo de la punta, una ráfaga de ruido) en más de <i>Umbral</i> ×
la diferencia típica entre líneas vecinas, a lo largo de al menos <i>Longitud mínima</i> píxeles; <i>Bright and dark</i>,
<i>Bright</i> o <i>Dark</i>.  Se encuentran automáticamente (en blanco en la imagen izquierda) y se sustituyen por los valores
interpolados a través de ellas (imagen derecha).  OK sobre la imagen, <i>Crear ventana</i>; la configuración se recuerda.  El
botón <i>Ayuda</i> de la ventana también lo explica.</p>
<h3>Eliminar manchas</h3>
<p><m>Procesar ▸ Eliminar líneas ▸ Eliminar manchas</m> (una herramienta del ratón): arrastre un rectángulo alrededor de cada mancha, grano de polvo o defecto;
un <b>clic derecho</b> rellena de forma suave las elipses inscritas en los rectángulos a partir de los píxeles que las rodean, sobre la imagen
(<k>Ctrl+Z</k>).  <k>Backspace</k> quita el último rectángulo, <k>Esc</k> cancela.</p>
<how>
<p><b>Datos usados</b>: la imagen tal como se muestra, <i>z</i><sub>i,j</sub>, con las líneas <i>j</i> contadas desde arriba.</p>
<p><b>Eliminar líneas</b>, un bloque de <i>m</i> líneas <i>j</i><sub>0</sub> … <i>j</i><sub>0</sub> + <i>m</i> − 1 entre las
columnas elegidas.  <i>Promedio</i>: con <i>A</i> = la línea <i>j</i><sub>0</sub> − 1 (justo encima) y <i>B</i> = la línea
<i>j</i><sub>0</sub> + <i>m</i> (justo debajo),</p>
<formula>z′<sub>i, j0+k</sub> = (1 − t<sub>k</sub>) · z<sub>i,A</sub> + t<sub>k</sub> · z<sub>i,B</sub>, &nbsp;&nbsp;
t<sub>k</sub> = (k + 1)/(m + 1), &nbsp; k = 0 … m − 1</formula>
<p>(en un borde de la imagen se copia la única línea vecina).  <i>Set Zero</i>: <i>z</i>′ = el valor mostrado como cero.</p>
<p><b>Eliminar cicatrices</b>.  El <b>ruido entre líneas</b> es la desviación típica robusta de las diferencias a lo largo de las
columnas,</p>
<formula>σ<sub>L</sub> = 1.4826 · med | d − med d |, &nbsp;&nbsp; d = z<sub>i,j+1</sub> − z<sub>i,j</sub> (todos los píxeles)</formula>
<p>que las propias cicatrices no inflan.  Para cada anchura de banda <i>w</i> = 1 … <i>Ancho máximo</i> y cada columna
<i>i</i>, la banda de líneas <i>j</i> … <i>j</i> + <i>w</i> − 1 es una cicatriz <b>brillante</b> donde
min<sub>banda</sub> <i>z</i> − max(<i>z</i><sub>encima</sub>, <i>z</i><sub>debajo</sub>) &gt; <i>T</i> σ<sub>L</sub>, y una
<b>oscura</b> donde min(<i>z</i><sub>encima</sub>, <i>z</i><sub>debajo</sub>) − max<sub>banda</sub> <i>z</i> &gt; <i>T</i>
σ<sub>L</sub> (<i>T</i> = <i>Umbral</i>; encima = la línea <i>j</i> − 1, debajo = la línea <i>j</i> + <i>w</i>).  Solo se conservan las series de al
menos <i>Longitud mínima</i> píxeles así a lo largo de una línea; la primera y la última línea nunca son cicatrices.  Cada píxel de cicatriz
se sustituye luego, columna a columna, por la interpolación lineal entre los píxeles más cercanos por encima y por debajo de él
que no son cicatrices.</p>
<p><b>Eliminar líneas automáticamente</b> (saltos de línea).  La diferencia entre las líneas <i>j</i> + <i>g</i> y <i>j</i> se toma como</p>
<formula>D<sub>g</sub>(j) = med<sub>i</sub> (z<sub>i,j+g</sub> − z<sub>i,j</sub>) &nbsp;&nbsp; (Whole lines)</formula>
<p>o, para <i>Parts of lines</i>, como la mediana móvil de <i>z</i><sub>i,j+g</sub> − <i>z</i><sub>i,j</sub> sobre
<i>L</i> = <i>Longitud mínima</i> píxeles a lo largo de la línea (un valor por píxel).  Se resta de cada diferencia una inclinación a lo largo de Y,
<i>s</i> = med<sub>j</sub> <i>D</i><sub>1</sub>(<i>j</i>) (<i>g</i>·<i>s</i>).  Para una banda de
<i>w</i> líneas que empieza en <i>j</i>, cada una de sus líneas <i>j</i> + <i>k</i> se compara con la línea situada encima de la banda y
con la situada debajo:</p>
<formula>a<sub>k</sub> = D<sub>k+1</sub>(j − 1) − (k + 1)s, &nbsp;&nbsp; b<sub>k</sub> = −D<sub>w−k</sub>(j + k) + (w −
k)s</formula>
<formula>arriba: U = min<sub>k</sub> min(a<sub>k</sub>, b<sub>k</sub>) &gt; 0, &nbsp;&nbsp; abajo: V = max<sub>k</sub>
max(a<sub>k</sub>, b<sub>k</sub>) &lt; 0</formula>
<p>La banda es un salto cuando |<i>U</i>| (o |<i>V</i>|) &gt; <i>T</i> σ<sub>J</sub> — todas las líneas de la banda desviadas respecto a
<b>ambas</b> vecinas, con un mismo signo, de modo que un escalón duradero (desviado respecto a una sola vecina) nunca es un salto.  El
<b>ruido de línea</b> es</p>
<formula>σ<sub>J</sub> = max( 1.4826 · MAD de (D<sub>1</sub> − s), &nbsp; 1.2533 · σ<sub>L</sub> / √n )</formula>
<p>con <i>n</i> = <i>N</i><sub>x</sub> (líneas enteras) o <i>L</i> (partes): nunca por debajo de la dispersión que tiene la mediana de
<i>n</i> píxeles de solo ruido.  El gráfico muestra el mayor |<i>U</i>| o |<i>V</i>| / σ<sub>J</sub> de cada línea; la
lista da el desplazamiento de cada salto, la mediana de <i>z</i> menos las líneas interpoladas a través de él.  Los saltos hallados se
eliminan luego como lo hace Eliminar líneas (Promedio o Set Zero).</p>
<p><b>Eliminar manchas</b> e <b>Interpolar datos enmascarados</b>: los píxeles dentro de las elipses (o de la máscara) se hallan
resolviendo la <b>ecuación de Laplace</b> discreta ∇²<i>z</i> = 0 con los píxeles que los rodean como contorno: cada píxel rellenado
es igual a la media de sus 4 vecinos (izquierda, derecha, arriba, abajo; los que tienen datos o están también rellenados),</p>
<formula>n<sub>p</sub> · z<sub>p</sub> − Σ<sub>q ∈ vecinos(p)</sub> z<sub>q</sub> = 0 &nbsp;&nbsp; para cada píxel rellenado p</formula>
<p>una ecuación lineal por píxel, con los vecinos conocidos pasados al segundo miembro, resuelta directamente (matriz dispersa).  Es
la superficie más suave que enlaza con su entorno, sin protuberancias ni hundimientos propios; un área sin ningún píxel conocido junto
a ella queda sin datos.</p>
<p><b>Resultado</b>: la imagen con los píxeles sustituidos, en la misma unidad (un paso en la barra de procesamiento).</p>
</how>
<note>Los datos eliminados se inventan a partir de su entorno: dígalo cuando publique una imagen reparada de esta manera.</note>
"""),
    'process.mask': (
        '47417a9f4f',
        'Máscaras',
        'Marcar píxeles para tratarlos aparte — por valor, como valores atípicos o dibujados — y luego rellenarlos, nivelar fuera de ellos o usarlos como granos.',
        """
<p>Una <b>máscara</b> marca píxeles de una imagen: se dibujan en rojo sobre el mapa (<m>Procesar ▸ Máscara ▸ Mostrar máscara</m> oculta
el rojo; la máscara se conserva), y se guarda con la ventana y sus duplicados.</p>
<h3>Editor de máscaras</h3>
<p><m>Procesar ▸ Máscara ▸ Editor de máscaras</m> (una mancha roja) — marque los píxeles:</p>
<ul>
<li><b>por encima</b>, <b>por debajo</b> o <b>entre</b> niveles (<i>Otsu</i> propone el nivel que mejor divide los valores en
dos);</li>
<li>los <b>valores atípicos</b>: píxeles más alejados que <i>k</i> × la desviación típica de la mediana de los 5 × 5 píxeles que los
rodean (picos, píxeles defectuosos);</li>
<li><b>rectángulos</b> o <b>elipses</b> dibujados con el ratón, tantos como quiera.</li>
</ul>
<p>Cada nueva marca se <i>Combinar</i> con la máscara: sustituirla, añadirse a ella, quitarse de ella, conservar la parte común.  Luego
<i>Expandir</i> / <i>Contraer</i> en píxeles, <i>Rellenar huecos</i>, <i>Eliminar menores que</i> n píxeles, <i>Invertir</i>, <i>Limpiar</i>,
<i>Deshacer</i>.  OK entrega la máscara a la imagen.  El botón <i>Ayuda</i> de la ventana lo resume.</p>
<h3>Uso de la máscara</h3>
<ul>
<li><m>Procesar ▸ Máscara ▸ Interpolar datos enmascarados</m>: los píxeles enmascarados se rellenan de forma suave a partir de los píxeles que los rodean
(ecuación de Laplace, como en Eliminar manchas) — p. ej. defectos, polvo.</li>
<li><m>Procesar ▸ Máscara ▸ Plano fuera de la máscara</m> / <m>Ajustar 2.º orden fuera de la máscara</m>: el plano o la superficie de 2.º orden
ajustados a los píxeles <i>fuera</i> de la máscara — p. ej. el sustrato entre partículas — se restan de toda la
imagen.</li>
<li>[[analysis.grains]] puede tomar las partes de la máscara como sus granos (y devolver sus granos como máscara).</li>
<li><m>Procesar ▸ Máscara ▸ Eliminar máscara</m>: la imagen sin su máscara.</li>
</ul>
<p>Las tres primeras actúan sobre la imagen (Deshacer: <k>Ctrl+Z</k>).</p>
<how>
<p><b>Datos usados</b>: la imagen tal como se muestra, <i>z</i><sub>i,j</sub>; la máscara es un valor verdadero / falso por píxel.</p>
<p><b>Niveles</b>: <i>above</i> marca <i>z</i> ≥ bajo, <i>below</i> <i>z</i> ≤ alto, <i>between</i> bajo ≤ <i>z</i> ≤
alto.</p>
<p><b>Nivel de Otsu</b>: los valores se ponen en un histograma de 256 intervalos entre su mínimo y su máximo (intervalo <i>b</i>:
<i>n</i><sub>b</sub> píxeles, centro <i>c</i><sub>b</sub>).  Para una división tras el intervalo <i>t</i>, con
ω(<i>t</i>) = Σ<sub>b≤t</sub> <i>n</i><sub>b</sub>, μ(<i>t</i>) = Σ<sub>b≤t</sub> <i>n</i><sub>b</sub><i>c</i><sub>b</sub> y
los totales <i>N</i>, μ<sub>T</sub>, la varianza <b>entre</b> los dos grupos es</p>
<formula>σ<sub>B</sub>²(t) ∝ [ μ<sub>T</sub> ω(t) − μ(t) N ]² / [ ω(t) (N − ω(t)) ] &nbsp;&nbsp; (= ω<sub>0</sub>ω<sub>1</sub>(μ<sub>0</sub> −
μ<sub>1</sub>)², los pesos y las medias de los grupos)</formula>
<p>y el nivel es el borde superior del intervalo <i>t</i> que la maximiza (el centro de los intervalos cuando varios son iguales,
como entre dos grupos bien separados) — de forma equivalente, la división que minimiza la dispersión dentro de cada grupo.</p>
<p><b>Valores atípicos</b>: con <i>d</i><sub>i,j</sub> = <i>z</i><sub>i,j</sub> − med<sub>5×5</sub>(<i>z</i>)<sub>i,j</sub> (la
mediana de los 5 × 5 píxeles circundantes) y σ̂ = 1.4826 · med |<i>d</i>| sobre la imagen, se marcan los píxeles con |<i>d</i>| &gt; <i>k</i>
σ̂.</p>
<p><b>Expandir</b> / <b>Contraer</b> en <i>p</i> píxeles: una dilatación / erosión binaria con un disco de los píxeles (<i>u</i>,
<i>v</i>) con <i>u</i>² + <i>v</i>² ≤ <i>p</i>² + <i>p</i> (el borde de la imagen no contrae la máscara).  <b>Rellenar huecos</b>
marca las regiones no marcadas encerradas por la máscara; <b>Eliminar menores que</b> descarta las partes (píxeles conectados a lo largo de X o
de Y) con menos píxeles.  <b>Combinar</b>: sustituir; añadir = unión (antigua ∨ nueva); quitar = diferencia (antigua ∧ ¬nueva); conservar la
parte común = intersección (antigua ∧ nueva).</p>
<p><b>Interpolar datos enmascarados</b>: ecuación de Laplace, como en Eliminar manchas ([[process.remove-lines]]).  <b>Plano / Ajuste de 2.º orden
fuera de la máscara</b>: la superficie de mínimos cuadrados de [[process.plane]] con Ω = los píxeles fuera de la máscara, restada de
cada píxel.</p>
</how>
<example title="Nivelar entre nanopartículas">
<p>Las partículas inclinan un plano global.  Editor de máscaras ▸ <i>above</i> el nivel de Otsu ▸ Marcar, <i>Expandir</i> 2 píxeles (sus
bordes), OK; luego Máscara ▸ Plano fuera de la máscara: el sustrato queda plano, y las alturas de las partículas se miden respecto a él.</p>
</example>
"""),
    'process.zoom': (
        'e13a213421',
        'Zoom, Zoom múltiple, Zoom centrado y Zoom poligonal',
        'Recortar un área de una imagen en una ventana nueva; la misma área de varias imágenes a la vez; un área de un tamaño escrito alrededor de un centro; un área con forma (círculo, elipse, polígono, estrella).',
        """
<p><m>Procesar ▸ Zoom</m>: una cruz azul sigue al ratón sobre la imagen; <b>arrastre el área</b> con el botón izquierdo (un
rectángulo discontinuo; <k>Shift</k>: un cuadrado) y suelte — el área se abre en una ventana nueva "… (zoom)": la imagen <b>tal como se
muestra</b> (con su procesamiento aplicado, todos los canales) recortada a los píxeles que cubre el área, su marco, esa parte de la
imagen, la misma paleta, y sus colores repartidos sobre los valores ampliados.  <k>Esc</k>, un clic derecho o volver a elegir Zoom cancela.
En una ventana de rejilla, los espectros del área se abren como una rejilla nueva; en una ventana de línea, como una línea nueva.</p>
<p><m>Procesar ▸ Zoom múltiple</m>: elija primero las imágenes que se ampliarán juntas (<i>SPM IMAGE Selection</i>: miniaturas de las imágenes
abiertas); luego arrastre el área sobre la imagen activa — se muestra también sobre las imágenes elegidas, y cada una se abre ampliada en su propia
ventana.  El área es el mismo lugar en todas las imágenes: las mismas coordenadas (nm) para imágenes con longitudes, y si no, el
mismo lugar del marco; una imagen a la que no llega el área se omite.</p>
<p><m>Procesar ▸ Zoom centrado</m> (su propio botón, a la derecha de Zoom): un área del <b>tamaño escrito</b> a lo largo de X y de Y (un
rectángulo; al principio la mitad de la imagen) alrededor de un <b>centro</b> — al principio el centro de la imagen, escrito, o <i>Clic en la
imagen</i>: un clic (o un arrastre) sobre la imagen lo pone allí, un clic derecho termina —, o el área discontinua <b>arrastrada sobre
la imagen</b> mientras la ventana está abierta (sobre ella, el puntero muestra cuatro flechas): su centro y los números de la ventana la
siguen.  Un <b>lado</b> del área arrastrado (el puntero ↔ o ↕ sobre él; una esquina: sus dos lados) llega tan lejos del
centro como el ratón, píxel a píxel — ese lado solo (se elige <i>Fijar cada lado</i>), o con <k>Shift</k> los dos lados de su eje,
simétricos respecto al centro.  <i>Simétrico respecto al centro</i>: la mitad
del tamaño a cada lado; <i>Fijar cada lado</i>: hasta dónde llega el área desde el centro hacia −X y +X (columna X, filas −
y +), −Y y +Y.  <i>Mantener cuadrado</i> (bajo los tamaños; desactivado al principio): el tamaño a lo largo de Y sigue al
tamaño a lo largo de X y viceversa — escrito, o un lado o una esquina del área arrastrados sobre la imagen (la esquina
opuesta no se mueve) — y el área toma tantos píxeles en cada eje; desactivado, cada uno el suyo.  Solo donde X e Y están
en una misma unidad (imágenes y películas, mapas de rejilla, QPI y de imagen dependiente de la puerta).  El área se muestra sobre la imagen a medida que se ajusta (la cruz azul en su centro, un rectángulo discontinuo alrededor
de los píxeles que toma), con su tamaño en nm y en píxeles; un área que sobrepasa la imagen se recorta en sus bordes.
<b>Aceptar</b> la abre como Zoom y cierra la ventana; <b>Aplicar</b> la abre y mantiene la ventana abierta para otra área.  Funciona en
las mismas ventanas que Zoom — imágenes y películas, mapas de rejilla, QPI y de imagen dependiente de la puerta, mapas de línea, de STS
dependiente de la puerta y de dispersión —, en las unidades de sus ejes (p. ej. distancia y bias).</p>
<p><m>Procesar ▸ Zoom poligonal</m> (en la lista del botón Zoom centrado): la parte de la imagen dentro de una <b>forma</b> — un
círculo (radio), una elipse (semiejes <i>a</i>, <i>b</i>), un rectángulo (ancho, altura), un polígono regular (3 … 24
lados: un triángulo, un cuadrado, un hexágono…) o una estrella (3 … 24 puntas, un radio interior) — alrededor de un centro (al
principio el de la imagen, o escrito), girada un ángulo.  La forma se dibuja sobre la imagen a medida que se ajusta; <b>arrástrela</b>
por dentro para moverla, arrastre su <b>borde</b> para agrandarla o reducirla alrededor de su centro.  Aceptar o Aplicar abre su
recuadro en una ventana nueva "… (circle zoom)", con los píxeles fuera de la forma en <i>No data (blank)</i> — o puestos a
<i>Zero</i>, o a la <i>Mean inside the shape</i> (p. ej. antes de una FFT 2D).  En imágenes y películas (todos los fotogramas) y en
los mapas de las ventanas de rejilla, QPI e imagen dependiente de la puerta (los espectros dentro de la forma; los demás sin datos);
no en mapas de línea, ni en mapas cuyos X e Y no están en una misma unidad.</p>
<how>
<p><b>Datos usados</b>: la imagen tal como se muestra (todos los canales) y el rectángulo arrastrado, ajustado a los píxeles que cubre:
columnas <i>i</i><sub>0</sub> … <i>i</i><sub>0</sub> + <i>n</i><sub>x</sub> − 1, líneas <i>j</i><sub>0</sub> …
<i>j</i><sub>0</sub> + <i>n</i><sub>y</sub> − 1.</p>
<p><b>Cálculo</b>: una copia simple, sin interpolación:</p>
<formula>z′<sub>i,j</sub> = z<sub>i0+i, j0+j</sub>, &nbsp;&nbsp; i = 0 … n<sub>x</sub> − 1, &nbsp; j = 0 … n<sub>y</sub> − 1</formula>
<p>El marco nuevo mide <i>n</i><sub>x</sub>Δ<i>x</i> × <i>n</i><sub>y</sub>Δ<i>y</i> y se sitúa donde está el área sobre la muestra,
de modo que las barras de escala, los perfiles y las marcas de localización siguen siendo correctos.  El zoom múltiple lleva el área a otra imagen por las
mismas coordenadas (imágenes con longitudes en una misma unidad), y si no, por las mismas fracciones del marco:
<i>x</i>′ = <i>x</i>′<sub>0</sub> + (<i>x</i> − <i>x</i><sub>0</sub>) · <i>W</i>′/<i>W</i> (e igual para <i>y</i>).</p>
<p><b>Zoom centrado</b>: el área de <i>x</i><sub>c</sub> − <i>a</i><sub>−</sub> a <i>x</i><sub>c</sub> +
<i>a</i><sub>+</sub> (simétrico: <i>a</i><sub>−</sub> = <i>a</i><sub>+</sub> = la mitad del tamaño) e igual a lo largo de <i>y</i>;
cada borde va al borde de píxel más cercano, <i>i</i><sub>0</sub> = ⌊(<i>x</i><sub>c</sub> − <i>a</i><sub>−</sub> −
<i>x</i><sub>0</sub>)/Δ<i>x</i> + ½⌋, de modo que un tamaño de <i>n</i> píxeles toma <i>n</i> píxeles; luego se recorta a la
imagen.  Con <i>Mantener cuadrado</i>, cada eje toma el número entero de píxeles más cercano al tamaño <i>s</i>, <i>n</i> =
⌊<i>s</i>/Δ<i>x</i> + ½⌋, alrededor del centro del área — tantos en X como en Y dondequiera que esté el cuadrado.</p>
<p><b>Zoom poligonal</b>: un píxel pertenece a la forma cuando su centro está dentro de ella (un círculo, una elipse:
(<i>u</i>/<i>a</i>)² + (<i>v</i>/<i>b</i>)² ≤ 1 en los ejes propios de la forma; un polígono, una estrella: dentro de su contorno);
la imagen nueva es el recuadro de esos píxeles, los demás puestos como se haya elegido (sin datos: fuera del procesamiento).</p>
<p><b>Resultado</b>: la barra de procesamiento indica p. ej. <i>Processed before: global plane subtracted → zoom 133×126 px at column
119, row 124</i>.  Para cambiar el número de píxeles, use [[process.geometry]] ▸ Redimensionar.</p>
</how>
<tip>La rueda del ratón también amplía la vista de una ventana — sin crear una imagen nueva.  Zoom (la herramienta) sirve para una imagen nueva
de una parte, p. ej. para procesarla o analizarla por separado.</tip>
"""),
    'process.profile': (
        '6c12cb27f2',
        'Perfiles',
        'Dibujar líneas sobre una imagen para obtener los valores a lo largo de ellas; editarlas, copiarlas, rotarlas; radio de influencia; varias imágenes a la vez.',
        """
<p><m>Procesar ▸ Perfil</m>: haga clic en el <b>inicio</b> de una línea sobre la imagen y luego en su <b>final</b> (<k>Shift</k>: horizontal o
vertical).  El perfil se abre de inmediato en una ventana de curvas "Profile 1 from …" junto a la imagen.  Dibuje tantas líneas como
quiera: cada una obtiene su ventana numerada, y su línea permanece sobre la imagen hasta que se cierra esa ventana.  <k>Esc</k> descarta
la línea empezada; <k>Esc</k> otra vez, un clic derecho o volver a elegir Perfil termina.</p>
<h3>Las líneas siguen siendo editables</h3>
<ul>
<li>Arrastre uno de sus puntos (el cuadrado amarillo es el inicio; <k>Shift</k>: horizontal o vertical) o la línea entera:
el perfil la sigue de inmediato.  Los perfiles también siguen el procesamiento de la imagen (p. ej. un plano aplicado después).</li>
<li><b>Teclas de flecha</b>, para colocar una línea con precisión: la última línea dibujada — o pulsada, arrastrada — se mueve un píxel de la
imagen (<k>Shift</k>: diez), hasta los bordes; si se hizo clic en uno de sus puntos, solo ese punto (su cuadrado se dibuja
más grande).  Un clic en otro lugar del mapa devuelve las teclas de flecha al mapa (p. ej. el punto del espectro de una rejilla).</li>
<li>El perfil activo (el último usado) se dibuja en verde, los demás en el color predeterminado.</li>
<li><b>Haga clic derecho en una línea</b> para abrir su menú: <i>Añadir punto</i> (un segmento más) / <i>Eliminar punto</i>; <i>Cambiar el color del perfil activo /
predeterminado</i>; <i>Copiar perfil</i> / <i>Pegar perfil</i> (la misma línea en otra imagen — también <m>Edición ▸
Pegar perfil</m>, <k>Ctrl+Shift+V</k>); <i>Eliminar perfil</i> (también <k>Delete</k>); <i>Medir distancia</i> (longitud,
ángulo, ΔX, ΔY, ΔZ); <i>Rotar perfil</i> (alrededor de su centro); <i>Voltear horizontalmente / verticalmente</i>; <i>Activar / desactivar
el radio de influencia</i> con <i>Maximum / Minimum / Average</i>; <i>Mostrar puntos seleccionados</i>; <i>Copiar XYZ al
portapapeles</i>.</li>
<li>Mientras la ventana del perfil mide dos puntos (Barra de herramientas de curvas ▸ Medir dos puntos), la línea muestra dónde están
(cruces blancas 1 y 2).</li>
</ul>
<p><m>Procesar ▸ Perfil múltiple</m>: elija primero las imágenes; las líneas dibujadas sobre la imagen activa se muestran sobre las
demás, y cada imagen obtiene su propia ventana de perfil (<i>Mosaico automático para perfiles múltiples</i> las dispone en mosaico).  Los perfiles de
varias imágenes pueden ponerse en un mismo gráfico con [[curves.combine]] ▸ Fusionar curvas.</p>
<how>
<p><b>Datos usados</b>: la imagen <b>tal como se muestra</b> (con el procesamiento y la Z relativa), y la línea de
<b>P</b><sub>0</sub> = (<i>c</i><sub>0</sub>, <i>r</i><sub>0</sub>) a <b>P</b><sub>1</sub> = (<i>c</i><sub>1</sub>,
<i>r</i><sub>1</sub>) en píxeles (fraccionarios; el píxel (<i>i</i>, <i>j</i>) tiene su centro en (<i>i</i>, <i>j</i>)).</p>
<p><b>Puntos</b>: uno por cada píxel atravesado,</p>
<formula>n = round( √((c<sub>1</sub> − c<sub>0</sub>)² + (r<sub>1</sub> − r<sub>0</sub>)²) ) + 1 &nbsp;(al menos 2), &nbsp;&nbsp;
<b>P</b><sub>k</sub> = <b>P</b><sub>0</sub> + (k/(n − 1)) (<b>P</b><sub>1</sub> − <b>P</b><sub>0</sub>)</formula>
<p><b>Valores</b>, interpolados <b>bilinealmente</b> entre los cuatro centros de píxel más cercanos: con <i>i</i> = ⌊<i>c</i>⌋,
<i>j</i> = ⌊<i>r</i>⌋, <i>u</i> = <i>c</i> − <i>i</i>, <i>v</i> = <i>r</i> − <i>j</i>,</p>
<formula>z(c, r) = (1−u)(1−v) z<sub>i,j</sub> + u(1−v) z<sub>i+1,j</sub> + (1−u)v z<sub>i,j+1</sub> + uv z<sub>i+1,j+1</sub></formula>
<p>(el medio píxel entre los centros exteriores y el borde toma los valores de los píxeles del borde; los puntos fuera de la imagen no tienen
datos).  Con un <b>radio de influencia</b> <i>R</i> (en píxeles), cada punto toma en su lugar el máximo, el mínimo o la media de
los píxeles cuyos centros están a menos de <i>R</i> de <b>P</b><sub>k</sub>: {<i>z</i><sub>i,j</sub> : (<i>i</i> −
<i>c</i><sub>k</sub>)² + (<i>j</i> − <i>r</i><sub>k</sub>)² ≤ <i>R</i>²} — p. ej. las cimas de los átomos a lo largo de una fila
(<m>Archivo ▸ Configuración</m> ▸ <i>Configuración del perfil</i> fija el radio).  Una línea de varios segmentos se muestrea segmento a segmento,
con los puntos compartidos una sola vez.</p>
<p><b>Resultado</b>: los valores frente a la distancia desde el inicio,</p>
<formula>s<sub>k</sub> = (k/(n − 1)) · L, &nbsp;&nbsp; L = √( ((c<sub>1</sub> − c<sub>0</sub>)Δx)² + ((r<sub>1</sub> −
r<sub>0</sub>)Δy)² )</formula>
<p>en la unidad de longitud de la imagen.  En una imagen con ejes propios (p. ej. polarización frente a línea), una línea horizontal o vertical
se traza frente a ese eje.  Su pestaña <i>Información</i> indica la línea (desde, hasta, longitud, ángulo) y el procesamiento.</p>
</how>
<example title="El periodo de una red">
<p>Dibuje un perfil a lo largo de una fila de átomos que abarque diez periodos; Barra de herramientas de curvas ▸ Medir dos puntos sobre el primer y el
undécimo máximo: ΔX / 10 es el periodo.  Para el valor más preciso, mida en su lugar el pico de Bragg en la FFT 2D
([[process.fft]]).</p>
</example>
"""),
    'process.fft': (
        'b793a9e30c',
        'Filtro FFT 2D y densidad espectral de potencia',
        'La transformada de Fourier de una imagen: ver y medir periodicidades, filtrar frecuencias para quitarlas o conservarlas, y la densidad espectral de potencia.',
        """
<p><m>Procesar ▸ 2D FFT</m> abre la ventana <i>2D FFT filter</i> de la imagen activa, del mapa de una espectroscopía en línea
tal como se muestra, o del mapa de una <b>rejilla</b> (o pila QPI) en el valor de barrido mostrado: la imagen (arriba a la izquierda), su transformada
de Fourier (arriba a la derecha), la imagen filtrada (abajo a la izquierda) y, abajo a la derecha, una copia de la transformada sobre la que medir o
elegir frecuencias, y luego la transformada de la imagen filtrada.  Cada imagen conserva sus proporciones.  La ventana se abre
<b>junto a</b> su ventana de imagen (a su derecha, o si no a su izquierda) y permanece abierta junto a las demás; se abre siempre con las mismas
opciones.</p>
<h3>Seguir la ventana de imagen</h3>
<p>Con <b>Seguir la ventana de imagen</b> marcado (como al abrirse), la FFT 2D se mantiene sincronizada con la ventana de la que procede:</p>
<ul>
<li><b>La imagen</b>: la transformada se vuelve a calcular cada vez que esa ventana muestra otra cosa — un paso de procesamiento
aplicado o deshecho, otro canal, el siguiente fotograma de una película, el <b>siguiente mapa de una rejilla</b> (mueva su deslizador: la FFT 2D
del mapa en cada polarización), el procesamiento de un mapa de línea.  Las opciones, las áreas, los <b>filtros</b> (aplicados de nuevo a la
imagen nueva), el punto medido y el centro de la Window on image se mantienen: son frecuencias y lugares.  Con una imagen en
otras unidades, las áreas, los filtros y la medida desaparecen.</li>
<li><b>El cursor</b>: el ratón sobre el mapa de la ventana de imagen marca el mismo punto (una cruz blanca) sobre la imagen y
la imagen filtrada de aquí; el ratón sobre cualquiera de ellas lo marca en la otra y en el mapa.</li>
<li><b>El zoom</b>: amplíe el mapa, y la imagen y la imagen filtrada de aquí muestran la misma parte (las transformadas
siguen siendo las de la imagen entera — o las de la Window on image).</li>
</ul>
<p>Desmárquelo para conservar la imagen tal como estaba (al volver a marcarlo: la imagen tal como la muestra ahora su ventana).  Una vez cerrada la
ventana de imagen, la FFT 2D conserva su copia de la imagen, y la casilla queda en gris.</p>
<h3>Opciones</h3>
<ul>
<li><i>Normalization</i> de los colores: Linear, Logarithmic, Square root.  <i>FFT Display</i>: Modulus, Power Spectrum,
Real Part, Imaginary Part, Modulus (Power) (la densidad espectral de potencia), RMS, Phase.</li>
<li><i>FFT Type</i>: 2D-FFT (rellenada con ceros hasta una potencia de 2 puntos a lo largo de X y de Y); 1D-FFT de cada fila o columna
(rellenada igual); 1D-No Pad FT de cada fila o columna (sin relleno).</li>
<li><i>k convention</i>: 1/longitud de onda, 2π/longitud de onda o π/longitud de onda.  Los ejes k están en 1/Å para imágenes de menos de 20 nm de ancho,
y en 1/nm por encima.  <i>Zoom</i> ×1 … ×16 del centro; <i>Mostrar cruz central</i>.</li>
<li><i>Ventana</i>: la forma de las áreas de filtro (Rectangle, Ellipse, Blackman, Blackman-Harris, Hann 1/2/3,
Hamming).</li>
<li><b>Window on image</b>: la transformada de Fourier de una <b>parte</b> de la imagen — un dominio, el entorno de un defecto.
Una ventana centrada en un punto (<i>Disc</i>, o un peso que cae de 1 en el punto a 0 en su <i>Radio</i>: Hann,
Blackman…) multiplica la imagen antes de la transformada; <b>haga clic en la imagen</b> (arriba a la izquierda) para situar su centro, con su
círculo dibujado allí.  Las transformadas mostradas y medidas, la PSD y las ventanas creadas son las de la imagen así enventanada
(su Info indica la ventana); un filtro, con sus áreas elegidas sobre esa transformada, se aplica a la imagen entera.  <i>Ninguno</i>:
la imagen entera.  Para imágenes cuyos X e Y tienen una misma unidad.</li>
</ul>
<h3>Medir</h3>
<p>Haga clic en <b>Medir</b>: unas líneas blancas se cruzan en el punto bajo el ratón y en su imagen especular; <b>sin hacer clic</b>, su
k (kx, ky, ángulo) y el <b>periodo en el espacio real λ</b> (y la constante de red a = 2λ/√3 de una red hexagonal) siguen
al ratón en la barra de estado.  Un clic fija el punto.  <i>Calcular el máximo al medir</i>: se mide el punto más alto del
módulo dentro de un recuadro de <i>Tamaño de la ventana</i> píxeles alrededor del ratón, con precisión de una fracción de píxel.</p>
<h3>Filtro</h3>
<p>Haga clic en <b>Filtro</b>: pulse en el <b>centro</b> de una mancha y arrastre hacia fuera para dibujar un área (se añade su imagen especular:
la imagen filtrada sigue siendo real); un clic solo crea un área pequeña, <k>Shift</k> un círculo, <k>Backspace</k> quita la última.
Un <b>clic derecho</b> (o volver a pulsar Filtro) las aplica — <i>Pass</i>: solo se conservan las áreas; <i>Cortar</i>: se eliminan las áreas — y la
imagen filtrada aparece abajo a la izquierda.  Los filtros pueden sucederse; <i>Deshacer último filtro</i>, <i>Restablecer</i>.  <i>Crear
ventana</i> abre la transformada, la imagen filtrada (con su barra de procesamiento terminada p. ej. en <i>2D FFT filter: pass 3 areas</i>)
o su transformada.</p>
<p><b>Dynamic pass</b> y <b>Dynamic cut</b> (en la lista <i>Filtro</i>) muestran cómo se ve en el espacio real cada rasgo de la transformada,
sin crear ventanas: al elegirlos, Filtro se activa de inmediato, y la imagen filtrada (abajo a la izquierda) <b>sigue a las
áreas mientras se dibujan</b> — mientras se arrastra una (se vuelve a filtrar en cuanto el ratón se detiene), y cada vez que se
añade o se quita una (<k>Backspace</k>).  Arrastre sobre una mancha de Bragg tras otra y vea aparecer su propia onda; amplíe un
área para incluir sus satélites.  Mientras tanto, la transformada (abajo a la derecha) sigue como estaba.  El <i>Crear ventana</i> bajo
la imagen filtrada la abre <b>tal como se muestra</b> — su barra de procesamiento enumera los filtros y estas áreas —, y el que está bajo la
transformada, su transformada.  Un <b>clic derecho quita las áreas</b> y el dibujo vuelve a empezar (Filtro sigue activo; la
imagen filtrada vuelve a los filtros aplicados antes, si los hay).  Volver a pulsar <i>Filtro</i> conserva el filtro, como con Pass y
Cortar, y puede seguirle otro filtro.</p>
<tip>Dynamic pass sobre una sola mancha (y su imagen especular, siempre añadida) muestra una onda plana de la red; Dynamic
cut sobre la misma mancha muestra la imagen sin ella — p. ej. un moiré o una onda de densidad de carga eliminados mientras la red
atómica permanece.</tip>
<fig name="fft">Una red hexagonal con ruido y el centro de su FFT 2D (módulo, logarítmico): las seis manchas de Bragg.</fig>
<h3>Snap lattice</h3>
<p><b>Snap lattice</b> (en la lista <i>Filtro</i>) crea una [[analysis.lattice|red]] a partir de los picos de Bragg que usted
elige.  Haga clic en <b>Filtro</b> y dibuje un área alrededor de dos o tres picos de la red, de direcciones distintas, como
para un filtro (un clic solo crea un área pequeña): el pico de cada área queda <b>rodeado por un círculo de un color
propio</b>, también su imagen especular, y marcado con su <b>periodo en el espacio real</b>, p. ej. <i>λ = 7.188 Å</i> — la
distancia entre las filas de átomos.  Un <b>clic derecho</b> (o volver a pulsar Filtro) crea la red de esos picos y la
dibuja abajo a la izquierda sobre la <b>imagen tal cual</b> (sin filtrar), con las <b>filas de átomos de cada pico en su
color</b> — qué pico corresponde a qué filas; la barra de estado da su tipo, sus constantes y su rotación.  El <i>Crear
ventana</i> que está debajo abre la imagen con su red y sus filas: allí <m>Procesar ▸ Red</m> la mueve sobre los átomos,
conservando sus constantes y su rotación (<i>Bragg rows</i> muestra u oculta las filas).  <i>Deshacer último filtro</i>
quita la red, y un filtro aplicado después también la quita.  En una 2D-FFT de una imagen cuyas X e Y tienen una misma
unidad.</p>
<p>La red es <i>Hexagonal</i>, <i>Square</i>, <i>Rectangular</i> o <i>Centred rectangular</i> cuando esa red ideal se
mantiene sobre la medida en <b>toda la imagen</b> — a menos de una décima de la distancia entre vecinos en sus esquinas:
una red desviada un 1 % está desviada un periodo entero al cabo de 100 periodos; si no, se conserva <b>tal como se
mide</b> (<i>Oblique</i>, exactamente sus dos vectores) y la barra de estado indica a qué tipo se parece — elija ese tipo
en la ventana Lattice para obtener la red ideal.  Se coloca sobre un <b>sitio brillante</b> (un átomo) cerca del centro de
la imagen.  Un pico que no pertenece a la red de los demás (una mancha aislada) se descarta y se rodea en rojo; un área
alrededor de la imagen especular de un pico ya elegido es el mismo pico (su color).</p>
<tip>Bastan dos picos de Bragg de primer orden; un tercero (de una red hexagonal) u órdenes superiores hacen la red más
precisa.  Con una <i>Window on image</i>, la red es la de la parte de la imagen dentro de la ventana, colocada cerca de su
centro.</tip>
<h3>Densidad espectral de potencia</h3>
<p><b>Densidad espectral de potencia</b> abre la PSD frente a |k| en escalas logarítmicas (2D: promediada sobre anillos de |k|), con un
<b>ajuste lineal</b> de log PSD frente a log k sobre un rango que usted elige — su pendiente es el exponente de PSD ∝ k<sup>pendiente</sup>
(−2 − 2H para una superficie autoafín de exponente de Hurst H).  <i>Crear ventana PSD</i> la abre como curvas.</p>
<how>
<p><b>Datos usados</b>: la imagen tal como se muestra, <i>z</i><sub>i,j</sub>, con sus líneas tomadas de <b>abajo</b> arriba (de modo que
<i>k</i><sub>y</sub> apunte hacia arriba, como <i>k</i><sub>x</sub> apunta a la derecha); se resta su media y los píxeles sin datos se
ponen a 0:</p>
<formula>z̃<sub>i,j</sub> = z<sub>i,j</sub> − ⟨z⟩ &nbsp;(0 donde no hay datos)</formula>
<p>La imagen se transforma <b>tal cual</b> (sin ventana sobre ella: la opción <i>Ventana</i> solo da forma a las áreas de filtro)
— salvo que se elija una <b>Window on image</b>: a una distancia <i>r</i> de su centro, la imagen se multiplica por
<i>w</i>(<i>r</i>) = <i>W</i>(½ − ½ <i>r</i>/<i>R</i>) dentro del radio <i>R</i>, y por 0 más allá (<i>W</i>, la función de la
ventana, 1 en su centro; Disc: 1 dentro); la media que se resta antes es la media ponderada por ella,
Σ<i>w z</i> / Σ<i>w</i>, y los valores mostrados se dividen por Σ<i>w</i> en lugar de por <i>M</i> — una onda dentro de la ventana sigue
dando manchas de <i>a</i>/2.
<b>2D-FFT</b> y <b>1D-FFT</b> la rellenan con ceros hasta la siguiente potencia de 2 a lo largo de cada eje transformado
(<i>N</i>′ = 2<sup>⌈log₂ N⌉</sup>: 300 → 512); <b>1D-No Pad</b> no.</p>
<p><b>Transformada</b> (transformada rápida de Fourier, centrada de modo que <i>k</i> = 0 quede en el medio):</p>
<formula>F(u, v) = Σ<sub>i,j</sub> z̃<sub>i,j</sub> · exp[ −2πi (u·i/N′<sub>x</sub> + v·j/N′<sub>y</sub>) ], &nbsp;&nbsp;
k<sub>x</sub> = u / (N′<sub>x</sub>Δx), &nbsp; k<sub>y</sub> = v / (N′<sub>y</sub>Δy)</formula>
<p>con <i>u</i>, <i>v</i> de −<i>N</i>′/2 a <i>N</i>′/2 − 1; <i>k</i> está en 1/longitud de onda, multiplicado por 2π o π para las
otras <i>k conventions</i>.  Los tipos 1D transforman cada línea (o columna) por separado, solo con la suma sobre <i>i</i> (o <i>j</i>).
Una mancha en <b>k</b> es una modulación de periodo λ = 1/|<b>k</b>| (= 2π/|<b>k</b>| en la convención 2π) a lo largo de la
dirección de <b>k</b>; la mancha especular en −<b>k</b> es la misma onda.</p>
<p><b>Qué se muestra</b> (<i>M</i> = el número de píxeles transformados: <i>N</i><sub>x</sub><i>N</i><sub>y</sub>, o
<i>N</i><sub>x</sub> para filas 1D):</p>
<table cellspacing="0" cellpadding="3">
<tr><td>Modulus</td><td>|<i>F</i>| / <i>M</i> — una onda <i>a</i> cos(<b>k</b>·<b>r</b>) da dos manchas de altura
<i>a</i>/2</td></tr>
<tr><td>Power Spectrum</td><td>(|<i>F</i>| / <i>M</i>)²</td></tr>
<tr><td>Real / Imaginary Part</td><td>Re <i>F</i> / <i>M</i>, Im <i>F</i> / <i>M</i></td></tr>
<tr><td>Phase</td><td>arg <i>F</i>, en radianes (−π … π)</td></tr>
<tr><td>RMS</td><td>|<i>F</i>| / <i>M</i>: por el teorema de Parseval, √(Σ RMS²) es la rugosidad RMS de la imagen</td></tr>
<tr><td>Modulus (Power)</td><td>la PSD, |<i>F</i>|² Δ<i>x</i> Δ<i>y</i> / <i>M</i> (solo Δ<i>x</i> en 1D), en valor² ×
longitud² por unidad de área de <i>k</i></td></tr>
</table>
<p><i>Normalization</i> solo cambia los colores: Linear muestra el valor, Logarithmic su log₁₀ (los valores por debajo de
10<sup>−4</sup> × el mayor se muestran con el color más bajo), Square root su raíz.</p>
<p><b>Medir</b> con <i>Calcular el máximo</i>: el punto más alto del módulo en el recuadro, refinado a lo largo de cada eje mediante
el vértice de la parábola que pasa por él y sus dos vecinos (valores <i>a</i>, <i>b</i>, <i>c</i>):
δ = (<i>a</i> − <i>c</i>) / (2(<i>a</i> − 2<i>b</i> + <i>c</i>)) píxeles.  La barra de estado da
|<b>k</b>| = √(<i>k</i><sub>x</sub>² + <i>k</i><sub>y</sub>²), el ángulo atan2(<i>k</i><sub>y</sub>, <i>k</i><sub>x</sub>), el
periodo λ = 1/|<b>k</b>| (en el espacio real, sea cual sea la convención) y, para una red hexagonal, <i>a</i> = 2λ/√3.</p>
<p><b>Filtro</b>: cada área (y su imagen especular respecto a <i>k</i> = 0) tiene un peso <i>W</i>(<b>k</b>) entre 0 y 1;
las áreas que se solapan toman el mayor.  Rectangle y Ellipse: 1 dentro, 0 fuera.  Las demás ventanas: una elipse de
semiejes <i>A</i>, <i>B</i> alrededor de su centro (<i>k</i><sub>x0</sub>, <i>k</i><sub>y0</sub>), con</p>
<formula>ρ = √( ((k<sub>x</sub> − k<sub>x0</sub>)/A)² + ((k<sub>y</sub> − k<sub>y0</sub>)/B)² ), &nbsp;&nbsp; s = (1 − ρ)/2,
&nbsp;&nbsp; W = w(s) dentro (ρ ≤ 1)</formula>
<p>donde, con τ = 2π<i>s</i>: Hann <i>m</i>: <i>w</i> = (0.5 − 0.5 cos τ)<sup>m</sup>; Hamming: 0.54 − 0.46 cos τ; Blackman:
0.42 − 0.5 cos τ + 0.08 cos 2τ; Blackman-Harris: 0.35875 − 0.48829 cos τ + 0.14128 cos 2τ − 0.01168 cos 3τ — 1 en el
centro (ρ = 0), 0 en el borde (Hamming: 0.08), bordes suaves, de modo que la imagen filtrada no muestra oscilaciones.  <i>Pass</i>:
<i>F</i>′ = <i>F</i>·<i>W</i>; <i>Cortar</i>: <i>F</i>′ = <i>F</i>·(1 − <i>W</i>); los filtros sucesivos se multiplican.  La imagen
filtrada es</p>
<formula>z′ = Re[ FFT<sup>−1</sup>(F′) ] (recortada de nuevo a N<sub>x</sub> × N<sub>y</sub>) + ⟨z⟩</formula>
<p>con los píxeles sin datos dejados sin datos.</p>
<p><b>Densidad espectral de potencia</b>: 2D — la PSD promediada sobre anillos de |<b>k</b>| de un píxel de la transformada de ancho
(δ<i>k</i> = min(δ<i>k</i><sub>x</sub>, δ<i>k</i><sub>y</sub>); anillo <i>b</i> = round(|<b>k</b>|/δ<i>k</i>)), hasta las
esquinas; 1D — promediada sobre las líneas y plegada sobre <i>k</i> ≥ 0 (sumando los valores en ±<i>k</i>).  El ajuste es la
recta log₁₀ PSD = <i>c</i> + pendiente · log₁₀ <i>k</i> ajustada por mínimos cuadrados sobre el rango elegido.</p>
<p><b>Snap lattice</b>: en cada área, el punto más alto del módulo, refinado con la misma parábola, y luego desplazado al
<b>vector de onda medio</b> de la red en la imagen — el <b>q</b> para el que la fase de la onda de la imagen
<i>z</i>·e<sup>−2πi <b>q</b>·<b>r</b></sup>, promediada sobre dos periodos, deja de cambiar a lo largo de la imagen (no con
una Window on image).  De cada par de picos de direcciones distintas, la base más corta <b>G</b><sub>1</sub>,
<b>G</b><sub>2</sub> de su red que indexa más picos (<b>k</b> = <i>n</i><b>G</b><sub>1</sub> +
<i>m</i><b>G</b><sub>2</sub>, <i>n</i> y <i>m</i> enteros a menos de 0.2) se ajusta a todos ellos por mínimos cuadrados;
los vectores de la red se obtienen de</p>
<formula>a<sub>i</sub> · G<sub>j</sub> = δ<sub>ij</sub></formula>
<p>reducidos a los dos más cortos.  Su centro es el punto más alto, el más cercano al centro de la imagen, de
Σ<sub>k</sub> |<i>c</i><sub>k</sub>| cos(2π <b>G</b><sub>k</sub>·<b>s</b> + φ<sub>k</sub>), siendo <i>c</i><sub>k</sub> la
imagen (bajo una ventana de Hann) proyectada sobre cada onda de la red.  Se toma un tipo ideal cuando sus sitios quedan a
menos de 0.1 × la distancia a los primeros vecinos de los medidos en las esquinas de la imagen.  Las filas de átomos de un
pico <b>k</b> son las rectas <b>k</b>·(<b>r</b> − <b>r</b><sub>0</sub>) = <i>n</i>, con <i>n</i> entero y
<b>r</b><sub>0</sub> un sitio: perpendiculares a <b>k</b>, separadas 1/|<b>k</b>|, pasando por los sitios.</p>
</how>
"""),
    'process.geometry': (
        'adfd05a4d8',
        'Redimensionar, Espejo y Rotar',
        'Otro número de píxeles sobre el mismo marco, imágenes especulares, y rotaciones de cuartos de vuelta o de cualquier ángulo.',
        """
<p>Estas herramientas toman la imagen <b>tal como se muestra</b> (con el procesamiento aplicado, todos los canales) y abren el resultado en una <b>ventana
nueva</b> con el mismo canal y la misma paleta.</p>
<ul>
<li><m>Procesar ▸ Redimensionar</m>: <i>New rows / columns number</i>; <i>Conservar la relación de aspecto</i> por número de puntos, por amplitud
de la imagen (píxeles cuadrados) o desactivado.  El marco se mantiene; los píxeles se <b>interpolan</b> al ampliar y se
<b>promedian</b> al reducir.  En un mapa de línea: otro número de espectros y de puntos de polarización; en una rejilla: otro número de
puntos (cada espectro interpolado).</li>
<li><m>Procesar ▸ Espejo ▸ Espejo horizontal</m> (izquierda ↔ derecha) y <m>Espejo vertical</m> (arriba ↔ abajo).</li>
<li><m>Procesar ▸ Rotar</m>: <b>+90°</b> (en sentido antihorario), <b>−90°</b> (en sentido horario) y <b>180°</b> son exactas (un cuarto de
vuelta gira también el marco); <b>Rotar un ángulo</b> pregunta el sentido y el ángulo (con una vista previa) y si conservar
la <b>whole turned image</b> (más píxeles, esquinas vacías) o el <b>image's size</b> (esquinas recortadas) — y si
<b>rellenar las esquinas vacías</b>: desmarcado (como al principio), no tienen datos; marcado, con el <i>nearest edge value</i>, la
imagen <i>mirrored</i> en sus bordes, la imagen repetida (<i>periodic</i>) o su <i>mean value</i> — p. ej. antes de una FFT 2D,
cuya transformada mostraría los bordes abruptos de las esquinas vacías.  Las imágenes con ejes propios (p. ej. polarización frente a línea) solo giran
180°; un mapa de línea gira ±90° (sus ejes se intercambian).</li>
<li><m>Procesar ▸ Rotar ▸ Simetrizar</m>: la imagen promediada sobre las operaciones de una <b>simetría</b> — rotaciones C2, C3, C4 o C6
(de 180°, 120°, 90°, 60°), con o sin espejos (cuya línea forma con X el ángulo elegido), o un espejo solo
— respecto al <b>centro</b> de la imagen, o respecto al punto <b>(0, 0)</b> de sus ejes cuando está dentro (una transformada de Fourier
convertida en imagen: respecto a k = 0).  Una red, o su transformada, hecha perfectamente simétrica: el ruido y la distorsión se promedian.
Con una vista previa; el resultado, en una ventana nueva.</li>
</ul>
<how>
<p><b>Datos usados</b>: la imagen tal como se muestra (todos los canales), <i>z</i><sub>i,j</sub>, con <i>N</i> píxeles a lo largo del eje
que se cambia.</p>
<p><b>Redimensionar</b>, a lo largo de cada eje por turno (X y luego Y), de <i>N</i> a <i>N</i>′ píxeles sobre el mismo marco:</p>
<ul>
<li><b>más píxeles</b> (<i>N</i>′ &gt; <i>N</i>): el centro del píxel nuevo <i>m</i> está en <i>u</i> = (<i>m</i> + ½)·<i>N</i>/<i>N</i>′
− ½ en píxeles antiguos (limitado entre 0 y <i>N</i> − 1), y</li>
</ul>
<formula>z′<sub>m</sub> = (1 − t) z<sub>⌊u⌋</sub> + t z<sub>⌊u⌋+1</sub>, &nbsp;&nbsp; t = u − ⌊u⌋</formula>
<ul>
<li><b>menos píxeles</b>: el píxel nuevo <i>m</i> cubre el intervalo antiguo [<i>m</i>·<i>N</i>/<i>N</i>′, (<i>m</i> + 1)·<i>N</i>/<i>N</i>′],
y es la media de los píxeles antiguos ponderada por la parte de cada uno que cubre (la imagen antigua se toma constante sobre cada
píxel), de modo que no se salta ningún dato:</li>
</ul>
<formula>z′<sub>m</sub> = ∫ z(u) du / ∫ 1 du &nbsp;&nbsp; sobre ese intervalo y los píxeles con datos</formula>
<p><b>Espejo</b>: <i>z</i>′<sub>i,j</sub> = <i>z</i><sub>Nx−1−i, j</sub> (horizontal) o <i>z</i><sub>i, Ny−1−j</sub>
(vertical).  <b>±90°, 180°</b>: los píxeles se mueven como píxeles enteros (p. ej. +90°: <i>z</i>′ es <i>z</i> con sus columnas leídas como
líneas), sin interpolación.</p>
<p><b>Rotar un ángulo</b> θ (en sentido antihorario): las posiciones (<i>x</i>, <i>y</i>) de los centros de los píxeles nuevos, medidas
desde el centro del marco (Y hacia arriba, en longitudes), se giran hacia atrás en θ,</p>
<formula>x<sub>s</sub> = x cos θ + y sin θ, &nbsp;&nbsp; y<sub>s</sub> = −x sin θ + y cos θ</formula>
<p>y el píxel nuevo toma el valor de la imagen antigua en (<i>x</i><sub>s</sub>, <i>y</i><sub>s</sub>), interpolado bilinealmente (como
un perfil: [[process.profile]]); fuera de la imagen antigua: sin datos — o, con las esquinas rellenadas, el valor en el punto más cercano
del borde (<i>nearest</i>), en el punto reflejado de vuelta a través del borde (<i>mirrored</i>), en el punto situado a una anchura o altura
entera de la imagen (<i>periodic</i>), o la media de la imagen.  Los píxeles conservan su tamaño Δ<i>x</i>, Δ<i>y</i>; <i>whole
turned image</i> toma el rectángulo que contiene el marco girado, <i>image's size</i> conserva <i>N</i><sub>x</sub> ×
<i>N</i><sub>y</sub>.</p>
<p><b>Simetrizar</b>: para cada operación <i>R</i> de la simetría (las rotaciones de 360°/<i>n</i> y, con espejos, cada
rotación tras el espejo respecto a la línea elegida), se lee la imagen en <i>R</i>(<i>x</i>, <i>y</i>) — posiciones desde el
centro, en longitudes, de modo que los ángulos sean correctos con píxeles no cuadrados — de forma bilineal, y se promedian los valores:</p>
<formula>z′(x, y) = (1/m) Σ<sub>R</sub> z(R·(x, y)) &nbsp;&nbsp; sobre las m operaciones que caen dentro de la imagen</formula>
<p>(donde una operación cae fuera de la imagen o sobre un punto sin datos, solo las demás).</p>
<p><b>Resultado</b>: una imagen nueva en la misma unidad y canal.</p>
</how>
<tip>Gire una red de modo que una fila de átomos quede horizontal antes de trazar perfiles a lo largo de ella; mida antes el ángulo en
la FFT 2D ([[process.fft]] ▸ Medir).</tip>
"""),
    'process.distortion': (
        '4fe287bf98',
        'Correcciones de distorsión',
        'Corregir las distorsiones globales de una imagen: la deriva a lo largo del barrido, una distorsión afín o de perspectiva, una polinómica, un rasgo curvo enderezado, una rotación, un campo de desplazamiento.',
        """
<p><m>Procesar ▸ Distorsión</m> (en la barra de herramientas de imagen: un botón con una lista, con Compensación de deriva en él) reúne siete
correcciones.  Cada ventana muestra la imagen (el canal mostrado, tal como está procesado) con lo que usa la corrección dibujado encima, la
imagen corregida a su lado y la configuración; <i>Crear ventana</i> abre la imagen corregida en una ventana nueva — <b>todos los
canales</b> corregidos de la misma manera, sin cambiar la propia ventana (como en [[process.geometry]]).  Configuración común: <i>Fuera de la
imagen</i> — los lugares fuera de la imagen medida no reciben datos, reciben el valor del borde más cercano, o la imagen reflejada en sus bordes —
e <i>Interpolación</i> (lineal o cúbica).  La <i>Ayuda</i> de cada ventana resume su uso.  Las imágenes con ejes propios (X e
Y magnitudes distintas, p. ej. Bias frente a Line) no tienen un plano que corregir.</p>
<ul>
<li><m>Compensación de deriva</m>: la deriva a lo largo del eje de barrido rápido, hallada a partir de las líneas de barrido y mostrada como gráfico (medida
y suavizada); <i>Rango de búsqueda</i>, <i>Desplazamiento máximo</i>, <i>Coincidencia necesaria</i>, <i>Suavizado</i> (grado del polinomio),
<i>Keep a steady drift</i> (su parte rectilínea, la inclinación de la imagen, no se corrige).</li>
<li><m>Corrección afín</m>: los vectores de red a₁, a₂ medidos sobre la imagen (flechas roja y azul; a partir de sus dos picos de Bragg
más intensos — <i>Buscar a partir de la FFT</i> — o escritos) se llevan a la red deseada: cuadrada, hexagonal o escrita (longitudes
y ángulo), con su constante y su dirección; <i>Keep the area</i> corrige solo la forma.</li>
<li><m>Corrección de perspectiva</m>: arrastre cuatro esquinas (la naranja pasa a ser la superior izquierda) sobre lo que debería ser un
rectángulo; el tamaño del resultado, a partir de las esquinas o escrito.</li>
<li><m>Distorsión polinómica</m>: los coeficientes de dos polinomios (términos hasta el tercer grado) que dan dónde se lee cada
píxel; <i>Restablecer</i> para ninguna.</li>
<li><m>Enderezar trayectoria</m>: haga clic en puntos a lo largo de un rasgo curvo (arrastre para moverlos, clic derecho para quitarlos; <i>Closed path</i>,
<i>Inverso</i>, <i>Limpiar</i>); su banda de <i>Espesor</i> se endereza.</li>
<li><m>Deshacer rotación</m>: la rotación que lleva las direcciones principales de la imagen a los ejes, para una simetría de 2, 3, 4 o 6,
o la que más muestra la imagen (<i>Automático</i>); la imagen girada entera o su tamaño.</li>
<li><m>Campo de desplazamiento</m>: el contenido movido por un campo aleatorio (a lo largo de las líneas de barrido o bidimensional;
<i>Amplitud</i>, <i>Escala lateral</i>, <i>Semilla</i>), líneas de barrido rasgadas (<i>Densidad</i>), o el desplazamiento X e Y de otras dos
imágenes del mismo tamaño (en píxeles, o longitudes) × un <i>Factor</i> (−1 deshace un desplazamiento medido).</li>
</ul>
<how>
<p><b>Datos usados</b>: la imagen de cada canal tal como está procesada, <i>z</i>(fila, col); cada corrección es una aplicación de cada
píxel del resultado a un lugar (píxeles fraccionarios) de la imagen medida, leído por interpolación lineal o cúbica (un lugar junto
a un píxel sin datos no tiene datos; fuera de la imagen: según lo elegido).  Abajo, <i>x</i>, <i>y</i> son coordenadas físicas
desde el centro de la imagen (y hacia arriba) y p<sub>x</sub>, p<sub>y</sub> los tamaños de píxel.</p>
<p><b>Deriva</b>: cada línea se normaliza (media 0, RMS 1).  Para cada línea <i>i</i> y <i>k</i> = 1 … <i>Rango de búsqueda</i>, la
correlación de la línea <i>i</i> con la línea <i>i</i> + <i>k</i> desplazada en <i>s</i> (FFT, |<i>s</i>| ≤ <i>Desplazamiento máximo</i>) da el
desplazamiento s<sub>ik</sub> de su pico — de los picos dentro de un 5 % del mejor, el más cercano a 0 (una red también coincide a un periodo
de distancia), refinado con una parábola — y su correlación c<sub>ik</sub>.  La deriva t<sub>i</sub> de cada línea es la solución por mínimos
cuadrados ponderados de todos los pares a la vez:</p>
<formula>minimizar Σ w<sub>ik</sub> (t<sub>i+k</sub> − t<sub>i</sub> − s<sub>ik</sub>)², &nbsp; w<sub>ik</sub> = max(c<sub>ik</sub> − m, 0)
(m = Coincidencia necesaria), &nbsp; Σ t<sub>i</sub> = 0</formula>
<p>luego suavizada con un polinomio de mínimos cuadrados del grado elegido en el número de línea (sin su parte rectilínea
cuando se conserva la deriva constante).  El resultado: la línea <i>i</i> leída en col + t<sub>i</sub>.</p>
<p><b>Afín</b>: dos picos de Bragg dan los vectores de onda b₁, b₂; los vectores de red a<sub>i</sub> resuelven a<sub>i</sub>·b<sub>j</sub>
= 2π δ<sub>ij</sub> (primero el más cercano al eje X, el segundo en sentido antihorario a partir de él).  La red deseada: a₁′ = a
(cos φ, sin φ), a₂′ = b (cos(φ + γ), sin(φ + γ)) — cuadrada b = a, γ = 90°; hexagonal b = a, γ = 60° o 120° según lo medido; φ la
dirección medida de a₁ salvo que se indique.</p>
<formula>M = [a₁′ a₂′] · [a₁ a₂]<sup>−1</sup> &nbsp; (Keep the area: M / √|det M|); &nbsp; resultado(<b>p</b>) = imagen(M<sup>−1</sup>
<b>p</b>)</formula>
<p><b>Perspectiva</b>: la aplicación proyectiva H (3 × 3, H₃₃ = 1) que lleva las esquinas del rectángulo del resultado a las cuatro esquinas
arrastradas, a partir de las 8 ecuaciones lineales u = (h₁₁x + h₁₂y + h₁₃)/(h₃₁x + h₃₂y + 1), v = (h₂₁x + h₂₂y + h₂₃)/(h₃₁x + h₃₂y + 1) de los
cuatro pares; cada píxel del resultado se lee en H(col, fila).  El tamaño a partir de las esquinas: las longitudes medias de los lados
opuestos.</p>
<p><b>Polinómica</b>: con u, v ∈ [−1, 1] a lo ancho de la imagen (u hacia la derecha, v hacia arriba), cada píxel del resultado se lee en</p>
<formula>u′ = Σ a<sub>ij</sub> u<sup>i</sup> v<sup>j</sup>, &nbsp; v′ = Σ b<sub>ij</sub> u<sup>i</sup> v<sup>j</sup>, &nbsp; i + j ≤ 3
&nbsp; (sin distorsión: a₁₀ = b₀₁ = 1, los demás 0)</formula>
<p><b>Enderezar trayectoria</b>: un spline cúbico <b>r</b>(s) que pasa por los puntos en función de la distancia a lo largo de su polígono (periódico para una
trayectoria cerrada), remuestreado a un píxel de distancia a lo largo de su propia longitud; en cada lugar, la tangente unitaria <b>t</b> y la normal
<b>n</b> (a su izquierda); la columna <i>j</i>, fila <i>i</i> del resultado se lee en <b>r</b>(s<sub>j</sub>) + (½(T − 1) − i) <b>n</b>,
con T el espesor.</p>
<p><b>Deshacer rotación</b>: a partir de la transformada de Fourier F(<b>k</b>) de la imagen (restado su plano, ventana de Hann), cada vector de onda
en el ángulo θ pesa w = |<b>k</b>|²|F(<b>k</b>)|² — la energía de las pendientes a lo largo de él (derivadas exactas).  Para una simetría
de orden m</p>
<formula>c<sub>m</sub> = Σ w e<sup>i m θ</sup> / Σ w, &nbsp; φ = arg(c<sub>m</sub>)/m, &nbsp; rotación = −φ reducida a (−P/2, P/2],
&nbsp; P = 90° (m = 2, 4) o 60° (m = 3, 6)</formula>
<p>y la simetría que más se muestra es el mayor |c<sub>m</sub>| (la intensidad, 0 … 1).  La imagen se gira luego como con
[[process.geometry]] ▸ Rotar un ángulo.</p>
<p><b>Campo de desplazamiento</b>: resultado(<b>r</b>) = imagen(<b>r</b> − <b>u</b>(<b>r</b>)).  Aleatorio: ruido blanco suavizado con una
gaussiana de σ = <i>Escala lateral</i> (solo a lo largo de las líneas, o en ambas direcciones, periódico), escalado a una RMS
<i>Amplitud</i>; líneas rasgadas: a lo largo de cada línea, saltos en píxeles aleatorios (probabilidad <i>Densidad</i>) de tamaño aleatorio gaussiano
(RMS <i>Amplitud</i>), acumulados hasta el final de la línea; imágenes: sus valores × <i>Factor</i> (las longitudes divididas por el tamaño de
píxel).</p>
</how>
<note>La deriva se halla comparando líneas vecinas: una estructura inclinada por sí misma (una red en ángulo, rasgos
diagonales) también parece deriva.  Mantenga un suavizado fuerte o conserve la deriva constante, y compruebe la imagen corregida.</note>
"""),
    'process.merge': (
        'b8d3e14b89',
        'Fusionar imágenes',
        'Sumar, multiplicar o dividir imágenes píxel a píxel, cada una con su factor.',
        """
<p><m>Procesar ▸ Fusionar</m> combina imágenes: <i>Image k Factor</i> para cada una, la <i>Operación</i> — Addition, Multiplication
o Division (de izquierda a derecha) — y <i>Elegir imagen</i> para cada posición.  <i>Aplicar</i> muestra la imagen MERGED,
<i>Crear ventana</i> debajo de ella la abre en una ventana nueva (la ventana Fusionar sigue abierta para otra fusión); <i>OK</i> abre
la imagen fusionada y se cierra.  <b>Número de imágenes</b> fija cuántas (3 al principio, hasta 12).</p>
<how>
<p><b>Datos usados</b>: las imágenes 1 … <i>K</i> tal como se muestran, <i>z</i><sup>(1)</sup> … <i>z</i><sup>(K)</sup>, en el canal
mostrado; las imágenes con otro número de píxeles se redimensionan primero a los de la imagen 1 ([[process.geometry]]).</p>
<p><b>Cálculo</b>, píxel a píxel, de izquierda a derecha con la única operación ∘ (+, × o ÷) elegida:</p>
<formula>R<sub>1</sub> = f<sub>1</sub> z<sup>(1)</sup>, &nbsp;&nbsp; R<sub>m</sub> = R<sub>m−1</sub> ∘ (f<sub>m</sub>
z<sup>(m)</sup>), &nbsp; m = 2 … K</formula>
<p>p. ej. para Addition <i>R</i> = Σ<sub>m</sub> <i>f</i><sub>m</sub><i>z</i><sup>(m)</sup>, para Division <i>R</i> =
<i>f</i><sub>1</sub><i>z</i><sup>(1)</sup> / (<i>f</i><sub>2</sub><i>z</i><sup>(2)</sup>) / (<i>f</i><sub>3</sub><i>z</i><sup>(3)</sup>)
…; una división por 0 no da datos.</p>
<p><b>Resultado</b>: la unidad es la de la primera imagen para una suma, y los productos y cocientes de las unidades en los demás casos (m·A,
m², A/V, ninguna para A/A).</p>
</how>
<example title="La diferencia de dos barridos">
<p>Imagen 1 con factor 1, imagen 2 con factor −1, Addition: el barrido de ida menos el de vuelta muestra dónde cambió la punta, o
dos barridos de la misma área muestran qué se movió.  Alinéelos primero si derivaron ([[analysis.correlation]] ▸ Correlación
cruzada da el desplazamiento).</p>
</example>
"""),
    'process.average-images': (
        '0a4e2aaf66',
        'Promediar imágenes',
        'Promediar píxel a píxel varias imágenes de la misma área para reducir el ruido — alineadas contra la deriva.',
        """
<p><m>Procesar ▸ Imagen promedio</m> muestra las ventanas de imagen como miniaturas: haga clic en las imágenes que se promediarán (al menos dos).  La
primera elegida es la referencia — el marco del resultado, y aquello con lo que se alinean las demás —: una vez elegida,
solo pueden elegirse las imágenes con el <b>mismo número de píxeles, el mismo tamaño de marco y la misma unidad</b>; las demás
aparecen en gris, y su información emergente explica por qué.  <i>Seleccionar todo</i> elige todas las imágenes posibles.  <i>Método</i>:
<b>Mean</b> o <b>Median</b>; <b>Alinear con la primera imagen (deriva)</b>; <b>Igualar los desplazamientos</b>; <b>Solo el área común
a todas las imágenes</b>.  La imagen muestra una vista previa del promedio; a su lado, el ruido de una imagen y el ruido que debería tener el promedio,
la deriva hallada y qué parte de la imagen no está cubierta por todas las imágenes.  OK abre el promedio en una ventana nueva
"… (average of N images)", cuya barra de procesamiento y cuyas notas indican cómo se obtuvo.  Cada imagen se toma tal como se muestra (con su
procesamiento aplicado): nivélelas primero (Plano, Aplanar) y elimine sus saltos de línea ([[process.remove-lines]] ▸ Eliminar líneas
automáticamente, también sobre varias imágenes a la vez).</p>
<how>
<p><b>Datos usados</b>: las <i>K</i> imágenes elegidas, tal como se muestran, <i>z</i><sup>(1)</sup> … <i>z</i><sup>(K)</sup> (la imagen 1, la
referencia), todas con los mismos píxeles.</p>
<p><b>1. Alinear</b> (opcional).  A cada imagen se le resta un plano, su media se pone a 0 y se multiplica por una ventana de Hann
<i>w</i>(<i>s</i>) = sin²(π<i>s</i>) a lo largo de X y de Y; el desplazamiento <b>d</b> de la imagen <i>m</i> respecto a la imagen 1 es la posición del
máximo de su correlación cruzada,</p>
<formula>C(<b>d</b>) = FFT<sup>−1</sup>[ F<sub>m</sub> · F<sub>1</sub>* ](<b>d</b>)</formula>
<p>refinada a una fracción de píxel mediante una parábola que pasa por el máximo y sus vecinos a lo largo de cada eje.  La ventana de la imagen
<i>m</i> se mueve luego según el desplazamiento hallado y el desplazamiento se vuelve a hallar, hasta que cambia menos de 0.005 píxeles
(como mucho 8 veces), de modo que ambas ventanas cubran la misma parte de la superficie.  La imagen se desplaza de vuelta en esa cantidad,
<i>z</i><sup>(m)</sup>′(<b>r</b>) = <i>z</i><sup>(m)</sup>(<b>r</b> + <b>d</b>), interpolada bilinealmente; los píxeles que entran desde
fuera del marco no tienen datos.</p>
<p><b>2. Igualar los desplazamientos</b> (opcional): se resta <i>o</i><sub>m</sub> = med<sub>i,j</sub> (<i>z</i><sup>(m)</sup> −
<i>z</i><sup>(1)</sup>) de la imagen <i>m</i>.</p>
<p><b>3. Promediar</b>, píxel a píxel sobre las <i>n</i><sub>i,j</sub> imágenes con datos en ese punto:</p>
<formula>Media: z̄<sub>i,j</sub> = (1/n<sub>i,j</sub>) Σ<sub>m</sub> z<sup>(m)</sup><sub>i,j</sub> &nbsp;&nbsp;&nbsp; Mediana:
z̄<sub>i,j</sub> = med<sub>m</sub> z<sup>(m)</sup><sub>i,j</sub></formula>
<p><i>Solo el área común a todas las imágenes</i>: los píxeles con <i>n</i><sub>i,j</sub> &lt; <i>K</i> quedan sin datos.</p>
<p><b>Ruido</b>: a partir de las <i>M</i> imágenes independientes (las copias, con valores idénticos, cuentan una vez), los residuos
<i>e</i> = <i>z</i><sup>(m)</sup><sub>i,j</sub> − (media de las <i>M</i> imágenes)<sub>i,j</sub> sobre todos los píxeles dan</p>
<formula>σ<sub>1</sub> = 1.4826 · med |e − med e| · √(M/(M − 1)), &nbsp;&nbsp; σ<sub>avg</sub> = σ<sub>1</sub> · √(Σ
c<sub>m</sub>²) / Σ c<sub>m</sub></formula>
<p>con <i>c</i><sub>m</sub> el número de copias de la imagen independiente <i>m</i> (todas 1: σ<sub>avg</sub> =
σ<sub>1</sub>/√<i>M</i> — 4 imágenes, la mitad del ruido); × 1.2533 para la mediana, algo más ruidosa pero inmune a un pico, una
cicatriz o un cambio de punta en una imagen.  Un σ<sub>1</sub> mucho mayor que el ruido esperado indica que las imágenes no coinciden:
alinéelas, o iguale sus desplazamientos.</p>
<p><b>Resultado</b>: el promedio en la unidad de las imágenes, en el marco de la referencia.</p>
</how>
<note>Promediar reduce el ruido solo para medidas <b>independientes</b>: el ruido debe diferir de una imagen a otra.
Las copias de un mismo barrido — ventanas duplicadas que muestran los mismos datos — contienen el mismo ruido en cada píxel, de modo que su promedio es
esa misma imagen, sea cual sea su número.  La ventana detecta esas copias (los mismos valores): la información emergente de sus miniaturas lo indica,
el texto junto a la imagen avisa, y no se promedian solo copias.  Las copias entre imágenes independientes no aportan nada (solo
las independientes cuentan para el ruido; un barrido copiado simplemente pesa más).</note>
<tip>Los barridos consecutivos de la misma área con la misma configuración son las imágenes que conviene promediar; también los barridos de ida y de vuelta
(una ventana duplicada cambiada al otro canal).</tip>
"""),
    'process.recalibrate': (
        '51fe079bb2',
        'Recalibrar imágenes',
        'Nuevos valores de X, Y y Z (× factor + desplazamiento, otra unidad), para una imagen o varias a la vez.',
        """
<p><m>Procesar ▸ Recalibrar ▸ Recalibrar una imagen</m> — pestañas Eje X / Eje Y / Eje Z, cada una con <b>Origen × Factor + Desplazamiento =
Destino</b>: escriba el factor y el desplazamiento, o la nueva amplitud y su unidad, o los nuevos extremos (Izquierda / Derecha, Abajo /
Arriba, Minimum / Maximum); los demás números se ajustan.</p>
<ul>
<li>Un desplazamiento en X o en Y mueve los bordes de la imagen (sus ejes empiezan entonces allí); un factor negativo la refleja; X e Y en
unidades distintas dan una imagen con ejes propios.  <i>Píxeles cuadrados</i> mantiene la amplitud en Y acompasada con la de X.</li>
<li><i>Valor Z</i>: Relative (los valores tal como se muestran con la Z relativa) o Absolute.  Z cambia los canales que están en la unidad del
mostrado.  Un destino con otro prefijo (p. ej. nm para alturas mostradas en pm, × 0.001) da esa unidad a la barra de colores de la ventana
nueva (los valores se guardan en SI).</li>
<li>El resultado se abre en una ventana nueva "… (recalibrated)".</li>
</ul>
<p><m>Procesar ▸ Recalibrar ▸ Recalibrar varias imágenes</m>: elija las imágenes y luego recalíbrelas todas de la misma manera —
una ventana nueva para cada una.</p>
<how>
<p><b>Datos usados</b>: la imagen tal como se muestra (todos los canales) y su marco — bordes izquierdo y derecho
<i>x</i><sub>L</sub>, <i>x</i><sub>R</sub>, inferior y superior <i>y</i><sub>B</sub>, <i>y</i><sub>T</sub>.</p>
<p><b>Cálculo</b>: cada eje se transforma linealmente, destino = origen × factor + desplazamiento:</p>
<formula>x′ = f<sub>x</sub> x + o<sub>x</sub>, &nbsp;&nbsp; y′ = f<sub>y</sub> y + o<sub>y</sub>, &nbsp;&nbsp; z′ = f<sub>z</sub> (z −
z<sub>rel</sub>) + o<sub>z</sub></formula>
<p>X e Y se aplican a los bordes del marco (el nuevo tamaño de píxel es |<i>f</i><sub>x</sub>|Δ<i>x</i>, |<i>f</i><sub>y</sub>|Δ<i>y</i>);
un factor negativo refleja la imagen.  Escribir la nueva amplitud <i>A</i>′ da <i>f</i> = <i>A</i>′/<i>A</i>; escribir los nuevos
extremos da <i>f</i> = (<i>b</i>′ − <i>a</i>′)/(<i>b</i> − <i>a</i>) y <i>o</i> = <i>a</i>′ − <i>f a</i>.  <i>Píxeles cuadrados</i>
fija <i>f</i><sub>y</sub> = <i>f</i><sub>x</sub>.  Z se aplica a los canales que están en la unidad del mostrado;
<i>z</i><sub>rel</sub> es el desplazamiento de la Z relativa (el mínimo, el centro o el máximo mostrado como 0) con <i>Valor Z</i> =
Relative, y 0 con Absolute.</p>
<p><b>Resultado</b>: una imagen nueva con el nuevo marco y los nuevos valores (guardados en unidades SI; elegir otro prefijo solo cambia la
unidad que usa la barra de colores).</p>
</how>
<example title="Un escáner calibrado un 4 % demasiado pequeño">
<p>Factor del Eje X 1.04, <i>Píxeles cuadrados</i> activado (Y lo sigue): cada longitud de la imagen nueva es un 4 % mayor.  Para una
calibración a partir de la propia red atómica, vea [[advanced.lawler-fujita]] (red ideal).</p>
</example>
"""),
}
