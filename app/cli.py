"""Notfall am Server: python -m app.cli reset-login

Löscht Passkeys, Code und Sitzungen. Danach richtet man die Anmeldung mit dem Einrichtungscode neu ein.
Die Vermögensdaten bleiben erhalten, die Verbindung zu Trade Republic wird getrennt.

Emergency reset on the server. Deletes passkeys, code and sessions, then you set up the sign-in again with the setup code.
Your financial data stays, the connection to Trade Republic is removed.
"""
import sys

from . import db

if sys.argv[1:] != ["reset-login"]:
    sys.exit(__doc__)
db.init()
with db.tx():
    for table in ("passkeys", "sessions", "recovery"):
        db.q(f"DELETE FROM {table}")
    for key in ("ready", "totp", "totp_last", "tr_session"):
        db.delete(key)
    db.q("UPDATE accounts SET status='file', message=NULL WHERE id='tr'")
print("Anmeldung zurückgesetzt. Sign-in reset.")
