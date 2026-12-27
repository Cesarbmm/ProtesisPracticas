"""Repeated individual endpoint calibration and single-indicator selection."""

from dataclasses import asdict, dataclass
from uuid import uuid4

import numpy as np

from .finger_kinematics import CANDIDATES
from .virtual_dof import DIGITS


@dataclass(frozen=True)
class Calibration:
    id: str
    references: dict
    comparisons: dict
    repetitions: int
    hold_s: float

    def json(self):
        return asdict(self)

    def normalize(self, features):
        return {digit: 100 * (features[digit][self.references[digit]['indicator']] - self.references[digit]['closed']) /
                (self.references[digit]['open'] - self.references[digit]['closed']) for digit in DIGITS}


def estimate(blocks, hold_s):
    comparisons, chosen = {}, {}
    for digit, candidates in CANDIDATES.items():
        results = {}
        for name, minimum in candidates.items():
            phase = {}
            for key in ('open', 'closed'):
                arrays = [np.array([sample[digit][name] for sample in block]) for block in blocks[key]]
                centers = np.array([np.median(a) for a in arrays])
                med = np.median(centers)
                mad = np.median(abs(centers - med))
                within = np.median([np.median(abs(a - m)) for a, m in zip(arrays, centers)])
                phase[key] = (float(med), float(mad), float(within), centers.tolist())
            low, high = phase['closed'], phase['open']
            span = abs(high[0] - low[0])
            noise = max(high[1], low[1]) + max(high[2], low[2])
            score = span / (noise + .25 * minimum)
            direction = np.sign(high[0] - low[0])
            consistent = bool(np.all(direction * (np.array(high[3]) - np.array(low[3])) >= minimum))
            results[name] = {'closed': low[0], 'open': high[0], 'range': span, 'minimum_range': minimum,
                             'score': score, 'endpoint_spread_mad': noise, 'eligible': consistent and score >= 3,
                             'open_repetition_medians': high[3], 'closed_repetition_medians': low[3]}
        eligible = [name for name, metric in results.items() if metric['eligible']]
        if not eligible:
            raise ValueError(f'Rango o repetibilidad insuficiente para {digit}. Repita la calibración.')
        selected = max(eligible, key=lambda name: results[name]['score'])
        chosen[digit] = {key: results[selected][key] for key in ('closed', 'open')} | {'indicator': selected}
        comparisons[digit] = results
    return Calibration(uuid4().hex, chosen, comparisons, len(blocks['open']), hold_s)


class CalibrationRun:
    def __init__(self, hold_s=2.0, repetitions=3, min_samples=10):
        if hold_s <= 0 or repetitions < 2 or min_samples < 2:
            raise ValueError('Configuración de calibración inválida')
        self.hold_s, self.repetitions, self.min_samples = hold_s, repetitions, min_samples
        self.blocks = {'open': [], 'closed': []}
        self.phase = 'open'
        self.started = None
        self.samples = []
        self.result = None
        self.error = None

    def start_hold(self, now):
        if self.started is not None or self.result is not None:
            return
        self.started, self.samples, self.error = now, [], None

    def update(self, features, now):
        if self.started is None:
            return
        if now - self.started < self.hold_s * 1e9:
            if features is not None:
                self.samples.append(features)
            return
        self.started = None
        if len(self.samples) < self.min_samples:
            self.error = 'Seguimiento insuficiente. Repita la misma postura.'
            return
        self.blocks[self.phase].append(self.samples)
        self.phase = 'closed' if self.phase == 'open' else 'open'
        if len(self.blocks['closed']) == self.repetitions:
            try:
                self.result = estimate(self.blocks, self.hold_s)
            except ValueError as error:
                self.error = str(error)
                self.blocks = {'open': [], 'closed': []}

    def prompt(self, now):
        if self.error:
            return self.error
        if self.result:
            return 'Calibración válida'
        pose = 'abierta' if self.phase == 'open' else 'cerrada'
        step = len(self.blocks['open' if self.phase == 'open' else 'closed']) + 1
        prefix = f'Mano {pose} cómoda · repetición {step} de {self.repetitions}'
        if self.started is not None:
            return f'{prefix} · {max(0, self.hold_s - (now-self.started)/1e9):.1f} s'
        return prefix
