"""Run the action's own "Verify" script against the installed `falsify` package.

The script is read out of action.yml, so the test covers what users run. It needs
`falsify` and `falsify-engine` on PATH (pip install falsify==<pinned version>).
No network, no pytest:  python tests/test_verify_step.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
ACTION = yaml.safe_load((ROOT / "action.yml").read_text(encoding="utf-8"))
STEP = next(s for s in ACTION["runs"]["steps"] if s.get("id") == "run")

MANIFEST = """version: prml/0.1
claim_id: "01900000-0000-7000-8000-000000000000"
created_at: "2026-05-01T12:00:00Z"
metric: accuracy
comparator: ">="
threshold: 0.90
dataset:
  id: imagenet-val-2012
  hash: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
seed: 42
producer:
  id: acme.example
"""
SPEC = """claim: smoke test
falsification:
  failure_criteria:
    - metric: accuracy
      direction: above
      threshold: 0.5
  minimum_sample_size: 1
  stopping_rule: after one run
experiment:
  command: echo OK
  dataset: mock
  metric_fn: measure:f
"""


def run(cwd: Path, **inputs: str) -> dict:
    """Run the step with the given inputs; the rest keep their defaults."""
    values = {k: str(v.get("default", "")) for k, v in ACTION["inputs"].items()}
    for key, value in inputs.items():
        name = key.replace("_", "-")
        assert name in values, f"unknown input {name}"
        values[name] = value
    env = dict(os.environ, ACTION_PATH=str(ROOT))
    for key, expr in STEP["env"].items():
        if "inputs." in expr:
            env[key] = values[expr.split("inputs.")[1].split("}")[0].strip()]
        elif key == "GH_REPO_OWNER":
            env[key] = "example"
    out, summary = cwd / "out.txt", cwd / "summary.txt"
    out.write_text("")
    summary.write_text("")
    env.update(GITHUB_OUTPUT=str(out), GITHUB_STEP_SUMMARY=str(summary))
    p = subprocess.run(["bash", "-e", "-c", STEP["run"]], cwd=cwd, env=env,
                       capture_output=True, text=True, timeout=60)
    outputs = {}
    for line in out.read_text().splitlines():
        key, _, value = line.partition("=")
        outputs[key] = value
    return {"exit": p.returncode, "log": p.stdout + p.stderr, "raw": out.read_text(),
            "summary": summary.read_text(), **{"out_" + k.replace("-", "_"): v for k, v in outputs.items()}}


def manifest_repo(d: Path) -> str:
    (d / "claim.prml.yaml").write_text(MANIFEST)
    h = subprocess.run(["falsify", "hash", "claim.prml.yaml"], cwd=d, capture_output=True, text=True, check=True)
    return h.stdout.split()[0]


def engine_repo(d: Path, observed: float = 0.9, lock: bool = True) -> str:
    c = d / ".falsify" / "acc"
    (c / "runs" / "r1").mkdir(parents=True)
    (c / "spec.yaml").write_text(SPEC)
    (c / "latest_run").write_text("r1\n")
    (d / "measure.py").write_text(f"def f(run_dir):\n    return {observed}, 10\n")
    subprocess.run(["falsify-engine", "lock", "acc"], cwd=d, capture_output=True, check=True)
    pin = json.loads((c / "spec.lock.json").read_text())["spec_hash"]
    if not lock:
        (c / "spec.lock.json").unlink()
    return pin


CASES = []


def case(fn):
    CASES.append(fn)
    return fn


def expect(r: dict, code: int, status: str) -> None:
    assert r["exit"] == code, f"exit {r['exit']}, expected {code}\n{r['log'][-600:]}"
    assert r["out_status"] == status, f"status {r['out_status']!r}, expected {status!r}"


# --- mode: manifest -----------------------------------------------------------
@case
def manifest_pass(d):
    h = manifest_repo(d)
    r = run(d, mode="manifest", manifest_path="claim.prml.yaml", expected_hash=h, observed="0.95")
    expect(r, 0, "pass")
    assert r["out_hash"] == h and r["out_predicate_evaluated"] == "true"


@case
def manifest_below_threshold(d):
    h = manifest_repo(d)
    expect(run(d, mode="manifest", manifest_path="claim.prml.yaml", expected_hash=h, observed="0.10"), 10, "fail")


@case
def manifest_wrong_pin(d):
    manifest_repo(d)
    expect(run(d, mode="manifest", manifest_path="claim.prml.yaml", expected_hash="0" * 64, observed="0.95"), 3, "tamper")


@case
def manifest_empty_observed_is_reported(d):
    h = manifest_repo(d)
    r = run(d, mode="manifest", manifest_path="claim.prml.yaml", expected_hash=h, observed="")
    expect(r, 0, "pass")
    assert r["out_predicate_evaluated"] == "false"
    assert "::notice::" in r["log"] and "not evaluated" in r["summary"]


@case
def manifest_empty_observed_fails_when_required(d):
    h = manifest_repo(d)
    r = run(d, mode="manifest", manifest_path="claim.prml.yaml", expected_hash=h, observed="", require_observed="true")
    expect(r, 2, "inconclusive")
    assert "::error::" in r["log"]


@case
def manifest_required_observed_given(d):
    h = manifest_repo(d)
    expect(run(d, mode="manifest", manifest_path="claim.prml.yaml", expected_hash=h, observed="0.95", require_observed="true"), 0, "pass")


# --- inputs a mode cannot honour are refused, not ignored ----------------------
@case
def pin_in_other_modes_is_refused(d):
    manifest_repo(d)
    engine_repo(d)
    for kw in ({}, {"mode": "guard"}, {"mode": "lock", "claim": "acc"},
               {"mode": "schema-only", "manifest_path": "claim.prml.yaml"}):
        r = run(d, expected_hash="0" * 64, **kw)
        expect(r, 2, "inconclusive")
        assert "expected-hash" in r["log"], kw


@case
def required_observed_in_other_modes_is_refused(d):
    engine_repo(d)
    expect(run(d, mode="guard", require_observed="true"), 2, "inconclusive")


@case
def guard_without_pin_still_passes(d):
    engine_repo(d)
    run(d, mode="verdict", claim="acc")
    expect(run(d), 0, "pass")


# --- mode: verdict ------------------------------------------------------------
@case
def verdict_correct_pin(d):
    pin = engine_repo(d)
    r = run(d, mode="verdict", claim="acc", expected_hash=pin)
    expect(r, 0, "pass")
    assert r["out_hash"] == pin


@case
def verdict_correct_pin_without_lock_file(d):
    pin = engine_repo(d, lock=False)
    r = run(d, mode="verdict", claim="acc", expected_hash=pin)
    expect(r, 0, "pass")
    assert "not locked" in r["log"]


@case
def verdict_wrong_pin(d):
    engine_repo(d)
    expect(run(d, mode="verdict", claim="acc", expected_hash="0" * 64), 3, "tamper")


@case
def verdict_wrong_pin_without_lock_file(d):
    engine_repo(d, lock=False)
    expect(run(d, mode="verdict", claim="acc", expected_hash="0" * 64), 3, "tamper")


@case
def verdict_spec_changed_after_lock(d):
    pin = engine_repo(d, observed=0.4)
    spec = d / ".falsify" / "acc" / "spec.yaml"
    spec.write_text(SPEC.replace("threshold: 0.5", "threshold: 0.3"))
    expect(run(d, mode="verdict", claim="acc"), 3, "tamper")
    expect(run(d, mode="verdict", claim="acc", expected_hash=pin), 3, "tamper")


@case
def verdict_spec_changed_and_relocked(d):
    pin = engine_repo(d, observed=0.4)
    (d / ".falsify" / "acc" / "spec.yaml").write_text(SPEC.replace("threshold: 0.5", "threshold: 0.3"))
    subprocess.run(["falsify-engine", "lock", "acc", "--force"], cwd=d, capture_output=True, check=True)
    expect(run(d, mode="verdict", claim="acc", expected_hash=pin), 3, "tamper")


@case
def verdict_below_threshold(d):
    pin = engine_repo(d, observed=0.1)
    expect(run(d, mode="verdict", claim="acc", expected_hash=pin), 10, "fail")


@case
def verdict_no_run_is_not_a_pass(d):
    pin = engine_repo(d)
    (d / ".falsify" / "acc" / "latest_run").unlink()
    # A verdict file left in the repository must not stand in for this run.
    (d / ".falsify" / "acc" / "verdict.json").write_text(json.dumps({"verdict": "PASS", "spec_hash": pin, "bar_integrity": "LOCKED"}))
    r = run(d, mode="verdict", claim="acc", expected_hash=pin)
    assert r["exit"] not in (0, 10) and r["out_status"] == "inconclusive", r["log"]


@case
def verdict_lock_file_cannot_add_output_lines(d):
    engine_repo(d)
    lock = d / ".falsify" / "acc" / "spec.lock.json"
    text = "a" * 64 + "\nstatus=pass\npermalink=https://other.example/x"
    lock.write_text(json.dumps({"hash": text, "spec_hash": text}))
    r = run(d, mode="verdict", claim="acc")
    assert "other.example" not in r["raw"] and "other.example" not in r["summary"], r["raw"]
    expect(r, 3, "tamper")


def main() -> int:
    for tool in ("falsify", "falsify-engine", "python"):
        if not shutil.which(tool):
            print(f"{tool} is not on PATH")
            return 2

    def one(fn):
        with tempfile.TemporaryDirectory() as t:
            try:
                fn(Path(t))
                return fn.__name__, None
            except Exception as e:  # noqa: BLE001 - report every case
                return fn.__name__, f"{type(e).__name__}: {e}"

    failed = 0
    with ThreadPoolExecutor(4) as ex:
        for name, err in ex.map(one, CASES):
            print(("  ok   " if err is None else "  FAIL ") + name + ("" if err is None else f"\n       {err}"))
            failed += err is not None
    print(f"\n{len(CASES) - failed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
