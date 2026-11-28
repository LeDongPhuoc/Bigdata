"""Prepare a dataset-only reader and verify the AQL used in a live presentation.

The private login file is ignored by Git. No application-user or dataset documents change.
"""

import json
import secrets
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from arango import ArangoClient

from database.config import Settings

ROOT = Path(__file__).resolve().parents[1]
DATASET = "tinix_staging_20261025"


def main():
    operator = Settings.load(ROOT / ".env")
    client = ArangoClient(hosts=operator.url, request_timeout=15)
    system = client.db("_system", username=operator.username, password=operator.password)
    private = ROOT / ".env.presentation"
    created = False
    if private.exists():
        reader = dict(
            line.split("=", 1)
            for line in private.read_text(encoding="utf-8").splitlines()
            if line and not line.startswith("#")
        )
        if reader.get("ARANGO_DATABASE") != DATASET or reader.get("ARANGO_URL") != operator.url:
            raise ValueError("Existing presentation login belongs to another source; unchanged")
    else:
        username, password = "jrn_present_" + uuid4().hex[:12], secrets.token_urlsafe(40)
        system.create_user(username, password=password, active=True)
        try:
            system.update_permission(username, "none", "*")
            system.update_permission(username, "none", "_system")
            system.update_permission(username, "ro", DATASET)
            system.update_permission(username, "ro", DATASET, "*")
            reader = {
                "ARANGO_URL": operator.url,
                "ARANGO_DATABASE": DATASET,
                "ARANGO_USERNAME": username,
                "ARANGO_PASSWORD": password,
            }
            with private.open("x", encoding="utf-8") as handle:
                handle.write("\n".join(f"{k}={v}" for k, v in reader.items()) + "\n")
            created = True
        except BaseException:
            system.delete_user(username)
            raise
    db = client.db(DATASET, username=reader["ARANGO_USERNAME"], password=reader["ARANGO_PASSWORD"])
    marker = db.collection("tn_import_runs").get("source")
    if not marker or marker["status"] != "validated":
        raise ValueError("Source is not validated")
    checks = []
    for specification in json.loads(
        (ROOT / "database/presentation_queries.json").read_text(encoding="utf-8")
    ):
        rows = list(
            db.aql.execute(
                specification["aql"],
                bind_vars=specification["bind"],
                max_runtime=4,
                memory_limit=60000000,
            )
        )
        plan = db.aql.explain(specification["aql"], bind_vars=specification["bind"])
        nodes = sorted({node["type"] for node in plan["nodes"]})
        if specification.get("expected"):
            assert rows == [specification["expected"]], specification["name"]
        if specification.get("expected_plan_node"):
            assert specification["expected_plan_node"] in nodes, specification["name"]
        assert rows, specification["name"]
        checks.append({"query": specification["name"], "rows": len(rows), "plan_nodes": nodes})
    report = {
        "source_version": marker["manifest_sha256"],
        "scope": "Dedicated dataset-only read account, no application database access",
        "reader_created": created,
        "queries": checks,
    }
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = (
        ROOT / "build/tinix-normalization" / f"arango-presentation-{stamp}-{uuid4().hex[:8]}.json"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(report, indent=2) + "\n")
    print(
        json.dumps(
            {
                "queries_passed": len(checks),
                "reader_file": ".env.presentation",
                "password_printed": False,
            }
        )
    )
    client.close()


if __name__ == "__main__":
    main()
