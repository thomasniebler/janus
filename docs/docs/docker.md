# Docker

Run Janus in a container: on your own machine, on a home server or in a cloud. One container holds all of Janus, and one volume holds all of its data. A local model and an HTTPS proxy can run beside it.

```mermaid
flowchart LR
    browser[Browser] -->|HTTPS| proxy[Caddy, optional]
    proxy --> janus[Janus]
    janus --> data[(Volume: data)]
    janus --> model[Ollama, optional]
    janus --> cloud[Model provider of your choice]
```

## Start

You need Docker with Compose 2.24 or newer and a git checkout. The first build takes a few minutes.

```bash
git clone https://github.com/thomasniebler/janus.git
cd janus
docker compose up -d
docker compose exec janus janus user bootstrap-admin admin
```

The last command asks for a password. Then open `http://localhost:8080` and log in. Janus creates its secret key on the first start, so there is nothing to configure before.

Only the machine itself can reach this address. For other devices, set up [HTTPS](#https-on-a-server).

If port 8080 is taken, write `JANUS_PORT=8090` into a file named `.env` beside `compose.yaml` and run `docker compose up -d` again.

## Use a private model

### Ollama in a container

Add the profile to `.env`, start it and download a model:

```bash
echo "COMPOSE_PROFILES=ollama" >> .env
docker compose up -d
docker compose exec ollama ollama pull llama3
```

In **Settings → AI & Models → Models**, pick **Ollama**, set the base URL to `http://ollama:11434` and choose the model. Ollama is reachable only from Janus, and everything stays on this machine.

Without a graphics card, answers take long. To hand an NVIDIA card to Ollama, install the NVIDIA Container Toolkit and create `compose.override.yaml`:

```yaml
services:
  ollama:
    gpus: all
```

### Ollama on the host

Use the base URL `http://host.docker.internal:11434`. Ollama must listen on more than `127.0.0.1` for that (`OLLAMA_HOST=0.0.0.0`); keep its port closed in the firewall.

### Another server

- **vLLM and other servers with an OpenAI-compatible API**: pick **OpenAI** and enter the server as base URL. Janus treats every provider except Ollama as a cloud model, so it still warns that data leaves your network.
- **Azure OpenAI**: pick **Azure OpenAI** and enter your resource. See [Quickstart](quickstart.md#5-connect-a-model).

## HTTPS on a server

Point a domain at the server and open ports 80 and 443. Then create `.env`:

```bash
JANUS_DOMAIN=janus.example.com
COMPOSE_PROFILES=https
```

`docker compose up -d` starts Caddy beside Janus, which gets a certificate for the domain. For Caddy and Ollama together, write `COMPOSE_PROFILES=https,ollama`.

If you already have a reverse proxy, set only `JANUS_DOMAIN` and forward the domain to `127.0.0.1:8080`, WebSocket upgrades included. `JANUS_DOMAIN` tells Janus its public address and that exactly one proxy stands in front of it.

## Other settings

Put environment variables from [Configuration](configuration.md#all-settings) into a file named `janus.env` beside `compose.yaml`, one per line, and run `docker compose up -d`:

```bash
JANUS_GOOGLE_CLIENT_ID=...
JANUS_GOOGLE_CLIENT_SECRET=...
```

The address, port and proxy settings always come from `.env`. Keep both files private; git ignores them.

`janus` commands run in the container, for example `docker compose exec janus janus config show`. The log is in `docker compose logs -f janus`.

## Update

Automatic updates are off in a container. [Back up](#back-up-and-move) first, because Janus takes no database snapshot here, then:

```bash
git pull
docker compose up -d --build
```

## Back up and move

Everything Janus keeps is on the volume `janus_data`: settings, database, encryption key, WhatsApp sessions, images and files. Stop Janus and pack it:

```bash
docker compose stop janus
docker run --rm --user root --entrypoint tar -v janus_data:/data janus:local -cz -C /data . > janus-backup.tar.gz
docker compose start janus
```

The archive contains the encryption key and your secret key. Store it like a password.

To move to another machine, take a checkout, `.env`, `janus.env` and the archive there, then unpack it before the first start:

```bash
docker compose build
docker compose create janus
docker run --rm -i --user root --entrypoint tar -v janus_data:/data janus:local -xz -C /data < janus-backup.tar.gz
docker compose up -d
```

Never run both copies at once: both would read your mailboxes and run your automations.

## Move an existing install into the container

Stop the existing Janus, and switch off its service so it does not come back. Then copy its data and settings:

```bash
docker compose build
docker compose create janus
docker run --rm --user root --entrypoint sh \
  -v janus_data:/data \
  -v "$HOME/.local/share/janus:/from/share:ro" \
  -v "$HOME/.config/janus:/from/config:ro" \
  janus:local -c 'mkdir -p /data/share /data/config \
    && cp -r /from/share /data/share/janus \
    && cp -r /from/config /data/config/janus \
    && chown -R janus:janus /data'
docker compose up -d
```

Remove `database_url`, `fernet_key_path`, `log_file_path` and `image_storage_dir` from the old `settings.toml` first if you set them, because their paths do not exist in the container. Pair WhatsApp again afterwards: Janus remembers the old path of its session.

## Limits

- **One container per volume.** A second one on the same volume refuses to start. Do not scale the service.
- **Keep the volume on a local disk.** SQLite is not safe on network storage such as NFS or SMB.
- **No desktop features**: no tray icon and no desktop notifications.
- **Shell and coding-agent tools** see only the container, and the coding agents are not installed in it.
