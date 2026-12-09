# Riot MFA Manager

A desktop authenticator for Riot Games accounts on Windows, macOS, and Linux.
It generates Riot Mobile 2FA codes and keeps the secrets encrypted.

## Download

Get the latest build from the
[Releases](https://github.com/wendoj/riot-mfa-manager/releases) page.

- **Windows:** run `RiotMFAManager.exe`.
- **macOS:** unzip `RiotMFAManager-macOS.zip` and open `RiotMFAManager.app`.
  The app is not notarized, so the first time, right-click it and choose
  **Open**.

## Run from source

```bash
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[gui,browser]"
python -m patchright install chromium
python -m app.main
```

## Use

1. **Add Riot account** opens a browser on `account.riotgames.com`. Sign in as
   usual (the app never sees your password). The account appears when you're
   done. Email 2FA must be on and Riot Mobile 2FA must be off beforehand.
2. Click a card to copy its code (or Tab to it and press Enter). The ring shows
   when the code changes.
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
pip install -e ".[gui,browser,package]"
python packaging/build.py
```

Builds for the computer you run it on: `dist/RiotMFAManager.exe` on Windows,
`dist/RiotMFAManager.app` plus `dist/RiotMFAManager-macOS.zip` on macOS. Pushing
a `v*` tag builds both on GitHub Actions and attaches them to a release.

No browser is bundled. For Riot sign-in the app uses Microsoft Edge on Windows
and Google Chrome on macOS. On a Mac without Chrome, it downloads Chromium once,
on the first sign-in, into the app-data folder.

## Notes

- Vault path: `%APPDATA%\RiotMFAManager` (Windows),
  `~/Library/Application Support/RiotMFAManager` (macOS),
  `$XDG_DATA_HOME/RiotMFAManager` (Linux).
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
