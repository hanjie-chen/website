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

reclone_repository() {
    parent_dir="$(dirname "$ARTICLES_DIR")"
    repo_name="$(basename "$ARTICLES_DIR")"
    tmp_dir="${parent_dir}/.${repo_name}.reclone.$$"

    log_message "Recloning article repository from scratch"

    rm -rf "$tmp_dir"
    mkdir -p "$parent_dir"

    if /usr/bin/git clone -b "$REPO_BRANCH" "$GITHUB_REPO" "$tmp_dir"; then
        rm -rf "$ARTICLES_DIR"
        mv "$tmp_dir" "$ARTICLES_DIR"
    else
        rm -rf "$tmp_dir"
        log_message "Repository reclone failed"
        exit 1
    fi
}

echo "----------------------------------------"
log_message "Starting articles synchronization"
log_message "Using GITHUB_REPO: $GITHUB_REPO"
log_message "Using REPO_BRANCH: $REPO_BRANCH"

# This service mirrors the branch, with full history so the web app can date notes.
if [ ! -d "$ARTICLES_DIR/.git" ]; then
    log_message "$ARTICLES_DIR is not a git repository, rebuilding local mirror"
    reclone_repository
fi

# go to articles dir
cd "$ARTICLES_DIR" || {
    log_message "Failed to change directory to $ARTICLES_DIR"
    exit 1
}

# get current HEAD
before_head="$(/usr/bin/git rev-parse HEAD 2>/dev/null || true)"

# Track the configured remote explicitly so a recreated repository with the same name
# can still be mirrored without depending on local branch history.
if ! /usr/bin/git remote set-url origin "$GITHUB_REPO"; then
    log_message "Failed to update origin URL, rebuilding local mirror"
    reclone_repository
    cd "$ARTICLES_DIR" || {
        log_message "Failed to change directory to $ARTICLES_DIR after reclone"
        exit 1
    }
fi

# Mirrors cloned before notes were dated are shallow: fetch their history once.
fetch_args=""
if [ "$(/usr/bin/git rev-parse --is-shallow-repository 2>/dev/null)" = "true" ]; then
    fetch_args="--unshallow"
fi

# shellcheck disable=SC2086 # fetch_args is empty or a single flag.
if /usr/bin/git fetch $fetch_args origin "$REPO_BRANCH"; then
    log_message "Git fetch successful"
else
    log_message "Git fetch failed, rebuilding local mirror"
    reclone_repository
    cd "$ARTICLES_DIR" || {
        log_message "Failed to change directory to $ARTICLES_DIR after reclone"
        exit 1
    }
fi

if /usr/bin/git reset --hard FETCH_HEAD && /usr/bin/git clean -fd; then
    log_message "Local mirror reset to remote branch state"
else
    log_message "Failed to reset working tree to fetched state"
    exit 1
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
