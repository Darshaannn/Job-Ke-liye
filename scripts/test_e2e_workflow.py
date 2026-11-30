import os
import sys
from pathlib import Path
import urllib.request
import json
from http.cookiejar import CookieJar

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Hard Safety Gate: Refuse dev DB completely and remove any unsafe override
from app.core.config import get_settings
configured_db = get_settings().database_url
if "careerpilot_test" not in configured_db.lower():
    print("\n[STRICT SAFETY GATE TRIGGERED]")
    print(f"DATABASE_URL is set to '{configured_db}'.")
    print("Automated test scripts must strictly run against 'careerpilot_test'.")
    print("Set DATABASE_URL=postgresql+psycopg://careerpilot_app:CHANGE_ME@127.0.0.1:5432/careerpilot_test to run.")
    sys.exit(1)

# Dedicated isolated test server port (8001 by default, or TEST_SERVER_PORT)
TEST_PORT = os.environ.get("TEST_SERVER_PORT", "8001")
BASE_URL = f"http://127.0.0.1:{TEST_PORT}/api/v1"

# Verify that the server on TEST_PORT is running and connected to test DB
try:
    with urllib.request.urlopen(f"http://127.0.0.1:{TEST_PORT}/health/ready", timeout=5.0) as res:
        health_data = json.loads(res.read().decode())
        if health_data.get("status") != "ready":
            print(f"[ERROR] Test server at port {TEST_PORT} is not ready.")
            sys.exit(1)
        db_name = health_data.get("database", "")
        if "test" not in db_name.lower():
            print(f"\n[FATAL TEST ISOLATION FAILURE] Server on port {TEST_PORT} is connected to database '{db_name}', NOT a test database!")
            print("Refusing to run tests against non-test database.")
            sys.exit(1)
except Exception as e:
    print(f"\n[TEST SERVER CHECK FAILED]")
    print(f"Could not connect to isolated test server on port {TEST_PORT}: {e}")
    print(f"Ensure the test server is started with: $env:DATABASE_URL='...careerpilot_test'; python -m uvicorn app.main:app --port {TEST_PORT}")
    sys.exit(1)

cj = CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

# 1. Init session
req_auth = urllib.request.Request(f'{BASE_URL}/auth/session', data=b'', method='POST')
with opener.open(req_auth) as res:
    data = json.loads(res.read().decode())
    csrf = data['csrf_token']
    print(f'1. Session Init on Port {TEST_PORT}: OK (status 200)')

def api_call(path, method='GET', body=None):
    data_bytes = json.dumps(body).encode('utf-8') if body else None
    req = urllib.request.Request(f'{BASE_URL}{path}', data=data_bytes, method=method)
    if method != 'GET':
        req.add_header('X-CSRF-Token', csrf)
        req.add_header('Content-Type', 'application/json')
    with opener.open(req) as res:
        content = res.read().decode()
        return res.status, json.loads(content) if content else None

# 2. Update Profile & Facts (Strictly Synthetic Candidate with is_synthetic=True)
st, prf = api_call('/profile', 'PUT', {
    'display_name': 'Synthetic Test Student',
    'contact': {'email': 'test.synthetic@example.com', 'phone': '+91 0000000000', 'city': 'Mumbai'},
    'is_synthetic': True
})
print('2. Profile Updated (Synthetic):', st, prf['display_name'])

st, fct = api_call('/facts', 'POST', {'category': 'technical_skills', 'fact_key': 'programming_languages', 'value': 'Python, TypeScript, React, SQL'})
print('2b. Fact Added:', st, fct['fact_key'])

# 3. Update Preferences
st, prf = api_call('/preferences', 'PUT', {
    'target_roles': ['sde', 'full_stack', 'python_backend', 'genai_llm', 'ai_engineering'],
    'min_stipend_amount': 7000,
    'stipend_currency': 'INR',
    'stipend_period': 'monthly',
    'flag_unknown_stipend': True,
    'allowed_locations': ['mumbai_onsite', 'mumbai_hybrid', 'remote_india', 'international_remote_india_eligible'],
    'daily_application_limit': 5,
    'internship_duration': '3_months',
    'joining_availability': 'immediate',
    'posting_freshness_days': 30
})
print('3. Preferences Saved:', st, prf['target_roles'], 'Stipend:', prf['min_stipend_amount'])

# 4. Sources Check
st, srcs = api_call('/sources')
print('4. Sources Count:', st, len(srcs))

# 5. Import synthetic test job in isolated test DB
st, job_res = api_call('/jobs/import', 'POST', {
    'source_name': 'test_synthetic',
    'external_job_id': 'e2e-synthetic-9001',
    'company_name': 'Test Synthetic Lab',
    'title': 'AI Engineering Intern (Summer 2026)',
    'employment_type': 'internship',
    'location_text': 'Remote India / Mumbai',
    'remote_scope': 'remote_india',
    'stipend_min': 25000,
    'stipend_currency': 'INR',
    'stipend_period': 'monthly',
    'description_text': 'Synthetic test vacancy for pipeline verification.',
    'apply_url': 'https://example.com/test-intern/9001'
})
print('5. Job Imported & Scored:', st, job_res['company_name'], job_res['title'])

# 6. Matches check
st, matches_resp = api_call('/matches?include_test=true&page_size=100&search=Test+Synthetic+Lab')
match_items = matches_resp['items'] if isinstance(matches_resp, dict) else matches_resp
target_match = [m for m in match_items if m['job_id'] == job_res['id']][0]
match_id = target_match['id']
print('6. Match Evaluated:', st, target_match['job_title'], 'Status:', target_match['eligibility_status'], 'Score:', target_match['fit_score'])

# 7. Approve Match
st, dec = api_call(f'/matches/{match_id}/decision', 'POST', {'decision': 'approved', 'notes': 'Synthetic test approval'})
print('7. Match Approved:', st, dec)

# 8. Test Quality Gate: Verify synthetic profile blocks real package creation
try:
    api_call('/packages', 'POST', {'job_id': job_res['id'], 'cloud_consent': False, 'model': 'deterministic_template_v1'})
    print("[ERROR] Synthetic profile was allowed to create application package!")
    sys.exit(1)
except urllib.error.HTTPError as exc:
    if exc.code == 403:
        print('8a. Data Quality Gate Verified: Synthetic profile correctly blocked from application generation (HTTP 403)')
    else:
        raise

# 8b. Now configure verified test profile in test DB to verify package pipeline
st, prf = api_call('/profile', 'PUT', {
    'display_name': 'Verified Test Student',
    'contact': {'email': 'verified.test@example.com', 'phone': '+91 0000000000', 'city': 'Mumbai'},
    'is_synthetic': False
})
print('8b. Profile Verified for Pipeline Testing:', st, prf['display_name'])

st, pkg = api_call('/packages', 'POST', {'job_id': job_res['id'], 'cloud_consent': False, 'model': 'deterministic_template_v1'})
pkg_id = pkg['id']
print('8c. Offline Template Package Created:', st, 'Pkg ID:', pkg_id, 'Model:', pkg['draft']['model_id'])

# 9. Update package draft
st, updated_pkg = api_call(f'/packages/{pkg_id}', 'PUT', {'cover_letter': 'Customized review note for test team.'})
print('9. Package Draft Edited & Revalidated:', st, 'Rev:', updated_pkg['package_revision'])

# 10. Approve Package
st, apprv = api_call(f'/packages/{pkg_id}/approve', 'POST', {'payload_hash': updated_pkg['payload_hash'], 'attachment_hash': updated_pkg['attachment_hash']})
print('10. Package Approved:', st, 'Nonce:', apprv['nonce'])

# 10b. Manual Handoff Execution
import uuid
st, exec_res = api_call('/applications/execute', 'POST', {
    'package_id': pkg_id,
    'approval_nonce': apprv['nonce'],
    'idempotency_key': f'e2e-{uuid.uuid4().hex[:16]}',
    'source_name': 'linkedin',
    'manual_confirmed': True,
})
print('10b. Manual Handoff Executed:', st, exec_res['status'], exec_res['proof_kind'])

# 11. Company Research
st, comps = api_call('/companies')
if not any(c['name'] == 'Test Synthetic Lab' for c in comps):
    st, new_comp = api_call('/companies', 'POST', {
        'name': 'Test Synthetic Lab',
        'official_domain': 'example.com',
        'careers_url': 'https://example.com/careers',
        'verification_status': 'verified',
        'evidence_summary': 'Verified test employer record'
    })
    target_comp = new_comp
else:
    target_comp = [c for c in comps if c['name'] == 'Test Synthetic Lab'][0]

comp_id = target_comp['id']
st, researched = api_call(f'/companies/{comp_id}/research', 'POST')
print('11. Company Researched:', st, researched['name'], researched['official_domain'], researched['verification_status'])

# 12. Manual verified contact addition (reuse if already present in test DB)
st, contacts = api_call(f'/contacts?company_id={comp_id}')
existing_contacts = [c for c in contacts if c.get('company_id') == comp_id and not c.get('opted_out')]
if existing_contacts:
    contact = existing_contacts[0]
    print('12a. Verified Contact Reused:', st, contact['full_name'])
else:
    st, contact = api_call('/contacts', 'POST', {
        'company_id': comp_id,
        'full_name': 'Test Recruiting Partner',
        'role_title': 'Talent Lead',
        'email': 'recruiting@example.com',
        'source_url': 'https://example.com/team',
        'is_verified_hiring_contact': True
    })
    print('12a. Verified Contact Added:', st, contact['full_name'])

st, draft = api_call('/outreach/drafts', 'POST', {
    'company_id': comp_id,
    'contact_id': contact['id'],
    'channel': 'linkedin_manual',
    'outreach_type': 'post_application'
})
print('12b. Outreach Draft Generated:', st, 'Channel:', draft['channel'], 'Status:', draft['status'])

# 13. Tracker Items & Follow-Up Reminder Check
st, trk = api_call('/tracker/items')
print('13. Tracker Items:', st, len(trk), 'Item Status:', trk[0]['status'])

st, trk_upd = api_call(f"/tracker/items/{match_id}/status", 'PUT', {
    'status': 'Applied - user reported',
    'notes': 'E2E manual handoff confirmed',
})
print('13b. Tracker Status Updated:', st, trk_upd['status'])

st, rems = api_call('/reminders?status=pending')
print('13c. Auto Follow-Up Reminders:', st, len(rems))

print('\n>>> ALL TEST PIPELINE STAGES PASSED IN ISOLATED TEST ENVIRONMENT! <<<')
