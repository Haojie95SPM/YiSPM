# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Movies: images shown one after the other (Image tool bar ▸ Movie, ``.mpp`` files).

A movie is a :class:`~yispm.core.data.MovieData`: one channel per frame, all of one shape, in the order played,
sharing the first frame's scan frame.  No GUI code here: the movie window is :mod:`yispm.gui.movie`.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np

from ..core.data import Channel, ImageData, MovieData, plain_image
from . import geometry
from .spectra import nanmean

MOVIE_FORMAT = "Movie"  # source_format of the movies made here
_MOVIE_INFO = ("Frames", "Frames from")  # info of a movie (not of its frames)


def make_movie(frames: list[ImageData], name: str, source_path: str | Path, frame_delay: float = 1.0) -> MovieData:
    """A movie of ``frames`` (images of one channel each, e.g. the displayed channel of image windows with
    their processing), in that order, ``frame_delay`` seconds apart when played.

    The movie has the first frame's scan frame (size, offsets, axes...).  A frame of another number of pixels
    is resampled to the first one's (as Redimension: interpolated, or averaged when reduced); its notes say so.
    """
    if not frames:
        raise ValueError("A movie needs at least one frame")
    first = frames[0]
    rows, cols = first.shape
    channels = []
    for frame in frames:
        channel = frame.channels[0]
        data = np.asarray(channel.data, dtype=float)
        meta = {**channel.meta, "Frame": str(channel.meta.get("Frame", frame.name)), "Frame size": frame.summary()}
        if data.shape != (rows, cols):
            meta["Resampled"] = f"{data.shape[1]}×{data.shape[0]} → {cols}×{rows} px (the first frame's)"
            data = geometry.redimension(data, rows, cols)
        channels.append(dataclasses.replace(channel, data=np.array(data, dtype=float), meta=meta))
    movie = MovieData(name=name, source_path=Path(source_path), source_format=MOVIE_FORMAT, channels=channels,
                      x_size=first.x_size, y_size=first.y_size, x_offset=first.x_offset, y_offset=first.y_offset,
                      angle=first.angle, xy_unit=first.xy_unit, axes=first.axes, origin=first.origin,
                      frame_delay=float(frame_delay))
    return with_frames(movie, channels)


def with_frames(movie: MovieData, channels: list[Channel]) -> MovieData:
    """``movie`` with the frames ``channels`` (its notes: how many, where they came from)."""
    movie = dataclasses.replace(movie, channels=list(channels))
    names = [movie.frame_name(k) for k in range(len(channels))]
    info = {**movie.info, "Frames": len(channels), "Frames from": "; ".join(names)}
    return dataclasses.replace(movie, info=info, metadata={**movie.metadata, "Frames": names})


def remove_frames(movie: MovieData, indices) -> MovieData:
    """``movie`` without the frames ``indices`` (0 = the first); at least one frame must stay."""
    drop = {int(k) for k in indices}
    kept = [c for k, c in enumerate(movie.channels) if k not in drop]
    if not kept:
        raise ValueError("A movie must keep at least one frame")
    return with_frames(movie, kept)


def frame_image(movie: MovieData, index: int) -> ImageData:
    """Frame ``index`` (0 = the first) alone, as an image "… (frame k)" in the movie's scan frame."""
    info = {key: value for key, value in movie.info.items() if key not in _MOVIE_INFO}
    info.update({"Frame of": movie.name, "Frame": f"{index + 1} of {len(movie.channels)}: {movie.frame_name(index)}"})
    return dataclasses.replace(plain_image(movie), name=f"{movie.name} (frame {index + 1})",
                               channels=[movie.channels[index]], info=info,
                               metadata={key: value for key, value in movie.metadata.items() if key != "Frames"})


def average_frames(frames: list[np.ndarray]) -> np.ndarray:
    """The mean of ``frames`` (2D arrays of one shape) pixel by pixel, missing values left out."""
    if not frames:
        raise ValueError("No frame to average")
    shapes = {np.shape(frame) for frame in frames}
    if len(shapes) > 1:
        raise ValueError("The frames have different sizes")
    return nanmean(np.stack([np.asarray(frame, dtype=float) for frame in frames]), axis=0)
