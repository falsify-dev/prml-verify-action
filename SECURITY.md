# Security Policy — prml-verify-action (GitHub Action)

## Reporting a vulnerability

Email **hello@falsify.dev** with the subject prefix `[SECURITY]`. Include a
description, the affected component and version, and a reproduction if you have
one. We aim to acknowledge within 3 working days and to say, within 10, whether
we consider it a vulnerability and what we intend to do. Do not open a public
issue for a suspected vulnerability.

There is no bug bounty. Credit is given in the changelog if you want it.

## Supported versions

| Version | Supported |
|---|---|
| `v2` (floating) and `v2.x` | yes |
| `v1` | no |

## Trust model

What runs depends on `mode`:

- `manifest` runs `falsify verify` and `falsify hash`; `schema-only` validates
  the file; `guard` (the default) reads the files under `.falsify/`; `lock` reads
  a claim's `spec.yaml` and writes its `spec.lock.json`. None of them executes a
  manifest or a spec.
- `verdict` runs `falsify-engine verdict`, which **imports and calls the metric
  function named in the claim's `spec.yaml` from the checked-out repository**. On
  a pull request that is code written by the pull request's author, with the
  permissions of the job, and it can also change what the step reports. Treat it
  like running that branch's test suite: no secrets, minimum `permissions:`, and
  not under `pull_request_target`. To check a contribution you do not trust, use
  `manifest` with `expected-hash`.

The action never calls `falsify-engine run` or `replay`, which execute the
command in a spec.

An earlier version of this section said that the action executes no code from
the repository in any mode. That was wrong for `verdict`.

Because it runs in your CI, apply the usual Actions hygiene: pin the action by
commit SHA rather than a floating tag if your threat model includes tag
re-pointing, and grant the job the minimum `permissions:`. The action needs no
secrets and requests none.
