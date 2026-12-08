# ADR 0008: Peer sync over SSH (Tailscale)

- Status: accepted
- Date: 2026-12-08
- Supersedes: the Git data-folder sync described in ADR 0007

## Context

Delta must show every machine's checkouts. 0.6.0 synced the data folder through a private Git
remote, which meant another repository to create and keep, plus merge conflicts on a generated
file. All machines are already on one Tailnet with SSH:

- MacBook (`friday-mba`) accepts SSH from Fjora.
- Fjora's sshd needs an elevated prompt to authorize new keys.
- Notebook14 has no inbound SSH.

## Decision

- Each machine owns one file, `machines/<machine>.json`. `projects.yaml` is shared.
- `delta sync` downloads a peer's `machines/*.json` and `projects.yaml` with `sftp -b` (BatchMode,
  8 s connect timeout) into a staging folder. It merges them, then uploads only snapshots that are
  newer than the peer's copy, plus the catalogue if the peer is missing edits. Snapshots compare by
  `taken_at`. Catalogue entries compare by `updated`.
- A peer is `user@host[:path]` or a local folder. A machine with no peers only scans, so it can
  serve as a hub.
- `delta autosync` installs a schtasks, launchd or cron job (30 minutes by default).
- Topology today: MacBook is the hub. Fjora and Notebook14 have it as their only peer. Because
  sync is gossip, any machine can relay for the others.

## Consequences

- No extra repository, server or daemon. sftp ships with OpenSSH on all three operating systems.
- Data is at most one interval old per hop: about 60 minutes worst case through the hub.
- When the hub is offline, each machine keeps its last view. Adding a second peer anywhere adds
  redundancy.
- Concurrent edits to the same catalogue entry on two machines: the later `updated` wins.
