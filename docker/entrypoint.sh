#!/bin/sh
# Give a fresh data volume its own secret key, then run the command.
# An existing settings file or JANUS_SECRET_KEY is left alone.
set -eu

settings="$XDG_CONFIG_HOME/janus/settings.toml"
if [ -z "${JANUS_SECRET_KEY:-}" ] && [ ! -e "$settings" ]; then
  umask 077
  mkdir -p "$(dirname "$settings")"
  key=$(python -c 'import secrets; print(secrets.token_hex(32))')
  printf '# Created on the first start of the container.\nsecret_key = "%s"\n' "$key" > "$settings"
fi

exec "$@"
