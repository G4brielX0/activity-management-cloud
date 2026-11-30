"""Evaluate ZAP's traditional JSON report without printing raw evidence."""
import json
import sys
from collections import Counter
from pathlib import Path

TARGET = "http://activity-zap:8000"


def evaluate(report):
    sites = report["site"]
    if not isinstance(sites, list) or not sites:
        raise ValueError("Missing scanned sites")
    if not any(site.get("@name") == TARGET for site in sites):
        raise ValueError("Expected target missing in scan report")
    counts = Counter()
    for site in sites:
        if site.get("@name") != TARGET:
            raise ValueError("Unexpected scan target")
        alerts = site["alerts"]
        if not isinstance(alerts, list):
            raise ValueError("Malformed alerts list")
        for alert in alerts:
            risk = int(alert["riskcode"])
            if risk not in (0, 1, 2, 3):
                raise ValueError("Unknown risk code")
            counts[risk] += 1
            # Only metadata, never request bodies, cookies, or evidence.
            print(json.dumps({"risk": risk, "rule": alert["pluginid"],
                              "name": alert["name"]}, ensure_ascii=True))
    print("ZAP alert groups:", json.dumps({
        "informational": counts[0], "low": counts[1],
        "medium": counts[2], "high": counts[3]}))
    return 1 if counts[2] or counts[3] else 0


if __name__ == "__main__":
    sys.exit(evaluate(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))))
