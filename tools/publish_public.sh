#!/usr/bin/env bash
# Prepares an update of the public repository from the committed state of this private one, as ONE new commit on top of the public history,
# ready for you to push. It never pushes.
#   tools/publish_public.sh "commit message"
# 1. Runs the export with its leak scan (tools/export_public.py) into a scratch folder. A hit stops everything.
# 2. Keeps a staging clone of the public repository next to this folder (jd-to-cv-public) and resets it to what is on GitHub.
# 3. Copies the export over it (deleting what no longer exists), shows what changes, commits with the author of the last public commit.
# Then it prints the push command. Read `git diff HEAD~1` in the staging clone first: that is exactly what becomes public.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="$(cd "$HERE/.." && pwd)"
MSG="${1:?usage: tools/publish_public.sh \"commit message\"}"
PUBLIC_URL="${PUBLISH_PUBLIC_URL:-https://github.com/komplettsystem/jd-to-cv.git}"
CLONE="${PUBLISH_CLONE:-$(dirname "$APP")/jd-to-cv-public}"
die() { echo "stopped: $*" >&2; exit 1; }

OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT
if [ -n "${PUBLISH_EXPORT:-}" ]; then   # for the test: a stand-in for the export
  "$PUBLISH_EXPORT" --out "$OUT/export" || die "the export found problems; nothing was published"
else
  python3 -I "$HERE/export_public.py" --out "$OUT/export" || die "the export found problems; nothing was published"
fi

if [ -d "$CLONE/.git" ]; then
  [ "$(git -C "$CLONE" remote get-url origin)" = "$PUBLIC_URL" ] || die "$CLONE is a clone of another repository"
  git -C "$CLONE" fetch -q origin
  [ "$(git -C "$CLONE" rev-list --count origin/main..HEAD)" = 0 ] || die "$CLONE holds a commit that was never pushed: push it, or delete the folder to start over"
  git -C "$CLONE" reset -q --hard origin/main
  git -C "$CLONE" clean -fdq
else
  [ ! -e "$CLONE" ] || die "$CLONE exists and is not a clone"
  git clone -q "$PUBLIC_URL" "$CLONE"
fi

rsync -a --delete --exclude .git "$OUT/export/" "$CLONE/"
git -C "$CLONE" add -A
if git -C "$CLONE" diff --cached --quiet; then
  echo "Nothing to publish: the public repository already has this state."
  exit 0
fi
git -C "$CLONE" diff --cached --stat
NAME="$(git -C "$CLONE" log -1 --format=%an origin/main)"
EMAIL="$(git -C "$CLONE" log -1 --format=%ae origin/main)"
git -C "$CLONE" -c user.name="$NAME" -c user.email="$EMAIL" commit -q -m "$MSG"
echo
echo "Committed in $CLONE (not pushed). Look at it with:  git -C \"$CLONE\" show --stat HEAD"
echo "To publish:  git -C \"$CLONE\" push"
