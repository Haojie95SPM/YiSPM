# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Spanish (Español): the pages of :mod:`yispm.gui.manual.ch_movies`.
Each page: (the fingerprint of the English page, title, summary, body) — see
:mod:`yispm.gui.manual.translation`."""

PAGES = {
    'movies': (
        '68eb5105fd',
        'Películas',
        'Series de imágenes reproducidas una tras otra: cómo crearlas, reproducirlas y procesar cada fotograma.',
        """
<p>Una película es una serie de imágenes de la misma área (p. ej. escaneos tomados uno tras otro para seguir un cambio, o mapas
a voltajes bias sucesivos).  El programa crea películas a partir de ventanas de imagen y las guarda como archivos <code>.mpp</code>
(su formato propio: los fotogramas y la configuración de la ventana).</p>
"""),
    'movies.create': (
        '626566f1fa',
        'Crear una película',
        'Elija las ventanas de imagen que serán fotogramas, previsualice la película y escriba su archivo.',
        """
<p><m>Procesar ▸ Película ▸ Crear película</m> (barra de herramientas de imagen ▸ la tira de película) abre <i>Crear película a partir de imágenes</i>, con sus tres columnas en el
orden del trabajo, de izquierda a derecha:</p>
<ol>
<li><i>Fotograma actual</i>: la imagen elegida y su procedencia.  <i>Seleccionar…</i> la elige entre las ventanas de imagen (al principio, la
imagen activa); <i>Añadir a la película</i> la añade al final; <i>Adición múltiple…</i> añade varias imágenes a la vez, en el orden en que se
hace clic en ellas.  Cada fotograma es la imagen tal como se muestra (su canal, con su procesamiento).</li>
<li><i>Último fotograma añadido</i>: el último fotograma añadido, su procedencia y el número de fotogramas (<i>Eliminar</i> lo quita);
<i>Vista previa de la película</i> reproduce los fotogramas (<i>Retardo entre fotogramas</i>, 1 s al principio).</li>
<li><i>Archivo de la película</i> (bajo las columnas): <i>Cambiar archivo…</i> elige el archivo de la película (al principio,
<code>MOVIE_1.mpp</code>).</li>
<li><i>Aceptar</i> (con dos fotogramas como mínimo) escribe el archivo de la película y lo abre en una ventana de película.</li>
</ol>
<note>Los fotogramas con un número de píxeles distinto del primero se remuestrean a los píxeles de este; la película tiene el tamaño de
escaneo del primer fotograma.</note>
<how>
<p><b>Datos usados</b>: cada ventana de imagen elegida, tal como se muestra (el canal mostrado, con su procesamiento aplicado), en el
orden en que se añadieron.  <b>Cálculo</b>: los valores se copian tal cual, fotograma <i>f</i> = 1 … <i>F</i>:
<i>z</i><sup>(f)</sup><sub>i,j</sub>.  Un fotograma con otro número de píxeles que el primero se remuestrea a los
<i>N</i><sub>x</sub> × <i>N</i><sub>y</sub> del primero, como lo hace Redimensionar ([[process.geometry]]: interpolación lineal al ampliar,
media ponderada por el área al reducir); sus notas lo indican.  <b>Resultado</b>: una película en el marco (tamaño, desplazamientos,
ángulo) y la unidad del primer fotograma; el retardo solo fija la velocidad de reproducción.</p>
</how>
"""),
    'movies.window': (
        'fef4acf940',
        'La ventana de película y sus herramientas',
        'Reproducir, pausar y recorrer fotogramas; procesar cada fotograma; promediar fotogramas; eliminar fotogramas; fotogramas a imágenes.',
        """
<p>Una ventana de película muestra los fotogramas de uno en uno: ⏮ primero, ⏪ anterior, ▶/⏸ reproducir / pausa, ⏩ siguiente, ⏭ último,
<i>Repetir</i>, el control deslizante, <i>Fotograma k / N</i>, el <i>Retardo</i> y el cuadro <i>Fotograma</i> encima de la imagen.</p>
<h3>Herramientas de imagen en una película</h3>
<p>Vista 2D / 3D, paleta, barras de color y de escala, Derivada, Derivada avanzada, Filtros no lineales, Ecualizar, Aplanar,
Suavizar, Plano global / local, Ajustar 2.º orden y Ajuste polinómico: el procesamiento se aplica a <b>cada fotograma</b>; Rotar, Espejo
(horizontal, vertical) y Zoom (cada fotograma, una película nueva); Duplicar; Recalibrar una imagen; FFT 2D y Perfil (el fotograma
mostrado; un perfil sigue a los fotogramas mientras se reproducen); Buscar máximo y mínimo (el fotograma mostrado: arrastre un área;
su máximo y su mínimo se vuelven a buscar ahí en cada fotograma, también mientras se reproduce la película).  Las demás herramientas
de imagen aparecen atenuadas.  <i>Rango de la paleta</i> ([[files.representation]]): cada fotograma con su propio rango de color (<i>Ajustar al
fotograma</i>) o un único rango para toda la película (<i>Ajustar a la película</i>: el contraste se mantiene de un fotograma a otro).</p>
<h3>Herramientas de película</h3>
<ul>
<li><m>Procesar ▸ Película ▸ Promediar fotogramas</m>: la media de todos los fotogramas tal como se muestran, como una imagen en una ventana nueva
(p. ej. para promediar el ruido de escaneos repetidos).</li>
<li><m>Procesar ▸ Película ▸ Eliminar fotogramas</m>: el fotograma actual, desde este hasta el último, o desde el primero hasta este;
<i>Aplicar</i> los elimina, Aceptar aplica y cierra, Cancelar deja la película como estaba.</li>
<li><m>Procesar ▸ Película ▸ Fotograma a imagen</m>: el fotograma mostrado, solo, en una ventana de imagen nueva (con el procesamiento de la película);
<m>Todos los fotogramas a imágenes</m>: cada fotograma en su propia ventana de imagen.</li>
</ul>
<p>Los archivos de película se abren con Archivo ▸ Abrir y con el Explorador de datos; Archivo ▸ Guardar como ▸ Película vuelve a guardar una ventana de película; las sesiones
conservan las ventanas de película como archivos <code>.mpp</code>.</p>
<how>
<p><b>Datos usados</b>: cada fotograma tal como se muestra (con el procesamiento de la película aplicado a cada uno), <i>z</i><sup>(f)</sup>,
<i>f</i> = 1 … <i>F</i>, todos con los mismos píxeles.</p>
<p><b>Procesamiento de una película</b>: la fórmula de cada herramienta (véase su página) se aplica a cada fotograma por separado; p. ej. un Plano global
ajusta y resta su propio plano de cada fotograma.</p>
<p><b>Promediar fotogramas</b>, píxel a píxel sobre los <i>F</i><sub>i,j</sub> fotogramas que tienen datos ahí:</p>
<formula>z̄<sub>i,j</sub> = (1/F<sub>i,j</sub>) Σ<sub>f</sub> z<sup>(f)</sup><sub>i,j</sub></formula>
<p>Al promediar <i>F</i> fotogramas con ruido no correlacionado de desviación estándar σ queda σ/√<i>F</i>; la deriva entre fotogramas desenfoca
el promedio: alinee primero las imágenes si se han movido ([[process.average-images]] lo hace).  <b>Eliminar fotogramas</b>, <b>Fotograma
a imagen</b>: los fotogramas se quitan o se copian sin cambios.  <i>Ajustar a la película</i> solo reparte los colores entre el valor más bajo
y el más alto de todos los fotogramas (los datos no cambian).</p>
</how>
"""),
}
