"""
Automatisk opprettelse av isolerte kundemiljøer på Railway.
Bruker Railway Public API (GraphQL) til å opprette database, server og koble dem sammen.
Plassering: salg/generate_customer_environment.py

RAILWAY_API_TOKEN må være et konto- eller workspace-token.
"""

import logging
import os
import re
import secrets
import time

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

RAILWAY_API_URL = "https://backboard.railway.com/graphql/v2"
APP_PORT = 8080
MYSQL_START = (
    "docker-entrypoint.sh mysqld --innodb-use-native-aio=0 --disable-log-bin "
    "--performance_schema=0 --innodb-buffer-pool-size=256M"
)
# Kopieres fra salgsserverens oppsett til hver kunde.
SHARED_EMAIL_KEYS = (
    "EMAIL_BACKEND", "EMAIL_HOST", "EMAIL_PORT", "EMAIL_HOST_USER",
    "EMAIL_HOST_PASSWORD", "EMAIL_USE_TLS", "DEFAULT_FROM_EMAIL",
)


def _setting(name, default=""):
    value = getattr(settings, name, None)
    if value in (None, ""):
        value = os.environ.get(name, default)
    return str(value)


def _get_config():
    config = {
        "token": _setting("RAILWAY_API_TOKEN"),
        "project_id": _setting("RAILWAY_PROJECT_ID"),
        "environment_id": _setting("RAILWAY_ENVIRONMENT_ID"),
        "repo": _setting("RAILWAY_GITHUB_REPO"),
        "branch": _setting("RAILWAY_GITHUB_BRANCH", "main"),
    }
    missing = [key for key, value in config.items() if not value]
    if missing:
        raise ValueError(f"Mangler Railway-innstillinger: {', '.join(missing)}")
    return config


def _execute_query(query, variables):
    response = requests.post(
        RAILWAY_API_URL,
        json={"query": query, "variables": variables},
        headers={"Authorization": f"Bearer {_get_config()['token']}"},
        timeout=30,
    )
    try:
        data = response.json()
    except ValueError:
        data = {}
    if data.get("errors"):
        messages = "; ".join(error.get("message", "ukjent feil") for error in data["errors"])
        raise RuntimeError(f"Railway API-feil: {messages}")
    response.raise_for_status()
    return data["data"]


def make_slug(salon_name):
    text = salon_name.lower().translate(str.maketrans({"æ": "ae", "ø": "o", "å": "a"}))
    slug = re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:20].strip("-")
    if not slug:
        raise ValueError("Salongnavnet må inneholde bokstaver eller tall.")
    return slug


def _create_service(name, source, variables, branch=None):
    config = _get_config()
    data = {
        "projectId": config["project_id"],
        "environmentId": config["environment_id"],
        "name": name,
        "source": source,
        "variables": variables,
    }
    if branch:
        data["branch"] = branch
    query = "mutation($input: ServiceCreateInput!) { serviceCreate(input: $input) { id } }"
    return _execute_query(query, {"input": data})["serviceCreate"]["id"]


def _update_instance(service_id, data):
    query = """
    mutation($serviceId: String!, $environmentId: String, $input: ServiceInstanceUpdateInput!) {
      serviceInstanceUpdate(serviceId: $serviceId, environmentId: $environmentId, input: $input)
    }
    """
    _execute_query(query, {
        "serviceId": service_id,
        "environmentId": _get_config()["environment_id"],
        "input": data,
    })


def _deploy(service_id):
    query = """
    mutation($serviceId: String!, $environmentId: String!) {
      serviceInstanceDeployV2(serviceId: $serviceId, environmentId: $environmentId)
    }
    """
    result = _execute_query(query, {
        "serviceId": service_id,
        "environmentId": _get_config()["environment_id"],
    })
    return result["serviceInstanceDeployV2"]


def wait_for_deployment(service_id, timeout=900):
    """Følger tjenestens nyeste deployment. Eldre blir REMOVED når Railway erstatter dem."""
    query = """
    query($input: DeploymentListInput!) {
      deployments(input: $input, first: 1) { edges { node { id status } } }
    }
    """
    config = _get_config()
    variables = {"input": {
        "projectId": config["project_id"],
        "environmentId": config["environment_id"],
        "serviceId": service_id,
    }}
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        time.sleep(15)
        edges = _execute_query(query, variables)["deployments"]["edges"]
        if not edges:
            continue
        status = edges[0]["node"]["status"]
        logger.info("Tjeneste %s: %s", service_id, status)
        if status == "SUCCESS":
            return
        if status in ("FAILED", "CRASHED", "SKIPPED", "NEEDS_APPROVAL"):
            raise RuntimeError(f"Deployment stoppet med status {status}")
    raise TimeoutError("Deployment ble ikke ferdig i tide.")


def create_database(service_name):
    """Oppretter MySQL 8 med eget passord og varig volum. Returnerer service-ID."""
    service_id = _create_service(service_name, {"image": "mysql:8"}, {
        "MYSQL_ROOT_PASSWORD": secrets.token_urlsafe(32),
        "MYSQL_DATABASE": "railway",
        "MYSQLHOST": "${{RAILWAY_PRIVATE_DOMAIN}}",
        "MYSQLPORT": "3306",
        "MYSQLUSER": "root",
        "MYSQLPASSWORD": "${{MYSQL_ROOT_PASSWORD}}",
        "MYSQLDATABASE": "${{MYSQL_DATABASE}}",
    })
    config = _get_config()
    _execute_query(
        "mutation($input: VolumeCreateInput!) { volumeCreate(input: $input) { id } }",
        {"input": {
            "projectId": config["project_id"],
            "environmentId": config["environment_id"],
            "serviceId": service_id,
            "mountPath": "/var/lib/mysql",
        }},
    )
    _update_instance(service_id, {"startCommand": MYSQL_START})
    return service_id


def create_app_service(service_name, db_service_name, contact_email, admin_password):
    """Oppretter Django-tjenesten med referanser til databasen. Returnerer service-ID."""
    variables = {
        key: f"${{{{{db_service_name}.{key}}}}}"
        for key in ("MYSQLHOST", "MYSQLPORT", "MYSQLUSER", "MYSQLPASSWORD", "MYSQLDATABASE")
    }
    variables.update({key: _setting(key) for key in SHARED_EMAIL_KEYS if _setting(key)})
    variables.update({
        "DJANGO_SECRET_KEY": secrets.token_urlsafe(50),
        "DJANGO_SUPERUSER_USERNAME": "admin",
        "DJANGO_SUPERUSER_EMAIL": contact_email,
        "DJANGO_SUPERUSER_PASSWORD": admin_password,
        "CONTACT_EMAIL": contact_email,
        "RUN_WORKER": "1",
        "PORT": str(APP_PORT),
    })
    config = _get_config()
    return _create_service(service_name, {"repo": config["repo"]}, variables, config["branch"])


def create_domain(service_id):
    query = "mutation($input: ServiceDomainCreateInput!) { serviceDomainCreate(input: $input) { domain } }"
    result = _execute_query(query, {"input": {
        "environmentId": _get_config()["environment_id"],
        "serviceId": service_id,
        "targetPort": APP_PORT,
    }})
    return f"https://{result['serviceDomainCreate']['domain']}"


def generate_customer_environment(salon_name, contact_email):
    """Oppretter et isolert miljø for en ny salong. Returnerer URL, innlogging og service-ID-er."""
    app_service_id = None
    db_service_id = None
    try:
        slug = f"{make_slug(salon_name)}-{secrets.token_hex(2)}"
        db_name = f"{slug}-db"
        admin_password = secrets.token_urlsafe(16)

        db_service_id = create_database(db_name)
        _deploy(db_service_id)
        wait_for_deployment(db_service_id)

        app_service_id = create_app_service(f"{slug}-app", db_name, contact_email, admin_password)
        # Domenet må finnes før utrulling, ellers mangler RAILWAY_PUBLIC_DOMAIN i Django.
        url = create_domain(app_service_id)
        _deploy(app_service_id)
        wait_for_deployment(app_service_id)

        return {
            "success": True,
            "url": url,
            "admin_username": "admin",
            "admin_password": admin_password,
            "app_service_id": app_service_id,
            "db_service_id": db_service_id,
            "message": f"Miljøet for {salon_name} er klart.",
        }
    except Exception as exc:
        logger.exception("Feil under opprettelse av miljø for %s", salon_name)
        return {
            "success": False,
            "error": str(exc),
            "app_service_id": app_service_id,
            "db_service_id": db_service_id,
        }