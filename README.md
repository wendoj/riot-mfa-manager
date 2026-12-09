# Desktop 2FA Manager

A cross-platform desktop authenticator (Windows, macOS, Linux). It generates
live TOTP codes, stores secrets encrypted at rest behind a master password, and
optionally captures secrets by automating a web login through a pluggable adapter
framework.

The security-critical core (TOTP engine and encrypted vault) is pure Python with
no GUI or browser dependency, so it is tested headless.

## Layout

```
core/       TOTP engine, vault (crypto + atomic storage), account manager — no Qt, no browser
services/   adapter protocol, registry, Patchright browser controller, runner, adapters
ui/         PyQt6 main window, dialogs, tray
app/        entry point and startup checks
tests/      headless, Qt (-m qt), and integration (-m integration) suites
packaging/  PyInstaller spec and build helper
```

## Adapters

Adapters live in `services/adapters/` and are discovered automatically. Each
declares a name and its capabilities (`capture_secret`, `push`, `qr`); the UI
enables features per account from those. Shipped adapters:

| Adapter | Capabilities | Notes |
|---|---|---|
| `riot` | `capture_secret`, `qr` | Riot Mobile 2FA — **enabled by default** (see the warning below) |
| `generic` | `capture_secret` | Reference adapter against a local mock login server |
| `example` | `capture_secret` | Template to copy when writing a new adapter |

Add a new service by dropping a module in `services/adapters/` that exposes an
`ADAPTER` instance or a `get_adapter()` function. No core change is needed.

### Riot adapter

The Riot adapter captures the Riot Mobile MFA TOTP secret and supports QR
sign-in, mirroring Riot's own enrolment flow:

1. The browser opens `account.riotgames.com`; you sign in with your username,
   password, and the email OTP Riot sends. The app never handles the
   credentials — you type them in the browser window.
2. Once the RSO session cookies appear, the app calls Riot's MFA-enable endpoint
   and captures the Base32 secret, then generates codes **offline** from then on.
3. The RSO session cookies are stored encrypted so **QR sign-in works later
   without logging in again**. You add each account once.

Prerequisite: email 2FA must already be enabled on the Riot account.

> **Warning.** Automating Riot's login may violate Riot's Terms of Service and
> can lead to account suspension. The app shows a one-time warning you must
> acknowledge before the first web login. Use only on an account you own. To
> turn the adapter off, set `ENABLED = False` at the top of
> `services/adapters/riot.py`.

The Riot adapter does **not** provide push approval; code generation and QR
sign-in do not need it.

## Install

```bash
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[gui]"       # core + PyQt6
pip install -e ".[browser]"   # web-login capture (Patchright) — needed for the Riot adapter
python -m patchright install chromium   # fetch the browser runtime (one-time)
```

The `browser` extra and the Chromium runtime are required for "Add via web
login" (including the Riot adapter). Without them, manual add and code
generation still work; the web-login button reports that capture is unavailable.

## Run

```bash
python -m app.main
```

On first run it asks for a master password and creates the vault. On later runs
it opens the vault and asks you to unlock it.

## Tests

```bash
pytest                        # headless core + services (default; excludes Qt/browser/integration)
QT_QPA_PLATFORM=offscreen pytest -m qt     # UI tests
pytest -m integration         # opt-in; local mock server, no third-party service
```

The headless suite covers the RFC 6238 vectors, vault round-trip / wrong-password
/ tamper / atomic-write crash safety / import conflict policies, the account
manager with a fake adapter runner, adapter contracts, and a no-leak check that
asserts no secret, password, key, or session value reaches logs or output.

## Build a standalone app

```bash
pip install -e ".[package]"
python packaging/build.py     # runs PyInstaller with packaging/desktop_authenticator.spec
```

Produces `dist/DesktopAuthenticator.exe` (Windows), `DesktopAuthenticator.app`
(macOS), or a `DesktopAuthenticator/` folder (Linux).

## Cross-platform / Windows notes

- **Vault location** resolves per-platform: `%APPDATA%\DesktopAuthenticator` on
  Windows, `~/Library/Application Support/DesktopAuthenticator` on macOS, and
  `$XDG_DATA_HOME/DesktopAuthenticator` (or `~/.local/share/...`) on Linux.
- **Atomic writes** use a temp file plus `os.replace`, which is atomic on both
  Windows and POSIX when source and destination share a filesystem, so a crash
  during a write leaves the previous vault intact.
- **No console window** on Windows: the PyInstaller spec builds a windowed app.
- **Clipboard, tray, and idle lock** use Qt APIs that work on all three OSes.

## Security

- Secrets encrypted with AES-256-GCM, a fresh nonce per record.
- Vault key derived from the master password with Argon2id (PBKDF2-HMAC-SHA256
  fallback), recorded in the vault header so old vaults keep opening.
- The key lives in memory only while unlocked and is zeroed on lock, close, or
  idle timeout.
- Account metadata is stored in cleartext so the list renders before unlock;
  only `secret` and `session` are encrypted. This is a documented trade-off.
- No secret, master password, key, or session value is logged, printed, or sent
  off-device. Clipboard copies clear after a configurable timeout (default 20s).

## Risk and compliance

The shipped Riot adapter automates Riot's login, which may violate Riot's Terms
of Service and can lead to account suspension. The web-login flow shows a
one-time warning you must acknowledge. Use the tool only on accounts you own and
in compliance with applicable law and service agreements. You can disable the
Riot adapter by setting `ENABLED = False` in `services/adapters/riot.py`.

The app never attempts to defeat CAPTCHAs or other anti-automation controls; it
pauses and lets you resolve them in the browser window.
