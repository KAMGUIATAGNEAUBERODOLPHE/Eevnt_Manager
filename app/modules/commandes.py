from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from flask_login import login_required, current_user
from app import get_db
from app.modules.utils import generer_numero_commande

commandes_bp = Blueprint('commandes', __name__)

def check_verrou():
    if session.get('verrouille'):
        return redirect(url_for('auth.deverrouiller'))
    return None

@commandes_bp.route('/')
@login_required
def index():
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    statut = request.args.get('statut', '')
    search = request.args.get('q', '').strip()
    conn = get_db()
    try:
        with conn.cursor() as c:
            where = 'WHERE cm.tenant_id=%s'
            params = [tid]
            if statut:
                where += ' AND cm.statut=%s'
                params.append(statut)
            if search:
                where += ' AND (cl.nom LIKE %s OR cl.prenom LIKE %s OR cm.numero_commande LIKE %s)'
                params += [f'%{search}%', f'%{search}%', f'%{search}%']
            c.execute(f'''
                SELECT cm.*, cl.nom as client_nom, cl.prenom as client_prenom,
                cl.telephone as client_tel, e.type_evenement, e.date_evenement
                FROM commandes cm
                JOIN clients cl ON cm.client_id=cl.id
                LEFT JOIN evenements e ON cm.evenement_id=e.id
                {where} ORDER BY cm.date_creation DESC
            ''', params)
            commandes = c.fetchall()
            c.execute('SELECT COUNT(*) as t FROM commandes WHERE tenant_id=%s', (tid,))
            total = c.fetchone()['t']

            nb_devis = nb_confirme = nb_en_preparation = 0
            nb_livre = nb_retourne = nb_solde = nb_annule = 0

            for s in ['devis','confirme','en_preparation','livre','retourne','solde','annule']:
                c.execute('SELECT COUNT(*) as t FROM commandes WHERE tenant_id=%s AND statut=%s', (tid, s))
                val = c.fetchone()['t']
                if s == 'devis': nb_devis = val
                elif s == 'confirme': nb_confirme = val
                elif s == 'en_preparation': nb_en_preparation = val
                elif s == 'livre': nb_livre = val
                elif s == 'retourne': nb_retourne = val
                elif s == 'solde': nb_solde = val
                elif s == 'annule': nb_annule = val
    finally:
        conn.close()
    return render_template('commandes/index.html',
        commandes=commandes, total=total, statut=statut, search=search,
        nb_devis=nb_devis, nb_confirme=nb_confirme,
        nb_en_preparation=nb_en_preparation, nb_livre=nb_livre,
        nb_retourne=nb_retourne, nb_solde=nb_solde, nb_annule=nb_annule)


@commandes_bp.route('/creer', methods=['GET','POST'])
@login_required
def creer():
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    client_id_pre = request.args.get('client_id')
    conn = get_db()
    clients = []
    articles = []
    variantes_par_article = {}
    try:
        with conn.cursor() as c:
            c.execute('SELECT * FROM clients WHERE tenant_id=%s ORDER BY nom', (tid,))
            clients = c.fetchall()
            c.execute('''
                SELECT a.*, cat.nom as categorie_nom FROM articles a
                JOIN categories cat ON a.categorie_id=cat.id
                WHERE a.tenant_id=%s AND a.actif=1 ORDER BY cat.nom, a.nom
            ''', (tid,))
            articles = c.fetchall()
            for art in articles:
                c.execute('''
                    SELECT v.*, s.quantite_disponible,
                    a.prix_location FROM variantes v
                    LEFT JOIN stock s ON s.variante_id=v.id
                    LEFT JOIN articles a ON v.article_id=a.id
                    WHERE v.article_id=%s
                ''', (art['id'],))
                variantes_par_article[str(art['id'])] = c.fetchall()

        if request.method == 'POST':
            client_id = request.form.get('client_id')
            date_debut = request.form.get('date_debut')
            date_fin = request.form.get('date_fin')
            heure_debut = request.form.get('heure_debut','').strip()

            from datetime import datetime
            d1 = datetime.strptime(date_debut, '%Y-%m-%d')
            d2 = datetime.strptime(date_fin, '%Y-%m-%d')
            nb_jours = max(1, (d2 - d1).days + 1)

            variante_ids = request.form.getlist('variante_id[]')
            quantites = request.form.getlist('quantite[]')
            prix_units = request.form.getlist('prix_unitaire[]')

            montant_total = sum(
                int(q) * int(p) * nb_jours
                for q, p in zip(quantites, prix_units) if q and p and int(q) > 0
            )

            if montant_total > 300000:
                montant_paye = int(request.form.get('acompte', 0) or 0)
            else:
                montant_paye = montant_total
            montant_restant = montant_total - montant_paye
            numero = generer_numero_commande(tid)

            with conn.cursor() as c:
                c.execute('''
                    INSERT INTO commandes (
                        tenant_id, client_id, numero_commande,
                        date_debut_location, date_fin_location, nombre_jours,
                        montant_total, montant_caution, montant_paye,
                        montant_restant, statut, notes, user_id
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'confirme',%s,%s)
                ''', (
                    tid, client_id, numero,
                    date_debut, date_fin, nb_jours,
                    montant_total, 0, montant_paye, montant_restant,
                    request.form.get('notes','').strip(),
                    current_user.id
                ))
                commande_id = c.lastrowid

                type_ev = request.form.get('type_evenement','').strip()
                if type_ev:
                    date_evenement = request.form.get('date_evenement','').strip() or date_debut
                    nombre_invites = request.form.get('nombre_invites','0').strip() or '0'
                    heure_val = heure_debut if heure_debut else None

                    c.execute('''
                        INSERT INTO evenements (
                            tenant_id, client_id, type_evenement,
                            date_evenement, heure_debut, lieu,
                            ville, nombre_invites
                        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                    ''', (
                        tid, client_id, type_ev,
                        date_evenement,
                        heure_val,
                        request.form.get('lieu_evenement','').strip(),
                        request.form.get('ville_evenement','').strip(),
                        int(nombre_invites)
                    ))
                    ev_id = c.lastrowid
                    c.execute('UPDATE commandes SET evenement_id=%s WHERE id=%s',
                              (ev_id, commande_id))

                caution_total = 0
                for vid, qte, pu in zip(variante_ids, quantites, prix_units):
                    if vid and qte and int(qte) > 0:
                        sous_total = int(qte) * int(pu) * nb_jours
                        c.execute('''
                            SELECT a.nom, a.prix_caution, v.couleur, v.taille
                            FROM variantes v
                            JOIN articles a ON v.article_id=a.id
                            WHERE v.id=%s
                        ''', (vid,))
                        info = c.fetchone()
                        designation = info['nom'] if info else 'Article'
                        if info and info['couleur']: designation += f" {info['couleur']}"
                        if info and info['taille']: designation += f" {info['taille']}"
                        caution_unite = info['prix_caution'] if info else 0
                        caution_total += caution_unite * int(qte)

                        c.execute('''
                            INSERT INTO commande_lignes (
                                commande_id, variante_id, designation,
                                quantite, prix_unitaire, nombre_jours, sous_total
                            ) VALUES (%s,%s,%s,%s,%s,%s,%s)
                        ''', (commande_id, vid, designation, qte, pu, nb_jours, sous_total))
                        c.execute('''
                            UPDATE stock SET
                            quantite_disponible=GREATEST(0,quantite_disponible-%s),
                            quantite_louee=quantite_louee+%s
                            WHERE variante_id=%s
                        ''', (qte, qte, vid))
                        c.execute('''
                            INSERT INTO mouvements_stock
                            (variante_id, type_mouvement, quantite, motif, user_id)
                            VALUES (%s,'sortie',%s,%s,%s)
                        ''', (vid, qte, f'Commande {numero}', current_user.id))

                if caution_total > 0:
                    c.execute('UPDATE commandes SET montant_caution=%s WHERE id=%s',
                              (caution_total, commande_id))
                    c.execute('''
                        INSERT INTO cautions (commande_id, montant_verse)
                        VALUES (%s,%s)
                    ''', (commande_id, caution_total))

                if montant_paye > 0:
                    c.execute('''
                        INSERT INTO paiements (commande_id, montant, user_id)
                        VALUES (%s,%s,%s)
                    ''', (commande_id, montant_paye, current_user.id))

            conn.commit()
            flash(f'Commande {numero} créée avec succès !', 'success')
            return redirect(url_for('commandes.detail', id=commande_id))

    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()

    return render_template('commandes/creer.html',
        clients=clients, articles=articles,
        variantes_par_article=variantes_par_article,
        client_id_pre=client_id_pre)


@commandes_bp.route('/<int:id>')
@login_required
def detail(id):
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('''
                SELECT cm.*, cl.nom as client_nom, cl.prenom as client_prenom,
                cl.telephone as client_tel, cl.email as client_email,
                e.type_evenement, e.date_evenement, e.lieu,
                e.ville as ville_ev, e.heure_debut, e.nombre_invites
                FROM commandes cm
                JOIN clients cl ON cm.client_id=cl.id
                LEFT JOIN evenements e ON cm.evenement_id=e.id
                WHERE cm.id=%s AND cm.tenant_id=%s
            ''', (id, tid))
            commande = c.fetchone()
            if not commande:
                flash('Commande introuvable.', 'danger')
                return redirect(url_for('commandes.index'))
            c.execute('''
                SELECT cl.*, a.nom as article_nom FROM commande_lignes cl
                LEFT JOIN variantes v ON cl.variante_id=v.id
                LEFT JOIN articles a ON v.article_id=a.id
                WHERE cl.commande_id=%s
            ''', (id,))
            lignes = c.fetchall()
            c.execute('SELECT * FROM paiements WHERE commande_id=%s ORDER BY date_paiement', (id,))
            paiements = c.fetchall()
            c.execute('SELECT * FROM cautions WHERE commande_id=%s', (id,))
            caution = c.fetchone()
    finally:
        conn.close()
    return render_template('commandes/detail.html',
        commande=commande, lignes=lignes,
        paiements=paiements, caution=caution)


@commandes_bp.route('/<int:id>/changer-statut', methods=['POST'])
@login_required
def changer_statut(id):
    tid = current_user.tenant_id
    nouveau_statut = request.form.get('statut')
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('UPDATE commandes SET statut=%s WHERE id=%s AND tenant_id=%s',
                      (nouveau_statut, id, tid))
        conn.commit()
        flash(f'Statut mis à jour : {nouveau_statut}', 'success')
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    return redirect(url_for('commandes.detail', id=id))


@commandes_bp.route('/<int:id>/paiement', methods=['POST'])
@login_required
def ajouter_paiement(id):
    tid = current_user.tenant_id
    conn = get_db()
    try:
        montant = int(request.form.get('montant', 0))
        with conn.cursor() as c:
            c.execute('''
                INSERT INTO paiements
                (commande_id, montant, type_paiement, notes, user_id)
                VALUES (%s,%s,%s,%s,%s)
            ''', (id, montant,
                request.form.get('type_paiement','especes'),
                request.form.get('notes','').strip(),
                current_user.id))
            c.execute('''
                UPDATE commandes SET
                montant_paye=montant_paye+%s,
                montant_restant=GREATEST(0,montant_restant-%s)
                WHERE id=%s AND tenant_id=%s
            ''', (montant, montant, id, tid))
            c.execute('SELECT montant_restant FROM commandes WHERE id=%s', (id,))
            restant = c.fetchone()['montant_restant']
            if restant == 0:
                c.execute("UPDATE commandes SET statut='solde' WHERE id=%s", (id,))
        conn.commit()
        flash('Paiement enregistré !', 'success')
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    return redirect(url_for('commandes.detail', id=id))
