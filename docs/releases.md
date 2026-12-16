# Public releases

Use a project tag for each reviewed release. Keep feature work under Unreleased in CHANGELOG.md. Use a minor version for new capabilities and a patch for fixes. Keep experimental builds marked as prereleases.

## Before pushing

Start from a clean public clone. Keep deployment notes, configuration, model data, recordings, logs, private names and backups outside the checkout. Install Gitleaks and enable the repository hooks after reviewing them.

```sh
git config --local user.name "Athena Maintainers"
git config --local user.email "noreply@github.com"
git config --local core.hooksPath .githooks
python3 -B -m unittest discover -s tests
gitleaks dir . --redact
gitleaks git . --redact
```

Set ATHENA_PRIVATE_TERMS locally to newline-separated private names or identifiers. Never commit the list. The hooks scan staged blobs and outgoing commits. The Checks workflow discovers the export tests automatically. It also runs secret and email checks. Review filenames, prose, prompt examples, commit attribution and diffs manually. Scanners cannot recognize every name. A CI failure occurs after publication, so run the hooks first. Revoke exposed credentials immediately and contact the maintainer privately.

## Publishing

1. Require passing privacy, gitleaks and shellcheck jobs before merging. Review changes to the checks themselves. Avoid including names or addresses in merge messages.
2. Test installation, upgrade, Mac-only behavior and rollback. Record skipped checks. For voice releases, separate synthetic speech results from physical microphone tests. For parallel jobs, compare one and two slots, overlap, waiting, accuracy and cancellation.
3. Move reviewed changes to a dated version heading. Tag the verified merge commit. Include setup changes, privacy effects, limitations and rollback steps in the GitHub release. Attach only reviewed public artifacts.
