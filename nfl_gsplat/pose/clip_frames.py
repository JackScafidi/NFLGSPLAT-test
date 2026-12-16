"""Frame numbers across the two clips, under 05o's clip offset.

05o (pose.clip_offset) writes ``offset`` so that sideline frame ``f`` sits beside endzone frame
``f + offset``. Going the other way, endzone frame ``g`` sits beside sideline frame ``g - offset``.
A stage that can start from either camera (08r and 08s take ``--cam``) must take the sign from the
camera it starts from; always adding the offset puts every endzone-based read 2 x offset frames off
(30 frames, half a second, on play 1).
"""
from __future__ import annotations


def other_camera_frame(frame, cam: str, offset: int):
    """The other camera's frame beside ``cam``'s ``frame``: ``frame + offset`` from the sideline,
    ``frame - offset`` from the endzone. Works on ints and integer arrays alike."""
    if cam == "sideline":
        return frame + offset
    if cam == "endzone":
        return frame - offset
    raise ValueError(f"camera {cam!r} is neither 'sideline' nor 'endzone'; the clip offset relates only those two")
