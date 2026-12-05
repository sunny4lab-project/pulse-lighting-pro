# Local operator accounts

From Network Center, open **Local operator accounts**. On first use, enter **add user** and create an Administrator. Use **sign in** to switch accounts and **lock** to end the session. Accounts are stored per operating-system profile. Passwords use independently salted PBKDF2-HMAC-SHA256. The local SQLite file records sign-ins, lock events and audited command decisions.

Administrators can add accounts. Lighting Engineers and Administrators can change the fixture patch and connect the isolated dimmer bench. Operators can play and program approved looks. Trainees can use the simulation-only playback paths. An unsigned-in session cannot release blackout. Emergency blackout remains available.

Sessions time out after 15 minutes without an audited command. A bench session drops to its existing shutdown procedure on lock or expiry. Review this privilege separation before using the app with untrusted users on the same OS account. The file is writable by the OS user, and the app has no independent account recovery, credential rotation, or comprehensive enforcement on all legacy preview gestures.
