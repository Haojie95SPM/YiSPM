# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Spanish (Español): the pages of :mod:`yispm.gui.manual.ch_curves`.
Each page: (the fingerprint of the English page, title, summary, body) — see
:mod:`yispm.gui.manual.translation`."""

PAGES = {
    'curves': (
        '8413c5fc5b',
        'Curvas y espectroscopía',
        'Procesamiento y medida de espectros y perfiles: derivadas, suavizado, normalizaciones, desplazamiento del voltaje bias, calibración del lock-in, promedios y dónde se midieron los espectros.',
        """
<p>Las herramientas de la barra de herramientas de curvas y de <m>Procesar ▸ Curvas</m>, y las opciones de las ventanas
de curvas, de rejilla y de espectroscopía en línea.  En las ventanas de rejilla y de línea todos los espectros se
procesan por igual.  Los pasos se enumeran en la barra de procesamiento, van <b>antes</b> de la normalización y se
eliminan con <m>Procesar ▸ Deshacer último proceso</m> (<k>Ctrl+Z</k>) / <m>Restaurar datos originales</m>.</p>
"""),
    'curves.processing': (
        'f1e9c49534',
        'Procesamiento de curvas: derivada, suavizado, inversión, redimensionado',
        'Derivadas numéricas (también sobre un intervalo), suavizado (3 puntos, o un promedio móvil, un gaussiano o Savitzky–Golay), inversión de X o de Y y un nuevo número de puntos.',
        """
<ul>
<li><m>Procesar ▸ Curvas ▸ Derivada</m>: la derivada numérica a partir de los puntos vecinos; otra vez para la segunda
derivada.  La unidad y el nombre siguen: A/V → S, "d(Current)/d(Bias)".</li>
<li><m>Procesar ▸ Curvas ▸ Configuración de la derivada de curvas</m>: <b>Ancho del intervalo</b> — <i>Auto</i> (puntos
vecinos), <i>%</i> de los puntos de la curva o un número de <i>Puntos</i>: en cada punto, la pendiente de la recta
ajustada a los puntos de ese intervalo centrado en él (menos puntos en los extremos).  Un intervalo más ancho suaviza el
ruido.</li>
<li><m>Procesar ▸ Curvas ▸ Invertir la curva (eje Y)</m>: y → −y.  <m>Invertir la curva (eje X)</m>: x → −x (reflejada
respecto a x = 0, p. ej. la otra convención de signo del voltaje bias; solo en ventanas de curvas).</li>
<li><m>Procesar ▸ Curvas ▸ Suavizar</m>: cada punto se sustituye por el promedio de sí mismo y sus dos vecinos (3 puntos
de igual peso; en los extremos, los 2 puntos que hay); repítalo para suavizar más.</li>
<li><m>Procesar ▸ Curvas ▸ Configuración del suavizado de curvas</m> (la lista del botón Suavizar): suavice como usted
elija, con una vista previa sobre una curva de la ventana (en gris tal como está, en azul suavizada): un <b>promedio
móvil</b> de un número de puntos, un <b>gaussiano</b> de ancho σ (en puntos) o <b>Savitzky–Golay</b>: en cada punto, el
polinomio del <i>Orden</i> elegido ajustado a una <i>Ventana</i> de puntos; el ruido se suaviza mientras que las
<b>alturas y los anchos de los picos se conservan</b> mucho mejor que con un promedio (picos de coherencia,
resonancias Kondo).  La elección se recuerda para la próxima vez.</li>
<li><m>Procesar ▸ Curvas ▸ Redimensionar</m>: las curvas sobre un nuevo número de puntos equiespaciados en el mismo
rango, con los valores interpolados linealmente (ventanas de curvas).</li>
<li>Nivelar gráfico —cada curva menos su recta— es también un paso de procesamiento: [[curves.graph-tools]].</li>
</ul>
<how>
<p><b>Datos usados</b>: cada curva tal como se muestra, sus puntos (<i>x</i><sub>k</sub>, <i>y</i><sub>k</sub>), <i>k</i> = 0 …
<i>n</i> − 1, en el orden medido; en las ventanas de rejilla y de línea, todos los espectros por igual.  Los pasos van
antes de la normalización ([[curves.normalise]]).</p>
<p><b>Derivada</b> (intervalo Auto): diferencias centrales, con <i>h</i><sub>k</sub> = <i>x</i><sub>k+1</sub> −
<i>x</i><sub>k</sub>,</p>
<formula>y′<sub>k</sub> = [ h<sub>k−1</sub>² y<sub>k+1</sub> − h<sub>k</sub>² y<sub>k−1</sub> + (h<sub>k</sub>² −
h<sub>k−1</sub>²) y<sub>k</sub> ] / [ h<sub>k</sub> h<sub>k−1</sub> (h<sub>k</sub> + h<sub>k−1</sub>) ]</formula>
<p>— (<i>y</i><sub>k+1</sub> − <i>y</i><sub>k−1</sub>) / 2Δ<i>x</i> para puntos equiespaciados, con precisión de segundo orden para
los espaciados irregularmente —, y unilateral en los extremos: <i>y</i>′<sub>0</sub> = (<i>y</i><sub>1</sub> − <i>y</i><sub>0</sub>) /
(<i>x</i><sub>1</sub> − <i>x</i><sub>0</sub>), igual en el último punto.</p>
<p><b>Derivada por intervalo</b>: un intervalo de <i>w</i> puntos (impar, ≥ 3: Auto 3; % → round(<i>n</i> × % / 100); Puntos tal
como se escribe; un número par + 1), <i>h</i> = (<i>w</i> − 1)/2.  En cada punto, la pendiente de la recta ajustada por
mínimos cuadrados a los <i>m</i> puntos con datos entre <i>k</i> − <i>h</i> … <i>k</i> + <i>h</i> (menos puntos en los extremos):</p>
<formula>y′<sub>k</sub> = ( m Σ x y − Σ x Σ y ) / ( m Σ x² − (Σ x)² ) = Σ (x − x̄)(y − ȳ) / Σ (x − x̄)²</formula>
<p><b>Suavizar</b>: la media de cada punto y sus dos vecinos, <i>y</i>′<sub>k</sub> = (<i>y</i><sub>k−1</sub> +
<i>y</i><sub>k</sub> + <i>y</i><sub>k+1</sub>) / 3; en los extremos (<i>y</i><sub>0</sub> + <i>y</i><sub>1</sub>) / 2; los puntos
sin datos se excluyen.  <b>Promedio móvil</b> de <i>w</i> puntos: lo mismo sobre <i>w</i> puntos.  <b>Gaussiano</b>: los
puntos ponderados por exp(−(<i>j</i>/σ)²/2) hasta 3σ, <i>y</i>′<sub>k</sub> = Σ<sub>j</sub> <i>g</i><sub>j</sub>
<i>y</i><sub>k+j</sub> / Σ<sub>j</sub> <i>g</i><sub>j</sub> (los puntos con datos).  <b>Savitzky–Golay</b> sobre <i>w</i> =
2<i>h</i> + 1 puntos de orden <i>p</i>: el polinomio de grado <i>p</i> ajustado por mínimos cuadrados a
<i>y</i><sub>k−h</sub> … <i>y</i><sub>k+h</sub>, evaluado en <i>k</i> — una suma ponderada fija
<i>y</i>′<sub>k</sub> = Σ<sub>j</sub> <i>c</i><sub>j</sub> <i>y</i><sub>k+j</sub> (para 5 puntos y orden 2:
(−3, 12, 17, 12, −3)/35); los primeros y los últimos <i>h</i> puntos toman el polinomio de la primera (la última) ventana; una ventana
que contiene un punto sin datos no da datos.  <b>Invertir</b>: <i>y</i>′ = −<i>y</i>, o <i>x</i>′ = −<i>x</i>.  <b>Redimensionar</b> a
<i>M</i> puntos: <i>x</i>′<sub>m</sub> = <i>x</i><sub>0</sub> + <i>m</i> (<i>x</i><sub>n−1</sub> − <i>x</i><sub>0</sub>) /
(<i>M</i> − 1), e <i>y</i>′<sub>m</sub> interpolada linealmente entre los dos puntos medidos que rodean a
<i>x</i>′<sub>m</sub>.</p>
<p><b>Resultado</b>: la unidad de una derivada es (unidad de <i>y</i>)/(unidad de <i>x</i>), A/V → S.  La derivación amplifica el
ruido (cuanto mayor es la frecuencia, más: una componente de número de onda <i>q</i> se multiplica por <i>q</i>): suavice primero, o
ensanche el intervalo, en lugar de suavizar la derivada muchas veces.</p>
</how>
<example title="dI/dV a partir de una curva I(V)">
<p>Sin canal lock-in, marque la corriente y, en Configuración de la derivada de curvas, <i>Puntos</i> 7: se obtiene un dI/dV numérico suave en
siemens.  En las ventanas de espectroscopía en línea, el canal <i>numerical dI/dV</i> hace esto para cada espectro.</p>
</example>
"""),
    'curves.measure': (
        'e6c570d11b',
        'Medir y Medir dos puntos',
        'Lea los valores de un punto de una curva; distancias y el área entre dos puntos.',
        """
<ul>
<li><m>Procesar ▸ Curvas ▸ Medir</m>: mueva el ratón sobre cualquier gráfico de la ventana; el punto de datos más cercano
a él (en la pantalla, de cualquiera de las curvas mostradas) se marca con una cruz azul, con sus valores de X y de Y a su lado y líneas
discontinuas hacia los ejes; la línea inferior de la ventana los indica (con el número del punto, p. ej. <i>point 37 of
201</i>).  Un clic fija el punto (permanece en él cuando las curvas se vuelven a dibujar, p. ej. cuando se mueve un
cursor de una espectroscopía en línea); otro clic hace que vuelva a seguir al ratón.</li>
<li><m>Procesar ▸ Curvas ▸ Medir dos puntos</m>: dos líneas numeradas que se arrastran a lo largo del gráfico; se marcan los
puntos donde cortan a la curva (la primera), y la línea inferior indica ΔX y ΔY (del punto 1 al punto 2) y el <i>Área</i>
bajo la curva entre ellos (∫ y dx).  En la ventana de un perfil, la línea del perfil sobre su imagen muestra dónde están
las dos líneas.</li>
</ul>
<p>Haga clic de nuevo en el botón para detenerlo (las dos herramientas se sustituyen entre sí).</p>
<how>
<p><b>Datos usados</b>: las curvas tal como se muestran (procesamiento y normalización incluidos).  <b>Medir</b> lee los
valores almacenados del punto de datos más cercano al ratón en la pantalla, sin interpolación.</p>
<p><b>Medir dos puntos</b>: en las posiciones X <i>a</i> (línea 1) y <i>b</i> (línea 2), los valores de la curva (la primera)
interpolados linealmente entre sus dos puntos que las rodean, <i>y</i>(<i>a</i>), <i>y</i>(<i>b</i>); entonces</p>
<formula>ΔX = b − a, &nbsp;&nbsp; ΔY = y(b) − y(a), &nbsp;&nbsp; Área = ∫<sub>a</sub><sup>b</sup> y dx ≈ Σ ½ (y<sub>k</sub> +
y<sub>k+1</sub>)(x<sub>k+1</sub> − x<sub>k</sub>)</formula>
<p>donde la suma trapezoidal recorre <i>a</i>, los puntos medidos entre <i>a</i> y <i>b</i>, y <i>b</i> (negativa
cuando <i>b</i> &lt; <i>a</i>).  El área está en (unidad de <i>y</i>) × (unidad de <i>x</i>), p. ej. A·V para una curva I(V).</p>
</how>
"""),
    'curves.fourier': (
        '7d3fe56cac',
        'Transformada de Fourier 1D',
        'El espectro de amplitud de una curva (p. ej. un perfil), su pico más alto y su periodo, y estadísticas del perfil.',
        """
<p><m>Procesar ▸ Curvas ▸ Transformada de Fourier 1D</m> abre una ventana con la <i>Información del perfil</i> de la curva
—promedio, altura máxima (valor más alto − valor más bajo), rugosidad (RMS respecto al promedio), pendiente media (de la
recta ajustada)— y la <b>amplitud de su transformada de Fourier</b> frente a k.  <i>Transformar</i>: la <b>ventana</b> que
pondera primero la curva (Ninguno, Hann, Hamming, Tukey con la fracción α que se atenúa, Blackman, Blackman–Harris, Flat
top: menos fuga de un pico hacia sus vecinos, o amplitudes exactas; las amplitudes se corrigen en consecuencia), la
<b>tendencia eliminada</b> (la media, o la recta ajustada), el <b>relleno con ceros</b> (× 2 … × 16: una rejilla de k
más fina entre los mismos picos) y lo que se <b>muestra</b> —amplitud, fase (en el primer punto), parte real o imaginaria,
potencia, densidad espectral de potencia— en una escala lineal o <b>logarítmica</b>.  <i>Buscar máximo</i>: el pico más
alto con su k, periodo, amplitud y fase.  <i>Crear ventana</i>: los componentes marcados, de la curva o de <b>todas las
curvas del gráfico</b>, como una ventana nueva de curvas.  Los ajustes se conservan.</p>
<how>
<p><b>Datos usados</b>: la curva tal como se muestra, sus <i>n</i> puntos con datos ordenados por <i>x</i>.  Los puntos
espaciados irregularmente (o con huecos) se remuestrean primero linealmente en <i>n</i> puntos equiespaciados de
<i>x</i><sub>0</sub> a <i>x</i><sub>n−1</sub>, con espaciado Δ<i>x</i> = (<i>x</i><sub>n−1</sub> − <i>x</i><sub>0</sub>) / (<i>n</i> − 1).</p>
<p><b>Transformar</b> (transformada rápida de Fourier de los valores menos la tendencia, ponderados por la ventana w<sub>k</sub> — 1 para
Ninguno —, completados con ceros hasta N = p·n puntos):</p>
<formula>Y<sub>m</sub> = Σ<sub>k=0…n−1</sub> w<sub>k</sub> y<sub>k</sub> e<sup>−2πi mk/N</sup>, &nbsp;&nbsp; k<sub>m</sub> = 2π m / (N Δx),
&nbsp;&nbsp; m = 0 … ⌊N/2⌋</formula>
<formula>A<sub>0</sub> = |Y<sub>0</sub>| / Σw (el promedio), &nbsp;&nbsp; A<sub>m</sub> = 2 |Y<sub>m</sub>| / Σw (m ≥ 1; el último
término ÷ 2 para N par), &nbsp;&nbsp; φ<sub>m</sub> = arg Y<sub>m</sub></formula>
<formula>PSD<sub>m</sub> = 2 Δx |Y<sub>m</sub>|² / (2π Σw²) &nbsp;(por unidad de k; Σ PSD<sub>m</sub> Δk = el cuadrado medio de la
curva ponderada)</formula>
<p>Hann: w = ½(1 − cos 2πk/(n−1)); Hamming 0.54 − 0.46 cos; Blackman y Blackman–Harris: 3 y 4 términos de coseno; Flat top:
5 términos (su pico es plano sobre un paso de k: amplitudes exactas entre dos pasos); Tukey: atenuaciones en coseno sobre la fracción α
(la mitad en cada extremo), 1 entre ellas.  Potencia = A<sub>m</sub>².</p>
<p><i>k</i> está en radianes por unidad de <i>x</i>, desde 0 hasta π/Δ<i>x</i> (el límite de Nyquist).  La amplitud es
unilateral: una senoide de amplitud <i>a</i> da un pico de altura <i>a</i>.  <b>Buscar máximo</b>: la mayor
<i>A</i><sub>m</sub> con <i>m</i> ≥ 1, su <i>k</i><sub>m</sub> y su periodo 2π/<i>k</i><sub>m</sub> (la resolución en
<i>k</i> es un paso 2π/(<i>n</i>Δ<i>x</i>)).</p>
<p><b>Información del perfil</b>: promedio ȳ = ⟨<i>y</i>⟩; altura máxima = max <i>y</i> − min <i>y</i>; rugosidad =
√⟨(<i>y</i> − ȳ)²⟩; pendiente media = la pendiente de la recta ajustada a (<i>x</i>, <i>y</i>) por mínimos cuadrados.</p>
</how>
<example title="El periodo a lo largo de un perfil">
<p>Un perfil a través de un patrón de franjas: Buscar máximo da directamente el periodo de las franjas, con más precisión
que contar los máximos a mano.</p>
</example>
"""),
    'curves.graph-tools': (
        '3153248bc1',
        'Nivelar gráfico, alinear gráfico y buscar picos',
        'Quite la recta de cada curva, desplace las curvas de un gráfico a lo largo de X para superponerlas, y encuentre y mida los picos o los valles de una curva.',
        """
<ul>
<li><m>Procesar ▸ Curvas ▸ Nivelar gráfico</m> (una curva inclinada discontinua que se nivela): cada curva menos su propia
<b>recta</b> de mínimos cuadrados: se elimina una inclinación o un fondo lineal.  Es un paso de procesamiento como
Suavizar: aparece en la barra de procesamiento y se deshace con <k>Ctrl+Z</k>; en las ventanas de rejilla y de línea
todos los espectros se nivelan por igual.</li>
<li><m>Procesar ▸ Curvas ▸ Alinear gráfico</m> (dos curvas de una misma forma y una flecha): las curvas del gráfico
<b>desplazadas a lo largo de X</b> sobre una curva de <i>Referencia</i> (se propone la de mayor rango de X), cada una con
el desplazamiento que mejor la ajusta.  <i>Solapamiento mínimo</i>: la parte de la curva más corta que debe solaparse con
la referencia en cada desplazamiento probado; <i>Ignorar desplazamientos en Y</i>: solo se igualan las formas.  La vista
previa muestra las curvas alineadas y la tabla sus desplazamientos; <i>Crear ventana</i> las abre en una ventana nueva
(cada curva con su propia X) y <i>Copiar desplazamientos</i> copia la tabla.  El gráfico en sí no cambia.</li>
<li><m>Procesar ▸ Curvas ▸ Buscar picos</m> (una curva con dos marcas rojas): los <b>picos</b> más prominentes —o los
<b>valles</b>— de una curva del gráfico (tantos como indica <i>Número de picos</i>), marcados y numerados en la vista
previa, con una tabla de su <b>posición, altura</b> (profundidad para los valles)<b>, área, anchura</b> (FWHM) y
<b>prominencia</b>.  <i>Fondo</i>: cero, o la recta entre los pies de cada pico (dibujada discontinua); <i>Orden</i>: por
prominencia o a lo largo de X.  <i>Buscar</i> ofrece también <b>Cruces de nivel</b> (los isopuntos de la curva): donde
cruza el <i>Nivel</i> escrito (vacío: el centro de su rango), cada uno ascendente o descendente con la pendiente allí,
lineal entre los puntos; se marcan en la vista previa, con el nivel discontinuo.  <i>Copiar tabla</i> la copia; los ajustes se
recuerdan.</li>
</ul>
<how>
<p><b>Datos usados</b>: las curvas tal como se muestran (procesamiento y normalización incluidos), sus puntos con valor ordenados
por <i>x</i>; una ventana de curvas sin su promedio.</p>
<p><b>Nivelar gráfico</b>: para cada curva, la recta ajustada por mínimos cuadrados a sus <i>m</i> puntos con valor,</p>
<formula>b = Σ (x − x̄)(y − ȳ) / Σ (x − x̄)², &nbsp;&nbsp; y′<sub>k</sub> = y<sub>k</sub> − ȳ − b (x<sub>k</sub> − x̄)</formula>
<p>(x̄, ȳ las medias de esos puntos; un solo punto: <i>b</i> = 0, de modo que la curva pasa a ser 0).  La curva nivelada tiene media 0
y ninguna tendencia lineal.</p>
<p><b>Alinear gráfico</b>: la referencia <i>r</i>(<i>x</i>) y cada otra curva <i>c</i>(<i>x</i>) se interpolan linealmente en
puntos separados por un mismo paso común <i>h</i> —el más fino de sus pasos medianos, más grueso si las dos juntas necesitaran más de 8192
puntos—: <i>r</i><sub>k</sub> = <i>r</i>(<i>r</i><sub>0</sub> + <i>kh</i>), <i>c</i><sub>j</sub> =
<i>c</i>(<i>c</i><sub>0</sub> + <i>jh</i>).  Un desplazamiento de <i>m</i> pasos enteros empareja <i>r</i><sub>k</sub> con
<i>c</i><sub>k−m</sub>; sobre los <i>N</i>(<i>m</i>) pares de su solapamiento</p>
<formula>D(m) = (1/N) Σ (r<sub>k</sub> − c<sub>k−m</sub>)² &nbsp;&nbsp; (Ignorar desplazamientos en Y: D(m) − [ (1/N) Σ (r<sub>k</sub> −
c<sub>k−m</sub>) ]², la varianza de la diferencia)</formula>
<p>calculado para todos los <i>m</i> a la vez a partir de sumas de productos (Σ<i>r</i>², Σ<i>c</i>², Σ<i>rc</i>, Σ<i>r</i>, Σ<i>c</i>,
<i>N</i> sobre cada solapamiento, mediante convolución por FFT).  Solo cuentan los desplazamientos con <i>N</i>(<i>m</i>) ≥ <i>Solapamiento
mínimo</i> × los puntos de la curva más corta (y ≥ 3).  El mejor <i>m</i>* se refina entre pasos mediante la parábola que pasa por
<i>D</i>(<i>m</i>* − 1), <i>D</i>(<i>m</i>*), <i>D</i>(<i>m</i>* + 1):</p>
<formula>δ = ½ (D<sub>−</sub> − D<sub>+</sub>) / (D<sub>−</sub> − 2D<sub>0</sub> + D<sub>+</sub>) &nbsp;(|δ| ≤ ½), &nbsp;&nbsp;
desplazamiento s = r<sub>0</sub> − c<sub>0</sub> + (m* + δ) h</formula>
<p>y la curva alineada es <i>c</i>(<i>x</i> − <i>s</i>): sus valores de X más <i>s</i>.  Solapamiento (en la tabla) =
<i>N</i>(<i>m</i>*) / los puntos de la curva más corta.</p>
<p><b>Buscar picos</b> (valles: lo mismo sobre −<i>y</i>, con profundidades y áreas entonces positivas):</p>
<ol>
<li><b>Candidatos</b>: los máximos locales, puntos más altos que sus dos vecinos (una cima plana: su punto medio).</li>
<li><b>Prominencia</b> de un máximo en <i>p</i>: a cada lado, avance hasta el primer punto más alto que <i>y</i><sub>p</sub>
(o hasta el extremo) y tome el valor más bajo del recorrido, <i>L</i> (izquierda) y <i>R</i> (derecha); prominencia = <i>y</i><sub>p</sub>
− max(<i>L</i>, <i>R</i>).  Se conservan los picos con las mayores prominencias, tantos como indica <i>Número de picos</i>.</li>
<li><b>Pies</b>: a cada lado, el punto más bajo entre el pico y el siguiente pico conservado (pero sin pasar de ese punto
más bajo <i>L</i> o <i>R</i>), en <i>x</i><sub>a</sub> y <i>x</i><sub>b</sub>.</li>
<li><b>Cima</b>: el vértice de la parábola que pasa por el máximo y sus dos vecinos (si cae entre ellos):
(<i>x</i><sub>0</sub>, <i>y</i><sub>0</sub>) = la <b>posición</b> y el valor de la curva allí.</li>
<li><b>Fondo</b> <i>B</i>(<i>x</i>): 0, o la recta que pasa por (<i>x</i><sub>a</sub>, <i>y</i><sub>a</sub>) y
(<i>x</i><sub>b</sub>, <i>y</i><sub>b</sub>).</li>
</ol>
<formula>altura H = y<sub>0</sub> − B(x<sub>0</sub>), &nbsp;&nbsp; área = ∫ (y − B) dx de x<sub>a</sub> a x<sub>b</sub> ≈ Σ ½ (d<sub>k</sub> + d<sub>k+1</sub>)(x<sub>k+1</sub> − x<sub>k</sub>), &nbsp; d = y − B</formula>
<p><b>Anchura</b> (FWHM): desde el pico hacia fuera, donde <i>d</i> cae por primera vez por debajo de <i>H</i>/2 a cada lado (lineal entre
los dos puntos que lo rodean), <i>x</i><sub>+</sub> − <i>x</i><sub>−</sub>; si un lado no cae por debajo de <i>H</i>/2 antes de su
pie, el doble de la semianchura del otro lado; si ninguno: sin valor (—).  Un pico gaussiano da FWHM = 2√(2 ln 2) σ ≈ 2.355 σ.
Unidades: la posición y la anchura en la unidad de <i>x</i>, la altura y la prominencia en la de <i>y</i>, el área en su
producto.</p>
</how>
<tip>Alinear gráfico antes de promediar barridos o perfiles repetidos que se hayan desplazado a lo largo de X (deriva, un
origen de Z movido, un desplazamiento del voltaje bias cambiado); Buscar picos para obtener posiciones rápidas; para formas
de pico ajustadas, líneas base e integrales, use [[advanced.peaks]].</tip>
"""),
    'curves.statistics': (
        'f23800e22b',
        'Estadísticas de una curva',
        'Las magnitudes estadísticas de una curva sobre un rango de X — valores e integrales — y sus funciones estadísticas: distribuciones, ACF, HHCF, PSDF.',
        """
<p><m>Procesar ▸ Curvas ▸ Estadísticas</m> (barras bajo una campana) abre una ventana con dos pestañas, para una curva del gráfico
(<i>Curva</i>):</p>
<ul>
<li><b>Magnitudes</b>: arrastre la banda sombreada sobre el gráfico (o escriba <i>Desde</i> / <i>Hasta</i>; <i>Curva completa</i>) para tomar un
rango de X.  <i>Valores</i>: número de puntos, mínimo, máximo, media, mediana, Ra, Rq, asimetría, exceso de curtosis.
<i>Integrals</i>: longitud proyectada y desarrollada, variación, área bajo la curva, áreas positiva y negativa, valor medio y
RMS de la curva como función.  <i>Copiar</i> los copia (unidades SI).</li>
<li><b>Funciones</b>: la distribución de alturas, la distribución de pendientes (cada una también acumulada), la autocorrelación (ACF),
la correlación altura–altura (HHCF) y la densidad espectral de potencia (PSDF) de la curva; <i>Sobremuestreo</i>,
<i>Intervalos</i> (distribuciones), <i>Ventana</i> (PSDF); <i>Crear ventana</i> abre la función como una curva.</li>
</ul>
<how>
<p><b>Datos usados</b>: los puntos (<i>x</i><sub>k</sub>, <i>y</i><sub>k</sub>) de la curva tal como se muestra, con valor, ordenados
por <i>x</i>; para las magnitudes, los que están dentro del rango (<i>n</i> puntos), ȳ su media.</p>
<p><b>Valores</b> (cada punto cuenta una vez):</p>
<formula>Ra = (1/n) Σ |y<sub>k</sub> − ȳ|, &nbsp; Rq = √[(1/n) Σ (y<sub>k</sub> − ȳ)²], &nbsp; asimetría = (1/n) Σ (y<sub>k</sub> −
ȳ)³ / Rq³, &nbsp; curtosis = (1/n) Σ (y<sub>k</sub> − ȳ)⁴ / Rq⁴ − 3</formula>
<p><b>Integrales</b> — la curva como segmentos rectos entre sus puntos (los puntos no equiespaciados pesan según su separación),
Δx<sub>k</sub> = x<sub>k+1</sub> − x<sub>k</sub>:</p>
<formula>proyectada = x<sub>n−1</sub> − x<sub>0</sub>, &nbsp; desarrollada = Σ √(Δx<sub>k</sub>² + Δy<sub>k</sub>²) (X e Y en una misma
unidad), &nbsp; variación = Σ |Δy<sub>k</sub>|</formula>
<formula>área = Σ ½ (y<sub>k</sub> + y<sub>k+1</sub>) Δx<sub>k</sub>; &nbsp; media = área / proyectada; &nbsp; RMS = √[Σ (y<sub>k</sub>²
+ y<sub>k</sub>y<sub>k+1</sub> + y<sub>k+1</sub>²) Δx<sub>k</sub>/3 / proyectada]</formula>
<p>(el RMS integra exactamente el cuadrado de cada segmento recto).  Las áreas positiva y negativa cortan un segmento que
cruza el 0 en <i>t</i> = y<sub>k</sub>/(y<sub>k</sub> − y<sub>k+1</sub>) de su longitud: ½ y<sub>k</sub> t Δx<sub>k</sub> a un
lado, ½ y<sub>k+1</sub> (1 − t) Δx<sub>k</sub> al otro.</p>
<p><b>Funciones</b>: la curva se remuestrea primero en <i>N</i> = round(<i>n</i> × <i>Sobremuestreo</i>) puntos equiespaciados sobre
su rango (interpolación lineal), con paso Δx y media ȳ:</p>
<formula>ρ(z): histograma de los valores en M intervalos (M = √N + 1, al menos 10, o el valor dado), ∫ρ dz = 1; &nbsp; D(z) = la
fracción de valores ≤ z</formula>
<formula>pendientes: lo mismo con (y<sub>k+1</sub> − y<sub>k</sub>)/Δx</formula>
<formula>G(τ<sub>m</sub>) = 1/(N − m) Σ (y<sub>k</sub> − ȳ)(y<sub>k+m</sub> − ȳ), &nbsp; H(τ<sub>m</sub>) = 1/(N − m) Σ
(y<sub>k+m</sub> − y<sub>k</sub>)², &nbsp; τ<sub>m</sub> = mΔx, m &lt; N/2</formula>
<formula>W(k<sub>j</sub>) = Δx / (π N ⟨w²⟩) · |Σ w<sub>k</sub> (y<sub>k</sub> − ȳ) e<sup>−i k<sub>j</sub> x<sub>k</sub></sup>|², &nbsp;
k<sub>j</sub> = 2πj/(NΔx) ≥ 0</formula>
<p>(unilateral, con la ventana <i>w</i> — ninguna, Hann o Blackman —, de modo que Σ W Δk = ⟨(y − ȳ)²⟩: su integral sobre k ≥ 0 es la
varianza; los términos k = 0 y último cuentan la mitad).  G y H se calculan a partir de productos de FFT de la curva rellenada con ceros.</p>
</how>
"""),
    'curves.zoom-recal': (
        '674d0faf04',
        'Zoom y recalibración de curvas',
        'Una parte del gráfico en una ventana nueva; nuevos valores X e Y (× factor + desplazamiento, otra unidad), para una ventana o varias.',
        """
<ul>
<li><m>Procesar ▸ Curvas ▸ Zoom</m>: arrastre un rectángulo sobre el gráfico — las curvas entre sus lados izquierdo y derecho se abren en una
ventana nueva «… (zoom)» enmarcada como el rectángulo (vuelva a hacer clic en Zoom para cancelar).</li>
<li><m>Procesar ▸ Curvas ▸ Zoom múltiple</m> (en la lista del botón Zoom, como para las imágenes): elija ventanas de curvas
frente a la misma unidad X (la activa está elegida) y luego arrastre el rectángulo sobre el gráfico activo — la <b>misma área</b>
de cada ventana elegida se abre en una ventana nueva, cada una «… (zoom)»: el mismo rango de X, y el mismo rango de Y para las ventanas
cuyos valores están en la misma unidad (las demás ajustadas a sus curvas).  Vuelva a hacer clic para cancelar; una ventana sin ningún
punto en el área queda fuera.</li>
<li><m>Procesar ▸ Curvas ▸ Recalibrar una curva</m>: nuevos valores = valor × <i>Factor</i> + <i>Desplazamiento</i>, en una pestaña <i>Eje X</i> y
otra <i>Eje Y</i>, cada una con el <i>Origen</i> (amplitud y extremos de las curvas mostradas) y el <i>Destino</i>; escriba
el factor y el desplazamiento, o la nueva amplitud o los nuevos extremos.  La unidad de destino puede ser otro prefijo de la misma unidad (los
valores no cambian, escritos en esa unidad, p. ej. 342 pS como 0.342 nS) o cualquier unidad escrita (p. ej. «a.u.»).  Aceptar abre una ventana
nueva «… (recalibrated)».  Las curvas deben tener una sola unidad (marque solo esos canales).</li>
<li><m>Procesar ▸ Curvas ▸ Recalibración múltiple</m>: elija ventanas de curvas (que compartan su unidad X) y luego una ventana de Recalibrar
se aplica a cada una — una ventana nueva por cada ventana elegida.</li>
</ul>
<example title="Voltaje bias en meV">
<p>Eje X: factor 1000, unidad de destino <i>meV</i> — energías para una figura.  (Para un desplazamiento del voltaje bias, es preferible
[[curves.offset]], hallado a partir de la propia corriente.)</p>
</example>
<how>
<p><b>Datos usados</b>: las curvas tal como se muestran.  <b>Zoom</b>: los puntos con <i>x</i><sub>left</sub> ≤ <i>x</i><sub>k</sub> ≤
<i>x</i><sub>right</sub> se copian tal cual (sin interpolación); los bordes inferior y superior del rectángulo solo enmarcan el nuevo
gráfico.  <b>Zoom múltiple</b>: lo mismo para las curvas de cada ventana elegida, con los <i>x</i><sub>left</sub>,
<i>x</i><sub>right</sub> del rectángulo (y sus bordes inferior y superior como marco cuando los valores de la ventana tienen la unidad de los del gráfico
activo).  <b>Recalibrar</b>: cada eje se transforma linealmente,</p>
<formula>x′ = f<sub>x</sub> x + o<sub>x</sub>, &nbsp;&nbsp; y′ = f<sub>y</sub> y + o<sub>y</sub></formula>
<p>con la nueva amplitud <i>A</i>′ escrita: <i>f</i> = <i>A</i>′/<i>A</i>; con los nuevos extremos <i>a</i>′, <i>b</i>′ para los antiguos
<i>a</i>, <i>b</i>: <i>f</i> = (<i>b</i>′ − <i>a</i>′)/(<i>b</i> − <i>a</i>), <i>o</i> = <i>a</i>′ − <i>f a</i>.  Un destino en
otro prefijo de la misma unidad conserva los valores (escritos en esa unidad).</p>
</how>
"""),
    'curves.combine': (
        '93586fda8b',
        'Fusionar, promediar, extraer y curvas a imagen',
        'Curvas de varias ventanas en un gráfico, su promedio, una línea sola, todos los espectros de una rejilla promediados, y curvas convertidas en una imagen.',
        """
<ul>
<li><m>Procesar ▸ Curvas ▸ Fusionar curvas</m> (al menos dos ventanas de curvas): elija las ventanas en una ventana de selección
(miniaturas; <i>Seleccionar todo</i>); se toman <b>en el orden en que se hizo clic</b>.  Una ventana nueva «Merged Curves» representa sus
curvas tal como se muestran (con su procesamiento), cada una con sus propios valores x.</li>
<li><m>Procesar ▸ Curvas ▸ Restar curva</m> (también en la barra de herramientas de curvas): una curva de la ventana activa menos una
<b>curva de referencia</b> — otra curva de la ventana, o una curva de otra ventana de curvas frente a la misma X —, con la
referencia interpolada en las X de la curva: Δf(Z) sobre el sitio − fuera del sitio (la parte de corto alcance), ida − vuelta (la
histéresis: propuesta por sí sola cuando la curva tiene su otro barrido), un espectro − el del sustrato.  La referencia se
elige <b>sobre los gráficos</b>: las ventanas de curvas frente a la misma X son mosaicos con una imagen de cada gráfico, como en
Fusionar curvas — esta ventana primero —; haga clic en el gráfico de la referencia, y luego en su curva bajo los mosaicos cuando tiene varias.
Una <b>vista previa</b> a su lado muestra la curva (azul), la referencia (gris, discontinua) y su diferencia (roja) a medida que se
eligen (o por qué no se pueden restar).  La diferencia se abre en una ventana nueva, con la curva y la referencia (no
mostradas).</li>
<li><m>Procesar ▸ Curvas ▸ Mostrar promedio</m> (al menos dos curvas de una misma unidad): añade la <b>media</b> de las curvas representadas
(curva negra gruesa); se copia y se guarda con las curvas.</li>
<li><m>Procesar ▸ Curvas ▸ Línea promedio</m>: esa media sola en una ventana nueva «… (average line)» — con su
<b>dispersión</b>: barras de error de ± la desviación estándar de las curvas en cada punto, y la desviación estándar y el
error estándar s/√n como curvas (ocultas) de la ventana (un clic en su nombre en la leyenda las muestra; Configuración de dibujo de
curvas ▸ barras de error a partir del error estándar en su lugar).</li>
<li><m>Procesar ▸ Curvas ▸ Espectro promedio</m> (ventanas de rejilla y de línea; en ambas barras de herramientas): el promedio de <b>todos los
espectros</b> de la rejilla o de la línea — p. ej. la dI/dV promedio total — tal como se muestran (canal, dirección de barrido, procesamiento,
normalización), en una ventana nueva «… (average spectrum)», con su dispersión como la de Línea promedio.  Los puntos sin datos (una rejilla
detenida antes de tiempo) quedan fuera; la pestaña Info indica cuántos espectros se promediaron.</li>
<li><m>Procesar ▸ Curvas ▸ Extraer línea</m>: una vista previa del gráfico; <i>Una línea</i> (Line 0, Line 1… en orden de dibujo, el
promedio al final) o <i>Todas las líneas</i>; <i>Extraer</i> abre cada una sola en una ventana nueva «… (line k)»; la ventana permanece abierta.</li>
<li><m>Procesar ▸ Curvas ▸ Curva a imagen</m>: las curvas representadas pasan a ser las <b>filas de una imagen</b>, en el orden representado
(la primera abajo), con X los valores x de las curvas; las curvas sobre otros valores x se interpolan, en blanco donde no se midieron.
La imagen admite todas las herramientas de imagen.</li>
</ul>
<how>
<p><b>Datos usados</b>: las curvas tal como se muestran (procesamiento y normalización incluidos).</p>
<p><b>Mostrar promedio / Línea promedio</b>: las curvas <i>c</i> = 1 … <i>C</i> se sitúan sobre los puntos <i>x</i><sub>k</sub> de la
primera — una curva medida sobre otros puntos se interpola linealmente, <i>y</i><sub>c</sub>(<i>x</i>) =
<i>y</i><sub>c,l</sub> + (<i>x</i> − <i>x</i><sub>l</sub>)(<i>y</i><sub>c,l+1</sub> − <i>y</i><sub>c,l</sub>)/(<i>x</i><sub>l+1</sub> −
<i>x</i><sub>l</sub>) entre sus puntos alrededor de <i>x</i>, y no tiene valor fuera de su rango — y</p>
<formula>ȳ(x<sub>k</sub>) = (1/C<sub>k</sub>) Σ<sub>c</sub> y<sub>c</sub>(x<sub>k</sub>)</formula>
<p>con <i>C</i><sub>k</sub> el número de curvas con valor en <i>x</i><sub>k</sub>.  <b>Espectro promedio</b>: lo mismo sobre
todos los espectros <i>s</i> de la rejilla o de la línea, sobre su barrido común: ȳ(<i>x</i><sub>k</sub>) = (1/<i>S</i><sub>k</sub>)
Σ<sub>s</sub> <i>y</i><sub>s</sub>(<i>x</i><sub>k</sub>).  <b>Restar curva</b>: <i>y</i>(<i>x</i><sub>k</sub>) −
<i>y</i><sub>ref</sub>(<i>x</i><sub>k</sub>), con la referencia interpolada linealmente en los puntos de la curva (sin valor fuera de su
rango).  <b>Curva a imagen</b>: la fila <i>j</i> de la imagen es la curva <i>j</i> (la primera abajo), interpolada
linealmente sobre los valores X comunes, sin datos donde no se midió.  <b>Fusionar</b> y <b>Extraer línea</b> copian las
curvas sin cambios.</p>
</how>
<p>Redimensionar, Línea promedio, Extraer línea y Curva a imagen funcionan en las ventanas de curvas (las ventanas de rejilla y de línea ya
tienen sus mapas).</p>
"""),
    'curves.normalise': (
        'f14359ffda',
        'Normalizar',
        'Dividir cada espectro por su media, su máximo, sus valores extremos, un valor de X elegido con un clic o escrito, o por I/V — para comparar espectros medidos con distintos puntos de consigna.',
        """
<p>La casilla <b>Normalizar</b> de las ventanas de curvas, de rejilla y de espectroscopía en línea divide cada espectro (señale un elemento
para ver su explicación):</p>
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><b>÷ its mean</b>, <b>÷ its maximum</b></td><td>los espectros llevados a una misma escala.</td></tr>
<tr><td valign="top"><b>÷ its value at the sweep ends</b></td><td>el fondo / el estado normal lejos de las características
pasa a valer 1 (p. ej. un gap superconductor).</td></tr>
<tr><td valign="top"><b>÷ its value at the left end</b> / <b>right end</b></td><td>en el valor más bajo / más alto del barrido.</td></tr>
<tr><td valign="top"><b>÷ its value at a chosen point</b></td><td>elija el elemento y luego haga clic en el gráfico (el puntero se convierte en una
cruz; <k>Esc</k> cancela): se usa el valor de barrido medido más cercano.  Vuelva a elegirlo para otro punto.</td></tr>
<tr><td valign="top"><b>÷ its value at a typed X value</b></td><td>elija el elemento y luego escriba el valor de barrido — un número en
la unidad del eje (400 en un eje en mV), o con su unidad (0.4 V): se usa exactamente ese valor; entre dos puntos medidos,
los espectros se interpolan linealmente.  Vuelva a elegirlo para otro valor.</td></tr>
<tr><td valign="top"><b>(dI/dV) ÷ (I/V)</b></td><td>con la corriente del mismo espectro y barrido — simple, o con
<b>el I/V ensanchado de Feenstra</b> (ΔV = 10 % del rango del barrido: sin divergencia en 0 V).  Sobre la propia corriente, dI/dV es
numérica, es decir d ln I / d ln V.</td></tr>
<tr><td valign="top"><b>I ÷ V</b>, <b>log₁₀|I|</b></td><td>para curvas I(V): la conductancia; la corriente en escala logarítmica.</td></tr>
</table>
<p>La normalización se muestra en la barra de procesamiento (p. ej. «each spectrum ÷ its value at Bias = 500 mV») y se copia y
se guarda con los datos.  Con un canal de lock-in, la conductancia normalizada está en unidades arbitrarias.</p>
<how>
<p><b>Datos usados</b>: cada espectro <i>y</i>(<i>x</i><sub>k</sub>) tras los pasos de procesamiento (y, para los elementos I/V, la
corriente <i>I</i>(<i>V</i><sub>k</sub>) del mismo espectro y dirección de barrido).  Cada espectro se divide por su
<b>propia</b> referencia:</p>
<table cellspacing="0" cellpadding="3">
<tr><td>÷ su media</td><td><i>y</i> / ⟨<i>y</i>⟩, la media sobre sus puntos con datos</td></tr>
<tr><td>÷ su máximo</td><td><i>y</i> / max<sub>k</sub> |<i>y</i><sub>k</sub>|</td></tr>
<tr><td>÷ su valor en los extremos del barrido</td><td><i>y</i> / (media de <i>y</i> sobre los <i>q</i> valores de barrido más bajos y los <i>q</i> más
altos), <i>q</i> = max(1, round(0.05 <i>n</i>))</td></tr>
<tr><td>÷ extremo izquierdo / extremo derecho</td><td><i>y</i> / <i>y</i>(<i>x</i><sub>min</sub>) o <i>y</i> / <i>y</i>(<i>x</i><sub>max</sub>) —
el primer punto con datos desde ese extremo</td></tr>
<tr><td>÷ en un punto elegido</td><td><i>y</i> / <i>y</i>(<i>x</i>*), con <i>x</i>* el valor de barrido medido más cercano al
clic</td></tr>
<tr><td>÷ en un valor de X escrito</td><td><i>y</i> / <i>y</i>(<i>x</i>*), con <i>x</i>* tal como se escribió; entre valores medidos
<i>x</i><sub>k</sub> &lt; <i>x</i>* &lt; <i>x</i><sub>k+1</sub>: <i>y</i>(<i>x</i>*) = <i>y</i><sub>k</sub> +
(<i>y</i><sub>k+1</sub> − <i>y</i><sub>k</sub>)(<i>x</i>* − <i>x</i><sub>k</sub>)/(<i>x</i><sub>k+1</sub> − <i>x</i><sub>k</sub>)</td></tr>
<tr><td>(dI/dV) ÷ (I/V)</td><td>(d<i>I</i>/d<i>V</i>)(<i>V</i>) · <i>V</i> / <i>I</i>(<i>V</i>) (sin valor en <i>V</i> = 0)</td></tr>
<tr><td>(dI/dV) ÷ (I/V) ensanchado</td><td>(d<i>I</i>/d<i>V</i>) / ⟨<i>I</i>/<i>V</i>⟩<sub>ΔV</sub> con
⟨<i>f</i>⟩<sub>ΔV</sub>(<i>V</i>) = Σ<sub>k</sub> <i>f</i>(<i>V</i><sub>k</sub>) exp(−|<i>V</i><sub>k</sub> − <i>V</i>|/Δ<i>V</i>) /
Σ<sub>k</sub> exp(−|<i>V</i><sub>k</sub> − <i>V</i>|/Δ<i>V</i>), Δ<i>V</i> = 0.1 (<i>V</i><sub>max</sub> − <i>V</i><sub>min</sub>)</td></tr>
<tr><td>I ÷ V</td><td><i>y</i><sub>k</sub> / <i>x</i><sub>k</sub> (S para A/V)</td></tr>
<tr><td>log₁₀|valor|</td><td>log₁₀ |<i>y</i><sub>k</sub>| (sin valor donde <i>y</i> = 0)</td></tr>
</table>
<p>Sobre la propia corriente, d<i>I</i>/d<i>V</i> es su derivada numérica ([[curves.processing]]), por lo que los elementos I/V dan
(d<i>I</i>/d<i>V</i>)/(<i>I</i>/<i>V</i>) = d ln <i>I</i> / d ln <i>V</i>.  El resultado es adimensional (a.u.).</p>
<p><b>¿Por qué normalizar?</b>  Un espectro se mide tras abrir el lazo de realimentación en un punto de consigna (V<sub>s</sub>, I<sub>s</sub>):
dI/dV(V) ∝ ρ<sub>s</sub>(eV)·T(V) / ∫₀<sup>eVs</sup> ρ<sub>s</sub> T dE — el factor que va delante cambia con el punto de consigna y
de un punto a otro.  Dividir por un valor del mismo espectro lo elimina.  <b>(dI/dV)/(I/V)</b> elimina además la mayor parte de la
dependencia exponencial de la transmisión T con el voltaje bias, aproximando la densidad de estados; el ensanchamiento de Feenstra sustituye
I/V por su promedio sobre ±ΔV para que el cociente no diverja donde I y V tienden a cero a la vez (en un gap).</p>
</how>
"""),
    'curves.sweeps': (
        '2c674be0ef',
        'Barridos de ida y de vuelta',
        'Los espectros barridos en ambos sentidos se dividen en canales de ida y de vuelta; elija uno o su promedio.',
        """
<p>Cuando un barrido va y vuelve (p. ej. 1 V → −1 V → 1 V), el programa lo divide en canales de <b>ida</b> y de
<b>vuelta</b> sobre un mismo eje de barrido creciente; los canales de vuelta escritos por separado en el archivo se emparejan con
su canal de ida.  Las ventanas de curvas representan el barrido de vuelta con línea discontinua.  Las ventanas de rejilla y de línea tienen una casilla <i>Sweep</i>:
ida, vuelta o el <b>promedio</b> de ambos (mostrado en la barra de procesamiento).</p>
<p>Un barrido de vuelta medido con otros puntos (p. ej. un retorno rápido de 89 en lugar de 493 puntos) se interpola sobre los
valores de ida; la pestaña Info lo indica.</p>
<how>
<p><b>Datos usados</b>: los valores del barrido <i>V</i><sub>k</sub> en el orden medido.  <b>Rampas</b>: las series de puntos en las que
<i>V</i> sigue creciendo (o decreciendo) en más de 10<sup>−9</sup> × el rango del barrido de un punto al siguiente; los puntos en los que
el barrido se detiene (estabilización) no pertenecen a ninguna rampa, un punto de retorno a ambas.  La primera rampa es el barrido de <b>ida</b>,
la siguiente rampa en sentido contrario el de <b>vuelta</b> (las repeticiones posteriores se ignoran).</p>
<p><b>Cálculo</b>: el eje del barrido pasa a ser los valores de la rampa de ida.  Los datos de vuelta se sitúan sobre ellos por
interpolación lineal, <i>y</i><sub>b</sub>(<i>V</i>) = <i>y</i><sub>b,l</sub> + (<i>V</i> − <i>V</i><sub>l</sub>)(<i>y</i><sub>b,l+1</sub> −
<i>y</i><sub>b,l</sub>)/(<i>V</i><sub>l+1</sub> − <i>V</i><sub>l</sub>) (exactamente los valores medidos cuando la rampa de vuelta
pasó por los mismos valores; sin valor fuera de su rango).  <b>Promedio</b>: ȳ(<i>V</i><sub>k</sub>) =
½ [<i>y</i><sub>f</sub>(<i>V</i><sub>k</sub>) + <i>y</i><sub>b</sub>(<i>V</i><sub>k</sub>)] (el que tiene valor donde el otro no
lo tiene).</p>
</how>
<tip>Una diferencia entre los barridos de ida y de vuelta (histéresis) significa que la unión cambió durante el espectro
(punta, adsorbato, carga) o una corriente capacitiva por un barrido rápido — compárelos antes de promediar.</tip>
"""),
    'curves.offset': (
        'f3d809b458',
        'Corrección automática del desplazamiento del voltaje bias',
        'Desplazar el eje del voltaje bias para que la corriente registrada cruce el cero en 0 V — hallado a partir de la propia corriente, también para rejillas y líneas completas.',
        """
<p>Un desplazamiento del voltaje bias (o del amplificador de corriente) mueve los espectros lateralmente: un gap deja de estar centrado en 0 V.
<b>Bias auto offset</b> (la casilla de la ventana; <m>Procesar ▸ Curvas ▸ Corrección automática del desplazamiento del voltaje bias</m>; el botón a la izquierda
de Calibración del lock-in en ambas barras de herramientas) desplaza el eje del voltaje bias para que la corriente pase por cero en 0 V.  Desactivado
al principio; se muestra para curvas frente a un voltaje con su corriente (en gris, con el motivo en su descripción emergente, cuando la corriente
nunca cruza el cero).</p>
<ul>
<li>El desplazamiento se resta del voltaje bias de <b>todos los canales</b> (dI/dV, corriente, todos los demás), antes de cualquier otro
procesamiento; el propio conjunto de datos no cambia.  La barra de procesamiento escribe p. ej. «Bias auto offsetted by +9.136 µV».</li>
<li>Las demás herramientas usan el voltaje bias corregido (gráfico, normalizaciones I/V, Medir, ajustes, Copiar datos, Fusionar curvas…); Guardar como ▸
Datos SPM procesados guarda las curvas frente al voltaje bias corregido (no se desplaza dos veces al volver a abrirlas).</li>
<li>Las <b>espectroscopías en línea, de puerta y en rejilla</b> también lo tienen: <b>un desplazamiento para todos los espectros</b> (el desplazamiento del instrumento es
el mismo para todos).</li>
</ul>
<how>
<p><b>Datos usados</b>: la corriente <i>I</i>(<i>V</i><sub>k</sub>) registrada con los espectros (de ida y de vuelta), con sus
puntos ordenados por <i>V</i>.</p>
<p><b>Una curva</b>: la corriente se suaviza con una media móvil sobre <i>w</i> = 2⌊<i>n</i>/200⌋ + 1 puntos (aproximadamente el 1 % de
ellos; tal como se midió por debajo de 200 puntos), para que el ruido alrededor de cero no cuente.  Cada cambio de signo entre los puntos
<i>k</i> y <i>k</i> + 1 da un cruce interpolado linealmente,</p>
<formula>V<sub>0</sub> = V<sub>k</sub> − I<sub>k</sub> (V<sub>k+1</sub> − V<sub>k</sub>) / (I<sub>k+1</sub> − I<sub>k</sub>)</formula>
<p>(un punto exactamente en 0 cuenta como cruce); varios cruces (ruido, o <i>I</i> ≈ 0 a lo largo de un gap) dan su
<b>mediana</b> — el centro del gap.  Ida y vuelta: <i>V</i><sub>off</sub> = ½ (<i>V</i><sub>0,f</sub> +
<i>V</i><sub>0,b</sub>), lo que también cancela los desplazamientos opuestos de una corriente capacitiva.  La corrección es
<i>V</i>′ = <i>V</i> − <i>V</i><sub>off</sub> sobre el eje del barrido.</p>
<p><b>El desplazamiento del amplificador de corriente</b>: cuando el archivo lo registra (una entrada de cabecera como «Current&gt;Offset (A)»), también se
considera el cero de la corriente <i>menos</i> ese desplazamiento, y de los dos ceros se toma el más cercano al voltaje bias respecto al cual
la dI/dV es especularmente simétrica (un desplazamiento ya restado de la corriente no se resta dos veces).  1 nA de desplazamiento a
una conductancia de 150 µS mueve el cero 7 µV (δ<i>V</i> = δ<i>I</i> / <i>G</i>).  El centro de simetría es el <i>c</i> que
minimiza</p>
<formula>Q(c) = ⟨ [ g(c + u) − g(c − u) ]² ⟩<sub>0 &lt; u ≤ U</sub></formula>
<p>(<i>g</i> = dI/dV interpolada linealmente, 200 valores de <i>u</i>, 401 centros de prueba alrededor de los dos ceros, refinados por una
parábola a través de los tres mejores); se conserva el cero más cercano a <i>c</i>, o el desplazamiento del archivo cuando <i>g</i> no es lo bastante simétrica
para decidir.</p>
<p><b>Rejillas y líneas</b>: el cero de la corriente de cada espectro como arriba, y luego la <b>mediana de esos ceros</b> para cada dirección
de barrido (unos pocos espectros muy desviados — un cambio de la punta, una corriente saturada — no la mueven como moverían una media), promediando la ida y la
vuelta.  Una rejilla de más de 2048 espectros usa 2048 de ellos repartidos uniformemente.</p>
</how>
"""),
    'curves.resistance': (
        '7ea2420fde',
        'Resistencia de túnel',
        'La resistencia y la conductancia de la unión en el punto de consigna, en ohmios, siemens y cuantos de conductancia.',
        """
<p>Marque <b>Resistencia de túnel</b> en una ventana de curvas frente a un voltaje cuyo punto de consigna se conoce: bajo la casilla,
la unión túnel en el <b>punto de consigna</b> — el voltaje bias y la corriente que mantenía el lazo de realimentación antes de abrirse para el
espectro:</p>
<formula>R = |V / I| &nbsp;&nbsp;&nbsp; G = 1 / R &nbsp;&nbsp;&nbsp; G / G₀ con G₀ = 2e²/h = 77.48 µS</formula>
<p>p. ej. «R = 5.5 kΩ, G = 181.8 µS (2.347 G₀), Setpoint: 1.1 mV, 200 nA».  El punto de consigna procede del archivo; si no lo hay,
el primer punto del barrido (donde la realimentación dejó la punta; la lectura lo indica).  Con Bias auto offset activado, el
voltaje bias y la corriente del punto de consigna menos los desplazamientos: «(offsets taken off)».</p>
<p>Solo una lectura: los datos, las copias y los archivos guardados no cambian.  Se conserva con Copiar / Pegar, Duplicar y las sesiones.</p>
<how>
<p><b>Datos usados</b>: el voltaje bias del punto de consigna <i>V</i><sub>s</sub> y la corriente <i>I</i><sub>s</sub> (del archivo, o el primer
punto del barrido), y con Bias auto offset los desplazamientos <i>V</i><sub>0</sub>, <i>I</i><sub>0</sub> de
[[curves.offset]].  <b>Cálculo</b>:</p>
<formula>R = | (V<sub>s</sub> − V<sub>0</sub>) / (I<sub>s</sub> − I<sub>0</sub>) |, &nbsp;&nbsp; G = 1/R, &nbsp;&nbsp; G/G<sub>0</sub>
con G<sub>0</sub> = 2e²/h = 7.748091729 × 10<sup>−5</sup> S</formula>
<p>(con un desplazamiento de corriente, una corriente de consigna dada como magnitud toma el signo del voltaje bias, tal como se mide).</p>
</how>
<tip>Una G cercana a G₀ significa que la punta está cerca del contacto (un contacto de un solo átomo conduce aproximadamente un G₀); los espectros lejos del
contacto suelen tomarse con G ≪ G₀.</tip>
"""),
    'curves.lockin': (
        'e7aa75bda0',
        'Calibración del lock-in (siemens)',
        'Recalibrar la señal dI/dV del lock-in como conductancia en siemens: ajustada a la corriente, a partir del punto de consigna, a partir de la configuración del lock-in, o un factor.',
        """
<p>Un amplificador lock-in da dI/dV en voltios o en unidades arbitrarias.  <b>Calibración del lock-in (S)</b> la convierte en una
conductancia en <b>siemens</b>, G = factor × señal + desplazamiento.  La casilla de la ventana la activa y la desactiva; al marcarla
se abre su configuración en una ventana propia — también <m>Procesar ▸ Calibración del lock-in</m> (una onda sinusoidal convertida en «S», en
ambas barras de herramientas, pulsado mientras la calibración está activa).  Se aplica a ventanas de curvas, imágenes, rejillas y líneas con un canal lock-in / dI/dV («Lock-in X»,
«LI Demod 1 X», «dI/dV»…; los segundos armónicos quedan fuera).</p>
<h3>Métodos</h3>
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><b>Integral fitted to the current</b> (recomendado)</td><td>I(V) = c + m·∫señal dV (+ y₀·V), una constante
por espectro.  Integrar promedia el ruido del lock-in, mientras que derivar la corriente amplificaría el ruido de la
corriente.</td></tr>
<tr><td valign="top"><b>Fitted to the current's derivative</b></td><td>la pendiente de la corriente sobre unos pocos puntos (11 al principio) =
m·señal (+ y₀).</td></tr>
<tr><td valign="top"><b>Setpoint conductance</b></td><td>la señal en el voltaje bias del punto de consigna tomada como |I<sub>set</sub>/V<sub>set</sub>|
(óhmica en el punto de consigna), con todos los voltajes bias escalados por igual; en un mapa, su media.</td></tr>
<tr><td valign="top"><b>Lock-in settings</b></td><td>G = I₁ / V<sub>mod</sub> con ambas como amplitudes — I₁ la señal en A, o
la salida en V × sensibilidad / salida a fondo de escala ÷ 10<sup>ganancia</sup> V/A; la modulación como RMS, amplitud o
pico a pico.</td></tr>
<tr><td valign="top"><b>Factor and offset</b></td><td>escritos; <i>Usar la última calibración</i> toma la hallada por última vez (p. ej. sobre
espectros, para un mapa medido con la misma configuración del lock-in).</td></tr>
</table>
<p>Ambos ajustes: <i>Fit range</i> (vacío: todos los puntos) y <i>Ajustar también el desplazamiento del lock-in</i>.  Se ajusta el espectro
promedio de una rejilla o de una línea.  Solo se muestran los campos del método elegido; los valores se escriben con sus unidades (700 µV, 100 pA;
u por µ).  El punto de consigna, la modulación y la ganancia se rellenan a partir del archivo cuando este los da.  La ventana muestra la
calibración hallada (su fórmula, R², y como comprobación |I/V| en el punto de consigna junto a la dI/dV calibrada allí), en rojo cuando
no se pudo hallar ninguna.  Los datos siguen cada cambio; <i>Aceptar</i> la conserva, <i>Cancelar</i> vuelve atrás.  La ventana no
bloquea las demás.</p>
<note>Sobre un mapa (un voltaje bias, un valor por píxel) no es posible ningún ajuste: calibre espectros o una rejilla medidos con la misma
configuración del lock-in, y luego en el mapa use <i>Factor and offset ▸ Usar la última calibración</i>.</note>
<p>Las demás herramientas trabajan entonces sobre la señal en S (normalizar, derivada en S/V, ajustes, promedios, perfiles, FFT, copias, Guardar
como).  La calibración es el primer paso de la barra de procesamiento y se conserva con la ventana.</p>
<how>
<p><b>Datos usados</b>: la señal del lock-in <i>L</i>(<i>V</i><sub>k</sub>) tal como se registró y, para los ajustes, la corriente
<i>I</i>(<i>V</i><sub>k</sub>) registrada con ella, con los puntos ordenados por <i>V</i> y dentro del <i>Fit range</i>; para una rejilla o una
línea, su espectro promedio.  La calibración es <i>G</i> = <i>m</i>·<i>L</i> + <i>y</i><sub>0</sub> (S); <i>y</i><sub>0</sub> = 0
salvo con <i>Ajustar también el desplazamiento del lock-in</i>.</p>
<p><b>Integral ajustada a la corriente</b>.  La señal se integra por trapecios, <i>J</i><sub>k</sub> = Σ<sub>l&lt;k</sub>
½(<i>L</i><sub>l</sub> + <i>L</i><sub>l+1</sub>)(<i>V</i><sub>l+1</sub> − <i>V</i><sub>l</sub>), y el modelo</p>
<formula>I(V) = c<sub>s</sub> + y<sub>0</sub> V + m J(V)</formula>
<p>(una constante <i>c</i><sub>s</sub> por espectro) se ajusta por mínimos cuadrados lineales.  Tomar <i>V</i>, <i>J</i>, <i>I</i>
de cada espectro respecto a sus medias (indicado con ′) elimina las <i>c</i><sub>s</sub>, y con las sumas
<i>S</i><sub>JJ</sub> = Σ<i>J</i>′², <i>S</i><sub>JV</sub> = Σ<i>J</i>′<i>V</i>′, <i>S</i><sub>VV</sub> = Σ<i>V</i>′²,
<i>S</i><sub>IJ</sub> = Σ<i>I</i>′<i>J</i>′, <i>S</i><sub>IV</sub> = Σ<i>I</i>′<i>V</i>′ sobre todos los espectros:</p>
<formula>m = (S<sub>IJ</sub> S<sub>VV</sub> − S<sub>IV</sub> S<sub>JV</sub>) / (S<sub>JJ</sub> S<sub>VV</sub> − S<sub>JV</sub>²),
&nbsp;&nbsp; y<sub>0</sub> = (S<sub>IV</sub> S<sub>JJ</sub> − S<sub>IJ</sub> S<sub>JV</sub>) / (S<sub>JJ</sub> S<sub>VV</sub> −
S<sub>JV</sub>²)</formula>
<p>o, sin el desplazamiento, <i>m</i> = <i>S</i><sub>IJ</sub> / <i>S</i><sub>JJ</sub>.  R² = 1 − Σ(residuo²) / Σ<i>I</i>′².</p>
<p><b>Ajustada a la derivada de la corriente</b>: <i>D</i><sub>k</sub> = d<i>I</i>/d<i>V</i> por la derivada de intervalo sobre
<i>p</i> puntos ([[curves.processing]]), y luego la recta <i>D</i> = <i>m L</i> + <i>y</i><sub>0</sub> por mínimos cuadrados
sobre los <i>N</i> puntos: <i>m</i> = (<i>N</i>Σ<i>DL</i> − Σ<i>L</i>Σ<i>D</i>)/(<i>N</i>Σ<i>L</i>² − (Σ<i>L</i>)²),
<i>y</i><sub>0</sub> = (Σ<i>D</i> − <i>m</i>Σ<i>L</i>)/<i>N</i> (sin desplazamiento <i>m</i> = Σ<i>DL</i>/Σ<i>L</i>²).</p>
<p><b>Conductancia del punto de consigna</b>: <i>m</i> = |<i>I</i><sub>s</sub>/<i>V</i><sub>s</sub>| / <i>L</i>(<i>V</i><sub>s</sub>), con la señal
en el voltaje bias del punto de consigna interpolada linealmente (promediada sobre los espectros; en un mapa, su media), <i>y</i><sub>0</sub> = 0.</p>
<p><b>Configuración del lock-in</b>: <i>G</i> = <i>I</i><sub>1</sub> / <i>V</i><sub>mod</sub>, ambas como amplitudes (de 0 a pico: un valor RMS
× √2, uno pico a pico ÷ 2).  Una señal en voltios da <i>I</i><sub>1</sub> = <i>L</i> × sensibilidad / salida a fondo de escala ÷
10<sup>ganancia</sup> (V/A del amplificador de corriente), de modo que <i>m</i> = sensibilidad / (fondo de escala · 10<sup>ganancia</sup> · <i>V</i><sub>mod</sub>).</p>
</how>
"""),
    'curves.localize': (
        '126bf95fb1',
        'Localizar adquisición',
        'Dónde se midieron los espectros, una línea o una rejilla, dibujado sobre una imagen de la muestra.',
        """
<p><m>Procesar ▸ Localizar adquisición</m> (en la barra de herramientas de curvas y en el grupo de rejilla de la barra de herramientas de imagen; ventanas de
curvas, rejillas y líneas) dibuja sobre una imagen dónde se midieron los datos.  Una ventana enumera las ventanas de imagen abiertas, cada una
con una pequeña imagen e indicando si muestra toda la adquisición, una parte o nada de ella; al principio se elige la mejor (la imagen
que nombra el archivo, o si no la imagen más pequeña que la muestra entera).</p>
<ul>
<li><b>Curvas</b>: una <b>cruz cian</b> en cada lugar, con su nombre (varias para curvas fusionadas o puntos de una rejilla).</li>
<li><b>Una espectroscopía en línea</b>: su línea dibujada como un <b>perfil discontinuo</b> de la imagen — editable como cualquier perfil — con el
perfil de la imagen a lo largo de ella.  Una <b>cruz</b> (×, del color del cursor) sobre la línea y sobre el perfil muestra dónde
se midió el corte de espectro de la ventana de la línea, y sigue al cursor cuando lo arrastra (con <i>Multiple spectrum
cuts</i>, una por cada corte; oculta con los cursores).</li>
<li><b>Una rejilla</b>: un <b>recuadro discontinuo</b> alrededor de su área, girado con su marco: arrastre su borde para moverlo, una esquina para
redimensionarlo, el asa redonda para girarlo.</li>
<li>Clic derecho en una cruz o un recuadro: eliminarlo (un recuadro: también <i>Volver a donde se midió la rejilla</i>).  Clic derecho en un recuadro o una línea:
<i>Show the measured points</i> (un punto cian en cada espectro).  <k>Delete</k> elimina la marca bajo el ratón o la elegida
por última vez.</li>
<li>Las marcas abandonan la imagen cuando se cierra su ventana.  Edición ▸ Copiar las copia con la imagen (sin nombres ni
asas).</li>
</ul>
<how>
<p>Los lugares proceden de los archivos: la posición de la punta registrada con cada espectro, el marco (desplazamiento, tamaño, ángulo) de cada
escaneo y de cada rejilla.  Las posiciones se comparan sobre la muestra en unidades físicas, con los ángulos de escaneo en sentido antihorario.  Un punto
(<i>x</i>, <i>y</i>) de la muestra se sitúa sobre una imagen de tamaño <i>W</i> × <i>H</i>, centro (<i>x</i><sub>c</sub>,
<i>y</i><sub>c</sub>) y ángulo de escaneo θ en las fracciones de su marco (desde sus bordes izquierdo e inferior)</p>
<formula>f<sub>x</sub> = [ (x − x<sub>c</sub>) cos θ + (y − y<sub>c</sub>) sin θ ] / W + ½, &nbsp;&nbsp; f<sub>y</sub> = [ −(x −
x<sub>c</sub>) sin θ + (y − y<sub>c</sub>) cos θ ] / H + ½</formula>
<p>(dentro de la imagen cuando ambas están entre 0 y 1).  Para las curvas que</p>
guardan solo su posición relativa al centro del escaneo en el que se tomaron, la cruz se sitúa a partir del centro de la
imagen elegida — elija la imagen de ese escaneo.</p>
</how>
<p>El <i>Buscar</i> del explorador de datos dibuja las mismas marcas sobre las vistas previas ([[files.browser]]).</p>
"""),
}
