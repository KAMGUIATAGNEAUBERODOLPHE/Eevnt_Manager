from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from flask_login import login_required, current_user
from app import get_db

partenaires_bp = Blueprint('partenaires', __name__)

def check_verrou():
    if session.get('verrouille'):
        return redirect(url_for('auth.deverrouiller'))
    return None

@partenaires_bp.route('/')
@login_required
def index():
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('''
                SELECT p.*,
                COUNT(DISTINCT pe.id) as nb_emprunts,
                COALESCE(SUM(pe.montant_total),0) as total_emprunte,
                COALESCE(SUM(pe.montant_total),0) -
                COALESCE((SELECT SUM(pp.montant)
                    FROM partenaire_paiements pp
                    JOIN partenaire_emprunts pe2 ON pp.emprunt_id=pe2.id
                    WHERE pe2.partenaire_id=p.id),0) as solde_du
                FROM partenaires p
                LEFT JOIN partenaire_emprunts pe ON pe.partenaire_id=p.id
                WHERE p.tenant_id=%s
                GROUP BY p.id ORDER BY p.nom_entreprise ASC
            ''', (tid,))
            partenaires = c.fetchall()
            c.execute('''
                SELECT COALESCE(SUM(pe.montant_total),0) -
                COALESCE(SUM(pp.montant),0) as total_du
                FROM partenaire_emprunts pe
                LEFT JOIN partenaire_paiements pp ON pp.emprunt_id=pe.id
                WHERE pe.tenant_id=%s
            ''', (tid,))
            total_du = c.fetchone()['total_du'] or 0
    finally:
        conn.close()
    return render_template('partenaires/index.html',
        partenaires=partenaires, total_du=int(total_du))


@partenaires_bp.route('/creer', methods=['GET','POST'])
@login_required
def creer():
    verrou = check_verrou()
    if verrou: return verrou
    if request.method == 'POST':
        tid = current_user.tenant_id
        conn = get_db()
        try:
            with conn.cursor() as c:
                c.execute('''
                    INSERT INTO partenaires (
                        tenant_id, nom_entreprise, nom_contact,
                        telephone, email, adresse, notes
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s)
                ''', (
                    tid,
                    request.form.get('nom_entreprise','').strip(),
                    request.form.get('nom_contact','').strip(),
                    request.form.get('telephone','').strip(),
                    request.form.get('email','').strip(),
                    request.form.get('adresse','').strip(),
                    request.form.get('notes','').strip()
                ))
            conn.commit()
            flash('Partenaire créé !', 'success')
            return redirect(url_for('partenaires.index'))
        except Exception as e:
            flash(f'Erreur : {str(e)}', 'danger')
        finally:
            conn.close()
    return render_template('partenaires/creer.html')


@partenaires_bp.route('/<int:id>')
@login_required
def detail(id):
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('SELECT * FROM partenaires WHERE id=%s AND tenant_id=%s', (id, tid))
            partenaire = c.fetchone()
            if not partenaire:
                flash('Partenaire introuvable.', 'danger')
                return redirect(url_for('partenaires.index'))
            c.execute('''
                SELECT pe.*,
                COALESCE((SELECT SUM(pp.montant)
                    FROM partenaire_paiements pp
                    WHERE pp.emprunt_id=pe.id),0) as total_paye,
                pe.montant_total - COALESCE((SELECT SUM(pp.montant)
                    FROM partenaire_paiements pp
                    WHERE pp.emprunt_id=pe.id),0) as solde_restant
                FROM partenaire_emprunts pe
                WHERE pe.partenaire_id=%s AND pe.tenant_id=%s
                ORDER BY pe.date_emprunt DESC
            ''', (id, tid))
            emprunts = c.fetchall()
            c.execute('''
                SELECT COALESCE(SUM(pe.montant_total),0) as total,
                COALESCE(SUM(pe.montant_total),0) -
                COALESCE((SELECT SUM(pp.montant)
                    FROM partenaire_paiements pp
                    JOIN partenaire_emprunts pe2 ON pp.emprunt_id=pe2.id
                    WHERE pe2.partenaire_id=%s),0) as solde_du
                FROM partenaire_emprunts pe WHERE pe.partenaire_id=%s
            ''', (id, id))
            stats = c.fetchone()
    finally:
        conn.close()
    return render_template('partenaires/detail.html',
        partenaire=partenaire, emprunts=emprunts, stats=stats)


@partenaires_bp.route('/<int:id>/modifier', methods=['GET','POST'])
@login_required
def modifier(id):
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('SELECT * FROM partenaires WHERE id=%s AND tenant_id=%s', (id, tid))
            partenaire = c.fetchone()
        if request.method == 'POST':
            with conn.cursor() as c:
                c.execute('''
                    UPDATE partenaires SET nom_entreprise=%s, nom_contact=%s,
                    telephone=%s, email=%s, adresse=%s, notes=%s
                    WHERE id=%s AND tenant_id=%s
                ''', (
                    request.form.get('nom_entreprise','').strip(),
                    request.form.get('nom_contact','').strip(),
                    request.form.get('telephone','').strip(),
                    request.form.get('email','').strip(),
                    request.form.get('adresse','').strip(),
                    request.form.get('notes','').strip(),
                    id, tid
                ))
            conn.commit()
            flash('Partenaire modifié !', 'success')
            return redirect(url_for('partenaires.detail', id=id))
    finally:
        conn.close()
    return render_template('partenaires/modifier.html', partenaire=partenaire)


@partenaires_bp.route('/emprunt/creer', methods=['GET','POST'])
@login_required
def creer_emprunt():
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('SELECT * FROM partenaires WHERE tenant_id=%s ORDER BY nom_entreprise', (tid,))
            partenaires = c.fetchall()
            c.execute('''SELECT cm.id, cm.numero_commande FROM commandes cm
                WHERE cm.tenant_id=%s AND cm.statut NOT IN ("annule","solde")
                ORDER BY cm.date_creation DESC''', (tid,))
            commandes = c.fetchall()
        if request.method == 'POST':
            qte = int(request.form.get('quantite', 0))
            pu = int(request.form.get('prix_unitaire', 0))
            with conn.cursor() as c:
                c.execute('''
                    INSERT INTO partenaire_emprunts (
                        tenant_id, partenaire_id, commande_id,
                        designation, quantite, prix_unitaire,
                        montant_total, statut
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,'en_cours')
                ''', (
                    tid,
                    request.form.get('partenaire_id'),
                    request.form.get('commande_id') or None,
                    request.form.get('designation','').strip(),
                    qte, pu, qte * pu
                ))
            conn.commit()
            flash('Emprunt enregistré !', 'success')
            return redirect(url_for('partenaires.index'))
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    return render_template('partenaires/creer_emprunt.html',
        partenaires=partenaires, commandes=commandes)


@partenaires_bp.route('/emprunt/<int:id>/payer', methods=['POST'])
@login_required
def payer_emprunt(id):
    conn = get_db()
    try:
        with conn.cursor() as c:
            montant = int(request.form.get('montant', 0))
            c.execute('''
                INSERT INTO partenaire_paiements (emprunt_id, montant, notes)
                VALUES (%s,%s,%s)
            ''', (id, montant, request.form.get('notes','').strip()))
            c.execute('''
                SELECT pe.partenaire_id, pe.montant_total,
                COALESCE(SUM(pp.montant),0) as total_paye
                FROM partenaire_emprunts pe
                LEFT JOIN partenaire_paiements pp ON pp.emprunt_id=pe.id
                WHERE pe.id=%s GROUP BY pe.id
            ''', (id,))
            emprunt = c.fetchone()
            if emprunt and (emprunt['total_paye'] + montant) >= emprunt['montant_total']:
                c.execute("UPDATE partenaire_emprunts SET statut='retourne' WHERE id=%s", (id,))
            partenaire_id = emprunt['partenaire_id']
        conn.commit()
        flash('Paiement enregistré !', 'success')
        return redirect(url_for('partenaires.detail', id=partenaire_id))
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
        return redirect(url_for('partenaires.index'))
    finally:
        conn.close()
