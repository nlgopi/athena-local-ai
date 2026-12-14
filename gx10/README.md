# GX10

Files for the Linux machine that serves the large models.

- `systemd/athena-ollama-link.service` is a user service. It forwards Ollama from 127.0.0.1 to the cable address. The address, subnet, and port come from `~/athena-clean/athena.conf`. `scripts/install-gx10.sh` installs it. It does not need a password.
- `systemd/ollama.service.d/parallel.conf.example` is optional and not installed. It needs an administrator password. See the [roadmap](../ROADMAP.md).
- `open-webui/` is an optional browser page. Athena does not use it. The compose file is new. It was not copied from a machine.

Ollama's own system service is left as the official installer created it. This repository does not replace that file.
