# Athena hardware and software facts (verified 13 Dec 2026, read-only checks)

These are the only measured speeds in this repository. They were not re-measured for this write-up. Other documents cite this file. They do not add new benchmark numbers.

Each row says how it was checked. "Docs" = the notes this repository was written from (they are now the setup guide, not a diary). "Bench notes" = a separate GX10 inference benchmark write-up dated 10 Nov 2026. No benchmarks were run for this file.

## Mac mini (the voice front-end)
| Item | Value | Checked by |
|---|---|---|
| Model | Mac mini, identifier Mac17,16 | system_profiler |
| Chip | Apple M5 Pro, 18 CPU cores (6 "Super" + 12 Performance) | system_profiler |
| Memory | 48 GB unified | system_profiler / sysctl (51,539,607,552 bytes) |
| macOS | 27.2.1 (build 26B131), Darwin kernel 27.2.0, arm64 | sw_vers / uname |
| Ollama | 0.40.16, Athena's own copy under ~/athena-clean/tools/ollama, run as "ollama serve" on 127.0.0.1:11434 by start.sh (context 65536, keep-alive forever) | ollama --version, ps |
| Models (ollama list) | qwen3.6:35b-a3b (23 GB, main local model); qwen3.5:4b-q8_0 (5.2 GB, the small "judge" that routes requests) | ollama list |
| Voice | Kokoro (kokoro-onnx) server on 127.0.0.1:8880, Whisper "small" speech-to-text on CPU via Hermes | Docs |
| Agent | Hermes Agent with two plugins: athena_hud and gx10_router | files |

Note: the task brief said "qwen3.5:4b". What is actually installed is the 8-bit build, **qwen3.5:4b-q8_0**.
Note: the Mac's qwen3.6:35b-a3b (23 GB) and the GX10's (22 GB) have different image IDs, so they are not byte-identical pulls.

## GX10 (the heavy-work model server) - ASUS Ascent GX10, NVIDIA DGX Spark class
| Item | Value | Checked by |
|---|---|---|
| Chip | NVIDIA GB10 (Grace Blackwell), arm64 | nvidia-smi -L |
| Memory | 128 GB unified (Linux reports 121 GiB usable) | free -g |
| OS | NVIDIA DGX OS (DGX Spark OTA 7.6.0) on Ubuntu 24.04.5 LTS, kernel 7.0.0-1027-nvidia | /etc/dgx-release, /etc/os-release, uname |
| NVIDIA driver | 580.196.07 (after the 13 Dec 2026 OS update; the 10 Nov bench notes show 580.178.04) | nvidia-smi |
| Ollama | 0.40.15, stock systemd service (user "ollama"), listens on 127.0.0.1:11434; no drop-ins | ollama --version, systemctl cat ollama |
| Models (ollama list) | qwen3.6:35b-a3b (22 GB, Q4_K_M per Docs) and qwen3-coder:30b (18 GB) | ollama list |
| Parallelism | Ollama processes one request at a time (OLLAMA_NUM_PARALLEL=1, per Docs); no override is installed | Docs, systemctl show ollama |
| Cable link | user unit athena-ollama-link (socat) relays 192.168.246.2:11434 -> 127.0.0.1:11434; Mac side is 192.168.246.1/24; 2.5 Gb/s, ~0.6 ms | systemctl --user cat, Docs, ss -ltn |
| Open WebUI | listening on 127.0.0.1:8080, reports version 0.13.3. It runs in a Docker container (the process sits in a docker-*.scope cgroup) | ss, /api/version, /proc cgroup |
| DGX Dashboard | 127.0.0.1:11000 | ss |

Open WebUI caveat: no run script or compose file exists in the home folder, and the Docker socket is not readable without sudo, so the exact docker run/compose settings could not be captured. See gx10/open-webui/README.md.

## Measured speeds that already exist in the notes (rough; none were re-measured)
| What | Number | Source |
|---|---|---|
| qwen3.6:35b-a3b on the GX10, single stream decode | ~87 tokens/s (Athena setup day, 17 Nov); median 95.8 tokens/s over 163 saved responses; 97-106 tokens/s in short functional tests | Docs; Bench notes |
| GX10 cold model load | ~7 s (Docs); median load 5.4 s across the saved responses | Docs; Bench notes |
| GX10 512-token coding reply, warm | ~5.2 s | Bench notes |
| GX10 two / four simultaneous 512-token replies with Ollama (parallel=1) | whole batch 11.1 s / 22.1 s, i.e. ~92 tokens/s total: requests queue instead of overlapping | Bench notes |
| Same four replies with vLLM 0.28.0 / TensorFold 1.2.6 (experimental, NOT deployed, NVFP4 weights) | 7.9 s / 6.4 s whole batch, ~258 / ~320 tokens/s total | Bench notes |
| Judge (qwen3.5:4b-q8_0 on the Mac) | 0.48-0.52 s per routing decision | Docs |
| End to end heavy question through the GX10 | ~17 s for a short JS function; two queued heavy jobs finished in 23.7 s and 20.2 s | Docs |
| Mac first answer while the local model loads | ~21 s | Docs |
| Wake word hit rate | Whisper matched 18 of 20 test clips for "Hey Athena" (built-in engine 8 of 20) | Docs |

## Optional two-slot experiment

A separate GX10 trial used one warm Qwen 3.6 35B A3B model, deterministic synthetic number sequences and two 262,144-token slots. A short request arriving during a long one finished in 0.36 s on average versus 4.03 s with one slot (two pairs per configuration). Five longer requests took 14.85 s versus 20.68 s in one batch per configuration. The first long answer slowed from 4.14 s to 5.36 s. All 13 answers in each configuration matched exactly.

These are server timings. They exclude speech, routing, cold starts and model changes. They do not validate an installation of this public build. Check actual overlap between the first and last output tokens, available memory and cancellation on your own setup.
