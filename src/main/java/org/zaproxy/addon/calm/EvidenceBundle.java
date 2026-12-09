/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  net.sf.json.JSONArray
 *  net.sf.json.JSONObject
 */
package org.zaproxy.addon.calm;

import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.HashSet;
import net.sf.json.JSONArray;
import net.sf.json.JSONObject;
import org.zaproxy.addon.calm.WorkspaceState;

final class EvidenceBundle {
    EvidenceBundle() {
    }

    static JSONObject create(JSONArray envelopes) {
        if (envelopes.size() > 10000) {
            throw new IllegalArgumentException("At most 10000 findings");
        }
        JSONObject bundle = new JSONObject();
        bundle.put((Object)"contract", (Object)"calm-evidence/1");
        bundle.put((Object)"created_utc", (Object)Instant.now().toString());
        bundle.put((Object)"contains_sensitive_http_evidence", (Object)true);
        JSONArray entries = new JSONArray();
        for (Object value : envelopes) {
            JSONObject envelope = (JSONObject)value;
            EvidenceBundle.validate(envelope);
            JSONObject row = new JSONObject();
            row.put((Object)"envelope", (Object)envelope);
            row.put((Object)"sha256", (Object)WorkspaceState.hash(WorkspaceState.canonical(envelope)));
            entries.add((Object)row);
        }
        bundle.put((Object)"findings", (Object)entries);
        if (bundle.toString().getBytes(StandardCharsets.UTF_8).length > 4000000) {
            throw new IllegalArgumentException("Evidence bundle exceeds 4 MB; use a smaller session");
        }
        return bundle;
    }

    static JSONArray read(JSONObject bundle) {
        if (!bundle.optString("contract").equals("calm-evidence/1")) {
            throw new IllegalArgumentException("Unsupported evidence bundle");
        }
        JSONArray rows = bundle.getJSONArray("findings");
        if (rows.size() > 10000) {
            throw new IllegalArgumentException("Too many findings");
        }
        JSONArray output = new JSONArray();
        int index = 0;
        for (Object value : rows) {
            JSONObject row = (JSONObject)value;
            JSONObject envelope = JSONObject.fromObject((Object)row.getJSONObject("envelope").toString());
            EvidenceBundle.validate(envelope);
            if (!WorkspaceState.hash(WorkspaceState.canonical(envelope)).equals(row.optString("sha256"))) {
                throw new IllegalArgumentException("Evidence integrity check failed");
            }
            JSONObject alert = envelope.getJSONObject("alert");
            JSONObject provenance = envelope.optJSONObject("provenance");
            if (provenance == null) {
                provenance = new JSONObject();
            }
            provenance.put((Object)"original_alert_id", (Object)alert.optString("id"));
            provenance.put((Object)"original_session_id", (Object)envelope.optString("session_id"));
            provenance.put((Object)"chain_complete", (Object)false);
            provenance.put((Object)"source", (Object)"Imported CALM evidence bundle; integrity checked, not independently authenticated");
            alert.put((Object)"id", (Object)("evidence-row-" + ++index));
            envelope.put((Object)"provenance", (Object)provenance);
            envelope.put((Object)"session_id", (Object)"imported-evidence-bundle");
            output.add((Object)envelope);
        }
        return output;
    }

    private static void validate(JSONObject envelope) {
        if (!envelope.optString("contract").equals("calm-zap/1")) {
            throw new IllegalArgumentException("Invalid evidence contract");
        }
        envelope.getJSONObject("alert");
        HashSet<String> ids = new HashSet<String>();
        for (Object value : envelope.getJSONArray("messages")) {
            JSONObject message = (JSONObject)value;
            String id = message.optString("id");
            if (!id.isBlank() && ids.add(id)) continue;
            throw new IllegalArgumentException("Missing/duplicate message ID");
        }
    }
}

