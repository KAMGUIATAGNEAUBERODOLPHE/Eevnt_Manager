import requests
import os
from app import get_db

def envoyer_sms(numero, message):
    """
    Envoie un SMS via l'API Orange SMS Cameroun.
    En mode sandbox si PROD=False.
    """
    try:
        api_key = os.getenv('SMS_API_KEY')
        sender = os.getenv('SMS_SENDER', 'EventPro')
        mode = os.getenv('SMS_MODE', 'sandbox')

        if mode == 'sandbox':
            print(f"[SMS SANDBOX] → {numero} : {message}")
            return True

        url = "https://api.orange.com/smsmessaging/v1/outbound/tel%3A%2B{sender}/requests"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "outboundSMSMessageRequest": {
                "address": f"tel:+{numero.replace('+','').replace(' ','')}",
                "senderAddress": f"tel:+{sender}",
                "outboundSMSTextMessage": {
                    "message": message[:160]
                }
            }
        }
        r = requests.post(url, json=payload, headers=headers, timeout=10)
        return r.status_code in [200, 201]
    except Exception as e:
        print(f"Erreur SMS : {e}")
        return False


def envoyer_sms_evenement(tenant_id, commande_id, message_texte):
    """Envoie SMS à tous les utilisateurs actifs d'un tenant."""
    try:
        conn = get_db()
        with conn.cursor() as c:
            c.execute('''
                SELECT telephone FROM users
                WHERE tenant_id=%s AND actif=1
                AND telephone IS NOT NULL AND telephone != ""
            ''', (tenant_id,))
            users = c.fetchall()
        conn.close()
        for u in users:
            if u['telephone']:
                envoyer_sms(u['telephone'], message_texte)
        return True
    except Exception as e:
        print(f"Erreur envoi SMS groupe : {e}")
        return False


def envoyer_sms_confirmation_abonnement(telephone, nom_entreprise, plan, montant, date_fin):
    """SMS de confirmation d'abonnement."""
    message = (
        f"EventPro - Abonnement activé !\n"
        f"Entreprise: {nom_entreprise}\n"
        f"Plan: {plan}\n"
        f"Montant: {montant} FCFA\n"
        f"Valable jusqu'au: {date_fin}\n"
        f"Merci de votre confiance !"
    )
    return envoyer_sms(telephone, message)
