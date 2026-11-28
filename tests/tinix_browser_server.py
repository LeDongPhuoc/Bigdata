"""Disposable authenticated API for browser checks; reads full Tinix, writes only its owned DB."""

import json
import os
import secrets
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from arango import ArangoClient

from backend.app import create_app
from backend.core.config import AppSettings
from backend.core.provisioning import provision_runtime_user
from backend.core.security import hash_password
from backend.modules.auth.repository import AuthRepository
from database.config import Settings
from database.connection import connect
from database.migrate import migrate
from database.seed import seed


def create():
    settings = Settings.load()
    client = ArangoClient(hosts=settings.url)
    system = client.db("_system", username=settings.username, password=settings.password)
    name = "jrn_e2e_" + uuid4().hex
    password = secrets.token_urlsafe(48)
    config = replace(settings, database=name)
    user_created = False

    def cleanup():
        assert name.startswith("jrn_e2e_") and len(name) == 40
        if user_created:
            system.delete_user(name)
        if system.has_database(name):
            system.delete_database(name)
        client.close()
        print("Owned browser database/user removed", flush=True)

    try:
        db = connect(config, create=True)
        migrate(db)
        seed(db)
        credentials = Path(
            os.environ.get(
                "JRN_DEMO_CREDENTIALS_FILE",
                "build/tinix-normalization/review-browser-credentials.json",
            )
        )
        if credentials.exists():
            assert name.startswith("jrn_e2e_") and len(name) == 40
            password_data = json.loads(credentials.read_text(encoding="utf-8"))
            # Optional report fixtures exist only in this owned disposable DB.
            actors = ("demo_a", "demo_b", "demo_c") if os.environ.get("JRN_DEMO_REPORT_ROLES") == "1" else ("demo_c",)
            for actor in actors:
                AuthRepository(db).insert(
                    {
                        "user_id": f"users/{actor}",
                        "password_hash": hash_password(password_data["password"]),
                    }
                )
        provision_runtime_user(config, name, password)
        user_created = True
        system.update_permission(name, "ro", "tinix_staging_20261025")
        system.update_permission(name, "ro", "tinix_staging_20261025", "*")
        app = create_app(
            AppSettings(
                database=replace(config, username=name, password=password),
                jwt_secret=secrets.token_urlsafe(48),
                tinix_database="tinix_staging_20261025",
            )
        )
        original = app.router.lifespan_context

        @app.get("/health/test-scope")
        def test_scope():
            return {"database": name, "dataset_readonly": True}

        @asynccontextmanager
        async def lifespan(app):
            try:
                async with original(app):
                    yield
            finally:
                cleanup()

        app.router.lifespan_context = lifespan
        return app
    except BaseException:
        cleanup()
        raise
