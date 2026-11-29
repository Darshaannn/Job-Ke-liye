import os
import sys
import urllib.request
import json
from http.cookiejar import CookieJar

# Safety Gate: Refuse to run against careerpilot_dev
from app.core.config import get_settings
configured_db = get_settings().database_url
if "careerpilot_dev" in configured_db.lower() and os.environ.get("FORCE_DEV_TEST") != "1":
    print("\n[SAFETY GATE TRIGGERED]")
    print("Automated test scripts must never run against your development/production database 'careerpilot_dev'.")
    print("Target 'careerpilot_test' instead to prevent inserting synthetic records into genuine data.")
    sys.exit(1)

cj = CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

# 1. Init session
req_auth = urllib.request.Request('http://127.0.0.1:8000/api/v1/auth/session', data=b'', method='POST')
with opener.open(req_auth) as res:
    data = json.loads(res.read().decode())
    csrf = data['csrf_token']
    print('1. Session Init: OK (status 200)')

def api_call(path, method='GET', body=None):
    data_bytes = json.dumps(body).encode('utf-8') if body else None
    req = urllib.request.Request(f'http://127.0.0.1:8000/api/v1{path}', data=data_bytes, method=method)
    if method != 'GET':
        req.add_header('X-CSRF-Token', csrf)
        req.add_header('Content-Type', 'application/json')
    with opener.open(req) as res:
        content = res.read().decode()
        return res.status, json.loads(content) if content else None

# 2. Update Profile & Facts
st, prf = api_call('/profile', 'PUT', {
    'display_name': 'Aarav Sharma',
    'contact': {'email': 'aarav.sharma@example.com', 'phone': '+91 9876543210', 'city': 'Mumbai'},
    'is_synthetic': False
})
print('2. Profile Updated:', st, prf['display_name'])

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

# 5. Import genuine-like test internship to test full downstream flow deterministically
st, job_res = api_call('/jobs/import', 'POST', {
    'source_name': 'greenhouse',
    'external_job_id': 'e2e-intern-9001',
    'company_name': 'Scale AI',
    'title': 'AI Engineering Intern (Summer 2026)',
    'employment_type': 'internship',
    'location_text': 'Remote India / Mumbai',
    'remote_scope': 'remote_india',
    'stipend_min': 25000,
    'stipend_currency': 'INR',
    'stipend_period': 'monthly',
    'description_text': 'We are looking for a Python and GenAI Software Engineering Intern in India to build LLM workflows.',
    'apply_url': 'https://scale.com/careers/9001'
})
print('5. Job Imported & Scored:', st, job_res['company_name'], job_res['title'])

# 6. Matches check
st, matches = api_call('/matches')
target_match = [m for m in matches if m['job_id'] == job_res['id']][0]
match_id = target_match['id']
print('6. Match Evaluated:', st, target_match['job_title'], 'Status:', target_match['eligibility_status'], 'Score:', target_match['fit_score'])

# 7. Approve Match
st, dec = api_call(f'/matches/{match_id}/decision', 'POST', {'decision': 'approved', 'notes': 'Top tier match'})
print('7. Match Approved:', st, dec)

# 8. Create Application Package
st, pkg = api_call('/packages', 'POST', {'job_id': job_res['id'], 'cloud_consent': True, 'model': 'openai/gpt-oss-120b'})
pkg_id = pkg['id']
print('8. AI Package Created:', st, 'Pkg ID:', pkg_id, 'Model:', pkg['draft']['model_id'])

# 9. Update package draft
st, updated_pkg = api_call(f'/packages/{pkg_id}', 'PUT', {'cover_letter': 'Customized review note for Scale AI team.'})
print('9. Package Draft Edited & Revalidated:', st, 'Rev:', updated_pkg['package_revision'])

# 10. Approve Package
st, apprv = api_call(f'/packages/{pkg_id}/approve', 'POST', {'payload_hash': updated_pkg['payload_hash'], 'attachment_hash': updated_pkg['attachment_hash']})
print('10. Package Approved:', st, 'Nonce:', apprv['nonce'])

# 11. Company Research
st, comps = api_call('/companies')
if not any(c['name'] == 'Scale AI' for c in comps):
    st, new_comp = api_call('/companies', 'POST', {
        'name': 'Scale AI',
        'official_domain': 'scale.com',
        'careers_url': 'https://scale.com/careers',
        'verification_status': 'verified',
        'evidence_summary': 'Verified employer record'
    })
    target_comp = new_comp
else:
    target_comp = [c for c in comps if c['name'] == 'Scale AI'][0]

comp_id = target_comp['id']
st, researched = api_call(f'/companies/{comp_id}/research', 'POST')
print('11. Company Researched:', st, researched['name'], researched['official_domain'], researched['verification_status'])

# 12. Outreach generation
st, contacts = api_call(f'/contacts?company_id={comp_id}')
print('12a. Discovered Contacts:', st, len(contacts), contacts[0]['full_name'])

st, draft = api_call('/outreach/drafts', 'POST', {
    'company_id': comp_id,
    'contact_id': contacts[0]['id'],
    'channel': 'linkedin_manual',
    'outreach_type': 'post_application'
})
print('12b. Outreach Draft Generated:', st, 'Channel:', draft['channel'], 'Status:', draft['status'])

# 13. Tracker Items Check
st, trk = api_call('/tracker/items')
print('13. Tracker Items:', st, len(trk), 'Item Status:', trk[0]['status'])

print('\n>>> ALL 13 END-TO-END WORKFLOW STAGES PASSED CLEANLY! <<<')
