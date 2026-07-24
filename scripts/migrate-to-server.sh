#!/usr/bin/env bash
# Migrate Musubi Hero runtime state (secrets, tokens, models) to a remote host.
# Code comes from git clone/pull; this script copies what git does not.
#
# Usage:
#   ./scripts/migrate-to-server.sh user@host
#   ./scripts/migrate-to-server.sh user@host --remote-dir ~/apps/musubihero
#   ./scripts/migrate-to-server.sh user@host --dry-run
#   ./scripts/migrate-to-server.sh user@host --no-start --include-logs
#
# Requires: ssh, rsync (or scp), git. Mac and Linux.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

REMOTE_HOST=""
REMOTE_DIR="~/musubihero"
DRY_RUN=0
NO_START=0
SKIP_CLONE=0
INCLUDE_LOGS=0
STOP_LOCAL=0
GIT_REF=""

usage() {
  cat <<'EOF'
Migrate Musubi Hero to a remote Mac/Linux host via SSH.

Usage:
  migrate-to-server.sh user@host [options]

Options:
  --remote-dir PATH   Remote checkout path (default: ~/musubihero)
  --git-ref REF       Branch/tag/commit to checkout after clone/pull (default: current branch)
  --skip-clone        Assume the repo already exists on the remote; only sync state
  --no-start          Do not run docker compose build/up on the remote
  --include-logs      Also copy logs/ (usually unnecessary)
  --stop-local        Stop local docker compose after a successful migrate
  --dry-run           Print what would happen; do not copy or start
  -h, --help          Show this help

What gets synced (gitignored / runtime state):
  config/creds.json
  config/gmail_client_secrets.json   (if present)
  config/trained_db.json             (training flags — avoids a full retrain)
  config/ignore_words.json
  tokens/                            (OAuth tokens)
  data/                              (message JSON + model pickles)

Code on the remote comes from git clone/pull of origin, not from this machine's
working tree (except the paths above).
EOF
}

die() {
  echo "error: $*" >&2
  exit 1
}

info() { echo "==> $*"; }
warn() { echo "warning: $*" >&2; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help)
      usage
      exit 0
      ;;
    --remote-dir)
      [[ $# -ge 2 ]] || die "--remote-dir needs a path"
      REMOTE_DIR="$2"
      shift 2
      ;;
    --git-ref)
      [[ $# -ge 2 ]] || die "--git-ref needs a ref"
      GIT_REF="$2"
      shift 2
      ;;
    --skip-clone) SKIP_CLONE=1; shift ;;
    --no-start) NO_START=1; shift ;;
    --include-logs) INCLUDE_LOGS=1; shift ;;
    --stop-local) STOP_LOCAL=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    -*)
      die "unknown option: $1 (try --help)"
      ;;
    *)
      if [[ -z "${REMOTE_HOST}" ]]; then
        REMOTE_HOST="$1"
      else
        die "unexpected argument: $1"
      fi
      shift
      ;;
  esac
done

[[ -n "${REMOTE_HOST}" ]] || die "missing user@host (try --help)"

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"
}

need_cmd ssh
need_cmd git
if command -v rsync >/dev/null 2>&1; then
  HAS_RSYNC=1
else
  HAS_RSYNC=0
  need_cmd scp
  warn "rsync not found; falling back to scp (slower, less precise)"
fi

cd "${ROOT}"

ORIGIN_URL="$(git remote get-url origin 2>/dev/null || true)"
[[ -n "${ORIGIN_URL}" ]] || die "no git remote 'origin' — set one or use --skip-clone after cloning manually"
CURRENT_BRANCH="$(git rev-parse --abbrev-ref HEAD 2>/dev/null || true)"
if [[ -z "${GIT_REF}" ]]; then
  if [[ -n "${CURRENT_BRANCH}" && "${CURRENT_BRANCH}" != "HEAD" ]]; then
    GIT_REF="${CURRENT_BRANCH}"
  else
    GIT_REF="main"
  fi
fi

# --- Local preflight ---------------------------------------------------------

info "Preflight (local)"
missing=0

require_file() {
  local path="$1"
  if [[ -f "${path}" ]]; then
    echo "  ok  ${path#"${ROOT}/"}"
  else
    echo "  MISSING  ${path#"${ROOT}/"}"
    missing=1
  fi
}

optional_file() {
  local path="$1"
  if [[ -f "${path}" ]]; then
    echo "  ok  ${path#"${ROOT}/"}"
  else
    echo "  skip ${path#"${ROOT}/"} (not present)"
  fi
}

require_file "${ROOT}/config/creds.json"
require_file "${ROOT}/config/trained_db.json"
optional_file "${ROOT}/config/gmail_client_secrets.json"
optional_file "${ROOT}/config/ignore_words.json"

token_count="$(find "${ROOT}/tokens" -type f ! -name '.gitkeep' ! -name '.DS_Store' 2>/dev/null | wc -l | tr -d ' ')"
data_count="$(find "${ROOT}/data" -type f ! -name '.gitkeep' ! -name '.gitignore' ! -name '.DS_Store' 2>/dev/null | wc -l | tr -d ' ')"

echo "  tokens/: ${token_count} file(s)"
echo "  data/:   ${data_count} file(s)"

if [[ "${token_count}" -eq 0 ]]; then
  warn "no OAuth tokens under tokens/ — you will need to re-auth on the server"
fi
if [[ "${data_count}" -eq 0 ]]; then
  warn "data/ is empty — remote will cold-start / retrain from mail"
fi
if [[ "${missing}" -ne 0 ]]; then
  die "fix missing required files above before migrating"
fi

info "SSH check → ${REMOTE_HOST}"
if [[ "${DRY_RUN}" -eq 1 ]]; then
  echo "  (dry-run) would: ssh ${REMOTE_HOST} 'echo ok'"
else
  ssh -o BatchMode=yes -o ConnectTimeout=10 "${REMOTE_HOST}" "echo ok >/dev/null" \
    || die "cannot SSH to ${REMOTE_HOST} (try: ssh ${REMOTE_HOST})"
fi

# Expand ~ on remote for rsync paths (rsync does not expand remote ~ reliably with all clients).
remote_abs_dir() {
  if [[ "${DRY_RUN}" -eq 1 ]]; then
    # Best-effort display path for dry-run.
    echo "${REMOTE_DIR/#\~/\$HOME}"
    return
  fi
  ssh "${REMOTE_HOST}" "python3 -c 'import os,sys; print(os.path.expanduser(sys.argv[1]))' '${REMOTE_DIR}'" \
    || ssh "${REMOTE_HOST}" "bash -lc 'echo ${REMOTE_DIR}'"
}

REMOTE_ABS="$(remote_abs_dir)"
info "Remote dir: ${REMOTE_HOST}:${REMOTE_ABS}"

# --- Clone / update code on remote -------------------------------------------

ensure_remote_repo() {
  if [[ "${SKIP_CLONE}" -eq 1 ]]; then
    info "Skipping clone (--skip-clone)"
    if [[ "${DRY_RUN}" -eq 1 ]]; then
      echo "  (dry-run) would verify ${REMOTE_ABS} exists"
      return
    fi
    ssh "${REMOTE_HOST}" "test -d '${REMOTE_ABS}/.git'" \
      || die "remote path missing or not a git repo: ${REMOTE_ABS}"
    return
  fi

  info "Ensure git checkout on remote (${GIT_REF})"
  if [[ "${DRY_RUN}" -eq 1 ]]; then
    echo "  (dry-run) would clone/pull ${ORIGIN_URL} → ${REMOTE_ABS} @ ${GIT_REF}"
    return
  fi

  # shellcheck disable=SC2087
  ssh "${REMOTE_HOST}" bash -s <<EOF
set -euo pipefail
REMOTE_ABS='${REMOTE_ABS}'
ORIGIN_URL='${ORIGIN_URL}'
GIT_REF='${GIT_REF}'

mkdir -p "\$(dirname "\${REMOTE_ABS}")"
if [[ ! -d "\${REMOTE_ABS}/.git" ]]; then
  echo "Cloning \${ORIGIN_URL} → \${REMOTE_ABS}"
  git clone "\${ORIGIN_URL}" "\${REMOTE_ABS}"
fi
cd "\${REMOTE_ABS}"
git fetch --all --prune
# Prefer checkout of requested ref; fall back to creating local branch from origin.
if git show-ref --verify --quiet "refs/heads/\${GIT_REF}"; then
  git checkout "\${GIT_REF}"
  git pull --ff-only || true
elif git show-ref --verify --quiet "refs/remotes/origin/\${GIT_REF}"; then
  git checkout -B "\${GIT_REF}" "origin/\${GIT_REF}"
else
  git checkout "\${GIT_REF}"
fi
mkdir -p config tokens data logs
EOF
}

ensure_remote_repo

# --- Sync runtime state ------------------------------------------------------

RSYNC_FLAGS=(-a --human-readable)
SCP_FLAGS=(-r)

sync_file() {
  local src="$1"
  local dest_rel="$2"
  [[ -f "${src}" ]] || return 0
  info "Sync ${dest_rel}"
  if [[ "${DRY_RUN}" -eq 1 ]]; then
    echo "  (dry-run) ${src#"${ROOT}/"} → ${REMOTE_HOST}:${REMOTE_ABS}/${dest_rel}"
    return
  fi
  if [[ "${HAS_RSYNC}" -eq 1 ]]; then
    rsync "${RSYNC_FLAGS[@]}" "${src}" "${REMOTE_HOST}:${REMOTE_ABS}/${dest_rel}"
  else
    ssh "${REMOTE_HOST}" "mkdir -p '${REMOTE_ABS}/$(dirname "${dest_rel}")'"
    scp "${SCP_FLAGS[@]}" "${src}" "${REMOTE_HOST}:${REMOTE_ABS}/${dest_rel}"
  fi
}

sync_dir() {
  local src_dir="$1"
  local dest_rel="$2"
  info "Sync ${dest_rel}/"
  if [[ "${DRY_RUN}" -eq 1 ]]; then
    local n
    n="$(find "${src_dir}" -type f ! -name '.gitkeep' ! -name '.gitignore' ! -name '.DS_Store' 2>/dev/null | wc -l | tr -d ' ')"
    echo "  (dry-run) ${src_dir#"${ROOT}/"}/ (${n} files) → ${REMOTE_HOST}:${REMOTE_ABS}/${dest_rel}/"
    return
  fi
  if [[ "${HAS_RSYNC}" -eq 1 ]]; then
    # Trailing slash: copy contents into dest dir.
    rsync "${RSYNC_FLAGS[@]}" \
      --exclude '.DS_Store' \
      --exclude '.gitkeep' \
      --exclude '.gitignore' \
      "${src_dir}/" "${REMOTE_HOST}:${REMOTE_ABS}/${dest_rel}/"
  else
    ssh "${REMOTE_HOST}" "mkdir -p '${REMOTE_ABS}/${dest_rel}'"
    find "${src_dir}" -type f ! -name '.gitkeep' ! -name '.gitignore' ! -name '.DS_Store' -print0 \
      | while IFS= read -r -d '' f; do
          rel="${f#"${src_dir}/"}"
          ssh "${REMOTE_HOST}" "mkdir -p '${REMOTE_ABS}/${dest_rel}/$(dirname "${rel}")'"
          scp "${f}" "${REMOTE_HOST}:${REMOTE_ABS}/${dest_rel}/${rel}"
        done
  fi
}

sync_file "${ROOT}/config/creds.json" "config/creds.json"
sync_file "${ROOT}/config/trained_db.json" "config/trained_db.json"
sync_file "${ROOT}/config/ignore_words.json" "config/ignore_words.json"
sync_file "${ROOT}/config/gmail_client_secrets.json" "config/gmail_client_secrets.json"
sync_dir "${ROOT}/tokens" "tokens"
sync_dir "${ROOT}/data" "data"
if [[ "${INCLUDE_LOGS}" -eq 1 ]]; then
  sync_dir "${ROOT}/logs" "logs"
fi

# --- Remote verify -----------------------------------------------------------

info "Verify remote layout"
if [[ "${DRY_RUN}" -eq 1 ]]; then
  echo "  (dry-run) would verify creds/tokens/data on remote"
else
  # shellcheck disable=SC2087
  ssh "${REMOTE_HOST}" bash -s <<EOF
set -euo pipefail
cd '${REMOTE_ABS}'
fail=0
check() {
  if [[ -e "\$1" ]]; then
    echo "  ok  \$1"
  else
    echo "  MISSING  \$1"
    fail=1
  fi
}
check config/creds.json
check config/trained_db.json
check docker-compose.yml
check Dockerfile
tok=\$(find tokens -type f ! -name '.gitkeep' 2>/dev/null | wc -l | tr -d ' ')
dat=\$(find data -type f ! -name '.gitkeep' ! -name '.gitignore' 2>/dev/null | wc -l | tr -d ' ')
echo "  tokens files: \${tok}"
echo "  data files:   \${dat}"
# Restrict token perms if present
chmod 700 tokens 2>/dev/null || true
chmod 600 tokens/*.json 2>/dev/null || true
chmod 600 config/creds.json 2>/dev/null || true
[[ -f config/gmail_client_secrets.json ]] && chmod 600 config/gmail_client_secrets.json || true
exit "\${fail}"
EOF
fi

# --- Start on remote ---------------------------------------------------------

if [[ "${NO_START}" -eq 1 ]]; then
  info "Skipping docker start (--no-start)"
else
  info "Build and start on remote"
  if [[ "${DRY_RUN}" -eq 1 ]]; then
    echo "  (dry-run) would: docker compose build && docker compose up -d"
  else
    ssh "${REMOTE_HOST}" bash -s <<EOF
set -euo pipefail
cd '${REMOTE_ABS}'
if ! command -v docker >/dev/null 2>&1; then
  echo "error: docker not found on remote" >&2
  exit 1
fi
docker compose build
docker compose up -d
docker compose ps
EOF
  fi
fi

if [[ "${STOP_LOCAL}" -eq 1 ]]; then
  info "Stop local compose (--stop-local)"
  if [[ "${DRY_RUN}" -eq 1 ]]; then
    echo "  (dry-run) would: docker compose down"
  else
    (cd "${ROOT}" && docker compose down) || warn "local docker compose down failed"
  fi
fi

cat <<EOF

Migration complete.

Next on the server:
  ssh ${REMOTE_HOST}
  cd ${REMOTE_ABS}
  docker compose logs -f

If tokens were missing or OAuth fails:
  docker compose run --rm musubi auth outlook you@outlook.com
  docker compose run --rm -p 8085:8085 musubi auth gmail you@gmail.com --no-browser

Tip: stop the Mac container so two hosts are not scoring the same inbox:
  docker compose down
  # or re-run migrate with --stop-local
EOF
