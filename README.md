# Riot MFA Manager

A desktop authenticator for Riot Games accounts on Windows, macOS, and Linux.
It generates Riot Mobile 2FA codes and keeps the secrets encrypted.

## Install

```bash
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[gui,browser]"
python -m patchright install chromium
```

## Run

```bash
python -m app.main
```

## Use

1. **Add Riot account** opens a browser on `account.riotgames.com`. Sign in as
   usual (the app never sees your password). The account appears when you're
   done. Email 2FA must be on and Riot Mobile 2FA must be off beforehand.
2. Click a card to copy its code (or Tab to it and press Enter). The ring shows
   when the code changes, and the code turns amber in its last 5 seconds.
3. **QR sign-in** approves a Riot "sign in with QR code" request. Paste
   a screenshot of the QR or open an image of it. This uses the saved Riot
   session, so no new login is needed.
4. **⋯** on a card renames or removes it. Turn off Riot Mobile 2FA in your
   Riot account settings before removing, or you lose access to codes.

Shortcuts: Ctrl+N add, Ctrl+F search, Ctrl+C copy.

## Tests

```bash
pytest                                      # headless core + services
QT_QPA_PLATFORM=offscreen pytest -m qt      # UI
pytest -m integration                       # opt-in, local mock server
```

## Build

```bash
pip install -e ".[package]"
python packaging/build.py
```

Produces `DesktopAuthenticator.exe` (Windows), `.app` (macOS), or a folder
(Linux).

## Notes

- Vault path: `%APPDATA%\DesktopAuthenticator` (Windows),
  `~/Library/Application Support/DesktopAuthenticator` (macOS),
  `$XDG_DATA_HOME/DesktopAuthenticator` (Linux).
- Writes use a temp file plus `os.replace`, so a crash leaves the old vault
  intact.
- Secrets use AES-256-GCM under a random 256-bit key stored with `keyring`
  (Keychain on macOS, Credential Manager on Windows). The key is zeroed in
  memory on quit.
- Nothing secret is logged or sent off-device. Clipboard clears after 20s.

## Disclaimer

For educational and research use only. Provided as is, with no warranty. The
author is not liable for any damage, data loss, or account action from its use.
Automating Riot's login may break Riot's Terms of Service and get an account
banned. Use it only on an account you own. Turn the Riot adapter off by setting
`ENABLED = False` in `services/adapters/riot.py`.
