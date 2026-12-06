# Deploys vercel/ to Vercel production as project "node-kiosk". Needs VERCEL_TOKEN (and VERCEL_TEAM_ID for a team).
import json, os, sys, time, urllib.request
here = os.path.dirname(os.path.abspath(__file__))
root = os.path.join(here, '..', 'vercel')
files = []
for d, _, fs in os.walk(root):
    for f in fs:
        path = os.path.join(d, f)
        files.append({'file': os.path.relpath(path, root), 'data': open(path).read()})
team = os.environ.get('VERCEL_TEAM_ID')
q = '?skipAutoDetectionConfirmation=1' + ('&teamId=' + team if team else '')
body = {'name': os.environ.get('VERCEL_PROJECT', 'node-kiosk'), 'files': files, 'target': 'production',
        'projectSettings': {'framework': None, 'buildCommand': None, 'outputDirectory': None}}
req = urllib.request.Request('https://api.vercel.com/v13/deployments' + q, json.dumps(body).encode(),
                             {'Authorization': 'Bearer ' + os.environ['VERCEL_TOKEN'], 'Content-Type': 'application/json'})
try:
    j = json.load(urllib.request.urlopen(req))
except urllib.error.HTTPError as e:
    sys.exit('deploy failed: %s %s' % (e.code, e.read().decode()[:400]))
print('deployment', j['id'], j.get('readyState'), 'https://' + j['url'])
print('aliases', j.get('alias'))
