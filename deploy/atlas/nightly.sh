#!/bin/bash
# Nightly on Atlas: usage summaries (cron on mikrus), then log rotation (logrotate there).
set -u
cd "$HOME/git/Momentum" || exit 1
venv/bin/python scripts/momentum_usage_summary.py --period daily
[ "$(date +%u)" = 7 ] && venv/bin/python scripts/momentum_usage_summary.py --period weekly
# Copy + truncate: the bot keeps bot.log open in append mode.
stamp=$(date +%Y%m%d)
if [ -s bot.log ] && [ ! -e "bot.log-$stamp.gz" ]; then
  gzip -c bot.log > "bot.log-$stamp.gz" && : > bot.log
fi
find . -maxdepth 1 -name 'bot.log-*.gz' -mtime +14 -delete
: > "$HOME/Library/Logs/momentum-stderr.log"  # duplicates bot.log; kept only for startup crashes
