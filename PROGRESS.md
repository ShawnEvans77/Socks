# Progress: Socks as a standalone Windows app

**Version 1.0.0 was released on December 14, 2026:** https://github.com/ShawnEvans77/Socks/releases/latest

- `SocksSetup.exe` installs Socks and Socks Command Line. `Socks.zip` is the same without an installer.
- GitHub builds, tests, installs and tries the programs before publishing any version.
- The test that had stopped the build is fixed. The timesheets were never wrong: newer versions of pypdf put spaces in different places when reading a PDF back.

**Version 1.1.0 has the new design** (landing page, timesheets list, less text). It is on `main` but not released yet.

## Decided

The installed app and this folder keep separate databases. Real data goes in the installed app. This folder's copy is for working on the code.

## To release a new version

1. Change `VERSION` in `src/constants/version.py` and commit.
2. Run these, with the new number:
   ```powershell
   git tag v1.1.0
   git push origin main v1.1.0
   ```

## Not done

- The programs are not signed, so Windows shows "Windows protected your PC". The release page tells people what to press.
- Not tried: Windows 10, and a computer without WebView2.
