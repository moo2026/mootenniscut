"""Estimate horizontal launch speed from one measured flight segment."""
import argparse
import math
from fractions import Fraction


def estimate_kmh(distance_m, elapsed_s, drag_per_m):
    if not all(map(math.isfinite, (distance_m, elapsed_s, drag_per_m))):
        raise ValueError("Measurements must be finite")
    if distance_m <= 0 or elapsed_s <= 0 or drag_per_m < 0:
        raise ValueError("Distance and flight time must be positive; drag cannot be negative")
    effective_distance = distance_m
    if drag_per_m:
        effective_distance = math.expm1(drag_per_m * distance_m) / drag_per_m
    return 3.6 * effective_distance / elapsed_s


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--distance", required=True, type=float, help="Horizontal distance in metres")
    parser.add_argument("--frames", required=True, type=int, help="End frame minus contact frame")
    parser.add_argument("--fps", required=True, type=Fraction, help="Source frame rate, e.g. 60000/1001")
    parser.add_argument("--drag", required=True, type=float, help="Effective drag per metre")
    args = parser.parse_args()
    if args.frames <= 0 or args.fps <= 0:
        parser.error("Frame count and source frame rate must be positive")
    try:
        seconds = float(args.frames / args.fps)
        speed = estimate_kmh(args.distance, seconds, args.drag)
        if not math.isfinite(speed):
            raise ValueError("Calculated speed is outside the numeric range")
    except (ValueError, OverflowError) as exc:
        parser.error(str(exc))
    print(f"{math.floor(speed + 0.5)} km/h  (t = {seconds:.4f} s)")


if __name__ == "__main__":
    main()
