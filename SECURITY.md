# Security Notice

## What?

This notice explains how potential vulnerabilities in Squad NHS API should be
reported. This repository does not claim an security team, reporting mailbox
or response-time commitment.

## Scope

This policy covers this repository's application and container framework.
It is unreleased; no production support window or released-version support
policy has been established.

## Reporting a Vulnerability

Do not post exploit details, credentials or personal data in public issues.
Use GitHub **Security > Report a vulnerability** if private vulnerability reporting
is enabled. If unavailable, ask a maintainer to establish a private reporting
channel without posting sensitive details.

Include the affected version or commit, a description, reproduction steps and
non-destructive evidence. Redact sensitive information from screenshots and logs.

## Container Vulnerability Scanning

The container runs as a non-root user. No automated container vulnerability
scanner is configured. Bandit checks Python application source, not container
images or dependency vulnerabilities. Review dependencies and scan images before
production deployment.

## Development and Deployment Safeguards

Run `make lint`; review dependency updates and commit the Poetry lockfile.
Keep secrets out of source, logs, issues and examples. Use synthetic examples;
the demonstration does not process real patient data.

Local commands bind to loopback. The container listens internally on all
interfaces and exposes its host port only on loopback. Authentication, rate
limiting and production TLS are not configured. Before public deployment, review
access controls, transport security, logging and real data-source licensing and
privacy requirements. Swagger UI and ReDoc load default assets from public CDNs.

## Bug bounty

No paid bug bounty programme is established for this repository.

## Further Information

- [GitHub private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/working-with-repository-security-advisories/privately-reporting-a-security-vulnerability)
- [NCSC vulnerability reporting guidance](https://www.ncsc.gov.uk/information/vulnerability-reporting)
