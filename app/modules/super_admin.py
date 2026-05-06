from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from app import get_db
from app.modules.utils import super_admin_requis, hash_password
import json
from datetime import date

super_admin_bp = Blueprint('super_admin', __name__)

@super_admin_bp.route('/')
@super_admin_requis
def index():
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('''
                SELECT t.*,
                a.statut as statut_abo, a.date_fin,
                a.date_debut, a.montant as montant_abo,
                COUNT(DISTINCT u.id) as nb_users,
                COUNT(DISTINCT cm.id) as nb_commandes,
                COALESCE(SUM(cm.montant_total),0) as ca_total
                FROM tenants t
                LEFT JOIN abonnements a ON a.tenant_id=t.id
                LEFT JOIN users u ON u.tenant_id=t.id
                LEFT JOIN commandes cm ON cm.tenant_id=t.id
                GROUP BY t.id, a.id
                ORDER BY t.date_inscription DESC
            ''')
            entreprises = c.fetchall()

            c.execute('SELECT COUNT(*) as t FROM tenants')
            total_entreprises = c.fetchone()['t']

            c.execute('''
                SELECT COUNT(*) as t FROM abonnements
                WHERE statut="actif" AND date_fin >= CURDATE()
            ''')
            total_actifs = c.fetchone()['t']

            c.execute('''
                SELECT COUNT(*) as t FROM abonnements
                WHERE statut="expire" OR date_fin < CURDATE()
            ''')
            total_expires = c.fetchone()['t']

            c.execute('SELECT COALESCE(SUM(montant),0) as t FROM abonnements WHERE statut="actif"')
            revenus_abo = int(c.fetchone()['t'])

            c.execute('''
                SELECT t.nom_entreprise, t.email, t.telephone,
                a.date_fin, a.statut as statut_abo
                FROM tenants t
                LEFT JOIN abonnements a ON a.tenant_id=t.id
                WHERE a.date_fin BETWEEN CURDATE()
                AND DATE_ADD(CURDATE(), INTERVAL 30 DAY)
                AND a.statut="actif"
                ORDER BY a.date_fin ASC
            ''')
            expirations_proches = c.fetchall()

            c.execute('''
                SELECT DATE_FORMAT(date_inscription,'%%b %%Y') as mois,
                DATE_FORMAT(date_inscription,'%%Y-%%m') as mois_key,
                COUNT(*) as nb
                FROM tenants
                GROUP BY mois_key, mois
                ORDER BY mois_key DESC LIMIT 6
            ''')
            evo_inscriptions = c.fetchall()

    finally:
        conn.close()

    evo_labels = [r['mois'] for r in reversed(list(evo_inscriptions))]
    evo_values = [r['nb'] for r in reversed(list(evo_inscriptions))]

    return render_template('super_admin/index.html',
        entreprises=entreprises,
        total_entreprises=total_entreprises,
        total_actifs=total_actifs,
        total_expires=total_expires,
        revenus_abo=revenus_abo,
        expirations_proches=expirations_proches,
        evo_labels=json.dumps(evo_labels),
        evo_values=json.dumps(evo_values),
        today=date.today().strftime('%d/%m/%Y')
    )


@super_admin_bp.route('/entreprise/<int:id>')
@super_admin_requis
def detail_entreprise(id):
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('SELECT * FROM tenants WHERE id=%s', (id,))
            entreprise = c.fetchone()
            c.execute('SELECT * FROM abonnements WHERE tenant_id=%s ORDER BY date_fin DESC', (id,))
            abonnements = c.fetchall()
            c.execute('SELECT * FROM users WHERE tenant_id=%s ORDER BY role, nom', (id,))
            utilisateurs = c.fetchall()
            c.execute('''
                SELECT COUNT(*) as nb_commandes,
                COALESCE(SUM(montant_total),0) as ca_total
                FROM commandes WHERE tenant_id=%s
            ''', (id,))
            stats = c.fetchone()
    finally:
        conn.close()
    return render_template('super_admin/detail_entreprise.html',
        entreprise=entreprise, abonnements=abonnements,
        utilisateurs=utilisateurs, stats=stats)


@super_admin_bp.route('/entreprise/<int:id>/toggle', methods=['POST'])
@super_admin_requis
def toggle_entreprise(id):
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('SELECT actif FROM tenants WHERE id=%s', (id,))
            t = c.fetchone()
            nouveau = 0 if t['actif'] else 1
            c.execute('UPDATE tenants SET actif=%s WHERE id=%s', (nouveau, id))
            c.execute('''
                INSERT INTO super_admin_logs (action, details, tenant_id)
                VALUES (%s,%s,%s)
            ''', (
                'toggle_entreprise',
                f"Entreprise {'activée' if nouveau else 'suspendue'}",
                id
            ))
        conn.commit()
        flash(f"Entreprise {'activée' if nouveau else 'suspendue'} !", 'success')
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    return redirect(url_for('super_admin.detail_entreprise', id=id))


@super_admin_bp.route('/entreprise/<int:id>/abonnement', methods=['POST'])
@super_admin_requis
def renouveler_abonnement(id):
    conn = get_db()
    try:
        with conn.cursor() as c:
            date_debut = request.form.get('date_debut')
            date_fin = request.form.get('date_fin')
            montant = int(request.form.get('montant', 100000))
            c.execute('''
                UPDATE abonnements SET statut='expire'
                WHERE tenant_id=%s AND statut='actif'
            ''', (id,))
            c.execute('''
                INSERT INTO abonnements (
                    tenant_id, date_debut, date_fin,
                    montant, statut, date_paiement
                ) VALUES (%s,%s,%s,%s,'actif',NOW())
            ''', (id, date_debut, date_fin, montant))
            c.execute('''
                INSERT INTO super_admin_logs (action, details, tenant_id)
                VALUES ('renouvellement_abo',%s,%s)
            ''', (f'Abonnement renouvelé jusqu au {date_fin}', id))
        conn.commit()
        flash('Abonnement renouvelé avec succès !', 'success')
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    return redirect(url_for('super_admin.detail_entreprise', id=id))


@super_admin_bp.route('/entreprise/<int:id>/reset-mdp', methods=['POST'])
@super_admin_requis
def reset_mdp_patron(id):
    conn = get_db()
    try:
        nouveau_mdp = request.form.get('nouveau_mot_de_passe','')
        with conn.cursor() as c:
            c.execute('''
                UPDATE users SET mot_de_passe=%s
                WHERE tenant_id=%s AND role='patron'
            ''', (hash_password(nouveau_mdp), id))
            c.execute('''
                INSERT INTO super_admin_logs (action, details, tenant_id)
                VALUES ('reset_mdp_patron','Mot de passe patron réinitialisé',%s)
            ''', (id,))
        conn.commit()
        flash('Mot de passe réinitialisé !', 'success')
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    return redirect(url_for('super_admin.detail_entreprise', id=id))


@super_admin_bp.route('/logout')
def logout():
    session.pop('super_admin', None)
    return redirect(url_for('auth.login'))
