from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from flask_login import login_required, current_user
from app import get_db
import json
from datetime import date

comptabilite_bp = Blueprint('comptabilite', __name__)

def check_verrou():
    if session.get('verrouille'):
        return redirect(url_for('auth.deverrouiller'))
    return None

@comptabilite_bp.route('/')
@login_required
def index():
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    mois = int(request.args.get('mois', date.today().month))
    annee = int(request.args.get('annee', date.today().year))
    conn = get_db()
    try:
        with conn.cursor() as c:
            # ── Recettes du mois (paiements clients) ──
            c.execute('''
                SELECT COALESCE(SUM(montant),0) as total
                FROM paiements p
                JOIN commandes cm ON p.commande_id=cm.id
                WHERE cm.tenant_id=%s
                AND MONTH(p.date_paiement)=%s
                AND YEAR(p.date_paiement)=%s
            ''', (tid, mois, annee))
            recettes_clients = int(c.fetchone()['total'])

            # ── Paiements partenaires du mois ──
            c.execute('''
                SELECT COALESCE(SUM(pp.montant),0) as total
                FROM partenaire_paiements pp
                JOIN partenaire_emprunts pe ON pp.emprunt_id=pe.id
                WHERE pe.tenant_id=%s
                AND MONTH(pp.date_paiement)=%s
                AND YEAR(pp.date_paiement)=%s
            ''', (tid, mois, annee))
            depenses_partenaires = int(c.fetchone()['total'])

            # ── Dépenses manuelles du mois ──
            c.execute('''
                SELECT COALESCE(SUM(montant),0) as total
                FROM depenses
                WHERE tenant_id=%s AND mois=%s AND annee=%s
            ''', (tid, mois, annee))
            depenses_manuelles = int(c.fetchone()['total'])

            # ── Détail dépenses par catégorie ──
            c.execute('''
                SELECT categorie,
                COALESCE(SUM(montant),0) as total,
                COUNT(*) as nb
                FROM depenses
                WHERE tenant_id=%s AND mois=%s AND annee=%s
                GROUP BY categorie ORDER BY total DESC
            ''', (tid, mois, annee))
            depenses_par_cat = c.fetchall()

            # ── Liste dépenses du mois ──
            c.execute('''
                SELECT d.*, u.nom as user_nom
                FROM depenses d
                LEFT JOIN users u ON d.user_id=u.id
                WHERE d.tenant_id=%s AND d.mois=%s AND d.annee=%s
                ORDER BY d.date_depense DESC
            ''', (tid, mois, annee))
            depenses = c.fetchall()

            # ── Évolution 6 mois ──
            c.execute('''
                SELECT d.mois, d.annee,
                COALESCE(SUM(d.montant),0) as total_depenses
                FROM depenses d
                WHERE d.tenant_id=%s
                AND (d.annee=%s AND d.mois<=%s
                OR d.annee=%s AND d.mois>%s)
                GROUP BY d.annee, d.mois
                ORDER BY d.annee, d.mois
            ''', (tid, annee, mois, annee-1, mois))
            evo_depenses = c.fetchall()

            c.execute('''
                SELECT MONTH(p.date_paiement) as mois,
                YEAR(p.date_paiement) as annee,
                COALESCE(SUM(p.montant),0) as total_recettes
                FROM paiements p
                JOIN commandes cm ON p.commande_id=cm.id
                WHERE cm.tenant_id=%s
                AND (YEAR(p.date_paiement)=%s AND MONTH(p.date_paiement)<=%s
                OR YEAR(p.date_paiement)=%s AND MONTH(p.date_paiement)>%s)
                GROUP BY YEAR(p.date_paiement), MONTH(p.date_paiement)
                ORDER BY YEAR(p.date_paiement), MONTH(p.date_paiement)
            ''', (tid, annee, mois, annee-1, mois))
            evo_recettes = c.fetchall()

    finally:
        conn.close()

    total_depenses = depenses_manuelles + depenses_partenaires
    resultat = recettes_clients - total_depenses
    taux_rentabilite = round((resultat / recettes_clients * 100), 1) if recettes_clients > 0 else 0

    MOIS_NOMS = ['','Jan','Fév','Mar','Avr','Mai','Jun',
                 'Jul','Aoû','Sep','Oct','Nov','Déc']

    evo_labels = [f"{MOIS_NOMS[r['mois']]} {r['annee']}" for r in evo_recettes]
    evo_rec_values = [int(r['total_recettes']) for r in evo_recettes]
    evo_dep_values = []
    for r in evo_recettes:
        dep = next((d['total_depenses'] for d in evo_depenses
                   if d['mois']==r['mois'] and d['annee']==r['annee']), 0)
        evo_dep_values.append(int(dep))

    cat_labels = [r['categorie'].replace('_',' ').title() for r in depenses_par_cat]
    cat_values = [int(r['total']) for r in depenses_par_cat]

    mois_liste = [(m, MOIS_NOMS[m]) for m in range(1, 13)]
    annees_liste = list(range(date.today().year - 2, date.today().year + 2))

    return render_template('comptabilite/index.html',
        mois=mois, annee=annee,
        mois_nom=MOIS_NOMS[mois],
        recettes_clients=recettes_clients,
        depenses_manuelles=depenses_manuelles,
        depenses_partenaires=depenses_partenaires,
        total_depenses=total_depenses,
        resultat=resultat,
        taux_rentabilite=taux_rentabilite,
        depenses=depenses,
        depenses_par_cat=depenses_par_cat,
        mois_liste=mois_liste,
        annees_liste=annees_liste,
        evo_labels=json.dumps(evo_labels),
        evo_rec_values=json.dumps(evo_rec_values),
        evo_dep_values=json.dumps(evo_dep_values),
        cat_labels=json.dumps(cat_labels),
        cat_values=json.dumps(cat_values)
    )


@comptabilite_bp.route('/depense/ajouter', methods=['POST'])
@login_required
def ajouter_depense():
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    try:
        date_dep = request.form.get('date_depense')
        from datetime import datetime
        d = datetime.strptime(date_dep, '%Y-%m-%d')
        with conn.cursor() as c:
            c.execute('''
                INSERT INTO depenses (
                    tenant_id, categorie, description,
                    montant, date_depense, mois, annee, user_id
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
            ''', (
                tid,
                request.form.get('categorie'),
                request.form.get('description','').strip(),
                int(request.form.get('montant', 0)),
                date_dep, d.month, d.year,
                current_user.id
            ))
        conn.commit()
        flash('Dépense enregistrée !', 'success')
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    mois = request.form.get('mois_filtre', date.today().month)
    annee = request.form.get('annee_filtre', date.today().year)
    return redirect(url_for('comptabilite.index', mois=mois, annee=annee))


@comptabilite_bp.route('/depense/<int:id>/supprimer', methods=['POST'])
@login_required
def supprimer_depense(id):
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('SELECT mois, annee FROM depenses WHERE id=%s AND tenant_id=%s', (id, tid))
            dep = c.fetchone()
            c.execute('DELETE FROM depenses WHERE id=%s AND tenant_id=%s', (id, tid))
        conn.commit()
        flash('Dépense supprimée.', 'success')
        if dep:
            return redirect(url_for('comptabilite.index', mois=dep['mois'], annee=dep['annee']))
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    return redirect(url_for('comptabilite.index'))
