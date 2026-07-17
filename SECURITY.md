# Security policy

## Supported version

Security fixes are considered for the current `main` branch during the v0.1.x development line. MemoLens is an MVP; it has no multi-user authentication, tenant isolation, or public deployment support.

## Reporting a vulnerability

Do not include credentials, API keys, tokens, Provider URLs, personal images, unredacted screenshots, databases, or private logs in a public GitHub issue, pull request, or discussion.

This repository does not currently publish a dedicated security mailbox or promise that GitHub private vulnerability reporting is enabled. If no private reporting channel is visible in the repository settings, open only a minimal public `security-contact-request` issue containing no exploit details or sensitive material. A maintainer can then provide a secure channel before technical details are shared.

Include, only after a secure channel is agreed:

- affected commit or version;
- redacted reproduction steps and impact;
- whether private media or credentials could be exposed; and
- a suggested disclosure timeline.

## Immediate containment

If a secret may have been exposed, revoke or rotate it with the issuing Provider first. Then remove it from the working tree and history using a reviewed remediation process; do not paste the secret into an issue as evidence. If private media may have been committed, stop redistributing the artifact and preserve only the minimum metadata needed for secure triage.

## Maintainer checklist

- Confirm whether the report affects public synthetic assets, local-only data, or a real external Provider path.
- Reproduce with Mock-safe data whenever possible.
- Record the fix and regression test without copying secrets or private media into the repository.
- Update [docs/privacy-and-data.md](docs/privacy-and-data.md) when data handling or network boundaries change.
