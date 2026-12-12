#!/usr/bin/env bash
# The backend container has no git, so eval_version is computed here (technical_plan §17.4).
set -euo pipefail
cd "$(dirname "$0")/.."

dirty=$(git status --porcelain -- backend knowledge targets/vampi)
if [ -n "$dirty" ]; then
  echo "Refusing to run: uncommitted changes under backend/, knowledge/ or targets/vampi:" >&2
  echo "$dirty" >&2
  exit 1
fi

eval "$(python3 evals/versioning.py)"
echo "eval_version $EVAL_VERSION (git $GIT_SHA)"

exec docker compose exec \
  -e LANGSMITH_TRACING=true \
  -e LANGSMITH_PROJECT=vrpipe-eval \
  -e PYTHONPATH=/app \
  backend uv run python /evals/run_experiment.py \
  --eval-version "$EVAL_VERSION" --git-sha "$GIT_SHA" --vampi-commit "$VAMPI_COMMIT" "$@"
