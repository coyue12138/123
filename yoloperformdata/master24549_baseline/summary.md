# YOLOv10-B OpenVINO master (2027.0.0-24549-16151121f1c) 时延+吞吐矩阵

- 2026-12-30，Windows，Intel Core Ultra 7 265（8P+12E，无 HT，20 线程）
- openvino.tools.benchmark（master 每夜 wheel），-niter 100
- CPU 时延组：`-hint none -api sync -nthreads {1,8,16}`；CPU 吞吐组：`-hint throughput`（全核）
- GPU：`-hint latency/throughput`；精度锁 fp32→f32、fp16→f16（CPU 无 FP16 单元实际按 f32 算）、int8 按模型
- 占用率为 LHM 每秒采样在单次运行窗口内的均值；本机 BIOS 锁 RAPL MSR，功耗读数恒为 0
- 带 * 的 CPU 8 核时延值取自无采样干扰的第一轮（数值干净），占用率仍为采样窗口均值

| 模式 | 设备 | 线程 | 精度 | batch | 延迟 median (ms) | FPS | CPU占用% | GPU占用%(compute) |
|---|---|---|---|---|---|---|---|---|
| latency | CPU | 16 | fp32 | 1 | 111.34 | 8.75 | 60.0 | - |
| latency | CPU | 16 | fp32 | 4 | 470.13 | 8.43 | 69.3 | - |
| latency | CPU | 16 | fp32 | 8 | 971.58 | 8.17 | 69.6 | - |
| latency | CPU | 16 | fp16 | 1 | 112.19 | 8.76 | 68.6 | - |
| latency | CPU | 16 | fp16 | 4 | 438.03 | 9.05 | 73.6 | - |
| latency | CPU | 16 | fp16 | 8 | 877.48 | 8.98 | 75.5 | - |
| latency | CPU | 16 | int8 | 1 | 41.40 | 23.48 | 59.2 | - |
| latency | CPU | 16 | int8 | 4 | 154.33 | 25.15 | 59.6 | - |
| latency | CPU | 16 | int8 | 8 | 314.10 | 24.87 | 59.9 | - |
| latency | CPU | 8 | fp32 | 1 | 114.22* | 8.63 | 27.0 | - |
| latency | CPU | 8 | fp32 | 4 | 582.61* | 6.81 | 33.3 | - |
| latency | CPU | 8 | fp32 | 8 | 1095.08* | 7.20 | 40.4 | - |
| latency | CPU | 8 | fp16 | 1 | 207.91* | 4.78 | 32.9 | - |
| latency | CPU | 8 | fp16 | 4 | 773.78* | 5.14 | 34.0 | - |
| latency | CPU | 8 | fp16 | 8 | 1479.37* | 5.37 | 39.8 | - |
| latency | CPU | 8 | int8 | 1 | 38.64* | 24.95 | 34.0 | - |
| latency | CPU | 8 | int8 | 4 | 151.53* | 25.67 | 32.9 | - |
| latency | CPU | 8 | int8 | 8 | 318.10* | 24.00 | 29.4 | - |
| latency | CPU | 1 | fp32 | 1 | 716.36 | 1.39 | 8.1 | - |
| latency | CPU | 1 | fp32 | 4 | 2870.74 | 1.39 | 7.6 | - |
| latency | CPU | 1 | fp32 | 8 | 5785.61 | 1.38 | 7.7 | - |
| latency | CPU | 1 | fp16 | 1 | 1037.70 | 0.96 | 7.6 | - |
| latency | CPU | 1 | fp16 | 4 | 4153.04 | 0.96 | 7.7 | - |
| latency | CPU | 1 | fp16 | 8 | 8230.52 | 0.97 | 7.7 | - |
| latency | CPU | 1 | int8 | 1 | 217.74 | 4.57 | 7.7 | - |
| latency | CPU | 1 | int8 | 4 | 884.13 | 4.50 | 7.8 | - |
| latency | CPU | 1 | int8 | 8 | 1795.65 | 4.44 | 7.9 | - |
| latency | GPU | - | fp32 | 1 | 167.38 | 5.92 | 9.1 | 90.6 |
| latency | GPU | - | fp32 | 4 | 676.71 | 5.88 | 9.1 | 98.1 |
| latency | GPU | - | fp32 | 8 | 1356.66 | 5.87 | 9.7 | 98.8 |
| latency | GPU | - | fp16 | 1 | 67.52 | 14.49 | 10.0 | 81.3 |
| latency | GPU | - | fp16 | 4 | 297.25 | 13.27 | 8.7 | 95.8 |
| latency | GPU | - | fp16 | 8 | 616.20 | 12.82 | 9.4 | 97.4 |
| latency | GPU | - | int8 | 1 | 31.09 | 31.46 | 12.3 | 69.6 |
| latency | GPU | - | int8 | 4 | 118.55 | 32.67 | 12.0 | 83.4 |
| latency | GPU | - | int8 | 8 | 231.76 | 33.47 | 9.3 | 91.3 |
| throughput | CPU | - | fp32 | 1 | 450.14 | 11.22 | 78.7 | - |
| throughput | CPU | - | fp32 | 4 | 1930.93 | 10.71 | 90.6 | - |
| throughput | CPU | - | fp32 | 8 | 3351.91 | 10.19 | 92.7 | - |
| throughput | CPU | - | fp16 | 1 | 430.62 | 11.32 | 77.9 | - |
| throughput | CPU | - | fp16 | 4 | 1734.23 | 11.11 | 92.0 | - |
| throughput | CPU | - | fp16 | 8 | 3446.41 | 11.15 | 92.4 | - |
| throughput | CPU | - | int8 | 1 | 106.66 | 39.88 | 59.7 | - |
| throughput | CPU | - | int8 | 4 | 439.31 | 35.24 | 83.5 | - |
| throughput | CPU | - | int8 | 8 | 908.08 | 34.69 | 90.4 | - |
| throughput | GPU | - | fp32 | 1 | 666.38 | 6.00 | 14.6 | 92.8 |
| throughput | GPU | - | fp32 | 4 | 2692.19 | 5.94 | 14.3 | 98.4 |
| throughput | GPU | - | fp32 | 8 | 5499.54 | 5.80 | 14.8 | 98.4 |
| throughput | GPU | - | fp16 | 1 | 268.01 | 14.89 | 13.1 | 83.4 |
| throughput | GPU | - | fp16 | 4 | 1182.34 | 13.53 | 14.1 | 96.6 |
| throughput | GPU | - | fp16 | 8 | 2474.34 | 12.91 | 14.4 | 97.6 |
| throughput | GPU | - | int8 | 1 | 916.87 | 34.57 | 12.5 | 39.9 |
| throughput | GPU | - | int8 | 4 | 468.29 | 34.12 | 13.5 | 84.5 |
| throughput | GPU | - | int8 | 8 | 923.48 | 34.60 | 14.4 | 93.0 |