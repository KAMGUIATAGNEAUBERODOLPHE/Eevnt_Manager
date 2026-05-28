from flask import Blueprint, render_template, request, redirect, url_for, flash, session, jsonify
from flask_login import login_required, current_user
from app import get_db
from app.modules.utils import patron_requis
from datetime import date, datetime, timedelta
import requests
import os
import hashlib
import secrets

paiement_bp = Blueprint('paiement', __name__)

NOTCHPAY_PUBLIC_KEY = os.getenv('NOTCHPAY_PUBLIC_KEY')
NOTCHPAY_SECRET_KEY = os.getenv('NOTCHPAY_SECRET_KEY')
NOTCHPAY_BASE_URL = os.getenv('NOTCHPAY_BASE_URL', 'https://api.notchpay.co')
APP_BASE_URL = os.getenv('APP_BASE_URL', 'http://localhost:5000')

PLANS = {
    'mensuel': {
        'nom': 'Plan Mensuel',
        'montant': 8500,
        'devise': 'XAF',
        'duree_jours': 30,
        'description': 'Accès complet à EventManagerPro pendant 30 jours'
    },
    'annuel': {
        'nom': 'Plan Annuel',
        'montant': 100000,
        'devise': 'XAF',
        'duree_jours': 365,
        'description': 'Accès complet à EventManagerPro pendant 1 an — Économisez 2 000 FCFA/mois'
    }
}

def generer_reference(tenant_id):
    token = secrets.token_hex(8).upper()
    return f"EMP-{tenant_id}-{token}"

def initier_paiement_notchpay(reference, montant, devise, email, nom, description, callback_url):
    try:
        headers = {
            "Authorization": NOTCHPAY_PUBLIC_KEY,
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        payload = {
            "email": email,
            "amount": montant,
            "currency": devise,
            "description": description,
            "reference": reference,
            "callback": callback_url,
            "name": nom
        }
        print(f"[NOTCHPAY] Envoi requête : {payload}")
        r = requests.post(
            f"{NOTCHPAY_BASE_URL}/payments/initialize",
            json=payload, headers=headers, timeout=15
        )
        print(f"[NOTCHPAY] Status : {r.status_code}")
        print(f"[NOTCHPAY] Réponse : {r.text}")
        data = r.json()
        print(f"[NOTCHPAY] Réponse : {data}")

        auth_url = None
        notchpay_ref = reference

                # Structure NotchPay : data['transaction']['authorization_url']

        if 'transaction' in data:
           trans = data['transaction']
           auth_url = trans.get('authorization_url')
           notchpay_ref = trans.get('reference', trans.get('trxref', reference))
        elif 'authorization_url' in data:
           auth_url = data['authorization_url']
           notchpay_ref = data.get('reference', reference)

        if auth_url:
            return {
                'success': True,
                'authorization_url': auth_url,
                'notchpay_reference': notchpay_ref
            }

            return {
                'success': False,
                'error': data.get('message', 'authorization_url introuvable')
            }

        # Cherche authorization_url dans différentes structures
        auth_url = None
        if 'transaction' in data:
            auth_url = data['transaction'].get('authorization_url')
            notchpay_ref = data['transaction'].get('reference', reference)
        elif 'authorization_url' in data:
            auth_url = data['authorization_url']
            notchpay_ref = data.get('reference', reference)
        elif 'data' in data:
            auth_url = data['data'].get('authorization_url')
            notchpay_ref = data['data'].get('reference', reference)

        if auth_url:
            return {
                'success': True,
                'authorization_url': auth_url,
                'notchpay_reference': notchpay_ref
            }
        return {
            'success': False,
            'error': f"Réponse inattendue : {data}"
        }
    except Exception as e:
        print(f"[NOTCHPAY] Erreur : {e}")
        return {'success': False, 'error': str(e)}

def verifier_paiement_notchpay(notchpay_reference):
    try:
        headers = {"Authorization": NOTCHPAY_SECRET_KEY}
        r = requests.get(
            f"{NOTCHPAY_BASE_URL}/payments/{notchpay_reference}",
            headers=headers, timeout=15
        )
        data = r.json()
        if r.status_code == 200:
            return {
                'success': True,
                'statut': data['transaction']['status'],
                'montant': data['transaction']['amount'],
                'moyen': data['transaction'].get('channel', '')
            }
        return {'success': False}
    except Exception as e:
        return {'success': False, 'error': str(e)}

def activer_abonnement(tenant_id, plan, reference):
    conn = get_db()
    try:
        with conn.cursor() as c:
            duree = PLANS[plan]['duree_jours']
            date_debut = date.today()
            date_fin = date_debut + timedelta(days=duree)
            c.execute('''
                UPDATE abonnements SET statut='expire'
                WHERE tenant_id=%s AND statut='actif'
            ''', (tenant_id,))
            c.execute('''
                INSERT INTO abonnements (
                    tenant_id, date_debut, date_fin,
                    montant, statut, date_paiement
                ) VALUES (%s,%s,%s,%s,'actif',NOW())
            ''', (tenant_id, date_debut, date_fin, PLANS[plan]['montant']))
            c.execute('''
                UPDATE paiements_abonnements SET
                statut='complete', date_confirmation=NOW(),
                date_debut_abo=%s, date_fin_abo=%s
                WHERE reference=%s
            ''', (date_debut, date_fin, reference))
        conn.commit()
        conn.close()

        # SMS de confirmation
        try:
            conn2 = get_db()
            with conn2.cursor() as c:
                c.execute('''
                    SELECT t.nom_entreprise, u.telephone
                    FROM tenants t
                    JOIN users u ON u.tenant_id=t.id
                    WHERE t.id=%s AND u.role='patron'
                ''', (tenant_id,))
                info = c.fetchone()
            conn2.close()
            if info and info['telephone']:
                from app.modules.sms import envoyer_sms_confirmation_abonnement
                envoyer_sms_confirmation_abonnement(
                    info['telephone'],
                    info['nom_entreprise'],
                    PLANS[plan]['nom'],
                    PLANS[plan]['montant'],
                    date_fin.strftime('%d/%m/%Y')
                )
        except Exception as e:
            print(f"Erreur SMS confirmation : {e}")
        return True
    except Exception as e:
        print(f"Erreur activation abonnement : {e}")
        return False

# ── Routes ────────────────────────────────────────────────────────────────────

@paiement_bp.route('/abonnement')
@login_required
@patron_requis
def abonnement():
    verrou = session.get('verrouille')
    if verrou:
        return redirect(url_for('auth.deverrouiller'))
    tid = current_user.tenant_id
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('''
                SELECT * FROM abonnements WHERE tenant_id=%s
                ORDER BY date_fin DESC LIMIT 1
            ''', (tid,))
            abonnement_actuel = c.fetchone()
            c.execute('''
                SELECT * FROM paiements_abonnements
                WHERE tenant_id=%s
                ORDER BY date_initiation DESC LIMIT 5
            ''', (tid,))
            historique = c.fetchall()
    finally:
        conn.close()
    return render_template('paiement/abonnement.html',
        plans=PLANS,
        abonnement=abonnement_actuel,
        historique=historique)


@paiement_bp.route('/initier/<plan>', methods=['POST'])
@login_required
@patron_requis
def initier(plan):
    if plan not in PLANS:
        flash('Plan invalide.', 'danger')
        return redirect(url_for('paiement.abonnement'))

    tid = current_user.tenant_id
    reference = generer_reference(tid)
    plan_info = PLANS[plan]

    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('''
                SELECT t.email, t.nom_entreprise, t.telephone
                FROM tenants t WHERE t.id=%s
            ''', (tid,))
            entreprise = c.fetchone()
            c.execute('''
                INSERT INTO paiements_abonnements
                (tenant_id, reference, plan, montant, devise, statut)
                VALUES (%s,%s,%s,%s,%s,'pending')
            ''', (tid, reference, plan, plan_info['montant'], plan_info['devise']))
        conn.commit()
    finally:
        conn.close()

    callback_url = f"{APP_BASE_URL}/paiement/callback/{reference}"
    result = initier_paiement_notchpay(
        reference=reference,
        montant=plan_info['montant'],
        devise=plan_info['devise'],
        email=entreprise['email'],
        nom=entreprise['nom_entreprise'],
        description=plan_info['description'],
        callback_url=callback_url
    )

    if result['success']:
        conn = get_db()
        with conn.cursor() as c:
            c.execute('''
                UPDATE paiements_abonnements
                SET notchpay_reference=%s WHERE reference=%s
            ''', (result['notchpay_reference'], reference))
        conn.commit()
        conn.close()
        return redirect(result['authorization_url'])
    else:
        flash(f"Erreur lors de l'initiation du paiement : {result.get('error')}", 'danger')
        return redirect(url_for('paiement.abonnement'))


@paiement_bp.route('/callback/<reference>')
def callback(reference):
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('''
                SELECT * FROM paiements_abonnements WHERE reference=%s
            ''', (reference,))
            paiement = c.fetchone()
        if not paiement:
            return redirect(url_for('auth.login'))
        result = verifier_paiement_notchpay(paiement['notchpay_reference'])
        if result['success'] and result['statut'] == 'complete':
            activer_abonnement(paiement['tenant_id'], paiement['plan'], reference)
            return redirect(url_for('paiement.succes', reference=reference))
        else:
            with conn.cursor() as c:
                c.execute('''
                    UPDATE paiements_abonnements SET statut='failed'
                    WHERE reference=%s
                ''', (reference,))
            conn.commit()
            return redirect(url_for('paiement.echec', reference=reference))
    finally:
        conn.close()


@paiement_bp.route('/webhook', methods=['POST'])
def webhook():
    try:
        data = request.get_json()
        if not data:
            return jsonify({'error': 'No data'}), 400
        reference = data.get('reference') or data.get('merchant_reference')
        statut = data.get('status')
        if reference and statut == 'complete':
            conn = get_db()
            with conn.cursor() as c:
                c.execute('''
                    SELECT * FROM paiements_abonnements
                    WHERE reference=%s OR notchpay_reference=%s
                ''', (reference, reference))
                paiement = c.fetchone()
            conn.close()
            if paiement and paiement['statut'] != 'complete':
                activer_abonnement(paiement['tenant_id'], paiement['plan'], paiement['reference'])
        return jsonify({'success': True}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@paiement_bp.route('/succes/<reference>')
def succes(reference):
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('''
                SELECT pa.*, t.nom_entreprise FROM paiements_abonnements pa
                JOIN tenants t ON pa.tenant_id=t.id
                WHERE pa.reference=%s
            ''', (reference,))
            paiement = c.fetchone()
    finally:
        conn.close()
    return render_template('paiement/succes.html',
        paiement=paiement, plans=PLANS)


@paiement_bp.route('/echec/<reference>')
def echec(reference):
    return render_template('paiement/echec.html', reference=reference)
