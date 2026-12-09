/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  net.sf.json.JSONObject
 */
package org.zaproxy.addon.calm;

import net.sf.json.JSONObject;

final class Readiness {
    Readiness() {
    }

    static String describe(JSONObject health, String provider, String connection) {
        if (health == null) {
            return "1. ZAP front end: loaded. Java 17+ required.\n2. Local engine: unavailable. Use Setup, then Refresh.\n3. Classifier/provider: not checked.\nNo provider request was sent by this check.";
        }
        JSONObject all = health.optJSONObject("providers");
        JSONObject cap = all == null ? null : all.optJSONObject(provider);
        boolean key = cap != null && cap.optString("credential").startsWith("available");
        return "1. ZAP front end: loaded. Java " + Runtime.version().feature() + ".\n2. Local engine: connected over authenticated localhost.\n3. Classifier: " + (health.optString("classifier").contains("EXPLORATORY") ? "ready; Experimental / not independently validated" : "unavailable; check installation") + ".\n4. Selected provider: " + provider + " / " + (cap == null ? "unknown model" : cap.optString("model")) + ".\n5. Provider key: " + (key ? "configured; this alone does not verify access" : "missing; use Setup if you want LLM/Hybrid") + ".\n6. " + connection + ".\n\nNext: use Classifier without a key, or configure your own key, restart ZAP and click Test Connection for one synthetic request (may incur charges). Analysis opens an outbound evidence preview first.\nNo network call to a model provider is made by this readiness check. No scans run. Ask CALM remains disabled.";
    }
}

