import hashlib
import secrets
import string
from datetime import datetime
from functools import wraps
from flask import redirect, url_for, flash
from flask_login import current_user


# ── Hashage mot de passe ─────────────────────────────────────────────────────
def hash_password(password):
    """Hash un mot de passe avec SHA-256 + sel."""
    sel = secrets.token_hex(16)
    hashed = hashlib.sha256((password + sel).encode()).hexdigest()
    return f"{sel}:{hashed}"


def verifier_password(password, stored):
    """Vérifie un mot de passe contre son hash stocké."""
    try:
        sel, hashed = stored.split(':')
        return hashlib.sha256((password + sel).encode()).hexdigest() == hashed
    except Exception:
        return False


# ── Génération tokens ─────────────────────────────────────────────────────────
def generer_token(longueur=32):
    """Génère un token aléatoire sécurisé."""
    return secrets.token_urlsafe(longueur)


def generer_mot_de_passe(longueur=10):
    """Génère un mot de passe temporaire aléatoire."""
    caracteres = string.ascii_letters + string.digits
    return ''.join(secrets.choice(caracteres) for _ in range(longueur))


# ── Numérotation factures ─────────────────────────────────────────────────────
def generer_numero_facture(tenant_id):
    """Génère un numéro de facture unique par entreprise."""
    from app import get_db
    conn = get_db()
    with conn.cursor() as cursor:
        cursor.execute(
            'SELECT COUNT(*) as total FROM factures '
            'JOIN commandes  ON factures.commande_id = commandes.id '
            'WHERE commandes.tenant_id = %s',
            (tenant_id,)
        )
        total = cursor.fetchone()['total'] + 1
    conn.close()
    annee = datetime.now().year
    return f"FACT-{annee}-{tenant_id}-{str(total).zfill(4)}"


def generer_numero_commande(tenant_id):
    """Génère un numéro de commande unique par entreprise."""
    from app import get_db
    import time
    conn = get_db()
    with conn.cursor() as cursor:
        cursor.execute(
            'SELECT COUNT(*) as total FROM commandes WHERE tenant_id = %s',
            (tenant_id,)
        )
        total = cursor.fetchone()['total'] + 1
    conn.close()
    annee = datetime.now().year
    return f"CMD-{annee}-{tenant_id}-{str(total).zfill(4)}"


# ── Formatage ─────────────────────────────────────────────────────────────────
def formater_fcfa(montant):
    """Formate un montant en FCFA."""
    return f"{montant:,} FCFA".replace(',', ' ')


# ── Décorateurs de rôles ──────────────────────────────────────────────────────
def patron_requis(f):
    """Restreint l'accès aux patrons uniquement."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'patron':
            flash('Accès réservé au patron.', 'danger')
            return redirect(url_for('dashboard.index'))
        return f(*args, **kwargs)
    return decorated


def gestionnaire_requis(f):
    """Restreint l'accès aux patrons et gestionnaires."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or \
           current_user.role not in ('patron', 'gestionnaire'):
            flash('Accès non autorisé.', 'danger')
            return redirect(url_for('dashboard.index'))
        return f(*args, **kwargs)
    return decorated


def super_admin_requis(f):
    """Restreint l'accès au super admin."""
    @wraps(f)
    def decorated(*args, **kwargs):
        from flask import session
        if not session.get('super_admin'):
            flash('Accès réservé au super administrateur.', 'danger')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated


# ── Vérification abonnement ───────────────────────────────────────────────────
def verifier_abonnement(tenant_id):
    """Vérifie si l'abonnement d'une entreprise est actif."""
    from app import get_db
    conn = get_db()
    with conn.cursor() as cursor:
        cursor.execute('''
            SELECT * FROM abonnements
            WHERE tenant_id = %s AND statut = "actif"
            AND date_fin >= CURDATE()
            ORDER BY date_fin DESC LIMIT 1
        ''', (tenant_id,))
        abonnement = cursor.fetchone()
    conn.close()
    return abonnement is not None
