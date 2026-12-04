import csv, re, subprocess, sys, time
from pathlib import Path
import psutil

ROOT = Path(r'D:\project\Pythonproject\yolov10-main\yolov10-main')
OUT = ROOT / 'performdata' / 'lockdata' / 'corelimit'
POWER_DIR = OUT / 'power_lhm'
OUT.mkdir(parents=True, exist_ok=True)
POWER_DIR.mkdir(exist_ok=True)

PY = sys.executable
BENCH = Path(sys.executable).parent / 'Scripts' / 'benchmark_app.exe'
LHM = ROOT / 'yoloperformdata' / 'lhm_power.py'
MODELS = {
    'FP32': 'yolov10b_fp32_b{n}_model\\yolov10b.xml',
    'FP16': 'yolov10b_fp16_b{n}_model\\yolov10b.xml',
    'INT8': 'yolov10b_int8_b{n}_model\\yolov10b.xml',
}
AFF = {16: list(range(16)), 1: [0]}
FIELDS = ['name', 'precision', 'batch', 'cores', 'hint', 'lock', 'niter', 'duration_ms',
          'lat_avg', 'lat_med', 'fps', 'power_w', 'power_total', 'power_active', 'wall_s']


def plan():
    for cores, cname in ((16, 'c16'), (1, 'c1')):
        for prec in ('FP32', 'FP16', 'INT8'):
            for batch in (1, 8):
                for hint in ('latency', 'throughput'):
                    locks = ('nolock', 'lock') if prec != 'INT8' else ('nolock',)
                    for lock in locks:
                        niter = 40 if (cores == 1 and batch == 8 and prec in ('FP32', 'FP16')) else 100
                        yield cores, cname, prec, batch, hint, lock, niter


def parse_txt(p):
    t = p.read_text(encoding='utf-8', errors='replace')

    def rx(pat):
        m = re.search(pat, t)
        return m.group(1).strip() if m else ''
    return dict(duration_ms=rx(r'Duration:\s+([\d.]+)'), lat_med=rx(r'Median:\s+([\d.]+)'),
                lat_avg=rx(r'Average:\s+([\d.]+)'), fps=rx(r'Throughput:\s+([\d.]+)'))


def power_mean(csvp):
    if not csvp.exists():
        return '', 0, 0
    rows = list(csv.DictReader(open(csvp, encoding='utf-8')))
    act = [r for r in rows if r['cpu_core_max_pct'] and float(r['cpu_core_max_pct']) > 50 and r['cpu_package_w']]
    if not act:
        return '', len(rows), 0
    vals = [float(r['cpu_package_w']) for r in act]
    return round(sum(vals) / len(vals), 2), len(rows), len(act)


def append(rec):
    fp = OUT / 'results.csv'
    new = not fp.exists() or fp.stat().st_size == 0
    with open(fp, 'a', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow(rec)


def main():
    results = OUT / 'results.csv'
    done = {}
    if results.exists():
        for r in csv.DictReader(open(results, encoding='utf-8')):
            done[r['name']] = r
    n_plan = len(list(plan()))
    i = 0
    for cores, cname, prec, batch, hint, lock, niter in plan():
        i += 1
        name = f'{prec.lower()}_b{batch}_cpu_{cname}_{hint}' + ('' if lock == 'nolock' else '_lock')
        txt = OUT / (name + '.txt')
        rec = dict(name=name, precision=prec, batch=batch, cores=cname, hint=hint,
                   lock=lock, niter=niter, duration_ms='', lat_avg='', lat_med='', fps='',
                   power_w='', power_total='', power_active='', wall_s='')
        if name in done and txt.exists():
            rec.update(parse_txt(txt))
            rec['power_w'], rec['power_total'], rec['power_active'] = power_mean(POWER_DIR / (name + '.csv'))
            print(f'[skip {i}/{n_plan}] {name}', flush=True)
            continue
        pcsv = POWER_DIR / (name + '.csv')
        if pcsv.exists():
            pcsv.unlink()
        col = None
        try:
            col = subprocess.Popen([PY, '-u', str(LHM), name, '0', str(POWER_DIR)],
                                   cwd=str(ROOT / 'yoloperformdata'),
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(3)
            cmd = [str(BENCH), '-m', str(ROOT / MODELS[prec].format(n=batch)), '-d', 'CPU',
                   '-hint', hint, '-niter', str(niter)]
            if lock == 'lock':
                cmd += ['-infer_precision', 'f32' if prec == 'FP32' else 'f16']
            print(f'[run {i}/{n_plan}] {name} niter={niter} start {time.strftime("%H:%M:%S")}', flush=True)
            t0 = time.time()
            with open(txt, 'w', encoding='utf-8') as fo:
                p = subprocess.Popen(cmd, stdout=fo, stderr=subprocess.STDOUT, cwd=str(ROOT))
                try:
                    psutil.Process(p.pid).cpu_affinity(AFF[cores])
                except Exception as e:
                    print(f'[warn] affinity fail: {e}', flush=True)
                p.wait()
            rec['wall_s'] = round(time.time() - t0, 1)
            time.sleep(2)
        finally:
            if col:
                col.terminate()
        rec.update(parse_txt(txt))
        rec['power_w'], rec['power_total'], rec['power_active'] = power_mean(pcsv)
        append(rec)
        print(f'[done {i}/{n_plan}] {name} lat_avg={rec["lat_avg"]} fps={rec["fps"]} '
              f'power={rec["power_w"]}W({rec["power_active"]}/{rec["power_total"]}) wall={rec["wall_s"]}s', flush=True)
    print('ALL DONE', flush=True)


if __name__ == '__main__':
    main()
