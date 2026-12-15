# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""User manual: Movies — making a movie of image windows, and the movie window with its tools."""

from .markup import page

CHAPTER = page(
    "movies", "Movies",
    "Series of images played one after the other: making them, playing them, processing every frame.",
    """
<p>A movie is a series of images of the same area — e.g. scans taken one after the other to follow a change, or maps at
successive biases.  The program makes movies of image windows and saves them as <code>.mpp</code> files (its own
format: the frames and the window's settings).</p>
""",
    children=[
        page("movies.create", "Create a movie",
             "Choose image windows as frames, preview the movie, and write it.",
             """
<p><m>Process ▸ Movie ▸ Create Movie</m> (Image tool bar ▸ the film strip) opens <i>Create movie from images</i>, its three
columns in the order of the work, from left to right:</p>
<ol>
<li><i>Current frame</i>: the image chosen and where it comes from.  <i>Select…</i> chooses it among the image windows (the
active image at first); <i>Add to movie</i> adds it at the end; <i>Multiple add…</i> adds several images at once, in the
order clicked.  Each frame is the image as shown (its channel, with its processing).</li>
<li><i>Last frame added</i>: the frame added last, where it comes from and the number of frames (<i>Remove</i> takes it
out); <i>Movie preview</i> plays the frames (<i>Delay between frames</i>, 1 s at first).</li>
<li><i>Movie file</i> (under the columns): <i>Change file…</i> chooses the movie file (<code>MOVIE_1.mpp</code> at
first).</li>
<li><i>OK</i> (two frames at least) writes the movie file and opens it in a movie window.</li>
</ol>
<note>Frames with another number of pixels than the first are resampled to its pixels; the movie has the first frame's
scan size.</note>
<how>
<p><b>Data taken</b>: each image window chosen, as displayed — the channel shown, with its processing applied — in the
order added.  <b>Computation</b>: the values are copied as they are, frame <i>f</i> = 1 … <i>F</i>:
<i>z</i><sup>(f)</sup><sub>i,j</sub>.  A frame with other numbers of pixels than the first is resampled to the first's
<i>N</i><sub>x</sub> × <i>N</i><sub>y</sub> as Redimension does ([[process.geometry]]: linear interpolation when enlarged,
area-weighted mean when reduced); its notes say so.  <b>Result</b>: a movie in the first frame's frame (size, offsets,
angle) and unit; the delay only sets the playing speed.</p>
</how>
""",
             where=("Process ▸ Movie ▸ Create Movie",),
             code=("yispm/gui/movie.py (CreateMovieDialog)", "yispm/processing/movie.py", "yispm/core/session.py")),
        page("movies.window", "The movie window and its tools",
             "Play, pause, step through frames; process every frame; average frames; remove frames; frames to images.",
             """
<p>A movie window shows the frames one at a time: ⏮ first, ⏪ previous, ▶/⏸ play / pause, ⏩ next, ⏭ last, <i>Loop</i>, the
slider, <i>Frame k / N</i>, the <i>Delay</i>, and the <i>Frame</i> box above the image.</p>
<h3>Image tools on a movie</h3>
<p>2D / 3D view, palette, colour and scale bars, Derivative, Derivative advanced, Nonlinear filters, Equalize, Flatten,
Smooth, Global / Local plane, Fit 2nd and Polynomial fit — the processing applies to <b>every frame</b>; Rotate, Mirror (horizontal,
vertical) and Zoom (every frame, a new movie); Duplicate; Recalibrate an image; 2D FFT and Profile (the frame shown; a
profile follows the frames as they play); Find Maximum and Minimum (the frame shown: drag an area — its maximum and
minimum are found again there at each frame, also as the movie plays).  The other image tools are greyed out.  <i>Palette range</i> ([[files.representation]]): each frame its own colour range (<i>Fit to
frame</i>) or one range for the whole movie (<i>Fit to movie</i>: the contrast stays from frame to frame).</p>
<h3>Movie tools</h3>
<ul>
<li><m>Process ▸ Movie ▸ Average Frames</m>: the mean of every frame as displayed, one image in a new window (e.g. to
average out noise of repeated scans).</li>
<li><m>Process ▸ Movie ▸ Remove Frames</m>: the current frame, from it to the last, or from the first to it — <i>Apply</i>
removes them, OK applies and closes, Cancel puts the movie back.</li>
<li><m>Process ▸ Movie ▸ Frame to Image</m>: the frame shown, alone in a new image window (with the movie's processing);
<m>All Frames to Images</m>: each frame in its own image window.</li>
</ul>
<p>Movie files open with File ▸ Open and the data browser; File ▸ Save As ▸ Movie saves a movie window again; sessions keep
movie windows as <code>.mpp</code> files.</p>
<how>
<p><b>Data taken</b>: every frame as displayed (the movie's processing applied to each), <i>z</i><sup>(f)</sup>,
<i>f</i> = 1 … <i>F</i>, all with the same pixels.</p>
<p><b>Processing a movie</b>: each tool's formula (see its page) is applied to every frame on its own — e.g. a Global plane
fits and subtracts its own plane from each frame.</p>
<p><b>Average Frames</b>, pixel by pixel over the <i>F</i><sub>i,j</sub> frames with data there:</p>
<formula>z̄<sub>i,j</sub> = (1/F<sub>i,j</sub>) Σ<sub>f</sub> z<sup>(f)</sup><sub>i,j</sub></formula>
<p>Averaging <i>F</i> frames of uncorrelated noise of standard deviation σ leaves σ/√<i>F</i>; drift between frames blurs
the average — align the images first if they moved ([[process.average-images]] does it).  <b>Remove Frames</b>, <b>Frame
to Image</b>: the frames are taken out or copied unchanged.  <i>Fit to movie</i> only spreads the colours over the lowest
and highest value of all frames (the data are not changed).</p>
</how>
""",
             where=("Process ▸ Movie ▸ Average Frames", "Process ▸ Movie ▸ Remove Frames",
                    "Process ▸ Movie ▸ Frame to Image", "Process ▸ Movie ▸ All Frames to Images"),
             code=("yispm/gui/movie.py (MovieWindow, RemoveFramesDialog)", "yispm/processing/movie.py")),
    ])
