"""Notfall am Server: python -m app.cli reset-login

Löscht Passkeys, Code, Sitzungen und verbundene Apps. Danach richtet man die Anmeldung mit dem Einrichtungscode neu ein.
Die Vermögensdaten bleiben erhalten, die Verbindung zu Trade Republic wird getrennt.
Das betrifft nur den Besitzer. Er gibt anderen Nutzern in den Einstellungen einen neuen Link.

Emergency reset on the server. Deletes passkeys, code, sessions and connected apps, then you set up the sign-in again with the setup code.
Your financial data stays, the connection to Trade Republic is removed.
This only affects the owner, who can give other users a new link in the settings.
"""
import sys

from . import db

if sys.argv[1:] != ["reset-login"]:
    sys.exit(__doc__)
db.init()
with db.login.tx():
    for table in ("passkeys", "sessions", "recovery", *db.APP_TABLES):
        db.login.q(f"DELETE FROM {table} WHERE user=?", db.OWNER)
# Bei strenger Verschlüsselung schützt das Datenpasswort die Verbindung weiter.
if not db.strict(db.OWNER):
    with db.as_user(db.OWNER), db.tx():
        db.delete("tr_session")
        db.q("UPDATE accounts SET status='file', message=NULL WHERE id='tr'")
print("Anmeldung zurückgesetzt. Sign-in reset.")
