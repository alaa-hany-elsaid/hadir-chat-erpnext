#!/usr/bin/env bash
# End-to-end pairing test: a real ERPNext site (Docker) pairs with tools/fake_engine.py, which signs back
# in with the received API key and secret before answering, like Hadir Chat's engine does.
#
#   CONTAINER=<bench container> SITE=<site> FAKE_URL=https://fake-engine.test tools/e2e_pair.sh
#
# Needs: hadir_erpnext installed on SITE, the site served by the same container on port 8000 (its
# get_url() reachable from that container), and FAKE_URL an https name the container trusts that
# reaches port 9100 of that same container. Prints OUT: lines only; keys are never printed.
set -euo pipefail
: "${CONTAINER:?bench container}" "${SITE:?site}" "${FAKE_URL:?https address of the fake engine}"
here="$(cd "$(dirname "$0")" && pwd)"
docker cp "$here/fake_engine.py" "$CONTAINER:/tmp/fake_engine.py" >/dev/null
docker exec "$CONTAINER" sh -c "python3 -c \"import os,signal
for p in os.listdir('/proc'):
    try:
        c = open('/proc/%s/cmdline' % p, 'rb').read()
    except OSError:
        continue
    if p.isdigit() and b'fake_engine.py' in c:
        os.kill(int(p), signal.SIGTERM)\"" || true
docker exec "$CONTAINER" sh -c 'rm -f /tmp/fake_engine.log; (python3 /tmp/fake_engine.py --port 9100 --log /tmp/fake_engine.log >/dev/null 2>&1 &)'
sleep 2
docker exec "$CONTAINER" bash -lc "cd /home/frappe/frappe-bench && bench --site $SITE set-config hadir_chat_engine_url $FAKE_URL >/dev/null"
cat > /tmp/hadir_e2e_$$.py <<'PY'
import sys
import frappe
frappe.init(site=sys.argv[1], sites_path='.')
frappe.connect()
from urllib.parse import urlsplit
from hadir_erpnext import pairing
print('OUT: host=' + urlsplit(pairing.engine_url()).netloc)
frappe.set_user('Administrator')
if not frappe.db.exists('User', 'staff1@demo-shop.example'):
    frappe.get_doc({'doctype': 'User', 'email': 'staff1@demo-shop.example', 'first_name': 'Demo Staff', 'user_type': 'System User',
                    'send_welcome_email': 0, 'roles': [{'role': 'Sales User'}]}).insert(ignore_permissions=True)
    frappe.db.commit()
keys = lambda: sum(1 for u in (pairing.AI_USER, pairing.BOT_USER) if frappe.db.get_value('User', u, 'api_key'))
if pairing.is_paired():
    pairing.do_unpair(); frappe.db.commit()
before = keys()
try:
    pairing.do_pair('HEP-FAKEREFUSE')
    print('OUT: refused pairing=unexpectedly ok')
except Exception as e:
    print('OUT: refused pairing=refused (%s)' % type(e).__name__)
frappe.db.rollback()
print('OUT: keys before=%s after refusal=%s (must be equal)' % (before, keys()))
try:
    pairing.do_pair('HEP-FAKE0001')
    print('OUT: pairing=ok paired=%s' % pairing.is_paired())
except Exception as e:
    print('OUT: pairing=failed %s' % type(e).__name__)
frappe.db.commit()
print('OUT: helper keys kept=%s' % keys())
# The background job that links employees (a worker runs it on a real site; run here directly).
pairing.push_members_job()
frappe.db.commit()
roles = frappe.get_roles(pairing.BOT_USER)
print('OUT: automation roles=%s' % sorted(r for r in roles if r not in ('All', 'Guest', 'Desk User')))
PY
docker cp /tmp/hadir_e2e_$$.py "$CONTAINER:/tmp/hadir_e2e.py" >/dev/null; rm -f /tmp/hadir_e2e_$$.py
docker exec "$CONTAINER" bash -lc "cd /home/frappe/frappe-bench/sites && ../env/bin/python /tmp/hadir_e2e.py $SITE" 2>/dev/null | grep -o 'OUT:.*' || true
docker exec -u 0 "$CONTAINER" sh -c 'rm -f /tmp/hadir_e2e.py /tmp/fake_engine.py' || true
docker exec "$CONTAINER" sh -c 'cat /tmp/fake_engine.log 2>/dev/null' | sed 's/^/OUT: engine saw /'
docker exec "$CONTAINER" sh -c "python3 -c \"import os,signal
for p in os.listdir('/proc'):
    try:
        c = open('/proc/%s/cmdline' % p, 'rb').read()
    except OSError:
        continue
    if p.isdigit() and b'fake_engine.py' in c:
        os.kill(int(p), signal.SIGTERM)\"" || true
docker exec -u 0 "$CONTAINER" sh -c 'rm -f /tmp/fake_engine.py /tmp/fake_engine.log' || true
# Leave the site on the fake engine: an empty address means the production engine, and a site still
# paired with the fake engine would then send its calls there (2026-12-29: screenshots after this test).
echo "OUT: the site stays on $FAKE_URL; point it elsewhere only on purpose" 
