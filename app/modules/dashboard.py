from flask import Blueprint, render_template, session, redirect, url_for
from flask_login import login_required, current_user
from app import get_db
import json
from datetime import date

dashboard_bp = Blueprint('dashboard', __name__)


def check_verrou():
    if session.get('verrouille'):
        return redirect(url_for('auth.deverrouiller'))
    return None


@dashboard_bp.route('/')
@login_required
def index():
    verrou = check_verrou()
    if verrou: return verrou

    tid = current_user.tenant_id
    conn = get_db()

    try:
        with conn.cursor() as c:

            c.execute('SELECT COUNT(*) as t FROM commandes WHERE tenant_id=%s', (tid,))
            total_commandes = c.fetchone()['t']

            c.execute('SELECT COUNT(*) as t FROM commandes WHERE tenant_id=%s AND statut="devis"', (tid,))
            total_devis = c.fetchone()['t']

            c.execute('''SELECT COALESCE(SUM(montant_total),0) as ca FROM commandes
                WHERE tenant_id=%s AND MONTH(date_creation)=MONTH(CURDATE())
                AND YEAR(date_creation)=YEAR(CURDATE())''', (tid,))
            ca_mois = int(c.fetchone()['ca'])

            c.execute('''SELECT COALESCE(SUM(montant_total),0) as ca FROM commandes
                WHERE tenant_id=%s
                AND MONTH(date_creation)=MONTH(DATE_SUB(CURDATE(),INTERVAL 1 MONTH))
                AND YEAR(date_creation)=YEAR(DATE_SUB(CURDATE(),INTERVAL 1 MONTH))''', (tid,))
            ca_mois_prec = int(c.fetchone()['ca']) or 1

            c.execute('SELECT COUNT(*) as t FROM clients WHERE tenant_id=%s', (tid,))
            total_clients = c.fetchone()['t']

            c.execute('''SELECT COUNT(*) as t FROM clients WHERE tenant_id=%s
                AND MONTH(date_creation)=MONTH(CURDATE())''', (tid,))
            nouveaux_clients = c.fetchone()['t']

            c.execute('''SELECT COALESCE(SUM(montant_restant),0) as t FROM commandes
                WHERE tenant_id=%s AND montant_restant>0
                AND statut NOT IN ("annule","solde")''', (tid,))
            total_impaye = int(c.fetchone()['t'])

            c.execute('''SELECT COUNT(*) as t FROM commandes
                WHERE tenant_id=%s AND statut="livre"''', (tid,))
            en_cours = c.fetchone()['t']

            c.execute('''SELECT DATE_FORMAT(date_creation,'%%b %%Y') as mois,
                DATE_FORMAT(date_creation,'%%Y-%%m') as mois_key,
                COALESCE(SUM(montant_total),0) as ca
                FROM commandes WHERE tenant_id=%s
                AND date_creation>=DATE_SUB(CURDATE(),INTERVAL 6 MONTH)
                GROUP BY mois_key,mois ORDER BY mois_key ASC''', (tid,))
            evo_ca = c.fetchall()

            c.execute('''SELECT e.type_evenement,
                COALESCE(SUM(cm.montant_total),0) as ca
                FROM evenements e
                JOIN commandes cm ON cm.evenement_id=e.id
                WHERE e.tenant_id=%s
                GROUP BY e.type_evenement
                ORDER BY ca DESC LIMIT 6''', (tid,))
            par_type = c.fetchall()

            c.execute('''SELECT a.nom, SUM(cl.quantite) as total_loue
                FROM commande_lignes cl
                JOIN variantes v ON cl.variante_id=v.id
                JOIN articles a ON v.article_id=a.id
                JOIN commandes cm ON cl.commande_id=cm.id
                WHERE cm.tenant_id=%s
                GROUP BY a.nom ORDER BY total_loue DESC LIMIT 5''', (tid,))
            top_articles = c.fetchall()

            c.execute('''SELECT cm.*, cl.nom as client_nom, cl.prenom as client_prenom,
                e.type_evenement, e.date_evenement
                FROM commandes cm
                JOIN clients cl ON cm.client_id=cl.id
                LEFT JOIN evenements e ON cm.evenement_id=e.id
                WHERE cm.tenant_id=%s
                ORDER BY cm.date_creation DESC LIMIT 8''', (tid,))
            commandes_recentes = c.fetchall()

            c.execute('''SELECT a.nom, v.couleur, v.taille,
                s.quantite_disponible, s.seuil_alerte
                FROM stock s
                JOIN variantes v ON s.variante_id=v.id
                JOIN articles a ON v.article_id=a.id
                WHERE a.tenant_id=%s
                AND s.quantite_disponible<=s.seuil_alerte
                ORDER BY s.quantite_disponible ASC LIMIT 5''', (tid,))
            alertes_stock = c.fetchall()

            c.execute('''SELECT e.*, cl.nom as client_nom, cl.prenom as client_prenom,
                cm.numero_commande, cm.statut as statut_commande
                FROM evenements e
                JOIN clients cl ON e.client_id=cl.id
                LEFT JOIN commandes cm ON cm.evenement_id=e.id
                WHERE e.tenant_id=%s AND e.date_evenement>=CURDATE()
                ORDER BY e.date_evenement ASC LIMIT 5''', (tid,))
            evenements_avenir = c.fetchall()

            c.execute('''SELECT t.nom_entreprise, t.nom_patron,
                a.date_fin, a.statut as statut_abo
                FROM tenants t
                LEFT JOIN abonnements a ON a.tenant_id=t.id
                WHERE t.id=%s
                ORDER BY a.date_fin DESC LIMIT 1''', (tid,))
            entreprise = c.fetchone()

    finally:
        conn.close()

    tendance = round(((ca_mois - ca_mois_prec) / ca_mois_prec) * 100, 1) if ca_mois_prec > 0 else 0

    return render_template('dashboard/index.html',
        total_commandes=total_commandes,
        total_devis=total_devis,
        ca_mois=ca_mois,
        tendance=tendance,
        total_clients=total_clients,
        nouveaux_clients=nouveaux_clients,
        total_impaye=total_impaye,
        en_cours=en_cours,
        commandes_recentes=commandes_recentes,
        alertes_stock=alertes_stock,
        evenements_avenir=evenements_avenir,
        entreprise=entreprise,
        evo_labels=json.dumps([r['mois'] for r in evo_ca]),
        evo_values=json.dumps([int(r['ca']) for r in evo_ca]),
        type_labels=json.dumps([r['type_evenement'] for r in par_type]),
        type_values=json.dumps([int(r['ca']) for r in par_type]),
        art_labels=json.dumps([r['nom'] for r in top_articles]),
        art_values=json.dumps([int(r['total_loue']) for r in top_articles]),
        today=date.today().strftime('%A %d %B %Y')
    )
