"""Deterministic evidence collection guidance; never fetches, scans or changes verdicts."""
def next_evidence(finding):
    issues=set(finding.get('issues',[]));items=[]
    if not finding.get('trigger'):
        items.append('Link the exact ZAP history request and response that triggered this alert. Standard report JSON usually omits them. Inspect Request and Response; obtain an authorized CALM evidence bundle if needed.')
    if finding.get('trigger') and (not finding['trigger'].get('requestHeader') or not finding['trigger'].get('responseHeader')):
        items.append('Preserve the complete request and response headers plus relevant bodies from the exact linked exchange. Inspect Request and Response to identify omitted fields.')
    if 'comparison_controls_missing' in issues:
        items.append('Obtain comparable baseline/control exchanges under the same authorized session and input conditions. A source history reference is not a comparison control. Keep each exchange and its role distinct for human review.')
    if 'redirect_chain_incomplete' in issues:
        items.append('Inspect the redirect response and preserve the subsequent authorized exchanges in order. A Location header alone does not prove the final behavior.')
    if 'possibly_unrelated_cookie_error' in issues:
        items.append('Inspect the cookie/path error against the claimed vulnerability. Collect an authorized baseline to check whether the error is unrelated to the tested payload.')
    if finding.get('integration_flags',{}).get('chain_complete') is not True:
        items.append('Verify the causal exchange chain manually. Imported hashes establish byte integrity, not an authenticated sender or a verified sequence.')
    items.append('Retain the original alert. These are collection suggestions, not proof of safety; CALM does not automatically collect controls or suppress findings.')
    return items
