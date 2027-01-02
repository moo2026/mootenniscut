"""Byte-exact grayscale reductions. OpenCV dispatches L1 sums to native SIMD."""
try:
    import cv2 as cv
    import numpy as np
except ImportError:  # Keep scan/check usable in a minimal FFmpeg installation.
    cv = None

def motion(a, b):
    if cv is None:
        return sum(abs(x-y) for x,y in zip(a,b))
    return int(cv.norm(np.frombuffer(a, np.uint8), np.frombuffer(b, np.uint8), cv.NORM_L1))

def dark(block):
    size = len(block)
    if cv is None:
        top, bottom = sum(block[:size//2]), sum(block[size//2:])
    else:
        rows = np.frombuffer(block, np.uint8).reshape(2,-1)
        top, bottom = cv.sumElems(rows[:1])[0], cv.sumElems(rows[1:])[0]
    return min(top,bottom) < size*12 or top+bottom < size*32
