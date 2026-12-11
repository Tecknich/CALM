#!/usr/bin/env python3
"""Builds nodegoat.yaml (ZAP Automation Framework plan) for OWASP NodeGoat, an evaluation-only target.
Same scan settings as the Juice Shop rescan (scans/juiceshop-rescan/make_plan.py): ZAP 2.17.1 release rules, only the
rules whose alerts the model handles, strength HIGH, threshold LOW. @@COOKIE@@ is filled in by inner_scan.sh."""
import json
B = 'http://nodegoat:4000'
F = ['Content-Type: application/x-www-form-urlencoded']
GET = ['/', '/login', '/dashboard', '/profile', '/contributions', '/benefits', '/allocations/2', '/allocations/2?threshold=1',
       '/memos', '/learn?url=https://www.khanacademy.org/economics-finance-domain/core-finance/investment-vehicles-tutorial/ira-401ks/v/traditional-iras',
       '/research', '/research?url=https://finance.yahoo.com/quote/&symbol=AAPL', '/tutorial', '/tutorial/a1', '/tutorial/a2',
       '/tutorial/a3', '/tutorial/a4', '/tutorial/a5', '/tutorial/a6', '/tutorial/a7', '/tutorial/a8', '/tutorial/a9',
       '/tutorial/a10', '/tutorial/redos', '/tutorial/ssrf']
BODY = [('/login', 'userName=user1&password=User1_123'),
        ('/profile', 'firstName=John&lastName=Doe&ssn=123-45-6789&dob=1990-01-01&bankAcc=12345678&bankRouting=0198212%23&address=1+Main+St&website=http%3A%2F%2Fexample.com'),
        ('/contributions', 'preTax=2&roth=2&afterTax=2'),
        ('/benefits', 'userId=2&benefitStartDate=2030-01-01'),
        ('/memos', 'memo=hello')]
# /logout destroys the session and a successful /signup replaces it; either would sign the scan out.
EXCLUDE = ['^http://nodegoat:4000/logout.*', '^http://nodegoat:4000/signup.*']
CORE = [40018, 40019, 40020, 40021, 40022, 40024, 40027, 40012, 40026, 6, 7, 20019, 90020, 90037, 90021, 10048]
PERSISTENT = [40016, 40017, 40014]
q = json.dumps


def ascan(rules, minutes, rule_minutes):
    out = ['  - type: activeScan',
           '    parameters: {context: "nodegoat", maxScanDurationInMins: %d, maxRuleDurationInMins: %d, threadPerHost: 2, handleAntiCSRFTokens: true, scanHeadersAllRequests: false}' % (minutes, rule_minutes),
           '    policyDefinition:', '      defaultStrength: high', '      defaultThreshold: "off"', '      rules:']
    return out + ['        - {id: %d, strength: high, threshold: low}' % r for r in rules]


L = ['env:', '  contexts:', '    - name: "nodegoat"', '      urls: ["%s/"]' % B, '      includePaths: ["%s.*"]' % B,
     '      excludePaths: [%s]' % ', '.join(q(x) for x in EXCLUDE),
     '  parameters: {failOnError: false, failOnWarning: false, progressToStdout: true}', 'jobs:',
     '  - type: replacer', '    parameters: {deleteAllRules: true}', '    rules:',
     '      - {description: calm-cookie, matchType: req_header, matchString: Cookie, matchRegex: false, replacementString: "@@COOKIE@@", tokenProcessing: false}',
     '  - type: requestor', '    requests:']
for p in GET:
    L.append('      - ' + q({'url': B + p, 'method': 'GET'}))
for p, body in BODY:
    L.append('      - ' + q({'url': B + p, 'method': 'POST', 'data': body, 'headers': F}))
L += ['  - type: spider', '    parameters: {context: "nodegoat", maxDuration: 5, maxDepth: 10, maxChildren: 0, postForm: true}',
      '  - type: passiveScan-wait', '    parameters: {maxDuration: 10}',
      ] + ascan(CORE, 90, 20) + [
      '  - type: passiveScan-wait', '    parameters: {maxDuration: 10}',
      '  - type: report', '    parameters: {template: traditional-json-plus, reportDir: /out, reportFile: alerts-core}',
      ] + ascan(PERSISTENT, 30, 15) + [
      '  - type: passiveScan-wait', '    parameters: {maxDuration: 10}',
      '  - type: report', '    parameters: {template: traditional-json-plus, reportDir: /out, reportFile: alerts}',
      '  - type: report', '    parameters: {template: traditional-json, reportDir: /out, reportFile: alerts-plain}']
open('nodegoat.yaml', 'w').write('\n'.join(L) + '\n')
print(len(GET) + len(BODY), 'seed requests')
