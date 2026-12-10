# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Spanish (Español): the pages of :mod:`yispm.gui.manual.ch_advanced`.
Each page: (the fingerprint of the English page, title, summary, body) — see
:mod:`yispm.gui.manual.translation`."""

PAGES = {
    'advanced': (
        '79693802d8',
        'Procesamiento avanzado',
        'Ajuste, picos y líneas base, gaps superconductores, resonancias Kondo, STS e imágenes dependientes de la puerta, QPI, corrección de deriva, análisis de fase geométrica, mapas espectroscópicos, ncAFM y paletas.',
        """
<p>Las herramientas del menú <m>Procesamiento avanzado</m>.  La mayoría abre una <b>ventana propia</b> junto a los datos (la
ventana de datos no se modifica) y sus resultados se abren como ventanas nuevas con <i>Crear ventana</i>.  Cada figura de estas
ventanas (GPA, Lawler–Fujita, los residuos y las curvas de muestra de los ajustes, la vista previa del Analizador de picos,
los mapas espectroscópicos, la deconvolución del desplazamiento de frecuencia, KPFM) tiene su propio <i>Crear ventana</i> en
su esquina inferior izquierda, visible solo mientras el ratón está sobre ella: lo que muestra la figura, en una ventana
propia.  Las ventanas de ajuste dibujan su rango (una banda azul) y su ajuste en el gráfico de la ventana de curvas a la que
pertenecen; solo puede haber una de estas herramientas a la vez por ventana de curvas.</p>
<p>Las ventanas de ajuste comparten un mismo diseño: el rango ajustado en el gráfico, valores iniciales obtenidos de los datos,
parámetros fijos y límites, iteraciones, parámetros con sus errores, estadísticas, residuos, <i>Copiar informe</i> y <i>Crear ventana</i>.
[[advanced.fit-results]] explica cómo leer sus resultados.</p>
"""),
}
