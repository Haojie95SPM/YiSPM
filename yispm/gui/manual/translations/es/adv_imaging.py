# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Spanish (Español): the pages of :mod:`yispm.gui.manual.adv_imaging`.
Each page: (the fingerprint of the English page, title, summary, body) — see
:mod:`yispm.gui.manual.translation`."""

PAGES = {
    'advanced.gate': (
        '83bdd1b660',
        'STS dependiente de la puerta',
        'Espectros medidos a varios voltajes de puerta, un archivo cada uno, como un mapa de dI/dV frente al voltaje bias y la puerta — con cortes, derivadas y el voltaje de puerta recalibrado en una densidad de portadores.',
        """
<p>Seleccione los espectros en el Explorador de datos (un archivo por voltaje de puerta; <k>Ctrl</k> / <k>Shift</k> + clic, o clic derecho ▸
<i>Cargar como STS dependiente de la puerta…</i>) y luego elija <m>Procesamiento avanzado ▸ Análisis STS dependiente de la puerta</m>.</p>
<h3>Los archivos y sus voltajes de puerta</h3>
<ul>
<li>La ventana lista los archivos con el <b>voltaje de puerta</b> de cada uno, tomado de los <b>nombres de archivo</b> ("Vg=-10V", "gate_2.5mV",
"-3V_gate"…, o el número que cambia de un nombre a otro; sin unidad: V) o de una <b>clave de cabecera</b> (se ofrecen las entradas que
cambian de un archivo a otro).  Se puede escribir un valor en la tabla y desmarcar un archivo.</li>
<li>La ventana permanece abierta junto al Explorador de datos: los archivos <b>seleccionados en el Explorador de datos se listan</b> a medida que cambia la selección.
<b>Seleccionar automáticamente archivos similares</b> añade los archivos de la carpeta cuyo nombre se parece al del archivo elegido (p. ej. STS_Vg-10V_003.dat …
STS_Vg+20V_017.dat): basta con un archivo de la serie.</li>
<li><b>Representar</b> abre una nueva <b>ventana de puerta</b> (pueden abrirse varias).  Los espectros se colocan sobre un único eje de voltaje bias (el rango común
a todos los archivos), con las filas en orden creciente de puerta, los archivos con la misma puerta promediados y los puntos no medidos en blanco; se conservan todos los canales y
direcciones de barrido.  Los voltajes de puerta espaciados de forma irregular se dibujan en su posición real.</li>
</ul>
<h3>La ventana de puerta</h3>
<p>Una ventana de espectroscopía en línea ([[windows.line]]) con el voltaje bias a lo largo de X y la puerta a lo largo de Y, con los títulos <i>Bias voltage</i> y <i>Gate
voltage</i>: canal, barrido, normalización, cortes, gráfico en cascada y todas las herramientas de los mapas de línea (paleta, barra de color, ecualización, suavizado,
aplanado, Derivada y Derivada avanzada — en las unidades del eje, p. ej. S/V —, filtros no lineales, FFT 2D, zoom,
perfil, Buscar máximo y mínimo, redimensionar, recalibrar, rotar, espejo; Medir, Derivada, Suavizar… sobre los cortes con
la barra de herramientas de curvas).  <b>Lectura de datos</b> y <b>Medir datos</b> de la barra de herramientas de imagen ([[analysis.readout]]) dan el
voltaje bias, el voltaje de puerta del espectro (y del segundo eje de puerta) y la pendiente ΔBias/ΔGate, un brazo de palanca.  Espejo abre una
nueva ventana de puerta (vertical, con la puerta a lo largo de Y: los espectros en el otro orden, con las posiciones de las filas de puerta reflejadas; horizontal: los
puntos de voltaje bias de cada espectro en el otro orden).  Buscar máximo y mínimo da el voltaje de puerta del espectro encontrado — de los
voltajes de puerta espaciados irregularmente, no la posición de su fila.  Sus herramientas propias (en la segunda fila de controles, después de las de los cortes
lineales):</p>
<ul>
<li><b>Cortes lineales</b>: <i>A puerta fija</i> (la señal frente al voltaje bias), <i>A voltaje bias fijo</i> (frente a la puerta) o ambos, en dos
gráficos de la misma altura; <b>Cortes lineales múltiples</b> — varios cortes por gráfico: clic derecho en el mapa para añadir uno, clic derecho en un corte
para eliminarlo; un corte solo se mueve una vez elegido.  <i>Crear ventana</i> en cada gráfico.  <i>Desactivado</i>: solo el mapa, con los controles
de los cortes (promediado, Mostrar cursores) ocultos.</li>
<li><b>Crear ventana</b> en el mapa, junto a su botón "A" (visible con el ratón sobre el mapa): el mapa de puerta tal como se muestra, en una
ventana de imagen propia — con su procesamiento, colores, contraste y zoom —, llenando su ventana como aquí; también en el gráfico en cascada
(como en las ventanas de línea).</li>
<li>La ventana puede estrecharse tanto como se quiera: sus filas de controles se reparten en más líneas cuando la ventana es más estrecha que
ellas.</li>
<li><b>Intercambio de ejes X/Y</b>: el voltaje bias a lo largo de Y y la puerta a lo largo de X, o a la inversa.</li>
<li><b>Recalibrar el voltaje de puerta</b> — <i>Fórmula</i> del voltaje de puerta x (p. ej. <code>(x - 0.8) * 7.2</code>), su nombre y su
unidad; o la <b>densidad de portadores</b> n (10¹² cm⁻²) que induce la puerta trasera: <i>Grafeno / hBN / SiO₂ / Si⁺⁺</i> (espesores y
ε del hBN y del SiO₂) o una <i>Pila dieléctrica</i> propia (capas con espesor y ε), el voltaje de puerta de la neutralidad de carga y la
<b>capacidad cuántica</b> de la muestra (grafeno monocapa, grafeno bicapa o ninguna).  Para el propio eje de puerta o para un
<b>segundo eje de puerta</b> en el lado opuesto.</li>
</ul>
<how>
<p><b>Datos usados</b>: los espectros de los <i>F</i> archivos marcados, cada uno <i>y</i><sub>f</sub>(<i>V</i>) en todos los canales y direcciones de
barrido, con su voltaje de puerta <i>V</i><sub>g,f</sub>.</p>
<p><b>El mapa</b>: el rango de voltaje bias común es [max<sub>f</sub> min <i>V</i>, min<sub>f</sub> max <i>V</i>]; sobre él, <i>M</i> voltajes bias <i>V</i><sub>k</sub> equiespaciados,
con <i>M</i> = la mediana, sobre los archivos, de su número de puntos en ese rango.  Cada espectro
se interpola linealmente en los <i>V</i><sub>k</sub> dentro de cada tramo de puntos medidos (ningún valor a través de un hueco):</p>
<formula>G(V<sub>g,f</sub>, V<sub>k</sub>) = y<sub>f</sub>(V<sub>k</sub>), &nbsp;&nbsp; filas ordenadas por V<sub>g</sub>; archivos con el mismo
V<sub>g</sub> (dentro de 10<sup>−12</sup> en valor relativo): su media</formula>
<p>Las herramientas de mapa funcionan entonces como en un mapa de línea; las derivadas usan los valores de los ejes: ∂<i>G</i>/∂<i>V</i> y, a lo largo de la puerta,
∂<i>G</i>/∂<i>V</i><sub>g</sub>, por diferencias centrales sobre los voltajes de puerta (posiblemente irregulares) (fórmula de
[[curves.processing]]); |∇| = √((∂<i>G</i>/∂<i>V</i>)² + (∂<i>G</i>/∂<i>V</i><sub>g</sub>)²).  <b>Medir datos</b> en el mapa
da el brazo de palanca ΔBias/ΔGate de dos puntos.</p>
<p><b>Recalibrar el voltaje de puerta</b>: <i>Fórmula</i> — el nuevo eje es <i>f</i>(<i>x</i>) evaluada en cada voltaje de puerta
<i>x</i>.  <i>Densidad de portadores</i>: los dieléctricos son condensadores de placas paralelas en serie,</p>
<formula>C = ε<sub>0</sub> / Σ<sub>i</sub> (t<sub>i</sub> / ε<sub>i</sub>), &nbsp;&nbsp; n = C (V<sub>g</sub> − V<sub>0</sub>) / e
&nbsp;&nbsp; (sin capacidad cuántica)</formula>
<p>(<i>t</i><sub>i</sub>, ε<sub>i</sub>: espesor y permitividad relativa de cada capa; <i>V</i><sub>0</sub>, el voltaje de puerta
de la neutralidad de carga; <i>n</i> &gt; 0: electrones).  Con la capacidad cuántica del <b>grafeno monocapa</b> en serie,</p>
<formula>|V<sub>g</sub> − V<sub>0</sub>| = e|n|/C + ħ v<sub>F</sub> √(π|n|) / e &nbsp;⇒&nbsp; √|n| = [ −b + √(b² + 4a|V<sub>g</sub> −
V<sub>0</sub>|) ] / 2a, &nbsp; a = e/C, &nbsp; b = ħ v<sub>F</sub> √π / e</formula>
<p>(<i>n</i> con el signo de <i>V</i><sub>g</sub> − <i>V</i><sub>0</sub>; al principio, <i>v</i><sub>F</sub> = 1.0 × 10⁶ m/s); <b>grafeno
bicapa</b>: una capacidad cuántica constante <i>C</i><sub>Q</sub> = 2e²<i>m</i>*/(πħ²) (<i>m</i>* = 0.033 <i>m</i><sub>e</sub>) en
serie, 1/<i>C</i><sub>tot</sub> = 1/<i>C</i> + 1/<i>C</i><sub>Q</sub>.  <i>n</i> se muestra en 10¹² cm⁻²; la ventana muestra <i>C</i>
(nF/cm²) y <i>n</i> por voltio (p. ej. 285 nm de SiO₂: 12.1 nF/cm², 7.56 × 10¹⁰ cm⁻²/V).  No se incluyen: cargas atrapadas, campos
de borde ni puertas superiores.</p>
</how>
"""),
    'advanced.gate-imaging': (
        '05d127d244',
        'Imágenes dependientes de la puerta',
        'Imágenes medidas a varios voltajes de puerta — topografía, corriente, mapas de dI/dV — como una pila frente a x, y y la puerta: vista 3D, cortes lineales a lo largo de las direcciones de la red y la transformada de Fourier de cada mapa.',
        """
<p><m>Procesamiento avanzado ▸ Análisis de imágenes dependiente de la puerta</m> (puede estar activa cualquier ventana) crea una <b>pila de imágenes frente
al voltaje de puerta</b> — cualquier tipo de imagen medida una tras otra a varios voltajes de puerta: topografía, corriente a corriente
constante o a altura constante, mapas de dI/dV… —, mostrada en una ventana construida como la ventana QPI ([[advanced.qpi]]), con la puerta en lugar
de la energía.</p>
<h3>Creación de la pila</h3>
<ul>
<li>La ventana lista las <b>ventanas de imagen del área de trabajo</b> y los <b>archivos seleccionados en el Explorador de datos</b> (no abiertos
en ventanas; un mapa por archivo).  Permanece abierta junto al Explorador de datos: los archivos <b>seleccionados en el Explorador de datos se listan</b> a medida que cambia la
selección (<k>Ctrl</k> / <k>Shift</k> + clic para añadir más; un archivo que sigue en la lista conserva su marca y lo que se haya escrito para
él).  <b>Seleccionar automáticamente archivos similares</b> (desmarcado en cada apertura) lista los archivos de la carpeta cuyo nombre se parece al del archivo elegido
(el mismo nombre con otro voltaje de puerta y otro contador, p. ej. Topo_Vg+10V_1.dat … Topo_Vg-40V_12.dat) y los selecciona en el
Explorador de datos: basta con un archivo de la serie.  El elemento de menú vuelve a traer la ventana al frente.</li>
<li>El <b>voltaje de puerta</b> de cada mapa procede de los <b>nombres de archivo</b> ("…_Vg+10V_…", "gate_-2.5V", o el número que
cambia de un nombre a otro) o de una <b>clave de cabecera</b>; se puede escribir (doble clic).</li>
<li>El <b>voltaje bias</b> de cada mapa (de su cabecera o, si no, del nombre del archivo; se puede escribir en mV).  Un mapa a un voltaje bias fijo muestra los
estados a una energía dada respecto al nivel de Fermi — el nivel que la puerta desplaza a través de las bandas —, por lo que los mapas de una pila se
miden <b>a un solo voltaje bias</b>: los mapas a un voltaje bias distinto del de la mayoría aparecen desmarcados al principio (en naranja si se marcan) y se rechazan salvo que se marque
<i>Permitir mapas medidos con distintos voltajes bias</i> (p. ej. un voltaje bias que se cambia con la puerta para seguir un rasgo); entonces se conserva el voltaje bias de
cada mapa y se muestra junto a su voltaje de puerta.</li>
<li><b>Orden</b>: el orden de adquisición, según el contador al final de los nombres de archivo ("…_16.dat") o, si no, según las horas de los archivos.
<b>Barrido</b>: ↑ cuando la puerta subía, ↓ cuando bajaba.  Una puerta barrida hacia arriba y de nuevo hacia abajo (para ver una histéresis)
mide algunos voltajes de puerta dos veces: <i>Marcar barrido ↑</i> / <i>Marcar barrido ↓</i> conservan una rama (haga una pila de cada una para
compararlas), o <i>Mismo voltaje de puerta medido de nuevo</i>: promediarlos, conservar el primero o el último medido.</li>
<li><i>Topografía de cada mapa</i>: con su <b>plano restado</b> (al principio), línea por línea, o tal como se midió — las alturas no son comparables de una imagen a otra
(deriva, creep, cambios de la punta); la corriente y el dI/dV se mantienen tal como se midieron, y sus valores sí son comparables
de una puerta a otra.  <i>Con el procesamiento de cada ventana</i>; <i>Canal mostrado primero</i> (se conservan todos los canales que comparten los mapas,
en ambas direcciones de escaneo).</li>
<li><b>Crear pila</b> abre la pila en una ventana nueva (la ventana de selección se cierra): los mapas con otro número de píxeles se remuestrean,
los mapas de áreas distintas se rechazan; los marcos cuyos centros difieren se anotan en Información (Corrección de deriva los alinea).</li>
</ul>
<h3>La ventana de imágenes dependientes de la puerta</h3>
<p>Como la ventana QPI: el mapa al voltaje de puerta elegido (deslizador, o la línea roja), la señal frente a la puerta en el punto en el que se hizo clic
(o en la posición elegida en el corte), el <b>modo expandido</b> (barra de herramientas de imagen ▸ Modo expandido: los mapas a varios
voltajes de puerta, uno junto a otro, para compararlos — la topografía, la corriente… en el espacio real, o sus transformadas de Fourier en una pila en el espacio q —,
cada uno modificado con la barra que tiene debajo, <i>Crear ventana</i> bajo el mapa sobre el que está el ratón; sin cruz de punto sobre
ellos), <i>Canal</i> y
<i>Escaneo</i> (ida, vuelta, promedio),
<i>Cada mapa</i> normalizado, las herramientas de imagen de cada mapa (Plano global, Aplanar, Suavizar, Derivada, Filtros no lineales…), la
<b>vista 3D</b> de los mapas apilados a lo largo de la puerta, el <b>corte lineal</b> — la señal a lo largo de la línea frente a la puerta, con
<i>Ancho</i>, <i>Ángulo</i>, <i>Cada voltaje de puerta</i> normalizado, <i>Corte abierto</i> —, <b>Corrección de deriva…</b> (los mapas medidos
con horas de diferencia derivan: alinéelos con la topografía) y <b>Transformada de Fourier (cada mapa)…</b> ([[advanced.qpi-fft]]): los mapas en
el espacio q frente a la puerta, en una nueva ventana de imágenes dependientes de la puerta.  Las normalizaciones por el voltaje bias o la corriente (I/V…) aparecen atenuadas:
el barrido es la puerta.  <b>Crear ventana</b> en la esquina de la vista 3D, del mapa y del corte (junto a su
botón "A"), como en la ventana QPI ([[advanced.qpi]]).  Los ejes de la puerta se titulan <i>Gate voltage</i> (y el voltaje bias de cada
mapa, cuando difieren, se escribe como su <i>bias voltage</i>), como en la ventana de STS dependiente de la puerta.</p>
<ul>
<li><b>Dirección</b> del corte lineal: <i>Libre</i> (arrastre la línea), a lo largo de X o de Y, o a lo largo de una <b>dirección de la red
atómica</b>.  <b>Buscar red</b> encuentra los picos de Bragg del mapa mostrado: en el espacio real, las <b>filas atómicas</b> a₁, a₂ y las
<b>diagonales</b> a₁ ± a₂ (la línea girada en torno a su punto medio); en el espacio q, <b>Γ → Q₁</b>, <b>Γ → Q₂</b> y entre ambas
(<b>Γ → Q₁ ± Q₂</b>: Γ–M de una red cuadrada, Γ–K de una hexagonal), la línea por q = 0 con la longitud suficiente para llegar al
pico.  Una pila transformada aquí conserva la red: sus direcciones se ofrecen de inmediato.  Arrastrar la línea o escribir
otro ángulo vuelve a establecer <i>Libre</i>.</li>
</ul>
<how>
<p>La puerta desplaza el nivel de Fermi a través de las bandas (o carga la superficie): a un voltaje bias fijo, un mapa muestra los estados a una
energía fija respecto al nivel de Fermi en movimiento.  A lo largo de una dirección de la red, el corte muestra cómo cambia con la puerta el contraste de las filas atómicas,
de los defectos, de los dominios o de un orden de carga; en el espacio q, cómo cambia con la puerta la intensidad en un pico de Bragg o en el vector de onda de una modulación
(p. ej. una onda de densidad de carga o la dispersión de portadores cuyo vector de onda de Fermi cambia con la densidad).  Las direcciones de la red son las de los picos de Bragg Q₁, Q₂ de la transformada de Fourier del mapa; las
filas de átomos discurren a lo largo de a₁, a₂, con aᵢ·Qⱼ = 2π δᵢⱼ (para una red cuadrada, a₁ ∥ Q₁).</p>
<p><b>Datos usados</b>: cada mapa marcado, <i>z</i><sup>(g)</sup><sub>i,j</sub> (todos los canales y direcciones de escaneo que comparten los mapas), tal como se midió
o con el procesamiento de su ventana, y su voltaje de puerta <i>V</i><sub>g</sub>.  <b>Cálculo</b>: una topografía se nivela mapa a mapa — se le resta su plano de mínimos cuadrados ([[process.plane]]) o la media de cada línea (<i>z</i> − ⟨<i>z</i>⟩<sub>línea</sub>)
—; las corrientes y el dI/dV se mantienen tal como se midieron.  Los mapas con otro número de píxeles se remuestrean al del primero, como hace Redimensionar
([[process.geometry]]).  La pila es <i>S</i>(<i>i</i>, <i>j</i>, <i>V</i><sub>g</sub>), con los voltajes de puerta ordenados; si un voltaje de puerta
se midió más de una vez: la media de sus mapas, o el primero o el último medido.  El corte lineal, la vista 3D, las normalizaciones y la
transformada de Fourier son los de la ventana QPI, con <i>V</i><sub>g</sub> en lugar de <i>E</i> ([[advanced.qpi]],
[[advanced.qpi-fft]]).  <b>Buscar red</b>: los picos de Bragg <b>Q</b><sub>1</sub>, <b>Q</b><sub>2</sub> de la transformada del mapa;
las filas del espacio real, a partir de la relación recíproca, (<b>a</b><sub>1</sub> <b>a</b><sub>2</sub>) = 2π ((<b>Q</b><sub>1</sub>
<b>Q</b><sub>2</sub>)ᵀ)<sup>−1</sup>.</p>
</how>
"""),
    'advanced.lawler-fujita': (
        '1512d90ba1',
        'Corrección de Lawler–Fujita',
        'Elimine las distorsiones lentas de un escaneo con resolución atómica (creep, deriva, calibración) a partir de su red, llevándolo a la red medida o a una red ideal; campo de desplazamiento y deformación.',
        """
<p><m>Procesamiento avanzado ▸ Corrección de Lawler–Fujita</m> (la ventana de imagen activa; M. J. Lawler et al., Nature 466, 347 (2010))
elimina las distorsiones lentas de un escaneo con resolución atómica — creep del piezoeléctrico, deriva térmica, errores de calibración — en una ventana
propia (la ventana de imagen no se modifica): p. ej. topografías y mapas de dI/dV corregidos antes de [[advanced.qpi]].</p>
<ul>
<li><b>Referencia</b>: el canal cuya red determina la corrección (al principio, la topografía).</li>
<li><b>Picos de Bragg</b>: los dos más intensos de direcciones distintas, hallados en la transformada de Fourier; para una <b>red
hexagonal</b>, también el <b>tercero</b> (<i>3 picos de Bragg</i>, activado al principio: el desplazamiento por mínimos cuadrados a partir de los tres).  Un clic en
<i>FFT antes</i> elige otro pico.  Una <b>comprobación de la red</b> indica (verde / rojo) si los picos forman una sola red.</li>
<li><b>σ</b>: el ancho sobre el que se promedia la fase de la red (al principio, 2 periodos de red; un valor más corto sigue distorsiones más rápidas,
uno más largo tiene menos ruido).</li>
<li><b>Red después de la corrección</b>: <i>tal como se midió</i> (solo se eliminan las distorsiones lentas) o una <b>red ideal cuadrada /
hexagonal</b> de constante <i>a</i> y orientación dadas — se corrigen también la calibración de longitud del escáner, el ángulo entre sus ejes y una
deriva uniforme.</li>
<li>Imágenes: la imagen y la imagen corregida, la FFT antes (picos medidos rodeados con un círculo) y después (picos ideales marcados con una cruz), el
<b>campo de desplazamiento</b> |u| con flechas, u<sub>x</sub>, u<sub>y</sub>, las fases de la red, las deformaciones ε<sub>xx</sub>,
ε<sub>yy</sub>, ε<sub>xy</sub> y la rotación ω.</li>
<li><b>Crear ventana</b> en la esquina de cada imagen, visible con el ratón sobre ella: la imagen, la imagen corregida
(<b>todos los canales se corrigen igual</b>), las transformadas, el campo de desplazamiento.  También pueden corregirse <b>otras ventanas de imagen</b> (con los mismos píxeles): con este campo de desplazamiento (otros
canales del mismo escaneo), o cada una con el suyo propio sobre esta red (una serie de mapas llevados a una misma red).</li>
</ul>
<how>
<p><b>Datos usados</b>: el canal de referencia de la imagen tal como se muestra, <i>T</i>(<b>r</b>), con <b>r</b> en píxeles; con su plano
restado y media 0.</p>
<p><b>Modelo</b>: la red distorsionada por un desplazamiento <b>u</b>(<b>r</b>) de variación lenta,</p>
<formula>T(<b>r</b>) = Σ<sub>i</sub> cos( Q̃<sub>i</sub>·(<b>r</b> + <b>u</b>(<b>r</b>)) + … )</formula>
<p>con Q̃<sub>i</sub> los vectores de Bragg de la red que debería ser (la red media medida, o la ideal cuadrada /
hexagonal: |Q̃| = 2π/<i>a</i> o 4π/(√3 <i>a</i>), a 90° o 60° entre sí).</p>
<p><b>1. Picos de Bragg</b> <b>Q</b><sub>i</sub>: los máximos de |FFT| de la imagen (ventana de Hann), refinados hasta una fracción de píxel de la
transformada.  <b>2. Lock-in</b> de cada pico:</p>
<formula>A<sub>i</sub>(<b>r</b>) = Σ<sub><b>r</b>′</sub> T(<b>r</b>′) e<sup>−i<b>Q</b>i·<b>r</b>′</sup> · exp(−|<b>r</b> − <b>r</b>′|²/2σ²) / (2πσ²),
&nbsp;&nbsp; θ<sub>i</sub>(<b>r</b>) = arg A<sub>i</sub>(<b>r</b>) (desenvuelta)</formula>
<p>(calculado en el espacio de Fourier, siendo la transformada de la gaussiana e<sup>−σ²|k|²/2</sup>; bordes reflejados).  <b>3. Fases respecto a la
red ideal</b>: φ<sub>i</sub>(<b>r</b>) = (<b>Q</b><sub>i</sub> − Q̃<sub>i</sub>)·<b>r</b> + θ<sub>i</sub>(<b>r</b>) = Q̃<sub>i</sub>·<b>u</b>(<b>r</b>),
tras restar sus fases medias.  <b>4. Desplazamiento</b>: con dos picos, el sistema 2 × 2 Q̃<sub>i</sub>·<b>u</b> = φ<sub>i</sub> se resuelve
exactamente; con tres (hexagonal), por mínimos cuadrados, <b>u</b> = <i>Q</i><sup>+</sup>φ (<i>Q</i><sup>+</sup> es la pseudoinversa de la
matriz 3 × 2 de los Q̃<sub>i</sub>).  <b>5. Corrección</b>: la imagen corregida en <b>s</b> es la medida en el <b>r</b>
tal que <b>r</b> + <b>u</b>(<b>r</b>) = <b>s</b>, hallado mediante iteraciones de punto fijo <b>r</b> ← <b>s</b> − <b>u</b>(<b>r</b>) e interpolado
bilinealmente:</p>
<formula>T<sub>corr</sub>(<b>s</b>) = T(<b>r</b>), &nbsp; <b>r</b> + <b>u</b>(<b>r</b>) = <b>s</b> &nbsp;&nbsp; (puntos procedentes de fuera de la
imagen: sin datos)</formula>
<p><b>Deformación y rotación</b> (ejes físicos, <i>y</i> hacia arriba, derivadas por diferencias centrales):</p>
<formula>ε<sub>xx</sub> = ∂u<sub>x</sub>/∂x, &nbsp; ε<sub>yy</sub> = ∂u<sub>y</sub>/∂y, &nbsp; ε<sub>xy</sub> = ½(∂u<sub>x</sub>/∂y +
∂u<sub>y</sub>/∂x), &nbsp; ω = ½(∂u<sub>y</sub>/∂x − ∂u<sub>x</sub>/∂y)</formula>
<p>Los demás canales (y otras imágenes del mismo escaneo) se remuestrean con el mismo <b>u</b>.</p>
</how>
"""),
    'advanced.qpi': (
        '409772da93',
        'Análisis de datos QPI',
        'Mapas dI/dV medidos de una polarización en una, o una rejilla, como una sola pila frente a x, y y la energía — los cortes lineales dan la dispersión; la ventana QPI.',
        """
<p><m>Procesamiento avanzado ▸ Análisis de datos QPI</m> (interferencia de cuasipartículas; cualquier ventana puede estar activa) crea una <b>pila de mapas
frente a la energía</b>, mostrada con un corte lineal — la dispersión; su transformada de Fourier da la QPI frente a q<sub>x</sub>,
q<sub>y</sub> y E ([[advanced.qpi-fft]]).</p>
<h3>Crear la pila</h3>
<ul>
<li>La ventana enumera las <b>ventanas de imagen del espacio de trabajo</b>, cada una un mapa dI/dV a una polarización, y los <b>archivos seleccionados en el
explorador de datos</b> (no abiertos en ventanas).  Permanece abierta junto al explorador: los archivos <b>seleccionados en el explorador se
enumeran</b> a medida que cambia la selección (<k>Ctrl</k> / <k>Shift</k> + clic para añadir más; un archivo que sigue en la lista conserva su marca,
su señal y su polarización); <b>Seleccionar automáticamente archivos similares</b> (desmarcado en cada apertura) enumera los archivos de la carpeta con nombre como el
elegido (el mismo nombre con otra polarización y otro contador) y los selecciona en el explorador.  Volver a elegir la opción de menú trae la
ventana al frente.  Para cada mapa: su <b>señal</b> (el canal dI/dV, hallado por su nombre;
puede elegirse otro) y su <b>polarización</b> (de la cabecera, o si no del nombre del archivo, p. ej. "map_-50mV_003.sxm"; puede
escribirse).  Los mapas con un canal dI/dV aparecen marcados al principio (un mapa cuya imagen corregida por Lawler–Fujita también está abierta: solo la
corregida).  <i>Dirección de escaneo</i>; <i>With the processing of each window</i>.</li>
<li>O una ventana de <b>espectroscopía en rejilla</b>: sus mapas en cada valor de barrido, tal como se muestran o tal como se midieron.</li>
<li><b>Eje de energía</b>: E − E<sub>F</sub> = e·V (polarización en la muestra), −e·V (polarización en la punta) o la propia polarización; en meV.</li>
<li><b>Crear pila</b> abre una <b>ventana QPI</b> (la ventana de selección se cierra): los mapas con otro número de píxeles se remuestrean, los mapas a
la misma polarización se promedian, y los mapas de áreas distintas se rechazan; se conserva la topografía.</li>
</ul>
<h3>La ventana QPI</h3>
<p>Una ventana de rejilla ([[windows.grid]]) frente a la energía: el mapa a la energía elegida, el espectro del punto pulsado,
el <b>modo expandido</b> (Barra de herramientas de imagen ▸ Modo expandido: los mapas a varias energías uno junto a otro — en el espacio real, o en
el espacio q para una pila QPI — para compararlos, con <i>Crear ventana</i> bajo el mapa sobre el que está el ratón; solo los mapas, sin el
corte lineal, la vista 3D ni el espectro), Seleccionar puntos / áreas, Zoom, Plano global / Suavizar / Aplanar / Ecualizar / Derivada /
Derivada avanzada / Filtros no lineales de cada mapa (el corte lineal, la dispersión, la vista 3D y la transformada de Fourier
toman los mapas así procesados, con un nombre que lo indica: "dLI_Demod_1_X/dx (per pixel)"), Buscar máximo y mínimo (en su q<sub>x</sub>,
q<sub>y</sub> en el espacio q), paletas, copias, Guardar como, sesiones.  <b>Espejo</b> abre la pila reflejada en una ventana QPI nueva,
con su corte lineal reflejado con ella (la misma dispersión); en el espacio q el espejo es respecto a q = 0, exactamente (q<sub>x</sub> →
−q<sub>x</sub>).  Los mapas medidos de uno en uno conservan la escala de colores de sus ventanas de imagen.</p>
<ul>
<li><b>Cada mapa</b>: normalizado para que los mapas de energías distintas sean comparables — <i>As is</i>, <i>÷ its mean</i>, <i>0 … 1</i> o
<i>(x − mean) ÷ σ</i>.</li>
<li><b>Vista 3D</b>: los mapas a varias energías apilados en perspectiva, con el corte lineal dibujado sobre cada uno y la dispersión como una
lámina a través de la pila (<i>Mapas</i>, <i>Altura</i>, <i>Opacidad</i>, <i>Cortar</i>, <i>Perspectiva</i>; arrastrar con el botón izquierdo gira, la rueda
amplía, arrastrar con el derecho desplaza).</li>
<li><b>Corte lineal</b>: una línea naranja sobre el mapa (arrastre sus extremos o la línea) y, a su lado, la <b>dispersión</b> — la señal
a lo largo de la línea frente a la energía.  <i>Ancho</i> (se promedian líneas paralelas), <i>Ángulo</i>, <i>Eje simétrico</i> (posiciones contadas
desde el centro), <i>Promedio ±q</i> (espacio q), <i>Each energy</i> normalizada.  La línea roja es la energía del mapa, la azul
una posición del corte cuyo espectro (una EDC) se muestra debajo.  Con el <b>Corte lineal</b> (junto a <i>3D view</i>) desactivado: la línea, sus
controles, la dispersión y su lámina en la vista 3D desaparecen — solo los mapas, con el espectro del punto pulsado a su lado
(la Corrección de deriva y la transformada de Fourier se mantienen); al activarlo de nuevo: el corte donde estaba.  <b>Corte abierto</b> abre la dispersión como una ventana de
espectroscopía en línea (cortes EDC y MDC, cascada, derivadas, FFT 2D…).</li>
<li><b>Crear ventana</b> en la esquina inferior izquierda de cada panel, junto a su botón "A" (visible, como él, con el ratón sobre
el panel; nunca en las copias): en el del <b>mapa</b>, el mapa mostrado en una ventana de imagen propia (tal como se muestra: su procesamiento,
colores, contraste — como en las ventanas de rejilla); en el de la <b>dispersión</b>, el corte como una ventana de espectroscopía en línea (como
<i>Corte abierto</i>); en el de la <b>vista 3D</b>, la vista 3D tal como está en una <b>ventana propia</b> — los mapas apilados como una
cascada, el corte y su lámina —, dibujada de nuevo a partir de su propia copia de los mapas tal como se muestran: girada, ampliada, con sus <i>Mapas</i>,
<i>Altura</i>, <i>Opacidad</i>, <i>Cortar</i>, <i>Perspectiva</i> y el mapa resaltado (su deslizador) independientes de la ventana de la que
procede; Edición ▸ Copiar y Archivo ▸ Guardar como (PNG, TIFF, JPEG) toman su imagen, y las sesiones la conservan.  El del espectro: junto a su
botón de líneas de cuadrícula.</li>
<li><b>Corrección de deriva…</b> y <b>Fourier transform (QPI)…</b>: [[advanced.qpi-fft]].</li>
</ul>
<how>
<p><b>Datos usados</b>: los mapas dI/dV marcados, <i>g</i><sup>(V)</sup><sub>i,j</sub> (la señal elegida, tal como se midió o con el procesamiento de cada
ventana), cada uno con su polarización <i>V</i>; o todos los mapas de una rejilla.  <b>Energía</b>: <i>E</i> = <i>eV</i> (polarización en la
muestra), −<i>eV</i> (polarización en la punta) o el propio <i>V</i>, en meV.</p>
<p><b>Pila</b>: <i>S</i>(<i>i</i>, <i>j</i>, <i>E</i>) con las energías ordenadas; los mapas a la misma polarización se promedian píxel a píxel;
los mapas con otro número de píxeles se remuestrean al del primero ([[process.geometry]] ▸ Redimensionar).</p>
<p><b>Cada mapa</b> se normaliza sobre sus píxeles (y <b>cada energía</b> del corte sobre sus posiciones), con ⟨ ⟩ y σ sobre ellos:</p>
<formula>÷ su media: S/⟨S⟩ &nbsp;&nbsp; 0 … 1: (S − min S)/(max S − min S) &nbsp;&nbsp; (x − media) ÷ σ: (S − ⟨S⟩)/σ</formula>
<p><b>Corte lineal</b> de <b>P</b><sub>0</sub> a <b>P</b><sub>1</sub> (píxeles): <i>n</i> = ⌈<i>L</i>⌉ + 1 puntos <b>P</b><sub>k</sub> =
<b>P</b><sub>0</sub> + (<i>k</i>/(<i>n</i> − 1))(<b>P</b><sub>1</sub> − <b>P</b><sub>0</sub>), y para un <i>Ancho</i> <i>w</i>, <i>w</i>
líneas paralelas separadas un píxel a través de él (desplazamientos (<i>m</i> − (<i>w</i> − 1)/2) <b>n̂</b>, con <b>n̂</b> la normal unitaria); en cada
punto y energía el valor se interpola bilinealmente ([[process.profile]]) y se promedia sobre las <i>w</i> líneas:</p>
<formula>D(s<sub>k</sub>, E) = (1/w) Σ<sub>m</sub> S( <b>P</b><sub>k</sub> + (m − (w − 1)/2) <b>n̂</b>, E ), &nbsp;&nbsp; s<sub>k</sub> = (k/(n −
1)) · L</formula>
<p>(<i>Eje simétrico</i> / por <i>q</i> = 0: <i>s</i><sub>k</sub> − <i>L</i>/2; <i>Promedio ±q</i>: ½[<i>D</i>(<i>s</i>) +
<i>D</i>(−<i>s</i>)]).  El espectro de abajo es <i>D</i>(<i>s</i>, <i>E</i>) en la posición elegida (una EDC).</p>
</how>
"""),
    'advanced.qpi-fft': (
        '214eff1f74',
        'QPI: corrección de deriva y transformada de Fourier',
        'Registrar los mapas de una pila unos sobre otros y eliminar sus distorsiones; transformarlos al espacio q con fondo, ventana, relleno y simetrización.',
        """
<h3>Corrección de deriva… (espacio real)</h3>
<p>Los mapas registrados unos sobre otros y sin sus distorsiones, en una ventana QPI nueva (la propia pila no cambia).</p>
<ul>
<li><i>Referencia</i>: las imágenes que se siguen — la topografía de cada mapa (lo mejor: su contraste no cambia con la energía),
los propios mapas dI/dV, o la topografía de la pila (una sola corrección para todos los mapas, p. ej. una rejilla).</li>
<li><b>Align the maps</b>: el desplazamiento de cada mapa respecto al mapa mostrado, por correlación cruzada de las referencias promediadas sobre el
periodo de la red, refinado mediante las fases de la red (una fracción de píxel).</li>
<li><b>Corrección de Lawler–Fujita</b> de cada mapa a partir de sus picos de Bragg (σ: 2 periodos de la red al principio): todos los mapas llevados a la
misma red ([[advanced.lawler-fujita]]).  <i>One correction for every map</i>, <i>Recortar al área medida en todos los
mapas</i>.  Los desplazamientos, los picos, σ y el desplazamiento máximo se anotan en la Info de la ventana nueva.</li>
</ul>
<h3>Transformada de Fourier (QPI)… (espacio real)</h3>
<p>Cada mapa, tal como se muestra, se:</p>
<ol>
<li>normaliza (ninguna, ÷ su media, ÷ su desviación típica);</li>
<li>le resta su <b>fondo</b> (media, plano, superficie de 2.º orden, línea a línea);</li>
<li><b>enventana</b> (Hann, Hamming, Blackman…: sin cruz en q = 0 debida a los bordes);</li>
<li><b>rellena con ceros</b> si se desea (×2, ×4: pasos de q más finos) y se transforma por Fourier — módulo |F| o potencia |F|²;</li>
<li>y luego, opcionalmente, se le quita el centro (un disco alrededor de q = 0), se <b>simetriza</b> (espejo, C2, C3, C4, C6, con espejos en un
ángulo, p. ej. a lo largo de un pico de Bragg), se suaviza con una gaussiana, se muestra en escala de raíz cuadrada o logarítmica, y se limita a |q<sub>x</sub>|,
|q<sub>y</sub>| ≤ q.</li>
</ol>
<p>q = 2π/λ (o 1/λ, π/λ) en 1/Å o 1/nm.  La configuración se conserva.  La pila QPI se abre en una ventana QPI nueva en el espacio q (ejes
q<sub>x</sub>, q<sub>y</sub> centrados en q = 0; la lectura da |q| y λ); su corte lineal pasa <b>por q = 0</b> (arrastre un
extremo y el otro lo sigue; la dispersión de −q a +q); con <i>Por q = 0</i> desactivado: en cualquier lugar, con <i>Promedio ±q</i>.</p>
<how>
<p>QPI: la dispersión elástica de las cuasipartículas en los defectos crea ondas estacionarias en la densidad local de estados con vectores de onda
q = k<sub>f</sub> − k<sub>i</sub> que conectan puntos de igual energía de la estructura de bandas; la transformada de Fourier de un
mapa dI/dV a la energía E las muestra como rasgos en esos q, y seguirlos en E da la dispersión.  La ventana
elimina la discontinuidad de los bordes, que añadiría una cruz brillante en q = 0; la simetrización promedia la transformada sobre las
operaciones de simetría del cristal para elevar los rasgos débiles por encima del ruido (úsela solo cuando la física tenga esa simetría).</p>
<p><b>Corrección de deriva</b>: el desplazamiento <b>d</b><sub>E</sub> de la imagen de referencia de cada mapa respecto al mapa de referencia, por
correlación cruzada como en [[process.average-images]] (las referencias suavizadas antes sobre aproximadamente un periodo de la red, para que el
desplazamiento no esté desviado en un vector de red), refinado luego mediante las fases de la red: una onda cos(<b>q</b>·<b>r</b> + φ) desplazada en <b>d</b>
tiene la fase φ − <b>q</b>·<b>d</b>, de modo que <b>q</b><sub>i</sub>·<b>d</b> = φ<sub>i,ref</sub> − φ<sub>i,map</sub> para dos ondas de Bragg (en
la rama de 2π más cercana al desplazamiento de la correlación).  La corrección de Lawler–Fujita de cada mapa es la de
[[advanced.lawler-fujita]], con todos los mapas llevados a la red del mapa de referencia (sus fases elegidas en la rama de las de la
referencia).  Ambas se aplican en un único remuestreo bilineal de cada mapa.</p>
<p><b>Transformada de Fourier</b> de cada mapa <i>S</i>(<b>r</b>, <i>E</i>) tal como se muestra (líneas tomadas de abajo arriba, para que
<i>q</i><sub>y</sub> apunte hacia arriba):</p>
<ol>
<li>normalizado: <i>S</i>/⟨<i>S</i>⟩ o (<i>S</i> − ⟨<i>S</i>⟩)/σ;</li>
<li>fondo restado: su media, su plano de mínimos cuadrados o su superficie de 2.º orden ([[process.plane]]), o la media de cada
línea; luego su media se pone a 0 y los píxeles sin datos a 0;</li>
<li>multiplicado por la ventana <i>w</i>(<b>r</b>) = <i>w</i>(<i>x</i>)·<i>w</i>(<i>y</i>) (fórmulas de [[process.fft]]: Hann
0.5 − 0.5 cos 2π<i>s</i>, …, <i>s</i> = posición / (<i>N</i> − 1));</li>
<li>rellenado con ceros hasta <i>pN</i><sub>x</sub> × <i>pN</i><sub>y</sub> (<i>p</i> = 1, 2, 4) y transformado:</li>
</ol>
<formula>Q(<b>q</b>, E) = | Σ<sub><b>r</b></sub> w(<b>r</b>) S̃(<b>r</b>, E) e<sup>−i<b>q</b>·<b>r</b></sup> | / Σ<sub><b>r</b></sub> w(<b>r</b>) &nbsp;&nbsp;
(o su cuadrado), &nbsp; δq<sub>x</sub> = 2π / (pN<sub>x</sub>Δx)</formula>
<ol start="5">
<li>el disco |<b>q</b>| ≤ <i>R</i> (píxeles de la transformada) se pone a 0, si se pide;</li>
<li><b>simetrizado</b>: promediado sobre las operaciones <i>R</i><sub>m</sub> de la simetría (rotaciones de 2π<i>k</i>/<i>n</i>,
<i>n</i> = 2, 3, 4, 6, y con espejos, cada una tras el espejo respecto a la línea de ángulo α), Q<sub>sym</sub>(<b>q</b>) =
(1/<i>M</i>) Σ<sub>m</sub> Q(<i>R</i><sub>m</sub><b>q</b>), interpolado linealmente (una operación que cae fuera de la transformada se
omite);</li>
<li>suavizado con una gaussiana de σ píxeles de la transformada; mostrado tal cual, como √Q o log₁₀ Q; limitado a |<i>q</i><sub>x</sub>|,
|<i>q</i><sub>y</sub>| ≤ <i>q</i><sub>max</sub>.</li>
</ol>
<p><i>q</i> = 2π/λ (o 1/λ, π/λ, según lo elegido), en 1/Å o 1/nm.</p>
</how>
"""),
    'advanced.gpa': (
        '0aae826cd4',
        'Análisis de fase geométrica (GPA)',
        'Las modulaciones de un mapa — red, CDW, PDW, moiré — como mapas de su amplitud, su fase y su vector de onda local; deformación, defectos, conmensurabilidad, comparaciones; frente a la energía; mapas de gap.',
        """
<p>El <b>análisis de fase geométrica</b> (M. J. Hÿtch et al., Ultramicroscopy 74, 131 (1998); en STM: Lawler et al. 2010, Mesaros et
al., Science 333, 426 (2011)) cartografía las modulaciones periódicas de un mapa — su red atómica, una onda de densidad de carga (CDW), la modulación
del gap de una onda de densidad de pares (PDW), un patrón de moiré — en una ventana propia.</p>
<ul>
<li><m>… ▸ Imagen (topografía, mapa dI/dV, mapa de gap...)</m>: la ventana de imagen activa.</li>
<li><m>… ▸ Mapas frente a la energía (rejilla, pila QPI)</m>: la rejilla o pila QPI activa en el espacio real (el mapa a la energía
elegida, y las curvas frente a la energía).</li>
<li><m>… ▸ Mapa de gap de una rejilla (para una PDW)</m>: Δ(r) de la rejilla activa a partir de sus picos de coherencia — el punto más alto de cada espectro
entre <i>from</i> y <i>to</i> por encima (E₊) y por debajo (E₋) del centro, refinado con una parábola; Δ = (E₊ − E₋)/2, Δ₊, Δ₋, las
alturas de los picos y su cociente.  <i>Crear ventana</i> abre los mapas; su GPA muestra la modulación del gap de una PDW.</li>
</ul>
<h3>La ventana</h3>
<ul>
<li><b>Vectores de onda</b> (una tabla: nombre, tipo, |q|, periodo, dirección, contraste — por debajo de 3: débil): los <b>picos de Bragg</b> (dos,
tres para una red hexagonal) y las <b>modulaciones</b> más intensas dentro del primer anillo de Bragg, hallados al principio.  Una pila los busca en
todos sus mapas a la vez.  <b>Haga clic en la transformada de Fourier</b> para añadir o mover un pico.  <b>Conmensurado…</b> añade una referencia exactamente en
Q = (m/n)·G (p. ej. 2/7·G₁, 1/3·G).</li>
<li><b>σ</b> (2 periodos de la onda más larga al principio): la resolución espacial de los mapas.  <b>Adaptive references</b> (de Jong
et al., Nat. Commun. 13, 70 (2022)): donde el vector de onda se aleja de Q (dominios, deformación, moiré), unas referencias sobre una rejilla
alrededor de Q mantienen correctas la amplitud y la fase.</li>
<li><b>Los mapas</b>: <b>amplitud</b>, <b>fase</b> (−π … π, paleta cíclica), <b>fase relativa a la red</b>, la
<b>modulación sola</b> (filtrada por Fourier), el <b>vector de onda local</b> |q|, periodo, dirección, Δq, la
<b>conmensurabilidad</b> |q|/|G| y la inconmensurabilidad.  La <b>red</b>: desplazamiento, deformaciones, dilatación, rotación.  Un
<b>moiré</b>: el <b>ángulo de giro</b> local y la <b>heterodeformación</b>.  El marco discontinuo: a menos de 2σ de los bordes, excluido de las
estadísticas.</li>
<li><b>Defectos topológicos</b> (rojo +1, azul −1): puntos alrededor de los cuales φ gira ±2π — vórtices de la CDW, dislocaciones de la red
(con su <b>vector de Burgers</b>).</li>
<li><b>Histograma</b> del mapa mostrado (una fase ponderada por la amplitud, su media circular y su coherencia).</li>
<li><b>Compare two modulations</b>: la fase de la onda A frente a la de la onda B (este u otro mapa), con el lock-in de B hecho en n·Q<sub>A</sub>
para que φ<sub>B</sub> − n·φ<sub>A</sub> no dependa del origen; su correlación y sus defectos compartidos.</li>
<li><b>Frente a la energía</b> (una pila): la amplitud media, su profundidad, la fase frente al mapa elegido o frente al mapa a la
<b>energía opuesta</b> (la inversión de contraste de una CDW a través de E<sub>F</sub>: π).</li>
<li><b>Resumen</b> (<i>Copiar</i>) y <b>Crear ventana</b> para cada mapa, transformada, histograma y curva — en la esquina de
cada imagen, visible con el ratón sobre ella.</li>
</ul>
<how>
<p><b>Datos usados</b>: el mapa tal como se muestra, <i>T</i>(<b>r</b>) (<b>r</b> en píxeles, desde el píxel superior izquierdo), con el plano restado;
para una pila, todos los mapas.  Los vectores de onda <b>Q</b> (rad/píxel) son los picos de |FFT| refinados a una fracción de píxel de la
transformada (o el <b>Q</b> conmensurado = (<i>m</i>/<i>n</i>)<b>G</b>).</p>
<p><b>Modelo</b> cerca de un pico <b>Q</b>: <i>T</i>(<b>r</b>) ≈ <i>a</i>(<b>r</b>) cos(<b>Q</b>·<b>r</b> + φ(<b>r</b>)).  <b>Lock-in</b>:</p>
<formula>A(<b>r</b>) = [ T(<b>r</b>) e<sup>−i<b>Q</b>·<b>r</b></sup> ] * g<sub>σ</sub>(<b>r</b>) = ½ a(<b>r</b>) e<sup>iφ(<b>r</b>)</sup>, &nbsp;&nbsp;
g<sub>σ</sub>(<b>r</b>) = exp(−|<b>r</b>|²/2σ²)/(2πσ²)</formula>
<p>— la parte de la transformada a menos de aproximadamente 1/σ de <b>Q</b>, llevada a <i>q</i> = 0: σ fija la resolución espacial, y los
picos más cercanos que aproximadamente 1/σ a <b>Q</b> se incluyen con él.</p>
<formula>amplitud a = 2|A|, &nbsp; fase φ = arg A ∈ (−π, π], &nbsp; vector de onda local <b>q</b> = <b>Q</b> + ∇φ, &nbsp; periodo 2π/|<b>q</b>|</formula>
<p>∇φ a partir de los saltos de fase envueltos hacia los vecinos, ∂φ/∂<i>x</i> ≈ ½[arg(<i>A</i><sub>i+1</sub><i>A</i>*<sub>i</sub>) +
arg(<i>A</i><sub>i</sub><i>A</i>*<sub>i−1</sub>)] (sin desenvolver).  Conmensurabilidad |<b>q</b>|/|<b>G</b>|; Δ<b>q</b> = <b>q</b> − <b>Q</b>.</p>
<p><b>Referencias adaptativas</b>: el lock-in se repite con referencias <b>Q</b> + δ<b>Q</b> sobre una rejilla alrededor de <b>Q</b>; en cada
píxel se conserva la de mayor |<i>A</i>| y su amplitud se corrige por el desajuste restante (una referencia fija pierde el
factor e<sup>−σ²|Δq|²/2</sup>).</p>
<p><b>Red</b> (dos o tres picos de Bragg <b>G</b><sub>i</sub>): φ<sub>i</sub> = −<b>G</b><sub>i</sub>·<b>u</b> da el
desplazamiento <b>u</b> (exactamente, o por mínimos cuadrados a partir de tres), y la deformación a partir de los gradientes de fase,
∂<sub>j</sub>φ<sub>i</sub> = −Σ<sub>k</sub> G<sub>ik</sub> ∂<sub>j</sub>u<sub>k</sub>: ε<sub>xx</sub>, ε<sub>yy</sub>, ε<sub>xy</sub>, dilatación
ε<sub>xx</sub> + ε<sub>yy</sub>, rotación ω (como en [[advanced.lawler-fujita]]).  La fase de una modulación <b>relativa a la red</b>:
φ + <b>Q</b>·<b>u</b>.</p>
<p><b>Defectos topológicos</b>: alrededor de cada plaqueta de 2 × 2 píxeles los saltos de fase envueltos suman 2π<i>w</i>,
<i>w</i> = ±1 (el número de vueltas); se conservan donde la amplitud de la modulación alrededor es al menos una fracción de su amplitud
típica, lejos de los bordes (2σ), y sin pares ± no resueltos a menos de unos pocos σ.  El <b>vector de Burgers</b> de una
dislocación, a partir de los números de vueltas <i>w</i><sub>i</sub> de las fases de Bragg: <b>b</b> · <b>G</b><sub>i</sub> = −2π<i>w</i><sub>i</sub>.</p>
<p><b>Moiré</b> (tres picos <b>k</b><sub>i</sub> de una bicapa girada de constante de red <i>a</i>): para ángulos pequeños
<b>k</b><sub>i</sub> = <i>T</i> <b>G</b><sub>i</sub>, <i>T</i> = θ<i>J</i> − <i>E</i> (<i>J</i>, un cuarto de vuelta; <i>E</i>, la heterodeformación),
|<b>G</b>| = 4π/(√3 <i>a</i>); con los valores singulares <i>s</i><sub>1</sub> ≥ <i>s</i><sub>2</sub> de la aplicación que lleva el triplete
ideal a los <b>k</b><sub>i</sub>(<b>r</b>) locales:</p>
<formula>d = (s<sub>1</sub> − s<sub>2</sub>)/2 = ε(1 + ν)/2, &nbsp;&nbsp; θ = √( ((s<sub>1</sub> + s<sub>2</sub>)/2)² − ε<sub>iso</sub>² ),
&nbsp; ε<sub>iso</sub> = ε(1 − ν)/2</formula>
<p>(heterodeformación uniaxial ε, coeficiente de Poisson ν).  <b>Comparar</b>: Δφ = φ<sub>B</sub> − <i>n</i>φ<sub>A</sub> (lock-in de B en
<i>n</i><b>Q</b><sub>A</sub>, independiente del origen); con pesos <i>w</i> a partir de las amplitudes, la media circular
arg Σ <i>w</i> e<sup>iΔφ</sup>, la coherencia <i>C</i> = |Σ <i>w</i> e<sup>iΔφ</sup>| / Σ <i>w</i> (1: la misma diferencia
en todas partes) y la dispersión circular √(−2 ln <i>C</i>); la correlación de Pearson de |<i>A</i>| y |<i>B</i>|.  <b>Frente a la
energía</b>: el lock-in de cada mapa, su amplitud
media y su fase en cada <i>E</i>.</p>
<p><b>Mapa de gap</b>: cada espectro (suavizado con una gaussiana sobre unos pocos puntos) tiene su punto más alto entre <i>from</i> y
<i>to</i> por encima del centro en <i>E</i><sub>+</sub> y por debajo en <i>E</i><sub>−</sub>, cada uno refinado por el vértice de la
parábola que pasa por él y sus vecinos (sin valor en un extremo del rango): Δ = (<i>E</i><sub>+</sub> −
<i>E</i><sub>−</sub>)/2, Δ<sub>+</sub> = <i>E</i><sub>+</sub> − centro, Δ<sub>−</sub> = centro − <i>E</i><sub>−</sub>, las alturas de los
picos y su cociente.</p>
</how>
"""),
    'advanced.maps': (
        'e0b0dffba3',
        'Mapas espectroscópicos',
        'Mapas hechos con los espectros de una rejilla — cada espectro ajustado, características e integrales, cocientes sin punto de consigna — y el promedio radial de un mapa alrededor de puntos.',
        """
<p>Cada herramienta abre una ventana propia (la ventana de rejilla no cambia; conserva una copia de los espectros tal como se muestran: canal,
barrido, normalización, calibración del lock-in, procesamiento).  Un clic en un mapa muestra debajo el espectro de ese punto.</p>
<h3>Ajustar todos los espectros de una rejilla</h3>
<p><m>Procesamiento avanzado ▸ Mapas espectroscópicos ▸ Ajustar todos los espectros de una rejilla</m>: cada espectro ajustado con la configuración de una
<b>ventana de ajuste abierta</b> — un ajuste del gap o un ajuste Kondo abierto sobre la rejilla (<i>Open a gap fit / a Kondo fit on this grid</i>), o un
ajuste no lineal / definido por el usuario sobre una de sus curvas.  Configúrelo y pruébelo allí primero.  <b>Valores iniciales</b>: el resultado del
punto ajustado justo antes (fila a fila, en zigzag — siempre un vecino), los de la ventana de ajuste, o hallados a partir de cada
espectro; un ajuste que no converge o termina mucho peor de lo típico se rehace desde sus propios valores iniciales.
<b>Espectros</b>: cada punto, o promediados antes en bloques de 2 × 2 … 5 × 5.  El progreso, con el tiempo restante; <i>Detener</i> conserva los ajustes hechos.
Los mapas: cada parámetro y su error, R², χ² reducido, convergencia; <i>Ocultar R² por debajo de</i>, <i>Ocultar ajustes no convergidos</i>.</p>
<h3>Mapas de características e integrales</h3>
<p><m>… ▸ Mapas de características e integrales de una rejilla</m>: hasta 8 <b>medidas</b> sobre cada espectro — el <b>valor a una energía</b> (p. ej.
la conductancia a polarización cero), la <b>media</b> o la <b>integral</b> sobre un rango (peso espectral), un <b>pico</b> o un <b>valle</b> en un rango
(su energía refinada con una parábola, su valor, su prominencia, su anchura completa a media prominencia, su área — medidos sobre el espectro menos
la recta que une los extremos del rango; ninguno cuando el extremo está en un borde del rango).  Suavizado gaussiano
opcional previo.</p>
<h3>Mapas de cociente sin punto de consigna (Z, R)</h3>
<p><m>… ▸ Mapas de cociente sin punto de consigna (Z, R)</m>: Z(r, E) = g(r, +E) / g(r, −E) o R(r, E) = I(r, +E) / |I(r, −E)| (Kohsaka et
al., Science 315, 1380 (2007)) — una pila frente a E &gt; 0 que se abre en una <b>ventana QPI</b> (su transformada de Fourier: la QPI de
los mapas de cociente).</p>
<h3>Promedio radial y corte circular alrededor de un punto</h3>
<p><m>… ▸ Promedio radial y corte circular alrededor de un punto</m> (una imagen o una rejilla): la media del mapa en anillos alrededor de uno o
varios
<b>centros</b> (un clic añade uno, desplazado al máximo o mínimo más cercano si se desea; varios se promedian juntos), hasta un
radio, en anillos de una anchura dada.  El perfil ± su desviación típica y el <b>ajuste del núcleo</b>: f<sub>∞</sub> + A·(1 − tanh(r/ξ)),
f<sub>∞</sub> + A·e<sup>−r/ξ</sup> o f<sub>∞</sub> + A·e<sup>−r²/2ξ²</sup> — ξ con su error (alrededor de un vórtice: el tamaño del núcleo, cercano
a la longitud de coherencia).  Una rejilla: también <i>against the distance and the energy</i> (una ventana de espectroscopía en línea).</p>
<p><b>Corte circular</b> (<i>Perfil</i>: Corte circular): el mapa a lo largo de una circunferencia del radio elegido alrededor de los centros, frente
al ángulo (0° a lo largo de +X, en sentido antihorario), interpolado linealmente, promediado a lo largo del <i>Ancho</i> (radialmente) y sobre los
centros, ± la desviación típica de las muestras; se indica el armónico angular más intenso (cos nθ: un patrón de orden n).
De una rejilla, también todos los mapas: la señal frente al ángulo y la energía (una ventana de espectroscopía en línea).</p>
<h3>Isosuperficie (3D)</h3>
<p><m>… ▸ Isosuperficie (3D)</m> (una rejilla o una pila QPI): la superficie donde la señal es igual al <i>Nivel</i>, en la caja de
X, Y y la energía — el equivalente 3D de las curvas de nivel de un mapa, p. ej. una superficie de conductancia constante, o la
superficie de dispersión de una pila QPI.  Se traza por tetraedros marchantes (cada celda de ocho puntos dividida en seis tetraedros,
cada uno atravesado por un triángulo o un cuadrilátero donde el nivel separa sus vértices, con los puntos por interpolación
lineal) sobre la pila tal como se muestra, reducida a como mucho <i>Tamaño</i> puntos por lado; dibujada sombreada, con los triángulos
del más lejano al más cercano.  Arrastre para girar e inclinar, la rueda amplía; <i>Copiar imagen</i>, <i>Guardar imagen</i>.</p>
<how>
<p><b>Datos usados</b>: los espectros de la rejilla tal como se muestran, <i>g</i>(<b>r</b>, <i>E</i><sub>k</sub>) (con canal, barrido,
normalización, calibración y procesamiento), con <b>r</b> los puntos de la rejilla.</p>
<p><b>Mapas de ajuste</b>: cada espectro ajustado como en la ventana de ajuste elegida ([[advanced.gap]], [[advanced.kondo]],
[[advanced.nonlinear]], [[advanced.custom]]), recorriendo los puntos fila a fila, en zigzag, de modo que cada uno empiece desde el resultado de un
vecino.  <i>Promedio k × k</i>: <i>g</i>′(<b>R</b>, <i>E</i>) = media de los <i>k</i>² espectros del bloque <b>R</b>.  Un ajuste
que no converge, o termina con un χ² reducido muy por encima del típico, se rehace desde sus propios valores iniciales.</p>
<p><b>Mapas de características</b>, sobre cada espectro (opcionalmente suavizado con una gaussiana), en el rango [<i>E</i><sub>1</sub>,
<i>E</i><sub>2</sub>]:</p>
<formula>valor en E<sub>0</sub>: g(E<sub>0</sub>) (interpolación lineal) &nbsp;&nbsp; media: ⟨g⟩<sub>[E1, E2]</sub> &nbsp;&nbsp; integral:
∫<sub>E1</sub><sup>E2</sup> g dE (trapecios)</formula>
<p><b>Pico</b> (valle): sobre <i>g</i> menos la recta <i>L</i>(<i>E</i>) que une sus valores en <i>E</i><sub>1</sub> y
<i>E</i><sub>2</sub>, el punto más alto (más bajo), con su energía refinada por el vértice de la parábola que pasa por él y sus
vecinos; prominencia = <i>g</i> − <i>L</i> en ese punto; anchura completa a media prominencia (cruces interpolados linealmente); área =
∫(<i>g</i> − <i>L</i>) d<i>E</i> sobre el rango; sin valor cuando el extremo está en un borde del rango.</p>
<p><b>Mapas de cociente</b>: <i>Z</i>(<b>r</b>, <i>E</i>) = <i>g</i>(<b>r</b>, +<i>E</i>) / <i>g</i>(<b>r</b>, −<i>E</i>), <i>R</i>(<b>r</b>,
<i>E</i>) = <i>I</i>(<b>r</b>, +<i>E</i>) / |<i>I</i>(<b>r</b>, −<i>E</i>)| para <i>E</i> &gt; 0, con −<i>E</i> interpolada linealmente
entre las energías medidas.</p>
<p><b>Promedio radial</b> alrededor de los centros <b>c</b><sub>m</sub> (cada uno opcionalmente desplazado al máximo o mínimo más cercano):
la distancia física de cada píxel <i>d</i> = √((Δ<i>i</i>·Δ<i>x</i>)² + (Δ<i>j</i>·Δ<i>y</i>)²) lo sitúa en el anillo
<i>b</i> = ⌊<i>d</i>/anchura⌋ (<i>d</i> ≤ <i>r</i><sub>max</sub>); para cada anillo, sobre los píxeles de todos los centros, la distancia
media, el valor medio <i>f̄</i><sub>b</sub> y su desviación típica.  Los ajustes del núcleo (mínimos cuadrados no lineales sobre las
medias de los anillos, pesos iguales, ξ &gt; 0; ξ empieza donde el perfil está a medio camino entre su valor central y el lejano) dan ξ
con su error a partir de la covarianza: <i>f</i><sub>∞</sub> + <i>A</i>(1 − tanh(<i>r</i>/ξ)), <i>f</i><sub>∞</sub> +
<i>A</i> e<sup>−r/ξ</sup>, <i>f</i><sub>∞</sub> + <i>A</i> e<sup>−r²/2ξ²</sup>.</p>
<p><b>Por qué los cocientes no dependen del punto de consigna</b>: un mapa dI/dV tomado con la realimentación abierta en (V<sub>s</sub>, I<sub>s</sub>) es g(r, E) =
e·I<sub>s</sub>·N(r, E) / ∫₀<sup>eVs</sup> N(r, ε) dε — el factor de delante cambia de un punto a otro con la densidad de estados local
integrada (el "efecto del punto de consigna", que puede imprimir un falso contraste).  Es el mismo en +E y en −E,
así que se cancela en Z y R.</p>
</how>
"""),
    'advanced.force': (
        'fbd215706b',
        'Deconvolución del desplazamiento de frecuencia (ncAFM)',
        'La fuerza punta–muestra, la energía y el gradiente de fuerza a partir de una curva de desplazamiento de frecuencia Δf(z): Sader–Jarvis, método matricial, amplitud pequeña y grande.',
        """
<p><m>Procesamiento avanzado ▸ Deconvolución del desplazamiento de frecuencia</m> (una ventana de curvas Δf(Z)) halla la fuerza punta–muestra de una curva de
desplazamiento de frecuencia de FM-AFM, en un panel junto a la ventana (Δf medido, Δf deconvolucionado y recalculado a partir de la fuerza; la fuerza,
la energía o el gradiente de fuerza).  <i>Crear ventana</i>: fuerza, energía, gradiente de fuerza y ambos Δf frente a Z.</p>
<ul>
<li>El <b>cantiléver</b> — f₀, k, la amplitud (de cero a pico o de pico a pico) — leído del archivo cuando figura en él,
o escrito.</li>
<li>La curva: su Z (máximo acercamiento, o el centro de la oscilación: z = Z − a), qué extremo está lejos de la superficie, el
<b>Δf de largo alcance restado</b> — el del extremo lejano, un valor, una <b>curva fuera del sitio</b> (el mismo Δf(Z) medido sobre la superficie
desnuda junto al átomo o la molécula: otra curva de la ventana o de otra ventana de curvas Δf(Z); lo más fiable)
o una <b>ley de potencias</b> A/(z − z₀)ⁿ ajustada a la parte lejana de la curva (el fondo de van der Waals, extrapolado; dibujado
en trazo discontinuo sobre Δf): la fuerza hallada es entonces la de corto alcance —, Δf más allá de la curva (0, o una exponencial ajustada a su
20 % lejano), un suavizado de Savitzky–Golay.</li>
<li>La <b>comprobación</b>: el Δf de la fuerza recuperada frente a la curva (desajuste rms) — de unos pocos % o más: el método no
se adapta a la amplitud.</li>
<li>La <b>prueba del punto de inflexión</b> (Sader et al., Nat. Nanotechnol. 2018), automática: en cada punto de inflexión de la fuerza,
S = (z<sub>inf</sub>²/4)·F‴/F′ (z desde el máximo acercamiento).  Verde — <i>passed</i>: válida a esta amplitud; rojo —
<i>FAILED</i>: la amplitud está en la zona prohibida √(−F′/F‴) ≲ a ≲ z<sub>inf</sub>/2, la fuerza más cerca que
z<sub>inf</sub> − 2a puede ser un artefacto, y se indican las amplitudes con las que volver a medir.  Los puntos de inflexión se
marcan con un círculo sobre la fuerza.  Las fuerzas que coinciden a dos amplitudes son robustas.</li>
<li><b>Ajustar la fuerza</b>: una fuerza de <b>Morse</b> o de <b>Lennard-Jones</b> ajustada a la fuerza recuperada (sobre la curva, o hasta
una Z escrita): la profundidad del pozo (eV), la Z de equilibrio, la longitud de decaimiento, la atracción más intensa; dibujada en trazo discontinuo sobre la fuerza
(su potencial sobre la energía) y añadida a <i>Crear ventana</i>.  Las mismas leyes están en el Ajuste no lineal de curvas
(categoría <i>Interatomic forces</i>) para cualquier curva F(z) o U(z).</li>
</ul>
<h3>Métodos</h3>
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><b>Sader–Jarvis</b></td><td>cualquier amplitud (Appl. Phys. Lett. 84, 1801 (2004)): F(z) = 2k ∫<sub>z</sub><sup>∞</sup>
[(1 + √a/(8√(π(t − z))))·Ω(t) − a<sup>3/2</sup>/√(2(t − z))·dΩ/dt] dt, Ω = Δf/f₀.</td></tr>
<tr><td valign="top"><b>Matrix method</b></td><td>la relación directa discretizada e invertida (Giessibl 2001; exacta a primer orden;
amplifica el ruido: suavice Δf; como mucho 4000 puntos).</td></tr>
<tr><td valign="top"><b>Small amplitude</b></td><td>a ≪ la longitud de decaimiento: k<sub>ts</sub> = 2k·Ω, F = 2k ∫ Ω dt.</td></tr>
<tr><td valign="top"><b>Large amplitude</b></td><td>a ≫ la longitud de decaimiento: F(z) = −√2·k·a<sup>3/2</sup> ∫ (dΩ/dt)/√(t − z) dt.</td></tr>
</table>
<how>
<p>A primer orden (Giessibl 1997), la fuerza F desplaza la frecuencia en Δf(z)/f₀ = −(1/(π·a·k))·∫₋₁¹ F(z + a(1 + u))·u/√(1 −
u²) du — un promedio ponderado de la fuerza a lo largo de la oscilación.  La deconvolución invierte esta relación.  Algunas leyes de fuerza escapan
a la medida a ciertas amplitudes (Sader et al., Nat. Nanotechnol. 13, 1088 (2018)): compare dos amplitudes en caso de
duda.</p>
<p><b>Datos usados</b>: la curva Δf(<i>Z</i>) tal como se muestra, ordenada desde la superficie hacia fuera; <i>z</i> = <i>Z</i> (máximo
acercamiento) o <i>Z</i> − <i>a</i> (si se da el centro de la oscilación); <i>a</i> de cero a pico (la mitad del valor de pico a pico), <i>f</i><sub>0</sub>,
<i>k</i>.  <b>Preparación</b>: se resta la parte de largo alcance — el Δf del extremo lejano, un valor, una curva fuera del sitio interpolada
linealmente en la misma <i>Z</i>, o la ley de potencias <i>A</i>/(<i>z</i> − <i>z</i><sub>0</sub>)<sup>n</sup> ajustada a la parte lejana —;
opcionalmente un suavizado de Savitzky–Golay; más allá de la curva, 0 o una exponencial ajustada a su 20 % lejano.  Ω = Δf/<i>f</i><sub>0</sub>.</p>
<p><b>Sader–Jarvis</b>, sobre una rejilla equiespaciada de paso Δ<i>t</i> (con la curva interpolada sobre ella): las integrales son
sumas de trapecios, dΩ/d<i>t</i> diferencias centradas, y el primer intervalo singular [<i>z</i>, <i>z</i> + Δ<i>t</i>] se hace analíticamente con Ω y
dΩ/d<i>t</i> constantes, añadiendo</p>
<formula>2k [ Ω(z) Δt + (√a/4) Ω(z) √(Δt/π) − a<sup>3/2</sup> √(2Δt) · dΩ/dt ]</formula>
<p>La energía <i>U</i>(<i>z</i>) = 2<i>k</i> ∫<sub>z</sub><sup>∞</sup> Ω(<i>t</i>)[(<i>t</i> − <i>z</i>) + (√<i>a</i>/4)√((<i>t</i> − <i>z</i>)/π) +
<i>a</i><sup>3/2</sup>/√(2(<i>t</i> − <i>z</i>))] d<i>t</i>.  <b>Método matricial</b>: la relación directa discretizada — la fuerza lineal
entre los puntos, la integral sobre la oscilación hecha exactamente — da <i>W F</i> = π<i>a k</i> Ω con <i>W</i> triangular
superior (cada Δf depende de las fuerzas en su <i>z</i> y más allá), resuelta directamente por sustitución regresiva.  Otros
métodos: <i>U</i>(<i>z</i>) = ∫<sub>z</sub><sup>∞</sup> <i>F</i> d<i>t</i>; el gradiente de fuerza <i>k</i><sub>ts</sub> =
−d<i>F</i>/d<i>z</i>.</p>
<p><b>Comprobación</b>: Δf<sub>back</sub> = la relación directa aplicada a la fuerza hallada; desajuste = rms(Δf<sub>back</sub> − Δf) /
(max Δf − min Δf), sobre los puntos con <i>z</i> ≤ <i>z</i><sub>end</sub> − 2<i>a</i> (más lejos, la oscilación sale de la
curva).  <b>Prueba del punto de inflexión</b>: en cada punto de inflexión <i>z</i><sub>inf</sub> de <i>F</i>, el
ajuste local <i>F</i><sub>0</sub> + <i>F</i><sub>1</sub>(<i>z</i> − <i>z</i><sub>inf</sub>) + <i>F</i><sub>3</sub>(<i>z</i> − <i>z</i><sub>inf</sub>)³/6
da <i>S</i> = (<i>z</i><sub>inf</sub>²/4)·<i>F</i><sub>3</sub>/<i>F</i><sub>1</sub> y <i>L</i><sub>inf</sub> =
√(−<i>F</i><sub>1</sub>/<i>F</i><sub>3</sub>): superada si <i>S</i> ≳ −1 o si el salto <i>L</i><sub>inf</sub>|<i>F</i><sub>1</sub>| ≪ max|<i>F</i>|;
si no, las amplitudes <i>L</i><sub>inf</sub> ≲ <i>a</i> ≲ <i>z</i><sub>inf</sub>/2 están prohibidas.  <b>Leyes de fuerza</b> (ajustadas por
Levenberg–Marquardt): Morse <i>F</i> = −(2<i>E</i>/λ)(e<sup>−(z − ze)/λ</sup> − e<sup>−2(z − ze)/λ</sup>), Lennard-Jones <i>F</i> =
(12<i>E</i>/<i>d</i>)((<i>d</i><sub>e</sub>/<i>d</i>)<sup>12</sup> − (<i>d</i><sub>e</sub>/<i>d</i>)<sup>6</sup>), <i>d</i> = <i>z</i> − <i>z</i><sub>0</sub>.</p>
</how>
"""),
    'advanced.kpfm': (
        'c98ccd320f',
        'Análisis KPFM',
        'La diferencia de potencial de contacto a partir de parábolas Δf(V) — una curva, varias, una línea o un mapa de rejilla.',
        """
<p><m>Procesamiento avanzado ▸ Análisis KPFM</m> (ncAFM): cada curva Δf(V) de espectroscopía de fuerza con sonda Kelvin se ajusta con una
parábola, en un panel propio:</p>
<formula>Δf = c₀ + c₁·V + c₂·V² = −(f₀/(4k))·∂²C/∂z²·(V − V*)² + Δf*</formula>
<p>V<sub>CPD</sub> = V* (polarización en la muestra) o −V* (polarización en la punta), con su error estándar, Δf*, la curvatura, R² y — con f₀
y k — ∂²C/∂z².  Se señalan las curvas que se abren hacia arriba, que tienen muy pocos puntos o cuyo vértice está fuera del rango.  <i>Rango</i>: las
polarizaciones ajustadas.</p>
<ul>
<li><b>Una curva</b>: la curva, su parábola y V*.</li>
<li><b>Varias curvas</b> (una ventana de curvas, o los archivos seleccionados en el explorador de datos): una tabla de todos los V<sub>CPD</sub> y un
<b>mapa</b>, un píxel por curva en su orden (<i>Columnas</i>: un barrido plegado en filas).</li>
<li><b>Una espectroscopía en línea</b>: V<sub>CPD</sub> a lo largo de la línea.  <b>Una rejilla</b>: el <b>mapa de V<sub>CPD</sub></b> con un corte lineal y su
perfil, estadísticas.</li>
<li><b>Comparar ida y vuelta</b> (curvas medidas en ambos sentidos): ambos barridos ajustados, la <b>histéresis</b>
V<sub>CPD</sub>(ida) − V<sub>CPD</sub>(vuelta) en la tabla y en el resumen, ambas curvas y parábolas dibujadas.</li>
<li><b>Detectar escalones de carga</b>: los saltos de Δf(V) donde salta un electrón (mayores que un número de veces el ruido: menor,
más sensible) marcados con líneas discontinuas, cada rama — un estado de carga — ajustada con su propia parábola (su V<sub>CPD</sub> en el
título del gráfico); los escalones de cada curva en la tabla.</li>
<li><b>Perfil frente a</b> el número de curva o la <b>altura de la punta</b> (la primera altura y el paso escritos: curvas medidas
a un paso de distancia), con el perfil mostrando V<sub>CPD</sub>, Δf*, la curvatura o ∂²C/∂z² — p. ej. V<sub>CPD</sub>(z) y
∂²C/∂z²(z); las alturas en la tabla y en <i>Crear ventana</i>.</li>
</ul>
<p>Un clic en el mapa o en una fila muestra esa curva con su parábola.  <i>Crear ventana</i>: la curva con su parábola, el
mapa de V<sub>CPD</sub> como ventana de imagen (V<sub>CPD</sub>, σ, Δf*, curvatura, R², ∂²C/∂z² como canales), V<sub>CPD</sub> a lo largo de una
línea.</p>
<how>
<p>La fuerza electrostática entre la punta y la muestra es F = ½·∂C/∂z·(V − V<sub>CPD</sub>)², de modo que Δf depende de V como una parábola
cuyo vértice está en la diferencia de potencial de contacto.</p>
<p><b>Datos usados</b>: cada curva Δf(<i>V</i>) tal como se muestra, sus <i>n</i> puntos dentro del <i>Rango</i>.  <b>Ajuste</b>: Δf =
<i>c</i><sub>0</sub> + <i>c</i><sub>1</sub><i>V</i> + <i>c</i><sub>2</sub><i>V</i>² por mínimos cuadrados lineales (la polarización centrada y escalada
para mayor precisión), Cov(<b>c</b>) = <i>s</i>²(<i>A</i>ᵀ<i>A</i>)<sup>−1</sup>, <i>s</i>² = RSS/(<i>n</i> − 3); luego</p>
<formula>V* = −c<sub>1</sub> / (2c<sub>2</sub>), &nbsp;&nbsp; Δf* = c<sub>0</sub> − c<sub>1</sub>²/(4c<sub>2</sub>), &nbsp;&nbsp; ∂²C/∂z² =
−4k c<sub>2</sub> / f<sub>0</sub></formula>
<formula>σ<sub>V*</sub>² = (∂V*/∂c<sub>1</sub>)² Var c<sub>1</sub> + 2 (∂V*/∂c<sub>1</sub>)(∂V*/∂c<sub>2</sub>) Cov(c<sub>1</sub>, c<sub>2</sub>) +
(∂V*/∂c<sub>2</sub>)² Var c<sub>2</sub>, &nbsp; ∂V*/∂c<sub>1</sub> = −1/(2c<sub>2</sub>), &nbsp; ∂V*/∂c<sub>2</sub> = c<sub>1</sub>/(2c<sub>2</sub>²)</formula>
<p><i>V</i><sub>CPD</sub> = <i>V</i>* (polarización en la muestra) o −<i>V</i>* (polarización en la punta); R² como en [[advanced.fit-results]].
Se señalan: <i>c</i><sub>2</sub> &gt; 0 (abierta hacia arriba), muy pocos puntos, <i>V</i>* fuera del rango.  Histéresis:
<i>V</i><sub>CPD</sub>(ida) − <i>V</i><sub>CPD</sub>(vuelta).</p>
<p><b>Escalones de carga</b>: con <i>d</i><sub>k</sub> = Δf<sub>k+1</sub> − Δf<sub>k</sub> (polarización ascendente) menos su mediana móvil sobre
7 (la propia pendiente de la parábola), <i>r</i><sub>k</sub>, y el ruido σ̂ = 1.4826 · MAD(<i>r</i>), hay un escalón donde |<i>r</i><sub>k</sub>| &gt;
umbral × σ̂ (como mucho uno cada 3 puntos); cada rama entre escalones recibe su propia parábola.</p>
</how>
"""),
    'advanced.mfm': (
        'e73c1ca3c2',
        'Microscopía de fuerza magnética (MFM)',
        'Las herramientas para imágenes de MFM: gradiente de fuerza, desplazamiento y diferencia de altura de elevación, inclinación del cantiléver, simulación del campo disperso, función de transferencia de la punta, separación magnética / no magnética, análisis de dominios.',
        """
<p><m>Procesamiento avanzado ▸ Microscopía de fuerza magnética</m> reúne ocho herramientas para la ventana de imagen activa (una imagen de MFM del
pase elevado: fase, desplazamiento de frecuencia, amplitud, o un gradiente de campo o de fuerza calculado a partir de ella).  Cada ventana toma un
<i>Canal</i> de la imagen (tal como está procesada), lo muestra junto al resultado, y <i>Crear ventana</i> abre el
resultado en una ventana nueva; la <i>Ayuda</i> de cada ventana resume su uso.  Las herramientas que trabajan con longitudes necesitan una imagen
cuyo tamaño esté en metros.</p>
<ul>
<li><m>Gradiente de fuerza</m>: la señal — fase (grados o radianes), desplazamiento de frecuencia, amplitud; deducida de la unidad del
canal — como el gradiente de fuerza F′ = ∂F<sub>z</sub>/∂z, o F′/μ<sub>0</sub>, a partir del cantiléver (k, Q, f<sub>0</sub>,
A<sub>0</sub>), su <i>Referencia</i> (sin fuerza) y la convención de <i>Sign</i>.</li>
<li><m>Desplazamiento de altura de elevación</m>: la imagen a una altura de elevación <i>Δz</i> mayor (difuminada) o menor (más nítida, con su ganancia limitada por
el <i>Límite de ruido</i>).</li>
<li><m>Diferencia de altura de elevación</m>: cuánto más alta se midió una segunda imagen del área (su desajuste frente a Δz en un
gráfico; un factor de escala ajustado si se pide); <i>Crear ventana</i>: esta imagen desplazada en Δz y la diferencia.</li>
<li><m>Corrección de la inclinación del cantiléver</m>: se elimina la asimetría de una punta inclinada un <i>Ángulo</i> a lo largo de X o de Y (o se añade a una
imagen simulada), para una punta de carga puntual o de dipolo puntual.</li>
<li><m>Simulación del campo disperso</m>: H<sub>z</sub>, H<sub>x</sub>, ∂H<sub>z</sub>/∂z, ∂²H<sub>z</sub>/∂z², o la fuerza / el gradiente
de fuerza sobre una punta (carga puntual, dipolo puntual, barra imantada), a una <i>Altura</i> sobre medios perpendiculares (los dominios
leídos de la imagen: por encima de su mediana o de 0, dentro de su máscara, o sus valores), medios longitudinales (bits a lo largo de X) o una
banda de corriente — sobre el marco y los píxeles de la imagen.</li>
<li><m>Función de transferencia de la punta</m>: estimada a partir de esta imagen de una muestra de referencia y de su campo calculado (otra ventana
de imagen, p. ej. de la Simulación del campo disperso), o usada para recuperar el campo a partir de esta imagen.</li>
<li><m>Señales magnéticas y no magnéticas</m>: con una segunda imagen de imantación opuesta de la punta (o de la muestra), alineada sobre
esta (<i>Alinear con</i>: lo mejor, la topografía de los mismos barridos): la parte magnética y el resto (electrostática,
diafonía topográfica).</li>
<li><m>Análisis de dominios</m>: los dominios separados en un <i>Nivel</i> (mediana, Otsu, cero, media) tras un <i>Suavizado</i>; la fracción
arriba / abajo, la longitud y la densidad de paredes, la anchura de dominio, el periodo, los dominios y las burbujas (skyrmiones); <i>Copiar resultados</i>,
<i>Establecer como máscara</i>, <i>Crear ventana</i> (los dominios y el espectro de potencia).</li>
</ul>
<how>
<p><b>Datos usados</b>: el canal elegido, tal como está procesado, z(x, y) en unidades SI, píxeles p<sub>x</sub>, p<sub>y</sub>; números de onda
<b>k</b> = (k<sub>x</sub>, k<sub>y</sub>) de su transformada de Fourier discreta (rad/m), k = |<b>k</b>|.  Los filtros actúan sobre la imagen
extendida con sus imágenes especulares (sin rayas debidas a sus bordes), salvo que se diga otra cosa.</p>
<p><b>Gradiente de fuerza</b> (Δ: la señal menos su referencia; s = ±1 el signo):</p>
<formula>fase: F′ = s·(k<sub>c</sub>/Q)·Δφ (rad); &nbsp; frecuencia: F′ = s·2k<sub>c</sub>·Δf/f<sub>0</sub>; &nbsp; amplitud: F′ =
s·3√3·k<sub>c</sub>·ΔA/(2A<sub>0</sub>Q)</formula>
<p>(k<sub>c</sub>, la constante elástica; la fórmula de amplitud, para detección en el punto de máxima pendiente de la resonancia); luego
F′/μ<sub>0</sub> (A²/m) o F′/(μ<sub>0</sub>p<sub>x</sub>p<sub>y</sub>) si se elige.</p>
<p><b>Altura de elevación</b>: un campo por encima de sus fuentes es una suma de ondas que decaen como e<sup>−k z</sup>, de modo que</p>
<formula>Δz &gt; 0: Z′(<b>k</b>) = Z(<b>k</b>)·e<sup>−kΔz</sup>; &nbsp; Δz &lt; 0: Z′(<b>k</b>) = Z(<b>k</b>)·e<sup>−k|Δz|</sup> /
(e<sup>−2k|Δz|</sup> + α)</formula>
<p>(la inversa regularizada del alejamiento: e<sup>k|Δz|</sup> donde la señal es intensa, como mucho 1/(2√α)).  <b>Diferencia</b>:
con N, F las transformadas de esta imagen y de la segunda (sin sus medias, ventana de Hann), se minimiza sobre Δz</p>
<formula>R(Δz) = Σ<sub>k≠0</sub> |s·e<sup>−kΔz</sup>N − F|² / Σ|F|², &nbsp; s = 1, o s = Re Σ(e<sup>−kΔz</sup>N)*F / Σ|e<sup>−kΔz</sup>N|²</formula>
<p>sobre 241 valores de Δz, refinado con una parábola por los tres mejores.</p>
<p><b>Inclinación del cantiléver</b>: una punta cuyo eje <b>n</b> = (sin θ, cos θ) se inclina a lo largo del eje a percibe derivadas a lo largo de
<b>n</b>; para una onda que decae como e<sup>−kz</sup>, ∂/∂n = −k·(cos θ − i·sin θ·k<sub>a</sub>/k) en lugar de −k.  Con p
derivadas (carga puntual 2, dipolo puntual 3):</p>
<formula>T(<b>k</b>) = (cos θ − i·sin θ·k<sub>a</sub>/k)<sup>p</sup>; &nbsp; añadir: Z·T; &nbsp; eliminar: Z·T* / max(|T|², g²)</formula>
<p>(g = <i>Smallest gain</i>).</p>
<p><b>Campos dispersos</b>.  Medios perpendiculares de espesor d, m<sub>z</sub> = ±1 veces M<sub>s</sub> (paredes de dominio ensanchadas a
tanh(πx/δ) mediante una convolución con 1/cosh²(πr/δ) normalizada):</p>
<formula>H<sub>z</sub>(<b>k</b>) = (M<sub>s</sub>/2)·m(<b>k</b>)·e<sup>−kh</sup>·(1 − e<sup>−kd</sup>), &nbsp; ∂H<sub>z</sub>/∂z = −k H<sub>z</sub>,
&nbsp; ∂²H<sub>z</sub>/∂z² = k² H<sub>z</sub>, &nbsp; H<sub>x</sub> = −i (k<sub>x</sub>/k) H<sub>z</sub></formula>
<p>(las cargas superficiales ±M<sub>s</sub> de sus dos caras; periódico sobre la imagen).  Medios longitudinales: bits de longitudes a, b
imantados a lo largo de ±x (M<sub>r</sub>), transiciones M<sub>x</sub> ∝ arctan(x/a<sub>t</sub>); las cargas de volumen −∂M<sub>x</sub>/∂x
dan, para cada onda k del periodo (M(k), el coeficiente de la onda cuadrada × e<sup>−|k|a<sub>t</sub></sup>)</p>
<formula>H<sub>z</sub>(k) = −(i·sgn k/2)·M(k)·e<sup>−|k|h</sup>(1 − e<sup>−|k|d</sup>), &nbsp; H<sub>x</sub>(k) = −½·M(k)·e<sup>−|k|h</sup>(1 −
e<sup>−|k|d</sup>)</formula>
<p>Una banda de corriente de anchura w que lleva I a lo largo de +y (la suma de los campos de las corrientes lineales a lo ancho):</p>
<formula>H<sub>z</sub> = I/(4πw)·ln[((x − w/2)² + h²)/((x + w/2)² + h²)], &nbsp; H<sub>x</sub> = I/(2πw)·[atan((x + w/2)/h) − atan((x −
w/2)/h)]</formula>
<p>y las derivadas de H<sub>z</sub> respecto a h de forma exacta.  <b>Respuesta de la punta</b>: carga puntual q: F = μ<sub>0</sub>q H<sub>z</sub>, F′ =
μ<sub>0</sub>q ∂H<sub>z</sub>/∂z; dipolo puntual m: F = μ<sub>0</sub>m ∂H<sub>z</sub>/∂z, F′ = μ<sub>0</sub>m ∂²H<sub>z</sub>/∂z²; una barra de
sección b<sub>x</sub> × b<sub>y</sub> y longitud L imantada a lo largo de z (M) — cargas ±M en sus dos extremos —:</p>
<formula>F = μ<sub>0</sub>M b<sub>x</sub>b<sub>y</sub>·⟨H<sub>z</sub>(h) − H<sub>z</sub>(h + L)⟩, &nbsp; F′ igual con ∂H<sub>z</sub>/∂z</formula>
<p>⟨⟩, el promedio sobre la cara del extremo (una caja de b<sub>x</sub> × b<sub>y</sub>).</p>
<p><b>Función de transferencia de la punta</b>: M(<b>k</b>) = T(<b>k</b>)·H(<b>k</b>) para la imagen M de una referencia y su campo H (sin sus
medias, ventana de Hann), estimada por deconvolución de Wiener, y el campo recuperado a partir de una imagen con ella:</p>
<formula>T = M·H* / (|H|² + α·max|H|²), &nbsp; H = M·T* / (|T|² + α·max|T|²)</formula>
<p>T se muestra como imagen (su transformada inversa, centrada: la respuesta a un punto de campo) y como |T| promediado en anillos de
k; T(0), no medible (se quitaron las medias), es la media de sus cuatro valores más cercanos.</p>
<p><b>Separación</b>: B alineada sobre A — el pico de la correlación cruzada normalizada (sin las medias, ventanas de Hann,
subpíxel mediante una parábola) del canal elegido para alinear (p. ej. la topografía, que conserva su signo), o de A con B y
con −B, el pico más alto (decide la parte que domina las imágenes; si ninguna domina, alinee con la topografía)
—, luego magnética = (A − B)/2 y el resto = (A + B)/2.</p>
<p><b>Dominios</b>: la imagen suavizada (gaussiana), separada en el nivel en arriba / abajo, con las motas por debajo del tamaño mínimo unidas a
su entorno.  La longitud de paredes es la variación total de m = ±1 (suavizada 1 píxel):</p>
<formula>L = ½ Σ |∇m| p<sub>x</sub>p<sub>y</sub>, &nbsp; densidad de paredes L/A, &nbsp; anchura de dominio w = A/L (dominios en bandas: su anchura; el
periodo 2w)</formula>
<p>el periodo también como 2π/k<sub>pico</sub> a partir del espectro de potencia promediado radialmente (plano restado, ventana de Hann; el pico refinado
con una parábola); los dominios por componentes conexas; las burbujas: los dominios de la fase minoritaria que no tocan el borde, con sus
diámetros equivalentes 2√(A/π).</p>
</how>
<tip>Convierta primero la fase en un gradiente de fuerza y compárela luego con una simulación de la misma magnitud.  La altura de elevación
usada en una simulación es la elevación del barrido más la profundidad de la carga magnética efectiva de la punta — la Diferencia de altura de elevación
sobre dos imágenes tomadas a elevaciones conocidas la mide.  Elimine la inclinación del cantiléver antes de medir paredes de dominio.</tip>
"""),
    'advanced.nanomechanics': (
        'e2bf2f0823',
        'Análisis nanomecánico',
        'Curvas de fuerza y mapas de fuerza: conversión, calibración del cantiléver, módulo de Young (Hertz, cono, pirámide, punzón, películas delgadas, DMT, JKR), Oliver–Pharr, adhesión y ruptura, estiramiento de polímeros, espectroscopía de fuerza dinámica, disipación de energía, viscoelasticidad (Ting, relajación, fluencia, microrreología), mapas de volumen de fuerza.',
        """
<p><m>Procesamiento avanzado ▸ Análisis nanomecánico</m> reúne doce herramientas para curvas de fuerza de AFM — ventanas de curvas de la
deflexión del cantiléver (en N, m o V) frente a la altura Z de su base (m), aproximación (ida) y retracción (vuelta) —,
para curvas frente al tiempo, y para mapas de fuerza (rejillas de tales curvas).  Cada herramienta es una ventana propia junto a la ventana de
datos (que no cambia): su configuración a la izquierda, los resultados debajo (<i>Copiar resultados</i>), sus gráficos a la derecha
(cada uno con <i>Crear ventana</i> en su esquina mientras el ratón está encima), <i>Crear ventana</i> para el resultado principal,
<i>Ayuda</i>.  Las opciones de menú aparecen en gris para las ventanas con las que una herramienta no funciona.</p>
<h3>La configuración común de las curvas de fuerza</h3>
<p>Las herramientas de curvas de fuerza comparten — y conservan para la próxima vez — la <b>curva</b> (la deflexión o la fuerza, hallada por su nombre
y su unidad), la <b>constante elástica k</b> y la <b>sensibilidad de deflexión</b> S (InvOLS, para una deflexión en voltios) —
primero las escritas en el archivo —, la <b>línea base</b> (un desplazamiento, o un desplazamiento y una inclinación, ajustados a la parte lejana de cada
segmento), el método del <b>punto de contacto</b> y la <b>punta</b> (radio, semiángulo, radio del punzón, espesor de la película, coeficiente de
Poisson).  Con k desconocida, se usa una fuerza en N sin la corrección de flexión.</p>
<ul>
<li><m>… ▸ Conversión de curvas de fuerza</m>: la fuerza frente a la separación punta–muestra, la indentación o la posición de la
punta (aproximación y retracción).</li>
<li><m>… ▸ Calibración del cantiléver</m>: la sensibilidad de deflexión a partir de una curva sobre una muestra dura; la constante elástica a partir del
espectro de ruido térmico (una ventana frente a la frecuencia: PSD en m²/Hz o ASD en m/√Hz) o por el método de Sader (anchura,
longitud, f₀, Q, el fluido).  <i>Usar para las herramientas</i> hace que el valor sea el de las herramientas.</li>
<li><m>… ▸ Módulo elástico</m>: el módulo de Young de un modelo de contacto ajustado a la aproximación (o DMT / JKR a la retracción),
el espectro de elasticidad E(δ), la rigidez de contacto y de la muestra, el radio de la punta a partir de un módulo conocido, el parámetro de Tabor;
<i>Todas las ventanas de curvas</i>: los módulos de todas las ventanas con la misma curva, en una ventana (luego Estadísticas para su
distribución).</li>
<li><m>… ▸ Análisis de descarga (Oliver–Pharr)</m>: rigidez de contacto, profundidad y área de contacto, módulos reducido y de Young,
dureza, para puntas Berkovich, Vickers, de esquina de cubo, cónicas, esféricas y planas.</li>
<li><m>… ▸ Adhesión y eventos de ruptura</m>: fuerza y distancia de despegue, trabajo de adhesión, distancia de separación, los
eventos de ruptura (fuerza de ruptura, distancia, pendiente, tasa de carga), el trabajo de adhesión w de JKR y DMT; <i>Eventos de todas las
ventanas de curvas</i> abre las fuerzas de ruptura de todas las ventanas frente a sus tasas de carga.</li>
<li><m>… ▸ Estiramiento de polímeros (WLC / FJC)</m>: cadena tipo gusano (Marko–Siggia, Bouchiat), WLC extensible, cadena libremente
articulada (y extensible) ajustadas al estiramiento previo a un evento, y la transformada de longitud de contorno (histograma).</li>
<li><m>… ▸ Espectroscopía de fuerza dinámica</m>: ajustes de Bell–Evans y de Dudko–Hummer–Szabo de las fuerzas de ruptura frente a las tasas
de carga (una ventana de curvas: N frente a N/s).</li>
<li><m>… ▸ Disipación de energía</m>: energía disipada, trabajo de indentación, trabajo elástico, trabajo de adhesión, índice de
plasticidad (también de todas las ventanas a la vez).</li>
<li><m>… ▸ Ajuste viscoelástico (Ting)</m>: un módulo de relajación ajustado a la aproximación y la retracción (<i>Ajuste</i>).</li>
<li><m>… ▸ Relajación de tensiones y fluencia</m>: el segmento de mantenimiento frente al tiempo (una fuerza: relajación; una indentación:
fluencia), sus módulos y tiempos.</li>
<li><m>… ▸ Microrreología (oscilaciones)</m>: módulos de almacenamiento y de pérdida y tangente de pérdidas a partir de oscilaciones a varias
frecuencias (una ventana cada una), el modelo de amortiguamiento estructural.</li>
<li><m>… ▸ Mapas de volumen de fuerza</m>: mapas de todas las curvas de un mapa de fuerza (<i>Compute</i>); <i>Crear ventana</i> los abre
como los canales de una imagen.</li>
</ul>
<how>
<p><b>Preparación.</b>  La fuerza F = k·d a partir de la deflexión d (d = S·U a partir de voltios).  El extremo de la aproximación donde la
fuerza es mayor es el de la muestra; la coordenada de empuje p = ±(Z − Z₀) crece hacia él.  Se resta la línea base (polinomio de orden
0 o 1 en p sobre la fracción lejana del recorrido); la desviación típica de su residuo es el ruido σ.  La posición de la punta
es x = p − d, la indentación δ = x − x<sub>c</sub>, la separación s = x<sub>c</sub> − x.</p>
<p><b>Punto de contacto x<sub>c</sub>.</b>  <i>Threshold</i>: el primer punto (desde el lado lejano) por encima de n·σ de forma definitiva, desplazado hacia atrás
hasta donde F cruza el cero.  <i>Ratio of variances</i>: el mayor var(F después)/var(F antes) sobre ventanas de N puntos, buscado
antes de la mitad de la fuerza máxima.  <i>Fit</i>: el x<sub>c</sub> de los mínimos cuadrados de 0 antes del contacto y
a(x − x<sub>c</sub>)<sup>n</sup> después, sobre los puntos y refinado entre ellos.</p>
<p><b>Modelos de contacto</b> (E* = E/(1 − ν²), punta rígida; R radio, α semiángulo, a radio del punzón, h espesor de la película):</p>
<formula>F = 4/3·E*·√R·δ<sup>3/2</sup> &nbsp; F = 2/π·E*·tan α·δ² &nbsp; F = 0.7453·E*·tan α·δ² &nbsp; F = 2a·E*·δ</formula>
<p>La esfera a cualquier profundidad: δ = (a/2)·ln((R + a)/(R − a)), F = E*·[(a² + R²)/2·ln((R + a)/(R − a)) − aR] en función del radio
de contacto a.  Películas delgadas: Hertz × (1 + c₁χ + c₂χ² + c₃χ³ + c₄χ⁴), χ = √(Rδ)/h (Dimitriadis, adherida o libre); el cono
× (1 + ζ·2tanα/π²·δ/h + 16ζ²tan²α·δ²/h²), ζ = 1.7795 adherida, 0.388 libre.  Para cada punto de contacto, E resuelve unos mínimos cuadrados
lineales; x<sub>c</sub> se busca alrededor del detectado.  DMT: F = 4/3·E*·√R·δ<sup>3/2</sup> − F<sub>ad</sub> sobre la
retracción.  JKR (K = 4E*/3, w el trabajo de adhesión, a lo largo de su rama estable):</p>
<formula>F = K·a³/R − √(6πwK·a³), &nbsp; δ = a²/R − (2/3)·√(6πw·a/K), &nbsp; F<sub>pull-off</sub> = (3/2)·πwR</formula>
<p>Espectro de elasticidad E(δ) = (1 − ν²)·F/g(δ) punto a punto; μ de Tabor = (R·w²/(E*²·z₀³))<sup>1/3</sup>, z₀ = 0.3 nm.
Rigidez de la muestra k<sub>s</sub> = k<sub>eff</sub>·k/(k − k<sub>eff</sub>), con k<sub>eff</sub> la pendiente dF/dp.</p>
<p><b>Oliver–Pharr.</b>  F = α(h − h<sub>f</sub>)<sup>m</sup> ajustada a la descarga entre dos fracciones de
F<sub>max</sub>:</p>
<formula>S = αm(h<sub>max</sub> − h<sub>f</sub>)<sup>m−1</sup>, &nbsp; h<sub>c</sub> = h<sub>max</sub> − ε·F<sub>max</sub>/S, &nbsp;
E<sub>r</sub> = √π·S/(2β√A(h<sub>c</sub>)), &nbsp; 1/E<sub>r</sub> = (1 − ν²)/E + (1 − ν<sub>i</sub>²)/E<sub>i</sub>, &nbsp;
H = F<sub>max</sub>/A</formula>
<p>A = 24.5h² (Berkovich, β = 1.034), 24.504h² (Vickers, 1.012), 2.598h² (esquina de cubo), π(h·tan α)² (cono), π(2Rh − h²)
(esfera), πa² (punzón); ε = 0.72, 0.75 (esfera), 1 (punzón).</p>
<p><b>Adhesión.</b>  Despegue = −min F; trabajo ∫(−F)ds sobre la parte atractiva; los eventos son saltos de la fuerza (suavizada)
hacia cero por encima de max(n·σ, F<sub>min</sub>); pendiente = −dF/ds sobre los puntos anteriores, tasa de carga = pendiente × v.</p>
<p><b>Polímeros.</b>  WLC: F·P/k<sub>B</sub>T = 1/(4(1 − x/L)²) − 1/4 + x/L + Σ<sub>i=2…7</sub> α<sub>i</sub>(x/L)<sup>i</sup> (la suma:
la corrección de Bouchiat); extensible: x = L[1 − ½√(k<sub>B</sub>T/(FP)) + F/K₀]; FJC: x = L[coth(Fb/k<sub>B</sub>T) −
k<sub>B</sub>T/(Fb)](1 + F/S).  La transformada de longitud de contorno resuelve la WLC para L en cada (x, F) por bisección.</p>
<p><b>Espectroscopía de fuerza dinámica.</b></p>
<formula>F* = (k<sub>B</sub>T/x<sub>β</sub>)·ln(r·x<sub>β</sub>/(k<sub>off</sub>k<sub>B</sub>T)), &nbsp;
⟨F⟩ = ΔG/(νx)·{1 − [k<sub>B</sub>T/ΔG·ln(k<sub>B</sub>T·k<sub>off</sub>·exp(ΔG/k<sub>B</sub>T + γ)/(x·r))]<sup>ν</sup>}</formula>
<p><b>Energías.</b>  Disipada = ∫(F<sub>approach</sub> − F<sub>retract</sub>)dp sobre el rango común; trabajo de indentación
∫F dx (aproximación, F &gt; 0); trabajo elástico ∫F dx (retracción, F &gt; 0); índice de plasticidad = (indentación − elástico)/indentación.</p>
<p><b>Ting.</b>  Con C·δⁿ la ley elástica de la punta (4√R/(3(1 − ν²)) y 3/2 para un paraboloide…):</p>
<formula>F(t) = C·∫₀<sup>t₁(t)</sup> E(t − τ)·d(δⁿ)/dτ dτ, &nbsp; t₁ = t mientras el contacto crece, si no ∫<sub>t₁</sub><sup>t</sup> E(t − τ)·dδ/dτ dτ = 0</formula>
<p>calculada sobre tiempos uniformes con E promediado exactamente sobre cada paso; E(t) = E₀(t/1 s)<sup>−α</sup>, E∞ + (E₀ − E∞)e<sup>−t/τ</sup>
o E∞ + E₁e<sup>−t/τ₁</sup> + E₂e<sup>−t/τ₂</sup>, ajustada por mínimos cuadrados.  Relajación: E(t) = F(t)/(C·δ₀ⁿ); fluencia:
J(t) = C·δ(t)ⁿ/F₀ (ley de potencias, SLS, Burgers).</p>
<p><b>Microrreología.</b>  Las amplitudes complejas a la frecuencia de excitación (proyectadas sobre e<sup>−iωt</sup> en periodos enteros,
sin la deriva):</p>
<formula>E*(ω) = (1 − ν²)·(F̃/δ̃ − iω·b(0))/g′(δ₀), &nbsp; E*(f) = E₀·(f/1 Hz)<sup>α</sup>(1 + i·tan(πα/2))·Γ(1 − α)cos(πα/2) + i·2πf·μ</formula>
<p><b>Calibración.</b>  Sensibilidad S = 1/pendiente de la señal frente a p en contacto.  Térmica: la PSD ajustada (en logaritmos) por
A·f₀⁴/((f₀² − f²)² + (f·f₀/Q)²) + ruido blanco; ⟨z²⟩ = (π/2)·A·f₀·Q, k = χ·k<sub>B</sub>T/⟨z²⟩.  Sader:</p>
<formula>k = 0.1906·ρb²L·Q·Γ<sub>i</sub>(Re)·ω₀², &nbsp; Re = ρω₀b²/(4η), &nbsp; Γ = Ω(Re)·[1 + 4iK₁(−i√(iRe))/(√(iRe)·K₀(−i√(iRe)))]</formula>
<p><b>Mapas de fuerza.</b>  Cada curva: línea base, contacto por umbral, luego F<sup>1/n</sup> frente a x ajustada por una recta entre dos
fracciones de la fuerza máxima — su pendiente da E (pendienteⁿ = E*·C), su cero el contacto (la altura de contacto); la
deformación es el mayor x menos el contacto, la rigidez la pendiente de F frente a p entre el 30 y el 90 % de la fuerza
máxima, la adhesión −min F de la retracción, la disipación como arriba.</p>
</how>
<tip>Calibre primero (la sensibilidad sobre una muestra dura, luego la constante elástica), mantenga la indentación pequeña frente al
espesor de la muestra (o use un modelo de película delgada), y compare puntas mediante E·√R sobre una referencia.  Para células, el ajuste de Ting con una
ley de potencias da a la vez el módulo y la fluidez.</tip>
"""),
    'advanced.palette-gen': (
        '354adf3837',
        'Generador de paletas de colores',
        'Crear paletas de colores a partir de una imagen de una barra de colores o de los mapas de colores de Matplotlib, y guardarlas en el formato del programa o en los de otros programas.',
        """
<p><m>Procesamiento avanzado ▸ Varios ▸ Generador de paletas de colores</m> (no hace falta ninguna ventana de datos; una ventana cada uno):</p>
<ul>
<li><m>… ▸ Paleta a partir de imagen</m>: una imagen de una barra de colores (PNG, TIFF, JPEG — p. ej. recortada de una figura); sus colores se leen
a lo largo de una línea roja sobre la imagen — al principio a lo largo de su lado mayor (u horizontal / vertical), en un lugar elegido, promediados
sobre unos pocos píxeles a lo ancho, desde … hasta … a lo largo de ella (dejando fuera un marco o las etiquetas de los extremos).</li>
<li><m>… ▸ Paleta de Matplotlib</m>: todos los mapas de colores de Matplotlib, por grupo (secuenciales perceptualmente uniformes, secuenciales,
divergentes, cíclicos, cualitativos…) o por nombre; <code>…_r</code>: invertido.</li>
</ul>
<p>Ambos: el <b>número de puntos de control</b> (2–256, 16 al principio) — <b>equiespaciados</b>, o <b>donde más se curvan los colores</b>;
<i>Inverso</i>; el nombre.  La vista previa muestra los colores de la fuente sobre los de la paleta, y la mayor diferencia (en niveles
de 255).</p>
<p><b>Formato</b>: el <code>.lut</code> propio del programa (con <i>Save in the palettes folder</i>: ofrecido de inmediato en la Configuración
de paletas), o los formatos de paleta de otros tres programas de SPM (un <code>.lut</code>, una tabla de colores <code>.pal</code>, una
rampa de colores <code>.cpal</code> — los botones indican el programa al que se destina cada uno; un <code>.cpal</code> puede guardarse directamente en
la carpeta de paletas de colores de ese programa cuando está instalado).  La configuración se conserva.</p>
<how>
<p><b>Datos usados</b>: los colores (<i>R</i>, <i>G</i>, <i>B</i>) a lo largo de la línea roja (cada uno, la media de los píxeles a lo ancho),
o los colores del mapa de colores, en posiciones <i>s</i> de 0 a 1.  <b>Equiespaciados</b>: <i>m</i> puntos de control en <i>s</i> =
<i>k</i>/(<i>m</i> − 1).  <b>Donde más se curvan los colores</b>: empezando por los dos extremos, se añaden puntos de control de uno en
uno, cada uno en la <i>s</i> donde la paleta trazada por los puntos hasta ese momento (interpolación lineal de <i>R</i>, <i>G</i>,
<i>B</i> entre ellos) más difiere de la fuente, max(|Δ<i>R</i>|, |Δ<i>G</i>|, |Δ<i>B</i>|) — así, pocos puntos siguen a la fuente
de cerca (p. ej. jet con menos de 1.5 niveles de diferencia con 12 puntos).  La diferencia de la vista previa es ese máximo, en niveles de 255.</p>
</how>
"""),
    'advanced.synthetic': (
        'c142a21762',
        'Imagen sintética',
        'Cree una imagen a partir de un modelo — una red atómica (con una pared de dominio, una modulación periódica, vacantes), ondas planas, escalones, islas o protuberancias — con una inclinación y ruido: una imagen cuya respuesta se conoce, para probar las herramientas.',
        r"""
<p><m>Procesamiento avanzado ▸ Varios ▸ Imagen sintética</m> (no se necesita ninguna ventana de datos; una sola ventana, que
permanece abierta) crea una imagen a partir de un modelo.  La imagen y el módulo de su transformada de Fourier (escala
logarítmica, q = 0 en el centro) siguen cada cambio; <i>Crear ventana</i> abre la imagen como ventana de imagen, con los
ajustes que la crearon en su cabecera de archivo, y la ventana sigue abierta para la imagen siguiente.</p>
<h3>El área de barrido</h3>
<ul>
<li><b>Tamaño</b> (X × Y, nm) y <b>Píxeles</b> (X × Y, hasta 4096 × 4096).</li>
<li><b>Z</b>: una altura (las amplitudes en pm; la imagen en metros, como una topografía) o una señal sin unidad (u.a.,
p. ej. un mapa de dI/dV).</li>
</ul>
<h3>Los modelos</h3>
<ul>
<li><b>Red atómica</b>: una protuberancia gaussiana (<i>Ancho de los átomos</i>: su FWHM; <i>Altura de los átomos</i>) en
cada sitio de una red — un tipo de [[analysis.lattice]] (hexagonal, cuadrada, rectangular, rectangular centrada,
oblicua, panal de abeja, kagome) o un <i>Material</i> (Au(111), grafeno, MoS₂…), con sus constantes <i>a</i>, <i>b</i>,
el ángulo <i>γ</i> y su <i>Orientación</i>; <i>Vacantes</i>: una fracción de los átomos que falta al azar.  <b>Pared de
dominio</b>: los átomos a la izquierda de una recta (su <i>Ángulo</i>, su <i>Desplazamiento</i> desde el centro)
corridos por fracciones de a₁ y a₂ (½, 0: una frontera de antifase).  <b>Modulación periódica</b>: una onda de
<i>Período</i> 1/|q| a lo largo de una <i>Dirección</i> que mueve los átomos (<i>Desplazamiento atómico</i>, a lo largo
de q o a través de q: una distorsión periódica de la red) y cambia sus alturas (<i>Cambio de altura</i>: el contraste de
una onda de densidad de carga), con su <i>Fase</i>.  La nota bajo las imágenes da el número de átomos y dónde están los
primeros picos de Bragg.</li>
<li><b>Ondas planas</b>: una tabla, una fila por onda — amplitud, período, dirección del vector de onda, fase —, cada
valor cambiado con la imagen siguiéndolo al instante; <i>Añadir onda</i> (la última girada 60°), <i>Eliminar onda</i>,
<i>Preajuste</i> (franjas, una red cuadrada, una red hexagonal, un moiré de dos redes hexagonales).  <i>Períodos enteros
en la imagen</i>: cada vector de onda movido al más cercano con números enteros de períodos a lo ancho y a lo alto — la
imagen periódica, cada onda un punto nítido de la transformada de Fourier (los períodos y las direcciones usados: en la
nota).</li>
<li><b>Escalones (terrazas)</b>: un <i>Número de escalones</i> de una <i>Altura de escalón</i>, separados por un
<i>Ancho de terraza</i>, que suben a lo largo de una <i>Dirección</i>, con bordes suaves (<i>Ancho del borde</i>, del
10 % al 90 % del escalón) o abruptos; <i>Desplazamiento</i>: los escalones movidos desde el centro.</li>
<li><b>Islas y protuberancias</b>: discos de cima plana (los que se solapan se funden) o protuberancias gaussianas (las
que se solapan se suman) — <i>Número de islas</i> (una: en el centro; más: en lugares al azar), <i>Tamaño</i> (el
diámetro de un disco, la FWHM de una protuberancia), <i>Dispersión de tamaños</i>, <i>Altura</i> (negativa: hoyos),
<i>Ancho del borde</i> de los discos.  La nota da la fracción de la imagen que cubren.</li>
<li><b>Red de moiré (capas giradas)</b>: capas de cristales 2D apiladas, giradas y deformadas — dos materiales o n capas,
del programa o suyos —, su moiré tal como lo mostraría un STM, los giros conmensurados y las series de giros:
[[advanced.moire]].</li>
</ul>
<h3>Imperfecciones</h3>
<p><b>Inclinación</b> (un plano: sus pendientes en X y en Y), <b>Ruido</b> (ruido blanco: su desviación estándar),
<b>Ruido de línea</b> (un desplazamiento de cada línea de barrido); <b>Semilla</b>: las partes aleatorias — el ruido,
las vacantes, los lugares y tamaños de las islas — son las mismas para la misma semilla.  Los ajustes se conservan para
la próxima vez.</p>
<how>
<p><b>Coordenadas</b>: x, y desde el centro del área (y hacia arriba), cada píxel en su centro.</p>
<p><b>Ondas planas</b>: z = Σ A<sub>j</sub> cos(2π <b>k</b><sub>j</sub>·<b>r</b> − φ<sub>j</sub>), |<b>k</b><sub>j</sub>| =
1/λ<sub>j</sub> a lo largo de la dirección θ<sub>j</sub>.  Períodos enteros en el área (W × H): k<sub>x</sub> →
round(k<sub>x</sub>W)/W, k<sub>y</sub> → round(k<sub>y</sub>H)/H.</p>
<p><b>Red</b>: los sitios <b>R</b> = i<b>a</b><sub>1</sub> + j<b>a</b><sub>2</sub> + <b>c</b><sub>s</sub>
(<b>c</b><sub>s</sub>: los sitios de una celda del tipo); más allá de la pared <b>R</b> + s<sub>1</sub><b>a</b><sub>1</sub>
+ s<sub>2</sub><b>a</b><sub>2</sub>; con la modulación, el átomo en <b>R</b> se mueve <b>u</b> = A <b>ê</b> cos(2π
<b>q</b>·<b>R</b> − φ) (<b>ê</b> a lo largo de <b>q</b> o a través) y su altura pasa a ser h·(1 + m cos(2π
<b>q</b>·<b>R</b> − φ)).  Cada átomo añade h·exp(−|<b>r</b> − <b>R</b>|²/2σ²), σ = FWHM/(2√(2 ln 2)), hasta 4σ.  Los
primeros picos de Bragg son los vectores recíprocos <b>b</b><sub>i</sub>, con <b>a</b><sub>i</sub>·<b>b</b><sub>j</sub> =
δ<sub>ij</sub> (× 2π en la convención q = 2π/λ).</p>
<p><b>Escalones y discos</b>: un borde es ½(1 + tanh(2.197·d/w)), que sube del 10 % al 90 % a lo largo del ancho del
borde w (d: la distancia a través del borde); una protuberancia gaussiana es h·exp(−ρ²/2σ²).</p>
<p><b>Imperfecciones</b>: z + s<sub>x</sub>x + s<sub>y</sub>y, más desviaciones normales de desviación estándar σ (cada
píxel) y σ<sub>line</sub> (cada fila).</p>
</how>
<tip>Pruebe una herramienta en una imagen sintética antes de confiar en ella con una medida: una red con una modulación
periódica para el [[process.fft]] y el [[advanced.gpa]]; lo mismo con una distorsión añadida ([[process.distortion]])
para la [[advanced.lawler-fujita]]; escalones para [[analysis.terraces]]; islas para [[analysis.grains]]; ruido de línea
para [[process.remove-lines]].</tip>
"""),
    'advanced.moire': (
        '555a263674',
        'Redes de moiré',
        'Apile capas de cristales 2D, gírelas y defórmelas, y vea su moiré tal como lo mostraría un STM: el período del moiré frente al giro, los giros conmensurados y sus superceldas, sus propios materiales, series de giros como películas.',
        r"""
<p>En <m>Procesamiento avanzado ▸ Varios ▸ Imagen sintética</m>, el modelo <b>Red de moiré (capas giradas)</b> apila capas de cristales
2D — dos materiales, o hasta ocho capas — y dibuja el moiré que forman: el período largo a lo largo del cual sus redes entran
y salen de fase.</p>
<h3>Capas</h3>
<ul>
<li>La tabla lista las capas, <b>la superior primero</b> (la que ve la punta); elija una fila para cambiar esa capa debajo:
su <i>Material</i>, su <i>Giro</i> (antihorario; a₁ del material a lo largo de X a 0°), su <i>Altura</i> (cuán altos se ven
sus átomos, y su peso en el apilamiento), su <i>Deformación</i> biaxial, una <i>Deformación uniaxial</i> a lo largo de una
<i>Dirección de la deformación</i> con el <i>Coeficiente de Poisson</i> a través de ella (heterodeformación), y su
<i>Desplazamiento</i> (dónde quedan las regiones AA).  <i>Añadir capa</i>, <i>Eliminar capa</i>.</li>
<li><i>Contraste</i>: <b>Capa superior sobre el moiré (como STM)</b> — los átomos de la capa superior más el moiré
(<i>Corrugación del moiré</i>: cuánto se elevan las regiones AA), como una imagen STM de una bicapa girada; <b>Átomos de
todas las capas (transparentes)</b> — los átomos de cada capa con su altura; <b>Solo el moiré (el apilamiento)</b> — el
registro suave de las capas sin átomos, libre de aliasing en marcos grandes.  <i>Ancho de los átomos</i>: la FWHM de los
átomos.</li>
<li><i>Mostrar</i> sobre las imágenes: <b>Capas en color</b> dibuja cada capa en su color (el de su número en la tabla), la
superior sobre las demás.  La nota da el período del moiré de la capa superior con cada una de las otras y su dirección, y
el número de átomos dibujados; avisa cuando los átomos son demasiado estrechos para los píxeles.</li>
<li><i>Crear ventana</i> abre una ventana de imagen con la imagen, cada capa por separado y el apilamiento (sus canales); su
cabecera guarda las capas y el moiré.</li>
</ul>
<h3>Materiales</h3>
<p><i>Materiales...</i> lista los materiales del programa — grafeno, h-BN (B y N de pesos distintos), grafito,
dicalcogenuros de metales de transición (su capa superior de calcógeno, o calcógeno y metal), CrI₃, Bi₂Se₃, Bi₂Te₃, las
superficies (111) de Au, Ag, Cu, Pt, Ir, Ni y Rh, Ru(0001), Cu(100), FeSe, NaCl(100), Si(111) — y los suyos.  <i>Nuevo</i> o
<i>Copiar</i> (los materiales del programa se copian para cambiarlos) crea uno suyo: su <i>Nombre</i>, el tipo de
<i>Red</i> (oblicua: dos vectores suyos, <i>a</i>, <i>b</i> y <i>γ</i>), una <i>Nota</i>, y los sitios de su celda —
fracciones <i>u</i> de a₁ y <i>v</i> de a₂ y un <i>Peso</i> cada uno (<i>Añadir átomo</i>, <i>Eliminar átomo</i>,
<i>Sitios del tipo</i>); la imagen muestra unas cuatro celdas.  <i>Guardar</i> conserva los cambios, <i>Borrar</i> elimina
el material; <i>Exportar</i> e <i>Importar</i> comparten sus materiales como archivo (<code>*.json</code>).</p>
<h3>Ángulos conmensurados</h3>
<p>Para dos capas (<i>Capa A</i>, <i>Capa B</i>): la gráfica del período del moiré frente al giro de B sobre A (escala
logarítmica; arrastre su línea para girar la capa B), y <i>Buscar</i>: los giros en los que sus redes comparten una
supercelda no más larga que la <i>Supercelda máxima</i>, dentro de una <i>Tolerancia</i> de deformación (0 para redes
idénticas; dos materiales distintos necesitan algo).  La tabla da cada giro, su supercelda (nm), los átomos de cada capa en
ella, el período del moiré y la deformación necesaria — las superceldas más pequeñas primero (un clic en una columna ordena
por ella).  Un doble clic aplica un giro (con <i>Área de 3 superceldas</i>, el marco pasa a ser tres veces la supercelda);
<b>Capas en color</b> resalta entonces la supercelda.  <i>Ajustar el giro a ellos</i>: un giro escrito o arrastrado para la
capa B va al conmensurado más cercano.</p>
<h3>Serie de giros</h3>
<p><i>Crear película</i>: una ventana de película de la imagen a cada giro de la <i>Capa girada</i>, <i>Desde</i> …
<i>Hasta</i>, con el número de <i>Fotogramas</i> y el <i>Intervalo entre fotogramas</i> elegidos (las demás capas, el
contraste y las imperfecciones como están).</p>
<example title="Grafeno bicapa girado">Dos capas de grafeno, la segunda girada 1.1°, el contraste como STM, un marco de
40 nm: regiones AA a 12.8 nm unas de otras, como en las imágenes STM del grafeno de ángulo mágico.  <i>Buscar</i> con una
supercelda máxima de 3 nm y una tolerancia de 0.0001 %: 21.79° (una supercelda √7, 14 + 14 átomos), 13.17° (√19), 9.43°
(√37)…</example>
<how>
<p><b>Capas</b>: los vectores de una capa son A = (1 + ε)·R(θ)·A₀ — A₀ los de su material, R(θ) su giro y ε =
ε<sub>b</sub>·1 + ε<sub>u</sub>·R(φ) diag(1, −ν) R(−φ) su deformación.  Sus átomos: gaussianas del ancho de los átomos en
los sitios de sus celdas (sus pesos por su altura), movidas por su desplazamiento.</p>
<p><b>El moiré</b>: los vectores de Bragg de cada capa, B = (A⁻¹)ᵀ — los más cortos en dos direcciones, cada uno con el factor
de estructura de la celda F(G) = Σ w e<sup>−2πi G·c</sup>/Σ w —; los vectores de onda del moiré son las diferencias
q = G − G′ de los vectores de Bragg de dos capas más cortas que la mitad del más corto de ellos; los dos más cortos no
alineados generan la red recíproca del moiré, sus vectores de red son L = (Q⁻¹)ᵀ y su período |L₁|.  Para redes
hexagonales de constantes a y a(1 + δ) giradas θ:</p>
<formula>L = (1 + δ)·a / √(2(1 + δ)(1 − cos θ) + δ²) &nbsp; (a/(2 sin(θ/2)) para δ = 0)</formula>
<p><b>El apilamiento</b> de dos capas i y j (cada par de capas, cada uno ponderado por |h<sub>i</sub>h<sub>j</sub>|):</p>
<formula>s(r) = Σ Re[F<sub>i</sub>(G) F<sub>j</sub>(G′)* e<sup>2πi((G − G′)·r − G·s<sub>i</sub> + G′·s<sub>j</sub>)</sup>] / Σ |F<sub>i</sub>
F<sub>j</sub>|</formula>
<p>sobre los pares (G, G′) anteriores (s<sub>i</sub>, s<sub>j</sub>: los desplazamientos) — 1 donde los átomos de las capas
están unos sobre otros (AA), hasta −½ para dos redes hexagonales.  Como STM: los átomos de la capa superior + corrugación ×
s.</p>
<p><b>Giros conmensurados</b>: los vectores de red m de A y n de B no más largos que la supercelda máxima; los pares de igual
longitud dentro de la tolerancia y el giro de cada uno (reducido por los giros que llevan ambas redes sobre sí mismas: 60°
para dos hexagonales); a cada giro, los vectores de A que caen sobre B dentro de la tolerancia — el más corto y el más corto
a al menos 53° de él generan la supercelda (reducida a sus vectores más cortos); la deformación necesaria es el mayor
desajuste relativo |L − R(θ)·B·n|/|L| de sus dos vectores.  Grafeno bicapa girado: cos θ = (3m² + 3m + ½)/(3m² + 3m + 1),
la supercelda √(3m² + 3m + 1)·a.</p>
</how>
<tip>Para giros pequeños, use un marco de varios períodos del moiré y el contraste Solo el moiré (o suficientes píxeles para
los átomos).  Para comparar con una medida, [[analysis.lattice]] dibuja la red de un material sobre una imagen, y el
[[process.fft]] muestra los satélites del moiré alrededor de cada pico de Bragg, como lo hace la transformada de Fourier de
la imagen sintética.</tip>
"""),
    'advanced.heterostructure': (
        '6b19b72790',
        'Bordes de heteroestructuras vdW',
        'Dibujar los bordes de los materiales 2D de un apilamiento de van der Waals sobre su imagen óptica, a partir de imágenes AFM del apilamiento (que muestran el apilamiento) y de la imagen (que muestra todo el dispositivo).',
        """
<p><m>Procesamiento avanzado ▸ Varios ▸ Bordes de heteroestructuras vdW (Beta)</m> (una ventana, que queda abierta) contornea los
materiales de un apilamiento — grafeno, hBN, grafito o cualquier otro — sobre su imagen óptica.  En la imagen óptica apenas
se ve el apilamiento; en las imágenes AFM (topografía, fase, amplitud…) sí, pero en un campo más pequeño.  La herramienta
coloca las imágenes AFM sobre la imagen a su tamaño real y encuentra cada material en ambas.</p>
<note><b>Beta</b>: la herramienta es nueva y aún no está terminada ni probada en muchos dispositivos — compruebe los
contornos que dibuja antes de usarlos.</note>
<h3>1. Imágenes AFM</h3>
<p>Se listan los canales de las ventanas de imagen calibradas del espacio de trabajo: marque los que desea usar — varios
canales de un barrido, varios barridos.  Se toman tal como están procesados en sus ventanas (nivélelos allí primero:
[[process.plane]]), o tal como se registraron.  El elegido en la lista se muestra debajo de ella.</p>
<h3>2. Imagen óptica</h3>
<ul>
<li><i>Abrir imagen…</i> (PNG, JPEG, TIFF, BMP…), o una imagen ya abierta en el espacio de trabajo — una que muestre todo
el dispositivo: se muestra en sus colores naturales.  Las imágenes de más de 4 megapíxeles se reducen primero.</li>
<li><b>Los marcos AFM se encuentran en ella de inmediato</b> (<i>Alinear automáticamente</i>): sus bordes se comparan con los
de la imagen en todos los ángulos (± el intervalo de ángulos; 180°: una vuelta entera) y todos los tamaños, y los tamaños
reales de los marcos dan la <b>calibración</b> de la imagen (nm por píxel) — no hay nada que escribir.  Los barridos de una
misma sesión comparten el ángulo y la calibración, cada uno en su propio lugar (la platina se movió entre ellos);
<i>Mover juntos</i> (activado cuando los barridos tienen sus propios desplazamientos del escáner) conserva en cambio sus
posiciones relativas.  La calibración encontrada se recuerda para las imágenes del mismo tamaño y se prueba primero la
próxima vez.  <i>Siguiente coincidencia</i>: la siguiente suposición.  Una calibración conocida — escrita, o con <i>Medir
barra de escala</i> (haga clic en ambos extremos de la barra de escala de la imagen y escriba su longitud) — se conserva
con <i>Fija</i>.</li>
<li><b>Ajustar</b> si hace falta: arrastre el asa redonda (mueve el marco) o la cuadrada (lo gira, y lo escala cuando la
calibración no está fija), escriba el ángulo, o use <i>Pares de puntos</i> (haga clic en un punto de una imagen AFM y luego
en el mismo punto de la imagen: dos pares o más).  La imagen elegida se muestra sobre la imagen óptica (el deslizador:
cuánto se ve de ella); <i>Reflejada</i>: una cámara que refleja la imagen.</li>
<li><b>Contactos metálicos</b>: los electrodos de oro pueden excluirse — hallados por su color, o por el color elegido sobre
ellos — de los materiales encontrados en la imagen.</li>
</ul>
<h3>3. Resultado</h3>
<ul>
<li><b>Materiales</b>: elija uno en la tabla (o <i>Añadir material</i>) y haga clic sobre él en una imagen AFM — y en la
imagen donde las imágenes AFM no llegan y se puede ver.  Cada punto añade los píxeles conectados a él cuyos valores están
dentro de la tolerancia (AFM: % del intervalo de cada canal marcado; imagen: diferencia de color ΔE); un clic derecho elimina
el punto más cercano.  <i>Rellenar huecos</i>, <i>Suavidad</i>, <i>Simplificar</i> y <i>Parte más pequeña</i> limpian el
contorno.</li>
<li><b>Líneas</b>: el color, el grosor y el estilo (continua, guiones, puntos, guion punto…) de cada material, dibujado o no,
en la leyenda o no; la esquina de la leyenda, el tamaño del texto y el recuadro.</li>
<li><b>Ajustar a mano</b>: <i>Editar puntos</i> — arrastre un punto, haga doble clic en un lado para añadir uno, clic derecho
en un punto (o <k>Delete</k>) para eliminarlo; <i>Dibujar a mano</i> — haga clic en las esquinas de un contorno nuevo, doble
clic (o <k>Enter</k>) para cerrarlo, <k>Esc</k> para abandonarlo.  <i>Deshacer</i> (<k>Ctrl+Z</k>) revierte un cambio.  Un
material cambiado a mano ya no se redibuja a partir de sus puntos hasta que cambien sus puntos o sus ajustes.</li>
<li><i>Crear ventana</i> abre la imagen a su tamaño real (su barra de escala la mide) con los contornos y la leyenda, en una
ventana del espacio de trabajo: <i>Colores naturales</i> (desactivado: un canal en el mapa de colores); <i>Contornos…</i>
cambia su estilo y los ajusta.  Se guardan con la ventana, siguen un zoom y se dibujan en sus copias e imágenes guardadas
([[files.save-as]]).</li>
</ul>
<how>
<p><b>Colocación</b>: una semejanza de las coordenadas del escáner (metros) a los píxeles de la imagen — la calibración, un
ángulo, una posición, quizá reflejada —; cada marco conserva su tamaño, su desplazamiento y su ángulo de barrido.  <b>Pares
de puntos</b>: la semejanza de mínimos cuadrados (dos pares la fijan; los barridos colocados por separado comparten el
ángulo y la calibración).  <b>Alinear automáticamente</b>: los bordes (el módulo del gradiente suavizado) de la topografía
AFM tal como se registró — sin las líneas no barridas; sin los desplazamientos de las líneas de barrido, la curvatura del
escáner, las partículas ni los saltos de línea — y de la imagen (sus colores en CIE L*a*b*), comparados mediante una
correlación cruzada normalizada con máscaras en todas las posiciones a la vez (transformadas de Fourier), para cada ángulo
y cada calibración que hace que los marcos ocupen del 8 al 100 % del lado menor de la imagen (pasos del 12 %): primero en
píxeles gruesos, luego las mejores coincidencias de cada calibración comprobadas en píxeles más finos con todos los
barridos, y las mejores de ellas refinadas hasta los píxeles de la imagen.  La puntuación es esa correlación (−1…1; por
encima de unos 0.4, una buena coincidencia).</p>
<p><b>Regiones</b>: desde cada punto, los píxeles conectados a él (a lo largo de X e Y) cuyas características están dentro de
la tolerancia de las del punto (la media de los 3 × 3 píxeles a su alrededor) — los canales AFM marcados, cada uno escalado
a su intervalo del 1–99 %, o los colores de la imagen en L*a*b* (ΔE: su distancia) —, suavizadas (apertura y cierre),
huecos rellenos, partes pequeñas excluidas.  <b>Contorno</b>: dentro de la huella de cada marco AFM donde se eligió el
material cuenta su región AFM, en otros lugares su región de la imagen; ambas se ponen en una rejilla tan fina como los
píxeles AFM, se contornean a media altura (marching squares) y se simplifican (Douglas–Peucker).</p>
</how>
<tip>Marque la topografía de cada barrido (es lo que se compara con la imagen), y canales que difieran entre los materiales (la fase suele mostrar el grafeno sobre hBN mejor que la topografía) — nivelados en sus ventanas para los materiales.  Dentro de un marco AFM decide la imagen AFM: donde un material continúa fuera del marco,
elíjalo también en la imagen, o prolongue su contorno a mano.</tip>
"""),
}
