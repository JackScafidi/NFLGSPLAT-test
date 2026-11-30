---
type: journal
date: 2026-11-29
---

# Remote runs: design and PC setup

## What was done

- Wrote the [remote-runs design](../Superpowers/specs/2026-11-29-remote-runs-design.md)
  with the owner, who approved it
  ([0019](../Decisions/0019-remote-runs.md)), and its
  [plan](../Superpowers/plans/2026-11-29-remote-runs.md). No code yet.
- On the PC, at the owner's request: installed Tailscale 1.104.7 (signed in,
  unattended mode on) and the Windows OpenSSH server (starts at boot). Added the
  laptop's public key for administrators.

## What was measured

- Port 22 accepts only Tailscale addresses (100.64.0.0/10 and
  fd7a:115c:a1e0::/48). Tailscale's own firewall rules cover only the PC's
  Tailscale addresses.
- The PC reached the laptop with `tailscale ping`: 46 ms, direct.
- `--fresh` does not delete `render_hifi/`, and `05k` skips frames that exist,
  so a fresh run can return old frames.

## What it means

- Not tested yet: an SSH login from the laptop, GPU work with nobody logged in,
  a job outliving its SSH session, and a restart of the PC.
- Password login over SSH was turned off on 2026-11-30, once the key worked.

## Related

- **Concepts:** [Play data](../Concepts/play-data.md), [Render and viewer](../Concepts/render-and-viewer.md)
- **Decisions:** [0019: Run plays from the laptop, on the PC](../Decisions/0019-remote-runs.md)
