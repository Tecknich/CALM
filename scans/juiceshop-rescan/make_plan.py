#!/usr/bin/env python3
"""Builds juiceshop-rescan.yaml (ZAP Automation Framework plan). Placeholders @@AUTH@@, @@TOKEN@@ and @@BID@@
are filled in by inner_scan.sh at run time. Same scan settings as the 2026-12-08 scans (make_plans.py), plus a
requestor job that seeds the REST API with a signed-in user's ordinary requests."""
import json
B = 'http://juiceshop:3000'
J = ['Content-Type: application/json']
F = ['Content-Type: application/x-www-form-urlencoded']
GET = ['/rest/products/search?q=apple', '/rest/user/whoami', '/rest/basket/@@BID@@', '/api/BasketItems', '/api/Products',
       '/api/Products/1', '/rest/products/1/reviews', '/api/Feedbacks', '/rest/captcha', '/api/Quantitys', '/api/Deliverys',
       '/api/Deliverys/1', '/api/Addresss', '/api/Cards', '/api/Recycles', '/api/SecurityQuestions', '/api/Complaints',
       '/rest/user/security-question?email=calm@example.com', '/rest/languages', '/rest/memories', '/rest/order-history',
       '/rest/wallet/balance', '/rest/admin/application-version', '/rest/admin/application-configuration',
       '/rest/country-mapping', '/rest/saveLoginIp', '/rest/repeat-notification?challenge=Score%20Board',
       '/rest/continue-code', '/rest/chatbot/status', '/rest/image-captcha', '/rest/2fa/status',
       '/rest/user/authentication-details', '/rest/deluxe-membership', '/rest/track-order/5267-f73dcd000abcc353',
       '/redirect?to=https://github.com/juice-shop/juice-shop', '/ftp', '/ftp/legal.md', '/promotion', '/video',
       '/snippets', '/snippets/loginAdminChallenge', '/profile', '/metrics', '/support/logs', '/encryptionkeys',
       '/api-docs', '/robots.txt', '/.well-known/security.txt', '/rest/products/1/reviews', '/api/Users/@@UID@@',
       '/assets/public/images/uploads/default.svg', '/rest/user/data-export']
BODY = [('POST', '/rest/user/login', {'email': 'calm@example.com', 'password': 'CalmScan#2026'}, J),
        ('POST', '/api/Users', {'email': 'calm2@example.com', 'password': 'CalmScan#2026', 'passwordRepeat': 'CalmScan#2026',
                                'securityQuestion': {'id': 1, 'question': 'Your eldest siblings middle name?'}, 'securityAnswer': 'calm'}, J),
        ('POST', '/api/BasketItems', {'ProductId': 1, 'BasketId': '@@BID@@', 'quantity': 1}, J),
        ('PUT', '/rest/products/1/reviews', {'message': 'Tasty', 'author': 'calm@example.com'}, J),
        ('PATCH', '/rest/products/reviews', {'id': 'none', 'message': 'Tasty'}, J),
        ('POST', '/rest/products/reviews', {'id': 'none'}, J),
        ('POST', '/api/Complaints', {'UserId': '@@UID@@', 'message': 'Late delivery'}, J),
        ('POST', '/api/Addresss', {'country': 'US', 'fullName': 'Calm Scan', 'mobileNum': 5551234567, 'zipCode': '21218',
                                  'streetAddress': '1 Main St', 'city': 'Baltimore', 'state': 'MD'}, J),
        ('POST', '/api/Cards', {'fullName': 'Calm Scan', 'cardNum': 4111111111111111, 'expMonth': '1', 'expYear': '2090'}, J),
        ('POST', '/rest/chatbot/respond', {'action': 'query', 'query': 'hello'}, J),
        ('POST', '/rest/user/data-export', {'format': '1'}, J),
        ('POST', '/b2b/v2/orders', {'cid': 'calm', 'orderLinesData': '[]'}, J),
        ('POST', '/rest/memories', None, None),
        ('POST', '/profile/image/url', 'imageUrl=http%3A%2F%2Fjuiceshop%3A3000%2Fassets%2Fpublic%2Fimages%2Fuploads%2Fdefault.svg', F),
        ('POST', '/profile', 'username=calm', F)]
EXCLUDE = ['.*/api/Challenges.*', '.*score-board.*', '.*/socket.io/.*', '.*/rest/user/change-password.*',
           '.*/rest/user/erasure-request.*', '.*/rest/user/reset-password.*', '.*/dataerasure.*', '.*/rest/2fa/(setup|disable).*',
           # Recursive spider junk (relative asset links resolved under SPA fallback routes, and file paths from stack traces)
           '^http://juiceshop:3000/assets/(.*/)?assets/.*', '^http://juiceshop:3000/(profile|b2b|support)/(.*/)?assets/.*',
           '^http://juiceshop:3000/juice-shop/.*']
q = json.dumps


# Active rules. Only rules whose alerts the model handles are on (as in the Benchmark plan); alerts of other rules were
# never labeled in any app. CORE runs first and is reported (alerts-core) before PERSISTENT starts, because the
# persistent-XSS spider (40016) filled a 96 GB disk with ZAP session data on 2026-12-09.
CORE = [40018, 40019, 40020, 40021, 40022, 40024, 40027, 40012, 40026, 6, 7, 20019, 90020, 90037, 90021, 10048]
PERSISTENT = [40016, 40017, 40014]


def ascan(rules, minutes, rule_minutes):
    out = ['  - type: activeScan',
           '    parameters: {context: "juiceshop", maxScanDurationInMins: %d, maxRuleDurationInMins: %d, threadPerHost: 1, delayInMs: 8, handleAntiCSRFTokens: true, scanHeadersAllRequests: false}' % (minutes, rule_minutes),
           '    policyDefinition:', '      defaultStrength: high', '      defaultThreshold: "off"', '      rules:']
    return out + ['        - {id: %d, strength: high, threshold: low}' % r for r in rules]


L = ['env:', '  contexts:', '    - name: "juiceshop"', '      urls: ["%s/"]' % B, '      includePaths: ["%s.*"]' % B,
     '      excludePaths: [%s]' % ', '.join(q(x) for x in EXCLUDE),
     '  parameters: {failOnError: false, failOnWarning: false, progressToStdout: true}', 'jobs:',
     '  - type: replacer', '    parameters: {deleteAllRules: true}', '    rules:',
     '      - {description: calm-auth, matchType: req_header, matchString: Authorization, matchRegex: false, replacementString: "@@AUTH@@", tokenProcessing: false}',
     '      - {description: calm-cookie, matchType: req_header, matchString: Cookie, matchRegex: false, replacementString: "token=@@TOKEN@@", tokenProcessing: false}',
     '  - type: requestor', '    requests:']
for p in GET:
    L.append('      - ' + q({'url': B + p, 'method': 'GET'}))
for m, p, body, h in BODY:
    r = {'url': B + p, 'method': m}
    if body is not None:
        r['data'] = body if isinstance(body, str) else json.dumps(body)
        r['headers'] = h
    L.append('      - ' + q(r))
L += ['  - type: spider', '    parameters: {context: "juiceshop", maxDuration: 10, maxDepth: 10, maxChildren: 0, postForm: true}',
      '  - type: spiderAjax', '    parameters: {context: "juiceshop", maxDuration: 8, browserId: firefox-headless, numberOfBrowsers: 2}',
      '  - type: passiveScan-wait', '    parameters: {maxDuration: 10}',
      ] + ascan(CORE, 240, 40) + [
      '  - type: passiveScan-wait', '    parameters: {maxDuration: 10}',
      '  - type: report', '    parameters: {template: traditional-json-plus, reportDir: /out, reportFile: alerts-core}',
      '  - type: report', '    parameters: {template: traditional-json, reportDir: /out, reportFile: alerts-core-plain}',
      ] + ascan(PERSISTENT, 60, 30) + [
      '  - type: passiveScan-wait', '    parameters: {maxDuration: 10}',
      '  - type: report', '    parameters: {template: traditional-json-plus, reportDir: /out, reportFile: alerts}',
      '  - type: report', '    parameters: {template: traditional-json, reportDir: /out, reportFile: alerts-plain}']
open('juiceshop-rescan.yaml', 'w').write('\n'.join(L) + '\n')
print(len(GET) + len(BODY), 'seed requests')
