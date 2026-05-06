from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from flask_login import login_required, current_user
from app import get_db

retours_bp = Blueprint('retours', __name__)

def check_verrou():
   if session.get('verrouille'):
       return redirect(url_for('auth.deverrouiller'))
   return None

@retours_bp.route('/')
@login_required
def index():
   verrou = check_verrou()
   if verrou: return verrou
   tid = current_user.tenant_id
   conn = get_db()
   try:
       with conn.cursor() as c:
           c.execute('''
               SELECT r.*, cm.numero_commande,
               cl.nom as client_nom, cl.prenom as client_prenom,
               u.nom as user_nom
               FROM retours r
               JOIN commandes cm ON r.commande_id=cm.id
               JOIN clients cl ON cm.client_id=cl.id
               LEFT JOIN users u ON r.user_id=u.id
               WHERE cm.tenant_id=%s
               ORDER BY r.date_retour DESC
           ''', (tid,))
           retours = c.fetchall()
           c.execute('''
               SELECT cm.id, cm.numero_commande,
               cl.nom as client_nom, cl.prenom as client_prenom,
               e.type_evenement, e.date_evenement
               FROM commandes cm
               JOIN clients cl ON cm.client_id=cl.id
               LEFT JOIN evenements e ON cm.evenement_id=e.id
               WHERE cm.tenant_id=%s AND cm.statut='livre'
               ORDER BY cm.date_creation DESC
           ''', (tid,))
           commandes_livrees = c.fetchall()
   finally:
       conn.close()
   return render_template('retours/index.html',
       retours=retours, commandes_livrees=commandes_livrees)


@retours_bp.route('/creer/<int:commande_id>', methods=['GET','POST'])
@login_required
def creer(commande_id):
   verrou = check_verrou()
   if verrou: return verrou
   tid = current_user.tenant_id
   conn = get_db()
   try:
       with conn.cursor() as c:
           c.execute('''
               SELECT cm.*, cl.nom as client_nom, cl.prenom as client_prenom
               FROM commandes cm
               JOIN clients cl ON cm.client_id=cl.id
               WHERE cm.id=%s AND cm.tenant_id=%s
           ''', (commande_id, tid))
           commande = c.fetchone()
           if not commande:
               flash('Commande introuvable.', 'danger')
               return redirect(url_for('retours.index'))
           c.execute('''
               SELECT cl.*, a.nom as article_nom, a.prix_caution
               FROM commande_lignes cl
               LEFT JOIN variantes v ON cl.variante_id=v.id
               LEFT JOIN articles a ON v.article_id=a.id
               WHERE cl.commande_id=%s
           ''', (commande_id,))
           lignes = c.fetchall()
           c.execute('SELECT * FROM cautions WHERE commande_id=%s', (commande_id,))
           caution = c.fetchone()

       if request.method == 'POST':
           qte_attendue = sum(l['quantite'] for l in lignes)
           qte_recue = int(request.form.get('quantite_recue', 0))
           qte_cassee = int(request.form.get('quantite_cassee', 0))
           qte_manquante = int(request.form.get('quantite_manquante', 0))
           montant_penalite = int(request.form.get('montant_penalite', 0))

           with conn.cursor() as c:
               c.execute('''
                   INSERT INTO retours (
                       commande_id, user_id, quantite_attendue,
                       quantite_recue, quantite_cassee,
                       quantite_manquante, montant_penalite, notes
                   ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
               ''', (
                   commande_id, current_user.id,
                   qte_attendue, qte_recue,
                   qte_cassee, qte_manquante,
                   montant_penalite,
                   request.form.get('notes','').strip()
               ))
               c.execute('''
                   UPDATE commandes SET statut='retourne'
                   WHERE id=%s AND tenant_id=%s
               ''', (commande_id, tid))

               for ligne in lignes:
                   if ligne['variante_id']:
                       c.execute('''
                           UPDATE stock SET
                           quantite_disponible=quantite_disponible+%s,
                           quantite_louee=GREATEST(0,quantite_louee-%s)
                           WHERE variante_id=%s
                       ''', (ligne['quantite'], ligne['quantite'],
                             ligne['variante_id']))
                       c.execute('''
                           INSERT INTO mouvements_stock
                           (variante_id, type_mouvement, quantite, motif, user_id)
                           VALUES (%s,'retour',%s,%s,%s)
                       ''', (ligne['variante_id'], ligne['quantite'],
                             f'Retour commande {commande["numero_commande"]}',
                             current_user.id))

               if caution and montant_penalite > 0:
                   new_statut = 'partiellement_rendue' if montant_penalite < caution['montant_verse'] else 'perdue'
                   montant_rembourse = max(0, caution['montant_verse'] - montant_penalite)
                   c.execute('''
                       UPDATE cautions SET
                       montant_deduction=%s, statut=%s,
                       montant_rembourse=%s
                       WHERE commande_id=%s
                   ''', (montant_penalite, new_statut, montant_rembourse, commande_id))
               elif caution:
                   c.execute('''
                       UPDATE cautions SET statut='rendue',
                       montant_rembourse=%s WHERE commande_id=%s
                   ''', (caution['montant_verse'], commande_id))

           conn.commit()
           flash('Retour enregistré avec succès !', 'success')
           return redirect(url_for('retours.index'))

   except Exception as e:
       flash(f'Erreur : {str(e)}', 'danger')
   finally:
       conn.close()
   return render_template('retours/creer.html',
       commande=commande, lignes=lignes, caution=caution)
