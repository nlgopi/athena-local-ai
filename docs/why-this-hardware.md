# Why this hardware

Athena uses two machines on purpose. One stays near you, quiet, and always ready to listen. The other has the memory and the NVIDIA software for the large models. They talk over a short Ethernet cable so that traffic does not go through the rest of the house network.

The only measured speeds in this repository are in [hardware-facts.md](hardware-facts.md). This page does not add new ones. Prices later on are rough ranges, not quotes.

## Why a Mac mini

The machine in the notes is a Mac mini with an Apple M5 Pro and 48 GB of unified memory.

- It is quiet and uses little power, so it can stay on. Athena is a thing you talk to during the day, not a job you start and stop.
- The microphone, the speaker, and the on-screen display belong next to you. The Mac mini has no built-in microphone, so you plug one in, but the rest of the desk setup is ordinary: sound in, sound out, a screen.
- Unified memory means the processor and the graphics share one pool. That suits the small routing model and a medium local model without a separate graphics card.
- 48 GB is enough for the pieces that actually run here. The routing model `qwen3.5:4b-q8_0` is about 5.2 GB. The local model `qwen3.6:35b-a3b` is about 23 GB. macOS, Hermes, and the voice sit alongside them.
- macOS is where the wake word, the microphone permission, Terminal, and the display already work together.

The Mac is the front door. It is not trying to be the fastest place to run a large model. The first answer while the local model loads was about 21 seconds in the notes. That is acceptable for a quick question and a poor place to do all of the heavy work.

## Why an ASUS Ascent GX10

The GX10 in the notes is an NVIDIA GB10 machine (Grace Blackwell) with 128 GB of unified memory. Linux reports about 121 GiB usable. It runs NVIDIA DGX OS, which is Ubuntu 24.04, and Ollama.

- **128 GB of unified memory** is the reason to buy it. A 30B model at the compression used here is about 18 to 22 GB (`qwen3-coder:30b` is 18 GB, `qwen3.6:35b-a3b` is 22 GB on this machine). There is room to try larger models, on the order of 30B to 120B, depending on how hard they are compressed and what else is loaded. A graphics card with 24 GB cannot do that in one memory pool.
- **CUDA.** Ollama on this box uses the NVIDIA stack. The experimental notes about vLLM also assume NVIDIA. Those experiments are not what Athena runs today. See the [roadmap](../ROADMAP.md).
- **It costs less than a big GPU workstation**, and it takes less space. It is a small box, not a tower with a high-end card, a large power supply, and a noisy case. The price band is in the alternatives section below, marked as approximate.
- **The measured speed is already useful.** On this GX10, `qwen3.6:35b-a3b` did about 87 tokens per second on the day Athena was set up. Across 163 saved responses the median was 95.8 tokens per second. Short tests reached about 97 to 106. A warm 512-token coding reply took about 5.2 seconds. A cold load was about 7 seconds in the setup notes, and the median load in the benchmark notes was 5.4 seconds.

The limit today is not the cable. The cable is 2.5 gigabit, and a ping in the notes was about 0.6 milliseconds. The limit is that Ollama on the GX10 handles one request at a time. Two short replies at once took 11.1 seconds for the pair. Four took 22.1 seconds. They queued. The total speed stayed near 92 tokens per second. Overlapping those jobs is a software setting, described in the roadmap, not a reason to buy a different computer first.

Ollama on the GX10 stays on 127.0.0.1. A small user service forwards the cable address to it and accepts only the cable subnet. The rest of the network does not get a direct door to the model.

## Alternatives

Prices below are **rough ranges in US dollars, around late 2026, before tax**. They are not quotes. They change with memory, sales, and who is selling. Check the current price before you buy.

No speed numbers are given for these other machines. We did not measure them.

### Mac Studio (M-series Ultra or Max, with a lot of memory)

A Mac Studio is the same idea as the Mac mini, with more room in the memory pool if you pay for it. High-memory Ultra builds can reach 128 GB and beyond. You could try to do Athena on one computer: voice, display, and the large model together.

Approximate price: often about $4,000 to $10,000. The high-memory builds are the expensive end.

Tradeoff: one plug and one computer, which is simpler. You give up CUDA. A lot of model software is tested on NVIDIA first. Apple silicon is strong for its own tools, and it is not the same path as the GX10 notes. You also put the large model on the machine that shares a desk with you. A Studio is still quiet. It is just no longer a split between "the listener" and "the heavy box".

### NVIDIA DGX Spark, and other GB10 boxes

The ASUS Ascent GX10 is one brand of GB10 machine. NVIDIA's DGX Spark is the same class of computer: Grace Blackwell, 128 GB unified memory, a small chassis, DGX OS. Other vendors sell the same kind of board in their own case.

Approximate price: Spark-class machines have been sold at roughly $3,000 to $4,000. Other brands sit near that, sometimes a bit under or over.

Tradeoff: Athena does not care about the logo. It needs Linux, Ollama, the memory, and a wired port you can give a fixed address. Compare ports, noise, and who will ship a replacement. Do not expect a different GB10 box to beat the numbers in the hardware notes by magic. It is the same kind of chip.

### AMD Ryzen AI Max+ 395 mini PCs (128 GB)

These are small PCs with a large unified memory pool, often sold with 128 GB. They can load the same general size of model as the GX10.

Approximate price: often around $2,000. Smaller brands can be less, and more finished machines can be more.

Tradeoff: the memory is the feature you want. The software path is the catch. Ollama and the experimental servers in the notes are most at home on NVIDIA CUDA. AMD support exists and it is less predictable. Buy one if you are willing to check that the GPU is actually doing the work, and if you accept that this repository's install steps were written for the NVIDIA box.

### A desktop with an RTX 4090 or RTX 5090

A normal tower with one recent NVIDIA card is the classic "fast local model" build. CUDA works. Tokens per second are strong for models that fit on the card.

A 4090 has 24 GB of graphics memory. A 5090 has 32 GB. The 22 GB model used here can fit on a 4090, tightly. A 70B model generally does not, unless it is compressed very hard. A 120B model does not fit on one of these cards. Extra system memory does not work like the unified memory on the GX10 or a Mac. The card has its own memory, and that is the limit.

Approximate price: a 4090 card was often about $1,600 to $2,000 new, and a whole PC around one is often about $2,500 to $4,000. A 5090 card has been roughly $2,000 or more, and a whole PC is often about $3,500 to $6,000. Used prices and sales change these numbers a lot.

Tradeoff: a good buy when you know the model fits on the card and you do not mind the noise, the power, and the size. A poor match for "keep a 30B to 120B model loaded in one pool, in a small quiet box".

### A used machine with more than one RTX 3090

A 3090 has 24 GB. Two or three of them can hold a larger model by splitting it across the cards. Used workstations like this are common.

Approximate price: a used 3090 is often about $600 to $900. A used two-card computer is often about $2,000 to $4,000, depending on the power supply, the motherboard, and how tired the cards are.

Tradeoff: a lot of graphics memory for the money, and a machine that is hot, loud, and fiddly. You become the person who checks that the cards are spaced, powered, and not overheating. It is a workshop computer, not the quiet half of Athena.

### A Raspberry Pi or a Jetson, for the voice only

A Pi or a small Jetson can run a wake word, a tiny speech model, or a very small chat model. It can sit by a microphone. It cannot run the 30B models in this setup.

Approximate price: a Raspberry Pi 5 board is about $80, and a small kit with power and a microphone is often under $200. A Jetson Orin Nano kit has been about $250 to $500.

Tradeoff: fine as a side box that only listens and speaks, if you already have a bigger machine doing the thinking. Not a replacement for the Mac mini and the GX10 together. You would be rebuilding the voice path for a different operating system, for little gain, because the Mac already does that job.

### A cloud fallback

A hosted model is the easiest way to get a good answer, and it is the opposite of this project. The audio, the documents, and the questions leave the house. You need the internet. The bill does not stop.

Approximate cost: light personal chat is often a few dollars a month. Leaving a large model running on a rented GPU can be tens of dollars a month, and it can reach a few hundred if it runs all day. It depends on the provider and how much you use it.

Tradeoff: useful when you are away from these machines, or when you want to try a model you will not download. Do not put a cloud key into Athena if the point is that the assistant stays local. This repository does not ship a cloud setup.

## Why not just one of these

The Mac mini is the right always-on listener. It is the wrong place to make the large model fast. The GX10 is the right place for that model. It is the wrong place to hang a microphone and a speaker you talk to in the kitchen or the office. The cable is a few dollars and keeps the two jobs apart.

If you only have the Mac, use [Mac-only mode](mac-only-mode.md). If you later want one bigger Apple machine instead of two boxes, the Studio section above is the honest comparison: simpler, no CUDA, and a different price.
