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
import java.util.List;
import java.util.Set;
import java.util.UUID;
import net.sf.json.JSONArray;
import net.sf.json.JSONObject;
import org.zaproxy.addon.calm.WorkspaceState;

final class ReviewHandoff {
    static final Set<String> DECISIONS = Set.of("retain_for_review", "needs_evidence", "reviewed_advisory");

    ReviewHandoff() {
    }

    static void annotate(JSONObject row, String decision, String note, String reviewer) {
        if (!DECISIONS.contains(decision) || note.length() > 2000 || reviewer.length() > 100) {
            throw new IllegalArgumentException("Invalid review or note too long");
        }
        row.put((Object)"review_decision", (Object)decision);
        row.put((Object)"review_note", (Object)note);
        if (!reviewer.isBlank()) {
            row.put((Object)"reviewer", (Object)reviewer);
        } else {
            row.remove("reviewer");
        }
        row.put((Object)"reviewed_utc", (Object)Instant.now().toString());
    }

    static JSONArray safeRows(JSONArray input) {
        if (input.size() > 10000) {
            throw new IllegalArgumentException("Too many review rows");
        }
        HashSet<String> references = new HashSet<String>();
        JSONArray rows = new JSONArray();
        for (Object value : input) {
            JSONObject source = (JSONObject)value;
            String id = source.optString("reference");
            if (id.isBlank() || !references.add(id)) {
                throw new IllegalArgumentException("Missing/duplicate review reference");
            }
            JSONObject row = new JSONObject();
            for (String field : List.of("reference", "name", "url", "status", "review_decision", "review_note", "reviewer", "reviewed_utc")) {
                if (!source.has(field)) continue;
                row.put((Object)field, (Object)source.getString(field));
            }
            row.put((Object)"risk", (Object)source.optInt("risk", 0));
            if (row.has("review_decision") && !DECISIONS.contains(row.getString("review_decision"))) {
                throw new IllegalArgumentException("Invalid review decision");
            }
            if (row.optString("review_note").length() > 2000 || row.optString("reviewer").length() > 100) {
                throw new IllegalArgumentException("Review text too long");
            }
            JSONObject a = source.optJSONObject("assessment");
            if (a != null) {
                if (!a.optBoolean("advisory_only") || !Set.of("TRUE_POSITIVE", "FALSE_POSITIVE", "UNCERTAIN").contains(a.optString("verdict"))) {
                    throw new IllegalArgumentException("Invalid advisory result");
                }
                JSONObject copy = new JSONObject();
                for (String field : List.of("verdict", "confidence", "explanation", "evidence", "recommended_next_action", "issues", "quality", "mode", "provider", "model", "evidence_guidance")) {
                    if (!a.has(field)) continue;
                    copy.put((Object)field, a.get(field));
                }
                copy.put((Object)"advisory_only", (Object)true);
                copy.put((Object)"imported_advisory_unverified", (Object)true);
                row.put((Object)"assessment", (Object)copy);
            }
            rows.add((Object)row);
        }
        return rows;
    }

    static JSONObject create(JSONObject batch) {
        JSONObject result = new JSONObject();
        result.put((Object)"contract", (Object)"calm-review-handoff/1");
        result.put((Object)"advisory_only", (Object)true);
        result.put((Object)"created_utc", (Object)Instant.now().toString());
        result.put((Object)"source_batch_id", (Object)batch.optString("batch_id"));
        result.put((Object)"findings", (Object)ReviewHandoff.safeRows(batch.getJSONArray("findings")));
        if (result.toString().getBytes(StandardCharsets.UTF_8).length > 4000000) {
            throw new IllegalArgumentException("Review handoff exceeds 4 MB");
        }
        return result;
    }

    static JSONObject read(JSONObject handoff) {
        if (!handoff.optString("contract").equals("calm-review-handoff/1") || !handoff.optBoolean("advisory_only")) {
            throw new IllegalArgumentException("Invalid handoff");
        }
        JSONObject report = new JSONObject();
        report.put((Object)"contract", (Object)"calm-batch/1");
        report.put((Object)"batch_id", (Object)UUID.randomUUID().toString());
        report.put((Object)"source", (Object)"Imported review handoff - unverified advisory notes");
        report.put((Object)"source_scope", (Object)("review-handoff:" + WorkspaceState.hash(WorkspaceState.canonical(handoff))));
        report.put((Object)"mode", (Object)"review");
        report.put((Object)"provider", (Object)"Imported/unverified");
        report.put((Object)"status", (Object)"IMPORTED_FOR_REVIEW");
        report.put((Object)"started_utc", (Object)Instant.now().toString());
        report.put((Object)"advisory_only", (Object)true);
        report.put((Object)"provider_attempts_known", (Object)false);
        report.put((Object)"findings", (Object)ReviewHandoff.safeRows(handoff.getJSONArray("findings")));
        return report;
    }
}

