# Riot MFA Manager

Riot Mobile 2FA codes for all your Riot Games accounts, in one small desktop
app for Windows and macOS.

![Riot MFA Manager: account codes on the left, the add-account dialog on the right](docs/screenshot.png)

## Features

- **Every account in one window.** Each account shows its current 6-digit code
  and a ring counting down to the next one.
- **Set up by signing in.** Add an account by signing in to Riot in a browser
  window. The app turns on Riot Mobile 2FA for you; you never type a secret.
- **Click to copy.** Click a code to copy it. The clipboard clears itself after
  20 seconds.
- **Approve QR sign-ins.** When Riot shows a "sign in with QR code" screen,
  paste a screenshot of the QR code and approve it, no phone needed.
- **Encrypted on your computer.** Codes are stored encrypted, with the key kept
  in your system's password store (Keychain on macOS, Credential Manager on
  Windows). Nothing is sent anywhere except Riot.
- **No setup.** One app to download and open. No password to remember and
  nothing else to install.

## Download

Get the latest version from the
[Releases](https://github.com/wendoj/riot-mfa-manager/releases) page.

- **Windows:** download `RiotMFAManager.exe` and run it.
- **macOS:** download `RiotMFAManager-macOS.zip`, unzip it, and open
  `RiotMFAManager.app`. The first time, right-click the app and choose **Open**,
  because the app is not notarized by Apple.

To sign in to Riot, the app uses Microsoft Edge on Windows and Google Chrome on
macOS. On a Mac without Chrome, the first sign-in downloads a browser once,
which takes about a minute.

## How to use

### Add an account

Before you start, make sure that on the Riot account:

- email 2FA is **on**, and
- Riot Mobile 2FA is **off**.

Then:

1. Click **Add Riot account**, or **+ Add account** if you already have one.
2. Sign in to Riot in the browser window that opens, including the code Riot
   emails you.
3. The browser closes and the account appears with its code.

### Use a code

Click the account's card to copy its code, then paste it into Riot.

### Approve a QR sign-in

1. Take a screenshot of the QR code Riot shows.
2. Click **QR sign-in** on the account's card.
3. Click **Paste screenshot or link**, then **Approve sign-in**.

### Rename or remove an account

Click **⋯** on the card. Before you remove an account, turn off Riot Mobile 2FA
in your Riot account settings, or you can no longer get codes for it.

### Keyboard shortcuts

| Action | Windows | macOS |
| --- | --- | --- |
| Add an account | Ctrl+N | ⌘N |
| Search accounts | Ctrl+F | ⌘F |
| Copy the selected code | Ctrl+C | ⌘C |

## Disclaimer

For educational and research use only. Provided as is, with no warranty. The
author is not liable for any damage, data loss, or account action from its use.
Automating Riot's sign-in may break Riot's Terms of Service and get an account
banned. Use it only on accounts you own.
