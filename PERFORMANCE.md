# Preview performance

Measured on Windows 11 build 26200 with Python 3.12.14. Each case ran for one second, with the stage set to 30 FPS, an animated circle effect, one active executor and a 64-fixture viewport. The process CPU percentage is normalized to one logical core. Working set is the process RSS reported by Windows. Callback latency is lateness of a 50 ms Tk timer. Simulated network time includes building and decoding both protocols in-process; it does not measure network or physical DMX timing.

| Fixtures | Universes | Rendered FPS | CPU % of one core | Working set MiB | Tk callback p95 lateness ms | Simulated network p95 ms |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 32 | 1 | 29.0 | 14.1 | 41.4 | 2.22 | 0.07 |
| 64 | 1 | 27.0 | 26.6 | 41.7 | 3.97 | 0.13 |
| 128 | 2 | 27.0 | 28.1 | 41.8 | 4.16 | 0.18 |
| 256 | 4 | 27.0 | 26.6 | 41.9 | 3.24 | 0.29 |
| 512 | 8 | 27.0 | 26.6 | 42.2 | 4.86 | 0.62 |
| 1,024 | 16 | 27.9 | 29.6 | 42.9 | 4.37 | 1.15 |

The previous 1,024-fixture sample measured 27.0 FPS, 32.8% CPU and 42.8 MiB. Its Tk callback p95 lateness was 1.41 ms and its simulated network p95 was 1.30 ms. Short samples vary, so repeat these runs before interpreting small differences. Run `python benchmark_preview.py --seconds 10` for a longer local sample. Long-running behavior, platform comparisons, and physical wire timing remain pending.

## Release-audit run

The 60-second Windows test used 1,024 fixtures over 16 logical universes with a 30 FPS target. The animated preview measured 29.9 FPS, 29.9% of one logical core, a 42.7 MiB working set, 3.06 ms p95 Tk callback lateness, and 1.48 ms p95 simulated network encoding and decoding time. The 10-second static run redrew once, used 4.8% of one core and 42.8 MiB, and measured 0.49 ms p95 Tk callback lateness. This run does not establish multi-hour behavior or physical network timing.

During a separate 750 ms Tk stall, the isolated bench worker wrote 13 frames to a mocked serial port. Its last slot value was zero before Tk resumed. The legacy output path still schedules writes through Tk.
