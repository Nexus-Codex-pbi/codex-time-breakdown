# Shared mutation runner (fix round 4, item 2), sourced by abc_mutations.sh, fix1_mutations.sh,
# fix2_mutations.sh, padding_mutations.sh and fix4_mutations.sh. Not executable on its own.
#
# A mutant is CAUGHT only when a named case prints a FAIL line whose detail is an assertion ("FAIL: ...").
# Each of these is a HARNESS ERROR (counted apart, never a kill; the suite exits 2):
#   a dead anchor (the anchor, or the ALSO anchor, does not match exactly once)
#   `tsc --noEmit` fails on the mutated source (tests/build.cjs emits through type errors)
#   a non-zero build exit
#   a named case that printed no PASS/FAIL line (unknown case name, or the runner died)
#   a named case whose FAIL detail is a checker exception ("ERROR: ...")
#   fix round 5 (item 3; Codex: a FAIL line followed by a failing sub-tool was counted as a kill) - a harness failure
#   takes precedence over every assertion failure in the same run:
#     a Python traceback or an exception line ("RuntimeError: ...", "subprocess.CalledProcessError: ...") anywhere in
#       the runner's output, outside the PASS/FAIL lines (a sub-tool or the runner died after the case printed)
#     a named case with more than one PASS/FAIL line (duplicate or conflicting results)
#     no completion record: the runner's last line must be "<LABEL> CASES: p/n passed", once, with n and p equal to
#       the PASS/FAIL lines it printed, and its exit status must agree (0 when p == n > 0, else 1)
# Otherwise the mutant SURVIVED (with MUT_STRICT=1, also when any named case passed).
# tests/mutation_selftest.sh proves each harness-error path with an injected example.
#
# The caller sets, before sourcing:
#   MUT_LABEL    suite name for the summary line ("ABC", "FIX1", ...)
#   MUT_RUNNER   the case runner (python3 <runner> --only <cases>)
#   MUT_CLEAN    space-separated paths that must be clean before and after every mutant
#   MUT_STRICT   1: every named case must fail
# and may set ONLY (" name name ") to run a subset. Optional per-mutant second patch:
#   ALSO_FILE=... ALSO_ANCHOR=... ALSO_REPL=... mutate ...

HERE="${HERE:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}"
REPO="${REPO:-$(cd "$HERE/.." && pwd)}"
cd "$REPO" || exit 2
export TB_OUT="${TB_OUT:-/tmp/tb-abc-harness}"
mkdir -p "$TB_OUT"
MUT_STRICT="${MUT_STRICT:-0}"
ONLY="${ONLY:-  }"
MUT_TSC="${MUT_TSC:-$REPO/node_modules/.bin/tsc}"
MUT_BUILD="${MUT_BUILD:-node $HERE/build.cjs}"
caught=0; survived=0; harness=0; total=0
mut_log="$TB_OUT/mutation-$(echo "$MUT_LABEL" | tr 'A-Z' 'a-z')"

# shellcheck disable=SC2086
[ "${MUT_DRY:-0}" = "1" ] || [ -z "$(git status --porcelain --untracked-files=no -- $MUT_CLEAN)" ] || { echo "REFUSE: $MUT_CLEAN not clean"; exit 2; }

mut_count() { python3 -c 'import sys; print(open(sys.argv[1]).read().count(sys.argv[2]))' "$1" "$2"; }
mut_patch() {
  python3 -c 'import sys
p, a, r = sys.argv[1:4]
s = open(p).read()
assert s.count(a) == 1
open(p, "w").write(s.replace(a, r))' "$1" "$2" "$3"
}

mutate() {  # name file anchor replacement cases-that-must-fail
  local name="$1" file="$2" anchor="$3" replacement="$4" cases="$5"
  [ "$ONLY" = "  " ] || [[ "$ONLY" == *" $name "* ]] || return 0
  total=$((total + 1))
  local n; n=$(mut_count "$file" "$anchor")
  if [ "$n" != "1" ]; then echo "MUTATION $name: HARNESS ERROR: dead anchor in $file (matched $n times, need exactly 1)"; harness=$((harness + 1)); return; fi
  if [ -n "${ALSO_FILE:-}" ]; then
    n=$(mut_count "$ALSO_FILE" "$ALSO_ANCHOR")
    if [ "$n" != "1" ]; then echo "MUTATION $name: HARNESS ERROR: dead ALSO anchor in $ALSO_FILE (matched $n times)"; harness=$((harness + 1)); return; fi
  fi
  # MUT_DRY=1: anchors only (no patch, build or run)
  if [ "${MUT_DRY:-0}" = "1" ]; then echo "MUTATION $name: anchor ok"; return; fi
  mut_patch "$file" "$anchor" "$replacement"
  [ -n "${ALSO_FILE:-}" ] && mut_patch "$ALSO_FILE" "$ALSO_ANCHOR" "$ALSO_REPL"
  local herr="" out="" rc=0
  if ! "$MUT_TSC" --noEmit -p tsconfig.json > "$mut_log-tsc.log" 2>&1; then
    herr="tsc --noEmit failed: $(grep -m1 'error TS' "$mut_log-tsc.log")"
  elif ! $MUT_BUILD > "$mut_log-build.log" 2>&1; then
    herr="build exit non-zero: $(tail -1 "$mut_log-build.log" | cut -c1-160)"
  else
    out=$(python3 "$MUT_RUNNER" --only "$cases" 2>&1); rc=$?
  fi
  git checkout -- "$file"
  [ -n "${ALSO_FILE:-}" ] && git checkout -- "$ALSO_FILE"
  # shellcheck disable=SC2086
  if [ -n "$(git status --porcelain --untracked-files=no -- $MUT_CLEAN)" ]; then echo "MUTATION $name: HARNESS ERROR: tree not clean after revert"; exit 2; fi
  if [ -n "$herr" ]; then echo "MUTATION $name: HARNESS ERROR: $herr"; harness=$((harness + 1)); return; fi
  local verdict
  verdict=$(printf '%s\n' "$out" | python3 -c '
import sys
cases = [c for c in sys.argv[1].split(",") if c]
strict = sys.argv[2] == "1"
rc = int(sys.argv[3])
import re
lines = sys.stdin.read().splitlines()
failed, passed, errors = [], [], []
results = [l for l in lines if re.match(r"(PASS|FAIL) \S+ ", l)]
other = [l for l in lines if l not in results]
for c in cases:
    hit = [l for l in results if l.startswith(f"PASS {c} ") or l.startswith(f"FAIL {c} ")]
    if not hit:
        errors.append(f"{c}: no PASS/FAIL line (unknown case or runner died)")
        continue
    if len(hit) > 1:
        errors.append(f"{c}: {len(hit)} PASS/FAIL lines (duplicate or conflicting results)")
        continue
    l = hit[0]
    if l.startswith("PASS "):
        passed.append(c)
        continue
    f, e = l.find(" :: FAIL: "), l.find(" :: ERROR: ")
    if e >= 0 and (f < 0 or e < f):
        errors.append(f"{c}: checker exception: {l[e + 11:e + 131]}")
    elif f >= 0:
        failed.append(c)
    else:
        errors.append(f"{c}: FAIL line without a FAIL/ERROR detail")
# run-level harness failures follow the per-case reasons (both are HARNESS ERRORs)
run_errors = []
crash = [l for l in other if l.startswith("Traceback (most recent call last)")
         or re.match(r"^\s*([A-Za-z_][\w.]*)?(Error|Exception|Interrupt|Exit)(\b|:)", l)
         or re.match(r"^[A-Za-z_][\w.]*(Error|Exception): ", l.strip())]
if crash:
    run_errors.append("harness failure in the run: " + crash[-1].strip()[:160])
done = [l for l in lines if re.fullmatch(r"[A-Z0-9_]+ CASES: \d+/\d+ passed( .*)?", l)]
if len(done) != 1:
    run_errors.append(f"no single completion record ({len(done)} CASES lines)")
else:
    p, n = map(int, re.search(r"(\d+)/(\d+)", done[0]).groups())
    tail = [l for l in lines if l.strip()]
    if tail[-1] != done[0]:
        run_errors.append("output continues after the completion record: " + tail[-1][:120])
    np_ = sum(l.startswith("PASS ") for l in results)
    if n != len(results) or p != np_:
        run_errors.append(f"completion record {p}/{n} disagrees with {np_}/{len(results)} PASS/FAIL lines")
    if rc != (0 if p == n and n > 0 else 1):
        run_errors.append(f"exit status {rc} disagrees with the completion record {p}/{n}")
errors += run_errors
fl, pl = ",".join(failed), ",".join(passed)
if errors:
    print("HARNESS|" + "; ".join(errors))
elif failed and not (strict and passed):
    print("CAUGHT|failed [" + fl + "]" + (", passed [" + pl + "]" if passed else ""))
else:
    print("SURVIVED|failed [" + fl + "], passed [" + pl + "]")
' "$cases" "$MUT_STRICT" "$rc")
  local kind="${verdict%%|*}" text="${verdict#*|}"
  local head; head=$(printf '%s\n' "$out" | tail -1 | cut -c1-120)
  case "$kind" in
    CAUGHT) caught=$((caught + 1)); echo "MUTATION $name: CAUGHT $text ($head, exit $rc)";;
    SURVIVED) survived=$((survived + 1)); echo "MUTATION $name: SURVIVED $text ($head, exit $rc)";;
    *) harness=$((harness + 1)); echo "MUTATION $name: HARNESS ERROR: $text (exit $rc)";;
  esac
}

mutate_finish() {
  if [ "${MUT_DRY:-0}" = "1" ]; then echo "$MUT_LABEL MUTATIONS (dry): $total mutants, dead anchors $harness"; [ "$harness" -eq 0 ] && exit 0 || exit 2; fi
  # leave the bundle matching the (restored) source
  $MUT_BUILD > /dev/null 2>&1
  # shellcheck disable=SC2086
  if [ -z "$(git status --porcelain --untracked-files=no -- $MUT_CLEAN)" ]; then echo "tree clean after mutations"; else echo "TREE DIRTY"; harness=$((harness + 1)); fi
  echo "$MUT_LABEL MUTATIONS: caught $caught, survived $survived, harness errors $harness (of $total)"
  [ "$harness" -gt 0 ] && exit 2
  [ "$survived" -gt 0 ] && exit 1
  [ "$total" -gt 0 ] || exit 2
  exit 0
}
