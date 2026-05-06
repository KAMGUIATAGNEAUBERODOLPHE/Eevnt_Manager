from flask import Blueprint, render_template, request, redirect, url_for, flash, session, make_response
from flask_login import login_required, current_user
from app import get_db
from app.modules.utils import generer_numero_facture
from datetime import date
import os

facturation_bp = Blueprint('facturation', __name__)

def check_verrou():
    if session.get('verrouille'):
        return redirect(url_for('auth.deverrouiller'))
    return None

@facturation_bp.route('/commande/<int:commande_id>/generer', methods=['POST'])
@login_required
def generer_facture(commande_id):
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('''
                SELECT cm.*, cl.nom as client_nom, cl.prenom as client_prenom,
                cl.telephone as client_tel, cl.email as client_email,
                cl.quartier as client_quartier, cl.ville as client_ville,
                e.type_evenement, e.date_evenement, e.lieu, e.ville as ville_ev,
                e.heure_debut, e.nombre_invites
                FROM commandes cm
                JOIN clients cl ON cm.client_id=cl.id
                LEFT JOIN evenements e ON cm.evenement_id=e.id
                WHERE cm.id=%s AND cm.tenant_id=%s
            ''', (commande_id, tid))
            commande = c.fetchone()
            if not commande:
                flash('Commande introuvable.', 'danger')
                return redirect(url_for('commandes.index'))
            c.execute('''
                SELECT cl.*, a.nom as article_nom FROM commande_lignes cl
                LEFT JOIN variantes v ON cl.variante_id=v.id
                LEFT JOIN articles a ON v.article_id=a.id
                WHERE cl.commande_id=%s
            ''', (commande_id,))
            lignes = c.fetchall()
            c.execute('SELECT * FROM paiements WHERE commande_id=%s ORDER BY date_paiement', (commande_id,))
            paiements = c.fetchall()
            c.execute('SELECT * FROM cautions WHERE commande_id=%s', (commande_id,))
            caution = c.fetchone()
            c.execute('SELECT * FROM tenants WHERE id=%s', (tid,))
            entreprise = c.fetchone()
            type_facture = request.form.get('type_facture', 'facture')
            numero = generer_numero_facture(tid)
            c.execute('''
                INSERT INTO factures (commande_id, numero_facture, type_facture, montant_total)
                VALUES (%s,%s,%s,%s)
            ''', (commande_id, numero, type_facture, commande['montant_total']))
        conn.commit()
    finally:
        conn.close()

    html = render_template('facturation/facture_pdf.html',
        commande=commande, lignes=lignes,
        paiements=paiements, caution=caution,
        entreprise=entreprise, numero=numero,
        type_facture=type_facture,
        date_generation=date.today().strftime('%d/%m/%Y')
    )
    try:
        from weasyprint import HTML
        pdf = HTML(string=html).write_pdf()
        response = make_response(pdf)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'inline; filename="{numero}.pdf"'
        return response
    except Exception as e:
        flash(f'Erreur PDF : {str(e)}', 'danger')
        return redirect(url_for('commandes.detail', id=commande_id))


@facturation_bp.route('/liste')
@login_required
def liste():
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('''
                SELECT f.*, cm.numero_commande,
                cl.nom as client_nom, cl.prenom as client_prenom
                FROM factures f
                JOIN commandes cm ON f.commande_id=cm.id
                JOIN clients cl ON cm.client_id=cl.id
                WHERE cm.tenant_id=%s
                ORDER BY f.date_generation DESC
            ''', (tid,))
            factures = c.fetchall()
    finally:
        conn.close()
    return render_template('facturation/liste.html', factures=factures)
