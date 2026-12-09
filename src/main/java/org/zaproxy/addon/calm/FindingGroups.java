/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  net.sf.json.JSONArray
 *  net.sf.json.JSONObject
 */
package org.zaproxy.addon.calm;

import java.net.URI;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import net.sf.json.JSONArray;
import net.sf.json.JSONObject;
import org.zaproxy.addon.calm.WorkspaceState;

final class FindingGroups {
    FindingGroups() {
    }

    static String key(JSONObject a) {
        String origin;
        String url = a.optString("url");
        try {
            URI u = URI.create(url);
            if (u.getHost() == null || u.getScheme() == null) {
                throw new IllegalArgumentException();
            }
            origin = u.getScheme().toLowerCase(Locale.ROOT) + "://" + u.getHost().toLowerCase(Locale.ROOT) + ":" + u.getPort();
        }
        catch (Exception error) {
            origin = "unparsed:" + url;
        }
        Object rule = a.optString("pluginId", a.optString("pluginid"));
        if (((String)rule).isBlank()) {
            rule = "title:" + a.optString("alert", a.optString("name"));
        }
        return WorkspaceState.hash(WorkspaceState.canonical(JSONArray.fromObject(List.of(rule, origin, a.optString("method").toUpperCase(Locale.ROOT), a.optString("param", a.optString("parameter"))))));
    }

    static LinkedHashMap<String, List<Integer>> indices(JSONArray alerts) {
        LinkedHashMap<String, List<Integer>> groups = new LinkedHashMap<String, List<Integer>>();
        for (int i = 0; i < alerts.size(); ++i) {
            groups.computeIfAbsent(FindingGroups.key(alerts.getJSONObject(i)), k -> new ArrayList()).add(i);
        }
        return groups;
    }
}

