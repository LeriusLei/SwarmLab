#!/bin/sh
set -eu
cd "$(dirname "$0")"
for py in .venv/bin/python python3 python; do
  if "$py" -c 'import sys; sys.exit(sys.version_info < (3, 11))' >/dev/null 2>&1; then
    exec "$py" -B -m swarmlab.studio --open "$@"
  fi
done
echo 'Install Python 3.11+ for new studies. Open RESEARCH.html for offline examples.' >&2
exit 1
