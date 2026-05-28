from flask import Flask
from flask_login import LoginManager
from flask_mail import Mail
import pymysql
import os
from dotenv import load_dotenv

load_dotenv()

login_manager = LoginManager()
mail = Mail()

def create_app():
    app = Flask(__name__)

    # ── Configuration générale ──────────────────────────
    app.secret_key = os.getenv('SECRET_KEY')
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

    # ── Configuration Mail ──────────────────────────────
    app.config['MAIL_SERVER']   = 'smtp.gmail.com'
    app.config['MAIL_PORT']     = 587
    app.config['MAIL_USE_TLS']  = True
    app.config['MAIL_USERNAME'] = os.getenv('MAIL_USERNAME')
    app.config['MAIL_PASSWORD'] = os.getenv('MAIL_PASSWORD')
    app.config['MAIL_DEFAULT_SENDER'] = os.getenv('MAIL_USERNAME')

    # ── Extensions ──────────────────────────────────────
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Veuillez vous connecter pour accéder à cette page.'
    login_manager.login_message_category = 'warning'
    mail.init_app(app)

    # ── Blueprints ──────────────────────────────────────
    from app.modules.auth import auth_bp
    from app.modules.dashboard import dashboard_bp
    from app.modules.catalogue import catalogue_bp
    from app.modules.clients import clients_bp
    from app.modules.partenaires import partenaires_bp
    from app.modules.comptabilite import comptabilite_bp
    from app.modules.facturation import facturation_bp
    from app.modules.notifications import notifications_bp, demarrer_verificateur
    from app.modules.paiement import paiement_bp
    from app.modules.commandes import commandes_bp
    from app.modules.livraisons import livraisons_bp
    from app.modules.retours import retours_bp
    from app.modules.parametres import parametres_bp
    from app.modules.super_admin import super_admin_bp

    app.register_blueprint(auth_bp,        url_prefix='/auth')
    app.register_blueprint(dashboard_bp,   url_prefix='/')
    app.register_blueprint(catalogue_bp,   url_prefix='/catalogue')
    app.register_blueprint(clients_bp,     url_prefix='/clients')
    app.register_blueprint(partenaires_bp, url_prefix='/partenaires')
    app.register_blueprint(commandes_bp,   url_prefix='/commandes')
    app.register_blueprint(livraisons_bp,  url_prefix='/livraisons')
    app.register_blueprint(retours_bp,     url_prefix='/retours')
    app.register_blueprint(parametres_bp,  url_prefix='/parametres')
    app.register_blueprint(comptabilite_bp, url_prefix='/comptabilite')
    app.register_blueprint(facturation_bp, url_prefix='/facturation')
    app.register_blueprint(notifications_bp, url_prefix='/notifications')
    demarrer_verificateur()
    app.register_blueprint(paiement_bp, url_prefix='/paiement')
    app.register_blueprint(super_admin_bp, url_prefix='/super-admin')

    return app


def get_db():
    """Retourne une connexion MySQL."""
    return pymysql.connect(
        host=os.getenv('DB_HOST'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        database=os.getenv('DB_NAME'),
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False
    )
