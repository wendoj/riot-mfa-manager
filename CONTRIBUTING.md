# Contributing

## Run from source

```bash
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[gui,browser,dev]"
python -m patchright install chromium
python -m app.main
```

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

## How data is stored

- Vault: `vault.json` in `%APPDATA%\RiotMFAManager` (Windows),
  `~/Library/Application Support/RiotMFAManager` (macOS), or
  `$XDG_DATA_HOME/RiotMFAManager` (Linux).
- Secrets use AES-256-GCM under a random 256-bit key stored with `keyring`
  (Keychain on macOS, Credential Manager on Windows). The key is zeroed in
  memory on quit.
- Writes go to a temp file and then `os.replace`, so a crash leaves the old
  vault intact.
- The Riot adapter can be turned off with `ENABLED = False` in
  `services/adapters/riot.py`.
