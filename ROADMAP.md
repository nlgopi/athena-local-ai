# Roadmap

This is the short list of what to do next. It is not a build plan with dates, and this version of Athena does not include the work below.

The measured numbers cited here are copied from [docs/hardware-facts.md](docs/hardware-facts.md). They were not re-measured for this file.

## Speed: 3 to 5 jobs at once

Athena will accept up to 3 background jobs (`MAX_JOBS` in `athena.conf`). The GX10 does not actually run them side by side. Its Ollama is set to one request at a time (`OLLAMA_NUM_PARALLEL=1`). Extra requests wait in a queue.

The notes are specific. Two simultaneous 512-token replies took 11.1 seconds for the pair. Four took 22.1 seconds for the whole batch. The total speed stayed near 92 tokens per second. The requests queued. They did not overlap. A single stream of the same model is much quicker: about 87 tokens per second on setup day, median 95.8 across 163 saved responses, and about 97 to 106 in short tests.

The aim is 3 to 5 overlapping jobs, without guessing. Change one thing, measure, and write the new number next to the old one.

Levers:

- **`OLLAMA_NUM_PARALLEL`** on the GX10. An example systemd drop-in is in `gx10/systemd/ollama.service.d/parallel.conf.example`. It is not installed for you, because it needs an administrator password and it restarts Ollama. After you set it, set `GX10_PARALLEL` in `athena.conf` to the same number. That second value is only used for spoken time estimates. It does not change the server.
- **`OLLAMA_MAX_LOADED_MODELS`.** The Mac wants two models resident: the small judge and the local answering model. The GX10 has two large models installed (`qwen3.6:35b-a3b` and `qwen3-coder:30b`). If the server unloads one to load the other, the next request pays the load time (about 5 to 7 seconds in the notes). Allowing two loaded models avoids that, and it uses more of the 128 GB.
- **Context length and the KV cache.** The Mac's Ollama is started with a 65,536 token window because Hermes wants at least 64k. A long window uses memory that parallel requests also need. Shortening it can make room for more jobs. Do not shorten it until a normal conversation still fits. This is a memory trade, not a free speedup.
- **vLLM or SGLang on the GX10, later.** An experiment that is **not deployed** ran the same four short replies in 6.4 seconds, and two in 7.9 seconds, with vLLM 0.28.0 and TensorFold 1.2.6 and NVFP4 weights. The notes put the batch speed near 320 and 258 tokens per second. Those programs are not part of Athena. Switching would replace the Ollama URL for the heavy model. Measure the Ollama settings above first, so you know whether the extra server is worth running.

How to measure:

1. Use a fixed reply length. The existing notes used 512 tokens. Keep that, so the new numbers compare with 11.1 seconds and 22.1 seconds.
2. Run 1 request, then 3 at once, then 5 at once.
3. Write down the time for the whole batch, and the tokens per second for the whole batch. One fast stream can hide a queue.
4. Change a single setting. Repeat. Keep the previous numbers.
5. Stop if answers get worse, the machine runs out of memory, or the gain is too small to care about.
6. Do this on the GX10 while you are not in the middle of a real conversation. Mac-only mode keeps the Mac from sending work over while you test.

## Connectors for personal and small-business work

The assistant can already use tools on the Mac through Hermes. The useful next step is connectors for ordinary work, through MCP (a common way for an assistant to call a tool the user approves):

- Email
- Calendar
- Documents
- Accounting and invoices
- A simple CRM: contacts and follow-ups

This version does not include those connectors. When they are added, keep them small and obvious:

- Start read-only. Looking up a meeting or an invoice comes before sending mail or changing a record.
- The account belongs to the person using Athena. This is a personal setup, not a shared company login.
- Prefer a tool the user can turn off. Prefer one that can run on the Mac or the GX10 when that exists.
- Tokens and passwords stay out of git. `athena.conf` is already ignored. The gitleaks check on pull requests is there for this reason.
- Add one connector at a time, with a plain sentence that says what Athena is allowed to do.

Voice stays the front door. A connector should answer a spoken question ("what's on tomorrow?", "did that invoice get paid?") and should ask before it changes anything, the same way Athena already asks before a risky action on the Mac.
