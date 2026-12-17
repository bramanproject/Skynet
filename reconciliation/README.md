# Reconciliation: previous Skynet 0.3.0

The owner reports that a different Skynet 0.3.0 archive was built in an earlier ChatGPT context. Do not overwrite or assume this GitHub 0.3.0 is identical.

## Upload instructions
Upload the original ZIP unchanged into this directory, preferably as:

`reconciliation/incoming/SKYNET-0.3.0-previous-context.zip`

Use GitHub web UI:
1. Open this repository.
2. Open folder `reconciliation` (create it if needed) and `incoming`.
3. Add file → Upload files.
4. Select the original ZIP from the phone and commit it.
5. Do not extract, rename, or modify the original ZIP.

If the ZIP is too large for GitHub's web upload limit, do not split or recompress it blindly. Upload only the original archive to a private cloud file share or attach it to the ChatGPT conversation if upload succeeds; then send the link or error details.

## Reconciliation protocol
- Preserve the original archive and compute its SHA-256.
- Inspect manifest, version, file list, test suite and release notes.
- Compare file-by-file against current GitHub 0.3.0 and the confirmed 0.2.4 baseline.
- Produce a gap report: present only in old archive, present only in current GitHub, divergent files, unverified claims.
- Merge features only after inspection and tests. Do not overwrite history or silently choose one implementation.
- Then assign a new unambiguous release version (e.g. 0.3.1 or 0.4.0) after the merge; never reuse the same version label for divergent builds.
