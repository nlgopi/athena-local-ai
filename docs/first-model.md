# Run your first local model on a Mac

Start with a text question. You can do this first exercise without a microphone, Hermes, a second computer or the Athena installer.

**Ollama** is the program that loads a model and answers requests. A **model** is the set of learned weights it uses. **Athena** adds speech, a display and an optional second computer for larger requests.

## 1. Start Ollama

Install [Ollama for macOS](https://ollama.com/download/mac), move it to Applications and open it. Allow the command-line setup when prompted. Open Terminal and run these commands one line at a time.

```bash
ollama --version
ollama list
```

Look for a version number and a model list. An empty list is normal on a first install. If Terminal says “command not found”, reopen Terminal after completing [Ollama's Mac setup](https://docs.ollama.com/macos). If it cannot connect, open the Ollama app and try again.

## 2. Download a small model and ask a question

```bash
ollama pull qwen3:1.7b
ollama list
ollama run qwen3:1.7b "Explain why the sky looks blue in two short sentences."
```

The first command downloads [Qwen3 1.7B](https://ollama.com/library/qwen3:1.7b), about 1.4 GB. The part after the colon is a **tag** selecting a particular variant. Here, 1.7B means roughly 1.7 billion model parameters. The list should now show that tag. The last command loads it into memory and prints an answer. Exact wording varies. Try changing the question to see how the answer changes.

Once downloaded, you can repeat that question with Wi-Fi off to check that this model can answer locally. Other apps and cloud models can use the network. Avoid entering private information while experimenting.

## 3. Check what is running

```bash
ollama ps
ollama stop qwen3:1.7b
ollama list
```

Run the first command soon after a reply. It shows models currently loaded in memory. Stopping a model releases its memory and keeps the download on disk. See the [Ollama CLI guide](https://docs.ollama.com/cli) for more commands.

If your Mac slows down, close other memory-heavy apps and use a smaller model. Disk size and memory use differ. The **context window** determines how much text the model can consider at once. A larger context generally needs more memory.

## 4. Optional next step — add Athena on one Mac

The small model above is for learning. The default two-machine configuration downloads larger models. To try a smaller, Mac-only setup, prepare the settings **before** running the installer. Use a dedicated test account. You need Git, Homebrew, Python 3.10 or newer and [Hermes Agent](https://github.com/NousResearch/hermes-agent) for this part. Review [the privacy notes](../SECURITY.md).

On this repository’s GitHub home page, choose **Code → Download ZIP** and double-click the download to extract it. If you already cloned the project, use your existing folder. In Terminal, type `cd` followed by a space, drag the extracted project folder into the window and press Return. Run `ls` and check that you see `athena.conf.example` and `scripts` before continuing.

```bash
mkdir -p "$HOME/athena-clean"
cp -n athena.conf.example "$HOME/athena-clean/athena.conf"
nano "$HOME/athena-clean/athena.conf"
```

The copy command preserves an existing settings file. **Replace** the five existing lines below in the editor. Duplicate names cause setup to stop.

```ini
MAC_ONLY=on
GX10=off
MAC_MODEL=qwen3:1.7b
JUDGE_MODEL=qwen3:1.7b
OLLAMA_CONTEXT_LENGTH=4096
```

Press Control-O, Return, then Control-X. Using the same model twice avoids downloading a separate routing model. Mac-only mode skips routing. This is an example for a first experiment. The full voice setup has not been validated on this small model.

```bash
bash scripts/install-mac.sh
bash scripts/doctor.sh
```

The installer downloads voice files and Python packages. The health check should skip the GX10. Voice services can appear offline before starting. When people nearby agree to microphone use, run `~/athena-clean/start.sh`, say “Hey Athena”, and ask a question. Run the health check again from another Terminal. Stop with `~/athena-clean/stop.sh`.

If the model answers in Terminal but Athena does not, check the default microphone, Terminal's microphone permission and the voice service first. If the installer tries to pull a large model, stop it with Control-C and recheck the settings file above. See [Mac-only mode](mac-only-mode.md) or [the two-computer setup](setup-guide.md) when you're ready.
