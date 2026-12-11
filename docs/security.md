# Security

## In place

| Area | What is done |
|---|---|
| Passwords | scrypt with a random salt; unknown accounts take the same time to reject |
| Sessions | random token in an HttpOnly, SameSite=Lax cookie (Secure in production); only its hash is stored; expires |
| Cross-site requests | custom header required on every change; no CORS origins are allowed |
| Tenancy | every lookup checks organization membership; other tenants get 404 |
| Roles | viewer, member, admin, owner; changes are written to an audit log |
| Webhooks | HMAC-SHA256 signature checked before the payload is read as JSON |
| Repository code | never executed; archives are read in memory, never extracted, with size limits |
| Uploaded XML | parsed with defusedxml; 10 MB limit |
| Request bodies | 26 MB limit; requests without a declared length are refused |
| Browser | anti-framing, nosniff and no-referrer headers |
| GitHub | private repositories need a GitHub App grant (or an explicit opt-in); posting needs a confirmation |
| GitHub App | the installation id from the callback is checked against what the admin can access; access is limited to those repository ids; tokens are scoped to one repository for analyses |
| Language model | never receives the PR title, description or source text; answers are checked against evidence |

## Untrusted text that reaches the model

The prompt includes file paths, function and test names, fix-commit subjects and incident titles.
These can carry instructions. The model cannot change the score or take actions, and its output is
only displayed, but its wording is not verified. With the default settings nothing leaves the
machine; pointing `OLLAMA_URL` at another host sends these facts there.

## Known gaps, to close before real use

* **The server token is still shared.** Organizations that need their own access must use the
  GitHub App, which has only been tested against a fake GitHub.
* **App grants are a snapshot.** If the linking admin later loses access to a repository, the
  organization keeps it until the app is linked again or the repository is removed on GitHub.
* **Source-derived data is stored unencrypted** (paths, symbol names, commit subjects, CI results).
  Encrypt the database volume and backups.
* **Rate limiting** covers login only, in memory, per process. It is keyed by client address and
  email, and behind the web proxy all clients share one address, so an attacker can temporarily
  lock a known email out. Registration is not limited.
* No password reset, email verification, multi-factor authentication or single sign-on.
* No Content-Security-Policy for scripts.
* With the inline queue, analyses run inside the API process; a large repository can slow it down.
* The bundled Redis has no password. It is reachable only inside the compose network.
* No external security review or penetration test.
