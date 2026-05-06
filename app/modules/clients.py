from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from flask_login import login_required, current_user
from app import get_db
from app.modules.utils import gestionnaire_requis

clients_bp = Blueprint('clients', __name__)


def check_verrou():
    if session.get('verrouille'):
        return redirect(url_for('auth.deverrouiller'))
    return None


@clients_bp.route('/')
@login_required
def index():
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    search = request.args.get('q', '').strip()
    conn = get_db()
    try:
        with conn.cursor() as c:
            if search:
                c.execute('''
                    SELECT cl.*,
                    COUNT(cm.id) as nb_commandes,
                    COALESCE(SUM(cm.montant_total),0) as total_ca
                    FROM clients cl
                    LEFT JOIN commandes cm ON cm.client_id=cl.id
                    WHERE cl.tenant_id=%s
                    AND (cl.nom LIKE %s OR cl.prenom LIKE %s
                    OR cl.telephone LIKE %s)
                    GROUP BY cl.id
                    ORDER BY cl.nom ASC
                ''', (tid, f'%{search}%', f'%{search}%', f'%{search}%'))
            else:
                c.execute('''
                    SELECT cl.*,
                    COUNT(cm.id) as nb_commandes,
                    COALESCE(SUM(cm.montant_total),0) as total_ca
                    FROM clients cl
                    LEFT JOIN commandes cm ON cm.client_id=cl.id
                    WHERE cl.tenant_id=%s
                    GROUP BY cl.id
                    ORDER BY cl.nom ASC
                ''', (tid,))
            clients = c.fetchall()
            c.execute('SELECT COUNT(*) as t FROM clients WHERE tenant_id=%s', (tid,))
            total = c.fetchone()['t']
    finally:
        conn.close()
    return render_template('clients/index.html',
        clients=clients, total=total, search=search)


@clients_bp.route('/creer', methods=['GET', 'POST'])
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
                    INSERT INTO clients (
                        tenant_id, nom, prenom, telephone,
                        telephone2, email, quartier, ville, notes
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ''', (
                    tid,
                    request.form.get('nom','').strip().upper(),
                    request.form.get('prenom','').strip().title(),
                    request.form.get('telephone','').strip(),
                    request.form.get('telephone2','').strip(),
                    request.form.get('email','').strip(),
                    request.form.get('quartier','').strip(),
                    request.form.get('ville','').strip(),
                    request.form.get('notes','').strip()
                ))
            conn.commit()
            flash('Client créé avec succès !', 'success')
            return redirect(url_for('clients.index'))
        except Exception as e:
            flash(f'Erreur : {str(e)}', 'danger')
        finally:
            conn.close()
    return render_template('clients/creer.html')


@clients_bp.route('/<int:id>')
@login_required
def detail(id):
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('''
                SELECT * FROM clients
                WHERE id=%s AND tenant_id=%s
            ''', (id, tid))
            client = c.fetchone()
            if not client:
                flash('Client introuvable.', 'danger')
                return redirect(url_for('clients.index'))
            c.execute('''
                SELECT cm.*, e.type_evenement, e.date_evenement
                FROM commandes cm
                LEFT JOIN evenements e ON cm.evenement_id=e.id
                WHERE cm.client_id=%s AND cm.tenant_id=%s
                ORDER BY cm.date_creation DESC
            ''', (id, tid))
            commandes = c.fetchall()
            c.execute('''
                SELECT COALESCE(SUM(montant_total),0) as ca_total,
                COALESCE(SUM(montant_restant),0) as impaye_total,
                COUNT(*) as nb_commandes
                FROM commandes
                WHERE client_id=%s AND tenant_id=%s
            ''', (id, tid))
            stats = c.fetchone()
    finally:
        conn.close()
    return render_template('clients/detail.html',
        client=client, commandes=commandes, stats=stats)


@clients_bp.route('/<int:id>/modifier', methods=['GET', 'POST'])
@login_required
def modifier(id):
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('SELECT * FROM clients WHERE id=%s AND tenant_id=%s', (id, tid))
            client = c.fetchone()
            if not client:
                flash('Client introuvable.', 'danger')
                return redirect(url_for('clients.index'))
            if request.method == 'POST':
                c.execute('''
                    UPDATE clients SET
                    nom=%s, prenom=%s, telephone=%s,
                    telephone2=%s, email=%s, quartier=%s,
                    ville=%s, notes=%s
                    WHERE id=%s AND tenant_id=%s
                ''', (
                    request.form.get('nom','').strip().upper(),
                    request.form.get('prenom','').strip().title(),
                    request.form.get('telephone','').strip(),
                    request.form.get('telephone2','').strip(),
                    request.form.get('email','').strip(),
                    request.form.get('quartier','').strip(),
                    request.form.get('ville','').strip(),
                    request.form.get('notes','').strip(),
                    id, tid
                ))
                conn.commit()
                flash('Client modifié avec succès !', 'success')
                return redirect(url_for('clients.detail', id=id))
    finally:
        conn.close()
    return render_template('clients/modifier.html', client=client)


@clients_bp.route('/<int:id>/supprimer', methods=['POST'])
@login_required
def supprimer(id):
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('''
                SELECT COUNT(*) as t FROM commandes
                WHERE client_id=%s AND tenant_id=%s
            ''', (id, tid))
            nb = c.fetchone()['t']
            if nb > 0:
                flash('Impossible de supprimer un client ayant des commandes.', 'danger')
                return redirect(url_for('clients.detail', id=id))
            c.execute('DELETE FROM clients WHERE id=%s AND tenant_id=%s', (id, tid))
        conn.commit()
        flash('Client supprimé.', 'success')
    finally:
        conn.close()
    return redirect(url_for('clients.index'))
