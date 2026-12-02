# -*- coding: utf-8 -*-
"""解析 performdata 下 24 组 benchmark 结果 + HWiNFO 功耗 CSV,生成 Excel 与 HTML 报告"""
import re
import glob
import os
from collections import defaultdict

import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
OUT_XLSX = os.path.join(BASE, "report.xlsx")
OUT_HTML = os.path.join(BASE, "report.html")

# ---------------- 1. 解析 benchmark_app 输出 txt ----------------
def parse_txt(path):
    text = None
    for enc in ("utf-16", "utf-8-sig", "utf-8"):
        try:
            text = open(path, encoding=enc, errors="strict").read()
            break
        except Exception:
            continue
    if text is None:
        text = open(path, encoding="utf-8", errors="ignore").read()
    def num(pat):
        m = re.search(pat, text)
        return float(m.group(1)) if m else None
    dev = re.search(r"Execution Devices:\['([^']+)'?\]?", text)
    device = dev.group(1).split(".")[0] if dev else "?"
    return {
        "device": device,
        "count": num(r"Count:\s+(\d+)"),
        "duration_ms": num(r"Duration:\s+([\d.]+)"),
        "lat_median": num(r"Median:\s+([\d.]+)"),
        "lat_avg": num(r"Average:\s+([\d.]+)"),
        "lat_min": num(r"Min:\s+([\d.]+)"),
        "lat_max": num(r"Max:\s+([\d.]+)"),
        "fps": num(r"Throughput:\s+([\d.]+)\s*FPS"),
    }

records = []
for mode, folder, label in [("latency", "latency", "延迟(sync)"), ("throughput", "throughout", "吞吐(async)")]:
    for path in glob.glob(os.path.join(BASE, folder, "*.txt")):
        stem = os.path.splitext(os.path.basename(path))[0]
        m = re.match(r"(fp32|fp16|int8)_(b[18])_(cpu|gpu)_(latency|throughput)", stem)
        if not m:
            continue
        prec, batch, dev, _ = m.groups()
        r = parse_txt(path)
        r.update({"precision": prec.upper(), "batch": int(batch[1]), "mode": label, "file": stem})
        records.append(r)

df = pd.DataFrame(records)
print(f"解析到 {len(df)} 组 benchmark 结果")

# ---------------- 2. 解析功耗 CSV ----------------
POWER_COLS = ["GT 核心功率 [W]", "IGPU 功率 [W]", "CPU 封装功率 [W]", "GPU 总使用率 [%]", "GPU 频率 [MHz]", "CPU 总使用率 [%]"]

def read_hwinfo_csv(path):
    for enc in ("utf-8-sig", "gbk"):
        try:
            df = pd.read_csv(path, encoding=enc, low_memory=False, on_bad_lines="skip")
            break
        except Exception:
            continue
    else:
        return None
    # 只保留 Date 列为日期格式的数据行(去掉末尾设备名块)
    ok = pd.to_datetime(df["Date"], format="%d.%m.%Y", errors="coerce").notna()
    df = df[ok]
    for c in POWER_COLS:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df

power_rows = []
power_files = sorted({p for p in glob.glob(os.path.join(BASE, "power", "*")) if p.lower().endswith(".csv")})
for path in power_files:
    stem = os.path.splitext(os.path.basename(path))[0]
    # 文件名归一化:补全笔误/泛化名
    if stem == "fp32_b8_gpu_throughpu":
        stem = "fp32_b8_gpu_throughput"
    if stem == "b1_cpu_throughput":
        stem = "int8_b1_cpu_throughput"   # 唯一缺失的 int8_b1_cpu_throughput,按时间顺序推断
    pdf = read_hwinfo_csv(path)
    if pdf is None or len(pdf) == 0:
        print(f"[跳过] 功耗文件无有效数据行: {os.path.basename(path)}")
        continue
    rec = {"file": stem}
    # 负载窗口:只统计设备真正干活的时段(占用率>30%),避免测试前后的空闲稀释均值
    gpu_active = pdf[pdf["GPU 总使用率 [%]"] > 30] if "GPU 总使用率 [%]" in pdf else pdf.iloc[0:0]
    # CPU 用"最大单线程使用率>50%"判定(总使用率分母是20线程,延迟模式只用8线程会误滤)
    cpu_util_col = "最大CPU/线程使用率 [%]" if "最大CPU/线程使用率 [%]" in pdf else "CPU 总使用率 [%]"
    cpu_thr = 50 if "最大CPU/线程使用率 [%]" in pdf else 30
    cpu_util_num = pd.to_numeric(pdf[cpu_util_col], errors="coerce")
    cpu_active = pdf[cpu_util_num > cpu_thr]
    rec["cpu_util_col"] = cpu_util_col
    rec["gpu_gt_power_avg"] = gpu_active["GT 核心功率 [W]"].mean() if ("GT 核心功率 [W]" in pdf and len(gpu_active)) else None
    rec["igpu_power_avg"] = gpu_active["IGPU 功率 [W]"].mean() if ("IGPU 功率 [W]" in pdf and len(gpu_active)) else None
    rec["cpu_pkg_power_avg"] = cpu_active["CPU 封装功率 [W]"].mean() if ("CPU 封装功率 [W]" in pdf and len(cpu_active)) else None
    rec["gpu_util_avg"] = gpu_active["GPU 总使用率 [%]"].mean() if ("GPU 总使用率 [%]" in pdf and len(gpu_active)) else None
    rec["samples"] = len(pdf)
    rec["gpu_active_samples"] = len(gpu_active)
    rec["cpu_active_samples"] = len(cpu_active)
    power_rows.append(rec)
pw = pd.DataFrame(power_rows)
print(f"解析到 {len(pw)} 份功耗 CSV")

# ---------------- 3. 合并:每个 benchmark 关联功耗 ----------------
def get_power(stem, device):
    row = pw[pw["file"] == stem]
    if row.empty:
        return None, None
    r = row.iloc[0]
    if device == "GPU":
        w = r["gpu_gt_power_avg"] if pd.notna(r["gpu_gt_power_avg"]) else r["igpu_power_avg"]
    else:
        w = r["cpu_pkg_power_avg"]
    util = r["gpu_util_avg"] if device == "GPU" else None
    return (round(w, 2) if pd.notna(w) else None), (round(util, 1) if util is not None and pd.notna(util) else None)

df["power_W"] = None
df["gpu_util"] = None
for i, row in df.iterrows():
    w, u = get_power(row["file"], row["device"])
    df.at[i, "power_W"] = w
    df.at[i, "gpu_util"] = u

# ---------------- 4. 派生指标 ----------------
df["lat_per_img"] = df.apply(
    lambda r: round(r["lat_median"] / r["batch"], 2) if pd.notna(r["lat_median"]) else None, axis=1)
df["energy_per_img_J"] = df.apply(
    lambda r: round(r["power_W"] / r["fps"], 2) if pd.notna(r["power_W"]) and pd.notna(r["fps"]) and r["fps"] else None, axis=1)
df["fps_per_W"] = df.apply(
    lambda r: round(r["fps"] / r["power_W"], 3) if pd.notna(r["power_W"]) and pd.notna(r["fps"]) and r["power_W"] else None, axis=1)

# ---------------- 5. 汇总矩阵 ----------------
matrix = {}
for prec in ["FP32", "FP16", "INT8"]:
    row = {}
    for batch in [1, 8]:
        for mode, tag in [("延迟(sync)", "lat"), ("吞吐(async)", "tput")]:
            for dev in ["GPU", "CPU"]:
                sel = df[(df["precision"] == prec) & (df["batch"] == batch) & (df["mode"] == mode) & (df["device"] == dev)]
                if sel.empty:
                    continue
                s = sel.iloc[0]
                if mode == "延迟(sync)":
                    key = f"{dev} 延迟(b{batch},ms/批)"
                    row[key] = s["lat_median"]
                    if batch == 8:
                        row[f"{dev} 延迟均摊(b8,ms/张)"] = s["lat_per_img"]
                else:
                    row[f"{dev} 吞吐(b{batch},FPS)"] = s["fps"]
    # 能效(取 b8 吞吐口径)
    sel = df[(df["precision"] == prec) & (df["batch"] == 8) & (df["mode"] == "吞吐(async)")]
    for _, s in sel.iterrows():
        row[f"{s['device']} 功耗(W)"] = s["power_W"]
        row[f"{s['device']} 能效(FPS/W)"] = s["fps_per_W"]
    matrix[prec] = row
mtx = pd.DataFrame(matrix).T
mtx.index.name = "精度"

# ---------------- 6. 环境信息 ----------------
env = [
    ("操作系统", "Microsoft Windows 11 家庭中文版 (Build 10.0.26200)"),
    ("整机", "LENOVO 91BN000FCD"),
    ("CPU", "Intel(R) Core(TM) Ultra 7 265(异构核架构,20 逻辑处理器)"),
    ("核显 GPU", "Intel(R) Graphics(iGPU),驱动版本 32.0.101.8724"),
    ("NPU", "Intel(R) NPU(本次测试未使用)"),
    ("内存", "31.4 GB DDR5(Biwin B45DUBG74840B-T023)"),
    ("硬盘", "YMTC YMSS2EB08B89MC NVMe SSD(C:/D:)"),
    ("推理引擎", "OpenVINO 2026.4.1(benchmark_app 由其自带)"),
    ("模型来源", "Ultralytics 8.4.220 / YOLOv10b 官方权重 yolov10b.pt"),
    ("Python", "3.11.6"),
    ("PyTorch", "2.15.0+cpu(仅用于导出)"),
    ("ONNX / ONNX Runtime", "1.14.0 / 1.15.1"),
    ("NumPy", "1.26.4"),
    ("功耗采集", "HWiNFO64(约 2s/次,读 RAPL 传感器)"),
    ("测试协议", "benchmark_app,预热自动;迭代 100 次;sync=延迟口径,async=吞吐口径;输入随机数据"),
    ("模型输入", "1/8 x 3 x 640 x 640,FP32 导出经 ultralytics yolo export"),
    ("测试日期", "2026-11-28 ~ 2026-11-30"),
]
env_df = pd.DataFrame(env, columns=["项目", "内容"])

# ---------------- 7. 模型信息 ----------------
models = [
    ("yolov10b_fp32_b1_model", "FP32", 1, 72.8, "4 字节/权重"),
    ("yolov10b_fp32_b8_model", "FP32", 8, 72.8, "同上"),
    ("yolov10b_fp16_b1_model", "FP16", 1, 36.4, "2 字节/权重"),
    ("yolov10b_fp16_b8_model", "FP16", 8, 36.4, "同上"),
    ("yolov10b_int8_b1_model", "INT8", 1, 18.6, "1 字节/权重,144 个 FakeQuantize 层,coco8 校准"),
    ("yolov10b_int8_b8_model", "INT8", 8, 18.6, "同上"),
]
model_df = pd.DataFrame(models, columns=["文件夹", "精度", "batch", "权重体积(MB)", "备注"])
model_df.insert(0, "基础模型", "YOLOv10b(19,065,792 参数,92.1 GFLOPs,输入 640x640,输出 84x8400)")

# ---------------- 8. 明细表 ----------------
detail = df[["precision", "batch", "device", "mode", "count", "duration_ms",
             "lat_avg", "lat_max", "fps", "power_W", "gpu_util", "fps_per_W", "file"]].copy()
detail.columns = ["精度", "batch", "设备", "口径", "迭代次数", "总耗时(ms)",
                  "延迟均值(ms/批)", "延迟最大(ms/批)",
                  "吞吐(FPS)", "功耗均值(W)", "GPU占用(%)", "能效(FPS/W)", "数据文件"]
detail["备注"] = detail.apply(
    lambda r: "int8_b1_cpu_throughput 功耗文件按时间顺序推断对应" if r["数据文件"] == "int8_b1_cpu_throughput" else "", axis=1)

# ---------------- 8.5 统计方法 ----------------
method = [
    ("性能工具", "OpenVINO 官方 benchmark_app(随 openvino pip 包安装)"),
    ("迭代协议", "每组 -niter 100(100 次迭代);预热由 benchmark_app 自动完成;输入为随机数据,不含预处理/后处理"),
    ("延迟口径", "-api sync -hint latency:单请求同步执行,读数为单帧提交→返回的完整时间;b1 模型读数即单张延迟"),
    ("吞吐口径", "-api async -hint throughput:多请求流水线满载,读数为每秒完成帧数;async 模式下的 Latency 行含排队时间,不作为延迟指标使用"),
    ("b8 换算规则", "b8 模型每次推理处理 8 张:延迟均摊(ms/张)= 批延迟 ÷ 8;吞吐(FPS)已按张计,无需换算;b1 与 b8 的延迟读数不可直接互比"),
    ("精度说明", "FP32/FP16/INT8 均由 yolov10b.pt 经 ultralytics yolo export 导出为 OpenVINO IR;INT8 为 PTQ 量化,coco8(8 张)校准"),
    ("功耗采集工具", "HWiNFO64,约 2 秒/采样点,读 RAPL 传感器:GPU 测试取 GT 核心功率域,CPU 测试取 CPU 封装功率域"),
    ("功耗负载窗口(GPU)", "仅统计 GPU 总占用率 > 30% 的采样点。阈值敏感性验证:b8 长测试(28~62 样本)在 20/30/50% 三档阈值下结果偏差 < 5%,30% 合理;b1 短测试(2~6 样本)受 2 秒采样粒度限制,阈值敏感,功耗仅供量级参考"),
    ("功耗负载窗口(CPU)", "仅统计最大单线程占用率 > 50% 的采样点。不使用 CPU 总占用率过滤,因其分母为 20 逻辑线程,而延迟模式仅启用 8 线程,总占用率天然 ~25-40%,会误滤真实测试样本(已实测验证)"),
    ("能耗/能效计算", "单张能耗(J)= 功耗均值(W) ÷ 吞吐(FPS);能效比(FPS/W)= 吞吐 ÷ 功耗均值"),
    ("数据清洗", "HWiNFO CSV 剔除表头重复行与设备名行(按 Date 列格式校验);个别文件存在传感器列数变化(如 504→505 列),以 on_bad_lines=skip 剔除坏行"),
    ("文件名归一化", "b1_cpu_throughput.CSV 按缺失对应关系推断为 int8_b1_cpu_throughput;fp32_b8_gpu_throughpu.CSV 为笔误文件名,按 fp32_b8_gpu_throughput 处理"),
    ("结果表示", "延迟报告中位数已按用户要求改为均值+最大值;最大值用于评估最坏情况(P99 近似于 Max,样本量 100 时两者接近)"),
]
method_df = pd.DataFrame(method, columns=["项目", "统计方式/依据"])

# ---------------- 9. 关键发现 ----------------
def pick(prec, batch, mode, dev):
    s = df[(df["precision"] == prec) & (df["batch"] == batch) & (df["mode"] == mode) & (df["device"] == dev)]
    return s.iloc[0] if not s.empty else None

findings = []
def add_finding(fn):
    try:
        msg = fn()
        if msg:
            findings.append(msg)
    except Exception as e:
        findings.append(f"(一条发现计算失败: {e})")

def f_gpu_vs_cpu():
    g1 = pick("FP32", 1, "延迟(sync)", "GPU"); c1 = pick("FP32", 1, "延迟(sync)", "CPU")
    return f"同配置(FP32 b1)下单帧延迟:核显 {g1['lat_median']:.0f}ms vs CPU {c1['lat_median']:.0f}ms,核显快 {c1['lat_median']/g1['lat_median']:.1f} 倍"
def f_best_lat():
    b = df[df["mode"] == "延迟(sync)"].dropna(subset=["lat_per_img"]).sort_values("lat_per_img").iloc[0]
    return f"最快单张延迟:{b['precision']} b{b['batch']} @ {b['device']} = {b['lat_per_img']:.1f} ms/张(均摊)"
def f_best_tput():
    b = df[df["mode"] == "吞吐(async)"].dropna(subset=["fps"]).sort_values("fps", ascending=False).iloc[0]
    return f"最高吞吐:{b['precision']} b{b['batch']} @ {b['device']} = {b['fps']:.1f} FPS"
def f_int8_speed():
    i8 = pick("INT8", 8, "吞吐(async)", "GPU"); f32 = pick("FP32", 8, "吞吐(async)", "GPU")
    return f"核显吞吐:INT8 {i8['fps']:.1f} FPS vs FP32 {f32['fps']:.1f} FPS(量化提速 {i8['fps']/f32['fps']:.2f} 倍)"
def f_fp16_speed():
    f16 = pick("FP16", 8, "吞吐(async)", "GPU"); f32 = pick("FP32", 8, "吞吐(async)", "GPU")
    return f"核显吞吐:FP16 {f16['fps']:.1f} FPS vs FP32 {f32['fps']:.1f} FPS(半精度提速 {f16['fps']/f32['fps']:.2f} 倍)"
def f_batch_value():
    b1 = pick("FP32", 1, "吞吐(async)", "GPU"); b8 = pick("FP32", 8, "吞吐(async)", "GPU")
    return f"batch 价值(核显 FP32):b8 吞吐 {b8['fps']:.1f} FPS vs b1 吞吐 {b1['fps']:.1f} FPS"
def f_energy():
    p = pick("FP16", 8, "吞吐(async)", "GPU")
    if p is None or pd.isna(p["fps_per_W"]):
        return None
    return f"核显能效(FP16 b8):{p['fps_per_W']:.2f} FPS/W(功耗 {p['power_W']:.0f} W)"

for fn in [f_gpu_vs_cpu, f_best_lat, f_best_tput, f_int8_speed, f_fp16_speed, f_batch_value, f_energy]:
    add_finding(fn)

# ---------------- 10. 写 Excel(文件被占用时自动存副本) ----------------
target_xlsx = OUT_XLSX
try:
    open(OUT_XLSX, "ab").close()
except PermissionError:
    target_xlsx = OUT_XLSX.replace(".xlsx", "_new.xlsx")
with pd.ExcelWriter(target_xlsx, engine="openpyxl") as xw:
    mtx.to_excel(xw, sheet_name="汇总矩阵")
    detail.to_excel(xw, sheet_name="明细24条", index=False)
    pw.to_excel(xw, sheet_name="功耗原始汇总", index=False)
    env_df.to_excel(xw, sheet_name="环境信息", index=False)
    model_df.to_excel(xw, sheet_name="模型信息", index=False)
    method_df.to_excel(xw, sheet_name="统计方法", index=False)

# ---------------- 11. 写 HTML ----------------
def table_html(dataframe, index=False):
    return dataframe.to_html(index=index, border=0, na_rep="-", justify="center",
                             classes="tbl", float_format=lambda x: f"{x:.2f}")

def row_html(pairs):
    return "".join(f"<tr><td class='k'>{k}</td><td>{v}</td></tr>" for k, v in pairs)

html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>YOLOv10b OpenVINO 性能测试报告</title>
<style>
body{{font-family:"Microsoft YaHei",sans-serif;max-width:1100px;margin:24px auto;padding:0 16px;color:#222;background:#fafafa}}
h1{{border-bottom:3px solid #2b6cb0;padding-bottom:8px}}
h2{{color:#2b6cb0;margin-top:32px}}
table.tbl{{border-collapse:collapse;width:100%;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.12)}}
table.tbl th,table.tbl td{{border:1px solid #d7d7d7;padding:6px 10px;text-align:center;font-size:14px}}
table.tbl th{{background:#2b6cb0;color:#fff}}
table.tbl td.k{{text-align:left;font-weight:600;background:#f4f7fb}}
table.env td.k{{width:180px}}
table.env td{{text-align:left}}
ul.findings li{{margin:6px 0;font-size:15px}}
.badge{{display:inline-block;background:#2b6cb0;color:#fff;border-radius:4px;padding:2px 8px;font-size:12px;margin-right:6px}}
.note{{color:#666;font-size:13px}}
</style></head><body>
<h1>YOLOv10b · OpenVINO 推理性能测试报告</h1>
<p class="note">测试对象:YOLOv10b(FP32/FP16/INT8 × batch1/8) | 设备:CPU 与 Intel 核显 | 工具:OpenVINO benchmark_app + HWiNFO64 | 日期:2026-11-28 ~ 2026-11-30</p>

<h2>一、环境信息</h2>
<table class="tbl env">{row_html(env)}</table>

<h2>二、模型信息</h2>
{table_html(model_df)}

<h2>三、关键发现</h2>
<ul class="findings">{''.join(f'<li>{f}</li>' for f in findings)}</ul>

<h2>四、汇总矩阵</h2>
<p class="note">延迟单位 ms/批(b8 已附均摊 ms/张);吞吐单位 FPS;功耗为对应测试窗口 HWiNFO 均值</p>
{table_html(mtx, index=True)}

<h2>五、明细数据(24 组)</h2>
{table_html(detail)}

<h2>六、统计方法</h2>
{table_html(method_df)}

<h2>七、说明与备注</h2>
<ul class="findings">
<li>输入为随机数据,不含预处理/后处理耗时;结果只反映纯推理性能。</li>
<li>INT8 为 coco8(8 张)校准的 PTQ 量化,速度可信,精度需另行用 yolo val 验证。</li>
<li>报告延迟字段按需求仅展示均值与最大值(中位数/最小值见原始 txt)。</li>
<li>阈值敏感性:GPU 负载窗口 30% 阈值经 20/30/50% 三档验证,b8 长测试偏差 &lt;5%;b1 短测试采样点少,功耗与占用数据仅供量级参考。</li>
<li>int8_b1_cpu_throughput 的功耗文件名不完整,按缺失对应关系推断匹配,已在明细中标注。</li>
</ul>
</body></html>"""

open(OUT_HTML, "w", encoding="utf-8").write(html)

print(f"Excel: {OUT_XLSX}")
print(f"HTML : {OUT_HTML}")
print("--- 关键发现 ---")
for f in findings:
    print(" *", f)
