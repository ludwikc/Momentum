#!/bin/bash
# Move the live bot from mikrus to Atlas. Run by hand, on Atlas:
#   deploy/atlas/cutover.sh check      only checks, changes nothing
#   deploy/atlas/cutover.sh go         stops mikrus, copies fresh data, starts Atlas
#   deploy/atlas/cutover.sh rollback   stops Atlas, starts mikrus again
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="/opt/homebrew/bin:$PATH"
agents="$HOME/Library/LaunchAgents"
jobs="local.atlas.momentum local.atlas.momentum-nightly"
remote() { ssh -o BatchMode=yes -o ConnectTimeout=10 mikrus "$@"; }

stop_atlas() {
  for j in $jobs; do
    launchctl bootout "gui/$(id -u)/$j" 2>/dev/null || true
    rm -f "$agents/$j.plist"
  done
}

check() {
  local bad=0
  need() { if eval "$2" >/dev/null 2>&1; then echo "OK    $1"; else echo "BRAK  $1"; bad=1; fi; }
  need "ffmpeg" "command -v ffmpeg"
  need "opus" "venv/bin/python -c 'import sys; from opus_loader import ensure_opus; sys.exit(not ensure_opus())'"
  need "private.py, .env, klucz Drive" "test -s private.py -a -s .env -a -s gdrive_service_account.json"
  need "baza lekcji i dźwięk startowy" "test -s data/knowledge.jsonl -a -s data/now_recording.mp3"
  need "Ollama i wybrany model" "ollama show \"\$(sed -n 's/^MOMENTUM_OLLAMA_MODEL=//p' .env)\""
  need "model rozmów (jeśli ustawiony)" "m=\$(sed -n 's/^MOMENTUM_OLLAMA_CHAT_MODEL=//p' .env); test -z \"\$m\" || ollama show \"\$m\""
  need "lokalny Whisper" "HF_HUB_OFFLINE=1 venv/bin/python -c 'import mlx_whisper; from huggingface_hub import snapshot_download as s; import local_whisper as w; s(w.MODEL)'"
  need "SSH do mikrusa i sudo" "remote 'sudo -n true'"
  return $bad
}

case "${1:-check}" in
  check) check ;;
  go)
    check
    if remote 'test -n "$(find Momentum/recordings -name "*.wav" -mmin -2)"'; then
      echo "Trwa nagrywanie na mikrusie. Spróbuj po spotkaniu."; exit 1
    fi
    remote 'sudo -n systemctl disable --now momentum-bot'
    if remote 'systemctl is-active --quiet momentum-bot'; then echo "Mikrus dalej działa, przerywam."; exit 1; fi
    trap 'echo "Błąd: wracam na mikrusa."; stop_atlas; remote "sudo -n systemctl enable --now momentum-bot"' ERR
    remote "crontab -l | sed -E '/momentum_usage_summary.py/s/^([^#])/#atlas \1/' | crontab -"
    rsync -a mikrus:Momentum/transcripts mikrus:Momentum/data .
    mkdir -p recordings
    for j in $jobs; do
      cp "deploy/atlas/$j.plist" "$agents/"
      launchctl bootstrap "gui/$(id -u)" "$agents/$j.plist"
    done
    sleep 25
    launchctl print "gui/$(id -u)/local.atlas.momentum" | grep -E "state = running"
    grep -E "Synced|Logged in|ERROR|Traceback" bot.log | tail -15
    ;;
  rollback)
    stop_atlas
    remote "crontab -l | sed 's/^#atlas //' | crontab -; sudo -n systemctl enable --now momentum-bot; systemctl is-active momentum-bot"
    ;;
  *) echo "check | go | rollback"; exit 2 ;;
esac
