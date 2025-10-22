from celery_app import celery
import os
import requests
import smtplib
from email.message import EmailMessage
from celery.utils.log import get_task_logger

logger = get_task_logger(__name__)
NOTIFICATION_API_URL = os.getenv("NOTIFICATION_API_URL", "http://notification-api:5001")
DONATION_API_URL = os.getenv("API_BASE_URL", "http://donation-api:5000")
MAIL_USERNAME = os.getenv("MAIL_USERNAME")
MAIL_PASSWORD = os.getenv("MAIL_PASSWORD")
SMTP_SERVER = os.getenv("MAIL_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("MAIL_PORT", 587))

@celery.task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={'max_retries': 5}, name="notification_worker.send_notification")
def send_notification(self, payload):
    """
    payload example:
    {
      "email": "...",
      "donation_id": "...",
      "title": "...",
      "description": "...",
      "claimer_email": "...",
      "auth_token": "Bearer ... (optional)"
    }
    """
    logger.info("Task received payload: %s", payload)
    email = payload.get("email")
    donation_id = payload.get("donation_id")
    title = payload.get("title", "Donación")
    description = payload.get("description", "")
    claimer_email = payload.get("claimer_email", "No proporcionado")
    auth_token = payload.get("auth_token", "")

    # 1) Enviar email vía SMTP
    if not MAIL_USERNAME or not MAIL_PASSWORD:
        # Try Mailjet fallback
        mj_pub = os.getenv('MAILJET_API_KEY_PUBLIC')
        mj_priv = os.getenv('MAILJET_API_KEY_PRIVATE')
        if mj_pub and mj_priv:
            try:
                payload = {
                    "Messages": [
                        {
                            "From": {"Email": os.getenv('MAIL_SENDER') or 'no-reply@example.com'},
                            "To": [{"Email": email}],
                            "Subject": "¡Alguien está interesado en tu donación!",
                            "TextPart": f"Hola, alguien se interesó en tu donación. ID: {donation_id}"
                        }
                    ]
                }
                r = requests.post("https://api.mailjet.com/v3.1/send", json=payload, auth=(mj_pub, mj_priv), timeout=10)
                r.raise_for_status()
                logger.info("Email enviado a %s via Mailjet", email)
            except Exception as exc:
                logger.exception("Error enviando email via Mailjet: %s", exc)
                raise
        else:
            logger.warning("Mail credentials missing, skipping email send")
    else:
        try:
            msg = EmailMessage()
            msg["Subject"] = "¡Alguien está interesado en tu donación!"
            msg["From"] = MAIL_USERNAME
            msg["To"] = email
            msg.set_content(f"""Hola, ¡alguien se ha interesado en una de tus donaciones!

Detalles:
- Título: {title}
- ID: {donation_id}
- Descripción: {description}
- Email del interesado: {claimer_email}

Saludos,
Equipo de Donaciones
""")
            with smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=30) as smtp:
                smtp.starttls()
                smtp.login(MAIL_USERNAME, MAIL_PASSWORD)
                smtp.send_message(msg)
            logger.info("Email enviado a %s", email)
        except Exception as exc:
            logger.exception("Error enviando email: %s", exc)
            raise

    # 2) Actualizar disponibilidad en Donation API vía GraphQL
    mutation = """
    mutation UpdateDonation($id: String!, $input: DonationInput!) {
      updateDonation(id: $id, input: $input) {
        id
        availability
      }
    }
    """
    headers = {'Content-Type': 'application/json'}
    if auth_token:
        headers['Authorization'] = auth_token
    try:
        resp = requests.post(
            f"{DONATION_API_URL}/graphql",
            json={"query": mutation, "variables": {"id": donation_id, "input": {"availability": False}}},
            headers=headers,
            timeout=10
        )
        resp.raise_for_status()
        data = resp.json()
        if 'errors' in data:
            logger.warning("GraphQL returned errors: %s", data['errors'])
            # no raise para no golpear reintentos por esto si no desea
        else:
            logger.info("Disponibilidad actualizada para %s", donation_id)
    except Exception as exc:
        logger.exception("Error actualizando disponibilidad: %s", exc)
        raise

    return {"status": "ok", "email_sent_to": email, "donation_id": donation_id}