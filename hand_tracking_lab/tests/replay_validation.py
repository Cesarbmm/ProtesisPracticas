"""Relative comparison on official input fixtures, without biological ground truth."""

import json
from pathlib import Path
import sys

import cv2
import numpy as np

from src.calibration import estimate
from src.config import load_config
from src.finger_kinematics import describe
from src.hand_tracker import HandTracker, observation
from src.temporal_filter import Smoother
from src.virtual_dof import DIGITS


def main(directory, output):
    p = Path(directory)
    open_image = cv2.imread(str(p/'open.png'))
    closed_image = cv2.imread(str(p/'closed.png'))
    size = (640, 480)
    center = (320, 240)
    rotated = cv2.warpAffine(open_image, cv2.getRotationMatrix2D(center, 22, 1), size, borderValue=(217,)*3)
    shrunk = cv2.warpAffine(open_image, cv2.getRotationMatrix2D(center, 0, .78), size, borderValue=(217,)*3)
    occluded = open_image.copy(); occluded[85:300, 275:390] = 217
    blank = np.full_like(open_image, 217)
    tracker = HandTracker(load_config()['tracking'], 'VIDEO')
    observations = {}
    stamp = 0
    try:
        scenarios = [('open'+str(i), open_image) if j % 2 == 0 else ('closed'+str(i), closed_image)
                     for i in range(1, 7) for j in range(2)]
        scenarios += [('rotated', rotated), ('shrunk', shrunk), ('occluded', occluded), ('absent', blank),
                      ('mirrored_input', cv2.flip(open_image, 1)), ('recovered', open_image)]
        for tag, pixels in scenarios:
            for k in range(43):
                stamp += 33
                record = observation(tracker.video(pixels, stamp))
                if k < 5:
                    continue
                data = observations.setdefault(tag, {'counts': {}, 'features': []})
                status = record['tracking']
                data['counts'][status] = data['counts'].get(status, 0)+1
                if status == 'tracked':
                    data['features'].append(describe(record['world'])[0])
    finally:
        tracker.close()
    assert observations['absent']['counts'].get('tracked', 0) == 0
    assert observations['mirrored_input']['counts'].get('wrong_hand', 0) > 25
    assert observations['recovered']['counts'].get('tracked', 0) > 25

    def fit(offset):
        return estimate({phase: [observations[phase+str(i)]['features'] for i in range(offset, offset+3)]
                         for phase in ('open', 'closed')}, 1.2)

    reference, repeat = fit(1), fit(4)
    results = {}
    for tag, data in observations.items():
        samples = [reference.normalize(feature) for feature in data['features']]
        values = {d: np.array([row[d] for row in samples]) for d in DIGITS}
        results[tag] = {'counts': data['counts'], 'opening_pct_median': {d: float(np.median(v)) for d, v in values.items() if len(v)},
                        'opening_pct_mad': {d: float(np.median(abs(v-np.median(v)))) for d, v in values.items() if len(v)}}
    same = observations['rotated']['features']
    differences = {d: float(np.mean([abs(reference.normalize(f)[d]-repeat.normalize(f)[d]) for f in same]))
                   for d in DIGITS} if same else None
    filt = Smoother(tau_s=.065)
    series = [0]*30+[100]*30
    signal = [filt.update(dict.fromkeys(DIGITS, value), i*33333333)['thumb'] for i, value in enumerate(series)]
    filt.reset()
    raw = [reference.normalize(f) for f in observations['open1']['features']]
    smooth = [filt.update(v, i*33333333) for i, v in enumerate(raw)]
    def mad(samples, digit):
        x = np.array([row[digit] for row in samples[8:]])
        return float(np.median(abs(x-np.median(x))))
    jitter = {digit: {'raw_mad_pp': mad(raw, digit), 'ema_mad_pp': mad(smooth, digit)} for digit in DIGITS}
    report = dict(scope='public hand photographs transformed in-plane', scenarios=results,
                  selection=reference.json(), repeated_fit_rotated_delta_pp=differences,
                  static_jitter=jitter,
                  step_filter_50_ms=(next(i for i,v in enumerate(signal) if v>=50)-30)*1000/30,
                  step_filter_90_ms=(next(i for i,v in enumerate(signal) if v>=90)-30)*1000/30)
    Path(output).write_text(json.dumps(report, indent=2), encoding='utf8')
    print(json.dumps({tag: row['counts'] for tag, row in results.items()}, indent=2))


if __name__ == '__main__':
    main(*sys.argv[1:])
