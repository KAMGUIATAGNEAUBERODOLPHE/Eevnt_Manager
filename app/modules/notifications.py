from flask import Blueprint, render_template, request, redirect, url_for, jsonify, session
from flask_login import login_required, current_user
from app import get_db
from datetime import datetime, date, timedelta
import threading
import time

notifications_bp = Blueprint('notifications', __name__)

# ── Créer une notification ────────────────────────────────────────────────────
def creer_notification(tenant_id, titre, message, type_notif='systeme',
                        commande_id=None, evenement_id=None, user_id=None):
    try:
        conn = get_db()
        with conn.cursor() as c:
            if user_id:
                c.execute('''
                    INSERT INTO notifications
                    (tenant_id, user_id, titre, message, type, commande_id, evenement_id)
                    VALUES (%s,%s,%s,%s,%s,%s,%s)
                ''', (tenant_id, user_id, titre, message, type_notif, commande_id, evenement_id))
            else:
                c.execute('''
                    SELECT id FROM users WHERE tenant_id=%s AND actif=1
                ''', (tenant_id,))
                users = c.fetchall()
                for u in users:
                    c.execute('''
                        INSERT INTO notifications
                        (tenant_id, user_id, titre, message, type, commande_id, evenement_id)
                        VALUES (%s,%s,%s,%s,%s,%s,%s)
                    ''', (tenant_id, u['id'], titre, message,
                          type_notif, commande_id, evenement_id))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Erreur notification : {e}")


# ── Vérificateur de notifications ─────────────────────────────────────────────
def verifier_notifications():
    while True:
        try:
            conn = get_db()
            now = datetime.now()
            with conn.cursor() as c:

                # ── Notifications événements ──
                c.execute('''
                    SELECT e.*, cm.id as commande_id, cm.tenant_id,
                    cl.nom as client_nom, cl.prenom as client_prenom,
                    l.date_retour_prevu, l.heure_retour
                    FROM evenements e
                    JOIN commandes cm ON cm.evenement_id=e.id
                    JOIN clients cl ON cm.client_id=cl.id
                    LEFT JOIN livraisons l ON l.commande_id=cm.id
                    WHERE cm.statut NOT IN ("annule","solde","retourne")
                    AND e.date_evenement >= CURDATE()
                ''')
                evenements = c.fetchall()

                for ev in evenements:
                    date_ev = ev['date_evenement']
                    if not date_ev:
                        continue

                    # Convertir en datetime
                    if isinstance(date_ev, date) and not isinstance(date_ev, datetime):
                        heure = ev['heure_debut'] if ev.get('heure_debut') else None
                        if heure:
                            if isinstance(heure, timedelta):
                                total_seconds = int(heure.total_seconds())
                                h = total_seconds // 3600
                                m = (total_seconds % 3600) // 60
                                date_ev_dt = datetime.combine(date_ev, datetime.min.time().replace(hour=h, minute=m))
                            else:
                                date_ev_dt = datetime.combine(date_ev, heure)
                        else:
                            date_ev_dt = datetime.combine(date_ev, datetime.min.time().replace(hour=8))
                    else:
                        date_ev_dt = date_ev

                    diff = date_ev_dt - now
                    diff_hours = diff.total_seconds() / 3600

                    # Même jour = pas de notification
                    if date_ev == now.date():
                        continue

                    # 24h avant
                    if 23.5 <= diff_hours <= 24.5:
                        c.execute('''
                            SELECT id FROM notifications
                            WHERE evenement_id=%s AND type='evenement'
                            AND titre LIKE '%%24h%%'
                            AND date_creation >= DATE_SUB(NOW(), INTERVAL 2 HOUR)
                        ''', (ev['id'],))
                        if not c.fetchone():
                            creer_notification(
                                ev['tenant_id'],
                                f"⏰ Événement dans 24h",
                                f"L'événement {ev['type_evenement']} de {ev['client_prenom']} {ev['client_nom']} est prévu demain.",
                                'evenement', ev['commande_id'], ev['id']
                            )

                    # Toutes les 5h dans les 24h
                    elif 0 < diff_hours < 24:
                        heures_restantes = int(diff_hours)
                        if heures_restantes % 5 == 0 and diff.total_seconds() % 3600 < 1800:
                            c.execute('''
                                SELECT id FROM notifications
                                WHERE evenement_id=%s AND type='evenement'
                                AND titre LIKE '%%h avant%%'
                                AND date_creation >= DATE_SUB(NOW(), INTERVAL 30 MINUTE)
                            ''', (ev['id'],))
                            if not c.fetchone():
                                creer_notification(
                                    ev['tenant_id'],
                                    f"⏰ Événement dans {heures_restantes}h",
                                    f"Rappel : {ev['type_evenement']} de {ev['client_prenom']} {ev['client_nom']} dans {heures_restantes}h.",
                                    'evenement', ev['commande_id'], ev['id']
                                )

                # ── Notifications retour matériel ──
                c.execute('''
                    SELECT l.*, cm.id as commande_id, cm.tenant_id,
                    cl.nom as client_nom, cl.prenom as client_prenom,
                    cm.numero_commande
                    FROM livraisons l
                    JOIN commandes cm ON l.commande_id=cm.id
                    JOIN clients cl ON cm.client_id=cl.id
                    WHERE l.statut='livre'
                    AND l.date_retour_prevu IS NOT NULL
                    AND cm.statut='livre'
                ''')
                livraisons = c.fetchall()

                for liv in livraisons:
                    date_retour = liv['date_retour_prevu']
                    if not date_retour:
                        continue

                    if isinstance(date_retour, date) and not isinstance(date_retour, datetime):
                        heure_retour = liv.get('heure_retour')
                        if heure_retour:
                            if isinstance(heure_retour, timedelta):
                                total_s = int(heure_retour.total_seconds())
                                h = total_s // 3600
                                m = (total_s % 3600) // 60
                                date_retour_dt = datetime.combine(date_retour, datetime.min.time().replace(hour=h, minute=m))
                            else:
                                date_retour_dt = datetime.combine(date_retour, heure_retour)
                        else:
                            date_retour_dt = datetime.combine(date_retour, datetime.min.time().replace(hour=17))
                    else:
                        date_retour_dt = date_retour

                    diff = date_retour_dt - now
                    diff_hours = diff.total_seconds() / 3600

                    # 8h avant retour
                    if 7.5 <= diff_hours <= 8.5:
                        c.execute('''
                            SELECT id FROM notifications
                            WHERE commande_id=%s AND type='retour'
                            AND titre LIKE '%%8h%%'
                            AND date_creation >= DATE_SUB(NOW(), INTERVAL 2 HOUR)
                        ''', (liv['commande_id'],))
                        if not c.fetchone():
                            creer_notification(
                                liv['tenant_id'],
                                f"📦 Retour matériel dans 8h",
                                f"Le matériel de {liv['client_prenom']} {liv['client_nom']} (commande {liv['numero_commande']}) doit être retourné dans 8h.",
                                'retour', liv['commande_id']
                            )

                    # 1h avant retour
                    elif 0.5 <= diff_hours <= 1.5:
                        c.execute('''
                            SELECT id FROM notifications
                            WHERE commande_id=%s AND type='retour'
                            AND titre LIKE '%%1h%%'
                            AND date_creation >= DATE_SUB(NOW(), INTERVAL 30 MINUTE)
                        ''', (liv['commande_id'],))
                        if not c.fetchone():
                            creer_notification(
                                liv['tenant_id'],
                                f"🚨 Retour matériel dans 1h",
                                f"URGENT : Le matériel de {liv['client_prenom']} {liv['client_nom']} (commande {liv['numero_commande']}) doit être retourné dans 1h !",
                                'retour', liv['commande_id']
                            )

            conn.close()
        except Exception as e:
            print(f"Erreur vérificateur : {e}")

        time.sleep(1800)  # Vérification toutes les 30 minutes


# ── Démarrage du thread ────────────────────────────────────────────────────────
def demarrer_verificateur():
    thread = threading.Thread(target=verifier_notifications, daemon=True)
    thread.start()


# ── Routes ────────────────────────────────────────────────────────────────────
@notifications_bp.route('/')
@login_required
def index():
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('''
                SELECT * FROM notifications
                WHERE user_id=%s
                ORDER BY date_creation DESC LIMIT 50
            ''', (current_user.id,))
            notifications = c.fetchall()
            c.execute('''
                UPDATE notifications SET lue=1
                WHERE user_id=%s AND lue=0
            ''', (current_user.id,))
        conn.commit()
    finally:
        conn.close()
    return render_template('notifications/index.html', notifications=notifications)


@notifications_bp.route('/count')
@login_required
def count():
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('''
                SELECT COUNT(*) as total FROM notifications
                WHERE user_id=%s AND lue=0
            ''', (current_user.id,))
            total = c.fetchone()['total']
    finally:
        conn.close()
    return jsonify({'count': total})


@notifications_bp.route('/marquer-lues', methods=['POST'])
@login_required
def marquer_lues():
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('UPDATE notifications SET lue=1 WHERE user_id=%s', (current_user.id,))
        conn.commit()
    finally:
        conn.close()
    return jsonify({'success': True})


@notifications_bp.route('/<int:id>/supprimer', methods=['POST'])
@login_required
def supprimer(id):
    conn = get_db()
    try:
        with conn.cursor() as c:
            c.execute('DELETE FROM notifications WHERE id=%s AND user_id=%s',
                      (id, current_user.id))
        conn.commit()
    finally:
        conn.close()
    return redirect(url_for('notifications.index'))


# ── Intégration SMS dans les notifications ────────────────────────────────────
def creer_notification_avec_sms(tenant_id, titre, message,
                                  type_notif='systeme',
                                  commande_id=None, evenement_id=None):
    """Crée une notification ET envoie un SMS."""
    creer_notification(tenant_id, titre, message,
                       type_notif, commande_id, evenement_id)
    try:
        from app.modules.sms import envoyer_sms_evenement
        sms_message = f"{titre}\n{message}"
        envoyer_sms_evenement(tenant_id, commande_id, sms_message)
    except Exception as e:
        print(f"Erreur SMS notification : {e}")
