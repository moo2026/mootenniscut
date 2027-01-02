"""Regression for the BGR motion masks. Pass a compiled library as argv[1]."""
from ctypes import CDLL, c_void_p, c_int
from pathlib import Path
import sys
import numpy as np
def test_cases(lib):
    fn = CDLL(str(Path(lib).resolve(strict=True))).separate
    fn.argtypes = [c_void_p, c_void_p, c_void_p, c_int, c_void_p]
    fn.restype = None
    wall = (55, 45, 39)
    ball = (46, 232, 207)
    white = (228, 228, 228)
    light = (230, 241, 253)
    gray = (147, 147, 147)
    cases = [
        (wall, ball, wall, (1, 1)),
        (wall, white, wall, (0, 1)),
        (gray, light, gray, (0, 1)),  # transient highlights need downstream rejection
        (light, light, light, (0, 0)),
        (ball, ball, ball, (0, 0)),
        (wall, white, white, (0, 0)),
        (wall, (255, 143, 80), wall, (0, 0)),
        (gray, (27, 36, 42), gray, (0, 0)),
    ]
    frames = [np.array([c[i] for c in cases], dtype=np.uint8) for i in range(3)]
    masks = np.full((2, len(cases)), 255, dtype=np.uint8)
    fn(*(f.ctypes.data for f in frames), len(cases), masks.ctypes.data)
    np.testing.assert_array_equal(masks.T, [c[3] for c in cases])
    print('passed', len(cases), 'BGR motion mask cases')
if __name__ == '__main__':
    test_cases(sys.argv[1])
