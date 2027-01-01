# Security Policy

## Supported Versions
Only the latest release on the default branch is supported.

## Important Threat Model Notes
- Aaro is a **local Windows desktop automation tool** that runs with your user permissions. It is **not** a sandbox.
- Screenshots of your desktop are sent to the configured **Google Gemini API** only when running AI-backed actions or video analysis. Built-in local commands (`open notepad`, `scroll down`, `show numbers`, `click 2`, etc.) run 100% locally with zero network calls.
- Known password manager windows are blacked out prior to capture when `REDACT_SENSITIVE_WINDOWS=true`. Always pause or stop Aaro before viewing sensitive credentials, OTPs, or banking pages.
- Never commit `.env` or API keys to GitHub.

## Reporting a Vulnerability
Open a private security advisory on GitHub rather than posting exploit details in a public issue.
