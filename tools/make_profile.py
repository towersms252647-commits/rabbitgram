"""Временный профиль подписи: make_profile.py <config.json> <сертификат .cer> <куда записать .mobileprovision>.

Готовый профиль из репозитория Telegram истёк 30.10.2026. Этот нужен только для прохождения сборки,
на iPhone он не действует: перед установкой IPA подписывают заново.
"""
import datetime
import json
import plistlib
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

config = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
certificate = Path(sys.argv[2]).read_bytes()
team, bundle = config["team_id"], config["bundle_id"]
now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None, microsecond=0)
profile = {
    "AppIDName": "RabbitGram",
    "ApplicationIdentifierPrefix": [team],
    "CreationDate": now - datetime.timedelta(days=1),
    "DeveloperCertificates": [certificate],
    "Entitlements": {
        "application-identifier": f"{team}.{bundle}",
        "aps-environment": "production",
        "com.apple.developer.team-identifier": team,
        "com.apple.security.application-groups": [f"group.{bundle}"],
        "get-task-allow": False,
        "keychain-access-groups": [f"{team}.*"],
    },
    "ExpirationDate": now + datetime.timedelta(days=365),
    "Name": "RabbitGram build",
    "Platform": ["iOS"],
    "TeamIdentifier": [team],
    "TeamName": "Build only",
    "TimeToLive": 366,
    "UUID": str(uuid.uuid4()),
    "Version": 1,
}
with tempfile.TemporaryDirectory() as directory:
    tmp = Path(directory)
    (tmp / "req.cnf").write_text("[req]\nprompt=no\ndistinguished_name=dn\n[dn]\nCN=RabbitGram build profile\n")
    (tmp / "profile.plist").write_bytes(plistlib.dumps(profile))
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "365", "-config", "req.cnf",
                    "-keyout", "key.pem", "-out", "cert.pem"], cwd=tmp, check=True, capture_output=True)
    subprocess.run(["openssl", "smime", "-sign", "-binary", "-nodetach", "-outform", "der", "-in", "profile.plist",
                    "-signer", "cert.pem", "-inkey", "key.pem", "-out", "out.mobileprovision"], cwd=tmp, check=True)
    Path(sys.argv[3]).write_bytes((tmp / "out.mobileprovision").read_bytes())
print("Профиль создан:", sys.argv[3])
