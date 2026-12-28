#!/bin/sh
# Build the controller test and run every ztest in its own process, 8 at a time
# (~90 s instead of ~8 min). In the container:  sh tests/control/run.sh [build dir]
set -e
cd "$(dirname "$0")/../.."
B=${1:-build-test}
west build -b native_sim -d "$B" tests/control >"$B.log" 2>&1 || { tail -40 "$B.log"; exit 1; }
rm -f "$B.log"
EXE="$B/zephyr/zephyr.exe"
OUT=$(mktemp -d)
trap 'rm -rf "$OUT"' EXIT
sed -n 's/^ZTEST(control, test_\([a-z0-9_]*\)).*/\1/p' tests/control/src/test_control.c >"$OUT/names"
xargs -P 8 -I{} sh -c "$EXE -test=control::test_{} >$OUT/{}.out 2>&1 || true" <"$OUT/names"
bad=0
while read -r n; do
	grep -hvE 'SKIP|^=+$|SUITE|^ *$|Booting|Running|PROJECT|^START|^ - |------' "$OUT/$n.out" || true
	grep -q "^ PASS - test_$n " "$OUT/$n.out" || { echo "FAILED: $n"; bad=1; }
done <"$OUT/names"
echo "$(wc -l <"$OUT/names") tests, $([ $bad = 0 ] && echo all passed || echo FAILURES)"
exit $bad
