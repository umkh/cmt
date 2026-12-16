#!/bin/sh
# Installs the cmt command and, if Rex is configured, the Rex plugin.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
bin_dir=${CMT_BIN_DIR:-"$HOME/.local/bin"}
rex_dir=${XDG_CONFIG_HOME:-"$HOME/.config"}/rex

command -v python3 >/dev/null 2>&1 || { echo "cmt needs python3" >&2; exit 1; }

mkdir -p "$bin_dir"
install -m 755 "$here/bin/cmt" "$bin_dir/cmt"
echo "installed $bin_dir/cmt"

case ":$PATH:" in
  *":$bin_dir:"*) ;;
  *) echo "note: $bin_dir is not in your PATH" ;;
esac

if [ -d "$rex_dir" ]; then
  mkdir -p "$rex_dir/plugins/cmt/lua/cmt"
  install -m 644 "$here/lua/cmt/init.lua" "$rex_dir/plugins/cmt/lua/cmt/init.lua"
  echo "installed Rex plugin in $rex_dir/plugins/cmt"
  echo "add the lines from the README to $rex_dir/init.lua, then run: rex config reload"
fi
