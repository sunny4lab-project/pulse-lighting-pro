# Operator accounts

From Network Center, open **Operator accounts**. On first use a form asks for a name and a password of 12 characters or more; that account is the Administrator and is signed in at once. Later the same button offers **Sign in**, **Add a person** and **Lock the console**. Accounts are stored per operating-system profile. Passwords use independently salted PBKDF2-HMAC-SHA256. The local SQLite file records sign-ins, lock events and audited command decisions.

Administrators can add accounts. Lighting Engineers and Administrators can change the fixture patch and connect the isolated dimmer bench. Operators can play and program approved looks. Trainees can use the simulation-only playback paths. An unsigned-in session cannot release blackout. Emergency blackout remains available.

Sessions time out after 15 minutes without an audited command. A bench session drops to its existing shutdown procedure on lock or expiry. Review this privilege separation before using the app with untrusted users on the same OS account. The file is writable by the OS user, and the app has no independent account recovery, credential rotation, or comprehensive enforcement on all legacy preview gestures.

## Trusted Workstation Mode

Settings › Workstation and sign-in. An Administrator can mark the computer as a trusted workstation: the signed-in operator is then restored after a restart without a password (a random token in the macOS Keychain, Windows DPAPI or a user-only file; the database keeps only its SHA-256; at most 30 days). The idle lock is configurable and off by default on a trusted workstation. Account and workstation changes can still ask for an Administrator password, which then holds for five minutes. Lock console and Switch operator forget the token. Locking or switching never stops playback or output; Blackout and Output OFF always work. Signing in no longer blacks out.
