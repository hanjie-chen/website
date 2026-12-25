#!/bin/sh
set -e

ARTICLES_DIR="${SOURCE_ARTICLES_DIRECTORY:-/articles/src}"
GITHUB_REPO="${GITHUB_REPO:-https://github.com/hanjie-chen/knowledge-base.git}"
REPO_BRANCH="${REPO_BRANCH:-main}"
WEB_APP_REINDEX_URL="${WEB_APP_REINDEX_URL:-}"
REIMPORT_ARTICLES_TOKEN="${REIMPORT_ARTICLES_TOKEN:-}"
# Deploys and Content Sync set this to 1: always reindex, and fail the run if reindexing fails.
# Startup and cron runs keep it unset so a busy web app never stops the container.
REQUIRE_REINDEX="${REQUIRE_REINDEX:-0}"

log_message() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S %z %Z')] [SYNC] $1"
}

reindex_failed() {
    log_message "$1"
    if [ "$REQUIRE_REINDEX" = "1" ]; then
        exit 1
    fi
}

update_mirror() {
    # Track the configured remote explicitly so a recreated repository with the same name
    # can still be mirrored without depending on local branch history.
    /usr/bin/git remote set-url origin "$GITHUB_REPO" || return 1

    # Mirrors cloned before notes were dated are shallow: fetch their history once.
    fetch_args=""
    if [ "$(/usr/bin/git rev-parse --is-shallow-repository 2>/dev/null)" = "true" ]; then
        fetch_args="--unshallow"
    fi

    # shellcheck disable=SC2086 # fetch_args is empty or a single flag.
    /usr/bin/git fetch $fetch_args origin "$REPO_BRANCH" &&
        /usr/bin/git reset --hard FETCH_HEAD &&
        /usr/bin/git clean -fd
}

# The articles directory is a volume mount, so it cannot be removed or replaced.
# Only its .git is, once the new clone is complete; the notes stay in place.
rebuild_repository() {
    rm -rf .reclone
    if ! /usr/bin/git clone --no-checkout -b "$REPO_BRANCH" "$GITHUB_REPO" .reclone; then
        rm -rf .reclone
        log_message "Repository reclone failed, keeping the current files"
        exit 1
    fi
    rm -rf .git
    mv .reclone/.git .git
    rmdir .reclone
}

echo "----------------------------------------"
log_message "Starting articles synchronization"
log_message "Using GITHUB_REPO: $GITHUB_REPO"
log_message "Using REPO_BRANCH: $REPO_BRANCH"

cd "$ARTICLES_DIR" || {
    log_message "Failed to change directory to $ARTICLES_DIR"
    exit 1
}

# Startup, cron, deploys and Content Sync can overlap: run them one at a time.
# The lock is on the shared directory itself and ends with this process.
exec 9<.
if ! flock -n 9; then
    log_message "Another sync is running, waiting for it to finish"
    flock 9
fi

before_head=""
if [ -d .git ]; then
    before_head="$(/usr/bin/git rev-parse HEAD 2>/dev/null || true)"
fi

# This service mirrors the branch, with full history so the web app can date notes.
if [ -d .git ] && update_mirror; then
    log_message "Local mirror updated"
else
    log_message "Local mirror missing or unusable, recloning"
    rebuild_repository
    if ! update_mirror; then
        log_message "Update failed after recloning"
        exit 1
    fi
    log_message "Local mirror rebuilt"
fi

# check if repo changed
after_head="$(/usr/bin/git rev-parse HEAD 2>/dev/null || true)"
if [ -n "$before_head" ] && [ -n "$after_head" ] && [ "$before_head" = "$after_head" ]; then
    if [ "$REQUIRE_REINDEX" != "1" ]; then
        log_message "No changes detected, skip reindex"
        log_message "Articles synchronization completed"
        echo "----------------------------------------"
        exit 0
    fi
    # A rerun after a failed reindex sees the same HEAD, so it must still reindex.
    log_message "No changes detected, reindexing because REQUIRE_REINDEX=1"
fi

if [ -n "$WEB_APP_REINDEX_URL" ]; then
    log_message "Triggering reindex: $WEB_APP_REINDEX_URL"
    if [ -n "$REIMPORT_ARTICLES_TOKEN" ]; then
        if curl -fsS -X POST -H "X-REIMPORT-ARTICLES-TOKEN: $REIMPORT_ARTICLES_TOKEN" "$WEB_APP_REINDEX_URL" >/dev/null; then
            log_message "Reindex triggered successfully"
        else
            reindex_failed "Reindex trigger failed"
        fi
    else
        if curl -fsS -X POST "$WEB_APP_REINDEX_URL" >/dev/null; then
            log_message "Reindex triggered successfully"
        else
            reindex_failed "Reindex trigger failed"
        fi
    fi
else
    reindex_failed "WEB_APP_REINDEX_URL is not set, skip reindex"
fi

log_message "Articles synchronization completed"
echo "----------------------------------------"
