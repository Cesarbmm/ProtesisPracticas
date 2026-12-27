"""Comprueba agregados del corte v53 a partir de tres CSV locales. Solo lectura."""
import argparse
from collections import defaultdict
import csv
from itertools import product
import math
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent


def require(ok, message):
    if not ok:
        raise ValueError(message)


def same(x, y):
    return math.isclose(float(x), float(y), abs_tol=1e-10, rel_tol=0.0)


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def check_segments(records):
    require(len(records) == 18 and len({r['segment_id'] for r in records}) == 18,
            "Número de tramos o identificadores incorrecto")
    seen, files, cases = set(), set(), set()
    new = outside = 0
    for r in records:
        start, end, n = map(int, (r['first'], r['last'], r['n']))
        require(start >= 1 and 60 <= n <= 12054 and end - start + 1 == n,
                "Límites de tramo incorrectos")
        require(r['human_version'] == '53' and r['label_verified'] == 'False',
                "Corte o estado de etiqueta inesperado")
        require(r['in_F3'] in ('True', 'False') and r['new_since_v40'] in ('True', 'False'),
                "Bandera de procedencia desconocida")
        files.add(r['file_id'])
        cases.add(r['case'])
        for index in range(start, end + 1):
            key = (r['file_id'], index)
            require(key not in seen, "Fila de origen repetida")
            seen.add(key)
        if r['new_since_v40'] == 'True':
            new += n
        if r['in_F3'] == 'False':
            outside += n
    require((len(seen), len(cases), len(files), new, outside) == (12054, 15, 15, 2583, 3028),
            "Los denominadores difieren de v53")
    require(len({r['file_id'] for r in records if r['in_F3'] == 'False'}) == 4,
            "Difiere el total de archivos ajenos a F3")
    for column, expected in [('strict_rows', 10918), ('rows_F1_B', 6965), ('rows_F1_C', 3483),
                             ('rows_F3_move0', 700), ('rows_F3_move1', 680), ('rows_F3_full', 2231)]:
        require(sum(int(r[column]) for r in records) == expected, "Difiere " + column)


def check_participants(records):
    data = defaultdict(dict)
    for r in records:
        group = data[r['task'], r['design']]
        require(r['participant'] not in group and 0 <= float(r['ba']) <= 1,
                "Fila de participante repetida o BA incorrecta")
        group[r['participant']] = r
    public = rows(HERE / 'ba_agregada.csv')
    require(len(public) == 156 and len(records) == 1746 and
            set(data) == {(r['task'], r['design']) for r in public}, "Diseños incompletos")
    for row in public:
        people = data[row['task'], row['design']].values()
        require(len(people) == int(row['people']) and sum(int(r['n']) for r in people) == int(row['n']),
                "Difiere la población de " + row['design'])
        require(same(mean(float(r['ba']) for r in people), row['ba']), "Difiere BA de " + row['design'])
    return data


def exact_p(diff):
    threshold = abs(sum(diff)) - 1e-11
    extreme = sum(abs(sum(s * d for s, d in zip(signs, diff))) >= threshold
                  for signs in product((-1, 1), repeat=len(diff)))
    return extreme / (2 ** len(diff))


def check_effects(data, records):
    def key(r):
        return tuple(r[k] for k in ('family', 'task', 'left', 'right', 'metric'))

    snapshot = {key(r): r for r in rows(HERE / 'contrastes.csv')}
    require(len(records) == len({key(r) for r in records}) == 550, "Contrastes incompletos o repetidos")
    families = defaultdict(list)
    for r in records:
        left = data[r['task'], r['left']]
        right = data[r['task'], r['right']]
        ids = sorted(left.keys() & right.keys())
        require(len(ids) == int(r['people']) and 1 <= len(ids) <= 12, "Pareamiento incorrecto")
        diff = [float(left[i][r['metric']]) - float(right[i][r['metric']]) for i in ids]
        require(same(mean(diff), r['mean']), "Difiere el efecto " + str(key(r)))
        if r['family'] not in ('primary', 'ablation'):
            continue
        require(sum(int(left[i]['n']) for i in ids) == sum(int(right[i]['n']) for i in ids)
                == int(r['n']), "Denominador de prueba incorrecto")
        require(key(r) in snapshot and all(same(r[k], snapshot[key(r)][k])
                for k in ('people', 'n', 'positive', 'negative', 'mean', 'lo', 'hi', 'p', 'holm_p')),
                "Diferencia con el corte publicado")
        p = exact_p(diff)
        require(same(p, r['p']), "Valor p distinto del cálculo exhaustivo")
        families[r['family']].append((p, float(r['holm_p'])))
    for family, count in [('primary', 9), ('ablation', 30)]:
        require(len(families[family]) == count, "Familia de pruebas incompleta")
        adjusted = 0.0
        for index, (p, reported) in enumerate(sorted(families[family])):
            adjusted = min(1.0, max(adjusted, p * (count - index)))
            require(same(adjusted, reported), "Difiere el ajuste de Holm")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path, help='Carpeta de resultados originales v53')
    directory = parser.parse_args().run
    check_segments(rows(directory / 'segments_manifest.csv'))
    data = check_participants(rows(directory / 'participants.csv'))
    check_effects(data, rows(directory / 'effects.csv'))
    print("OK v53 | 18 tramos | 12054 filas | 156 BA | 550 diferencias | 9 + 30 pruebas")
    print("Sin acceso a RAW. Los intervalos se comparan con la tabla, sin repetir el bootstrap.")


if __name__ == '__main__':
    main()
