from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from flask_login import login_required, current_user
from app import get_db

livraisons_bp = Blueprint('livraisons', __name__)

def check_verrou():
    if session.get('verrouille'):
        return redirect(url_for('auth.deverrouiller'))
    return None

@livraisons_bp.route('/')
@login_required
def index():
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('''
                SELECT l.*, cm.numero_commande, cm.montant_total,
                cl.nom as client_nom, cl.prenom as client_prenom,
                cl.telephone as client_tel,
                e.type_evenement, e.date_evenement, e.lieu,
                eq.nom as equipe_nom
                FROM livraisons l
                JOIN commandes cm ON l.commande_id=cm.id
                JOIN clients cl ON cm.client_id=cl.id
                LEFT JOIN evenements e ON cm.evenement_id=e.id
                LEFT JOIN equipes eq ON l.equipe_id=eq.id
                WHERE cm.tenant_id=%s
                ORDER BY l.date_livraison DESC
            ''', (tid,))
            livraisons = c.fetchall()
            c.execute('SELECT * FROM equipes WHERE tenant_id=%s AND actif=1', (tid,))
            equipes = c.fetchall()
    finally:
        conn.close()
    return render_template('livraisons/index.html',
        livraisons=livraisons, equipes=equipes)


@livraisons_bp.route('/creer', methods=['GET','POST'])
@login_required
def creer():
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    commandes = []
    equipes = []
    try:
        with conn.cursor() as c:
            c.execute('''
                SELECT cm.id, cm.numero_commande,
                cl.nom as client_nom, cl.prenom as client_prenom,
                e.type_evenement, e.date_evenement
                FROM commandes cm
                JOIN clients cl ON cm.client_id=cl.id
                LEFT JOIN evenements e ON cm.evenement_id=e.id
                WHERE cm.tenant_id=%s
                AND cm.statut IN ('confirme','en_preparation')
                ORDER BY cm.date_creation DESC
            ''', (tid,))
            commandes = c.fetchall()
            c.execute('SELECT * FROM equipes WHERE tenant_id=%s AND actif=1', (tid,))
            equipes = c.fetchall()

        if request.method == 'POST':
            with conn.cursor() as c:
                c.execute('''
                    INSERT INTO livraisons (
                        commande_id, equipe_id, adresse_livraison,
                        date_livraison, date_retour_prevu, statut, notes
                    ) VALUES (%s,%s,%s,%s,%s,'planifie',%s)
                ''', (
                    request.form.get('commande_id'),
                    request.form.get('equipe_id') or None,
                    request.form.get('adresse_livraison','').strip(),
                    request.form.get('date_livraison'),
                    request.form.get('date_retour_prevu') or None,
                    request.form.get('notes','').strip()
                ))
                c.execute('''
                    UPDATE commandes SET statut='en_preparation'
                    WHERE id=%s AND tenant_id=%s
                ''', (request.form.get('commande_id'), tid))
            conn.commit()
            flash('Livraison planifiée !', 'success')
            return redirect(url_for('livraisons.index'))
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    return render_template('livraisons/creer.html',
        commandes=commandes, equipes=equipes)


@livraisons_bp.route('/<int:id>/statut', methods=['POST'])
@login_required
def changer_statut(id):
    tid = current_user.tenant_id
    nouveau = request.form.get('statut')
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('SELECT commande_id FROM livraisons WHERE id=%s', (id,))
            liv = c.fetchone()
            c.execute('UPDATE livraisons SET statut=%s WHERE id=%s', (nouveau, id))
            if nouveau == 'livre' and liv:
                c.execute('''UPDATE commandes SET statut='livre'
                    WHERE id=%s AND tenant_id=%s''', (liv['commande_id'], tid))
        conn.commit()
        flash('Statut mis à jour !', 'success')
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    return redirect(url_for('livraisons.index'))


@livraisons_bp.route('/equipes', methods=['GET','POST'])
@login_required
def equipes():
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    try:
        if request.method == 'POST':
            with conn.cursor() as c:
                c.execute('''
                    INSERT INTO equipes (tenant_id, nom, chef_equipe, telephone)
                    VALUES (%s,%s,%s,%s)
                ''', (tid,
                    request.form.get('nom','').strip(),
                    request.form.get('chef_equipe','').strip(),
                    request.form.get('telephone','').strip()
                ))
            conn.commit()
            flash('Équipe créée !', 'success')
            return redirect(url_for('livraisons.equipes'))
        with conn.cursor() as c:
            c.execute('SELECT * FROM equipes WHERE tenant_id=%s ORDER BY nom', (tid,))
            equipes = c.fetchall()
    finally:
        conn.close()
    return render_template('livraisons/equipes.html', equipes=equipes)


@livraisons_bp.route('/equipes/<int:id>/supprimer', methods=['POST'])
@login_required
def supprimer_equipe(id):
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('DELETE FROM equipes WHERE id=%s AND tenant_id=%s', (id, tid))
        conn.commit()
        flash('Équipe supprimée.', 'success')
    finally:
        conn.close()
    return redirect(url_for('livraisons.equipes'))
