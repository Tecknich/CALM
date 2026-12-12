/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  net.sf.json.JSONNull
 *  net.sf.json.JSONObject
 *  org.parosproxy.paros.control.Control
 *  org.parosproxy.paros.core.scanner.Alert
 *  org.parosproxy.paros.model.HistoryReference
 *  org.parosproxy.paros.network.HttpMessage
 *  org.zaproxy.zap.extension.alert.ExtensionAlert
 */
package org.zaproxy.addon.calm;

import java.awt.Color;
import java.awt.Component;
import java.awt.Container;
import java.awt.Dimension;
import java.awt.Graphics2D;
import java.awt.image.BufferedImage;
import java.awt.image.RenderedImage;
import java.lang.reflect.Field;
import java.nio.file.Files;
import java.nio.file.OpenOption;
import java.nio.file.Path;
import java.nio.file.attribute.FileAttribute;
import java.util.List;
import javax.imageio.ImageIO;
import javax.swing.Timer;
import net.sf.json.JSONNull;
import net.sf.json.JSONArray;
import net.sf.json.JSONObject;
import org.parosproxy.paros.control.Control;
import org.parosproxy.paros.core.scanner.Alert;
import org.parosproxy.paros.model.HistoryReference;
import org.parosproxy.paros.network.HttpMessage;
import org.zaproxy.addon.calm.ExtensionCalm;
import org.zaproxy.addon.calm.Readiness;
import org.zaproxy.zap.extension.alert.ExtensionAlert;

final class SmokeSupport {
    static int step = 0;
    static int originalRisk;
    static int originalConfidence;
    static int count;
    static Alert fixture;
    static JSONObject checks;
    static JSONObject savedAssessment;
    static String originalToken;
    static String originalEnvelope;

    SmokeSupport() {
    }

    static Path output() {
        return Path.of(System.getProperty("calm.demo.output", System.getProperty("calm.home")), new String[0]);
    }

    static void start(ExtensionCalm ext) {
        try {
            Files.createDirectories(SmokeSupport.output(), new FileAttribute[0]);
            HttpMessage m = new HttpMessage();
            m.setRequestHeader("GET http://127.0.0.1:1/calm-smoke?id=1%27 HTTP/1.1\r\nHost: 127.0.0.1:1\r\n\r\n");
            m.setResponseHeader("HTTP/1.1 500 Internal Server Error\r\nContent-Type: text/html; charset=utf-8\r\n\r\n");
            m.setResponseBody("<html>SQL syntax error (synthetic CALM fixture; never requested)</html>");
            HistoryReference h = new HistoryReference(ext.getModel().getSession(), 1, m);
            fixture = new Alert(90001, 2, 2, "CALM synthetic boolean SQL finding");
            fixture.setUri("http://127.0.0.1:1/calm-smoke?id=1%27");
            fixture.setParam("id");
            fixture.setAttack("1'");
            fixture.setEvidence("SQL syntax error");
            fixture.setCweId(89);
            fixture.setMessage(m);
            ExtensionAlert alerts = (ExtensionAlert)Control.getSingleton().getExtensionLoader().getExtension(ExtensionAlert.class);
            alerts.alertFound(fixture, h);
            originalRisk = fixture.getRisk();
            originalConfidence = fixture.getConfidence();
            count = alerts.getAllAlerts().size();
            ext.panel.importAlert(fixture);
            if (Boolean.getBoolean("calm.fixtureOnly")) {
                return;
            }
            new Timer(700, e -> {
                try {
                    ExtensionCalm.CalmPanel p = ext.panel;
                    if (p.busy) {
                        return;
                    }
                    if (step == 0) {
                        checks.put((Object)"readiness_no_false_connection_claim", (Object)Readiness.describe(p.latestHealth, "OpenAI", "Provider connection: not tested").contains("not tested"));
                        checks.put((Object)"related_view_enabled", (Object)p.relatedFindings.isEnabled());
                        checks.put((Object)"guidance_visible", (Object)p.nextEvidence.getText().contains("baseline/control"));
                        checks.put((Object)"compare_handoff_actions", (Object)(p.compareReports.isEnabled() && p.openReview.isEnabled() ? 1 : 0));
                        checks.put((Object)"connection_not_claimed", (Object)p.connectionStatus.getText().contains("not tested"));
                        checks.put((Object)"request_visible", (Object)p.request.getText().contains("/calm-smoke?id=1%27"));
                        checks.put((Object)"response_visible", (Object)p.response.getText().contains("synthetic CALM fixture"));
                        checks.put((Object)"normalizer_flags", (Object)p.warnings.getText().contains("comparison controls missing"));
                        originalEnvelope = p.current.toString();
                        p.modes[1].doClick();
                        checks.put((Object)"classifier_selected", (Object)(p.mode.getSelectedIndex() == 1 ? 1 : 0));
                        checks.put((Object)"primary_action_enabled", (Object)p.analyze.isEnabled());
                        p.analyze.doClick();
                        ++step;
                    } else if (step == 1) {
                        checks.put((Object)"classifier_primary_action", (Object)p.result.getText().contains("Exploratory classifier"));
                        p.perform("/hybrid", JSONObject.fromObject((Object)p.current.toString()), p.result);
                        ++step;
                    } else if (step == 2) {
                        checks.put((Object)"hybrid_evidence_gate", (Object)p.verdict.getText().equals("Uncertain"));
                        p.perform("/analyze", JSONObject.fromObject((Object)p.current.toString()), p.result);
                        ++step;
                    } else if (step == 3) {
                        checks.put((Object)"llm_evidence_gate", (Object)p.verdict.getText().equals("Uncertain"));
                        // Switching mode keeps each mode's result and shows it without a new request. Without a
                        // provider key only the classifier gives a real result, so the LLM one is a display-only stand-in.
                        JSONObject classifierResult = p.assessments.get(fixture.getAlertId());
                        JSONObject llmStandIn = new JSONObject();
                        llmStandIn.put((Object)"verdict", (Object)"FALSE_POSITIVE");
                        llmStandIn.put((Object)"confidence", (Object)Double.valueOf(0.8));
                        llmStandIn.put((Object)"advisory_only", (Object)true);
                        llmStandIn.put((Object)"explanation", (Object)"DISPLAY TEST ONLY: stand-in LLM result for the mode-switch check.");
                        long revisionBefore = p.revision;
                        p.mode.setSelectedIndex(2);
                        p.showResultContext();
                        checks.put((Object)"other_mode_starts_unanalyzed", (Object)(p.verdict.getText().equals("Not analyzed in this mode") && p.analyze.getText().equals("Analyze Finding") ? 1 : 0));
                        p.mode.setSelectedIndex(0);
                        p.showResultContext();
                        p.assessments.put(fixture.getAlertId(), llmStandIn);
                        p.mode.setSelectedIndex(1);
                        p.showResultContext();
                        checks.put((Object)"mode_switch_shows_saved_classifier_result", (Object)(classifierResult != null && p.assessments.get(fixture.getAlertId()) == classifierResult && p.result.getText().contains("Saved result for Classifier mode") && p.analyze.getText().equals("Re-analyze Finding") && !p.busy ? 1 : 0));
                        p.mode.setSelectedIndex(0);
                        p.showResultContext();
                        checks.put((Object)"mode_switch_back_shows_saved_llm_result", (Object)(p.verdict.getText().equals("Likely false positive") && p.result.getText().contains("Saved result for LLM mode") && !p.busy && p.revision == revisionBefore ? 1 : 0));
                        p.mode.setSelectedIndex(1);
                        p.showResultContext();
                        checks.put((Object)"results_kept_per_mode", (Object)(p.resultsByContext.values().stream().filter(results -> results.containsKey(fixture.getAlertId())).count() >= 2L ? 1 : 0));
                        savedAssessment = JSONObject.fromObject((Object)p.assessments.get(fixture.getAlertId()).toString());
                        checks.put((Object)"review_collapsed_default", (Object)(!p.chatDetails.isVisible() ? 1 : 0));
                        p.chatToggle.doClick();
                        checks.put((Object)"review_can_expand", (Object)p.chatDetails.isVisible());
                        p.chatToggle.doClick();
                        checks.put((Object)"review_can_collapse", (Object)(!p.chatDetails.isVisible() ? 1 : 0));
                        for (String verdict : new String[]{"TRUE_POSITIVE", "FALSE_POSITIVE", "UNCERTAIN"}) {
                            JSONObject preview = new JSONObject();
                            preview.put((Object)"verdict", (Object)verdict);
                            preview.put((Object)"confidence", verdict.equals("UNCERTAIN") ? JSONNull.getInstance() : Double.valueOf(verdict.equals("TRUE_POSITIVE") ? 0.91 : 0.73));
                            preview.put((Object)"explanation", (Object)"DISPLAY TEST ONLY \u2014 synthetic presentation preview; not an engine assessment or study result.");
                            preview.put((Object)"recommended_next_action", (Object)"Retain the alert and verify the underlying evidence manually.");
                            JSONObject score = new JSONObject();
                            score.put((Object)"status", (Object)(verdict.equals("UNCERTAIN") ? "no_tree_for_model" : "scored"));
                            score.put((Object)"band", (Object)(verdict.equals("TRUE_POSITIVE") ? "high" : "low"));
                            score.put((Object)"p_true_positive", (Object)Double.valueOf(verdict.equals("TRUE_POSITIVE") ? 0.93 : 0.04));
                            score.put((Object)"display_name", (Object)"Claude Opus 5.5");
                            score.put((Object)"experimental", (Object)Boolean.FALSE);
                            score.put((Object)"reason", (Object)"DISPLAY TEST ONLY: no tree for this model.");
                            preview.put((Object)"calm_score", (Object)score);
                            p.render(preview);
                            checks.put((Object)("calm_score_label_" + verdict.toLowerCase()), (Object)(p.calmScore.getText().equals(verdict.equals("TRUE_POSITIVE") ? "CALM score: high" : (verdict.equals("FALSE_POSITIVE") ? "CALM score: low" : "CALM score: none")) ? 1 : 0));
                            Color color = p.verdict.getForeground();
                            if (verdict.equals("TRUE_POSITIVE")) {
                                checks.put((Object)"tp_preview_red_and_91_percent", (Object)(color.getRed() > color.getBlue() && p.confidence.getValue() == 91 && p.verdict.getText().equals("Likely true positive") ? 1 : 0));
                            }
                            if (verdict.equals("FALSE_POSITIVE")) {
                                checks.put((Object)"fp_preview_blue_gray_and_73_percent", (Object)(color.getBlue() > color.getRed() && p.confidence.getValue() == 73 && p.verdict.getText().equals("Likely false positive") ? 1 : 0));
                            }
                            if (verdict.equals("UNCERTAIN")) {
                                checks.put((Object)"uncertain_preview_amber_no_confidence", (Object)(color.getRed() > color.getBlue() && color.getGreen() > color.getBlue() && p.confidence.getValue() == 0 && p.confidence.getString().contains("not available") ? 1 : 0));
                            }
                            SmokeSupport.capture(p, 1200, "preview-" + verdict.toLowerCase() + ".png");
                        }
                        p.render(savedAssessment);
                        checks.put((Object)"previews_did_not_change_classification", (Object)(p.assessments.get(fixture.getAlertId()).equals((Object)savedAssessment) && p.current.toString().equals(originalEnvelope) ? 1 : 0));
                        JSONObject health = ext.call("/health", null);
                        JSONObject noCredential = JSONObject.fromObject((Object)health.toString());
                        noCredential.put((Object)"credential", (Object)"missing");
                        for (Object name : noCredential.getJSONObject("providers").keySet()) {
                            noCredential.getJSONObject("providers").getJSONObject(String.valueOf(name)).put((Object)"credential", (Object)"missing");
                        }
                        p.applyHealth(noCredential);
                        p.enabled();
                        checks.put((Object)"missing_credential_local_classifier_only", (Object)(!p.modes[0].isEnabled() && p.modes[1].isEnabled() && !p.modes[2].isEnabled() && p.mode.getSelectedIndex() == 1 && p.analyze.isEnabled() ? 1 : 0));
                        JSONObject noClassifier = JSONObject.fromObject((Object)health.toString());
                        noClassifier.put((Object)"credential", (Object)"available (display-state test)");
                        noClassifier.put((Object)"classifier", (Object)"unavailable");
                        noClassifier.getJSONObject("providers").getJSONObject(ext.panel.providerChoice.getSelectedItem().toString()).put((Object)"credential", (Object)"available (display-state test)");
                        p.applyHealth(noClassifier);
                        p.enabled();
                        checks.put((Object)"missing_classifier_llm_only", (Object)(p.modes[0].isEnabled() && !p.modes[1].isEnabled() && !p.modes[2].isEnabled() ? 1 : 0));
                        JSONObject noModes = JSONObject.fromObject((Object)noClassifier.toString());
                        noModes.put((Object)"credential", (Object)"missing");
                        for (Object name : noModes.getJSONObject("providers").keySet()) {
                            noModes.getJSONObject("providers").getJSONObject(String.valueOf(name)).put((Object)"credential", (Object)"missing");
                        }
                        p.applyHealth(noModes);
                        p.enabled();
                        checks.put((Object)"no_modes_disables_analyze", (Object)(!p.analyze.isEnabled() && !p.modes[0].isEnabled() && !p.modes[1].isEnabled() && !p.modes[2].isEnabled() ? 1 : 0));
                        p.applyHealth(health);
                        p.enabled();
                        Field token = ExtensionCalm.class.getDeclaredField("tokenFile");
                        token.setAccessible(true);
                        originalToken = (String)token.get((Object)ext);
                        token.set((Object)ext, SmokeSupport.output().resolve("nonexistent-smoke-token").toString());
                        p.perform("/health", null, p.status);
                        ++step;
                    } else if (step == 4) {
                        checks.put((Object)"unavailable_health_failure_disables_actions", (Object)(!p.connected && !p.analyze.isEnabled() && !p.modes[0].isEnabled() && !p.modes[1].isEnabled() && !p.modes[2].isEnabled() && p.status.getText().contains("CALM unavailable") ? 1 : 0));
                        SmokeSupport.capture(p, 1200, "engine-unavailable.png");
                        Field token = ExtensionCalm.class.getDeclaredField("tokenFile");
                        token.setAccessible(true);
                        token.set((Object)ext, originalToken);
                        p.refresh();
                        ++step;
                    } else if (step == 5) {
                        checks.put((Object)"refresh_recovers_engine", (Object)(p.connected && p.classifier ? 1 : 0));
                        // Forget the in-memory results; the saved copies on disk should come back without any request.
                        p.clearAllResults();
                        p.restoreSavedResults();
                        p.review.setSelectedIndex(2);
                        p.notes.setText("Demo-readiness smoke: Needs More Review; synthetic fixture only.");
                        p.actions.stream().filter(b -> b.getText().equals("Save Review")).findFirst().orElseThrow().doClick();
                        ++step;
                    } else {
                        checks.put((Object)"saved_results_restored_from_disk", (Object)(p.assessments.containsKey(fixture.getAlertId()) ? 1 : 0));
                        checks.put((Object)"review_saved_via_ui", (Object)p.status.getText().contains("Review saved to local append-only log"));
                        checks.put((Object)"three_evidence_tabs", (Object)(p.tabs.getTabCount() == 3 ? 1 : 0));
                        checks.put((Object)"alert_unchanged", (Object)(fixture.getRisk() == originalRisk && fixture.getConfidence() == originalConfidence && alerts.getAllAlerts().size() == count ? 1 : 0));
                        p.tabs.setSelectedIndex(2);
                        SmokeSupport.capture(p, 1200, "notes-tab.png");
                        p.tabs.setSelectedIndex(0);
                        SmokeSupport.importChecks(p);
                        SmokeSupport.cleanupChecks(p);
                        SmokeSupport.resultKeyChecks(ext, fixture);
                        SmokeSupport.keyChecks(ext);
                        for (int width : new int[]{1400, 1000}) {
                            SmokeSupport.capture(p, width, "calm-ui-" + width + ".png");
                        }
                        checks.put((Object)"resize_captures_written", (Object)true);
                        checks.put((Object)"test_scope", (Object)"Synthetic alert, presentation-only previews, mocked capability payloads, real client health failure through missing token reference; no research or external model request.");
                        Files.writeString(SmokeSupport.output().resolve("native-smoke.json"), (CharSequence)checks.toString(2), new OpenOption[0]);
                        ((Timer)e.getSource()).stop();
                    }
                }
                catch (Exception error) {
                    ((Timer)e.getSource()).stop();
                    SmokeSupport.fail(error);
                }
            }).start();
        }
        catch (Exception error) {
            SmokeSupport.fail(error);
        }
    }

    /**
     * A batch or Analyze Finding result is saved under a key made from the snapshot the outbound preview stamped
     * (provider, model, route, omission policy, receipt). Selecting the finding later rebuilds the key from the plain
     * evidence; the two must match, or every LLM/Hybrid result is dropped as stale on click.
     */
    static void resultKeyChecks(ExtensionCalm ext, Alert fixture) throws Exception {
        JSONObject plain = ext.envelope(fixture);
        JSONObject stamped = JSONObject.fromObject((Object)plain.toString());
        stamped.put((Object)"provider", (Object)"Anthropic");
        stamped.put((Object)"model", (Object)"claude-opus-5-5");
        stamped.put((Object)"analysis_route", (Object)"/hybrid");
        stamped.put((Object)"outbound_policy", (Object)new JSONObject());
        stamped.put((Object)"preview_receipt", (Object)"receipt");
        String saved = ExtensionCalm.CalmPanel.resultKey(stamped, "scope", "/hybrid", "Anthropic", "claude-opus-5-5", "sig");
        List<String> lookup = ExtensionCalm.CalmPanel.lookupKeys(plain, "scope", "/hybrid", "Anthropic", "claude-opus-5-5", "sig");
        checks.put((Object)"saved_key_matches_selection_key", (Object)(lookup.get(0).equals(saved) ? 1 : 0));
        JSONObject emptyOmit = JSONObject.fromObject((Object)stamped.toString());
        emptyOmit.put((Object)"outbound_policy", (Object)JSONObject.fromObject((Object)"{\"omit\":[]}"));
        checks.put((Object)"empty_omit_list_matches_selection_key", (Object)(ExtensionCalm.CalmPanel.resultKey(emptyOmit, "scope", "/hybrid", "Anthropic", "claude-opus-5-5", "sig").equals(saved) ? 1 : 0));
        // Results saved before this fix kept the empty policy in their key; selection still finds them.
        JSONObject legacy = JSONObject.fromObject((Object)plain.toString());
        legacy.put((Object)"outbound_policy", (Object)new JSONObject());
        checks.put((Object)"pre_fix_saved_key_still_found", (Object)(lookup.contains(WorkspaceState.key(legacy, "scope", "/hybrid", "Anthropic", "claude-opus-5-5", "sig")) ? 1 : 0));
        // Omitting evidence fields changes what the provider saw, so it stays part of the key and is remembered.
        JSONObject omitted = JSONObject.fromObject((Object)stamped.toString());
        omitted.put((Object)"outbound_policy", (Object)JSONObject.fromObject((Object)"{\"omit\":[\"evidence\"]}"));
        JSONObject result = new JSONObject();
        ExtensionCalm.CalmPanel.notePolicy(result, omitted);
        checks.put((Object)"omissions_kept_in_key_and_noted", (Object)(!lookup.contains(ExtensionCalm.CalmPanel.resultKey(omitted, "scope", "/hybrid", "Anthropic", "claude-opus-5-5", "sig")) && result.has("_calm_outbound_policy") ? 1 : 0));
    }

    /** Saved-result cleanup on a scratch workspace: engine change, age, size cap, batch fall-off and clear-all. */
    static void cleanupChecks(ExtensionCalm.CalmPanel p) throws Exception {
        Path dir = SmokeSupport.output().resolve("cleanup-workspace");
        WorkspaceState w = new WorkspaceState(dir);
        w.clearAll();
        JSONObject result = new JSONObject();
        result.put((Object)"verdict", (Object)"UNCERTAIN");
        result.put((Object)"advisory_only", (Object)true);
        result.put((Object)"contract", (Object)"calm-zap/1");
        w.saveResult("current", result, "engine-a");
        w.saveResult("older-engine", result, "engine-b");
        w.saveResult("too-old", result, "engine-a");
        JSONObject aged = w.get("result:too-old");
        aged.put((Object)"_calm_saved_utc", (Object)java.time.Instant.now().minus(java.time.Duration.ofDays(120L)).toString());
        w.put("result:too-old", aged);
        for (int i = 0; i < 51; ++i) {
            JSONObject report = new JSONObject();
            report.put((Object)"contract", (Object)"calm-batch/1");
            report.put((Object)"batch_id", (Object)("b" + i));
            JSONArray rows = new JSONArray();
            JSONObject row = new JSONObject();
            row.put((Object)"reference", (Object)"1");
            row.put((Object)"status", (Object)"COMPLETED");
            rows.add((Object)row);
            report.put((Object)"findings", (Object)rows);
            w.startBatch(report);
            w.saveRow("b" + i, 0, row);
        }
        checks.put((Object)"cleanup_dropped_batch_removed", (Object)(w.get("batch:b0") == null && w.get("row:b0:0") == null && w.get("batch:b1") != null && w.dashboard().size() == 50 ? 1 : 0));
        WorkspaceState.Usage pruned = w.prune("engine-a", java.time.Instant.now(), WorkspaceState.MAX_AGE_DAYS, WorkspaceState.MAX_BYTES);
        checks.put((Object)"cleanup_old_engine_and_age", (Object)(pruned.files() == 2 && w.cached("current") != null && w.cached("older-engine") == null && w.cached("too-old") == null && w.loadBatch("b50") != null ? 1 : 0));
        w.prune("engine-a", java.time.Instant.now(), WorkspaceState.MAX_AGE_DAYS, 1L);
        checks.put((Object)"cleanup_size_cap_spares_batches", (Object)(w.cached("current") == null && w.loadBatch("b50") != null ? 1 : 0));
        w.clearAll();
        checks.put((Object)"cleanup_clear_all_empties_workspace", (Object)(w.usage().files() == 0 ? 1 : 0));
        checks.put((Object)"clear_saved_results_in_setup_menu", (Object)(p.actions.stream().anyMatch(b -> b.getText().equals("Clear Saved Results")) ? 1 : 0));
    }

    /** Report import, live-evidence matching, Clear Findings and the Alerts-tree selection, without dialogs. */
    static void importChecks(ExtensionCalm.CalmPanel p) throws Exception {
        String id = String.valueOf(fixture.getAlertId());
        String report = "{\"@programName\": \"ZAP\", \"site\": [{\"@name\": \"http://127.0.0.1:1\", \"alerts\": ["
            + "{\"pluginid\": \"90001\", \"alert\": \"CALM synthetic boolean SQL finding\", \"riskcode\": \"2\", \"confidence\": \"2\", \"cweid\": \"89\", \"instances\": ["
            + "{\"id\": \"" + id + "\", \"uri\": \"http://127.0.0.1:1/calm-smoke?id=1%27\", \"method\": \"GET\", \"param\": \"id\", \"attack\": \"1'\", \"evidence\": \"SQL syntax error\", \"otherinfo\": \"synthetic other info\"}]},"
            + "{\"pluginid\": \"40012\", \"alert\": \"CALM synthetic reflected finding\", \"riskcode\": \"3\", \"confidence\": \"2\", \"cweid\": \"79\", \"instances\": ["
            + "{\"id\": \"999999\", \"uri\": \"http://127.0.0.1:1/calm-xss?q=x\", \"method\": \"GET\", \"param\": \"q\", \"attack\": \"<b>x</b>\", \"evidence\": \"<b>x</b>\", \"otherinfo\": \"\","
            + " \"request-header\": \"GET http://127.0.0.1:1/calm-xss?q=%3Cb%3Ex%3C/b%3E HTTP/1.1\\r\\nHost: 127.0.0.1:1\\r\\n\\r\\n\", \"request-body\": \"\","
            + " \"response-header\": \"HTTP/1.1 200 OK\\r\\nContent-Type: text/html\\r\\n\\r\\n\", \"response-body\": \"<html><b>x</b> (synthetic)</html>\"},"
            + "{\"id\": \"999998\", \"uri\": \"http://127.0.0.1:1/calm-xss?q=y\", \"method\": \"GET\", \"param\": \"q\", \"attack\": \"y\", \"evidence\": \"y\", \"otherinfo\": \"\"}]}]}]}";
        Path file = SmokeSupport.output().resolve("calm-smoke-report-plus.json");
        Files.writeString(file, (CharSequence)report, new OpenOption[0]);
        p.importReportFile(file, false);
        int http = 0;
        boolean matched = false;
        boolean other = false;
        for (JSONObject envelope : p.importedEnvelopes.values()) {
            if (ReportImporter.hasHttp(envelope)) ++http;
            matched |= envelope.getJSONObject("provenance").optString("matched_live_alert_id").equals(id);
            other |= envelope.getJSONObject("alert").optString("other").equals("synthetic other info");
        }
        checks.put((Object)"report_replaces_live_list", (Object)(p.source.equals("report") && p.knownFindings.size() == 3 && !p.knownFindings.containsKey(fixture.getAlertId()) ? 1 : 0));
        checks.put((Object)"report_plus_http_read", (Object)(http == 2 ? 1 : 0));
        checks.put((Object)"report_row_matched_live_alert", (Object)(matched ? 1 : 0));
        checks.put((Object)"report_otherinfo_read", (Object)(other ? 1 : 0));
        checks.put((Object)"source_label_shows_report", (Object)(p.sourceLabel.getText().contains("calm-smoke-report-plus.json") && p.sourceLabel.getText().contains("2 of 3") ? 1 : 0));
        checks.put((Object)"live_report_listed", (Object)(p.liveReports().stream().anyMatch(x -> x.getFileName().toString().equals("calm-smoke-report-plus.json")) && ExtensionCalm.hasRequests(file) ? 1 : 0));
        SmokeSupport.capture(p, 1200, "imported-report.png");
        p.clearFindings();
        boolean cleared = p.knownFindings.isEmpty() && p.importedEnvelopes.isEmpty() && p.source.equals("none") && p.current == null;
        checks.put((Object)"clear_findings_empties_list", (Object)(cleared ? 1 : 0));
        SmokeSupport.capture(p, 1200, "cleared.png");
        p.loadSessionAlerts();
        checks.put((Object)"load_session_alerts_after_clear", (Object)(p.source.equals("session") && p.knownFindings.containsKey(fixture.getAlertId()) ? 1 : 0));
        org.zaproxy.zap.extension.alert.AlertNode root = new org.zaproxy.zap.extension.alert.AlertNode(-1, "Alerts");
        org.zaproxy.zap.extension.alert.AlertNode group = new org.zaproxy.zap.extension.alert.AlertNode(2, fixture.getName());
        org.zaproxy.zap.extension.alert.AlertNode leaf = new org.zaproxy.zap.extension.alert.AlertNode(2, fixture.getUri());
        leaf.setUserObject(fixture);
        group.add(leaf);
        root.add(group);
        javax.swing.JTree tree = new javax.swing.JTree(root);
        tree.setSelectionPath(new javax.swing.tree.TreePath(new Object[]{root, group}));
        checks.put((Object)"alerts_tree_group_selection", (Object)(ExtensionCalm.selectedAlerts(tree).size() == 1 && ExtensionCalm.selectedAlerts(tree).get(0) == fixture ? 1 : 0));
    }

    /** API key entry: masked field, session-only save through the bridge, last-4 display, forget, and no key on disk. */
    static void keyChecks(ExtensionCalm ext) throws Exception {
        ExtensionCalm.Settings s = ext.settings;
        JSONObject status = s.keyCall("/keys/status", new JSONObject());
        s.applyKeyStatus(status);
        String provider = null;
        for (String name : ExtensionCalm.Settings.PROVIDERS) {
            if (status.getJSONObject("providers").getJSONObject(name).optBoolean("managed_here")) {
                provider = name;
                break;
            }
        }
        checks.put((Object)"key_fields_masked", (Object)(s.keyField.values().stream().allMatch(f -> f.getEchoChar() != 0) ? 1 : 0));
        if (provider == null) {
            checks.put((Object)"key_entry_skipped", (Object)"every provider key comes from the environment");
            return;
        }
        String key = "sk-calm-smoke-" + java.util.UUID.randomUUID().toString().replace("-", "") + "Q7ZK";
        s.keyRemember.get(provider).setSelected(false);  // session only: the smoke test must not touch a real keyring
        s.keyField.get(provider).setText(key);
        JSONObject saved = s.storeKey(provider);
        s.applyKeyStatus(s.keyCall("/keys/status", new JSONObject()));
        String label = s.keyState.get(provider).getText();
        checks.put((Object)"key_field_cleared_after_save", (Object)(s.keyField.get(provider).getPassword().length == 0 ? 1 : 0));
        checks.put((Object)"key_status_shows_last4_only", (Object)(label.contains("Q7ZK") && label.contains("session only") && !label.contains(key) && !saved.toString().contains(key) ? 1 : 0));
        JSONObject health = ext.call("/health", null);
        checks.put((Object)"key_enables_provider", (Object)(health.getJSONObject("providers").getJSONObject(provider).optString("credential").startsWith("available") && !health.toString().contains(key) ? 1 : 0));
        ext.panel.applyHealth(health);
        ext.panel.enabled();
        s.setSize(1100, 800);
        SmokeSupport.layout((Container)s);
        BufferedImage image = new BufferedImage(1100, 800, 1);
        Graphics2D g = image.createGraphics();
        s.printAll(g);
        g.dispose();
        ImageIO.write((RenderedImage)image, "png", SmokeSupport.output().resolve("settings-api-keys.png").toFile());
        checks.put((Object)"engine_reports_key_entry", (Object)(health.optBoolean("key_entry") ? 1 : 0));
        JSONObject forget = new JSONObject();
        forget.put((Object)"provider", (Object)provider);
        s.keyCall("/keys/forget", forget);
        // Typing a key and pressing the Options dialog's OK (without Save) must store it too.
        String okKey = "sk-calm-smoke-ok-" + java.util.UUID.randomUUID().toString().replace("-", "") + "OK42";
        s.keyRemember.get(provider).setSelected(false);
        s.keyField.get(provider).setText(okKey);
        s.saveParam(null);
        boolean storedOnOk = false;
        for (int i = 0; i < 50 && !storedOnOk; ++i) {
            Thread.sleep(100L);
            JSONObject st = s.keyCall("/keys/status", new JSONObject()).getJSONObject("providers").getJSONObject(provider);
            storedOnOk = st.optBoolean("configured") && "OK42".equals(st.optString("last4"));
        }
        checks.put((Object)"ok_button_stores_typed_key", (Object)(storedOnOk && s.keyField.get(provider).getPassword().length == 0 ? 1 : 0));
        JSONObject gone = s.keyCall("/keys/forget", forget);
        checks.put((Object)"key_forget_clears", (Object)(!gone.getJSONObject("status").optBoolean("configured") ? 1 : 0));
        // The key must not have reached ZAP's home (config.xml, zap.log, session db), CALM's install/data dir or the output.
        org.parosproxy.paros.model.Model.getSingleton().getOptionsParam().getConfig().save();
        java.util.List<Path> roots = java.util.List.of(Path.of(org.parosproxy.paros.Constant.getZapHome()), Path.of(System.getProperty("calm.install", "/nonexistent")), SmokeSupport.output());
        byte[] needle = key.getBytes(java.nio.charset.StandardCharsets.UTF_8);
        byte[] okNeedle = okKey.getBytes(java.nio.charset.StandardCharsets.UTF_8);
        int scanned = 0;
        java.util.List<String> leaks = new java.util.ArrayList<String>();
        for (Path root : roots) {
            if (!Files.isDirectory(root)) continue;
            try (java.util.stream.Stream<Path> walk = Files.walk(root)) {
                for (Path f : (Iterable<Path>)walk.filter(Files::isRegularFile)::iterator) {
                    if (Files.size(f) > 200_000_000L) continue;
                    ++scanned;
                    byte[] data = Files.readAllBytes(f);
                    if (SmokeSupport.indexOf(data, needle) >= 0 || SmokeSupport.indexOf(data, okNeedle) >= 0) leaks.add(f.toString());
                }
            }
        }
        checks.put((Object)"key_files_scanned", (Object)scanned);
        checks.put((Object)"key_not_on_disk", (Object)(leaks.isEmpty() && scanned > 0 ? 1 : 0));
        if (!leaks.isEmpty()) checks.put((Object)"key_leaks", (Object)leaks.toString());
    }

    static int indexOf(byte[] data, byte[] needle) {
        outer:
        for (int i = 0; i + needle.length <= data.length; ++i) {
            for (int j = 0; j < needle.length; ++j) {
                if (data[i + j] != needle[j]) continue outer;
            }
            return i;
        }
        return -1;
    }

    static void capture(ExtensionCalm.CalmPanel p, int width, String file) throws Exception {
        Dimension old = p.getSize();
        p.setSize(width, 800);
        SmokeSupport.layout((Container)((Object)p));
        p.responsive();
        SmokeSupport.layout((Container)((Object)p));
        SmokeSupport.layout((Container)((Object)p));
        BufferedImage image = new BufferedImage(width, 800, 1);
        Graphics2D g = image.createGraphics();
        p.printAll(g);
        g.dispose();
        ImageIO.write((RenderedImage)image, "png", SmokeSupport.output().resolve(file).toFile());
        p.setSize(old);
        SmokeSupport.layout((Container)((Object)p));
        p.responsive();
        SmokeSupport.layout((Container)((Object)p));
    }

    static void layout(Container c) {
        c.doLayout();
        for (Component child : c.getComponents()) {
            if (!(child instanceof Container)) continue;
            SmokeSupport.layout((Container)child);
        }
    }

    static void fail(Exception error) {
        try {
            java.io.StringWriter trace = new java.io.StringWriter();
            error.printStackTrace(new java.io.PrintWriter(trace));
            Files.writeString(SmokeSupport.output().resolve("native-smoke-error.txt"), (CharSequence)(trace + "\nChecks so far (step " + step + "):\n" + (checks == null ? "none" : checks.toString(2))), new OpenOption[0]);
        }
        catch (Exception exception) {
            // empty catch block
        }
    }

    static {
        checks = new JSONObject();
    }
}

