import logging
import requests
from django.conf import settings

logger = logging.getLogger(__name__)


class NotificationChannel:
    """Basisklasse for alle varslingskanaler."""
    def send(self, recipient: str, subject: str, message: str, **kwargs) -> bool:
        raise NotImplementedError("Denne kanalen må implementere send().")


class EmailChannel(NotificationChannel):
    """
    Sender e-post via SparkPost sitt REST API (Transmissions-endepunktet).
    Bruker 'requests' direkte – ingen eksterne biblioteker utenom det.
    """

    SPARKPOST_API_URL = "https://api.sparkpost.com/api/v1/transmissions"

    def send(self, recipient: str, subject: str, message: str, **kwargs) -> bool:
        # --- DEBUG MODUS ---
        if settings.DEBUG:
            print("\n" + "="*60)
            print("[DEBUG] E-POST SKREVET UT I TERMINAL:")
            print(f"Til:      {recipient}")
            print(f"Emne:     {subject}")
            print(f"Melding:\n{message}")
            print("="*60 + "\n")
            return True

        api_key = getattr(settings, "SPARKPOST_API_KEY", "")
        if not api_key:
            logger.error("SPARKPOST_API_KEY er ikke satt. Kan ikke sende e-post.")
            return False

        from_email = kwargs.get("from_email", settings.DEFAULT_FROM_EMAIL)
        html_body = kwargs.get("html_body")

        # Bygg payload i henhold til SparkPost Transmissions API
        payload = {
            "recipients": [{"address": recipient}],
            "content": {
                "from": from_email,
                "subject": subject,
                "text": message,
            },
        }
        if html_body:
            payload["content"]["html"] = html_body

        headers = {
            "Authorization": api_key,
            "Content-Type": "application/json",
        }

        try:
            response = requests.post(
                self.SPARKPOST_API_URL,
                json=payload,
                headers=headers,
                timeout=15,
            )
            
            # SparkPost returnerer 200 OK med "total_accepted_recipients" ved suksess
            if response.status_code == 200:
                data = response.json()
                accepted = data.get("results", {}).get("total_accepted_recipients", 0)
                if accepted > 0:
                    logger.info(f"E-post sendt til {recipient} via SparkPost.")
                    return True
                logger.warning(f"SparkPost godtok kallet, men 0 mottakere ble akseptert: {data}")
                return False

            # Feilhåndtering
            logger.error(
                f"SparkPost feilet med status {response.status_code}: {response.text}"
            )
            return False

        except requests.exceptions.RequestException as e:
            logger.exception(f"Nettverksfeil mot SparkPost: {e}")
            return False


class SMSChannel(NotificationChannel):
    """Sender SMS. Implementer med valgt leverandør (f.eks. Front, Link Mobility)."""

    def send(self, recipient: str, subject: str, message: str, **kwargs) -> bool:
        # --- DEBUG MODUS ---
        if settings.DEBUG:
            print("\n" + "="*60)
            print("[DEBUG] SMS SKREVET UT I TERMINAL:")
            print(f"Til:      {recipient}")
            print(f"Melding:  {message}")
            print("="*60 + "\n")
            return True

        # TODO: Implementer SMS-utsending når leverandør er valgt
        logger.info(f"[SMS STUB] Til {recipient}: {message}")
        return True


class NotificationService:
    """
    Hovedtjeneste for varsling.
    Bruk: NotificationService.send('email', 'test@test.no', 'Emne', 'Melding')
    """

    def __init__(self):
        self._channels = {
            "email": EmailChannel(),
            "sms": SMSChannel(),
        }

    def send(self, channel: str, recipient: str, subject: str, message: str, **kwargs) -> bool:
        handler = self._channels.get(channel)
        if not handler:
            logger.error(f"Ukjent varslingskanal: {channel}")
            raise ValueError(
                f"Ukjent varslingskanal: {channel}. Tilgjengelige: {list(self._channels.keys())}"
            )
        return handler.send(recipient, subject, message, **kwargs)


# Global instans
notification_service = NotificationService()