from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from flask_login import login_user, logout_user, login_required, current_user
from flask_mail import Message
from datetime import datetime, timedelta
from app import get_db, login_manager, mail
from app.modules.models import User
from app.modules.utils import (hash_password, verifier_password,
                                generer_token, verifier_abonnement)

auth_bp = Blueprint('auth', __name__)


# ── Chargement utilisateur Flask-Login ───────────────────────────────────────
@login_manager.user_loader
def load_user(user_id):
    return User.get_by_id(user_id)


# ── Inscription entreprise ───────────────────────────────────────────────────
@auth_bp.route('/inscription', methods=['GET', 'POST'])
def inscription():
    if request.method == 'POST':
        try:
            conn = get_db()
            with conn.cursor() as cursor:

                # Vérifier email unique
                cursor.execute(
                    'SELECT id FROM tenants WHERE email = %s',
                    (request.form.get('email'),)
                )
                if cursor.fetchone():
                    flash('Cet email est déjà utilisé.', 'danger')
                    return redirect(url_for('auth.inscription'))

                # Créer le tenant
                cursor.execute('''
                    INSERT INTO tenants (
                        nom_entreprise, email, telephone,
                        adresse, ville, numero_ifu,
                        nom_patron, date_naissance_patron
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                ''', (
                    request.form.get('nom_entreprise','').strip(),
                    request.form.get('email','').strip().lower(),
                    request.form.get('telephone','').strip(),
                    request.form.get('adresse','').strip(),
                    request.form.get('ville','').strip(),
                    request.form.get('numero_ifu','').strip(),
                    request.form.get('nom_patron','').strip(),
                    request.form.get('date_naissance_patron') or None
                ))
                tenant_id = cursor.lastrowid

                # Créer abonnement d'essai 30 jours
                cursor.execute('''
                    INSERT INTO abonnements (
                        tenant_id, date_debut, date_fin,
                        montant, statut
                    ) VALUES (%s, CURDATE(),
                        DATE_ADD(CURDATE(), INTERVAL 30 DAY),
                        0, 'actif')
                ''', (tenant_id,))

                # Créer le compte patron
                mot_de_passe = hash_password(
                    request.form.get('mot_de_passe','')
                )
                cursor.execute('''
                    INSERT INTO users (
                        tenant_id, nom, prenom, email,
                        telephone, mot_de_passe, role,
                        question_secrete_1, reponse_secrete_1,
                        question_secrete_2, reponse_secrete_2
                    ) VALUES (%s,%s,%s,%s,%s,%s,'patron',%s,%s,%s,%s)
                ''', (
                    tenant_id,
                    request.form.get('nom_patron','').strip().upper(),
                    request.form.get('prenom_patron','').strip().title(),
                    request.form.get('email','').strip().lower(),
                    request.form.get('telephone','').strip(),
                    mot_de_passe,
                    request.form.get('question_1',''),
                    request.form.get('reponse_1','').strip().lower(),
                    request.form.get('question_2',''),
                    request.form.get('reponse_2','').strip().lower()
                ))

                # Créer paramètres par défaut
                cursor.execute('''
                    INSERT INTO parametres (tenant_id)
                    VALUES (%s)
                ''', (tenant_id,))

            conn.commit()
            conn.close()
            flash('Compte créé avec succès ! Vous avez 30 jours d\'essai gratuit.', 'success')
            return redirect(url_for('auth.login'))

        except Exception as e:
            flash(f'Erreur lors de l\'inscription : {str(e)}', 'danger')
            return redirect(url_for('auth.inscription'))

    return render_template('auth/inscription.html')


# ── Connexion ────────────────────────────────────────────────────────────────
@auth_bp.route('/login', methods=['GET', 'POST'])
@auth_bp.route('/', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard.index'))

    if request.method == 'POST':
        email = request.form.get('email','').strip().lower()
        password = request.form.get('mot_de_passe','')

        # Vérifier super admin
        import os
        if email == os.getenv('SUPER_ADMIN_EMAIL') and \
           password == os.getenv('SUPER_ADMIN_PASSWORD'):
            session['super_admin'] = True
            return redirect(url_for('super_admin.index'))

        conn = get_db()
        with conn.cursor() as cursor:
            cursor.execute(
                'SELECT * FROM users WHERE email = %s AND actif = 1',
                (email,)
            )
            row = cursor.fetchone()
        conn.close()

        if not row or not verifier_password(password, row['mot_de_passe']):
            flash('Email ou mot de passe incorrect.', 'danger')
            return redirect(url_for('auth.login'))

        # Vérifier abonnement
        if not verifier_abonnement(row['tenant_id']):
            flash('Votre abonnement a expiré. Contactez l\'administrateur.', 'warning')
            return redirect(url_for('auth.login'))

        user = User(
            id=row['id'], tenant_id=row['tenant_id'],
            nom=row['nom'], prenom=row['prenom'],
            email=row['email'], role=row['role'],
            actif=row['actif']
        )
        login_user(user, remember=False)

        # Initialiser session verrou
        session['derniere_activite'] = datetime.now().isoformat()
        session['verrouille'] = False

        return redirect(url_for('dashboard.index'))

    return render_template('auth/login.html')


# ── Déconnexion ──────────────────────────────────────────────────────────────
@auth_bp.route('/logout')
@login_required
def logout():
    logout_user()
    session.clear()
    flash('Vous avez été déconnecté.', 'info')
    return redirect(url_for('auth.login'))


# ── Verrouillage ─────────────────────────────────────────────────────────────
@auth_bp.route('/verrouiller')
@login_required
def verrouiller():
    session['verrouille'] = True
    return redirect(url_for('auth.deverrouiller'))


@auth_bp.route('/deverrouiller', methods=['GET', 'POST'])
@login_required
def deverrouiller():
    if request.method == 'POST':
        mot_de_passe = request.form.get('mot_de_passe','')
        conn = get_db()
        with conn.cursor() as cursor:
            cursor.execute(
                'SELECT mot_de_passe_verrou FROM parametres WHERE tenant_id = %s',
                (current_user.tenant_id,)
            )
            row = cursor.fetchone()
        conn.close()

        mdp_verrou = row['mot_de_passe_verrou'] if row else None

        if mdp_verrou and verifier_password(mot_de_passe, mdp_verrou):
            session['verrouille'] = False
            session['derniere_activite'] = datetime.now().isoformat()
            return redirect(url_for('dashboard.index'))
        else:
            flash('Mot de passe incorrect.', 'danger')

    return render_template('auth/verrouille.html')


# ── Mot de passe oublié ───────────────────────────────────────────────────────
@auth_bp.route('/mot-de-passe-oublie', methods=['GET', 'POST'])
def mot_de_passe_oublie():
    if request.method == 'POST':
        email = request.form.get('email','').strip().lower()
        conn = get_db()
        with conn.cursor() as cursor:
            cursor.execute(
                'SELECT * FROM users WHERE email = %s AND actif = 1',
                (email,)
            )
            user = cursor.fetchone()

        if user:
            token = generer_token()
            expiration = datetime.now() + timedelta(minutes=15)
            with conn.cursor() as cursor:
                cursor.execute('''
                    UPDATE users SET token_reset = %s,
                    token_expiration = %s WHERE id = %s
                ''', (token, expiration, user['id']))
            conn.commit()
            conn.close()

            # Envoyer email
            try:
                lien = url_for('auth.reset_password',
                               token=token, _external=True)
                msg = Message(
                    subject='Réinitialisation de votre mot de passe — EventPro',
                    recipients=[email]
                )
                msg.body = f"""
Bonjour {user['prenom']} {user['nom']},

Vous avez demandé la réinitialisation de votre mot de passe.
Cliquez sur le lien ci-dessous (valable 15 minutes) :

{lien}

Si vous n'avez pas fait cette demande, ignorez cet email.

— L'équipe EventPro
                """
                mail.send(msg)
            except Exception:
                pass

        flash('Si cet email existe, un lien de réinitialisation a été envoyé.', 'info')
        return redirect(url_for('auth.login'))

    return render_template('auth/mot_de_passe_oublie.html')


# ── Réinitialisation mot de passe ────────────────────────────────────────────
@auth_bp.route('/reset/<token>', methods=['GET', 'POST'])
def reset_password(token):
    conn = get_db()
    with conn.cursor() as cursor:
        cursor.execute('''
            SELECT * FROM users
            WHERE token_reset = %s
            AND token_expiration > NOW()
        ''', (token,))
        user = cursor.fetchone()

    if not user:
        conn.close()
        flash('Lien invalide ou expiré.', 'danger')
        return redirect(url_for('auth.mot_de_passe_oublie'))

    if request.method == 'POST':
        nouveau = request.form.get('nouveau_mot_de_passe','')
        confirmer = request.form.get('confirmer_mot_de_passe','')

        if nouveau != confirmer:
            flash('Les mots de passe ne correspondent pas.', 'danger')
            return redirect(request.url)

        if len(nouveau) < 8:
            flash('Le mot de passe doit contenir au moins 8 caractères.', 'danger')
            return redirect(request.url)

        with conn.cursor() as cursor:
            cursor.execute('''
                UPDATE users SET mot_de_passe = %s,
                token_reset = NULL, token_expiration = NULL
                WHERE id = %s
            ''', (hash_password(nouveau), user['id']))
        conn.commit()
        conn.close()
        flash('Mot de passe réinitialisé avec succès !', 'success')
        return redirect(url_for('auth.login'))

    conn.close()
    return render_template('auth/reset_password.html', token=token)


# ── Questions secrètes ────────────────────────────────────────────────────────
@auth_bp.route('/questions-secretes', methods=['GET', 'POST'])
def questions_secretes():
    if request.method == 'POST':
        email = request.form.get('email','').strip().lower()
        reponse_1 = request.form.get('reponse_1','').strip().lower()
        reponse_2 = request.form.get('reponse_2','').strip().lower()

        conn = get_db()
        with conn.cursor() as cursor:
            cursor.execute(
                'SELECT * FROM users WHERE email = %s AND actif = 1',
                (email,)
            )
            user = cursor.fetchone()

        if user and \
           user['reponse_secrete_1'] == reponse_1 and \
           user['reponse_secrete_2'] == reponse_2:
            token = generer_token()
            expiration = datetime.now() + timedelta(minutes=15)
            with conn.cursor() as cursor:
                cursor.execute('''
                    UPDATE users SET token_reset = %s,
                    token_expiration = %s WHERE id = %s
                ''', (token, expiration, user['id']))
            conn.commit()
            conn.close()
            return redirect(url_for('auth.reset_password', token=token))
        else:
            conn.close()
            flash('Réponses incorrectes.', 'danger')

    # Récupérer les questions si email fourni
    questions = None
    email = request.args.get('email','')
    if email:
        conn = get_db()
        with conn.cursor() as cursor:
            cursor.execute(
                'SELECT question_secrete_1, question_secrete_2 FROM users WHERE email = %s',
                (email,)
            )
            questions = cursor.fetchone()
        conn.close()

    return render_template('auth/questions_secretes.html',
                           questions=questions, email=email)
