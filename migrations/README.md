# Migrations

One-off fixes for machines that already run Yarch. A fresh install never runs them:
the installer marks every existing migration as done (`yarch migrate --seed`).

- Name: `<unix-timestamp>.sh` (`date +%s`), so they run in the order they were written.
- Run by `yarch migrate` (and by `yarch update`) as the user, with `bash -euo pipefail`
  and `YARCH_PATH` set.
- Done markers live in `~/.local/state/yarch/migrations/<name>`.
- Exit status 75 means "not now": the migration stays pending and the run continues.
  Any other non-zero status stops the run so the problem is seen.
- A migration must be safe to run twice and must only touch the user and state layers.
