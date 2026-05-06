from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from flask_login import login_required, current_user
from app import get_db

catalogue_bp = Blueprint('catalogue', __name__)

def check_verrou():
    if session.get('verrouille'):
        return redirect(url_for('auth.deverrouiller'))
    return None

# ── CATEGORIES ───────────────────────────────────────────────────────────────

@catalogue_bp.route('/')
@login_required
def index():
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('''
                SELECT cat.*, COUNT(a.id) as nb_articles
                FROM categories cat
                LEFT JOIN articles a ON a.categorie_id=cat.id
                WHERE cat.tenant_id=%s
                GROUP BY cat.id ORDER BY cat.nom ASC
            ''', (tid,))
            categories = c.fetchall()
            c.execute('''
                SELECT a.*, cat.nom as categorie_nom,
                COUNT(v.id) as nb_variantes,
                COALESCE(SUM(s.quantite_disponible),0) as stock_total
                FROM articles a
                JOIN categories cat ON a.categorie_id=cat.id
                LEFT JOIN variantes v ON v.article_id=a.id
                LEFT JOIN stock s ON s.variante_id=v.id
                WHERE a.tenant_id=%s
                GROUP BY a.id ORDER BY cat.nom, a.nom ASC
            ''', (tid,))
            articles = c.fetchall()
    finally:
        conn.close()
    return render_template('catalogue/index.html',
        categories=categories, articles=articles)


@catalogue_bp.route('/categorie/creer', methods=['GET','POST'])
@login_required
def creer_categorie():
    verrou = check_verrou()
    if verrou: return verrou
    if request.method == 'POST':
        tid = current_user.tenant_id
        conn = get_db()
        try:
            with conn.cursor() as c:
                c.execute('''
                    INSERT INTO categories (tenant_id, nom, description, icone)
                    VALUES (%s,%s,%s,%s)
                ''', (tid,
                    request.form.get('nom','').strip(),
                    request.form.get('description','').strip(),
                    request.form.get('icone','fa-box').strip()
                ))
            conn.commit()
            flash('Catégorie créée !', 'success')
            return redirect(url_for('catalogue.index'))
        except Exception as e:
            flash(f'Erreur : {str(e)}', 'danger')
        finally:
            conn.close()
    return render_template('catalogue/creer_categorie.html')


@catalogue_bp.route('/categorie/<int:id>/supprimer', methods=['POST'])
@login_required
def supprimer_categorie(id):
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('SELECT COUNT(*) as t FROM articles WHERE categorie_id=%s AND tenant_id=%s', (id, tid))
            if c.fetchone()['t'] > 0:
                flash('Impossible : cette catégorie contient des articles.', 'danger')
                return redirect(url_for('catalogue.index'))
            c.execute('DELETE FROM categories WHERE id=%s AND tenant_id=%s', (id, tid))
        conn.commit()
        flash('Catégorie supprimée.', 'success')
    finally:
        conn.close()
    return redirect(url_for('catalogue.index'))


# ── ARTICLES ─────────────────────────────────────────────────────────────────

@catalogue_bp.route('/article/creer', methods=['GET','POST'])
@login_required
def creer_article():
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('SELECT * FROM categories WHERE tenant_id=%s ORDER BY nom', (tid,))
            categories = c.fetchall()
        if request.method == 'POST':
            with conn.cursor() as c:
                c.execute('''
                    INSERT INTO articles (
                        tenant_id, categorie_id, nom, description,
                        prix_location, prix_caution
                    ) VALUES (%s,%s,%s,%s,%s,%s)
                ''', (
                    tid,
                    request.form.get('categorie_id'),
                    request.form.get('nom','').strip(),
                    request.form.get('description','').strip(),
                    int(request.form.get('prix_location', 0)),
                    int(request.form.get('prix_caution', 0))
                ))
            conn.commit()
            flash('Article créé !', 'success')
            return redirect(url_for('catalogue.index'))
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    return render_template('catalogue/creer_article.html', categories=categories)


@catalogue_bp.route('/article/<int:id>')
@login_required
def detail_article(id):
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('''
                SELECT a.*, cat.nom as categorie_nom
                FROM articles a
                JOIN categories cat ON a.categorie_id=cat.id
                WHERE a.id=%s AND a.tenant_id=%s
            ''', (id, tid))
            article = c.fetchone()
            if not article:
                flash('Article introuvable.', 'danger')
                return redirect(url_for('catalogue.index'))
            c.execute('''
                SELECT v.*, s.quantite_totale, s.quantite_disponible,
                s.quantite_louee, s.seuil_alerte, s.id as stock_id
                FROM variantes v
                LEFT JOIN stock s ON s.variante_id=v.id
                WHERE v.article_id=%s ORDER BY v.couleur, v.taille
            ''', (id,))
            variantes = c.fetchall()
    finally:
        conn.close()
    return render_template('catalogue/detail_article.html',
        article=article, variantes=variantes)


@catalogue_bp.route('/article/<int:id>/modifier', methods=['GET','POST'])
@login_required
def modifier_article(id):
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('SELECT * FROM articles WHERE id=%s AND tenant_id=%s', (id, tid))
            article = c.fetchone()
            c.execute('SELECT * FROM categories WHERE tenant_id=%s ORDER BY nom', (tid,))
            categories = c.fetchall()
        if request.method == 'POST':
            with conn.cursor() as c:
                c.execute('''
                    UPDATE articles SET categorie_id=%s, nom=%s,
                    description=%s, prix_location=%s, prix_caution=%s
                    WHERE id=%s AND tenant_id=%s
                ''', (
                    request.form.get('categorie_id'),
                    request.form.get('nom','').strip(),
                    request.form.get('description','').strip(),
                    int(request.form.get('prix_location', 0)),
                    int(request.form.get('prix_caution', 0)),
                    id, tid
                ))
            conn.commit()
            flash('Article modifié !', 'success')
            return redirect(url_for('catalogue.detail_article', id=id))
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    return render_template('catalogue/modifier_article.html',
        article=article, categories=categories)


@catalogue_bp.route('/article/<int:id>/supprimer', methods=['POST'])
@login_required
def supprimer_article(id):
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('DELETE FROM articles WHERE id=%s AND tenant_id=%s', (id, tid))
        conn.commit()
        flash('Article supprimé.', 'success')
    finally:
        conn.close()
    return redirect(url_for('catalogue.index'))


# ── VARIANTES ─────────────────────────────────────────────────────────────────

@catalogue_bp.route('/article/<int:article_id>/variante/creer', methods=['GET','POST'])
@login_required
def creer_variante(article_id):
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('SELECT * FROM articles WHERE id=%s AND tenant_id=%s', (article_id, tid))
            article = c.fetchone()
            if not article:
                flash('Article introuvable.', 'danger')
                return redirect(url_for('catalogue.index'))
        if request.method == 'POST':
            with conn.cursor() as c:
                c.execute('''
                    INSERT INTO variantes (article_id, couleur, taille, matiere, etat, reference)
                    VALUES (%s,%s,%s,%s,%s,%s)
                ''', (
                    article_id,
                    request.form.get('couleur','').strip(),
                    request.form.get('taille','').strip(),
                    request.form.get('matiere','').strip(),
                    request.form.get('etat','Bon état'),
                    request.form.get('reference','').strip()
                ))
                variante_id = c.lastrowid
                qte = int(request.form.get('quantite_initiale', 0))
                c.execute('''
                    INSERT INTO stock (variante_id, quantite_totale,
                    quantite_disponible, quantite_louee, seuil_alerte)
                    VALUES (%s,%s,%s,0,%s)
                ''', (variante_id, qte, qte,
                    int(request.form.get('seuil_alerte', 10))))
                if qte > 0:
                    c.execute('''
                        INSERT INTO mouvements_stock
                        (variante_id, type_mouvement, quantite, motif, user_id)
                        VALUES (%s,'entree',%s,'Stock initial',%s)
                    ''', (variante_id, qte, current_user.id))
            conn.commit()
            flash('Variante créée avec stock initial !', 'success')
            return redirect(url_for('catalogue.detail_article', id=article_id))
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    return render_template('catalogue/creer_variante.html', article=article)


@catalogue_bp.route('/variante/<int:id>/ajuster-stock', methods=['POST'])
@login_required
def ajuster_stock(id):
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('SELECT * FROM stock WHERE variante_id=%s', (id,))
            stock = c.fetchone()
            type_mvt = request.form.get('type_mouvement')
            qte = int(request.form.get('quantite', 0))
            motif = request.form.get('motif','').strip()
            if type_mvt == 'entree':
                nouvelle_qte = stock['quantite_disponible'] + qte
                nouvelle_totale = stock['quantite_totale'] + qte
            elif type_mvt in ('casse','ajustement'):
                nouvelle_qte = max(0, stock['quantite_disponible'] - qte)
                nouvelle_totale = max(0, stock['quantite_totale'] - qte)
            else:
                nouvelle_qte = stock['quantite_disponible']
                nouvelle_totale = stock['quantite_totale']
            c.execute('''
                UPDATE stock SET quantite_disponible=%s, quantite_totale=%s
                WHERE variante_id=%s
            ''', (nouvelle_qte, nouvelle_totale, id))
            c.execute('''
                INSERT INTO mouvements_stock
                (variante_id, type_mouvement, quantite, motif, user_id)
                VALUES (%s,%s,%s,%s,%s)
            ''', (id, type_mvt, qte, motif, current_user.id))
            c.execute('SELECT article_id FROM variantes WHERE id=%s', (id,))
            article_id = c.fetchone()['article_id']
        conn.commit()
        flash('Stock ajusté !', 'success')
        return redirect(url_for('catalogue.detail_article', id=article_id))
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
        return redirect(url_for('catalogue.index'))
    finally:
        conn.close()
