# ADR 0013: Restricted sync endpoint and backups

Status: accepted, 2026-12-24. Design reviewed by the fleet orchestrator, approved by the owner.

## Context

Peer sync used sftp with the user's normal SSH keys. On Fjora those land in the admin account,
because `administrators_authorized_keys` applies to admin users. So a peer that only needs to swap
two kinds of files could run anything as an administrator. The owner wants both Fjora and friday-mba
to act as hubs. The threat model for that: a Delta key may at worst change or wipe Delta's data. No
shell, no admin, no other files.

## Decision

- **Delta-only keys.** Each machine gets `~/.ssh/delta_ed25519` (`delta keygen`). Delta's ssh calls
  use `-F none -i <key> -o IdentitiesOnly=yes -o IdentityAgent=none -o BatchMode=yes
  -o RequestTTY=no -o ClearAllForwardings=yes`. The user's ssh config, agent and general keys are
  never involved, and those general keys stay as they are.
- **A forced command on the hub.** Each authorized key line is
  `restrict,command="<python> -I -m delta.endpoint --share <dir> --hub <hub> --peer <peer>"`.
  - The endpoint accepts exactly `version`, `pull` and `exchange` in `SSH_ORIGINAL_COMMAND`. Anything
    else is refused and logged. `restrict` turns off terminals, forwarding and user rc files.
  - It refuses to run unless the interpreter is isolated, and it clears its environment.
  - Input is base64(gzip(JSON)), validated in `delta.bundle`. Sizes are capped before and after
    decompression. The YAML loader allows plain data only, with no tags or aliases. Fields are
    type- and length-checked, names must be slugs, timestamps can't be in the future, and the bundle
    must come from the key's own machine. Anything invalid rejects the whole push.
  - The fleet exclusions are re-applied on the hub.
  - Writes go only inside the share, atomically and under the share lock. The endpoint never deletes
    and never overwrites the hub's own snapshot. Each key gets 6 syncs and 30 requests a minute.
  - `scan` is not offered, because each machine shares its own changes.
- **The key name identifies the peer.** `--peer` comes from the key's own line, so rate limits and
  logs are per key, and a bundle claiming another machine is refused. For that reason Fjora's
  `Match User delta-sync` block does not set `ForceCommand`: it would override the per-key command.
  Instead, its keys file is writable only by SYSTEM and Administrators, and the setup script accepts
  only lines that start with `restrict,command="…delta.endpoint…"`.
- **Fjora: a separate account (Option A).**
  - A standard local user, `delta-sync`, with a random password that is never stored. Local,
    remote-desktop, batch and service logons are denied, but network logon is kept for SSH.
  - The share is `C:\ProgramData\delta-share` (FrostyFjord Full, delta-sync Modify).
  - The endpoint is installed in `C:\ProgramData\delta` (delta-sync read/execute only) with its own
    Python.
  - Keys live in `C:\ProgramData\ssh\delta_authorized_keys`.
  - sshd is restarted only by a one-off SYSTEM scheduled task. The setup script
    (`deploy/windows/delta-sync-hub.ps1`) is idempotent, logs a transcript, and has `-Undo`.
- **friday-mba: same lines, no new user.** Making a user needs sudo, which agents don't use. The
  endpoint runs as `ananth`. The remaining risk is a bug in the endpoint itself, so its code sits
  outside the share and no endpoint path writes there. A dedicated macOS user remains an option for
  the owner later.
- **Backups out of the keys' reach.** The scheduled check copies the share daily to `backup_dir`
  (outside `data_dir`; on Fjora inside FrostyFjord's profile, which delta-sync can't open) and keeps
  30 days. `delta restore <date>` stamps restored fields newer than anything current, so they win
  everywhere. The state before each restore is kept (the last 3), so a restore can be undone.
- **Concurrent writers merge.** The hub's own Delta and the endpoint both write the share. A
  catalogue save under the share lock merges any change made since it loaded.

## Consequences

- One SSH session per sync instead of an sftp batch.
- No new listeners. The activity design, the fleet exclusions, and friday-mbp syncing only with
  friday-mba are unchanged.
- The sftp peer form stays during the move and is removed in a later release.
- Removed after verification, as approved: friday-mbp's general key on friday-mba, the Host block in
  friday-mbp's ssh config, friday-mbp's Delta-only `id_ed25519`, and finally Fjora's key on
  friday-mbp. From then on, friday-mbp is maintained through its own T3 environment.
