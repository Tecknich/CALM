/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  net.sf.json.JSONArray
 *  net.sf.json.JSONObject
 */
package org.zaproxy.addon.calm;

import java.nio.charset.StandardCharsets;
import java.util.Base64;
import net.sf.json.JSONArray;
import net.sf.json.JSONObject;
import org.zaproxy.addon.calm.EvidenceBundle;

final class ReportImporter {
    ReportImporter() {
    }

    // Reports with requests and responses are much larger than alert-only reports.
    static final long MAX_BYTES = 64000000L;

    static JSONObject parse(String text) {
        if (text.getBytes(StandardCharsets.UTF_8).length > MAX_BYTES) {
            throw new IllegalArgumentException("Report exceeds 64 MB");
        }
        int depth = 0;
        boolean quoted = false;
        boolean escape = false;
        for (int i = 0; i < text.length(); ++i) {
            char c = text.charAt(i);
            if (quoted) {
                if (escape) {
                    escape = false;
                    continue;
                }
                if (c == '\\') {
                    escape = true;
                    continue;
                }
                if (c != '\"') continue;
                quoted = false;
                continue;
            }
            if (c == '\"') {
                quoted = true;
                continue;
            }
            if (c == '{' || c == '[') {
                if (++depth <= 64) continue;
                throw new IllegalArgumentException("Report nesting exceeds 64 levels");
            }
            if (c != '}' && c != ']' || --depth >= 0) continue;
            throw new IllegalArgumentException("Invalid report structure");
        }
        if (quoted || depth != 0) {
            throw new IllegalArgumentException("Incomplete report");
        }
        return JSONObject.fromObject((Object)text);
    }

    /*
     * Enabled force condition propagation
     * Lifted jumps to return sites
     */
    static JSONArray envelopes(JSONObject report) {
        if (report.optString("contract").equals("calm-evidence/1")) {
            return EvidenceBundle.read(report);
        }
        JSONArray rows = new JSONArray();
        if (report.has("alerts")) {
            ReportImporter.append(rows, report.getJSONArray("alerts"));
            return rows;
        } else {
            if (!report.has("site")) throw new IllegalArgumentException("Expected ZAP alerts or site[].alerts JSON");
            Object sites = report.get("site");
            if (sites instanceof JSONObject) {
                ReportImporter.append(rows, ((JSONObject)sites).getJSONArray("alerts"));
                return rows;
            } else {
                if (!(sites instanceof JSONArray)) throw new IllegalArgumentException("Invalid site list");
                for (Object site : (JSONArray)sites) {
                    if (!(site instanceof JSONObject)) {
                        throw new IllegalArgumentException("Invalid site entry");
                    }
                    ReportImporter.append(rows, ((JSONObject)site).getJSONArray("alerts"));
                }
            }
        }
        return rows;
    }

    private static String text(JSONObject row, String first, String second) {
        return row.optString(first, row.optString(second, ""));
    }

    private static void append(JSONArray output, JSONArray rows) {
        for (Object item : rows) {
            if (!(item instanceof JSONObject)) {
                throw new IllegalArgumentException("Invalid alert entry");
            }
            JSONObject alert = (JSONObject)item;
            if (alert.has("instances")) {
                JSONArray instances = alert.getJSONArray("instances");
                if (instances.isEmpty()) {
                    ReportImporter.add(output, alert, new JSONObject());
                    continue;
                }
                for (Object instance : instances) {
                    if (!(instance instanceof JSONObject)) {
                        throw new IllegalArgumentException("Invalid alert instance");
                    }
                    ReportImporter.add(output, alert, (JSONObject)instance);
                }
                continue;
            }
            ReportImporter.add(output, alert, new JSONObject());
        }
    }

    private static void add(JSONArray output, JSONObject row, JSONObject instance) {
        if (output.size() >= 10000) {
            throw new IllegalArgumentException("Report exceeds 10000 findings; split it deliberately");
        }
        String reference = "report-row-" + (output.size() + 1);
        JSONObject a = new JSONObject();
        a.put((Object)"id", (Object)reference);
        a.put((Object)"pluginId", (Object)ReportImporter.text(row, "pluginId", "pluginid"));
        a.put((Object)"alert", (Object)ReportImporter.text(row, "alert", "name"));
        a.put((Object)"cweid", (Object)row.optString("cweid", ""));
        a.put((Object)"url", (Object)(ReportImporter.text(instance, "uri", "url").isEmpty() ? ReportImporter.text(row, "url", "uri") : ReportImporter.text(instance, "uri", "url")));
        for (String key : new String[]{"method", "param", "attack", "evidence"}) {
            a.put((Object)key, (Object)instance.optString(key, row.optString(key, "")));
        }
        // The Traditional JSON templates call this field "otherinfo"; the alerts API calls it "other".
        a.put((Object)"other", (Object)ReportImporter.text(instance, "other", "otherinfo"));
        a.put((Object)"risk", (Object)ReportImporter.text(row, "risk", "riskcode"));
        a.put((Object)"confidence", (Object)ReportImporter.text(row, "confidence", "confidencecode"));
        JSONArray messages = new JSONArray();
        JSONObject message = ReportImporter.message(instance, "report-message-" + (output.size() + 1));
        if (message != null) {
            messages.add((Object)message);
        }
        a.put((Object)"messageId", (Object)(message == null ? "" : message.getString("id")));
        JSONObject provenance = new JSONObject();
        provenance.put((Object)"source", (Object)(message == null ? "Imported ZAP JSON report; local row references" : "Imported ZAP JSON report with requests and responses; local row references"));
        provenance.put((Object)"chain_complete", (Object)false);
        // Instance "id" is the ZAP alert ID in the Traditional JSON templates.
        provenance.put((Object)"original_alert_id", (Object)instance.optString("id", row.optString("id", "")));
        provenance.put((Object)"original_message_id", (Object)row.optString("messageId", ""));
        provenance.put((Object)"report_row_reference", (Object)reference);
        provenance.put((Object)"raw_http_evidence_available", (Object)(message != null));
        JSONObject envelope = new JSONObject();
        envelope.put((Object)"contract", (Object)"calm-zap/1");
        envelope.put((Object)"session_id", (Object)"imported-report");
        envelope.put((Object)"alert", (Object)a);
        envelope.put((Object)"messages", (Object)messages);
        envelope.put((Object)"provenance", (Object)provenance);
        output.add((Object)envelope);
    }

    /** The HTTP exchange from a "Traditional JSON Report with requests and responses" instance, or null. */
    static JSONObject message(JSONObject instance, String id) {
        String requestHeader = ReportImporter.text(instance, "request-header", "requestHeader");
        if (requestHeader.isBlank()) {
            return null;
        }
        String requestBody = ReportImporter.text(instance, "request-body", "requestBody");
        String responseBody = ReportImporter.text(instance, "response-body", "responseBody");
        JSONObject m = new JSONObject();
        m.put((Object)"id", (Object)id);
        m.put((Object)"requestHeader", (Object)requestHeader);
        m.put((Object)"requestBody", (Object)requestBody);
        m.put((Object)"responseHeader", (Object)ReportImporter.text(instance, "response-header", "responseHeader"));
        m.put((Object)"responseBody", (Object)responseBody);
        m.put((Object)"requestBodyBase64", (Object)Base64.getEncoder().encodeToString(requestBody.getBytes(StandardCharsets.UTF_8)));
        m.put((Object)"responseBodyBase64", (Object)Base64.getEncoder().encodeToString(responseBody.getBytes(StandardCharsets.UTF_8)));
        return m;
    }

    static boolean hasHttp(JSONObject envelope) {
        JSONArray messages = envelope.optJSONArray("messages");
        return messages != null && !messages.isEmpty();
    }
}

