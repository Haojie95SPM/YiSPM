# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Spanish (Español): the pages of :mod:`yispm.gui.manual.adv_fitting`.
Each page: (the fingerprint of the English page, title, summary, body) — see
:mod:`yispm.gui.manual.translation`."""

PAGES = {
    'advanced.linear': (
        'bfbaf06307',
        'Ajuste lineal y polinómico',
        'Una recta o un polinomio ajustados a un rango de una curva, con pesos, coeficientes fijos, errores, estadísticas, ANOVA, residuos y bandas.',
        """
<p><m>Procesamiento avanzado ▸ Ajuste ▸ Ajuste lineal</m> / <m>Ajuste polinómico</m> (ventanas de curvas) abre una ventana junto a la
ventana de curvas; permanece abierta y cada cambio se vuelve a ajustar de inmediato (<i>Actualización automática</i>; desactivada: el
botón <i>Ajuste</i>).</p>
<h3>Entrada</h3>
<ul>
<li>La curva, tal como se representa (con el procesamiento y la normalización de la ventana).  El <b>rango ajustado</b> es una <b>banda azul</b>
en el gráfico: arrástrela o arrastre sus bordes, escriba <i>Desde</i> / <i>Hasta</i>, o use <i>Curva completa</i> / <i>Vista ampliada</i>.</li>
<li><i>Excluir un rango del ajuste</i> añade una <b>banda roja</b> cuyos puntos no se ajustan (p. ej. el gap y los picos de coherencia de un
superconductor, para ajustar el fondo que los rodea; <i>Simétrico respecto a 0</i>).</li>
</ul>
<h3>Control del ajuste</h3>
<ul>
<li>El <b>orden</b> del polinomio (1–9); <i>Buscar el mejor orden</i> los ajusta todos a los mismos puntos y toma el BIC más bajo
(la comparación — RSS, χ² reducido, R² ajustado, AIC, BIC, prueba F de cada orden frente al anterior — en <i>Comparar órdenes</i>).</li>
<li>Cualquier coeficiente <b>fijo</b> en un valor (p. ej. ordenada en el origen = 0: una recta por el origen).</li>
<li><i>Errores como peso</i>: ninguno, estadístico (w = 1/|y|), instrumental (w = 1/σ², σ otra curva del gráfico) o un peso
directo; <i>Escalar errores con √(χ² reducido)</i>; el nivel de confianza (95 %); <i>Ajuste aparente</i> en los ejes log10
mostrados (una recta en ejes log–log: una ley de potencias).</li>
</ul>
<h3>Resultados</h3>
<p>La fórmula, escrita como en un artículo; la ecuación; los <i>Parámetros</i> (valor, error estándar, valor t, Prob&gt;|t|,
LCL, UCL, unidad — y la intersección con el eje X de una recta, el vértice de una parábola); <i>Estadísticas</i>; <i>ANOVA</i>; la
matriz de <i>Covarianza</i> / correlación; <i>Residuos</i> (regulares, estandarizados, estudentizados, estudentizados eliminados — frente
a X, al valor ajustado, al orden, o como histograma); <i>Buscar X/Y</i> (la X en la que el ajuste alcanza una Y; la Y en una X con sus
límites de confianza).  En el gráfico: la curva ajustada, la <b>banda de confianza</b> y la <b>banda de predicción</b>.  Cómo
leerlas: [[advanced.fit-results]].</p>
<p><i>Copiar informe</i> (una tabla para una hoja de cálculo); <i>Crear ventana</i>: los puntos con el ajuste y las bandas, o (flecha) los
residuos, <b>datos − ajuste</b> o <b>datos ÷ ajuste</b> sobre toda la curva (un fondo restado o eliminado por división), o
<i>Ajustar todas las curvas representadas</i> (una tabla de los parámetros de cada curva).</p>
<how>
<p><b>Datos usados</b>: los <i>n</i> puntos (<i>x</i><sub>i</sub>, <i>y</i><sub>i</sub>) de la curva tal como se representa (incluidos el procesamiento y la
normalización) dentro de la banda azul y fuera de la roja, con datos; con <i>Ajuste aparente</i>, (log₁₀ <i>x</i>,
log₁₀ <i>y</i>) de los ejes mostrados.  <b>Pesos</b> <i>w</i><sub>i</sub>: 1 (ninguno), 1/|<i>y</i><sub>i</sub>| (estadístico),
1/σ<sub>i</sub>² (instrumental, σ otra curva) o los valores de otra curva (directo); los puntos con un peso que no es
positivo se excluyen.</p>
<p><b>Modelo</b>: el polinomio de orden <i>m</i></p>
<formula>f(x) = a<sub>0</sub> + a<sub>1</sub>x + a<sub>2</sub>x² + … + a<sub>m</sub>x<sup>m</sup> &nbsp;&nbsp; (m = 1: la
recta)</formula>
<p>(calculado internamente en la variable centrada y escalada <i>t</i> = (<i>x</i> − <i>x</i><sub>c</sub>)/<i>s</i> para mayor precisión,
y reconvertido a los coeficientes de <i>x</i>).  Con la matriz de diseño <i>A</i><sub>ik</sub> = <i>x</i><sub>i</sub><sup>k</sup>
(solo los coeficientes libres; los fijos pasados al lado izquierdo) y <i>W</i> = diag(<i>w</i><sub>i</sub>), la solución de
<b>mínimos cuadrados lineales ponderados</b> — directa, sin iteraciones ni valores iniciales — es</p>
<formula>â = (AᵀWA)<sup>−1</sup> AᵀW y, &nbsp;&nbsp; minimizando χ² = RSS = Σ w<sub>i</sub> (y<sub>i</sub> − f(x<sub>i</sub>))²</formula>
<p><b>Errores</b>: Cov(â) = <i>s</i>² (<i>A</i>ᵀ<i>WA</i>)<sup>−1</sup>, <i>s</i>² = RSS/(<i>n</i> − <i>p</i>) (el χ² reducido) cuando
<i>Escalar errores con √(χ² reducido)</i> está marcado, y 1 en caso contrario; σ<sub>k</sub> = √Cov<sub>kk</sub>.  Con ν = <i>n</i> − <i>p</i>
grados de libertad (<i>p</i> coeficientes libres) y <i>T</i><sub>ν</sub> la distribución de Student:</p>
<formula>t<sub>k</sub> = â<sub>k</sub> / σ<sub>k</sub>, &nbsp;&nbsp; Prob&gt;|t| = 2 [1 − T<sub>ν</sub>(|t<sub>k</sub>|)], &nbsp;&nbsp;
LCL, UCL = â<sub>k</sub> ∓ t<sub>crit</sub> σ<sub>k</sub>, &nbsp; t<sub>crit</sub> = T<sub>ν</sub><sup>−1</sup>(½ + nivel/2)</formula>
<p><b>Bandas</b> en <i>x</i>, con <b>r</b>(<i>x</i>) = (1, <i>x</i>, …, <i>x</i><sup>m</sup>) de los términos libres:</p>
<formula>confianza: f(x) ± t<sub>crit</sub> · se(x), &nbsp;&nbsp; se(x)² = <b>r</b>ᵀ Cov <b>r</b> &nbsp;&nbsp;&nbsp; predicción:
f(x) ± t<sub>crit</sub> · √( se(x)² + s² ⟨1/w⟩ )</formula>
<p><b>Intersección con el eje X</b> de una recta: −<i>a</i><sub>0</sub>/<i>a</i><sub>1</sub>; <b>vértice</b> de una parábola:
−<i>a</i><sub>1</sub>/(2<i>a</i><sub>2</sub>); sus errores, por propagación de errores con la covarianza.  <b>Buscar el mejor orden</b>:
órdenes 1 … 9 ajustados a los mismos puntos, se conserva el BIC más bajo (véase [[advanced.fit-results]]).  <b>datos − ajuste</b>, <b>datos ÷
ajuste</b>: <i>y</i> − <i>f</i>(<i>x</i>), <i>y</i> / <i>f</i>(<i>x</i>) en cada punto de la curva.</p>
</how>
<example title="Un fondo sin el gap">
<p>Ajuste polinómico, orden 3, rango ±10 mV, <i>Excluir un rango</i> ±2 mV (Simétrico respecto a 0): el fondo del estado normal
bajo un gap.  <i>Crear ventana ▸ datos ÷ ajuste</i>: el gap normalizado a un fondo plano de 1.</p>
</example>
"""),
    'advanced.nonlinear': (
        'e0896ab3a6',
        'Ajuste no lineal de curvas',
        'Una función — exponenciales, picos, sigmoides, leyes de potencias, seno… — ajustada con el algoritmo de Levenberg–Marquardt, con valores iniciales obtenidos de los datos.',
        """
<p><m>Procesamiento avanzado ▸ Ajuste ▸ Ajuste no lineal de curvas</m> (ventanas de curvas): una ventana junto a la ventana de curvas con las
bandas de rango, la ponderación, la curva ajustada y las bandas, los residuos, <i>Buscar X/Y</i>, <i>Copiar informe</i> y <i>Crear ventana</i> del
ajuste lineal.</p>
<h3>Elegir la función</h3>
<p><i>Configuración ▸ Selección de función</i>: la categoría (<i>Funciones básicas</i>: las 25 — Allometric1, Beta, Boltzmann, dHyperbl,
ExpAssoc, ExpDec1–3, ExpGrow1–2, Gauss, GaussAmp, Hyperbl, LJForce, LJPotential, Logistic, LogNormal, Lorentz, MorseForce,
MorsePotential, Poisson, Pulse, Rational0, Sine, Voigt; o un grupo: exponenciales, funciones de pico, crecimiento / sigmoidales,
fuerzas interatómicas…) y la función, con su descripción, su fórmula (tal como se escribe y tal como se imprime) y una curva de ejemplo.  Al elegirla se obtienen <b>valores iniciales</b> a partir de los puntos del rango;
su curva se dibuja <b>discontinua</b> en el gráfico.</p>
<h3>Ajuste</h3>
<ul>
<li><i>Parámetros</i>: cada valor (el valor inicial — obtenido con <i>Inicializar</i> o escrito — y luego el ajustado),
<b>Fijo</b>, el error y la dependencia.  <i>Límites</i>: límites inferior y superior (&lt; o ≤; vacío: ninguno).  <i>Código</i>:
cómo se calculan la función y sus valores iniciales.</li>
<li><i>Control del ajuste</i>: pesos, errores escalados con √(χ² reducido), el nivel de confianza, el número máximo de iteraciones (400) y la
<b>tolerancia</b> (1e-9).</li>
<li><i>Inicializar</i>, <i>1 Iteración</i>, <i>Ajustar hasta converger</i>; la línea de mensajes indica si el ajuste ha convergido.</li>
</ul>
<p>Resultados: los parámetros con errores, t, Prob&gt;|t|, límites y dependencia; <b>parámetros derivados</b> con sus errores
(FWHM y altura de Gauss / Lorentz / Voigt, sigma, área, tasas y semividas de decaimientos, periodo del seno…); las
estadísticas, el ANOVA, la covarianza y los mensajes.  <i>Ajustar todas las curvas representadas</i> obtiene valores iniciales para cada curva.</p>
<h3>Las funciones</h3>
<table cellspacing="0" cellpadding="3">
<tr><th align="left">Función</th><th align="left">Fórmula</th></tr>
<tr><td>Allometric1</td><td><i>y</i> = <i>a</i>·<i>x</i><sup>b</sup></td></tr>
<tr><td>Beta</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i>·[1 + (<i>w</i><sub>2</sub> + <i>w</i><sub>3</sub> − 2)/(<i>w</i><sub>2</sub> −
1)·(<i>x</i> − <i>x</i><sub>c</sub>)/<i>w</i><sub>1</sub>]<sup>w2 − 1</sup>·[1 − (<i>w</i><sub>2</sub> + <i>w</i><sub>3</sub> −
2)/(<i>w</i><sub>3</sub> − 1)·(<i>x</i> − <i>x</i><sub>c</sub>)/<i>w</i><sub>1</sub>]<sup>w3 − 1</sup></td></tr>
<tr><td>Boltzmann</td><td><i>y</i> = <i>A</i><sub>2</sub> + (<i>A</i><sub>1</sub> − <i>A</i><sub>2</sub>) / (1 + exp((<i>x</i> −
<i>x</i><sub>0</sub>)/<i>dx</i>))</td></tr>
<tr><td>dHyperbl</td><td><i>y</i> = <i>P</i><sub>1</sub><i>x</i>/(<i>P</i><sub>2</sub> + <i>x</i>) + <i>P</i><sub>3</sub><i>x</i>/(<i>P</i><sub>4</sub>
+ <i>x</i>) + <i>P</i><sub>5</sub><i>x</i></td></tr>
<tr><td>ExpAssoc</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i><sub>1</sub>(1 − e<sup>−x/t1</sup>) + <i>A</i><sub>2</sub>(1 −
e<sup>−x/t2</sup>)</td></tr>
<tr><td>ExpDec1, 2, 3</td><td><i>y</i> = <i>y</i><sub>0</sub> + Σ<sub>k</sub> <i>A</i><sub>k</sub> e<sup>−x/tk</sup> (1, 2 o 3 términos);
derivados: tasa <i>k</i><sub>k</sub> = 1/<i>t</i><sub>k</sub>, semivida <i>t</i><sub>k</sub> ln 2</td></tr>
<tr><td>ExpGrow1, 2</td><td><i>y</i> = <i>y</i><sub>0</sub> + Σ<sub>k</sub> <i>A</i><sub>k</sub> e<sup>(x − x0)/tk</sup>; tiempo de
duplicación <i>t</i><sub>k</sub> ln 2</td></tr>
<tr><td>Gauss</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i>/(<i>w</i>√(π/2)) · exp(−2(<i>x</i> − <i>x</i><sub>c</sub>)²/<i>w</i>²) —
área <i>A</i>, σ = <i>w</i>/2, FWHM = <i>w</i>√(2 ln 2)</td></tr>
<tr><td>GaussAmp</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i> exp(−(<i>x</i> − <i>x</i><sub>c</sub>)²/(2<i>w</i>²)) — FWHM =
2<i>w</i>√(2 ln 2), área = <i>A w</i>√(2π)</td></tr>
<tr><td>Hyperbl</td><td><i>y</i> = <i>P</i><sub>1</sub><i>x</i>/(<i>P</i><sub>2</sub> + <i>x</i>)</td></tr>
<tr><td>LJForce</td><td><i>y</i> = (12<i>E</i>/<i>d</i>)·[(<i>d</i><sub>e</sub>/<i>d</i>)<sup>12</sup> − (<i>d</i><sub>e</sub>/<i>d</i>)<sup>6</sup>],
<i>d</i> = <i>x</i> − <i>z</i><sub>0</sub></td></tr>
<tr><td>LJPotential</td><td><i>y</i> = <i>E</i>·[(<i>d</i><sub>e</sub>/<i>d</i>)<sup>12</sup> − 2(<i>d</i><sub>e</sub>/<i>d</i>)<sup>6</sup>],
<i>d</i> = <i>x</i> − <i>z</i><sub>0</sub></td></tr>
<tr><td>Logistic</td><td><i>y</i> = <i>A</i><sub>2</sub> + (<i>A</i><sub>1</sub> − <i>A</i><sub>2</sub>) / (1 + (<i>x</i>/<i>x</i><sub>0</sub>)<sup>p</sup>)</td></tr>
<tr><td>LogNormal</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i>/(√(2π) <i>w x</i>) · exp(−[ln(<i>x</i>/<i>x</i><sub>c</sub>)]²/(2<i>w</i>²))</td></tr>
<tr><td>Lorentz</td><td><i>y</i> = <i>y</i><sub>0</sub> + (2<i>A</i>/π) · <i>w</i> / (4(<i>x</i> − <i>x</i><sub>c</sub>)² + <i>w</i>²) — área
<i>A</i>, FWHM <i>w</i>, altura 2<i>A</i>/(π<i>w</i>)</td></tr>
<tr><td>MorseForce</td><td><i>y</i> = −(2<i>E</i>/λ)·[e<sup>−(x − ze)/λ</sup> − e<sup>−2(x − ze)/λ</sup>]</td></tr>
<tr><td>MorsePotential</td><td><i>y</i> = <i>E</i>·[(1 − e<sup>−(x − ze)/λ</sup>)² − 1]</td></tr>
<tr><td>Poisson</td><td><i>y</i> = <i>y</i><sub>0</sub> + e<sup>−r</sup> <i>r</i><sup>x</sup> / <i>x</i>!</td></tr>
<tr><td>Pulse</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i>(1 − e<sup>−(x − x0)/t1</sup>)<sup>P</sup> e<sup>−(x − x0)/t2</sup>
(<i>y</i> = <i>y</i><sub>0</sub> para <i>x</i> &lt; <i>x</i><sub>0</sub>)</td></tr>
<tr><td>Rational0</td><td><i>y</i> = (<i>b</i> + <i>c x</i>) / (1 + <i>a x</i>)</td></tr>
<tr><td>Sine</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i> sin(π(<i>x</i> − <i>x</i><sub>c</sub>)/<i>w</i>) — periodo 2<i>w</i></td></tr>
<tr><td>Voigt</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i> (2 ln 2/π<sup>3/2</sup>)(<i>w</i><sub>L</sub>/<i>w</i><sub>G</sub>²) ∫ e<sup>−t²</sup> /
[(√ln 2 · <i>w</i><sub>L</sub>/<i>w</i><sub>G</sub>)² + (√(4 ln 2)(<i>x</i> − <i>x</i><sub>c</sub>)/<i>w</i><sub>G</sub> − <i>t</i>)²] d<i>t</i> — una
gaussiana (FWHM <i>w</i><sub>G</sub>) convolucionada con una lorentziana (FWHM <i>w</i><sub>L</sub>); FWHM ≈ 0.5346 <i>w</i><sub>L</sub> +
√(0.2166 <i>w</i><sub>L</sub>² + <i>w</i><sub>G</sub>²)</td></tr>
</table>
<how>
<p><b>Datos usados</b>: los puntos del rango como en el ajuste lineal ([[advanced.linear]]), con sus pesos
<i>w</i><sub>i</sub>.</p>
<p><b>Levenberg–Marquardt</b>: los parámetros <b>p</b> minimizan χ² = Σ <i>w</i><sub>i</sub> (<i>y</i><sub>i</sub> −
<i>f</i>(<i>x</i><sub>i</sub>; <b>p</b>))².  En cada iteración, con los residuos ponderados <i>r</i><sub>i</sub> =
√<i>w</i><sub>i</sub> (<i>y</i><sub>i</sub> − <i>f</i>(<i>x</i><sub>i</sub>)) y el jacobiano ponderado <i>J</i><sub>ij</sub> =
√<i>w</i><sub>i</sub> ∂<i>f</i>(<i>x</i><sub>i</sub>)/∂<i>p</i><sub>j</sub> (diferencias centrales, unilaterales en un límite), con sus columnas
escaladas a longitud unitaria (<i>J̃</i> = <i>J</i> <i>D</i><sup>−1</sup>, <i>D</i> = diag(|<i>J</i><sub>·j</sub>|)), el paso δ resuelve</p>
<formula>( J̃ᵀJ̃ + λ I ) D δ = J̃ᵀ r</formula>
<p>λ empieza en 10<sup>−3</sup>.  El <b>p</b> + δ de prueba (mantenido dentro de los límites) se acepta si no aumenta χ², y
λ se divide entre 10; en caso contrario λ se multiplica por 10 y el paso se resuelve de nuevo (λ pequeño: un paso de Gauss–Newton, rápido cerca del
mínimo; λ grande: un paso corto de descenso por gradiente, seguro lejos de él).  <b>Convergencia</b>: (χ²<sub>anterior</sub> −
χ²<sub>nuevo</sub>)/χ²<sub>nuevo</sub> &lt; <i>tolerancia</i> (10<sup>−9</sup>), o ningún paso reduce ya χ²; si no, se detiene tras el
número máximo de iteraciones (400).</p>
<p><b>Errores</b>: a partir del jacobiano en el mínimo, Cov = <i>s</i>² (<i>J</i>ᵀ<i>J</i>)<sup>−1</sup> (calculada mediante una descomposición en valores
singulares de <i>J̃</i>; <i>s</i>² = χ² reducido cuando se escala); las direcciones que los datos no determinan (valores singulares ≈ 0)
dejan desconocidos los errores de esos parámetros.  <b>Dependencia</b> de <i>p</i><sub>j</sub>: 1 − 1/[(<i>J̃</i>ᵀ<i>J̃</i>)<sup>−1</sup>]<sub>jj</sub>
(= 1 − 1/VIF).  <b>Parámetros derivados</b> <i>g</i>(<b>p</b>): σ<sub>g</sub>² = ∇<i>g</i>ᵀ Cov ∇<i>g</i>.  t, Prob&gt;|t|, límites
y bandas como en el ajuste lineal, con <b>r</b>(<i>x</i>) = ∂<i>f</i>(<i>x</i>)/∂<b>p</b>.</p>
<p>Un ajuste no lineal encuentra el mínimo <b>más próximo a sus valores iniciales</b>: unos buenos valores iniciales son importantes, de ahí las estimaciones
a partir de los datos (la cima de un pico y su anchura a media altura, las constantes de tiempo de las exponenciales a partir de una búsqueda en una rejilla,
la frecuencia de un seno…).</p>
</how>
<tip>Si el ajuste no converge: fije un parámetro que conozca, reduzca el rango, añada límites o vuelva a Inicializar.  Una
dependencia cercana a 1 significa que los datos no pueden distinguir ese parámetro de los demás: fije uno de ellos.</tip>
"""),
    'advanced.force-distance': (
        '24351720f9',
        'Ajuste de curvas fuerza-distancia',
        'Ajustar un modelo de la fuerza punta–muestra a una curva fuerza–distancia: atracción de van der Waals y electrostática, o mecánica de contacto (Hertz, Sneddon, DMT, películas) — constante de Hamaker, módulo de Young, punto de contacto.',
        """
<p><m>Procesamiento avanzado ▸ Ajuste ▸ Ajuste de curvas fuerza-distancia</m> abre la ventana del [[advanced.nonlinear]] con los
modelos de curvas fuerza–distancia en lugar de las funciones básicas: la misma banda de rango sobre el gráfico, Parámetros (fijos o
libres), Límites, iteraciones, errores, parámetros derivados, residuos y <i>Crear ventana</i>.  Su configuración se guarda aparte.</p>
<ul>
<li><b>Sin contacto</b> (la atracción a través de una separación <i>D</i> = <i>x</i> − <i>x</i><sub>0</sub>; <i>x</i><sub>0</sub>: donde
las superficies se tocarían; los puntos con <i>D</i> ≤ 0 no tienen valor): van der Waals de una esfera (cerca, y a cualquier distancia),
un cono, una pirámide de cuatro caras, un cilindro de extremo plano (constante de Hamaker <i>H</i>), y la atracción electrostática de una
esfera a un voltaje <i>V</i>.  Cada uno con una línea base <i>y</i><sub>0</sub>.</li>
<li><b>Contacto</b> (una indentación δ = <i>x</i><sub>0</sub> − <i>x</i> &gt; 0; <i>x</i><sub>0</sub>: el punto de contacto,
contacto hacia <i>x</i> <b>menores</b>; antes de él <i>y</i> = <i>y</i><sub>0</sub>): Hertz (esfera), Sneddon (cono), una
pirámide de cuatro caras, un punzón plano, DMT (Hertz con adhesión), y Hertz / Sneddon sobre una película de espesor <i>h</i> adherida a,
o apoyada libremente sobre, un sustrato duro (módulo de Young <i>E</i>, coeficiente de Poisson ν, punta rígida).</li>
</ul>
<p>Una curva registrada con su contacto hacia <i>x</i> mayores se refleja primero: barra de herramientas de curvas ▸ Invertir la curva (eje X)
([[curves.processing]]).  Las magnitudes que solo aparecen como producto no pueden ajustarse todas — <i>H</i> y <i>R</i>; <i>V</i>²
y <i>R</i>; <i>E</i> y √<i>R</i> —: el radio y los ángulos de la punta, ν y <i>h</i> están <b>fijos</b> al principio (indique sus
valores en la pestaña Parámetros); desmarque <i>Fijo</i> para ajustar uno.</p>
<how>
<p><b>Datos usados</b>: los puntos de la curva dentro del rango (tal como se muestra), <i>x</i> la distancia (m) e <i>y</i> la
fuerza (N); E* = <i>E</i>/(1 − ν²).  Los ángulos de la punta están en grados (semiángulo α).</p>
<p><b>Sin contacto</b> (<i>D</i> = <i>x</i> − <i>x</i><sub>0</sub>):</p>
<formula>esfera: y = y<sub>0</sub> − H R / (6 D²); &nbsp; esfera, cualquier distancia: y = y<sub>0</sub> − 2 H R³ / (3 D² (D + 2R)²)</formula>
<formula>cono: y = y<sub>0</sub> − H tan²α / (6 D); &nbsp; pirámide: y = y<sub>0</sub> − 2 H tan²α / (3π D); &nbsp; cilindro
plano: y = y<sub>0</sub> − H R² / (6 D³)</formula>
<formula>esfera electrostática: y = y<sub>0</sub> − π ε<sub>0</sub> R V² / D</formula>
<p>(la esfera a cualquier distancia es la suma exacta de las atracciones de pares entre una esfera y un semiespacio; para <i>D</i> ≪
<i>R</i> se convierte en la primera fórmula).</p>
<p><b>Contacto</b> (δ = max(<i>x</i><sub>0</sub> − <i>x</i>, 0)):</p>
<formula>Hertz: y = y<sub>0</sub> + 4/3 E* √R δ<sup>3/2</sup>; &nbsp; DMT: y = −F<sub>ad</sub> + 4/3 E* √R δ<sup>3/2</sup></formula>
<formula>Sneddon: y = y<sub>0</sub> + 2/π E* tanα δ²; &nbsp; pirámide: y = y<sub>0</sub> + 0.7453 E* tanα δ²; &nbsp; punzón plano:
y = y<sub>0</sub> + 2 E* a δ</formula>
<p><b>Películas</b>: la fuerza de Hertz × <i>f</i>(χ), χ = √(<i>R</i>δ)/<i>h</i> (Dimitriadis et al., 2002):</p>
<formula>f = 1 + c₁χ + c₂χ² + c₃χ³ + c₄χ⁴, &nbsp; c₁ = −2α/π, c₂ = 4α²/π², c₃ = −8(α³ + 4π²β/15)/π³, c₄ = −16α(α³ +
3π²β/5)/π⁴</formula>
<p>con, para una película adherida, α = −(1.2876 − 1.4678ν + 1.3442ν²)/(1 − ν), β = (0.6387 − 1.0277ν + 1.5164ν²)/(1 − ν); para una
película libre, α = −0.347(3 − 2ν)/(1 − ν), β = 0.056(5 − 2ν)/(1 − ν).  La fuerza de Sneddon × (1 + ζ·2tanα/π²·δ/<i>h</i> +
16ζ²tan²α·δ²/<i>h</i>²), ζ = 1.7795 (adherida) o 0.388 (libre) (Gavara y Chadwick, 2012).</p>
<p><b>Valores iniciales</b>: <i>x</i><sub>0</sub> mediante una búsqueda — separaciones <i>x</i><sub>min</sub> − <i>s</i>·amplitud por debajo de los datos
(<i>s</i> sobre una rejilla logarítmica de 10<sup>−3</sup> a 2), o puntos de contacto sobre una rejilla a lo largo de los datos —, y para cada candidato la
amplitud (<i>H</i>, <i>V</i>², <i>E</i>, <i>F</i><sub>ad</sub>) y la línea base por mínimos cuadrados lineales (el modelo es
lineal en ellas); se conserva el mejor candidato.  Luego, el ajuste del [[advanced.nonlinear]] (Levenberg–Marquardt).</p>
<p><b>Parámetros derivados</b>: E* (contacto), <i>H</i>·<i>R</i> (esfera vdW), el trabajo de adhesión <i>F</i><sub>ad</sub>/(2π<i>R</i>)
(DMT), la rigidez de contacto 2E*<i>a</i> (punzón plano).</p>
</how>
<tip>Ajuste la curva de aproximación para los modelos elásticos y la curva de retracción para la adhesión (DMT); mantenga el rango dentro de
indentaciones pequeñas (δ ≪ <i>R</i> para una esfera).  Para la parte atractiva, empiece el rango un poco antes del salto al
contacto.</tip>
"""),
    'advanced.custom': (
        'cf374e6f19',
        'Ajuste definido por el usuario',
        'Ajustar cualquier función que usted escriba como fórmula de x — varias líneas, condiciones, funciones especiales, constantes físicas — con valores iniciales automáticos.',
        """
<p><m>Procesamiento avanzado ▸ Ajuste ▸ Ajuste definido por el usuario</m> (ventanas de curvas) ajusta <b>cualquier función que usted escriba</b>, como lo
hace el Ajuste no lineal de curvas (los mismos parámetros, Fijo, Límites, iteraciones, resultados, residuos, Copiar informe, Crear
ventana).</p>
<h3>Definición de la función</h3>
<p>El nombre, una descripción y la <b>fórmula de y</b>: una expresión (<code>y0 + A*exp(-x/t)</code>, con <code>y =</code> o
sin él) o varias líneas — magnitudes intermedias, y luego y:</p>
<p><code>u = (x - xc)/w</code><br><code>y = y0 + A*exp(-u^2/2)</code></p>
<ul>
<li><code>^</code> o <code>**</code> para las potencias; también los signos que escribe el programa (<code>·</code>, <code>×</code>,
<code>−</code>, <code>²</code>, <code>√(…)</code>); <code>#</code> inicia un comentario.</li>
<li>Las comparaciones, <code>and</code> / <code>or</code> / <code>not</code>, <code>a if condition else b</code> y
<code>where(condition, a, b)</code> funcionan punto a punto — funciones a trozos.</li>
<li>Funciones (<i>Function ▾</i>): exp, ln / log, log10, sqrt, abs, sign, step, min, max, funciones trigonométricas e hiperbólicas
y sus inversas, erf, erfc, gamma, beta, funciones de Bessel besselj / bessely / besseli / besselk, sigmoid,
<b>fermi(E, kT)</b>, <b>voigt(x, sigma, gamma)</b>…</li>
<li>Constantes (<i>Constant ▾</i>, SI): pi, kB, kB_eV, q_e, m_e, h_Planck, hbar, hbar_eV, c_light, eps0, mu0, mu_B, mu_B_eV,
G_0, Phi_0, N_A.</li>
<li><b>Cualquier otro nombre es un parámetro</b>, en el orden en que aparece por primera vez.</li>
</ul>
<p>Un momento después de escribir, la fórmula se muestra <b>como impresa</b> bajo el cuadro (subíndices, letras griegas, fracciones
apiladas, llaves para las condiciones) — compruebe que se lee como usted quería — y luego sus parámetros, o lo que está mal y en qué
línea.</p>
<h3>Parámetros</h3>
<p><i>Parameter Definition</i>: el significado de cada parámetro, su <b>unidad</b> (ninguna, x, y, y·x, 1/x, y/x, y/x², y/x³, energía, kelvin —
las unidades de los resultados, y la escala en la que se busca su valor inicial) y su <b>valor inicial</b>: <i>auto</i>, un número,
o una expresión de los parámetros anteriores y de los datos del rango — xmin, xmax, xmid, xspan, ymin, ymax, ymean,
yspan, y_first, y_last, x_at_ymax, x_at_ymin, slope, intercept, area, baseline, peak_x, peak_height, peak_fwhm, step_x,
period (p. ej. <code>peak_fwhm/2.355</code>).  <i>Parámetros derivados</i>: magnitudes de los ajustados, p. ej. <code>FWHM =
2*sqrt(2*ln(2))*w</code>, con sus errores.</p>
<h3>Sus funciones</h3>
<p>Se conservan <b>sin guardar</b>: una función modificada se conserva en la lista <i>Funciones</i> en cuanto puede usarse, y la
usada por última vez vuelve la próxima vez.  <i>New</i>, <i>Delete</i>, <b>Import… / Export…</b> (archivos <code>.yifit</code>, para usarlas
en otro ordenador o compartirlas).  Ejemplos de partida: Gauss + recta, borde de Fermi, Dos pendientes (un codo), Seno
amortiguado.</p>
<how>
<p>El propio programa comprueba y compila la fórmula: solo se aceptan números, nombres, aritmética y las funciones enumeradas
— un archivo de funciones recibido de otra persona no puede ejecutar ningún otro código.  Valores iniciales <b>auto</b>: un parámetro que
entra linealmente en la fórmula (una amplitud, un desplazamiento, una pendiente) se resuelve por mínimos cuadrados lineales para los valores de los demás —
escribiendo <i>y</i> = Σ<sub>l</sub> <i>a</i><sub>l</sub> <i>g</i><sub>l</sub>(<i>x</i>; θ) + <i>h</i>(<i>x</i>; θ), para θ dado los
<i>a</i><sub>l</sub> = argmin Σ (<i>y</i><sub>i</sub> − <i>h</i> − Σ <i>a</i><sub>l</sub><i>g</i><sub>l</sub>)² se hallan directamente —;
los demás parámetros θ se buscan a lo largo de la escala de su unidad (posiciones y anchuras a lo largo de x…) por el χ² más bajo.  El
ajuste en sí es el ajuste de Levenberg–Marquardt de [[advanced.nonlinear]], con los mismos errores y estadísticas.</p>
</how>
<example title="Un borde de Fermi">
<p><code>y = y0 + A*fermi(x - E0, kB_eV*T)</code> con E0 de unidad <i>energía</i>, T de unidad <i>kelvin</i> (valor inicial 5), y0 y
A en auto: ajusta la posición del borde y una temperatura efectiva.</p>
</example>
"""),
    'advanced.fit-results': (
        '5c05a85721',
        'Interpretar los resultados de un ajuste',
        'Qué indican los errores de los parámetros, R², χ² reducido, AIC / BIC, la dependencia, el ANOVA, las bandas y los residuos.',
        """
<p>Todas las ventanas de ajuste (lineal, polinómico, no lineal, definido por el usuario, gap, Kondo) dan el mismo tipo de resultados.  Con n puntos,
p parámetros libres, residuos r<sub>i</sub> = y<sub>i</sub> − f(x<sub>i</sub>) y pesos w<sub>i</sub>:</p>
<table cellspacing="0" cellpadding="4">
<tr><th align="left">Resultado</th><th align="left">Significado</th></tr>
<tr><td valign="top"><b>Error estándar</b></td><td>la incertidumbre de un parámetro, a partir de la matriz de covarianza (escalada por
√(χ² reducido) cuando se marca: la dispersión de los puntos fija el error).</td></tr>
<tr><td valign="top"><b>Valor t</b>, <b>Prob&gt;|t|</b></td><td>valor / error, y la probabilidad de un valor tan grande si el
parámetro fuera realmente 0 — pequeña (&lt; 0.05): el parámetro es necesario.</td></tr>
<tr><td valign="top"><b>LCL</b>, <b>UCL</b></td><td>los límites de confianza inferior y superior al nivel elegido (95 %).</td></tr>
<tr><td valign="top"><b>Dependencia</b></td><td>qué parte del efecto de un parámetro pueden reproducir los demás (0 … 1; 1 − 1/VIF).
Cerca de 1: los datos no determinan el parámetro — fíjelo a él o a otro.</td></tr>
<tr><td valign="top"><b>RSS</b></td><td>suma de cuadrados de los residuos Σ w<sub>i</sub> r<sub>i</sub>².</td></tr>
<tr><td valign="top"><b>χ² reducido</b></td><td>RSS / (n − p): la varianza de los puntos alrededor del ajuste.  Con pesos
verdaderos 1/σ², aproximadamente 1 para un buen ajuste; mucho mayor: al modelo le falta algo.</td></tr>
<tr><td valign="top"><b>R²</b> (COD), <b>R² ajustado</b></td><td>1 − RSS / TSS: la fracción de la varianza de los datos que explica el ajuste;
el R² ajustado penaliza los parámetros adicionales: 1 − (RSS/(n − p)) / (TSS/(n − 1)).</td></tr>
<tr><td valign="top"><b>Root-MSE</b></td><td>√(χ² reducido): la desviación típica de un punto respecto al ajuste.</td></tr>
<tr><td valign="top"><b>AIC</b>, <b>BIC</b></td><td>n·ln(RSS/n) + 2(p + 1) y n·ln(RSS/n) + ln(n)·(p + 1): comparan modelos ajustados a
los <i>mismos</i> puntos — cuanto más bajo, mejor (BIC castiga más los parámetros adicionales).</td></tr>
<tr><td valign="top"><b>F</b>, <b>Prob&gt;F</b></td><td>si el modelo explica significativamente más que nada (ANOVA).  En
<i>Comparar órdenes</i>: si merece la pena cada orden adicional.</td></tr>
<tr><td valign="top"><b>Durbin–Watson</b></td><td>aproximadamente 2 cuando los residuos sucesivos son independientes; mucho menos que 2: los
residuos van en rachas — al modelo le falta una forma.</td></tr>
<tr><td valign="top"><b>Banda de confianza</b></td><td>dónde está la curva verdadera (al nivel de confianza).</td></tr>
<tr><td valign="top"><b>Banda de predicción</b></td><td>dónde estaría un nuevo punto medido — más ancha, incluye la dispersión de los
puntos.</td></tr>
<tr><td valign="top"><b>Residuos</b></td><td>normales r<sub>i</sub>; estandarizados (÷ root-MSE); estudentizados (÷ su propia
desviación estándar, que depende del apalancamiento del punto); estudentizados eliminados (el punto excluido del ajuste) — más allá de
±3: posibles valores atípicos.</td></tr>
</table>
<how>
<p>Las fórmulas, con <i>n</i> puntos, <i>p</i> parámetros libres, ν = <i>n</i> − <i>p</i>, pesos <i>w</i><sub>i</sub> (1
sin ponderación), valores ajustados <i>ŷ</i><sub>i</sub> y residuos <i>r</i><sub>i</sub> = <i>y</i><sub>i</sub> −
<i>ŷ</i><sub>i</sub>:</p>
<formula>RSS = Σ w<sub>i</sub> r<sub>i</sub>², &nbsp;&nbsp; TSS = Σ w<sub>i</sub> (y<sub>i</sub> − ȳ<sub>w</sub>)², &nbsp; ȳ<sub>w</sub> = Σ
w<sub>i</sub>y<sub>i</sub> / Σ w<sub>i</sub></formula>
<p>(TSS respecto a la ordenada en el origen fija en lugar de ȳ<sub>w</sub> cuando la ordenada en el origen está fija: entonces ν<sub>total</sub> = <i>n</i>,
si no <i>n</i> − 1; ν<sub>model</sub> = <i>p</i> − 1 con una ordenada en el origen libre, si no <i>p</i>).</p>
<formula>χ² reducido = s² = RSS/ν, &nbsp; Root-MSE = s, &nbsp; R² = 1 − RSS/TSS, &nbsp; R² ajustado = 1 − (RSS/ν) /
(TSS/ν<sub>total</sub>)</formula>
<formula>AIC = n ln(RSS/n) + 2(p + 1), &nbsp;&nbsp; BIC = n ln(RSS/n) + (p + 1) ln n</formula>
<formula>F = [ (TSS − RSS)/ν<sub>model</sub> ] / (RSS/ν), &nbsp;&nbsp; Prob&gt;F = 1 − F<sub>νmodel, ν</sub>(F)</formula>
<formula>Durbin–Watson = Σ<sub>i≥2</sub> (e<sub>i</sub> − e<sub>i−1</sub>)² / Σ e<sub>i</sub>², &nbsp; e<sub>i</sub> = √w<sub>i</sub>
r<sub>i</sub> en el orden de x</formula>
<p><b>ANOVA</b>: Modelo (ν<sub>model</sub>, TSS − RSS), Error (ν, RSS), Total (ν<sub>total</sub>, TSS), cada suma de cuadrados
también dividida por sus grados de libertad (cuadrado medio), con F y Prob&gt;F.  <b>Residuos</b>, con el apalancamiento
<i>h</i><sub>i</sub> (la diagonal de la matriz sombrero <i>H</i> = <i>J</i>(<i>J</i>ᵀ<i>J</i>)<sup>−1</sup><i>J</i>ᵀ de la matriz de diseño
ponderada o jacobiana <i>J</i>):</p>
<formula>estandarizados: √w<sub>i</sub> r<sub>i</sub>/s, &nbsp;&nbsp; estudentizados: √w<sub>i</sub> r<sub>i</sub> / (s√(1 −
h<sub>i</sub>)) = ρ<sub>i</sub>, &nbsp;&nbsp; estudentizados eliminados: ρ<sub>i</sub> √( (ν − 1)/(ν − ρ<sub>i</sub>²) )</formula>
<p><b>r de Pearson</b> (ajustes lineales): la correlación ponderada de <i>x</i> e <i>y</i>.  Valores t, límites y bandas: vea
[[advanced.linear]].</p>
</how>
<tip>Mire siempre el <b>gráfico de residuos</b>: un buen ajuste deja los residuos dispersos aleatoriamente alrededor de cero.  Una onda, una
pendiente o un pico en ellos muestra lo que le falta al modelo, diga lo que diga R² (R² vale a menudo 0.99 para un mal ajuste de una curva
suave).</tip>
<note>Los errores suponen puntos independientes y un modelo correcto.  Los puntos medidos con una constante de tiempo del lock-in más larga
que la separación entre puntos están correlacionados: los errores verdaderos son mayores que los mostrados.</note>
"""),
    'advanced.peaks': (
        'f9660d87ef',
        'Picos/valles y línea base',
        'Un asistente: se resta o se divide una línea base, y luego se buscan, miden e integran los picos y valles — y el gap de un superconductor a partir de sus picos de coherencia.',
        """
<p><m>Procesamiento avanzado ▸ Picos/valles y línea base</m> (ventanas de curvas) abre el <b>Analizador de picos</b> junto a la ventana de curvas:
arriba, el mapa de sus páginas (haga clic en una para ir a ella), <i>Anterior</i> / <i>Siguiente</i> / <i>Finalizar</i>, y a la derecha una
<b>vista previa</b> de la curva sin su línea base, con los picos (▼ rojo) y valles (▲ azul) numerados, su FWHM y sus
áreas.</p>
<ol>
<li><b>Objetivo</b>: <i>Integrate Peaks</i>, <i>Create Baseline</i>, <i>Subtract Baseline</i> o <i>Find Peaks</i> (las páginas siguientes dependen de ello);
la curva; el rango (banda azul); <i>Aplicar a</i> esta curva o a todas las curvas trazadas; <i>Recalcular</i> Auto o Manual.</li>
<li><b>Modo de línea base</b> (discontinua en el gráfico): <i>Constant</i> (mínimo, máximo, media o mediana del rango, o un valor),
<i>User Defined</i> (puntos de anclaje — <i>Buscar</i> los coloca; añádalos, quítelos o arrástrelos, <i>Adherir al espectro</i>; unidos por
una recta, un spline, PCHIP, Akima o un polinomio), <i>Use Existing Dataset</i> (una curva de cualquier ventana, p. ej. un espectro por encima de
T<sub>c</sub>), <i>XPS (Shirley)</i>, <i>End Points Weighted</i>, <i>Straight Line</i>, <i>Asymmetric Least Squares
Smoothing</i> (λ, asimetría p, iteraciones), <i>Polynomial (exclude a range)</i> (ajustado fuera de una banda roja), <i>Ninguno</i>.</li>
<li><b>Tratamiento de la línea base</b>: <i>Restar</i> (y − línea base) o <i>Divide</i> (y ÷ línea base: el fondo pasa a valer 1); la
línea base, suavizada o desplazada.</li>
<li><b>Find Peaks</b>: picos, valles o ambos; <i>Local Maximum</i>, <i>Window Search</i>, <i>1st Derivative</i> o <i>2nd
Derivative</i> (también hombros); suavizado de Savitzky–Golay previo; altura mínima, <b>prominencia</b> (auméntela para dejar fuera
el ruido), distancia, número de picos; <i>Añadir</i> / <i>Eliminar</i> picos haciendo clic.  La tabla: centro, altura, FWHM,
prominencia; con picos a ambos lados de 0 V, <b>Δ = (V₊ − V₋)/2</b> de los picos de coherencia, su centro, el cociente de sus
alturas y el valor normalizado a polarización cero.</li>
<li><b>Integrate Peaks</b>: límites donde el pico se une a la línea base (o el valle hasta el siguiente) o centro ± semianchuras;
área, fracción del total, centroide.</li>
<li><b>Finalizar</b>: ventanas de la(s) curva(s) tratada(s) (con los picos etiquetados), de la curva con su línea base, de la línea base sola;
la tabla de picos.</li>
</ol>
<how>
<p><b>Datos usados</b>: los puntos de la curva, tal como se muestra, dentro del rango, ordenados por <i>x</i> (se omiten los puntos sin
datos).</p>
<p><b>Líneas base</b> <i>b</i>(<i>x</i>):</p>
<ul>
<li><i>Constant</i>: mínimo, máximo, media o mediana de <i>y</i> en el rango, o el valor escrito.  <i>Straight Line</i>: pasa por
la curva en dos X (cada valor, la media de unos pocos puntos).  <i>End Points Weighted</i>: un polinomio ajustado por mínimos cuadrados
a los puntos de ambos extremos (un % de los puntos cada uno).  <i>Polynomial (exclude a range)</i>: un polinomio del orden elegido
ajustado por mínimos cuadrados a los puntos fuera de la banda roja.  <i>Use Existing Dataset</i>: otra curva, interpolada
linealmente.  <i>User Defined</i>: los anclajes unidos por rectas, un spline cúbico, PCHIP, Akima o un polinomio de mínimos
cuadrados (constante más allá de los anclajes extremos).</li>
<li><i>Asymmetric Least Squares</i> (Eilers &amp; Boelens): la curva suave <i>z</i> que minimiza</li>
</ul>
<formula>Σ<sub>i</sub> w<sub>i</sub> (y<sub>i</sub> − z<sub>i</sub>)² + λ Σ<sub>i</sub> (z<sub>i+1</sub> − 2z<sub>i</sub> + z<sub>i−1</sub>)²,
&nbsp;&nbsp; λ = 10<sup>suavidad</sup></formula>
<p>resuelta como el sistema lineal disperso (<i>W</i> + λ<i>D</i>ᵀ<i>D</i>) <i>z</i> = <i>W y</i>; luego <i>w</i><sub>i</sub> = <i>p</i>
(asimetría) donde <i>y</i><sub>i</sub> &gt; <i>z</i><sub>i</sub> y 1 − <i>p</i> donde queda por debajo, y otra vez, hasta que los pesos dejan de
cambiar (como mucho, las iteraciones indicadas) — la curva se ciñe a la parte inferior de los datos, por debajo de los picos (a la superior, para
valles).</p>
<ul>
<li><i>XPS (Shirley)</i>: de <i>y</i><sub>a</sub> (extremo izquierdo) a <i>y</i><sub>b</sub> (extremo derecho), iterada hasta que deja de
cambiar:</li>
</ul>
<formula>b(x) = y<sub>b</sub> + (y<sub>a</sub> − y<sub>b</sub>) · S(x) / S(x<sub>a</sub>), &nbsp;&nbsp; S(x) = ∫ (y − b) dx′ desde x hasta el
extremo derecho</formula>
<p><b>Tratamiento</b>: <i>y</i>′ = <i>y</i> − <i>b</i> (Restar; nivel de referencia 0) o <i>y</i>′ = <i>y</i> / <i>b</i> (Divide;
nivel de referencia 1).</p>
<p><b>Búsqueda de picos</b> (sobre <i>s</i> = ±<i>y</i>′, + para picos, − para valles; opcionalmente suavizada antes con un filtro de
Savitzky–Golay de 2.º orden): <i>Local Maximum</i> — los puntos más altos que sus dos vecinos; <i>Window Search</i> — los puntos
iguales al máximo de los 2<i>w</i> + 1 puntos que los rodean; <i>1st Derivative</i> — donde d<i>s</i>/d<i>x</i> pasa de
&gt; 0 a ≤ 0; <i>2nd Derivative</i> — los máximos de −d²<i>s</i>/d<i>x</i>² (también hombros).  Se descartan los candidatos por debajo de la altura
o la prominencia mínimas, o más cerca de uno más alto que la distancia indicada.</p>
<p><b>Cada pico</b> en el punto <i>i</i>: el <b>centro</b> es el vértice de la parábola <i>a</i>(<i>x</i> − <i>x</i><sub>i</sub>)² +
<i>b</i>(<i>x</i> − <i>x</i><sub>i</sub>) + <i>c</i> que pasa por los puntos <i>i</i> − 1, <i>i</i>, <i>i</i> + 1: <i>x</i><sub>c</sub> =
<i>x</i><sub>i</sub> − <i>b</i>/2<i>a</i>, valor <i>c</i> − <i>b</i>²/4<i>a</i>; la <b>altura</b> <i>H</i> = valor − referencia;
la <b>prominencia</b> es cuánto se eleva por encima del más alto de los dos puntos más bajos que lo separan de picos más altos a
cada lado; la <b>FWHM</b> = <i>x</i><sub>R</sub> − <i>x</i><sub>L</sub>, donde la curva cruza referencia + <i>H</i>/2 a
cada lado (interpolando linealmente).</p>
<p><b>Integración</b>: entre los límites <i>x</i><sub>1</sub>, <i>x</i><sub>2</sub>, por trapecios,</p>
<formula>área = ∫<sub>x1</sub><sup>x2</sup> (y′ − ref) dx, &nbsp;&nbsp; centroide = ∫ x (y′ − ref) dx / ∫ (y′ − ref) dx, &nbsp;&nbsp;
fracción = área / Σ áreas</formula>
<p><b>Gap a partir de los picos de coherencia</b>: el pico más alto a cada lado de 0 V, en <i>V</i><sub>+</sub> y <i>V</i><sub>−</sub>:
Δ = (<i>V</i><sub>+</sub> − <i>V</i><sub>−</sub>)/2, centro (<i>V</i><sub>+</sub> + <i>V</i><sub>−</sub>)/2, cociente de alturas
<i>H</i><sub>+</sub>/<i>H</i><sub>−</sub>, y el valor de la curva en el centro.</p>
</how>
<example title="Un gap superconductor simetrizado">
<p>Un fondo inclinado hace que el gap parezca distinto en +V y en −V.  Elija <i>Polynomial (exclude a range)</i>, coloque la
banda roja sobre el gap y sus picos de coherencia (<i>Simétrico respecto a 0</i>), orden 2–3, y luego <i>Divide</i>: la conductancia del
estado normal pasa a valer 1 a ambos lados, y Δ se lee a partir de los picos de coherencia.</p>
</example>
"""),
    'advanced.gap': (
        'f34e25157f',
        'Ajuste del gap superconductor',
        'Ajustar el gap de un superconductor: BCS, Dynes, distribuciones, gaps anisótropos y nodales, dos o tres gaps, McMillan, ruptura de pares — con ensanchamiento térmico y por lock-in, y un mejor ajuste.',
        """
<p><m>Procesamiento avanzado ▸ Gap superconductor ▸ Ajuste del gap SC</m> — sobre una ventana de curvas, el corte espectral de un mapa de línea o de puerta
(el ajuste sigue a su cursor) o el espectro de una rejilla.  La ventana tiene los parámetros, Fijo, Límites, Inicializar, 1
Iteration, Ajustar hasta converger, residuos, Find X/Y, Copiar informe y Crear ventana del ajuste no lineal.</p>
<h3>Gap Model — la densidad de estados N</h3>
<p><b>BCS</b>; <b>Dynes</b> (Γ: el ensanchamiento por el tiempo de vida de las cuasipartículas); Dynes con una <b>distribución gaussiana de gaps</b>;
gaps promediados sobre una superficie de Fermi cilíndrica — <b>onda s anisótropa</b> Δ₀(1 + a·cos 4θ) o Δ₀(1 + a·cos 2θ),
<b>onda d</b> Δ₀·cos 2θ (nodos lineales), <b>d + s</b>, <b>d + is</b> (quiral, sin nodos); sobre una esférica, <b>onda p polar</b> y
<b>axial / quiral</b>; <b>dos gaps</b> (peso w), <b>tres gaps</b>, <b>onda s + onda d</b>; el modelo de <b>dos bandas de McMillan</b>
(dispersión entre bandas Γ₁₂, Γ₂₁; Δ₂ = 0: un gap inducido por proximidad); ruptura de pares — <b>Abrikosov–Gor'kov</b> (ζ; sin gap para
ζ ≥ 1) y <b>Maki</b> (ζ, energía Zeeman, dispersión espín–órbita).  Cada uno con su fórmula, escrita e impresa, una
referencia y su forma.</p>
<fig name="gap">La densidad de estados de BCS, de Dynes (Γ = 0.1 Δ) y de BCS ensanchada a k·T = 0.15 Δ, calculadas con los
modelos de gap del programa.</fig>
<h3>Temperature &amp; Broadening</h3>
<ul>
<li><b>Ensanchamiento térmico</b> −∂f/∂E (FWHM 3.5 k·T) a la temperatura escrita, <b>fija o ajustada</b> (una temperatura
efectiva, que también absorbe otros ensanchamientos).</li>
<li>Una <b>punta superconductora</b> (Δ<sub>tip</sub>, Γ<sub>tip</sub>): se calcula la corriente entre dos superconductores y se
deriva — picos en Δ + Δ<sub>tip</sub>.</li>
<li>El <b>ensanchamiento por la modulación del lock-in</b>, solo cuando su casilla está marcada (desmarcada en toda ventana nueva): la dI/dV verdadera convolucionada
con el semicírculo (2/πa²)·√(a² − V²) de una modulación de amplitud de pico a (= √2 × rms), fija o ajustada.</li>
<li>Un desplazamiento de la polarización V₀; una fracción sin gap p; T<sub>c</sub> (para 2Δ/k·T<sub>c</sub>); una rejilla de energía más fina.</li>
</ul>
<h3>Fondo y rango</h3>
<p><i>Fondo</i> B(V): ninguno (datos normalizados), constante, lineal, cuadrático, cúbico (ajustado junto con el gap), un <b>spline</b>
de suavizado a través de los puntos fuera del gap, u <b>otra curva</b> (el estado normal) × un factor.  <i>Data Selection</i>:
el rango ajustado (<i>Establecer rango</i>: centro ± k·Δ) y un rango excluido.</p>
<h3>Mejor ajuste</h3>
<p><b>Mejor ajuste</b> prueba rangos de ±k·Δ (2, 3, 4, 6, 8) y la curva entera, cada uno desde varios valores iniciales; conserva el rango
de χ² reducido más bajo en relación con el ruido de los puntos (el más ancho dentro de un 5 %), y luego el fondo (constante, lineal,
cuadrático) de BIC más bajo; se enumeran todos los candidatos.</p>
<p>Resultados: los parámetros con sus errores; parámetros derivados (Δmax, Δmin, Γ/Δ, k·T, la resolución en energía, 2Δ/k·T<sub>c</sub>,
el gap espectral de la ruptura de pares, los gaps de McMillan…); estadísticas con el ruido σ de los puntos y χ²/σ².  <i>Crear
ventana</i> da además los datos y el ajuste <b>divididos por el fondo</b>, la <b>densidad de estados sin ensanchamiento</b>,
y — en mapas de línea y de puerta — <b>todos los espectros del mapa ajustados</b> (cada parámetro frente a la posición o la puerta).</p>
<how>
<p><b>Datos usados</b>: la curva tal como se muestra (<i>V</i><sub>i</sub>, <i>G</i><sub>i</sub>) dentro del rango, con los pesos
elegidos; las energías <i>E</i>, en la unidad de la polarización (eV para V).</p>
<p><b>Modelo</b> (punta de metal normal):</p>
<formula>G(V) = B(V) · [ N<sub>p</sub> ⊗ (−∂f/∂E) ⊗ K<sub>lock-in</sub> ](V − V<sub>0</sub>), &nbsp;&nbsp; N<sub>p</sub> = (1 − p) N + p</formula>
<p>con <i>p</i> la fracción sin gap.  Las densidades de estados <i>N</i>(<i>E</i>), construidas sobre la forma de Dynes</p>
<formula>N<sub>Dynes</sub>(E; Δ, Γ) = Re[ (E + iΓ) / √((E + iΓ)² − Δ²) ] &nbsp;&nbsp; (BCS: Γ = 0, Re[|E|/√(E² − Δ²)])</formula>
<table cellspacing="0" cellpadding="3">
<tr><td>Distribución gaussiana</td><td>∫ <i>P</i>(Δ′) <i>N</i><sub>Dynes</sub>(<i>E</i>; Δ′, Γ) dΔ′, <i>P</i> ∝ exp(−(Δ′ − Δ)²/2σ<sub>Δ</sub>²)
(Δ′ = Δ ± 4σ<sub>Δ</sub>, sin los gaps negativos)</td></tr>
<tr><td>s anisótropa (4 y 2 veces)</td><td>⟨<i>N</i><sub>Dynes</sub>(<i>E</i>; Δ<sub>0</sub>(1 + <i>a</i> cos 4θ), Γ)⟩<sub>θ</sub>, o cos 2θ</td></tr>
<tr><td>Onda d</td><td>⟨<i>N</i><sub>Dynes</sub>(<i>E</i>; Δ<sub>0</sub> cos 2θ, Γ)⟩<sub>θ</sub></td></tr>
<tr><td>d + s / d + is</td><td>Δ(θ) = Δ<sub>d</sub> cos 2θ + Δ<sub>s</sub> / |Δ(θ)|² = Δ<sub>d</sub>² cos² 2θ + Δ<sub>s</sub>²</td></tr>
<tr><td>Onda p polar / axial</td><td>Δ = Δ<sub>0</sub> cos θ / |Δ| = Δ<sub>0</sub> sin θ, promediado sobre la esfera (uniformemente en cos θ)</td></tr>
<tr><td>Dos gaps</td><td><i>w N</i><sub>Dynes</sub>(<i>E</i>; Δ<sub>1</sub>, Γ<sub>1</sub>) + (1 − <i>w</i>) <i>N</i><sub>Dynes</sub>(<i>E</i>; Δ<sub>2</sub>, Γ<sub>2</sub>)</td></tr>
<tr><td>Tres gaps</td><td>(<i>N</i><sub>1</sub> + <i>r</i><sub>2</sub><i>N</i><sub>2</sub> + <i>r</i><sub>3</sub><i>N</i><sub>3</sub>)/(1 + <i>r</i><sub>2</sub> +
<i>r</i><sub>3</sub>)</td></tr>
<tr><td>s + d</td><td><i>w N</i><sub>Dynes</sub>(<i>E</i>; Δ<sub>s</sub>, Γ<sub>s</sub>) + (1 − <i>w</i>)⟨<i>N</i><sub>Dynes</sub>(<i>E</i>; Δ<sub>d</sub> cos 2θ,
Γ<sub>d</sub>)⟩<sub>θ</sub></td></tr>
<tr><td>McMillan</td><td>Δ<sub>1</sub>(<i>E</i>) = [Δ<sub>1</sub> + Γ<sub>12</sub>Δ<sub>2</sub>(<i>E</i>)/√(Δ<sub>2</sub>(<i>E</i>)² − <i>E</i>²)] / [1 +
Γ<sub>12</sub>/√(Δ<sub>2</sub>(<i>E</i>)² − <i>E</i>²)] (y 1 ↔ 2), <i>N</i> = <i>w</i> Re[<i>E</i>/√(<i>E</i>² − Δ<sub>1</sub>(<i>E</i>)²)] +
(1 − <i>w</i>) Re[<i>E</i>/√(<i>E</i>² − Δ<sub>2</sub>(<i>E</i>)²)], resuelto de forma autoconsistente en cada energía</td></tr>
<tr><td>Abrikosov–Gor'kov</td><td><i>u</i> = (<i>E</i> + iΓ)/Δ + ζ <i>u</i>/√(1 − <i>u</i>²), <i>N</i> = Re[<i>u</i>/√(<i>u</i>² − 1)]</td></tr>
<tr><td>Maki</td><td><i>u</i><sub>±</sub> = (<i>E</i> ∓ <i>h</i> + iΓ)/Δ + ζ <i>u</i><sub>±</sub>/√(1 − <i>u</i><sub>±</sub>²) + <i>b</i>(<i>u</i><sub>∓</sub> −
<i>u</i><sub>±</sub>)/√(1 − <i>u</i><sub>∓</sub>²), <i>N</i> = ½ Σ<sub>±</sub> Re[<i>u</i><sub>±</sub>/√(<i>u</i><sub>±</sub>² − 1)]</td></tr>
</table>
<p>(⟨ ⟩<sub>θ</sub>: la media sobre ángulos situados en los puntos medios del intervalo en que se repite la simetría del gap).</p>
<p><b>Rejilla de energía</b>: paso <i>h</i> = la mitad (<i>Rejilla de energía más fina</i>: un cuarto) de la separación mediana de los puntos, como mucho
Δ/25.  Cada densidad se <b>promedia exactamente sobre cada celda</b> [<i>E</i> − <i>h</i>/2, <i>E</i> + <i>h</i>/2] a partir de su
primitiva,</p>
<formula>N̄(E) = [ P(E + h/2) − P(E − h/2) ] / h, &nbsp;&nbsp; P(E) = Re[ √(z − Δ) · √(z + Δ) ], &nbsp; z = E + iΓ</formula>
<p>de modo que las singularidades de BCS se tratan bien a cualquier temperatura, también cuando un pico es más estrecho que la rejilla.</p>
<p><b>Ensanchamientos</b> (convoluciones discretas sobre la rejilla; los núcleos también se promedian sobre cada celda y se normalizan a suma
1): térmico, −∂<i>f</i>/∂<i>E</i> = 1/(4<i>kT</i> cosh²(<i>E</i>/2<i>kT</i>)) (FWHM 3.5255 <i>kT</i>), como diferencias de
½ tanh(<i>E</i>/2<i>kT</i>) en ±20 <i>kT</i>; lock-in, el semicírculo</p>
<formula>K<sub>lock-in</sub>(V) = (2/πa²) √(a² − V²) &nbsp; para |V| ≤ a, &nbsp;&nbsp; a = √2 × V<sub>mod, rms</sub></formula>
<p><b>Punta superconductora</b>: la corriente entre las dos densidades,</p>
<formula>I(V) ∝ ∫ N<sub>tip</sub>(E − eV) · N<sub>s</sub>(E) · [ f(E − eV) − f(E) ] dE, &nbsp;&nbsp; G = dI/dV</formula>
<p>(calculada mediante correlaciones por FFT de <i>N</i> − 1 y <i>f</i>, y derivada numéricamente), y luego el núcleo del lock-in.  El resultado
sobre la rejilla se interpola linealmente en <i>V</i><sub>i</sub> − <i>V</i><sub>0</sub>.</p>
<p><b>Fondo</b> <i>B</i>(<i>V</i>): 1 (ninguno); <i>G</i><sub>0</sub> + <i>G</i><sub>1</sub><i>V</i> + <i>G</i><sub>2</sub><i>V</i>² +
<i>G</i><sub>3</sub><i>V</i>³ (hasta el orden elegido, ajustado junto con el gap); <i>s</i> × un spline de suavizado (suavidad por
validación cruzada generalizada) a través de los puntos a más de 2Δ del centro del gap, dividido por la densidad de estados
estimada; o <i>s</i> × otra curva.  Los parámetros se ajustan por Levenberg–Marquardt ([[advanced.nonlinear]]).</p>
<p><b>Ruido y mejor ajuste</b>: la dispersión de los puntos alrededor de una curva suave, a partir de sus segundas diferencias,
σ = 1.4826 · med |Δ²<i>y</i>| / √6 (para ruido blanco, la segunda diferencia tiene varianza 6σ²).  El mejor ajuste conserva el rango
de χ²/σ² reducido más bajo (el más ancho dentro de un 5 % del mejor), y luego el fondo polinómico de BIC más bajo.</p>
<p><b>Derivados</b>: <i>kT</i> = <i>k</i><sub>B</sub><i>T</i>; 2Δ/<i>k</i><sub>B</sub><i>T</i><sub>c</sub>; Γ/Δ; la resolución en energía
(las anchuras térmica y del lock-in combinadas); para gaps anisótropos, Δ<sub>max</sub> y Δ<sub>min</sub> sobre θ.</p>
</how>
<tip>Ajuste la temperatura solo si es necesario: Δ, Γ y T se compensan entre sí (vigile las dependencias).  Escriba la temperatura
real y fíjela primero; libérela para ver si hace falta una temperatura efectiva.</tip>
"""),
    'advanced.gap-batch': (
        '358258fb08',
        'Ajuste múltiple de curvas (series de gap y de Kondo)',
        'Muchas curvas — una serie en temperatura o en campo — ajustadas una tras otra con la configuración de una ventana de ajuste del gap o de ajuste Kondo; los parámetros frente a la curva o frente al número de los nombres.',
        """
<p><m>Procesamiento avanzado ▸ Gap superconductor ▸ Ajuste múltiple de curvas</m>: varias curvas ajustadas con la misma secuencia que una
ventana de Ajuste del gap superconductor.  <m>Procesamiento avanzado ▸ Resonancia Kondo ▸ Ajuste múltiple de curvas</m>: lo mismo con la
configuración de una ventana de ajuste Kondo (su forma de línea, temperatura, lock-in, fondo...) — una ventana propia, junto a la
del gap; sus rangos son ±k·HWHM alrededor de la resonancia de cada curva.</p>
<ol>
<li><b>Curvas de las ventanas abiertas y del explorador de datos</b>: todas las curvas del espacio de trabajo — curvas de ventanas de
curvas, cortes espectrales de mapas de línea y de puerta, espectros de rejillas — por ventana, cada una para marcar (<i>Todos</i>, <i>Ninguno</i>,
<i>Actualizar</i>); y, bajo <i>Files selected in the data browser</i>, los espectros seleccionados en los exploradores de datos que no
están abiertos en una ventana — un <b>canal</b> de cada uno (elegido bajo la lista; al principio, la señal dI/dV trazada en las
ventanas), tal como se lee del archivo.  La lista <b>sigue al explorador</b>: seleccione más archivos allí (Ctrl / Mayús + clic) y
se añaden, marcados; las curvas excluidas siguen excluidas.  Desmarque <i>También los archivos seleccionados en el explorador de datos</i> para
listar solo las curvas de las ventanas.  Una ventana de ajuste necesita una ventana: con solo archivos del explorador marcados, <i>Preparar una ventana de ajuste</i>
abre el primero de ellos en una.</li>
<li><b>Ajuste</b>: la configuración de una ventana abierta de ajuste del gap (o de ajuste Kondo), elegida en la lista y resumida (modelo,
temperatura, punta, lock-in, fondo, rangos, parámetros fijos, límites, ponderación, opciones del mejor ajuste).  <i>Preparar una ventana de ajuste en la primera curva
marcada</i> abre una: configúrela y pruébela allí, y luego vuelva.</li>
<li><b>Para cada curva</b>: los valores iniciales (hallados a partir de cada curva, los de la ventana de ajuste, o el <b>resultado de la curva
anterior</b> — para una serie que cambia lentamente), el rango (el de la ventana de ajuste, o ±k·Δ alrededor del gap de cada curva — ±k·HWHM
alrededor de su resonancia para un ajuste Kondo), y luego <i>Ajustar hasta converger</i> o el <b>mejor ajuste</b>.</li>
<li><b>Resultados</b>: una tabla (cada parámetro con su error, luego los derivados — FWHM, las temperaturas Kondo, Γ/Δ… —
con los suyos, rango, fondo, R², χ²/σ², estado; <i>Copiar tabla</i>), los ajustes
dibujados con trazo discontinuo en cada gráfico, y <i>Crear ventana</i>: cada parámetro frente al número de curva o — la flecha — frente al
<b>número de los nombres</b> (el primer número que difiere de un nombre al siguiente: p. ej. Δ frente a la temperatura de
"gap_1.5K_001.dat", "gap_3K_002.dat"…).</li>
</ol>
<how>
<p><b>Datos usados</b>: cada curva marcada, tal como se muestra en su ventana (o, para un archivo del explorador, el canal elegido tal como se lee
del archivo).  <b>Cálculo</b>: para cada curva <i>c</i> = 1, 2, … por turno, exactamente el ajuste de la ventana elegida
([[advanced.gap]] o [[advanced.kondo]]: mismo modelo, ensanchamientos, fondo, parámetros fijos, límites, pesos), desde los
valores iniciales <b>p</b><sub>c</sub><sup>(0)</sup> = estimados a partir de la curva <i>c</i>, o los valores de la ventana, o el resultado
<b>p̂</b><sub>c−1</sub> de la curva anterior; en el rango de la ventana o en ±<i>k</i>·Δ (±<i>k</i>·HWHM) alrededor del gap (de la
resonancia) estimado para la curva <i>c</i>.  <b>Resultado</b>: cada parámetro y magnitud derivada con su error estándar
(como en [[advanced.fit-results]]).  El <b>número de los nombres</b>: se comparan los nombres, y de cada uno se lee el primer número que
difiere entre ellos (p. ej. 1.5 y 3 en "gap_1.5K_001", "gap_3K_002").</p>
</how>
<example title="Δ(T)">
<p>Abra los espectros de una serie en temperatura, configure un ajuste del gap sobre la temperatura más baja (temperatura ajustada o escrita para cada
archivo), Ajuste múltiple de curvas con <i>previous curve's result</i>, mejor ajuste: Crear ventana ▸ frente al número de los nombres
da Δ frente a T, lista para compararla con la Δ(T) de BCS.</p>
</example>
<example title="La resonancia Kondo frente a la temperatura o el campo">
<p>Abra los espectros de una serie en temperatura (o en campo magnético) de un adátomo, configure un ajuste Kondo sobre uno de ellos (Fano o
Frota, con la temperatura escrita), Resonancia Kondo ▸ Ajuste múltiple de curvas: Crear ventana ▸ frente al número de los nombres
da la anchura Γ (y T_K, E_K, q…) frente a T o B — p. ej. el ensanchamiento de líquido de Fermi de la anchura, o el desdoblamiento
Zeeman ΔZ de las formas de línea desdobladas frente al campo.</p>
</example>
"""),
    'advanced.kondo': (
        '9f2bfe535d',
        'Ajuste Kondo',
        'Ajustar la resonancia Kondo de una impureza magnética: formas de línea de Lorentz, Fano y Frota, desdobladas por un campo, con ensanchamientos, y la temperatura Kondo.',
        """
<p><m>Procesamiento avanzado ▸ Resonancia Kondo ▸ Ajuste Kondo</m> — sobre una ventana de curvas, el corte espectral de un mapa de línea o de puerta o el
espectro de una rejilla — ajusta la resonancia Kondo de una impureza magnética (adátomo, molécula), como lo hace el ajuste del gap (parámetros,
Fijo, Límites, Inicializar, Ajustar hasta converger, <b>Mejor ajuste</b>, residuos, Copiar informe, Crear ventana).</p>
<h3>Kondo Model — la forma de línea R, ε = (E − E<sub>K</sub>)/Γ</h3>
<ul>
<li><b>Lorentziana</b> 1/(1 + ε²): un pico o un valle simétrico.</li>
<li><b>Fano</b> (q + ε)²/(1 + ε²) − 1: el efecto túnel hacia la resonancia interfiere con el efecto túnel hacia el sustrato — un pico
para |q| ≫ 1, un valle para q = 0, asimétrica para q ≈ ±1; Γ, la semianchura.</li>
<li><b>Frota</b> Re[e<sup>iφ</sup>·√(iΓ<sub>F</sub>/(E − E<sub>K</sub> + iΓ<sub>F</sub>))]: la forma de la resonancia Kondo según el
grupo de renormalización numérico, con colas más lentas que una lorentziana; φ, la fase de Fano; semianchura 2.542·Γ<sub>F</sub>.</li>
<li>Para un <b>campo magnético</b>: las resonancias de Fano y de Frota <b>desdobladas</b> en dos, separadas Δ<sub>Z</sub> (energía Zeeman).</li>
</ul>
<fig name="kondo">Formas de línea de Fano para q = 0, 1, 3 (escaladas) y la forma de Frota, a partir de los modelos Kondo del programa.</fig>
<p><i>Temperature &amp; Broadening</i>: ensanchamiento térmico (fijo o ajustado), ensanchamiento por lock-in (solo si está marcado), una rejilla
más fina — la anchura ajustada es la <b>intrínseca</b>.  <i>Fondo</i>: ninguno, constante, lineal, cuadrático, cúbico, u otra
curva × un factor.  <i>Mejor ajuste</i>: rangos ±k·HWHM (3, 5, 8, 12, 20) y la curva entera, varios inicios, y luego el fondo
de BIC más bajo.</p>
<h3>La temperatura Kondo</h3>
<p>Se dan tres convenciones: k<sub>B</sub>T<sub>K</sub> = HWHM (la anchura a T = 0, para T ≪ T<sub>K</sub>); la anchura de
<b>líquido de Fermi</b> a la temperatura T, FWHM = √((2π·k<sub>B</sub>T)² + (2·k<sub>B</sub>T<sub>K</sub>)²) (vacía cuando
la resonancia es más estrecha que π·k<sub>B</sub>T); para Frota, la anchura de <b>Jacob</b> (Phys. Rev. B 108, L161109 (2023)),
con la T<sub>K</sub> de Wilson.  Compare solo valores de T<sub>K</sub> de la misma convención.</p>
<how>
<p><b>Datos usados</b>: la curva tal como se muestra dentro del rango, con sus pesos.</p>
<p><b>Modelo</b>:</p>
<formula>G(V) = B(V) + A · [ R ⊗ (−∂f/∂E) ⊗ K<sub>lock-in</sub> ](V)</formula>
<p>con las formas de línea, ε = (<i>E</i> − <i>E</i><sub>K</sub>)/Γ:</p>
<formula>Lorentziana: R = 1/(1 + ε²) &nbsp;&nbsp; Fano: R = (q + ε)²/(1 + ε²) − 1 &nbsp;&nbsp; Frota: R = Re[ e<sup>iφ</sup> √( iΓ<sub>F</sub> / (E −
E<sub>K</sub> + iΓ<sub>F</sub>) ) ]</formula>
<formula>desdoblada por un campo: R(E) = ½ [ F(E − Δ<sub>Z</sub>/2) + F(E + Δ<sub>Z</sub>/2) ]</formula>
<p>(<i>F</i>, la forma de Fano o de Frota).  Las formas de línea se promedian exactamente sobre cada celda de la rejilla de energía (paso: la mitad —
más fina: un cuarto — de la separación de los puntos, como mucho una décima parte de la semianchura) a partir de sus primitivas, de modo que una resonancia
más estrecha que el paso de la rejilla sigue siendo correcta; luego se convolucionan con los núcleos térmico y del lock-in de [[advanced.gap]];
<i>B</i>(<i>V</i>), un polinomio (ajustado junto con ella) o <i>s</i> × otra curva.  El ajuste es de Levenberg–Marquardt
([[advanced.nonlinear]]); el mejor ajuste, como para el gap, con rangos ±<i>k</i>·HWHM.</p>
<p><b>Anchuras y temperaturas Kondo</b> (HWHM = Γ para Lorentz y Fano, √(3 + √12) Γ<sub>F</sub> = 2.542 Γ<sub>F</sub> para
Frota):</p>
<formula>k<sub>B</sub>T<sub>K</sub> = HWHM &nbsp;&nbsp;&nbsp; líquido de Fermi: T<sub>K</sub> = √( HWHM² − (π k<sub>B</sub>T)² ) / k<sub>B</sub> &nbsp;
(de FWHM = √((2πk<sub>B</sub>T)² + (2k<sub>B</sub>T<sub>K</sub>)²))</formula>
<formula>Jacob (Frota): HWHM(T) = √( a Δ<sub>K</sub>² + b Δ<sub>K</sub> √(Δ<sub>K</sub>² + τ²) + c τ² ), &nbsp; τ = π k<sub>B</sub>T, &nbsp;
T<sub>K</sub> = Δ<sub>K</sub> / (1.542 k<sub>B</sub>)</formula>
<p>con <i>a</i> = 1 + √3, <i>b</i> = 2 + √3, <i>c</i> = √3/2; Δ<sub>K</sub> se halla resolviendo esta ecuación para la HWHM
medida a <i>T</i> (sin valor cuando la resonancia es más estrecha que su anchura térmica).  <i>Crear ventana</i> da los datos
y el ajuste <b>menos el fondo</b> (la resonancia sola) y la forma de línea sin ensanchar junto a la ensanchada.</p>
</how>
"""),
}
