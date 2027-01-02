"""Conservative, stereo-linked court rumble reduction on one recording setup.
Input is floating PCM at 48 kHz, (samples, 1 or 2). No implicit resampling,
normalization, peak limiting, or file writes. Keep the source for comparison.
"""
import numpy as np
from scipy import fft, signal
from scipy.ndimage import gaussian_filter1d as smooth, median_filter

FS = 48000
N, HOP = 8192, 512
WIN = np.sqrt(signal.windows.hann(N, sym=False)).astype('f')
FREQ = fft.rfftfreq(N, 1 / FS)
BINS = int(np.searchsorted(FREQ, 2300))


def _pcm(x):
    a = np.asarray(x)
    if a.ndim != 2 or a.shape[1] not in (1, 2) or a.dtype.kind != 'f':
        raise ValueError('Pass float PCM shaped (samples, 1 or 2)')
    if not np.isfinite(a).all():
        raise ValueError('Non-finite input')
    return a


def _frames(x):
    a = np.pad(x, ((N//2, N//2 + HOP), (0, 0)), mode='reflect')
    return np.lib.stride_tricks.sliding_window_view(a, N, axis=0)[::HOP]


def _power(v):
    z = v[:, :, :BINS]
    return (z.real**2 + z.imag**2).mean(axis=1)


def analyse(pcm):
    """Return JSON-safe evidence and a linear per-bin reference, never a preset."""
    a = _pcm(pcm)
    seconds = len(a) // FS
    if seconds < 6:
        return {'active': False, 'reason': 'short', 'seconds': seconds}, None
    # Keep temporal order so different sessions cannot pass on a single loud event.
    indices = np.unique(np.linspace(0, seconds-1, min(seconds, 120)).astype(int))
    win = signal.windows.hann(FS, sym=False).astype('f')
    spectra, floor = [], []
    for i in indices:
        x = a[i*FS:(i+1)*FS].astype('f', copy=False)
        z = fft.rfft(x.T * win, axis=1)[:, :801] / FS
        spectra.append((abs(z)**2).mean(axis=0))
        v = _power(fft.rfft(_frames(x)*WIN))
        floor.append(smooth(v, 4, axis=0)[9:-9:5])
    power = np.stack(spectra)
    level = 10*np.log10(1e-20 + power)
    # Compare 1 Hz peaks to the local median and require repeated observations.
    quiet = np.percentile(level, 20, axis=0)
    prominence = quiet - median_filter(quiet, 31, mode='nearest')
    excess = level - median_filter(level, (1, 31), mode='nearest')
    peaks = []
    for k in signal.find_peaks(quiet, distance=3)[0]:
        if not 8 <= k <= 650 or prominence[k] < 6 or quiet[k] < -86:
            continue
        seen = excess[:, k-1:k+2].max(axis=1) >= 5
        if min(z.mean() for z in np.array_split(seen, 3)) >= .55:
            peaks.append(dict(hz=int(k), contrast_db=round(float(prominence[k]), 1),
                              fraction=round(float(seen.mean()), 3)))
    low = 10*np.log10(1e-20 + (16/3)*power[:, 8:280].sum(axis=1))
    bed = float(np.percentile(low, 20))
    active = bed > -57 and any(p['hz'] < 280 for p in peaks)
    evidence = dict(active=active, seconds=seconds, windows=len(indices),
                    reason='persistent' if active else 'no_clear_low_bed',
                    low_dbfs=round(bed, 2), peaks=peaks)
    return evidence, np.quantile(np.vstack(floor), .22, axis=0).astype('f')


def _block(a, floor, amount):
    frames = _frames(a)
    mask = np.empty((len(frames), BINS), 'f')
    for i in range(0, len(frames), 96):
        v = fft.rfft(frames[i:i+96] * WIN)
        mask[i:i+len(v)] = _power(v)
    ratio = smooth(smooth(mask, 1.2, axis=0) / (floor + 1e-10), .8, axis=1)
    weight = smooth(1 / (1 + np.minimum(ratio / 4.8, 1e5)**2.6), 1.65, axis=0)
    # Open up on high-SNR events. Both channels share the same real gain.
    f = FREQ[:BINS]
    limit = np.interp(f, [0,120,145,210,232,270,320,450,600,850,1250,1800,2300],
                      [17,17,15,14,14,10,9,6,5,3,2,1,0])
    sub = np.interp(f, [0,35,65,88,110,165,230,280], [42,32,12,4,2,1,.7,0])
    gains = np.power(10., -amount*(sub+limit*weight)/20).astype('f')
    out = np.zeros((len(a)+N+HOP, a.shape[1]), 'f')
    for i in range(0, len(frames), 96):
        v = fft.rfft(frames[i:i+96] * WIN)
        v[:, :, :BINS] *= gains[i:i+len(v), None, :]
        for j, frame in enumerate(fft.irfft(v)*WIN):
            s = (i+j)*HOP
            out[s:s+N] += frame.T
    return out[N//2:N//2+len(a)]*(2*HOP/N)


def reduce_room(pcm, amount=1., block_hops=1536):
    """Return (new PCM, report). Use the same time axis for all render passes."""
    a = _pcm(pcm)
    if not 0 <= amount <= 1 or not isinstance(block_hops, int) or block_hops < 64:
        raise ValueError('amount must be in [0,1], block_hops >= 64')
    report, floor = analyse(a)
    report['amount'] = float(amount)
    report['applied'] = bool(amount and report['active'])
    if not report['applied']:
        return a.copy(), report
    # Hop-aligned margins exceed analysis + smoothing support. No audible seams.
    y = np.empty_like(a)
    step = block_hops*HOP
    for s in range(0, len(a), step):
        end = min(len(a), s+step)
        lo, hi = max(0, s-64*HOP), min(len(a), end+64*HOP)
        z = _block(a[lo:hi].astype('f', copy=False), floor, amount)
        y[s:end] = z[s-lo:end-lo]
    return y, report


def compare(before, after, hit_samples=()):
    """Matched 100 ms quiet windows and [-10,+40) ms around measured impacts.
    Pass sample positions on the input timebase, after trimming codec padding.
    """
    a, b = _pcm(before), _pcm(after)
    if a.shape != b.shape or len(a) < FS:
        raise ValueError('Require matching PCM with at least one second')
    def db(power):
        return 10*np.log10(np.maximum(1e-16, power))
    def energy(x):
        block = FS//10
        return db(np.mean(x[:len(x)//block*block].reshape(-1,block,x.shape[1])**2,
                          axis=(1,2), dtype=np.float64))
    def low(x):
        filt = signal.butter(3, [90,240], btype='bandpass',fs=FS,output='sos')
        return energy(signal.sosfilt(filt.astype('f'), x, axis=0))
    ea = energy(a)
    valid = ea > -85
    q = valid & (ea <= np.percentile(ea[valid], 15)) if valid.any() else valid
    result = dict(quiet_windows=int(q.sum()), quiet_db=None, low_db=None)
    if q.any():
        result.update(quiet_db=float(np.median((energy(b)-ea)[q])),
                      low_db=float(np.median((low(b)-low(a))[q])))
    indices = list(hit_samples)
    hits = [int(k) for k in indices if 480 <= k <= len(a)-1920]
    result.update(hits=len(hits), edge_skipped=len(indices)-len(hits))
    if hits:
        def levels(x, attack=False):
            v = np.stack([x[k-480:k+1920] for k in hits])
            if attack:
                # Warm up the filter in the 10 ms pre-roll, score the first 25 ms only.
                v = signal.sosfilt(signal.butter(3,[430,8700],fs=FS,btype='bandpass',output='sos'),
                                   v,axis=1)[:,480:1680]
            lr = db(np.mean(v*v, axis=1))
            return db(np.max(v*v, axis=(1, 2))), lr[:,-1]-lr[:,0]
        pa, la = levels(a)
        pb, lb = levels(b)
        result.update(peak_delta_median_db=float(np.median(pb-pa)),
                      peak_delta_p95_abs_db=float(np.percentile(abs(pb-pa),95)))
        if a.shape[1] == 2:
            _, ha = levels(a, True)
            _, hb = levels(b, True)
            result.update(attack_pan_delta_max_abs_db=float(np.max(abs(hb-ha))),
                          attack_flips=int(np.sum((abs(ha)>1) & (ha*hb<0))),
                          pan_delta_max_abs_db=float(np.max(abs(lb-la))),
                          flips=int(np.sum((abs(la)>1) & (la*lb<0))))
    return result
