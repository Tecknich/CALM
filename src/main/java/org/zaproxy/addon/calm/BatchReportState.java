/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  net.sf.json.JSONArray
 *  net.sf.json.JSONNull
 *  net.sf.json.JSONObject
 */
package org.zaproxy.addon.calm;

import net.sf.json.JSONArray;
import net.sf.json.JSONNull;
import net.sf.json.JSONObject;

final class BatchReportState {
    BatchReportState() {
    }

    static JSONObject totals(JSONObject report) {
        int completed = 0;
        int uncertain = 0;
        int failed = 0;
        int held = 0;
        int unprocessed = 0;
        int reused = 0;
        for (Object value : report.getJSONArray("findings")) {
            JSONObject row = (JSONObject)value;
            String status = row.optString("status");
            if (status.equals("COMPLETED")) {
                ++completed;
                JSONObject a = row.optJSONObject("assessment");
                if (a != null && a.optString("verdict").equals("UNCERTAIN")) {
                    ++uncertain;
                }
            } else if (status.equals("FAILED")) {
                ++failed;
            } else if (status.equals("IN_FLIGHT") || status.equals("INTERRUPTED_REVIEW")) {
                ++held;
            } else {
                ++unprocessed;
            }
            if (!row.optBoolean("reused")) continue;
            ++reused;
        }
        JSONObject totals = new JSONObject();
        totals.put((Object)"completed", (Object)completed);
        totals.put((Object)"uncertain", (Object)uncertain);
        totals.put((Object)"failed", (Object)failed);
        totals.put((Object)"needs_review", (Object)held);
        totals.put((Object)"unprocessed", (Object)unprocessed);
        totals.put((Object)"reused", (Object)reused);
        totals.put((Object)"provider_attempts", (Object)(report.optBoolean("provider_attempts_known") ? Integer.valueOf(report.optInt("provider_attempts")) : JSONNull.getInstance()));
        return totals;
    }

    static String summary(JSONObject report) {
        JSONObject t = BatchReportState.totals(report);
        return "Completed " + String.valueOf(t.get("completed")) + " | Uncertain " + String.valueOf(t.get("uncertain")) + " | Failed " + String.valueOf(t.get("failed")) + " | Needs review " + String.valueOf(t.get("needs_review")) + " | Unprocessed " + String.valueOf(t.get("unprocessed")) + " | Reused " + String.valueOf(t.get("reused")) + " | Provider attempts " + String.valueOf(t.get("provider_attempts").equals(JSONNull.getInstance()) ? "unknown" : t.get("provider_attempts"));
    }

    static JSONArray attach(JSONObject report, JSONArray rows) {
        report.put((Object)"findings", (Object)rows);
        return report.getJSONArray("findings");
    }
}

