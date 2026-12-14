# Open WebUI (optional)

Athena does not need this. It is a web page for chatting with the models on the GX10, in a browser, on the GX10 itself.

What was known when this repository was written:

- It was running in Docker.
- It listened on 127.0.0.1 port 8080.
- It reported version 0.13.3.
- It talked to Ollama on 127.0.0.1 port 11434.
- No compose file was found on the machine, so `docker-compose.yml` here is a fresh file, not a copy.

`scripts/install-gx10.sh` copies the compose file to `~/athena-clean/open-webui/` and fills in the ports from `athena.conf`. It does not start Docker.

To start it yourself, after Docker is installed:

```bash
docker compose -f ~/athena-clean/open-webui/docker-compose.yml up -d
```

Then open `http://127.0.0.1:8080` on the GX10. It is not exposed on the cable or on Wi-Fi.

The NVIDIA DGX Dashboard on port 11000 is a separate NVIDIA page. Athena does not use that either.
