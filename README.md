# Riot MFA Manager

Get your Riot Mobile 2FA codes on your computer instead of your phone. Built for
players with more than one Riot account: every code sits in one window, a click
away.

![Riot MFA Manager showing three accounts with their codes and Valorant ranks](docs/screenshot.png)

- Sign in to Riot once and the app sets up Riot Mobile 2FA for you.
- Click a code to copy it. Your clipboard clears after 20 seconds.
- Approve "sign in with QR code" requests from a screenshot.
- Codes stay encrypted on your computer, with the key in Keychain (macOS) or
  Credential Manager (Windows).

## Download

Get the latest version from [Releases](https://github.com/wendoj/riot-mfa-manager/releases).

**Windows:** run `RiotMFAManager.exe`.

**macOS:** unzip `RiotMFAManager-macOS.zip` and open `RiotMFAManager.app`.
macOS blocks it the first time because Apple hasn't notarized it. Go to
**System Settings → Privacy & Security**, click **Open Anyway** next to the
message about the app, and confirm.

The app signs in to Riot through Edge on Windows and Chrome on macOS. On a Mac
without Chrome, it downloads a browser the first time you add an account.

## Add an account

Click **Add Riot account** and sign in to Riot in the window that opens. If
Riot Mobile 2FA is already on for the account, the app turns it off and sets it
up again for itself, so the Riot Mobile app on your phone stops getting codes
for that account. The
account shows up with its code when you finish, with its Valorant rank next to
it. Click a row to copy its code.

An account that says **Sign in again to see rank** was added without a Riot
sign-in, so the app has no session to read its rank with. Remove it and add it
again with **Add Riot account**.

To rename or remove an account, right-click its row (or hover and click **⋯**).
**Turn off 2FA and remove** turns off Riot Mobile 2FA on your Riot account
first, so you can still sign in with the code Riot emails you. A Riot window
opens for a moment to do it; sign in there if it asks.

## Use your accounts on another computer

Click **⋯** at the top right, choose **Export accounts…**, pick a
password, and save the file. Copy it to the other computer, then choose
**Import accounts…** there (or **Import from another computer** if it has no
accounts yet) and enter the same password. Accounts already on that computer
are kept as they are.

Anyone with the file and its password can get your codes, so delete it once
you've imported it.

## Disclaimer

Not affiliated with or endorsed by Riot Games. For educational and research use
only. The software comes as is, with no warranty, and the author is not liable
for any damage, data loss, or account action from its use. Automating Riot's
sign-in may break Riot's Terms of Service, and Riot may ban an account for it.
Use it only on accounts you own.

## License

[MIT](LICENSE). Rank icons are Riot Games' artwork, taken from the
[VALORANT wiki](https://wiki.playvalorant.com/en-us/Category:Rank_Images) and
used under Riot's fan content policy. The bundled [Inter](https://rsms.me/inter/)
font is under the SIL Open Font License (`ui/assets/fonts/OFL.txt`).
