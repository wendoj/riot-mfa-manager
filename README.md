# Riot MFA Manager

Riot Mobile 2FA codes for all your Riot Games accounts, in one small desktop
app for Windows and macOS.

![Riot MFA Manager: account codes on the left, the add-account dialog on the right](docs/screenshot.png)

## Features

- **All your accounts in one window.** Each card shows the current 6-digit code
  and a ring that counts down to the next one.
- **Set up by signing in.** You sign in to Riot in a browser window and the app
  turns on Riot Mobile 2FA for you. You don't handle the secret key.
- **Click to copy.** Click a code to copy it. The app clears your clipboard
  after 20 seconds.
- **Approve QR sign-ins from your desktop.** When Riot shows a "sign in with QR
  code" screen, paste a screenshot of the QR code and approve it.
- **Encrypted on your computer.** The app encrypts your codes and keeps the key
  in your system's password store: Keychain on macOS, Credential Manager on
  Windows. It talks only to Riot.
- **One download.** Open the app and start adding accounts. You don't need a
  master password or any other software.

## Download

Get the latest version from the
[Releases](https://github.com/wendoj/riot-mfa-manager/releases) page.

- **Windows:** download `RiotMFAManager.exe` and run it.
- **macOS:** download `RiotMFAManager-macOS.zip`, unzip it, and open
  `RiotMFAManager.app`. Apple hasn't notarized the app, so macOS blocks it the
  first time. To allow it:
  1. Open the app once and close the warning.
  2. Open **System Settings → Privacy & Security**.
  3. Scroll to **Security**, find the message about `RiotMFAManager`, and click
     **Open Anyway**.
  4. Confirm with your password or Touch ID. After this, the app opens
     normally.

To sign in to Riot, the app uses Microsoft Edge on Windows and Google Chrome on
macOS. On a Mac without Chrome, the app downloads a browser during your first
sign-in. That takes about a minute.

## How to use

### Add an account

Before you start, make sure that on the Riot account:

- email 2FA is **on**, and
- Riot Mobile 2FA is **off**.

Then:

1. Click **Add Riot account**, or **+ Add account** if you already have one.
2. Sign in to Riot in the browser window that opens, including the code Riot
   emails you.
3. When you finish, the browser closes and the account appears with its code.

### Use a code

Click the account's card to copy its code, then paste it into Riot.

### Approve a QR sign-in

1. Take a screenshot of the QR code Riot shows.
2. Click **QR sign-in** on the account's card.
3. Click **Paste screenshot or link**, then **Approve sign-in**.

### Rename or remove an account

Click **⋯** on the card. Before you remove an account, turn off Riot Mobile 2FA
in your Riot account settings. If you skip this, you lose access to the account's
codes.

### Keyboard shortcuts

| Action | Windows | macOS |
| --- | --- | --- |
| Add an account | Ctrl+N | ⌘N |
| Search accounts | Ctrl+F | ⌘F |
| Copy the selected code | Ctrl+C | ⌘C |

## Disclaimer

For educational and research use only. The software comes as is, with no
warranty. The author is not liable for any damage, data loss, or account action
from its use. Automating Riot's sign-in may break Riot's Terms of Service, and
Riot may ban an account for it. Use it only on accounts you own.
