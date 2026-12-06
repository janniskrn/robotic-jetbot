"""Overlay picture of the web cockpit, drawn in its own process: camera frames in on stdin, JPEGs out on stdout.

Started by streamer.OverlayWorker as a child process. For each frame it draws situation.picture (the color-mask
overlay of lane and cups) plus the parking lot's tape (park_mask.draw), and JPEG-encodes the result. The drawing is
pure Python; in its own process it runs on another core and does not hold the driving loop's interpreter lock.

Protocol on the pipes (blocking, one answer per frame, little-endian):
    in:  height and width (two uint32), then height * width * 3 bytes of BGR pixels
    out: the JPEG's length (uint32), then the JPEG
The process ends when stdin closes.
"""

import struct
import sys

import numpy as np

import park_mask
import situation
from streamer import encode

HEADER = struct.Struct('<II')  # height, width


def main():
    """Reads frames from stdin and writes their overlay JPEGs to stdout (protocol: module docstring) until stdin
    closes"""
    source, sink = sys.stdin.buffer, sys.stdout.buffer
    while True:
        header = source.read(HEADER.size)
        if len(header) < HEADER.size:
            return  # the cockpit closed the pipe
        height, width = HEADER.unpack(header)
        data = source.read(height * width * 3)
        if len(data) < height * width * 3:
            return
        frame = np.frombuffer(data, np.uint8).reshape(height, width, 3)
        jpeg = encode(park_mask.draw(situation.picture(frame), frame))  # the lot's tape in orange
        sink.write(struct.pack('<I', len(jpeg)) + jpeg)
        sink.flush()


if __name__ == '__main__':
    main()
