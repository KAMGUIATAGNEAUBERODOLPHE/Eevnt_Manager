from flask_login import UserMixin
from app import get_db


class User(UserMixin):
    def __init__(self, id, tenant_id, nom, prenom, email,
                 role, actif):
        self.id        = id
        self.tenant_id = tenant_id
        self.nom       = nom
        self.prenom    = prenom
        self.email     = email
        self.role      = role
        self.actif     = actif

    # ── Flask-Login exige cette méthode ──
    def get_id(self):
        return str(self.id)

    @property
    def est_patron(self):
        return self.role == 'patron'

    @property
    def est_gestionnaire(self):
        return self.role == 'gestionnaire'

    @property
    def est_magasinier(self):
        return self.role == 'magasinier'

    @property
    def nom_complet(self):
        return f"{self.prenom} {self.nom}"

    @staticmethod
    def get_by_id(user_id):
        """Charge un utilisateur depuis la DB par son ID."""
        try:
            conn = get_db()
            with conn.cursor() as cursor:
                cursor.execute(
                    'SELECT * FROM users WHERE id = %s AND actif = 1',
                    (user_id,)
                )
                row = cursor.fetchone()
            conn.close()
            if row:
                return User(
                    id        = row['id'],
                    tenant_id = row['tenant_id'],
                    nom       = row['nom'],
                    prenom    = row['prenom'],
                    email     = row['email'],
                    role      = row['role'],
                    actif     = row['actif']
                )
            return None
        except Exception:
            return None

    @staticmethod
    def get_by_email(email):
        """Charge un utilisateur depuis la DB par son email."""
        try:
            conn = get_db()
            with conn.cursor() as cursor:
                cursor.execute(
                    'SELECT * FROM users WHERE email = %s AND actif = 1',
                    (email,)
                )
                row = cursor.fetchone()
            conn.close()
            if row:
                return User(
                    id        = row['id'],
                    tenant_id = row['tenant_id'],
                    nom       = row['nom'],
                    prenom    = row['prenom'],
                    email     = row['email'],
                    role      = row['role'],
                    actif     = row['actif']
                )
            return None
        except Exception:
            return None
