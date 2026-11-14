# Security Policy

## Supported Versions

Only the latest commit on the `main` branch is actively supported with security updates and bug fixes:

| Version / Branch | Supported          |
| :--------------- | :----------------- |
| `main`           | :white_check_mark: |
| Historical tags  | :x:                |

## Reporting a Vulnerability

We take the security of VeriScholar and our community seriously. If you discover a security vulnerability, please **do not** open a public GitHub issue.

Instead, please report security vulnerabilities privately:
1. Navigate to the [Security Advisories](https://github.com/dammanhdungvn/VeriScholar/security/advisories) tab of this repository.
2. Click **Report a vulnerability** to submit a private vulnerability report.
3. Include detailed steps to reproduce the vulnerability, proof-of-concept payloads or scripts, and an assessment of potential impact.

Maintainers will acknowledge receipt within 48 hours and provide regular status updates during investigation and remediation.

## Secret Protection & Credential Secrecy

VeriScholar enforces strict credential hygiene across development and production environments:

- **Zero Hardcoded Secrets**: Never commit real API keys, private passwords, tokens, or private `.env` files to git history.
- **Automated CI Gitleaks**: Automated secret scanning runs on every Pull Request and branch push via GitHub Actions Gitleaks scanning. PRs introducing detected secrets or private keys will fail verification immediately.
- **Environment Isolation**: Always use `.env.example` as a template and keep your active `.env` file untracked (`.gitignore`).
- **Encrypted Bring-Your-Own-Key (BYOK)**: User API keys stored within the platform database are encrypted at rest using AES-256-GCM via the `BYOK_ENCRYPTION_KEY` setting.

Thank you for helping keep VeriScholar safe for researchers worldwide!
