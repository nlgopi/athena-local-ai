# Roadmap

## Measure larger queues

Athena limits concurrent background work to the lower of MAX_JOBS and GX10_PARALLEL. Start with one slot. A separate two-slot hardware trial showed overlap with a single warm model. See [the measurement notes](docs/hardware-facts.md). Validate other models and longer conversations before raising the limit.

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
