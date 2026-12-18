# Security Policy

## Secrets & Data Handling

- Never commit `.env` files, API tokens (`GITHUB_TOKEN`), SSH keys, credentials, or private dataset access keys.
- Use `.env.example` solely for non-sensitive variable names and safe placeholder defaults.
- Verify `git status` and `git diff --cached` before committing to ensure no secrets or large binaries are staged.

## Repository Analysis Safety

- Analysing untrusted Java repositories in future modules must avoid executing untrusted arbitrary build/test code on the host machine without isolation or explicit sandboxing.
- Static parsing (`repository_analyzer/`) should inspect source text and Git history without running arbitrary target-repository code.

## Reporting Security Issues

Document discovered vulnerabilities or leakage risks immediately in [ISSUES.md](ISSUES.md) and notify the project owner before exposing affected artifacts.
