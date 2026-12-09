# Riot MFA Manager

Riot Mobile 2FA codes on your computer, for every Riot account you have.

![Riot MFA Manager showing three accounts with their codes and Valorant ranks](docs/screenshot.png)

## Install

1. Download the latest version from [Releases](https://github.com/wendoj/riot-mfa-manager/releases).
2. **Windows:** run `RiotMFAManager.exe`.
   **macOS:** unzip `RiotMFAManager-macOS.zip` and open `RiotMFAManager.app`.
3. If macOS blocks it, go to **System Settings → Privacy & Security** and click
   **Open Anyway**.

## Add an account

1. Click **+** (or **Add Riot account**).
2. Sign in to Riot in the window that opens.
3. Done. The account appears with its code and Valorant rank.

If Riot Mobile 2FA was already on, the app takes it over, and your phone stops
getting codes for that account.

## Use a code

Click an account to copy its code. The clipboard clears after 20 seconds.

## Remove an account

1. Right-click the account and choose **Remove…**.
2. Click **Remove**. The app turns off Riot Mobile 2FA first, so you can still
   sign in with the code Riot emails you.

## Move to another computer

1. Click **⋯** → **Export accounts…**, pick a password, and save the file.
2. On the other computer, click **⋯** → **Import accounts…** and enter the same password.
3. Delete the file.

## Disclaimer

Not affiliated with Riot Games. Automating Riot's sign-in may break Riot's Terms
of Service and could get an account banned. Use it only on accounts you own, at
your own risk.

## License

[MIT](LICENSE). Rank icons © Riot Games, from the
[VALORANT wiki](https://wiki.playvalorant.com/en-us/Category:Rank_Images).
[Inter](https://rsms.me/inter/) font under the SIL Open Font License.
