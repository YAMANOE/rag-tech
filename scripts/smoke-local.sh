#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

# Warm up backend auth/regulation endpoints before pytest.
docker compose exec -T \
  -e REGTECH_BACKEND_URL=http://127.0.0.1:8001 \
  nGQL python -c '
import os, time, httpx
base = os.environ["REGTECH_BACKEND_URL"]
deadline = time.time() + 180
last_err = None
while time.time() < deadline:
    try:
        with httpx.Client(base_url=base, timeout=90.0, follow_redirects=True) as c:
            r = c.post("/api/v1/auth/login", json={"email":"superadmin@regtech.gov.jo","password":"SuperAdmin123!"})
            if r.status_code == 200:
                token = r.json().get("accessToken")
                if token:
                    c.headers.update({"Authorization": f"Bearer {token}"})
                    rr = c.get("/api/v1/regulations")
                    if rr.status_code == 200:
                        print("smoke_warmup_ok")
                        raise SystemExit(0)
            last_err = f"login={r.status_code}"
    except Exception as exc:  # noqa: BLE001
        last_err = str(exc)
    time.sleep(3)
raise SystemExit(f"smoke_warmup_failed: {last_err}")
'

docker compose exec -T \
  -e REGTECH_FRONTEND_URL=http://front_end:3000 \
  -e REGTECH_BACKEND_URL=http://127.0.0.1:8001 \
  nGQL pytest /app/tests/smoke -q
