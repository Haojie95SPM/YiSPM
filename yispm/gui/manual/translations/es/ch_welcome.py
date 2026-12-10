# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Spanish (Español): the pages of :mod:`yispm.gui.manual.ch_welcome`.
Each page: (the fingerprint of the English page, title, summary, body) — see
:mod:`yispm.gui.manual.translation`."""

PAGES = {
    'welcome': (
        'fcc81bdb7f',
        'Bienvenido a YiSPM',
        'Software para leer, mostrar, procesar y analizar datos de microscopía de sonda de barrido.',
        """
<p><b>YiSPM</b> lee los datos de los microscopios de sonda de barrido —<b>microscopía de efecto túnel de barrido</b>
(STM), <b>espectroscopía de efecto túnel de barrido</b> (STS) y <b>microscopía de fuerza atómica</b> (AFM)— a partir de
los formatos de archivo de muchos instrumentos, los muestra en ventanas que usted puede disponer libremente y ofrece
las herramientas para nivelarlos, filtrarlos, medirlos, ajustarlos y presentarlos.  La lista de los formatos de archivo
que lee está en <m>Ayuda ▸ Formatos de archivo compatibles</m>.</p>
<p><credit>YiSPM está inspirado en el software WSxM, de renombre mundial (<a href='{{WSXM_URL}}'>{{WSXM_URL}}</a>).</credit></p>


<h3>Qué puede hacer con él</h3>
<ul>
<li><b>Explorar y abrir datos</b>: el [[files.browser]] muestra vistas previas de cada archivo de una carpeta, ya
nivelados si lo desea, y marca en las imágenes dónde se midieron espectros.</li>
<li><b>Ver imágenes</b> (topografía, corriente, mapas dI/dV, canales de AFM) en 2D o 3D, con paletas, escalas de color,
barras de escala y ejes listos para una publicación: véanse [[windows.image]] y [[display]].</li>
<li><b>Procesar imágenes</b>: planos, aplanado de las líneas de escaneo, filtros, filtrado de Fourier, zooms, perfiles,
rotaciones, máscaras y reparaciones: véase [[process]].</li>
<li><b>Analizar imágenes</b>: rugosidad, granos e islas, terrazas y alturas de escalón, correlaciones: véase
[[analysis]].</li>
<li><b>Trabajar con espectros</b> (I(V), dI/dV, Z(V), curvas de fuerza y de desplazamiento de frecuencia): derivadas,
normalizaciones, calibraciones del desplazamiento del voltaje bias y del lock-in, promedios: véase [[curves]].</li>
<li><b>Explorar la espectroscopía en rejilla y en línea</b>: mapas a cada voltaje bias, el espectro de cualquier punto,
cortes, gráficos en cascada: véanse [[windows.grid]] y [[windows.line]].</li>
<li><b>Ajustar y modelar</b>: funciones lineales, polinómicas, no lineales y propias; gaps superconductores;
resonancias Kondo; picos y líneas base: véase [[advanced]].</li>
<li><b>Imágenes espectroscópicas avanzadas</b>: STS e imágenes dependientes de la puerta, interferencia de
cuasipartículas (QPI), corrección de deriva de Lawler–Fujita, análisis de fase geométrica, mapas espectroscópicos,
deconvolución de fuerzas en ncAFM y KPFM.</li>
<li><b>Compartir los resultados</b>: copiar imágenes y gráficos vectoriales en presentaciones y números en hojas de
cálculo; guardar imágenes, archivos de datos y sesiones completas: véanse [[files.clipboard]], [[files.save-as]] y
[[files.sessions]].</li>
</ul>

<tip>¿Es nuevo en el programa?  Lea primero [[start]]: muestra la ventana principal y recorre tres ejemplos breves
—una imagen, un espectro y una espectroscopía en rejilla— desde la apertura del archivo hasta el resultado final.</tip>

<p><b>YiSPM es software de código abierto</b> (Licencia Pública General de GNU, v3): puede usarse, estudiarse,
modificarse y compartirse libremente, con cualquier fin; las copias y las versiones modificadas que se compartan deben
mantenerse bajo la misma licencia, con su código fuente y los avisos de derechos de autor del autor.  Si contribuye a su
investigación publicada, cítelo, junto con el software que lo inspiró: véase [[reference.about]].</p>

<p><b>Sus comentarios son bienvenidos.</b>  Las sugerencias, preguntas e informes de errores ayudan a mejorar aún más el
programa, y el autor lee cada mensaje: <m>Ayuda ▸ Comentarios e informes de errores</m>, o véase [[reference.feedback]].</p>

<h3>Contenido</h3>
<contents/>
"""),
    'welcome.manual': (
        'ae4bac2ae2',
        'Cómo usar este manual',
        'El índice, la búsqueda, los enlaces y cómo leer una página.',
        """
<p>Esta ventana es el manual.  Permanece abierta junto al programa (o detrás de él) mientras usted prueba lo que lee;
vuelva a abrirla con <m>Ayuda ▸ Manual del usuario</m> o <k>F1</k>.</p>
<h3>Cómo encontrar una página</h3>
<ul>
<li><b>Índice</b> (izquierda): los capítulos en negrita, cada uno con sus páginas.  Haga clic en una página para
leerla; sitúe el puntero sobre ella para ver un resumen de una línea.</li>
<li><b>Búsqueda</b> (encima del índice, <k>Ctrl+F</k>): escriba una o varias palabras; el índice conserva solo las
páginas que contienen <i>todas</i> las palabras, y las palabras se resaltan en amarillo en la página.  <k>Enter</k>
abre la primera página encontrada y <k>Esc</k> borra la búsqueda.  Busque el nombre de una herramienta ("aplanar"),
una magnitud ("altura de escalón"), el nombre de un menú ("Configuración"), una palabra de una ventana
("Saturar")…</li>
<li>Los <b>enlaces</b> (azules) llevan a otras páginas; <b>Atrás</b> / <b>Adelante</b> (<k>Alt+Left</k> /
<k>Alt+Right</k>) recorren las páginas que ha leído; <b>Contenido</b> va a la primera página.</li>
<li><b>Página anterior</b> / <b>Página siguiente</b> (<k>Ctrl+Page Up</k> / <k>Ctrl+Page Down</k>) siguen el índice,
de modo que el manual puede leerse de principio a fin como un libro.</li>
<li><b>A−</b> / <b>A+</b> (o <k>Ctrl</k> + rueda del ratón) cambian el tamaño del texto.  La ventana recuerda su
posición, el tamaño del texto y la última página que leyó.</li>
</ul>
<h3>Cómo se organiza una página</h3>
<p>Cada página sobre una herramienta sigue el mismo esquema:</p>
<ol>
<li>un <b>resumen</b> de una línea bajo el título;</li>
<li><b>Dónde encontrarlo</b>: los elementos de menú, con el icono del botón de la barra de herramientas y el atajo de
teclado; los iconos son los de su programa;</li>
<li>qué hace la herramienta y <b>cómo usarla</b>, paso a paso, con sus opciones;</li>
<li><b>Cómo funciona</b> (recuadro gris): el método interno, escrito con detalle para que sepa exactamente qué se hizo
con sus datos: <b>los datos usados</b> (qué valores, qué píxeles o puntos, qué canal), <b>el cálculo</b> con sus
fórmulas escritas explícitamente (los símbolos son los de [[welcome.conventions]]) y <b>el resultado</b> (qué se
muestra o se escribe, y en qué unidad);</li>
<li><b>Ejemplos</b> (recuadros verdes; algunos con imágenes generadas por las propias funciones del programa sobre
datos sintéticos), <b>consejos</b> (azules) y <b>notas</b> (naranja: límites y errores frecuentes);</li>
<li><b>Véase también</b> y <b>En el código</b>: los archivos del programa donde está escrita la herramienta (para
quienes trabajan en el propio programa; véase [[reference.code]]).</li>
</ol>
<note>Las dos páginas [[reference.menus]] y [[reference.toolbars]] se generan a partir del programa en ejecución cada
vez que se muestran: enumeran cada elemento de menú y cada botón de la barra de herramientas con su icono, atajo y
descripción, y enlazan cada uno con la página que lo explica.</note>
"""),
    'welcome.conventions': (
        '9fdb5d3705',
        'Convenciones y términos usados',
        'Cómo se escriben los menús, las teclas y los botones, y las palabras que el manual usa para las ventanas y los datos.',
        """
<h3>Convenciones de escritura</h3>
<table cellspacing="0" cellpadding="4">
<tr><td><m>Procesar ▸ Plano ▸ Plano global</m></td><td>un elemento de menú: el menú, luego los submenús y después el elemento</td></tr>
<tr><td><k>Ctrl+D</k></td><td>una tecla o una combinación de teclas</td></tr>
<tr><td><i>Crear ventana</i></td><td>un botón, una casilla o una opción de una ventana</td></tr>
<tr><td>Barra de herramientas de imagen ▸ Plano</td><td>un botón de una barra de herramientas</td></tr>
</table>
<h3>Términos usados</h3>
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><b>Área de trabajo</b></td><td>la zona gris de la ventana principal que contiene las ventanas de datos y los
exploradores de datos.</td></tr>
<tr><td valign="top"><b>Ventana de datos</b></td><td>una ventana que muestra un conjunto de datos: una imagen, curvas, una
espectroscopía en rejilla o en línea, una película… (véase [[windows]]).</td></tr>
<tr><td valign="top"><b>Ventana activa</b></td><td>la ventana de datos en la que se hizo clic por última vez (su barra de título
aparece resaltada).  Los menús y las barras de herramientas actúan sobre ella.</td></tr>
<tr><td valign="top"><b>Gráfico en el que se hizo clic por última vez</b></td><td>una ventana puede contener varios gráficos (p. ej. el
mapa y el espectro de una rejilla): los comandos de copiar, guardar y de la barra de herramientas actúan sobre aquel en el que
hizo clic por última vez.</td></tr>
<tr><td valign="top"><b>Mapa</b></td><td>una imagen de valores: una imagen de escaneo, o el mapa de una espectroscopía en
rejilla o en línea.
</td></tr>
<tr><td valign="top"><b>Canal</b></td><td>una señal medida de un archivo (Z, corriente, dI/dV, amplitud, fase…), a menudo en
sentido de ida y de vuelta.</td></tr>
<tr><td valign="top"><b>Barrido</b></td><td>la magnitud que se varía durante un espectro (voltaje bias, Z, tiempo…) y sus valores.</td></tr>
<tr><td valign="top"><b>Tal como se muestra</b></td><td>los datos con el procesamiento de la ventana aplicado (plano, filtros…), en el
canal y el sentido mostrados: lo que toman la mayoría de las herramientas, véase [[start.concepts]].</td></tr>
<tr><td valign="top"><b>Barra de procesamiento</b></td><td>la línea situada en la parte superior de cada ventana de datos que enumera, en orden, lo que se ha
hecho a los datos mostrados.</td></tr>
<tr><td valign="top"><b>Ventana nueva</b> / <b>en el mismo lugar</b></td><td>algunas herramientas abren su resultado en una ventana nueva (la
primera queda sin cambios), otras modifican la propia ventana (Deshacer vuelve atrás).</td></tr>
</table>
<p>Los términos físicos (dI/dV, punto de consigna, lock-in, pico de Bragg, CDW…) se explican en el [[reference.glossary]].</p>
<h3>Símbolos usados en las fórmulas</h3>
<p>Los recuadros <i>Cómo funciona</i> escriben los cálculos con estos símbolos:</p>
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><i>z</i><sub>i,j</sub></td><td>el valor del píxel de la columna <i>i</i> (a lo largo de X, la dirección rápida de
escaneo, 0 … <i>N</i><sub>x</sub> − 1 desde la izquierda) de la línea de escaneo <i>j</i> (0 … <i>N</i><sub>y</sub> − 1) de una imagen
tal como se muestra; <i>z</i>′ es el valor tras la herramienta.  Las líneas se cuentan desde la parte superior de la imagen salvo que una fórmula indique
lo contrario.</td></tr>
<tr><td valign="top"><i>N</i><sub>x</sub>, <i>N</i><sub>y</sub>, <i>N</i></td><td>el número de columnas, de líneas y
de píxeles (o puntos) <b>con datos</b> que toma el cálculo.</td></tr>
<tr><td valign="top">Δ<i>x</i>, Δ<i>y</i></td><td>el tamaño de un píxel a lo largo de X y de Y (ancho del marco / <i>N</i><sub>x</sub>,
alto / <i>N</i><sub>y</sub>); <b>r</b> = (<i>x</i>, <i>y</i>) una posición en la muestra.</td></tr>
<tr><td valign="top"><i>x</i><sub>k</sub>, <i>y</i><sub>k</sub></td><td>los puntos de una curva, <i>k</i> = 0 … <i>n</i> − 1
(<i>x</i>: el barrido —voltaje bias <i>V</i>, Z, tiempo, distancia—; <i>y</i>: el valor —corriente <i>I</i>, <i>g</i> =
d<i>I</i>/d<i>V</i>…).</td></tr>
<tr><td valign="top">Σ, ⟨ ⟩</td><td>una suma, y una media ⟨<i>z</i>⟩ = (1/<i>N</i>) Σ <i>z</i>, sobre los píxeles o puntos
tomados (los que tienen datos).</td></tr>
<tr><td valign="top">σ</td><td>la desviación estándar σ = √(⟨<i>z</i>²⟩ − ⟨<i>z</i>⟩²) (dividida entre <i>N</i>, no
<i>N</i> − 1, salvo que se indique lo contrario).</td></tr>
<tr><td valign="top">med, MAD, σ̂</td><td>la mediana; la desviación absoluta mediana MAD = med |<i>z</i> − med <i>z</i>|;
y la <b>desviación estándar robusta</b> σ̂ = 1.4826 × MAD, igual a σ para ruido gaussiano pero que no se infla por picos espurios,
escalones o adsorbatos.</td></tr>
<tr><td valign="top">mínimos cuadrados</td><td>los parámetros <i>p</i> de un modelo <i>f</i> que minimizan χ² = Σ
[<i>y</i><sub>k</sub> − <i>f</i>(<i>x</i><sub>k</sub>; <i>p</i>)]² (con pesos <i>w</i><sub>k</sub> cuando se indica:
Σ <i>w</i><sub>k</sub> [ … ]²).</td></tr>
<tr><td valign="top"><i>F</i>(<b>k</b>), FFT</td><td>la transformada de Fourier discreta calculada mediante la transformada rápida de
Fourier: <i>F</i>(<i>k</i><sub>u</sub>, <i>k</i><sub>v</sub>) = Σ<sub>i,j</sub> <i>z</i><sub>i,j</sub>
exp[−2πi (<i>u i</i>/<i>N</i><sub>x</sub> + <i>v j</i>/<i>N</i><sub>y</sub>)], con <i>k</i><sub>u</sub> = <i>u</i>/(<i>N</i><sub>x</sub>Δ<i>x</i>) (en
1/longitud de onda; × 2π en la convención 2π/longitud de onda).</td></tr>
<tr><td valign="top">*, ⊗</td><td>una convolución: (<i>f</i> * <i>g</i>)(<i>x</i>) = ∫ <i>f</i>(<i>x</i>′) <i>g</i>(<i>x</i> −
<i>x</i>′) d<i>x</i>′ (una suma para datos muestreados).</td></tr>
<tr><td valign="top">sin datos</td><td>un píxel o punto sin valor (un escaneo detenido antes de tiempo, una esquina enmascarada o recortada):
se excluye de toda suma, media, mediana y ajuste, y queda sin datos en el resultado.</td></tr>
</table>
"""),
}
