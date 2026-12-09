/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  net.sf.json.JSONObject
 */
package org.zaproxy.addon.calm;

import java.util.Locale;
import net.sf.json.JSONObject;

final class FindingFilters {
    static final String[] OPTIONS = new String[]{"All", "Uncertain", "Missing evidence", "Failed / unfinished", "High risk", "Completed"};

    FindingFilters() {
    }

    static boolean matches(JSONObject row, String filter, String search) {
        JSONObject a = row.optJSONObject("assessment");
        String verdict = a == null ? "" : a.optString("verdict");
        String status = row.optString("status");
        boolean category = switch (filter) {
            case "Uncertain" -> "UNCERTAIN".equals(verdict);
            case "Missing evidence" -> {
                if (a != null && (!a.optString("quality").equals("reference_consistent") || a.optString("issues").contains("missing"))) {
                    yield true;
                }
                yield false;
            }
            case "Failed / unfinished" -> {
                if (!"COMPLETED".equals(status)) {
                    yield true;
                }
                yield false;
            }
            case "High risk" -> {
                if (row.optInt("risk", -1) >= 3) {
                    yield true;
                }
                yield false;
            }
            case "Completed" -> "COMPLETED".equals(status);
            default -> true;
        };
        String haystack = row.optString("reference") + " " + row.optString("name") + " " + row.optString("url") + " " + status + " " + verdict;
        return category && haystack.toLowerCase(Locale.ROOT).contains(search.trim().toLowerCase(Locale.ROOT));
    }
}

