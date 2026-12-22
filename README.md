# PRML Verify — GitHub Action

[![DOI](https://img.shields.io/badge/DOI-10.5281%2Fzenodo.20177839-blue.svg)](https://doi.org/10.5281/zenodo.20177839)

[![PRML locked · af0bfb6d39b1](https://registry.falsify.dev/badge/af0bfb6d39b17e3ba8520b743043ff3d7cd303a14b02d526d9a5de9ed04b2375.svg)](https://registry.falsify.dev/af0bfb6d39b17e3ba8520b743043ff3d7cd303a14b02d526d9a5de9ed04b2375)

> Verify [PRML](https://spec.falsify.dev/v0.1) (Pre-Registered ML Manifest) commitments in CI. Block merges when an evaluation claim was tampered, regressed below threshold, or never locked. Optionally anchor the hash to the public registry.

[![60-second walkthrough: a completed acceptance record, verified offline (illustrative, demo signatures)](https://spec.falsify.dev/demo/demo.gif?v=20260926)](https://spec.falsify.dev/demo/)

**TL;DR — drop this in your workflow:**

```yaml
- uses: falsify-dev/prml-verify-action@v2
```

If `.falsify/` exists in your repo, this will fail the build on any tampered or regressed claim. That's it. The defaults are sane for most CI setups.

---

## What this does

[PRML](https://spec.falsify.dev/v0.1) is a small open spec ([Community Specification License 1.0](https://github.com/falsify-dev/falsify/blob/main/spec/LICENSE.md)) for committing an ML evaluation claim — metric, threshold, dataset split, model version — to a SHA-256 hash **before** the run. The hash is a tamper-evident receipt anyone can re-derive against the canonical bytes.

This Action wraps the [`falsify`](https://github.com/falsify-dev/falsify) reference CLI (and its `falsify-engine` companion) as a composite GitHub Action. Modes:

| Mode | What it does | Exit codes |
|---|---|---|
| `manifest` | **Verify a PRML manifest's SHA-256 (hash/tamper)** and, with `observed`, evaluate the predicate. Pin with `expected-hash` or commit the `.prml.sha256` sidecar. The PRML-manifest verifier. | 0 PASS · 10 FAIL · 3 TAMPER |
| `guard` (default) | Scans every claim under `.falsify/` via the workflow engine (`falsify-engine`). Fails if any is FAIL or STALE. | 0 PASS · 10 FAIL · 3 TAMPER |
| `verdict` | Checks one engine claim by name. Runs the metric function named in its `spec.yaml` (see [SECURITY.md](SECURITY.md)). A `spec.yaml` changed after the lock is TAMPER. | 0 PASS · 10 FAIL · 3 TAMPER |
| `lock` | Hashes and freezes an engine claim. Rare in CI. | 0 |
| `schema-only` | Validates a PRML YAML against the v0.1 / v0.2-RFC JSON Schema (shape only, no hash). For repos that ship a single canonical manifest at a known path. | 0 PASS · 10 FAIL · 2 IO |

It can also optionally **POST your manifest to [registry.falsify.dev](https://registry.falsify.dev)** so the receipt is publicly re-derivable from a permalink (with a README badge).

---

## Why use this

- **Block post-hoc threshold tuning at merge time.** If someone edits the locked manifest after the experiment ran, the hash changes and CI fails with exit code 3.
- **Make eval claims falsifiable.** A reviewer or regulator who reads your paper or model card can re-derive the SHA-256 from the canonical bytes and confirm the threshold was fixed before the data.
- **Five-line integration.** No service to deploy, no account to register. The Action runs `falsify` from PyPI; the optional registry stores the submitted manifest publicly under its hash and adds an RFC 3161 timestamp and a Rekor transparency-log entry.

What this does **not** solve, named explicitly in §8.1 of the spec: selective non-publication. You can pre-register ten claims and report two. PRML is a commitment primitive, not a complete publication-integrity system.

---

## Quickstart

### 1. Lock a PRML manifest locally (one-time, before CI)

```bash
pip install falsify                # needs Python 3.11 or later; or: pipx install falsify / uvx falsify
falsify init accuracy.prml.yaml    # skeleton manifest
# edit accuracy.prml.yaml: metric, comparator, threshold, dataset.hash, seed, producer
falsify lock accuracy.prml.yaml    # canonicalize + SHA-256 + write accuracy.prml.prml.sha256
```

Commit `accuracy.prml.yaml` (and its `.prml.sha256` sidecar) to your repo, then gate CI with `mode: manifest`.

> The `.falsify/<name>/` workflow-engine flow (`init` → `lock` → `run` → `verdict` → `guard`) uses the `falsify-engine` command from the same install; drive it with `mode: guard` / `verdict`.

### 2. Add the Action to your workflow

```yaml
# .github/workflows/prml.yml
name: PRML
on: [push, pull_request]
jobs:
  verify:
    runs-on: ubuntu-22.04
    steps:
      - uses: actions/checkout@v4
      - uses: falsify-dev/prml-verify-action@v2
```

That's it. Now any commit that tampers with a locked claim, or any model-version drift that pushes the metric below the threshold, fails the build.

---

## Inputs

| Input | Required | Default | Description |
|---|---|---|---|
| `mode` | no | `guard` | `manifest` / `guard` / `verdict` / `lock` / `schema-only` |
| `claim` | when `mode=verdict` or `mode=lock` | `` | Claim name |
| `manifest-path` | when `mode=manifest` or `mode=schema-only` | `` | Path to the PRML manifest YAML |
| `observed` | no | `` | Observed metric value (`mode=manifest`); exit 10 if the predicate does not hold. If empty, only the hash is checked |
| `require-observed` | no | `false` | `mode=manifest` only: exit 2 if `observed` is empty. Use it when the value comes from an earlier step |
| `schema-version` | no | `v0.1` | `v0.1` (stable) or `v0.2-rfc` (open through 2026-05-22) |
| `expected-hash` | no | `` | Pin a SHA-256 hash; mismatch → exit 3. `mode=manifest`: the manifest hash. `mode=verdict`: the claim's `spec_hash`. Any other mode exits 2 if it is set |
| `anchor-to-registry` | no | `false` | If `true`, POST the manifest (`manifest-path`, or `.falsify/<claim>/spec.yaml`) to `registry-url` and emit `permalink`; skipped on tamper |
| `registry-url` | no | `https://registry.falsify.dev` | Registry endpoint |
| `registry-handle` | no | repo owner | Submitter handle on the registry commit |
| `attest` | no | `false` | `mode=manifest` only: create a GitHub artifact attestation (Sigstore) over the canonical bytes; needs `id-token: write` and `attestations: write` |
| `python-version` | no | `3.11` | Python version |
| `falsify-version` | no | `0.7.3` | falsify package version (needs Python 3.11 or later) |
| `working-directory` | no | `.` | Path containing `.falsify/` |

## Outputs

| Output | Description |
|---|---|
| `hash` | SHA-256 digest of the canonical manifest bytes |
| `permalink` | Registry permalink (only when `anchor-to-registry=true` succeeded) |
| `status` | Final status: `pass` / `fail` / `tamper` / `inconclusive` |
| `predicate-evaluated` | `true` if a value was compared with the threshold in this run, otherwise `false` |
| `badge-snippet` | Markdown snippet for embedding the registry badge in your README |
| `attestation-url` | URL of the GitHub attestation (only when `attest=true`) |
| `canonical-path` | Path of the canonical-bytes file the attestation is about (only when `attest=true`) |

---

## Examples

### Basic (zero-config CI gate)

```yaml
- uses: actions/checkout@v4
- uses: falsify-dev/prml-verify-action@v2
```

### Verdict for a specific claim with hash pinning

```yaml
- uses: actions/checkout@v4
- uses: falsify-dev/prml-verify-action@v2
  with:
    mode: verdict
    claim: imagenet-resnet50-baseline
    expected-hash: <spec_hash from .falsify/imagenet-resnet50-baseline/spec.lock.json>
```

To pin a hash from a registry permalink, use `mode: manifest` with the manifest file (next example).

### Verify a PRML manifest, then anchor it to the public registry

```yaml
- uses: actions/checkout@v4
- id: prml
  uses: falsify-dev/prml-verify-action@v2
  with:
    mode: manifest
    manifest-path: accuracy.prml.yaml
    expected-hash: <sha256 printed by falsify lock>  # or commit the .prml.sha256 sidecar instead
    observed: '0.93'            # from a step output? add require-observed: 'true'
    anchor-to-registry: 'true'
- run: echo "${{ steps.prml.outputs.permalink }}"
```

`mode: manifest` needs either `expected-hash` or the committed `.prml.sha256` sidecar from `falsify lock`; without either, `falsify verify` exits 11 and the step reports `inconclusive`. The manifest is anchored only when the hash check did not report tamper.

### Attest the manifest with GitHub (Sigstore), no registry needed

```yaml
jobs:
  prml:
    runs-on: ubuntu-22.04
    permissions:
      contents: read
      id-token: write       # Sigstore signing
      attestations: write   # GitHub attestation store
    steps:
      - uses: actions/checkout@v4
      - id: prml
        uses: falsify-dev/prml-verify-action@v2
        with:
          mode: manifest
          manifest-path: accuracy.prml.yaml
          attest: 'true'
      - run: echo "${{ steps.prml.outputs.attestation-url }}"
```

The attestation's subject is the manifest's canonical bytes, so its SHA-256 is the PRML hash, and its predicate (`https://falsify.dev/prml/v0.1`) carries the pre-registered bar. Anyone can check it without trusting registry.falsify.dev:

```bash
python -c "import falsify_prml as p, sys; m = p.load_manifest('accuracy.prml.yaml'); sys.stdout.buffer.write(p.canonicalize(m).encode())" > accuracy.prml.canonical
gh attestation verify accuracy.prml.canonical --repo <owner>/<repo> --predicate-type https://falsify.dev/prml/v0.1
```

Like a registry receipt, it shows the manifest existed by the signing time and lets anyone check that a disclosed copy matches it; it does not show that no other version existed, that the run happened after that time or that a reported result is true.

### Schema-only mode (no `.falsify/` tree, single canonical manifest)

For repos that ship one PRML manifest at a known path and only want a schema-shape check in CI:

```yaml
- uses: actions/checkout@v6
- uses: falsify-dev/prml-verify-action@v2
  with:
    mode: schema-only
    manifest-path: claims/cv-screening.prml.yaml
    schema-version: v0.1
```

Exit codes: `0` PASS, `10` schema validation FAIL, `2` IO / bad inputs. Works against the live JSON Schemas at `https://spec.falsify.dev/schema/` (the same ones merged into the SchemaStore catalog).

### Anchor a verified claim to the public registry, surface a README badge

```yaml
- uses: actions/checkout@v4
- id: prml
  uses: falsify-dev/prml-verify-action@v2
  with:
    mode: verdict
    claim: imagenet-resnet50-baseline
    anchor-to-registry: 'true'
- name: Show badge snippet
  run: echo "${{ steps.prml.outputs.badge-snippet }}"
```

The `badge-snippet` output is a paste-ready Markdown string like:
```markdown
[![PRML locked · fb7403c40afe](https://registry.falsify.dev/badge/<hash>.svg)](https://registry.falsify.dev/<hash>)
```

### Verify and fail-fast on regression in a model release pipeline

```yaml
- uses: actions/checkout@v4
- uses: falsify-dev/prml-verify-action@v2
  with:
    mode: guard
    falsify-version: 0.7.3
- run: ./deploy-to-prod.sh
  if: steps.prml.outputs.status == 'pass'
```

More examples in the [`examples/`](examples/) directory.

---

## How it integrates with `registry.falsify.dev`

When `anchor-to-registry: 'true'`:

1. The Action POSTs the canonical manifest YAML to `${registry-url}/commit`
2. The registry recomputes SHA-256 over the same canonical bytes
3. The registry returns `{hash, permalink, timestamp}` and stores the manifest publicly
4. The Action emits the `permalink` and a paste-ready `badge-snippet` output

The registry has no auth. It stores the submitted manifest publicly under its hash; the permalink page shows the RFC 3161 timestamp token and the Rekor entry when available. It exists for discoverability — your manifest can be anchored anywhere (a public git repo, an arXiv preprint, a Sigstore attestation, your own static host). The registry is one option, not a requirement.

Read more: [What is PRML?](https://falsify.dev/what-is-prml) · [PRML vs in-toto, SLSA, Model Cards, HELM](https://falsify.dev/vs)

---

## Also see

If your workflow already runs through MLflow, `prml-verify-action` pairs well with [`mlflow-falsify`](https://pypi.org/project/mlflow-falsify/) — a tiny MLflow Run Context Provider plugin (`pip install mlflow-falsify`) that auto-tags every `mlflow.start_run()` with the PRML manifest hash plus the metric, comparator, threshold, and dataset id. Zero workflow change required. Source: [`falsify-dev/mlflow-falsify`](https://github.com/falsify-dev/mlflow-falsify).

For the JavaScript / Node.js side of the same canonicalization: [`falsify-js`](https://www.npmjs.com/package/falsify-js) on npm.

For execution-integrity beyond what PRML §8.1 covers, pair this action with [`cosign`](https://docs.sigstore.dev/cosign/) — the cookbook walks through it as [Pattern 11: PRML + Sigstore](https://github.com/falsify-dev/falsify-cookbook/blob/main/patterns/11-sigstore-execution.md).

## Audit & compliance crosswalks

Subcategory-by-subcategory maps from major AI governance frameworks to PRML fields (FULL / PARTIAL / NONE tagged):

- [EU AI Act Article 12](https://spec.falsify.dev/eu-ai-act/article-12/) — code-level pattern for the 2 December 2027 high-risk deadline
- [NIST AI RMF 1.0](https://spec.falsify.dev/nist-ai-rmf/) — GOVERN / MAP / MEASURE / MANAGE subcategory map
- [ISO/IEC 42001:2023](https://spec.falsify.dev/iso-42001/) — AI Management System clause-by-clause evidence map

---

## Spec status

- PRML v0.1 stable; falsify CLI 0.7.3 (PyPI)
- v0.2 RFC frozen: 2026-05-22 (comment window closed)
- Spec license: Community Specification License 1.0
- Reference implementations: Python · JavaScript · Go · Rust (byte-equivalent across 21 conformance vectors: 13 v0.1 + 8 v0.2)

If you find a gap or edge case the spec doesn't handle, [open an issue](https://github.com/falsify-dev/falsify/issues) before the freeze date — that's how v0.2 gets sharper.

---

## Known limitations

- **Spec format dual-track.** The PRML manifest format described at [spec.falsify.dev/v0.1](https://spec.falsify.dev/v0.1) (9 YAML fields, content-addressed) and the `falsify` CLI's internal `hypothesis.schema.yaml` (claim / falsification / experiment) are currently distinct. The reconciliation work is part of the v0.2 RFC freeze (2026-05-22). Until then, use the PRML format for registry commits and the hypothesis schema for `falsify lock` flows.

## License

This Action is MIT-licensed. The PRML specification is under the Community Specification License 1.0. The reference [`falsify`](https://github.com/falsify-dev/falsify) toolkit is MIT.

Maintained by [Cüneyt Öztürk](https://falsify.dev) · PRML / falsify track lead: [Cüneyt Öztürk](https://www.linkedin.com/in/cuneyt-ozturk-39812963/) · `hello@falsify.dev`


---

## Status

- v0.1 stable. v0.2 RFC open through 2026-05-22 — [spec.falsify.dev/v0.2-rfc](https://spec.falsify.dev/v0.2-rfc).
- The PRML JSON Schema is in the [SchemaStore catalog](https://www.schemastore.org/json/) (merged 2026-05-11), so `*.prml.yaml` files autocomplete in VS Code, JetBrains, Helix, Zed, and Cursor out of the box.

## Contributing

See [`CONTRIBUTING.md`](./CONTRIBUTING.md) and the [`good first issue`](https://github.com/falsify-dev/prml-verify-action/issues?q=is%3Aopen+is%3Aissue+label%3A%22good+first+issue%22) label for scoped work.

**Cite the spec:** Öztürk, C. (2026). *PRML v0.1*. Zenodo. [https://doi.org/10.5281/zenodo.20177839](https://doi.org/10.5281/zenodo.20177839)
