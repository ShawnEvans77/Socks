# Progress

Socks is finished. The latest version is always at https://github.com/ShawnEvans77/Socks/releases/latest.

## Good to know

- The installed app and this folder keep separate databases. Real data goes in the installed app, and this folder's copy is for working on the code.
- The pay periods that come with Socks end on April 17, 2027. To ship more, add them to `resources/database/starter.db` and release a new version.
- People who already have Socks get new pay periods by pressing **Restore** on the pay periods page.

## To release a new version

1. Change `VERSION` in `src/constants/version.py`, replace the "What's new in X" section of `release/notes.md` with the new version's (keep only one), and commit.
2. Run these with the new number:
   ```powershell
   git tag v1.8.2
   git push origin main v1.8.2
   ```

GitHub then builds the programs, runs the tests, installs Socks, tries both programs and publishes the release.

## Not done

- The programs are not signed, so Windows shows "Windows protected your PC". The README and the release page tell people what to press.
- Nobody has tried Windows 10, or a computer without WebView2.
