#!/usr/bin/env bash
# Makes a fake "next version" of a built bundle (for the upgrade/rollback test): new VERSION, one more database
# migration, new MANIFEST for linux/. Usage: make_next_release.sh <bundle-folder> <new-folder> <new-version>
set -euo pipefail
src="$1"; dst="$2"; ver="$3"
rm -rf "$dst"; mkdir -p "$dst"
cp -al "$src/linux" "$dst/linux"      # hard links: no extra disk; we replace (not edit) the files we change
cp "$src/START-HERE.txt" "$dst/" 2>/dev/null || true
r="$dst/linux/release"
rm -f "$r/VERSION"; sed "s/^VERSION=.*/VERSION=$ver/" "$src/linux/release/VERSION" > "$r/VERSION"
sed "s/^VERSION = .*/VERSION = \"$ver\"/" "$src/linux/release/app/hub/__init__.py" > "$r/app/hub/__init__.py.new"
rm -f "$r/app/hub/__init__.py"; mv "$r/app/hub/__init__.py.new" "$r/app/hub/__init__.py"
n=$(ls "$src/linux/release/app/hub/migrations" | sed -n 's/^\([0-9]*\)_.*/\1/p' | sort -n | tail -1)
next=$(printf '%03d' $((10#$n + 1)))
cat > "$r/app/hub/migrations/${next}_airgap_test.sql" <<SQL
-- test migration made by tests/bundle/make_next_release.sh
CREATE TABLE airgap_test_note (id INTEGER PRIMARY KEY, note TEXT NOT NULL);
SQL
( cd "$dst" && find linux -type f -printf '%p\0' | LC_ALL=C sort -z | xargs -0 sha256sum > MANIFEST.sha256 )
echo "next release: $dst (version $ver, migration $next)"
