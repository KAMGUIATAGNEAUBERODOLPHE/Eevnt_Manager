from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from flask_login import login_required, current_user
from app import get_db
from app.modules.utils import hash_password, verifier_password, patron_requis
import os
from werkzeug.utils import secure_filename
from PIL import Image

parametres_bp = Blueprint('parametres', __name__)

UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'static', 'uploads', 'logos')
ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png'}
MAX_SIZE_MB = 5

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def check_verrou():
    if session.get('verrouille'):
        return redirect(url_for('auth.deverrouiller'))
    return None

@parametres_bp.route('/')
@login_required
def index():
    verrou = check_verrou()
    if verrou: return verrou
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('SELECT * FROM tenants WHERE id=%s', (tid,))
            entreprise = c.fetchone()
            c.execute('SELECT * FROM parametres WHERE tenant_id=%s', (tid,))
            params = c.fetchone()
            c.execute('SELECT * FROM users WHERE tenant_id=%s ORDER BY role, nom', (tid,))
            utilisateurs = c.fetchall()
            c.execute('SELECT * FROM abonnements WHERE tenant_id=%s ORDER BY date_fin DESC LIMIT 1', (tid,))
            abonnement = c.fetchone()
    finally:
        conn.close()
    return render_template('parametres/index.html',
        entreprise=entreprise, params=params,
        utilisateurs=utilisateurs, abonnement=abonnement)


@parametres_bp.route('/entreprise', methods=['POST'])
@login_required
@patron_requis
def modifier_entreprise():
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('''
                UPDATE tenants SET
                nom_entreprise=%s, telephone=%s,
                adresse=%s, ville=%s, slogan=%s
                WHERE id=%s
            ''', (
                request.form.get('nom_entreprise','').strip(),
                request.form.get('telephone','').strip(),
                request.form.get('adresse','').strip(),
                request.form.get('ville','').strip(),
                request.form.get('slogan','').strip(),
                tid
            ))
        conn.commit()
        flash('Informations entreprise mises à jour !', 'success')
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    return redirect(url_for('parametres.index'))


@parametres_bp.route('/logo', methods=['POST'])
@login_required
@patron_requis
def upload_logo():
    tid = current_user.tenant_id
    if 'logo' not in request.files:
        flash('Aucun fichier sélectionné.', 'danger')
        return redirect(url_for('parametres.index'))
    file = request.files['logo']
    if file.filename == '':
        flash('Aucun fichier sélectionné.', 'danger')
        return redirect(url_for('parametres.index'))
    if not allowed_file(file.filename):
        flash('Format non autorisé. Utilisez JPG ou PNG.', 'danger')
        return redirect(url_for('parametres.index'))
    file.seek(0, 2)
    size_mb = file.tell() / (1024 * 1024)
    file.seek(0)
    if size_mb > MAX_SIZE_MB:
        flash(f'Fichier trop volumineux. Maximum {MAX_SIZE_MB}MB.', 'danger')
        return redirect(url_for('parametres.index'))
    try:
        os.makedirs(UPLOAD_FOLDER, exist_ok=True)
        filename = f"logo_{tid}.png"
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        img = Image.open(file)
        img = img.convert('RGBA' if img.mode == 'RGBA' else 'RGB')
        max_size = (300, 300)
        img.thumbnail(max_size, Image.Resampling.LANCZOS)
        if img.mode == 'RGBA':
            background = Image.new('RGB', img.size, (255, 255, 255))
            background.paste(img, mask=img.split()[3])
            img = background
        img.save(filepath, 'PNG', optimize=True)
        conn = get_db()
        with conn.cursor() as c:
            c.execute('UPDATE tenants SET logo=%s WHERE id=%s', (filename, tid))
        conn.commit()
        conn.close()
        flash('Logo mis à jour avec succès !', 'success')
    except Exception as e:
        flash(f'Erreur lors de l\'upload : {str(e)}', 'danger')
    return redirect(url_for('parametres.index'))


@parametres_bp.route('/logo/supprimer', methods=['POST'])
@login_required
@patron_requis
def supprimer_logo():
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('SELECT logo FROM tenants WHERE id=%s', (tid,))
            t = c.fetchone()
            if t and t['logo']:
                filepath = os.path.join(UPLOAD_FOLDER, t['logo'])
                if os.path.exists(filepath):
                    os.remove(filepath)
            c.execute('UPDATE tenants SET logo=NULL WHERE id=%s', (tid,))
        conn.commit()
        flash('Logo supprimé.', 'success')
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    return redirect(url_for('parametres.index'))


@parametres_bp.route('/mot-de-passe', methods=['POST'])
@login_required
def changer_mot_de_passe():
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('SELECT mot_de_passe FROM users WHERE id=%s', (current_user.id,))
            user = c.fetchone()
            ancien = request.form.get('ancien_mot_de_passe','')
            nouveau = request.form.get('nouveau_mot_de_passe','')
            confirmer = request.form.get('confirmer_mot_de_passe','')
            if not verifier_password(ancien, user['mot_de_passe']):
                flash('Ancien mot de passe incorrect.', 'danger')
                return redirect(url_for('parametres.index'))
            if nouveau != confirmer:
                flash('Les nouveaux mots de passe ne correspondent pas.', 'danger')
                return redirect(url_for('parametres.index'))
            if len(nouveau) < 8:
                flash('Le mot de passe doit contenir au moins 8 caractères.', 'danger')
                return redirect(url_for('parametres.index'))
            c.execute('UPDATE users SET mot_de_passe=%s WHERE id=%s',
                      (hash_password(nouveau), current_user.id))
        conn.commit()
        flash('Mot de passe modifié avec succès !', 'success')
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    return redirect(url_for('parametres.index'))


@parametres_bp.route('/verrou', methods=['POST'])
@login_required
@patron_requis
def configurer_verrou():
    tid = current_user.tenant_id
    conn = get_db()
    try:
        mot_de_passe = request.form.get('mot_de_passe_verrou','')
        confirmer = request.form.get('confirmer_verrou','')
        if mot_de_passe != confirmer:
            flash('Les mots de passe ne correspondent pas.', 'danger')
            return redirect(url_for('parametres.index'))
        if len(mot_de_passe) < 4:
            flash('Le mot de passe doit contenir au moins 4 caractères.', 'danger')
            return redirect(url_for('parametres.index'))
        with conn.cursor() as c:
            c.execute('UPDATE parametres SET mot_de_passe_verrou=%s WHERE tenant_id=%s',
                      (hash_password(mot_de_passe), tid))
        conn.commit()
        flash('Mot de passe de verrouillage configuré !', 'success')
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    return redirect(url_for('parametres.index'))


@parametres_bp.route('/utilisateur/creer', methods=['POST'])
@login_required
@patron_requis
def creer_utilisateur():
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('SELECT COUNT(*) as t FROM users WHERE email=%s AND tenant_id=%s',
                      (request.form.get('email',''), tid))
            if c.fetchone()['t'] > 0:
                flash('Cet email est déjà utilisé.', 'danger')
                return redirect(url_for('parametres.index'))
            c.execute('''
                INSERT INTO users (tenant_id, nom, prenom, email,
                telephone, mot_de_passe, role)
                VALUES (%s,%s,%s,%s,%s,%s,%s)
            ''', (
                tid,
                request.form.get('nom','').strip().upper(),
                request.form.get('prenom','').strip().title(),
                request.form.get('email','').strip().lower(),
                request.form.get('telephone','').strip(),
                hash_password(request.form.get('mot_de_passe','')),
                request.form.get('role','gestionnaire')
            ))
        conn.commit()
        flash('Utilisateur créé avec succès !', 'success')
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    return redirect(url_for('parametres.index'))


@parametres_bp.route('/utilisateur/<int:id>/activer', methods=['POST'])
@login_required
@patron_requis
def toggle_utilisateur(id):
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('SELECT actif FROM users WHERE id=%s AND tenant_id=%s', (id, tid))
            user = c.fetchone()
            if user:
                nouveau = 0 if user['actif'] else 1
                c.execute('UPDATE users SET actif=%s WHERE id=%s AND tenant_id=%s',
                          (nouveau, id, tid))
        conn.commit()
        flash('Statut utilisateur mis à jour.', 'success')
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    return redirect(url_for('parametres.index'))


@parametres_bp.route('/utilisateur/<int:id>/reset-mdp', methods=['POST'])
@login_required
@patron_requis
def reset_mdp_utilisateur(id):
    tid = current_user.tenant_id
    conn = get_db()
    try:
        nouveau_mdp = request.form.get('nouveau_mot_de_passe','')
        if len(nouveau_mdp) < 6:
            flash('Le mot de passe doit contenir au moins 6 caractères.', 'danger')
            return redirect(url_for('parametres.index'))
        with conn.cursor() as c:
            c.execute('UPDATE users SET mot_de_passe=%s WHERE id=%s AND tenant_id=%s',
                      (hash_password(nouveau_mdp), id, tid))
        conn.commit()
        flash('Mot de passe réinitialisé !', 'success')
    except Exception as e:
        flash(f'Erreur : {str(e)}', 'danger')
    finally:
        conn.close()
    return redirect(url_for('parametres.index'))
