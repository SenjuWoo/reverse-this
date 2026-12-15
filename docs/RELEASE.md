# Releasing Reverse THIS!

There is one release path, and every step runs in a source checkout of https://github.com/SenjuWoo/reverse-this (the release ZIP carries this page but not the maintainer files it names). A `VERSION` bump that reaches `main` with green CI is the release request; nobody tags by hand.

1. Bump `VERSION` (semver: minor for a new command, flag or contract change, patch for fixes) and add a `## <version> - <date>` section at the top of `CHANGELOG.md`. The catalog check fails when the heading for the current version is missing.
2. In a source checkout, run the full gate in the foreground: `python scripts/verify.py`. It must end with `failures: none`. Any edit after a pass means a fresh run.
3. Commit on `main` and push. CI (`.github/workflows/ci.yml`) runs the gate on Linux and on Windows under PowerShell 5.1 and PowerShell 7, and prints the release archive hash on every leg.
4. After CI passes on that exact commit, `.github/workflows/release.yml` decides on its own: it builds the archive twice from the commit, requires the two builds to be byte-identical, attests the build, creates the `v<version>` tag and the GitHub release with `Reverse-This-<version>.zip` and `SHA256SUMS.txt`, then downloads the asset again and compares it. A commit whose version already has a tag publishes nothing; a published release is never replaced.
5. Fetch the tag (`git fetch --tags`) and confirm the asset: `python scripts/build_release.py <zip> --commit v<version>` must print the same SHA-256 as `SHA256SUMS.txt`.
6. Install the release on the live kit. Refresh what changed, using the documented command exactly (Windows PowerShell 5.1): `powershell -NoProfile -ExecutionPolicy Bypass -File .\Install-Modkit.ps1 -Only <changed ids>` (the kit's own scripts such as `triage` and `rethis` are catalog ids too). A ZIP install updates its source first with `Update-ReverseThis.ps1`.
7. Check health: `sandbox\bin\rethis.cmd doctor` (or `Install-Modkit.ps1 -Doctor -Json`) must report no failures and no drift. Record the release, asset hash and doctor result in `STATE.md`.
