import http.cookiejar
import urllib.request
import json
import time

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

# 1. Auth session
t0 = time.time()
r_auth = opener.open(urllib.request.Request("http://127.0.0.1:8000/api/v1/auth/session", data=b"", method="POST"))
auth_ms = (time.time() - t0) * 1000

# 2. Matches paginated (4825 total)
t0 = time.time()
r_matches = opener.open("http://127.0.0.1:8000/api/v1/matches?page=1&page_size=25")
m_data = json.loads(r_matches.read().decode())
match_ms = (time.time() - t0) * 1000

# 3. Dashboard summary
t0 = time.time()
r_summary = opener.open("http://127.0.0.1:8000/api/v1/dashboard/summary")
s_data = json.loads(r_summary.read().decode())
summ_ms = (time.time() - t0) * 1000

# 4. Queue matches
t0 = time.time()
r_q = opener.open("http://127.0.0.1:8000/api/v1/queue/matches")
q_data = json.loads(r_q.read().decode())
q_ms = (time.time() - t0) * 1000

# 5. Diagnostics
t0 = time.time()
r_diag = opener.open("http://127.0.0.1:8000/api/v1/matches/diagnostics")
diag_data = json.loads(r_diag.read().decode())
diag_ms = (time.time() - t0) * 1000

# 6. AI settings
r_ai = opener.open("http://127.0.0.1:8000/api/v1/ai/settings")
ai_data = json.loads(r_ai.read().decode())

# 7. Gmail status
r_gm = opener.open("http://127.0.0.1:8000/api/v1/oauth/gmail/status")
gm_data = json.loads(r_gm.read().decode())

print(f"Auth Session: {auth_ms:.1f} ms")
print(f"Matches (4825 items, page_size=25): {match_ms:.1f} ms | total={m_data['total']} | counts={m_data['counts']}")
print(f"Dashboard Summary: {summ_ms:.1f} ms | counts={s_data['counts']}")
print(f"Application Queue: {q_ms:.1f} ms | items={len(q_data)}")
print(f"Diagnostics: {diag_ms:.1f} ms | total_internships={diag_data['total_internships']}")
print(f"AI Settings: cloud_ai_consent={ai_data['cloud_ai_consent']} | model={ai_data['selected_model']}")
print(f"Gmail Status: connected={gm_data['connected']} | status={gm_data['status']}")
