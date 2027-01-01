# Security

## Reporting a problem

Please do not open a public issue for a security problem. Use **Security → Report a vulnerability** on the GitHub repository, which is visible only to the maintainers.

Say what you found, how to reproduce it and what an attacker could do with it. Only test against your own copy.

## What matters most here

- One company reading or changing another company's data.
- Secrets reaching the browser, a sandbox, a prompt or a log.
- An agent acting outside the app without the approval it needs.

## Know before you run it

This project is early and has not had a security audit. The local Docker setup uses public database passwords and binds to `localhost` only. It is not a production deployment.

Only the current `main` branch receives fixes.
