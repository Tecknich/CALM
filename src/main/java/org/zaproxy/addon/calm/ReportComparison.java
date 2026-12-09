/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  net.sf.json.JSONArray
 *  net.sf.json.JSONObject
 */
package org.zaproxy.addon.calm;

import java.time.Instant;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.Iterator;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TreeMap;
import java.util.TreeSet;
import net.sf.json.JSONArray;
import net.sf.json.JSONObject;
import org.zaproxy.addon.calm.WorkspaceState;

final class ReportComparison {
    ReportComparison() {
    }

    static String key(JSONObject e) {
        JSONObject a = e.getJSONObject("alert");
        return WorkspaceState.canonical(JSONArray.fromObject(List.of(a.optString("pluginId").isBlank() ? a.optString("alert") : a.optString("pluginId"), a.optString("url"), a.optString("method").toUpperCase(Locale.ROOT), a.optString("param"))));
    }

    static String signature(JSONObject e) {
        JSONObject copy = JSONObject.fromObject((Object)e.getJSONObject("alert").toString());
        for (String field : List.of("id", "messageId", "sourceMessageId")) {
            copy.remove(field);
        }
        JSONArray messages = new JSONArray();
        for (Object value : e.getJSONArray("messages")) {
            JSONObject m = JSONObject.fromObject((Object)value.toString());
            m.remove("id");
            messages.add((Object)m);
        }
        return WorkspaceState.hash(WorkspaceState.canonical(copy) + WorkspaceState.canonical(messages));
    }

    static Map<String, List<JSONObject>> group(JSONArray rows) {
        TreeMap<String, List<JSONObject>> groups = new TreeMap<String, List<JSONObject>>();
        for (Object value : rows) {
            JSONObject e = (JSONObject)value;
            groups.computeIfAbsent(ReportComparison.key(e), k -> new ArrayList()).add(e);
        }
        return groups;
    }

    static JSONObject compare(JSONArray older, JSONArray newer) {
        Map<String, List<JSONObject>> old = ReportComparison.group(older);
        Map<String, List<JSONObject>> now = ReportComparison.group(newer);
        TreeSet<String> keys = new TreeSet<String>(old.keySet());
        keys.addAll(now.keySet());
        JSONArray output = new JSONArray();
        for (String key : keys) {
            int i;
            ArrayList<JSONObject> a = new ArrayList<JSONObject>(old.getOrDefault(key, List.of()));
            ArrayList<JSONObject> b = new ArrayList<JSONObject>(now.getOrDefault(key, List.of()));
            Iterator it = a.iterator();
            while (it.hasNext()) {
                JSONObject first = (JSONObject)it.next();
                int matched = -1;
                for (int i2 = 0; i2 < b.size(); ++i2) {
                    if (!ReportComparison.signature(first).equals(ReportComparison.signature((JSONObject)b.get(i2)))) continue;
                    matched = i2;
                    break;
                }
                if (matched < 0) continue;
                ReportComparison.add(output, "RECURRING", first, (JSONObject)b.remove(matched));
                it.remove();
            }
            a.sort(Comparator.comparing(ReportComparison::signature));
            b.sort(Comparator.comparing(ReportComparison::signature));
            int pairs = Math.min(a.size(), b.size());
            for (i = 0; i < pairs; ++i) {
                ReportComparison.add(output, "CHANGED", (JSONObject)a.get(i), (JSONObject)b.get(i));
            }
            for (i = pairs; i < a.size(); ++i) {
                ReportComparison.add(output, "ABSENT_UNVERIFIED", (JSONObject)a.get(i), null);
            }
            for (i = pairs; i < b.size(); ++i) {
                ReportComparison.add(output, "NEW", null, (JSONObject)b.get(i));
            }
        }
        JSONObject result = new JSONObject();
        result.put((Object)"contract", (Object)"calm-comparison/1");
        result.put((Object)"advisory_only", (Object)true);
        result.put((Object)"absence_proves_resolution", (Object)false);
        result.put((Object)"created_utc", (Object)Instant.now().toString());
        result.put((Object)"findings", (Object)output);
        JSONObject counts = new JSONObject();
        for (String state : List.of("NEW", "RECURRING", "CHANGED", "ABSENT_UNVERIFIED")) {
            int n = 0;
            for (Object row : output) {
                if (!((JSONObject)row).getString("change").equals(state)) continue;
                ++n;
            }
            counts.put((Object)state, (Object)n);
        }
        result.put((Object)"counts", (Object)counts);
        return result;
    }

    private static void add(JSONArray rows, String state, JSONObject old, JSONObject now) {
        JSONObject row = new JSONObject();
        row.put((Object)"change", (Object)state);
        JSONObject e = now == null ? old : now;
        JSONObject a = e.getJSONObject("alert");
        row.put((Object)"name", (Object)a.optString("alert"));
        row.put((Object)"url", (Object)a.optString("url"));
        row.put((Object)"method", (Object)a.optString("method"));
        row.put((Object)"parameter", (Object)a.optString("param"));
        if (old != null) {
            row.put((Object)"older", (Object)old.getJSONObject("alert"));
        }
        if (now != null) {
            row.put((Object)"newer", (Object)now.getJSONObject("alert"));
        }
        rows.add((Object)row);
    }
}

