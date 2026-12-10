/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  net.sf.json.JSONArray
 *  net.sf.json.JSONObject
 */
package org.zaproxy.addon.calm;

import java.nio.charset.StandardCharsets;
import java.nio.file.FileSystems;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.OpenOption;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.attribute.FileAttribute;
import java.nio.file.attribute.PosixFilePermissions;
import java.security.MessageDigest;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HexFormat;
import java.util.List;
import java.util.Set;
import java.util.StringJoiner;
import net.sf.json.JSONArray;
import net.sf.json.JSONObject;

final class WorkspaceState {
    private final Path root;

    WorkspaceState(Path root) {
        this.root = root;
    }

    static String hash(String text) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8)));
        }
        catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }

    static String canonical(Object value) {
        if (value instanceof JSONObject) {
            JSONObject object = (JSONObject)value;
            ArrayList<String> keys = new ArrayList<String>();
            for (Object key : object.keySet()) {
                keys.add(String.valueOf(key));
            }
            Collections.sort(keys);
            StringJoiner out = new StringJoiner(",", "{", "}");
            for (String key : keys) {
                out.add(JSONArray.fromObject(List.of(key)).toString() + ":" + WorkspaceState.canonical(object.get(key)));
            }
            return out.toString();
        }
        if (value instanceof JSONArray) {
            StringJoiner out = new StringJoiner(",", "[", "]");
            for (Object item : (JSONArray)value) {
                out.add(WorkspaceState.canonical(item));
            }
            return out.toString();
        }
        return JSONArray.fromObject(Collections.singletonList(value)).toString();
    }

    static String key(JSONObject evidence, String scope, String route, String provider, String model, String signature) {
        if (signature == null || signature.isBlank()) {
            throw new IllegalArgumentException("Engine signature required for saved results");
        }
        return WorkspaceState.hash("calm-workspace/1\n" + scope + "\n" + route + "\n" + (String)(route.equals("/classify") ? "local" : provider + "\n" + model) + "\n" + signature + "\n" + WorkspaceState.canonical(evidence));
    }

    private Path path(String key) {
        return this.root.resolve(WorkspaceState.hash(key) + ".json");
    }

    private boolean posix() {
        return FileSystems.getDefault().supportedFileAttributeViews().contains("posix");
    }

    /*
     * WARNING - Removed try catching itself - possible behaviour change.
     */
    synchronized void put(String key, JSONObject value) throws Exception {
        byte[] bytes;
        Files.createDirectories(this.root, new FileAttribute[0]);
        if (Files.isSymbolicLink(this.root)) {
            throw new IllegalStateException("Workspace cannot be a symlink");
        }
        if (this.posix()) {
            Files.setPosixFilePermissions(this.root, PosixFilePermissions.fromString("rwx------"));
        }
        if ((bytes = value.toString().getBytes(StandardCharsets.UTF_8)).length > 64000000) {
            throw new IllegalArgumentException("Checkpoint exceeds 64 MB");
        }
        Path temp = this.posix() ? Files.createTempFile(this.root, "checkpoint-", ".tmp", PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rw-------"))) : Files.createTempFile(this.root, "checkpoint-", ".tmp", new FileAttribute[0]);
        try {
            Files.write(temp, bytes, new OpenOption[0]);
            Files.move(temp, this.path(key), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
        }
        finally {
            Files.deleteIfExists(temp);
        }
    }

    synchronized JSONObject get(String key) {
        try {
            Path file = this.path(key);
            if (Files.isSymbolicLink(this.root) || Files.isSymbolicLink(file) || !Files.isRegularFile(file, new LinkOption[0]) || Files.size(file) > 64000000L) {
                return null;
            }
            return JSONObject.fromObject((Object)Files.readString(file));
        }
        catch (Exception error) {
            return null;
        }
    }

    JSONObject cached(String key) {
        JSONObject value = this.get("result:" + key);
        if (value == null || !value.optBoolean("advisory_only") || !Set.of("TRUE_POSITIVE", "FALSE_POSITIVE", "UNCERTAIN").contains(value.optString("verdict"))) {
            return null;
        }
        return value;
    }

    void saveResult(String key, JSONObject value, String signature) throws Exception {
        JSONObject copy = JSONObject.fromObject((Object)value.toString());
        copy.put((Object)"_calm_saved_utc", (Object)Instant.now().toString());
        // Lets cleanup spot results that an engine update has made unusable (the signature is part of the key).
        copy.put((Object)"_calm_engine_signature", (Object)(signature == null ? "" : signature));
        this.put("result:" + key, copy);
    }

    // ---- Cleanup: saved results are small (a few KB each) but nothing used to delete them.
    static final long MAX_AGE_DAYS = 90L;
    static final long MAX_BYTES = 500L * 1024L * 1024L;

    record Usage(int files, long bytes) {
    }

    private List<Path> files() {
        ArrayList<Path> out = new ArrayList<Path>();
        if (!Files.isDirectory(this.root, LinkOption.NOFOLLOW_LINKS) || Files.isSymbolicLink(this.root)) {
            return out;
        }
        try (java.util.stream.Stream<Path> list = Files.list(this.root)) {
            list.filter(f -> Files.isRegularFile(f, LinkOption.NOFOLLOW_LINKS) && (f.getFileName().toString().endsWith(".json") || f.getFileName().toString().startsWith("checkpoint-"))).forEach(out::add);
        }
        catch (Exception ignored) {
            // An unreadable folder is treated as empty.
        }
        return out;
    }

    private static long size(Path file) {
        try {
            return Files.size(file);
        }
        catch (Exception e) {
            return 0L;
        }
    }

    synchronized Usage usage() {
        int n = 0;
        long bytes = 0L;
        for (Path f : this.files()) {
            ++n;
            bytes += WorkspaceState.size(f);
        }
        return new Usage(n, bytes);
    }

    /** Delete every saved result and batch report. The review/decision log lives elsewhere and is not touched. */
    synchronized Usage clearAll() {
        int n = 0;
        long bytes = 0L;
        for (Path f : this.files()) {
            long b = WorkspaceState.size(f);
            try {
                if (Files.deleteIfExists(f)) {
                    ++n;
                    bytes += b;
                }
            }
            catch (Exception ignored) {
                // Left in place; a later clear retries it.
            }
        }
        return new Usage(n, bytes);
    }

    /**
     * Remove saved single results that can no longer be used or are past their limits: results made by a
     * different engine version, results older than maxAgeDays, then the oldest results while the folder is
     * over maxBytes. Batch reports are kept (the 50 newest; older ones are removed as they fall off the list).
     */
    synchronized Usage prune(String signature, Instant now, long maxAgeDays, long maxBytes) {
        record Saved(Path file, Instant when, long bytes) {
        }
        int n = 0;
        long freed = 0L;
        long total = 0L;
        ArrayList<Saved> results = new ArrayList<Saved>();
        Instant cutoff = now.minus(java.time.Duration.ofDays(maxAgeDays));
        for (Path f : this.files()) {
            long b = WorkspaceState.size(f);
            String name = f.getFileName().toString();
            try {
                if (name.startsWith("checkpoint-")) {
                    // A temp file from an interrupted write.
                    if (Files.getLastModifiedTime(f, LinkOption.NOFOLLOW_LINKS).toInstant().isBefore(now.minus(java.time.Duration.ofDays(1L))) && Files.deleteIfExists(f)) {
                        ++n;
                        freed += b;
                        continue;
                    }
                    total += b;
                    continue;
                }
                JSONObject value = b > 64000000L ? null : JSONObject.fromObject((Object)Files.readString(f));
                if (value == null || !value.has("_calm_saved_utc") || !value.has("verdict") || value.optString("contract").equals("calm-batch/1") || value.has("reference")) {
                    total += b;
                    continue;
                }
                Instant when;
                try {
                    when = Instant.parse(value.optString("_calm_saved_utc"));
                }
                catch (Exception e) {
                    when = Files.getLastModifiedTime(f, LinkOption.NOFOLLOW_LINKS).toInstant();
                }
                String made = value.optString("_calm_engine_signature");
                boolean otherEngine = signature != null && !signature.isBlank() && !made.isBlank() && !made.equals(signature);
                if ((otherEngine || when.isBefore(cutoff)) && Files.deleteIfExists(f)) {
                    ++n;
                    freed += b;
                    continue;
                }
                total += b;
                results.add(new Saved(f, when, b));
            }
            catch (Exception ignored) {
                total += b;
            }
        }
        results.sort((a, b) -> a.when().compareTo(b.when()));
        for (Saved oldest : results) {
            if (total <= maxBytes) break;
            try {
                if (Files.deleteIfExists(oldest.file())) {
                    ++n;
                    freed += oldest.bytes();
                    total -= oldest.bytes();
                }
            }
            catch (Exception ignored) {
                // Try the next one.
            }
        }
        return new Usage(n, freed);
    }

    /** Delete one batch report and its row checkpoints. */
    synchronized void deleteBatch(String id) {
        JSONObject report = this.get("batch:" + id);
        JSONArray rows = report == null ? null : report.optJSONArray("findings");
        int count = rows == null ? 0 : Math.min(rows.size(), 10000);
        try {
            for (int i = 0; i < count; ++i) {
                Files.deleteIfExists(this.path("row:" + id + ":" + i));
            }
            Files.deleteIfExists(this.path("batch:" + id));
        }
        catch (Exception ignored) {
            // A later fall-off or Clear Saved Results removes what is left.
        }
    }

    ResumeDecision resumeDecision(String key, Set<String> interrupted) {
        JSONObject value = this.cached(key);
        return new ResumeDecision(value, value == null && interrupted.contains(key));
    }

    void startBatch(JSONObject report) throws Exception {
        this.saveBatch(report);
        JSONObject latest = new JSONObject();
        latest.put((Object)"batch_id", (Object)report.getString("batch_id"));
        this.put("latest-batch", latest);
    }

    void saveRow(String id, int index, JSONObject row) throws Exception {
        this.put("row:" + id + ":" + index, row);
    }

    JSONObject latestBatch() {
        JSONObject latest = this.get("latest-batch");
        if (latest == null) {
            return null;
        }
        return this.loadBatch(latest.optString("batch_id"));
    }

    JSONObject loadBatch(String id) {
        JSONObject report = this.get("batch:" + id);
        if (report == null || !report.optString("contract").equals("calm-batch/1") || !id.equals(report.optString("batch_id"))) {
            return null;
        }
        JSONArray rows = report.optJSONArray("findings");
        if (rows == null || rows.size() > 10000) {
            return null;
        }
        for (int i = 0; i < rows.size(); ++i) {
            JSONObject saved = this.get("row:" + id + ":" + i);
            if (saved == null || !saved.optString("reference").equals(rows.getJSONObject(i).optString("reference"))) continue;
            rows.set(i, (Object)saved);
        }
        if (report.optString("status").equals("RUNNING")) {
            report.put((Object)"status", (Object)"INTERRUPTED");
        }
        report.put((Object)"completed", (Object)WorkspaceState.completed(rows));
        report.put((Object)"total", (Object)rows.size());
        return report;
    }

    synchronized void saveBatch(JSONObject report) throws Exception {
        JSONArray old;
        this.put("batch:" + report.getString("batch_id"), report);
        JSONObject index = this.get("batch-index");
        JSONArray jSONArray = old = index == null ? new JSONArray() : index.optJSONArray("batches");
        if (old == null) {
            old = new JSONArray();
        }
        JSONObject summary = new JSONObject();
        for (String field : new String[]{"batch_id", "source", "source_scope", "provider", "model", "mode", "status", "started_utc", "finished_utc", "provider_call_limit"}) {
            if (!report.has(field)) continue;
            summary.put((Object)field, report.get(field));
        }
        JSONArray rows = report.getJSONArray("findings");
        summary.put((Object)"total", (Object)rows.size());
        summary.put((Object)"completed", (Object)WorkspaceState.completed(rows));
        JSONArray items = new JSONArray();
        items.add((Object)summary);
        ArrayList<String> dropped = new ArrayList<String>();
        for (Object value : old) {
            JSONObject item = (JSONObject)value;
            if (item.optString("batch_id").equals(report.optString("batch_id"))) continue;
            if (items.size() >= 50) {
                dropped.add(item.optString("batch_id"));
                continue;
            }
            items.add((Object)item);
        }
        JSONObject next = new JSONObject();
        next.put((Object)"batches", (Object)items);
        this.put("batch-index", next);
        // A batch that falls off the Saved Results list can't be opened again, so its files go too.
        for (String id : dropped) {
            if (!id.isBlank()) {
                this.deleteBatch(id);
            }
        }
    }

    JSONArray dashboard() {
        JSONArray rows;
        JSONObject index = this.get("batch-index");
        JSONArray jSONArray = rows = index == null ? null : index.optJSONArray("batches");
        if (rows != null) {
            return rows;
        }
        JSONArray fallback = new JSONArray();
        JSONObject latest = this.latestBatch();
        if (latest != null) {
            JSONObject item = JSONObject.fromObject((Object)latest.toString());
            item.remove("findings");
            fallback.add((Object)item);
        }
        return fallback;
    }

    static int completed(JSONArray rows) {
        int count = 0;
        for (Object item : rows) {
            if (!((JSONObject)item).optString("status").equals("COMPLETED")) continue;
            ++count;
        }
        return count;
    }

    record ResumeDecision(JSONObject cached, boolean hold) {
    }
}

