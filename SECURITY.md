# Security Policy

This is a personal, independent source-available project. Each deployment owner is responsible for
protecting the credentials and account configured for that deployment.

## Report issues without secrets

- Never include a real NetEase Cookie, MCP Bearer token, OAuth password, access/refresh token,
  private playlist data, personal account ID, or raw operation log in a public GitHub issue.
- Security problems that can be described without sensitive data may be reported through a GitHub
  issue. Redact account-specific values and use synthetic reproduction data.
- This repository does not publish a private security email or response-time SLA. Do not post a
  secret publicly in order to request private contact.

## If a credential was exposed

Treat it as compromised. Replace the deployment's `MCP_ACCESS_TOKEN` and `MCP_OAUTH_PASSWORD`,
invalidate or renew the exposed NetEase account session/Cookie through account controls, and remove
the secret from logs, screenshots, issue text, and deployment history where possible.

## Deployment boundary

Current architecture is **one deployment → one NetEase account**. The NetEase session belongs only
in the server deployment environment or its persistent SQLite database. OAuth and Bearer
authentication control access to that deployment; they do not provide separate NetEase logins for
different users. Share the repository, not a private deployment's credentials. Other users should
deploy their own instance with their own secrets.

The SQLite file, WAL/SHM files, and backups may contain the allowlisted `MUSIC_U` and `__csrf`
session fields. Protect persistent-volume and backup access as credential access. The session is not
printed to logs or returned through MCP tools. This personal single-instance deployment does not add
a second database-encryption key; service or platform administrators who can read both the volume
and process environment are inside the deployment's trusted administrative boundary.

The temporary browser QR page loads only NetEase-operated resources needed for an official
interactive security challenge: the Yidun loader from `cstaticdun.126.net` and the device
fingerprint script from `st.music.163.com`, with a narrowly scoped page-specific CSP. The challenge
proof and device token stay in the in-memory QR attempt request path; they are not logged, returned
through MCP, or written to SQLite. This integration does not automate or bypass the challenge.

## File-reference image transport

For the image-reference downloader only, HTTPS on port 443 and credential-free URLs are required.
Each redirect is validated independently. All resolved addresses must be public; mixed public/private
answers are rejected. The connection uses the exact vetted numeric socket address, not a second
hostname lookup. The original hostname is preserved for HTTP Host, TLS SNI and certificate/hostname
verification. Ambient HTTP(S) proxy configuration is intentionally disabled for this downloader;
deployments that cannot connect directly should fail rather than weaken that check. These checks
are not a replacement for deployment egress policy or proof against all network routing behavior.

Run the existing CI image-safety gate locally with:

    python -B -m unittest discover -s tests -p 'test_image_safety*.py' -v

This focused suite uses the installed Pillow package and synthetic, fully mocked DNS/socket/TLS
responses. No account, network service, media library, actual download or credential is involved.
The existing CI job subsequently runs the full local MCP unittest suite with its normal requirements.

### Image decoder scope and upstream advisory

The cover decoder limits Pillow to PNG/JPEG plugins before opening untrusted bytes, then restricts
the second decode to the already validated format. This is a positive-format boundary rather than
opening every supported Pillow format and rejecting afterwards.

The public advisory [GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)
(CVE-2026-137940; checked 2027-01-02) reports an ImageMath integer-arithmetic denial of service in
Pillow versions through 13.0.0 and lists no patched release. This server does not invoke ImageMath
divide/modulo; the decoder allowlist is separate defense in depth, not a claim that the upstream
dependency advisory is resolved. Review the advisory before selecting a replacement pin.
