/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  net.sf.json.JSONArray
 *  net.sf.json.JSONNull
 *  net.sf.json.JSONObject
 *  org.parosproxy.paros.control.Control
 *  org.parosproxy.paros.core.scanner.Alert
 *  org.parosproxy.paros.extension.AbstractPanel
 *  org.parosproxy.paros.extension.ExtensionAdaptor
 *  org.parosproxy.paros.extension.ExtensionHook
 *  org.parosproxy.paros.extension.ExtensionPopupMenuItem
 *  org.parosproxy.paros.model.HistoryReference
 *  org.parosproxy.paros.network.HttpMessage
 *  org.parosproxy.paros.view.AbstractParamPanel
 *  org.zaproxy.zap.extension.alert.AlertNode
 *  org.zaproxy.zap.extension.alert.ExtensionAlert
 */
package org.zaproxy.addon.calm;

import java.awt.BorderLayout;
import java.awt.CardLayout;
import java.awt.FlowLayout;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import javax.swing.Icon;
import javax.swing.JPopupMenu;
import javax.swing.ListCellRenderer;
import javax.swing.ScrollPaneConstants;
import javax.swing.ToolTipManager;
import java.awt.Color;
import java.awt.Component;
import java.awt.Dimension;
import java.awt.Font;
import java.awt.GridLayout;
import java.awt.Insets;
import java.awt.Point;
import java.awt.Rectangle;
import java.awt.event.ComponentAdapter;
import java.awt.event.ComponentEvent;
import java.awt.event.HierarchyEvent;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.net.InetSocketAddress;
import java.net.Proxy;
import java.net.ProxySelector;
import java.net.Socket;
import java.net.SocketAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.OpenOption;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.nio.file.attribute.FileAttribute;
import java.nio.file.attribute.PosixFilePermissions;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Base64;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Properties;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.CancellationException;
import javax.swing.BorderFactory;
import javax.swing.Box;
import javax.swing.BoxLayout;
import javax.swing.ButtonGroup;
import javax.swing.DefaultListModel;
import javax.swing.JButton;
import javax.swing.JCheckBox;
import javax.swing.JComboBox;
import javax.swing.JComponent;
import javax.swing.JFileChooser;
import javax.swing.JLabel;
import javax.swing.JList;
import javax.swing.JMenuItem;
import javax.swing.JOptionPane;
import javax.swing.JPanel;
import javax.swing.JPasswordField;
import javax.swing.JProgressBar;
import javax.swing.JScrollPane;
import javax.swing.JSpinner;
import javax.swing.JSplitPane;
import javax.swing.JTabbedPane;
import javax.swing.JTable;
import javax.swing.JTextArea;
import javax.swing.JTextField;
import javax.swing.JToggleButton;
import javax.swing.JTree;
import javax.swing.RowFilter;
import javax.swing.RowSorter;
import javax.swing.Scrollable;
import javax.swing.SortOrder;
import javax.swing.SpinnerNumberModel;
import javax.swing.SwingUtilities;
import javax.swing.SwingWorker;
import javax.swing.Timer;
import javax.swing.UIManager;
import javax.swing.event.DocumentEvent;
import javax.swing.event.DocumentListener;
import javax.swing.text.DefaultCaret;
import javax.swing.filechooser.FileNameExtensionFilter;
import javax.swing.table.DefaultTableModel;
import javax.swing.table.TableRowSorter;
import javax.swing.tree.TreePath;
import net.sf.json.JSONArray;
import net.sf.json.JSONNull;
import net.sf.json.JSONObject;
import org.parosproxy.paros.control.Control;
import org.parosproxy.paros.core.scanner.Alert;
import org.parosproxy.paros.extension.AbstractPanel;
import org.parosproxy.paros.extension.ExtensionAdaptor;
import org.parosproxy.paros.extension.ExtensionHook;
import org.parosproxy.paros.extension.ExtensionPopupMenuItem;
import org.parosproxy.paros.model.HistoryReference;
import org.parosproxy.paros.network.HttpMessage;
import org.parosproxy.paros.view.AbstractParamPanel;
import org.zaproxy.addon.calm.BatchReportState;
import org.zaproxy.addon.calm.BatchRunner;
import org.zaproxy.addon.calm.EvidenceBundle;
import org.zaproxy.addon.calm.FindingFilters;
import org.zaproxy.addon.calm.FindingGroups;
import org.zaproxy.addon.calm.PlainTextTable;
import org.zaproxy.addon.calm.Readiness;
import org.zaproxy.addon.calm.ReportComparison;
import org.zaproxy.addon.calm.ReportImporter;
import org.zaproxy.addon.calm.ReviewHandoff;
import org.zaproxy.addon.calm.SmokeSupport;
import org.zaproxy.addon.calm.WorkspaceState;
import org.zaproxy.zap.extension.alert.AlertNode;
import org.zaproxy.zap.extension.alert.ExtensionAlert;

public class ExtensionCalm
extends ExtensionAdaptor {
    CalmPanel panel;
    ExtensionPopupMenuItem alertPopup;
    ExtensionPopupMenuItem analyzePopup;
    private String endpoint = "http://127.0.0.1:8876";
    private String provider = ExtensionCalm.knownProvider(System.getenv("CALM_PROVIDER")) ? System.getenv("CALM_PROVIDER") : "Anthropic";
    private String model = ExtensionCalm.defaultModel(this.provider);
    private String tokenFile;
    private final Path installRoot;
    private final int enginePort;
    private Process startedEngine;
    Settings settings;
    private final String ephemeralSession = UUID.randomUUID().toString();
    private final WorkspaceState workspace;
    private final boolean windows = System.getProperty("os.name").toLowerCase(Locale.ROOT).startsWith("windows");

    /** Models the CALM trees were trained on. Claude Opus 5.5 is the default; the other two are experimental. */
    static String defaultModel(String provider) {
        return "OpenAI".equals(provider) ? "gpt-6.2-astra" : ("Gemini".equals(provider) ? "gemini-3.8-flash" : "claude-opus-5-5");
    }

    static boolean knownProvider(String provider) {
        return "Anthropic".equals(provider) || "OpenAI".equals(provider) || "Gemini".equals(provider);
    }

    static boolean experimentalProvider(String provider) {
        return "OpenAI".equals(provider) || "Gemini".equals(provider);
    }

    private String sessionScope() {
        String file = this.getModel().getSession().getFileName();
        String identity = file == null || file.isBlank() ? this.ephemeralSession + ":" + System.identityHashCode(this.getModel().getSession()) : Path.of(file, new String[0]).toAbsolutePath().normalize().toString();
        return WorkspaceState.hash(identity + ":" + this.getModel().getSession().getSessionId());
    }

    public ExtensionCalm() {
        super("ExtensionCalm");
        this.setI18nPrefix("calm");
        String local = System.getenv("LOCALAPPDATA");
        String xdg = System.getenv("XDG_DATA_HOME");
        Path defaultRoot = this.windows ? Path.of(local == null ? System.getProperty("user.home") : local, "CALM") : Path.of((String)(xdg == null || xdg.isBlank() ? System.getProperty("user.home") + "/.local/share" : xdg), "calm");
        this.installRoot = Path.of(System.getProperty("calm.install", defaultRoot.toString()), new String[0]).toAbsolutePath().normalize();
        Properties settings = new Properties();
        try (InputStream in2 = Files.newInputStream(this.installRoot.resolve("settings.properties"), new OpenOption[0]);){
            settings.load(in2);
        }
        catch (Exception in2) {
            // empty catch block
        }
        String savedProvider = settings.getProperty("provider", this.provider);
        if (ExtensionCalm.knownProvider(savedProvider)) {
            this.provider = savedProvider;
        }
        this.model = ExtensionCalm.defaultModel(this.provider);
        int configured = 8876;
        try {
            configured = Integer.parseInt(settings.getProperty("port", "8876"));
        }
        catch (Exception exception) {
            // empty catch block
        }
        this.enginePort = configured >= 1024 && configured <= 65535 ? configured : 8876;
        this.endpoint = "http://127.0.0.1:" + this.enginePort;
        this.tokenFile = this.installRoot.resolve("data/bridge.token").toString();
        this.workspace = new WorkspaceState(this.installRoot.resolve("data/workspace"));
    }

    private synchronized void ensureEngine() throws Exception {
        try (Socket socket2 = new Socket();){
            socket2.connect(new InetSocketAddress("127.0.0.1", this.enginePort), 250);
            return;
        }
        catch (IOException socket2) {
            Path runtime = this.installRoot.resolve("app/runtime/pythonw.exe");
            Path script = this.installRoot.resolve("app/engine/bridge.py");
            if (this.windows && !Files.isRegularFile(runtime, new LinkOption[0]) || !Files.isRegularFile(script, new LinkOption[0])) {
                throw new Exception("Run CALM Setup to install the local engine.");
            }
            Files.createDirectories(this.installRoot.resolve("data"), new FileAttribute[0]);
            if (!this.windows) {
                Files.setPosixFilePermissions(this.installRoot.resolve("data"), PosixFilePermissions.fromString("rwx------"));
            }
            if (this.startedEngine == null || !this.startedEngine.isAlive()) {
                ProcessBuilder process = new ProcessBuilder(this.windows ? runtime.toString() : "python3", "-I", "-B", script.toString());
                process.directory(script.getParent().toFile());
                process.environment().put("CALM_DATA", this.installRoot.resolve("data").toString());
                process.environment().put("CALM_PORT", String.valueOf(this.enginePort));
                process.environment().put("CALM_PROVIDER", this.provider);
                process.redirectErrorStream(true);
                process.redirectOutput(ProcessBuilder.Redirect.appendTo(this.installRoot.resolve("data/engine.log").toFile()));
                this.startedEngine = process.start();
            }
            for (int attempt = 0; attempt < 50; ++attempt) {
                try (Socket socket3 = new Socket();){
                    socket3.connect(new InetSocketAddress("127.0.0.1", this.enginePort), 150);
                    return;
                }
                catch (IOException iOException) {
                    if (!this.startedEngine.isAlive()) {
                        throw new Exception("Local engine could not start. Run CALM Setup / Check Installation.");
                    }
                    Thread.sleep(100L);
                    continue;
                }
            }
            throw new Exception("Local engine startup timed out. Run CALM Setup / Check Installation.");
        }
    }

    public void destroy() {
        if (this.reportsExtension != null && this.reportsHandler != null) {
            try {
                this.reportsExtension.getClass().getMethod("removeReportDataHandler", this.reportsHandlerType).invoke(this.reportsExtension, this.reportsHandler);
            }
            catch (Throwable ignored) {
                // ZAP is shutting down
            }
        }
        if (this.panel != null) {
            this.panel.batchStop = true;
        }
        if (this.startedEngine != null && this.startedEngine.isAlive()) {
            this.startedEngine.destroy();
        }
        super.destroy();
    }

    /** Tools > Options > CALM, where the API keys section lives. */
    void openKeySettings() {
        try {
            Control.getSingleton().getMenuToolsControl().options("CALM");
        }
        catch (Exception e) {
            this.configure();
        }
    }

    private void configure() {
        if (!this.windows) {
            JOptionPane.showMessageDialog((Component)((Object)this.panel), "Local classifier: ready without an API key.\nFor LLM / Hybrid, add your provider key under Tools > Options > CALM > API keys.\nIt is kept in your OS keyring (macOS Keychain or the Secret Service keyring), or for this session only.\nKeys set in the environment ZAP was started from (launch.py --ask-key) take precedence.", "CALM Setup", 1);
            return;
        }
        Path setup = this.installRoot.resolve("CALM-Setup.exe");
        try {
            if (!Files.isRegularFile(setup, new LinkOption[0])) {
                throw new Exception("Run CALM-Setup.exe from your installer package.");
            }
            new ProcessBuilder(setup.toString(), "--configure", "--root", this.installRoot.toString()).start();
        }
        catch (Exception e) {
            JOptionPane.showMessageDialog((Component)((Object)this.panel), PlainText.msg(e.getMessage()), "CALM Setup", 1);
        }
    }

    public String getDescription() {
        return "CALM advisory-only triage with local engine";
    }

    public void hook(ExtensionHook hook) {
        super.hook(hook);
        if (!this.hasView()) {
            return;
        }
        this.panel = new CalmPanel();
        hook.getHookView().addStatusPanel((AbstractPanel)this.panel);
        this.settings = new Settings();
        hook.getHookView().addOptionPanel((AbstractParamPanel)this.settings);
        JMenuItem choose = new JMenuItem("CALM: Import alert by ID...");
        choose.addActionListener(e -> this.chooseAlert());
        hook.getHookMenu().addToolsMenuItem(choose);
        JButton toolbar = new JButton("CALM");
        toolbar.addActionListener(e -> this.panel.setTabFocus());
        hook.getHookView().addMainToolBarComponent((Component)toolbar);
        this.alertPopup = new ExtensionPopupMenuItem("Show in CALM"){
            private Alert selected;
            {
                this.addActionListener(e -> {
                    if (this.selected != null) {
                        ExtensionCalm.this.panel.importAlert(this.selected);
                    }
                });
            }

            public boolean isEnableForComponent(Component c) {
                List<Alert> picked = ExtensionCalm.selectedAlerts(c);
                this.selected = picked.size() == 1 ? picked.get(0) : null;
                return this.selected != null;
            }

            public boolean isSafe() {
                return true;
            }
        };
        this.analyzePopup = new ExtensionPopupMenuItem("Analyze in CALM"){
            private List<Alert> selected = List.of();
            {
                this.addActionListener(e -> {
                    if (!this.selected.isEmpty()) {
                        ExtensionCalm.this.panel.analyzeSelectedAlerts(this.selected);
                    }
                });
            }

            public boolean isEnableForComponent(Component c) {
                this.selected = ExtensionCalm.selectedAlerts(c);
                this.setText(this.selected.size() > 1 ? "Analyze " + this.selected.size() + " alerts in CALM" : "Analyze in CALM");
                return !this.selected.isEmpty();
            }

            public boolean isSafe() {
                return true;
            }
        };
        hook.getHookMenu().addPopupMenuItem(this.analyzePopup);
        hook.getHookMenu().addPopupMenuItem(this.alertPopup);
    }

    /** Alerts selected in ZAP's Alerts tree; a selected group node stands for all of its instances. */
    static List<Alert> selectedAlerts(Component c) {
        ArrayList<Alert> out = new ArrayList<Alert>();
        if (!(c instanceof JTree) || ((JTree)c).getSelectionPaths() == null) {
            return out;
        }
        HashSet<Integer> seen = new HashSet<Integer>();
        for (TreePath p : ((JTree)c).getSelectionPaths()) {
            if (p.getLastPathComponent() instanceof AlertNode) {
                ExtensionCalm.collectAlerts((AlertNode)p.getLastPathComponent(), out, seen);
            }
        }
        return out;
    }

    private static void collectAlerts(AlertNode node, List<Alert> out, Set<Integer> seen) {
        if (node.isLeaf()) {
            Alert a = node.getAlert();
            if (a != null && seen.add(a.getAlertId())) {
                out.add(a);
            }
            return;
        }
        for (int i = 0; i < node.getChildCount(); ++i) {
            if (node.getChildAt(i) instanceof AlertNode) {
                ExtensionCalm.collectAlerts((AlertNode)node.getChildAt(i), out, seen);
            }
        }
    }

    // When this ZAP run started; reports written since then count as "live" reports.
    final long startedMillis = System.currentTimeMillis();
    // Reports generated in this ZAP run, recorded by the Reports add-on hook below: {millis, template, directory}.
    final List<String[]> generatedReports = java.util.Collections.synchronizedList(new ArrayList<String[]>());
    private Object reportsExtension;
    private Object reportsHandler;
    private Class<?> reportsHandlerType;

    private void watchReports() {
        try {
            Object reports = Control.getSingleton().getExtensionLoader().getExtensionByClassName("org.zaproxy.addon.reports.ExtensionReports");
            if (reports == null) {
                return;
            }
            Object source = reports;
            ClassLoader loader = reports.getClass().getClassLoader();
            Class<?> type = Class.forName("org.zaproxy.addon.reports.ExtensionReports$ReportDataHandler", false, loader);
            Object handler = java.lang.reflect.Proxy.newProxyInstance(loader, new Class[]{type}, (proxy, method, args) -> {
                switch (method.getName()) {
                    case "handle": {
                        this.reportGenerated(source, args == null || args.length == 0 ? null : args[0]);
                        return null;
                    }
                    case "hashCode": {
                        return System.identityHashCode(proxy);
                    }
                    case "equals": {
                        return args != null && args.length == 1 && proxy == args[0];
                    }
                    case "toString": {
                        return "CALM report watcher";
                    }
                }
                return null;
            });
            reports.getClass().getMethod("addReportDataHandler", type).invoke(reports, handler);
            this.reportsExtension = reports;
            this.reportsHandler = handler;
            this.reportsHandlerType = type;
        }
        catch (Throwable ignored) {
            // Reports add-on missing or changed; Import Report still lists JSON files in the report folders.
        }
    }

    private static String reflectString(Object target, String method) {
        try {
            Object value = target == null ? null : target.getClass().getMethod(method).invoke(target);
            return value == null ? "" : value.toString();
        }
        catch (Throwable e) {
            return "";
        }
    }

    static boolean isZapReport(Path file) {
        try (InputStream in = Files.newInputStream(file, new OpenOption[0]);){
            String head = new String(in.readNBytes(4096), StandardCharsets.UTF_8);
            return head.contains("\"@programName\"") || head.contains("\"calm-evidence/1\"");
        }
        catch (IOException e) {
            return false;
        }
    }

    static boolean hasRequests(Path file) {
        try {
            if (Files.size(file) > ReportImporter.MAX_BYTES) {
                return false;
            }
            String text = Files.readString(file);
            return text.contains("\"request-header\"") || text.contains("\"calm-evidence/1\"");
        }
        catch (IOException e) {
            return false;
        }
    }

    private void reportGenerated(Object reports, Object data) {
        Object param = null;
        try {
            param = reports.getClass().getMethod("getReportParam").invoke(reports);
        }
        catch (Throwable ignored) {
            // keep going with what ReportData offers
        }
        String template = reflectString(data, "getTemplateName");
        if (template.isBlank()) {
            template = reflectString(param, "getTemplate");
        }
        this.generatedReports.add(new String[]{String.valueOf(System.currentTimeMillis()), template, reflectString(param, "getReportDirectory")});
    }

    boolean reportsWatched() {
        return this.reportsHandler != null;
    }

    public void postInit() {
        super.postInit();
        this.watchReports();
        if (this.hasView() && Boolean.getBoolean("calm.smoke")) {
            new Timer(20000, e -> {
                ((Timer)e.getSource()).stop();
                SmokeSupport.start(this);
            }).start();
        }
    }

    private void chooseAlert() {
        ExtensionAlert ext = (ExtensionAlert)Control.getSingleton().getExtensionLoader().getExtension(ExtensionAlert.class);
        List<Alert> alerts = ext.getAllAlerts();
        if (alerts.isEmpty()) {
            JOptionPane.showMessageDialog((Component)((Object)this.panel), "No alerts in this session. Select an existing lab alert, or use the isolated demo fixture.");
            return;
        }
        JComboBox<String> choices = new JComboBox<String>();
        for (Alert a : alerts) {
            choices.addItem("#" + a.getAlertId() + " | " + a.getName() + " | " + a.getUri() + " | " + a.getParam());
        }
        if (JOptionPane.showConfirmDialog((Component)((Object)this.panel), PlainText.msg(choices), "Import exact ZAP alert (read only)", 2) == 0) {
            this.panel.importAlert((Alert)alerts.get(choices.getSelectedIndex()));
        }
    }

    private JSONObject message(int id, HttpMessage m) {
        JSONObject x = new JSONObject();
        x.put((Object)"id", (Object)String.valueOf(id));
        x.put((Object)"requestHeader", (Object)m.getRequestHeader().toString());
        x.put((Object)"requestBody", (Object)m.getRequestBody().toString());
        x.put((Object)"responseHeader", (Object)m.getResponseHeader().toString());
        x.put((Object)"responseBody", (Object)m.getResponseBody().toString());
        x.put((Object)"requestBodyBase64", (Object)Base64.getEncoder().encodeToString(m.getRequestBody().getBytes()));
        x.put((Object)"responseBodyBase64", (Object)Base64.getEncoder().encodeToString(m.getResponseBody().getBytes()));
        return x;
    }

    JSONObject envelope(Alert a) throws Exception {
        int source;
        JSONObject d = new JSONObject();
        JSONObject x = new JSONObject();
        x.put((Object)"id", (Object)String.valueOf(a.getAlertId()));
        x.put((Object)"pluginId", (Object)String.valueOf(a.getPluginId()));
        x.put((Object)"cweid", (Object)String.valueOf(a.getCweId()));
        x.put((Object)"alert", (Object)a.getName());
        x.put((Object)"url", (Object)a.getUri());
        x.put((Object)"method", (Object)a.getMethod());
        x.put((Object)"param", (Object)a.getParam());
        x.put((Object)"attack", (Object)a.getAttack());
        x.put((Object)"evidence", (Object)a.getEvidence());
        x.put((Object)"other", (Object)a.getOtherInfo());
        x.put((Object)"risk", (Object)a.getRisk());
        x.put((Object)"confidence", (Object)a.getConfidence());
        int id = a.getHistoryId();
        x.put((Object)"messageId", (Object)String.valueOf(id));
        JSONArray messages = new JSONArray();
        HttpMessage m = null;
        try {
            if (id > 0) {
                m = new HistoryReference(id).getHttpMessage();
            }
        }
        catch (Exception exception) {
            // empty catch block
        }
        if (m != null) {
            messages.add((Object)this.message(id, m));
        }
        if ((source = a.getSourceHistoryId()) > 0) {
            x.put((Object)"sourceMessageId", (Object)String.valueOf(source));
            if (source != id) {
                try {
                    messages.add((Object)this.message(source, new HistoryReference(source).getHttpMessage()));
                }
                catch (Exception exception) {
                    // empty catch block
                }
            }
        }
        d.put((Object)"contract", (Object)"calm-zap/1");
        d.put((Object)"alert", (Object)x);
        d.put((Object)"messages", (Object)messages);
        d.put((Object)"session_id", (Object)String.valueOf(this.getModel().getSession().getSessionId()));
        JSONObject provenance = new JSONObject();
        provenance.put((Object)"chain_complete", (Object)false);
        provenance.put((Object)"source", (Object)"ZAP direct HistoryReference");
        d.put((Object)"provenance", (Object)provenance);
        return d;
    }

    JSONObject call(String route, JSONObject data) throws Exception {
        URI uri;
        if (route.equals("/health")) {
            this.ensureEngine();
        }
        if (!("http".equals((uri = URI.create(this.endpoint)).getScheme()) && "127.0.0.1".equals(uri.getHost()) && uri.getPort() == this.enginePort && uri.getPath().isEmpty() && uri.getUserInfo() == null && uri.getQuery() == null && uri.getFragment() == null)) {
            throw new Exception("Only the configured loopback engine endpoint is supported");
        }
        String token = Files.readString(Path.of(this.tokenFile, new String[0])).trim();
        HttpClient client = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(3L)).proxy(new ProxySelector(){

            @Override
            public List<Proxy> select(URI u) {
                return List.of(Proxy.NO_PROXY);
            }

            @Override
            public void connectFailed(URI u, SocketAddress a, IOException e) {
            }
        }).build();
        HttpRequest.Builder request = HttpRequest.newBuilder(URI.create(this.endpoint + route)).timeout(Duration.ofSeconds(route.equals("/analyze") || route.equals("/hybrid") ? 960L : 90L)).header("X-CALM-Token", token);
        if (data == null) {
            request.GET();
        } else {
            request.header("Content-Type", "application/json").POST(HttpRequest.BodyPublishers.ofString(data.toString()));
        }
        HttpResponse<String> response = client.send(request.build(), HttpResponse.BodyHandlers.ofString());
        JSONObject result = JSONObject.fromObject((Object)response.body());
        if (response.statusCode() != 200) {
            throw new BridgeError(result.optString("error_code"), result.optString("error", "Engine request failed"));
        }
        return result;
    }

    class CalmPanel
    extends AbstractPanel {
        JTextArea summary = this.area();
        JTextArea request = this.area();
        JTextArea response = this.area();
        JTextArea warnings = this.area();
        JTextArea result = this.area();
        JTextArea status = this.area();
        JTextArea notes = new JTextArea(3, 24);
        JTextArea controls = this.area();
        JComboBox<String> providerChoice = new JComboBox<String>(new String[]{"Anthropic", "OpenAI", "Gemini"});
        JSONObject latestHealth;
        JComboBox<String> mode = new JComboBox<String>(new String[]{"LLM", "Classifier", "Hybrid"});
        JComboBox<String> review = new JComboBox<String>(new String[]{"Agree with CALM", "Disagree", "Needs More Review"});
        JSONObject current;
        long revision = 0L;
        boolean busy = false;
        boolean connected = false;
        boolean llm = false;
        boolean classifier = false;
        List<JButton> actions = new ArrayList<JButton>();
        DefaultListModel<Alert> findings = new DefaultListModel();
        JList<Alert> list = new JList<Alert>(this.findings);
        // Results kept per analysis context (mode, plus provider/model for LLM and Hybrid), so switching
        // mode or provider and back shows earlier results instead of losing them. `assessments` is the
        // map for the context that is selected now.
        final Map<String, Map<Integer, JSONObject>> resultsByContext = new HashMap<String, Map<Integer, JSONObject>>();
        Map<Integer, JSONObject> assessments = new HashMap<Integer, JSONObject>();
        long restoreGeneration = 0L;
        boolean pruned = false;
        JLabel engine = new JLabel("Engine: checking");
        JLabel verdict = new JLabel("Select a finding");
        JLabel calmScore = new JLabel(" ");
        JLabel quality = new JLabel("Evidence quality: awaiting evidence");
        JLabel counts = new JLabel("No findings imported");
        JProgressBar confidence = new JProgressBar(0, 100);
        JButton analyze;
        JButton analyzeAll = new JButton("Analyze All Findings");
        JButton openReport = new JButton("Open Report");
        JButton cancelBatch = new JButton("Cancel Batch");
        JButton viewBatch = new JButton("Batch Report");
        JProgressBar batchProgress = new JProgressBar();
        JLabel connectionStatus = new JLabel("Provider connection: not tested in this session");
        JTextArea nextEvidence = this.area();
        JButton relatedFindings = new JButton("Related Findings");
        JButton readiness = new JButton("Readiness");
        boolean preparingPreview = false;
        volatile boolean previewStop = false;
        JButton stopPreview = new JButton("Cancel Preview");
        JButton compareReports = new JButton("Compare Reports");
        JButton openReview = new JButton("Open Review Handoff");
        JButton resumeBatch = new JButton("Resume Batch");
        JButton savedResults = new JButton("Saved Results");
        JButton exportEvidence = new JButton("Export Evidence Bundle");
        JSpinner parallel = new JSpinner(new SpinnerNumberModel(6, 1, 16, 1));
        JComboBox<String> findingFilter = new JComboBox<String>(FindingFilters.OPTIONS);
        JTextField findingSearch = new JTextField(16);
        Map<Integer, Alert> knownFindings = new LinkedHashMap<Integer, Alert>();
        Map<Integer, Alert> importedAlerts = new LinkedHashMap<Integer, Alert>();
        Map<Integer, JSONObject> importedEnvelopes = new HashMap<Integer, JSONObject>();
        Map<String, Integer> importedRefs = new HashMap<String, Integer>();
        String importedName = "";
        // Where the findings list comes from: "session" (live ZAP alerts), "report" (an imported file) or "none" (cleared).
        String source = "session";
        JLabel sourceLabel = new JLabel(" ");
        final Set<Path> reportFolders = new java.util.LinkedHashSet<Path>();
        int currentAlertId = 0;
        boolean filtering = false;
        String sourceScope = "";
        String activeBatchScope = "";
        JSONObject resumeFrom;
        volatile boolean batchStop;
        boolean batchRunning = false;
        JSONObject batchReport;
        JToggleButton chatToggle;
        JPanel chatDetails;
        String sessionKey = "";
        JSplitPane allSplit;
        JSplitPane mainSplit;
        JToggleButton[] modes = new JToggleButton[3];
        JTabbedPane tabs = new JTabbedPane();

        JLabel findingCount = new JLabel(" ");
        JTextArea analyzerInfo = this.note("");
        JPanel findingCards = new JPanel(new CardLayout());

        CalmPanel() {
            this.setName("CALM");
            this.setLayout(new BorderLayout(0, 6));
            this.setBorder(BorderFactory.createEmptyBorder(6, 8, 6, 8));
            this.setShowByDefault(true);
            this.setHideable(false);

            // ---- Toolbar: batch actions on the left, engine / provider / setup on the right
            JPanel actionsRow = this.row();
            this.primary(this.analyzeAll);
            this.analyzeAll.setToolTipText("Analyze every finding in the list (live ZAP session alerts or the imported report), several at a time (see Parallel requests). Advisory only: ZAP alerts are never changed.");
            actionsRow.add(this.analyzeAll);
            this.openReport.setText("Import Report...");
            this.openReport.setToolTipText("Pick a ZAP JSON report written since ZAP started, or browse for any report or CALM evidence bundle. Nothing is analyzed until you choose.");
            actionsRow.add(this.openReport);
            JLabel parallelLabel = new JLabel("Parallel requests");
            String parallelTip = "How many findings Analyze All sends to the provider at the same time (1 to 16). Each finding is still sent once, with the same request; rate-limit or overload answers are retried automatically. Lower it if the provider keeps rate limiting you. Not used by the local Classifier.";
            parallelLabel.setToolTipText(parallelTip);
            this.parallel.setToolTipText(parallelTip);
            if (this.parallel.getEditor() instanceof JSpinner.DefaultEditor) {
                ((JSpinner.DefaultEditor)this.parallel.getEditor()).getTextField().setColumns(2);
            }
            parallelLabel.setLabelFor(this.parallel);
            actionsRow.add(Box.createHorizontalStrut(4));
            actionsRow.add(parallelLabel);
            actionsRow.add(this.parallel);
            actionsRow.add(Box.createHorizontalStrut(4));
            // One menu: results first, then the finding tools that earn their place.
            JPopupMenu resultsMenu = new JPopupMenu();
            resultsMenu.add(this.mirror(this.viewBatch, "Batch Report...", "View, filter, review and export the latest batch results."));
            resultsMenu.add(this.mirror(this.savedResults, "Saved Results...", "Open or resume one of the latest 50 saved batches."));
            resultsMenu.addSeparator();
            this.relatedFindings.addActionListener(e -> this.showRelatedFindings());
            resultsMenu.add(this.mirror(this.relatedFindings, "Related Findings...", "Group findings by rule, origin, method and parameter. Nothing is merged."));
            resultsMenu.add(this.mirror(this.compareReports, "Compare Reports...", "Compare an older and a newer ZAP report offline."));
            resultsMenu.add(this.mirror(this.exportEvidence, "Export Evidence Bundle...", "Save the raw HTTP evidence for all current findings. May contain passwords or cookies; keep it private."));
            actionsRow.add(this.menuButton("Results", "Batch results, related findings, report comparison and evidence export", resultsMenu));

            JPanel engineRow = this.row();
            this.engine.addPropertyChangeListener("text", e -> this.styleEngine());
            this.styleEngine();
            engineRow.add(this.engine);
            engineRow.add(Box.createHorizontalStrut(6));
            JLabel providerLabel = new JLabel("Provider");
            providerLabel.setLabelFor(this.providerChoice);
            engineRow.add(providerLabel);
            this.providerChoice.setSelectedItem(ExtensionCalm.this.provider);
            this.providerChoice.setToolTipText("LLM provider used by the LLM and Hybrid modes. Claude Opus 5.5 is the default; the CALM score for OpenAI and Gemini is experimental.");
            this.providerChoice.setRenderer(new javax.swing.DefaultListCellRenderer(){

                @Override
                public Component getListCellRendererComponent(JList<?> l, Object value, int index, boolean selected, boolean focus) {
                    String name = String.valueOf(value);
                    return super.getListCellRendererComponent(l, name + (ExtensionCalm.experimentalProvider(name) ? " (experimental)" : ""), index, selected, focus);
                }
            });
            this.providerChoice.addActionListener(e -> this.selectProvider(String.valueOf(this.providerChoice.getSelectedItem())));
            engineRow.add(this.providerChoice);
            JPopupMenu setupMenu = new JPopupMenu();
            this.readiness.addActionListener(e -> this.showReadiness());
            setupMenu.add(this.mirror(this.readiness, "Status...", "Engine, provider key and mode checks, and the current configuration."));
            setupMenu.add(this.mirror(this.action("Test Connection", () -> this.testProviderConnection()), "Test Provider Connection", "Send one synthetic request to verify the selected provider key."));
            setupMenu.add(this.mirror(this.action("Refresh", () -> this.refresh()), "Reconnect Engine", "Reconnect to the local CALM engine."));
            setupMenu.addSeparator();
            setupMenu.add(this.mirror(this.action("API Keys", () -> ExtensionCalm.this.openKeySettings()), "API Keys...", "Enter, test or forget Anthropic, OpenAI and Gemini keys (kept in your OS keyring)."));
            setupMenu.addSeparator();
            setupMenu.add(this.mirror(this.action("Clear Saved Results", () -> this.clearSavedResults()), "Clear Saved Results...", "Delete every saved result and batch report from this computer. ZAP alerts and the review log are not changed."));
            engineRow.add(this.menuButton("Setup", "Status, connection test, engine reconnect, provider keys and saved results", setupMenu, true));

            JPanel toolbar = new JPanel(new BorderLayout(12, 0));
            toolbar.add((Component)actionsRow, "Center");
            toolbar.add((Component)engineRow, "East");

            // ---- Action wiring (unchanged from 0.2.10)
            this.compareReports.addActionListener(e -> this.compareSavedReports());
            this.openReview.addActionListener(e -> this.openReviewHandoff());
            this.analyzeAll.addActionListener(e -> this.analyzeAllFindings());
            this.openReport.addActionListener(e -> this.chooseLiveReport());
            this.cancelBatch.setEnabled(false);
            this.cancelBatch.addActionListener(e -> {
                this.batchStop = true;
                this.cancelBatch.setEnabled(false);
                this.status.setText("Cancelling after the current finding finishes; an in-flight provider call may still complete.");
            });
            this.savedResults.addActionListener(e -> this.showSavedResults());
            this.exportEvidence.addActionListener(e -> this.exportEvidenceBundle());
            this.resumeBatch.addActionListener(e -> this.resumeSavedBatch());
            this.viewBatch.setEnabled(false);
            this.viewBatch.addActionListener(e -> this.showBatchReport());
            this.stopPreview.addActionListener(e -> {
                this.previewStop = true;
                this.stopPreview.setEnabled(false);
                this.status.setText("Cancelling preview preparation; no provider request sent.");
            });

            // ---- Status strip: session counts and provider state; batch progress while it runs
            JPanel facts = this.row();
            this.counts.setFont(this.small(this.counts.getFont()));
            this.connectionStatus.setFont(this.small(this.connectionStatus.getFont()));
            this.connectionStatus.addPropertyChangeListener("text", e -> this.styleConnection());
            this.styleConnection();
            facts.add(this.counts);
            JLabel dotSep = this.caption("  |  ");
            facts.add(dotSep);
            facts.add(this.connectionStatus);
            JPanel running = this.row();
            this.batchProgress.setStringPainted(true);
            this.batchProgress.setString("No batch running");
            this.batchProgress.setPreferredSize(new Dimension(220, this.batchProgress.getPreferredSize().height));
            this.cancelBatch.setToolTipText("Stop after the current finding. An in-flight provider call may still complete.");
            this.stopPreview.setToolTipText("Stop preparing the evidence preview. Nothing has been sent.");
            running.add(this.batchProgress);
            running.add(this.cancelBatch);
            running.add(this.stopPreview);
            JPanel strip = new JPanel(new BorderLayout(10, 0));
            strip.add((Component)facts, "Center");
            strip.add((Component)running, "East");

            JPanel head = new JPanel(new BorderLayout(0, 4));
            head.add((Component)toolbar, "North");
            head.add((Component)strip, "South");
            head.setBorder(BorderFactory.createCompoundBorder(BorderFactory.createMatteBorder(0, 0, 1, 0, this.separatorColor()), BorderFactory.createEmptyBorder(0, 0, 6, 0)));
            this.add(head, "North");

            // ---- Left: findings list
            JPanel left = new JPanel(new BorderLayout(0, 6));
            JPanel listHead = new JPanel(new BorderLayout(6, 4));
            listHead.add((Component)this.heading("Findings", false), "West");
            this.findingCount.setFont(this.small(this.findingCount.getFont()));
            this.findingCount.setForeground(this.subtle());
            listHead.add((Component)this.findingCount, "East");
            this.sourceLabel.setFont(this.small(this.sourceLabel.getFont()));
            this.sourceLabel.setForeground(this.subtle());
            listHead.add((Component)this.sourceLabel, "South");
            JPanel filters = new JPanel(new GridLayout(0, 1, 0, 4));
            this.findingFilter.setToolTipText("Show only findings in this category");
            filters.add(this.findingFilter);
            this.findingSearch.putClientProperty("JTextField.placeholderText", "Search name, URL, ID or verdict");
            this.findingSearch.putClientProperty("JTextField.showClearButton", true);
            this.findingSearch.setToolTipText("Search finding name, URL, reference or verdict");
            filters.add(this.findingSearch);
            JPanel listTop = new JPanel(new BorderLayout(0, 6));
            listTop.add((Component)listHead, "North");
            listTop.add((Component)filters, "Center");
            left.add((Component)listTop, "North");
            this.findingFilter.addActionListener(e -> this.filterFindings());
            this.findingSearch.getDocument().addDocumentListener(new DocumentListener(){

                @Override
                public void insertUpdate(DocumentEvent e) {
                    CalmPanel.this.filterFindings();
                }

                @Override
                public void removeUpdate(DocumentEvent e) {
                    CalmPanel.this.filterFindings();
                }

                @Override
                public void changedUpdate(DocumentEvent e) {
                    CalmPanel.this.filterFindings();
                }
            });
            this.list.setSelectionMode(0);
            this.list.setCellRenderer(new FindingCell());
            ToolTipManager.sharedInstance().registerComponent(this.list);
            this.list.addListSelectionListener(e -> {
                if (!(e.getValueIsAdjusting() || this.busy || this.filtering || this.list.getSelectedValue() == null)) {
                    this.load(this.list.getSelectedValue());
                }
            });
            JScrollPane listScroll = new JScrollPane(this.list, ScrollPaneConstants.VERTICAL_SCROLLBAR_AS_NEEDED, ScrollPaneConstants.HORIZONTAL_SCROLLBAR_NEVER);
            JTextArea emptyText = this.prose("No findings loaded.\n\nCALM reads the alerts in the current ZAP session, with the requests and responses ZAP recorded. Run a scan or browse through the ZAP proxy, then choose Load ZAP Alerts, or right-click alerts in ZAP's Alerts tab and choose Analyze in CALM.\n\nTo use a report instead, choose Import Report: it lists the JSON reports written since ZAP started and can browse for any other file. Use the \"Traditional JSON Report with requests and responses\" template so CALM can see the HTTP evidence.");
            emptyText.setRows(0);
            emptyText.setMaximumSize(null);
            emptyText.setForeground(this.subtle());
            emptyText.setBorder(BorderFactory.createEmptyBorder(12, 10, 12, 10));
            JPanel emptyPanel = new JPanel(new BorderLayout(0, 8));
            emptyPanel.add((Component)emptyText, "Center");
            JPanel loadRow = new JPanel(new FlowLayout(0, 10, 0));
            loadRow.setOpaque(false);
            JButton loadAlerts = this.action("Load ZAP Alerts", () -> this.loadSessionAlerts());
            loadAlerts.setToolTipText("Read the alerts currently in this ZAP session. Read only.");
            loadRow.add(loadAlerts);
            emptyPanel.add((Component)loadRow, "South");
            emptyPanel.setBackground(emptyText.getBackground());
            emptyPanel.setBorder(BorderFactory.createEmptyBorder(0, 0, 12, 0));
            this.findingCards.add((Component)listScroll, "list");
            this.findingCards.add((Component)emptyPanel, "empty");
            left.add(this.findingCards);
            JPanel imp = new JPanel(new GridLayout(0, 1, 0, 4));
            this.button(imp, "Clear Findings", () -> this.clearFindings());
            this.actions.get(this.actions.size() - 1).setToolTipText("Empty CALM's findings list and results. ZAP's own alerts and saved batch reports are not changed.");
            left.add((Component)imp, "South");

            // ---- Center: finding summary and raw evidence
            JPanel center = new JPanel(new BorderLayout(0, 6));
            center.add((Component)this.heading("Finding & evidence", false), "North");
            this.summary.setFont(UIManager.getFont("Label.font"));
            this.summary.setRows(6);
            this.summary.setText("Select a finding on the left to see its details and the HTTP evidence ZAP recorded.");
            this.tabs.addTab("Request", new JScrollPane(this.request));
            this.tabs.addTab("Response", new JScrollPane(this.response));
            // One notes tab instead of Controls (always empty: no adapter supplies controls), Provenance and Next Evidence.
            WidthPanel evidenceNotes = new WidthPanel();
            evidenceNotes.setLayout(new BoxLayout(evidenceNotes, 1));
            evidenceNotes.setBorder(BorderFactory.createEmptyBorder(4, 4, 4, 4));
            JLabel nextHeading = this.caption("What to check next");
            JLabel flagsHeading = this.caption("Evidence quality and source");
            for (JComponent c : new JComponent[]{nextHeading, this.nextEvidence, (JComponent)Box.createVerticalStrut(10), flagsHeading, this.warnings}) {
                c.setAlignmentX(0.0f);
                evidenceNotes.add(c);
            }
            this.tabs.addTab("Notes", new JScrollPane(evidenceNotes, ScrollPaneConstants.VERTICAL_SCROLLBAR_AS_NEEDED, ScrollPaneConstants.HORIZONTAL_SCROLLBAR_NEVER));
            this.tabs.setToolTipTextAt(0, "Raw HTTP request linked to this alert");
            this.tabs.setToolTipTextAt(1, "Raw HTTP response linked to this alert");
            this.tabs.setToolTipTextAt(2, "What to check next, evidence quality flags and where the evidence came from");
            JSplitPane evidenceSplit = new JSplitPane(0, new JScrollPane(this.summary), this.tabs);
            evidenceSplit.setResizeWeight(0.3);
            evidenceSplit.setBorder(BorderFactory.createEmptyBorder());
            center.add(evidenceSplit);

            // ---- Right: analyze, assessment, human review
            WidthPanel right = new WidthPanel();
            right.setLayout(new BoxLayout(right, 1));
            right.setBorder(BorderFactory.createEmptyBorder(0, 6, 6, 6));
            right.add(this.heading("Analyze", false));
            JPanel segment = new JPanel(new GridLayout(1, 3));
            ButtonGroup group = new ButtonGroup();
            for (int i2 = 0; i2 < 3; ++i2) {
                int n = i2;
                this.modes[i2] = new JToggleButton((new String[]{"LLM", "Classifier", "Hybrid"})[i2]);
                group.add(this.modes[i2]);
                segment.add(this.modes[i2]);
                this.modes[i2].addActionListener(e -> {
                    this.mode.setSelectedIndex(n);
                    this.showResultContext();
                    this.enabled();
                });
            }
            this.modes[0].setSelected(true);
            segment.setMaximumSize(new Dimension(Integer.MAX_VALUE, segment.getPreferredSize().height));
            right.add(segment);
            this.analyzerInfo.setVisible(false);
            right.add(this.analyzerInfo);
            right.add(Box.createVerticalStrut(6));
            JPanel primaryActions = new JPanel(new GridLayout(0, 1, 0, 4));
            this.button(primaryActions, "Analyze Finding", () -> {
                String route = this.selectedRoute();
                JSONObject saved = this.current == null ? null : this.assessments.get(this.currentAlertId);
                if (saved != null && !route.equals("/classify") && JOptionPane.showConfirmDialog((Component)((Object)this), "This finding already has a saved " + this.contextLabel() + " result" + this.savedWhen(saved) + ".\nAnalyze it again? This sends a new request to " + ExtensionCalm.this.provider + ".", "Re-analyze Finding", 2) != 0) {
                    return;
                }
                this.analyze(route);
            });
            this.analyze = this.actions.get(this.actions.size() - 1);
            this.primary(this.analyze);
            primaryActions.setMaximumSize(new Dimension(Integer.MAX_VALUE, primaryActions.getPreferredSize().height));
            right.add(primaryActions);

            right.add(this.heading("Assessment", true));
            this.verdict.setFont(this.verdict.getFont().deriveFont(1, 18.0f));
            right.add(this.verdict);
            this.calmScore.setFont(this.calmScore.getFont().deriveFont(1, 14.0f));
            this.calmScore.setToolTipText("CALM score: the LLM verdict run through a calibrated tree trained for that LLM. Low = likely false positive, high = likely real. * = experimental (OpenAI, Gemini).");
            right.add(this.calmScore);
            right.add(Box.createVerticalStrut(4));
            this.confidence.setStringPainted(true);
            this.confidence.setString("Model certainty: not available");
            this.confidence.setToolTipText("Certainty is the model's confidence, not the chance the alert is safe to dismiss.");
            right.add(this.confidence);
            this.result.setFont(UIManager.getFont("Label.font"));
            this.result.setRows(7);
            this.result.setText("Select a finding, then choose Analyze Finding.");
            JScrollPane resultScroll = new JScrollPane(this.result);
            resultScroll.setPreferredSize(new Dimension(320, 150));
            right.add(resultScroll);
            right.add(Box.createVerticalStrut(6));
            this.quality.setFont(this.quality.getFont().deriveFont(1));
            right.add(this.quality);

            // Human review is optional, so it starts collapsed.
            this.chatToggle = new JToggleButton("Human review >");
            this.chatToggle.putClientProperty("JButton.buttonType", "borderless");
            this.chatToggle.setHorizontalAlignment(2);
            this.chatToggle.setFont(this.chatToggle.getFont().deriveFont(1));
            this.chatToggle.setToolTipText("Record your own decision and notes in a local log. ZAP alerts are not changed.");
            this.chatDetails = new JPanel();
            this.chatDetails.setLayout(new BoxLayout(this.chatDetails, 1));
            this.chatDetails.setVisible(false);
            this.chatToggle.addActionListener(e -> {
                boolean open = this.chatToggle.isSelected();
                this.chatDetails.setVisible(open);
                this.chatToggle.setText(open ? "Human review v" : "Human review >");
                right.revalidate();
                right.repaint();
            });
            right.add(Box.createVerticalStrut(10));
            right.add(this.chatToggle);
            right.add(this.chatDetails);
            this.review.setToolTipText("Your decision is saved to a local log only. It does not change or suppress the ZAP alert.");
            this.chatDetails.add(this.review);
            this.chatDetails.add(Box.createVerticalStrut(4));
            this.chatDetails.add(this.caption("Notes (optional)"));
            this.notes.setLineWrap(true);
            this.notes.setWrapStyleWord(true);
            this.chatDetails.add(new JScrollPane(this.notes));
            JPanel save = new JPanel(new FlowLayout(2, 0, 4));
            this.button(save, "Save Review", () -> {
                if (this.current == null) {
                    return;
                }
                JSONObject d = JSONObject.fromObject((Object)this.current.toString());
                d.put((Object)"decision", (Object)(this.review.getSelectedIndex() == 2 ? "needs_evidence" : "reviewed_advisory"));
                d.put((Object)"note", (Object)("Analyst response: " + String.valueOf(this.review.getSelectedItem()) + "\n" + this.notes.getText()));
                this.perform("/review", d, this.status);
            });
            save.setMaximumSize(new Dimension(Integer.MAX_VALUE, save.getPreferredSize().height));
            this.chatDetails.add(save);
            for (Component child : this.chatDetails.getComponents()) {
                if (!(child instanceof JComponent)) continue;
                ((JComponent)child).setAlignmentX(0.0f);
            }
            for (Component child : right.getComponents()) {
                if (!(child instanceof JComponent)) continue;
                ((JComponent)child).setAlignmentX(0.0f);
            }
            this.review.setMaximumSize(new Dimension(Integer.MAX_VALUE, this.review.getPreferredSize().height));
            this.chatToggle.setMaximumSize(new Dimension(Integer.MAX_VALUE, this.chatToggle.getPreferredSize().height));
            this.confidence.setMaximumSize(new Dimension(Integer.MAX_VALUE, 22));
            JScrollPane rightScroll = new JScrollPane(right, ScrollPaneConstants.VERTICAL_SCROLLBAR_AS_NEEDED, ScrollPaneConstants.HORIZONTAL_SCROLLBAR_NEVER);
            rightScroll.setBorder(BorderFactory.createEmptyBorder());
            rightScroll.getVerticalScrollBar().setUnitIncrement(16);
            JSplitPane main = new JSplitPane(1, center, rightScroll);
            main.setResizeWeight(0.58);
            main.setBorder(BorderFactory.createEmptyBorder());
            JSplitPane all = new JSplitPane(1, left, main);
            all.setResizeWeight(0.22);
            all.setBorder(BorderFactory.createEmptyBorder());
            left.setMinimumSize(new Dimension(180, 100));
            center.setMinimumSize(new Dimension(180, 100));
            this.allSplit = all;
            this.mainSplit = main;
            main.getRightComponent().setMinimumSize(new Dimension(250, 100));
            main.getRightComponent().setPreferredSize(new Dimension(340, 590));
            this.addHierarchyListener(e -> {
                if ((e.getChangeFlags() & (long)HierarchyEvent.SHOWING_CHANGED) != 0L && this.isShowing() && !this.busy && this.knownFindings.isEmpty()) {
                    this.refresh();
                }
            });
            this.addComponentListener(new ComponentAdapter(){

                @Override
                public void componentResized(ComponentEvent e) {
                    CalmPanel.this.responsive();
                }
            });
            this.add(all);

            // ---- Footer: latest status message
            this.status.setRows(2);
            this.status.setFont(UIManager.getFont("Label.font"));
            this.status.setOpaque(false);
            this.status.setMargin(new Insets(4, 2, 0, 2));
            JScrollPane statusScroll = new JScrollPane(this.status, ScrollPaneConstants.VERTICAL_SCROLLBAR_AS_NEEDED, ScrollPaneConstants.HORIZONTAL_SCROLLBAR_NEVER);
            statusScroll.setOpaque(false);
            statusScroll.getViewport().setOpaque(false);
            statusScroll.setBorder(BorderFactory.createMatteBorder(1, 0, 0, 0, this.separatorColor()));
            this.add(statusScroll, "South");
            SwingUtilities.invokeLater(() -> rightScroll.getViewport().setViewPosition(new Point(0, 0)));
            // Alert names, URIs and verdicts come from scanned sites: never render them as HTML.
            PlainText.tree(this);
            this.batchReport = ExtensionCalm.this.workspace.latestBatch();
            this.refresh();
        }

        // ---- Presentation helpers (layout only; no analysis logic)

        JPanel row() {
            JPanel p = new JPanel(new FlowLayout(0, 6, 0));
            return p;
        }

        Color separatorColor() {
            Color c = UIManager.getColor("Separator.foreground");
            return c != null ? c : new Color(128, 128, 128, 90);
        }

        Color subtle() {
            Color c = UIManager.getColor("Label.disabledForeground");
            return c != null ? c : Color.GRAY;
        }

        Font small(Font f) {
            return f.deriveFont(Math.max(10.0f, f.getSize2D() - 1.0f));
        }

        boolean darkTheme() {
            Color bg = UIManager.getColor("Panel.background");
            return bg != null && bg.getRed() + bg.getGreen() + bg.getBlue() < 384;
        }

        JLabel caption(String text) {
            JLabel l = new JLabel(text);
            l.setFont(this.small(l.getFont()));
            l.setForeground(this.subtle());
            return l;
        }

        JTextArea note(String text) {
            JTextArea a = this.prose(text);
            a.setFont(this.small(UIManager.getFont("Label.font")));
            a.setForeground(this.subtle());
            a.setRows(2);
            a.setBorder(BorderFactory.createEmptyBorder(4, 0, 6, 0));
            ((DefaultCaret)a.getCaret()).setUpdatePolicy(DefaultCaret.NEVER_UPDATE);
            a.setFocusable(false);
            return a;
        }

        JComponent heading(String text, boolean divider) {
            JLabel l = new JLabel(text);
            l.setFont(l.getFont().deriveFont(1, l.getFont().getSize2D() + 1.0f));
            l.setBorder(divider ? BorderFactory.createCompoundBorder(BorderFactory.createMatteBorder(1, 0, 0, 0, this.separatorColor()), BorderFactory.createEmptyBorder(10, 0, 6, 0)) : BorderFactory.createEmptyBorder(2, 0, 6, 0));
            l.setMaximumSize(new Dimension(Integer.MAX_VALUE, l.getPreferredSize().height));
            return l;
        }

        void primary(JButton b) {
            Color accent = UIManager.getColor("Component.accentColor");
            if (accent == null) {
                accent = UIManager.getColor("Button.default.focusedBorderColor");
            }
            if (accent != null) {
                b.setBackground(accent);
                b.setForeground(Color.WHITE);
            }
            b.setFont(b.getFont().deriveFont(1));
        }

        JButton action(String text, Runnable run) {
            JButton b = new JButton(text);
            this.actions.add(b);
            b.addActionListener(e -> run.run());
            return b;
        }

        JMenuItem mirror(JButton model, String text, String tip) {
            JMenuItem item = new JMenuItem(text);
            item.setToolTipText(tip);
            item.setEnabled(model.isEnabled());
            model.addPropertyChangeListener("enabled", e -> item.setEnabled(model.isEnabled()));
            item.addActionListener(e -> {
                if (model.isEnabled()) {
                    model.doClick(0);
                }
            });
            return item;
        }

        JButton menuButton(String text, String tip, JPopupMenu menu) {
            return this.menuButton(text, tip, menu, false);
        }

        JButton menuButton(String text, String tip, JPopupMenu menu, boolean alignRight) {
            JButton b = new JButton(text, new Caret());
            b.setHorizontalTextPosition(2);
            b.setIconTextGap(6);
            b.setToolTipText(tip);
            b.addActionListener(e -> menu.show(b, alignRight ? b.getWidth() - menu.getPreferredSize().width : 0, b.getHeight()));
            return b;
        }

        void styleEngine() {
            String t = this.engine.getText();
            Color c = t.contains("connected") ? this.good() : (t.contains("unavailable") ? this.bad() : this.subtle());
            this.engine.setIcon(new Dot(c));
            this.engine.setIconTextGap(6);
            this.engine.setToolTipText(t.contains("connected") ? "The local CALM engine is running." : (t.contains("unavailable") ? "The local CALM engine is not reachable. Try Setup > Refresh Engine Status." : "Checking the local CALM engine..."));
        }

        void styleConnection() {
            String t = this.connectionStatus.getText();
            this.connectionStatus.setForeground(t.contains("verified:") ? this.good() : (t.contains("NOT verified") ? this.bad() : this.subtle()));
        }

        Color good() {
            return this.darkTheme() ? new Color(110, 200, 120) : new Color(30, 130, 60);
        }

        Color bad() {
            return this.darkTheme() ? new Color(235, 110, 110) : new Color(180, 40, 40);
        }

        Color riskColor(int risk) {
            switch (risk) {
                case 3: {
                    return new Color(214, 54, 54);
                }
                case 2: {
                    return new Color(232, 128, 30);
                }
                case 1: {
                    return new Color(212, 172, 13);
                }
            }
            return new Color(70, 140, 210);
        }

        void loadImported(JSONArray envelopes, String name) {
            this.ensureSession();
            for (Integer old : this.importedAlerts.keySet()) {
                this.knownFindings.remove(old);
                this.dropResult(old);
            }
            this.importedAlerts.clear();
            this.importedEnvelopes.clear();
            this.importedRefs.clear();
            this.importedName = name;
            this.source = "report";
            this.knownFindings.clear();
            this.list.clearSelection();
            this.resetDetails();
            this.counts.setText("No findings analyzed in this report");
            int next = -1;
            for (Object item : envelopes) {
                JSONObject envelope = (JSONObject)item;
                JSONObject a = envelope.getJSONObject("alert");
                int id = next--;
                Alert alert = new Alert(this.number(a.optString("pluginId"), -1), this.level(a.optString("risk"), new String[]{"informational", "low", "medium", "high"}, 0), this.level(a.optString("confidence"), new String[]{"false positive", "low", "medium", "high", "confirmed"}, 2), a.optString("alert"));
                alert.setAlertId(id);
                alert.setUri(a.optString("url"));
                alert.setParam(a.optString("param"));
                alert.setAttack(a.optString("attack"));
                alert.setEvidence(a.optString("evidence"));
                alert.setOtherInfo(a.optString("other"));
                alert.setCweId(this.number(a.optString("cweid"), -1));
                this.importedAlerts.put(id, alert);
                this.importedEnvelopes.put(id, envelope);
                this.importedRefs.put(a.optString("id"), id);
                this.knownFindings.put(id, alert);
            }
            this.retainResults();
            this.filterFindings();
            this.restoreSavedResults();
        }

        int number(String value, int fallback) {
            try {
                return Integer.parseInt(value.trim());
            }
            catch (Exception e) {
                return fallback;
            }
        }

        int level(String value, String[] names, int fallback) {
            String v = value == null ? "" : value.trim().toLowerCase(Locale.ROOT);
            for (int i = 0; i < names.length; ++i) {
                if (!v.startsWith(names[i])) continue;
                return i;
            }
            return Math.max(0, Math.min(names.length - 1, this.number(v, fallback)));
        }

        void updateFindingState() {
            int total = this.knownFindings.size();
            int shown = this.findings.size();
            this.findingCount.setText(total == 0 ? " " : (shown == total ? total + (total == 1 ? " finding" : " findings") : shown + " of " + total + " shown"));
            ((CardLayout)this.findingCards.getLayout()).show(this.findingCards, total == 0 ? "empty" : "list");
            this.sourceLabel.setText(this.sourceText());
            this.sourceLabel.setToolTipText(PlainText.tip(this.sourceLabel.getText()));
        }

        String sourceText() {
            if (this.source.equals("report")) {
                int http = 0;
                for (JSONObject envelope : this.importedEnvelopes.values()) {
                    if (!ReportImporter.hasHttp(envelope)) continue;
                    ++http;
                }
                int total = this.importedEnvelopes.size();
                return "Report: " + this.importedName + (total == 0 ? "" : (http == total ? " (with requests/responses)" : (http == 0 ? " (no requests/responses)" : " (" + http + " of " + total + " with requests/responses)")));
            }
            return this.source.equals("session") ? "Live ZAP session alerts" : "Cleared. Load ZAP Alerts or import a report.";
        }

        class Dot
        implements Icon {
            final Color color;

            Dot(Color color) {
                this.color = color;
            }

            @Override
            public void paintIcon(Component c, Graphics g, int x, int y) {
                Graphics2D g2 = (Graphics2D)g.create();
                g2.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
                g2.setColor(this.color);
                g2.fillOval(x + 1, y + 1, 8, 8);
                g2.dispose();
            }

            @Override
            public int getIconWidth() {
                return 10;
            }

            @Override
            public int getIconHeight() {
                return 10;
            }
        }

        class Caret
        implements Icon {
            @Override
            public void paintIcon(Component c, Graphics g, int x, int y) {
                Graphics2D g2 = (Graphics2D)g.create();
                g2.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
                g2.setColor(c.isEnabled() ? c.getForeground() : CalmPanel.this.subtle());
                g2.fillPolygon(new int[]{x, x + 8, x + 4}, new int[]{y + 2, y + 2, y + 7}, 3);
                g2.dispose();
            }

            @Override
            public int getIconWidth() {
                return 8;
            }

            @Override
            public int getIconHeight() {
                return 9;
            }
        }

        class FindingCell
        extends JPanel
        implements ListCellRenderer<Alert> {
            final JPanel stripe = new JPanel();
            final JLabel title = new JLabel();
            final JLabel url = new JLabel();
            final JLabel meta = new JLabel();
            final JLabel verdictTag = new JLabel();
            final JLabel calmTag = new JLabel();

            FindingCell() {
                super(new BorderLayout(8, 0));
                this.stripe.setPreferredSize(new Dimension(4, 4));
                JPanel text = new JPanel(new GridLayout(3, 1, 0, 1));
                text.setOpaque(false);
                this.title.setFont(this.title.getFont().deriveFont(1));
                this.url.setFont(CalmPanel.this.small(this.url.getFont()));
                this.meta.setFont(CalmPanel.this.small(this.meta.getFont()));
                this.verdictTag.setFont(this.meta.getFont());
                JPanel metaRow = new JPanel(new FlowLayout(0, 0, 0));
                metaRow.setOpaque(false);
                metaRow.add(this.meta);
                metaRow.add(this.verdictTag);
                this.calmTag.setFont(this.meta.getFont().deriveFont(1));
                metaRow.add(this.calmTag);
                text.add(this.title);
                text.add(this.url);
                text.add(metaRow);
                this.add((Component)this.stripe, "West");
                this.add((Component)text, "Center");
                this.setBorder(BorderFactory.createCompoundBorder(BorderFactory.createMatteBorder(0, 0, 1, 0, CalmPanel.this.separatorColor()), BorderFactory.createEmptyBorder(6, 0, 6, 6)));
                PlainText.tree(this);
            }

            @Override
            public Component getListCellRendererComponent(JList<? extends Alert> l, Alert a, int index, boolean selected, boolean focus) {
                Color fg = selected ? l.getSelectionForeground() : l.getForeground();
                this.setBackground(selected ? l.getSelectionBackground() : l.getBackground());
                this.stripe.setBackground(CalmPanel.this.riskColor(a.getRisk()));
                this.title.setText(a.getName());
                this.title.setForeground(fg);
                this.url.setText(a.getUri());
                this.url.setForeground(selected ? fg : CalmPanel.this.subtle());
                JSONObject assessment = CalmPanel.this.assessments.get(a.getAlertId());
                String risk = Alert.MSG_RISK[a.getRisk()] + " risk";
                this.meta.setText(risk + "  |  ");
                this.meta.setForeground(selected ? fg : CalmPanel.this.subtle());
                if (assessment == null) {
                    this.verdictTag.setText("Not analyzed");
                    this.verdictTag.setForeground(selected ? fg : CalmPanel.this.subtle());
                } else {
                    String v = assessment.optString("verdict", "UNCERTAIN");
                    this.verdictTag.setText(v.equals("TRUE_POSITIVE") ? "Likely true positive" : (v.equals("FALSE_POSITIVE") ? "Likely false positive" : "Uncertain"));
                    this.verdictTag.setForeground(selected ? fg : CalmPanel.this.verdictColor(v));
                }
                JSONObject score = assessment == null ? null : assessment.optJSONObject("calm_score");
                String band = CalmPanel.calmBand(score);
                this.calmTag.setText(band == null ? "" : "  |  CALM " + band + (score.optBoolean("experimental") ? "*" : ""));
                this.calmTag.setForeground(selected || band == null ? fg : CalmPanel.this.bandColor(band));
                this.setToolTipText(PlainText.tip(a.getName() + "  |  " + a.getUri() + "  |  " + (a.getAlertId() < 0 ? "From " + CalmPanel.this.importedName + ", row " + -a.getAlertId() : "Alert ID " + a.getAlertId()) + (band == null ? "" : "  |  " + CalmPanel.calmSummary(score))));
                return this;
            }

            @Override
            public Dimension getPreferredSize() {
                Dimension d = super.getPreferredSize();
                return new Dimension(40, d.height);
            }
        }

        void showReadiness() {
            JTextArea info = this.area();
            info.setText(Readiness.describe(this.connected ? this.latestHealth : null, ExtensionCalm.this.provider, this.connectionStatus.getText()) + "\nTechnical configuration: Tools > Options > CALM");
            info.setCaretPosition(0);
            JScrollPane scroll = new JScrollPane(info);
            scroll.setPreferredSize(new Dimension(560, 330));
            JOptionPane.showMessageDialog((Component)((Object)this), PlainText.msg(scroll), "CALM status - local checks only", -1);
        }

        void showRelatedFindings() {
            ArrayList<Alert> alerts = new ArrayList<Alert>(this.knownFindings.values());
            JSONArray data = new JSONArray();
            for (Alert alert : alerts) {
                JSONObject a = new JSONObject();
                a.put((Object)"pluginId", (Object)String.valueOf(alert.getPluginId()));
                a.put((Object)"alert", (Object)alert.getName());
                a.put((Object)"url", (Object)alert.getUri());
                a.put((Object)"method", (Object)alert.getMethod());
                a.put((Object)"param", (Object)alert.getParam());
                data.add((Object)a);
            }
            LinkedHashMap<String, List<Integer>> groups = FindingGroups.indices(data);
            ArrayList<List<Integer>> members = new ArrayList<List<Integer>>(groups.values());
            DefaultTableModel model = new DefaultTableModel(new String[]{"Related group", "Members", "Rule / example finding"}, 0){

                @Override
                public boolean isCellEditable(int r, int c) {
                    return false;
                }
            };
            for (int i = 0; i < members.size(); ++i) {
                model.addRow(new Object[]{i + 1, ((List)members.get(i)).size(), ((Alert)alerts.get((Integer)((List)members.get(i)).get(0))).getName()});
            }
            JTable table = new JTable(model);
            PlainTextTable.configure(table);
            table.setSelectionMode(0);
            JTextArea details = this.area();
            table.getSelectionModel().addListSelectionListener(e -> {
                if (table.getSelectedRow() < 0) {
                    return;
                }
                StringBuilder text = new StringBuilder("Related by rule, origin, method and parameter. Each finding keeps its own evidence and review.\n\n");
                Iterator iterator = ((List)members.get(table.getSelectedRow())).iterator();
                while (iterator.hasNext()) {
                    int i = (Integer)iterator.next();
                    Alert a = (Alert)alerts.get(i);
                    text.append("#").append(a.getAlertId()).append(" | ").append(a.getMethod()).append(" ").append(a.getUri()).append("\nParameter: ").append(a.getParam()).append("\n\n");
                }
                details.setText(text.toString());
                details.setCaretPosition(0);
            });
            JSplitPane split = new JSplitPane(0, new JScrollPane(table), new JScrollPane(details));
            split.setResizeWeight(0.4);
            split.setPreferredSize(new Dimension(700, 400));
            if (!members.isEmpty()) {
                table.setRowSelectionInterval(0, 0);
            }
            JOptionPane.showMessageDialog((Component)((Object)this), PlainText.msg(split), "Related Findings - no merging or verdict propagation", -1);
        }

        void reviewOutbound(List<JSONObject> snapshots, String route, Runnable accepted) {
            if (this.busy) {
                return;
            }
            this.reviewOutbound(snapshots, route, accepted, new JSONObject());
        }

        void reviewOutbound(final List<JSONObject> snapshots, final String route, final Runnable accepted, final JSONObject policy) {
            this.busy = true;
            this.preparingPreview = true;
            this.previewStop = false;
            this.enabled();
            final String selectedProvider = ExtensionCalm.this.provider;
            final String selectedModel = ExtensionCalm.this.model;
            final String scope = ExtensionCalm.this.sessionScope();
            final long version = this.revision;
            this.status.setText("Preparing local evidence previews; no provider request has been sent.");
            new SwingWorker<List<JSONObject>, Void>(){

                @Override
                protected List<JSONObject> doInBackground() throws Exception {
                    ArrayList<JSONObject> previews = new ArrayList<JSONObject>();
                    long total = 0L;
                    for (JSONObject d : snapshots) {
                        if (CalmPanel.this.previewStop) {
                            throw new CancellationException();
                        }
                        d.put((Object)"provider", (Object)selectedProvider);
                        d.put((Object)"model", (Object)selectedModel);
                        d.put((Object)"analysis_route", (Object)route);
                        d.put((Object)"outbound_policy", (Object)JSONObject.fromObject((Object)policy.toString()));
                        d.remove("preview_receipt");
                        JSONObject preview = ExtensionCalm.this.call("/preview", d);
                        if ((total += (long)preview.toString().getBytes(StandardCharsets.UTF_8).length) > 16000000L) {
                            throw new IllegalArgumentException("Preview exceeds 16 MB; split the report deliberately.");
                        }
                        previews.add(preview);
                    }
                    return previews;
                }

                @Override
                protected void done() {
                    CalmPanel.this.busy = false;
                    CalmPanel.this.preparingPreview = false;
                    CalmPanel.this.enabled();
                    try {
                        Object[] objectArray;
                        List previews = (List)this.get();
                        if (CalmPanel.this.previewStop) {
                            CalmPanel.this.status.setText("Preview cancelled. No provider request sent.");
                            return;
                        }
                        if (!(version == CalmPanel.this.revision && scope.equals(ExtensionCalm.this.sessionScope()) && selectedProvider.equals(ExtensionCalm.this.provider) && selectedModel.equals(ExtensionCalm.this.model))) {
                            CalmPanel.this.status.setText("Selection changed; preview discarded. No evidence sent.");
                            return;
                        }
                        DefaultListModel<String> names = new DefaultListModel<String>();
                        int calls = 0;
                        for (int i = 0; i < previews.size(); ++i) {
                            boolean send = ((JSONObject)previews.get(i)).optBoolean("will_send");
                            if (send) {
                                ++calls;
                            }
                            names.addElement(i + 1 + " | " + (send ? "Provider request" : "Evidence-gated; no request"));
                        }
                        JList choices = new JList(names);
                        JTextArea body = CalmPanel.this.area();
                        choices.addListSelectionListener(e -> {
                            int i = choices.getSelectedIndex();
                            if (i < 0) {
                                return;
                            }
                            JSONObject preview = (JSONObject)previews.get(i);
                            body.setText((String)(preview.optBoolean("will_send") ? "POST " + preview.optString("destination") + "\nExact JSON request body (authentication headers are excluded)\nSHA-256: " + preview.optString("request_sha256") + "\n\n" + preview.getJSONObject("request").toString(2) : preview.optString("reason")));
                            body.setCaretPosition(0);
                        });
                        if (!previews.isEmpty()) {
                            choices.setSelectedIndex(0);
                        }
                        JSplitPane split = new JSplitPane(1, new JScrollPane(choices), new JScrollPane(body));
                        split.setDividerLocation(190);
                        split.setPreferredSize(new Dimension(800, 420));
                        JPanel content = new JPanel(new BorderLayout(5, 5));
                        JTextArea warning = CalmPanel.this.prose("Review every request that may be sent. Automatic redaction is best-effort. Change omissions to remove entire fields. Omitting evidence forces UNCERTAIN. Nothing is sent until you approve; provider charges may apply. " + calls + " eligible requests (batch limits/cache may reduce calls).");
                        warning.setRows(4);
                        warning.setMaximumSize(new Dimension(Integer.MAX_VALUE, 90));
                        content.add((Component)warning, "North");
                        content.add(split);
                        if (accepted == null) {
                            Object[] objectArray2 = new String[2];
                            objectArray2[0] = "Close";
                            objectArray = objectArray2;
                            objectArray2[1] = "Change omissions";
                        } else {
                            String[] stringArray = new String[3];
                            stringArray[0] = "Approve reviewed requests";
                            stringArray[1] = "Change omissions";
                            objectArray = stringArray;
                            stringArray[2] = "Cancel";
                        }
                        Object[] options = objectArray;
                        int answer = JOptionPane.showOptionDialog((Component)((Object)CalmPanel.this), PlainText.msg(content), "Outbound evidence preview - local only", -1, -1, null, options, options[options.length - 1]);
                        if (answer == 1) {
                            String[] fields = new String[]{"title", "parameter", "attack", "evidence", "trigger.id", "trigger.requestHeader", "trigger.requestBody", "trigger.responseHeader", "trigger.responseBody"};
                            JPanel form = new JPanel(new GridLayout(0, 1));
                            form.add(new JLabel("Omit selected fields for every finding in this run:"));
                            ArrayList<JCheckBox> boxes = new ArrayList<JCheckBox>();
                            JSONArray omitted = policy.optJSONArray("omit");
                            String[] stringArray = fields;
                            int n = stringArray.length;
                            for (int i = 0; i < n; ++i) {
                                String field;
                                String label = switch (field = stringArray[i]) {
                                    case "title" -> "Finding title";
                                    case "parameter" -> "Parameter name";
                                    case "attack" -> "Attack payload";
                                    case "evidence" -> "Scanner evidence text";
                                    case "trigger.id" -> "Message reference";
                                    case "trigger.requestHeader" -> "Request headers";
                                    case "trigger.requestBody" -> "Request body";
                                    case "trigger.responseHeader" -> "Response headers";
                                    default -> "Response body";
                                };
                                JCheckBox check = new JCheckBox(label, omitted != null && omitted.contains((Object)field));
                                check.putClientProperty("field", field);
                                boxes.add(check);
                                form.add(check);
                            }
                            if (JOptionPane.showConfirmDialog((Component)((Object)CalmPanel.this), PlainText.msg(form), "Remove sensitive evidence fields", 2) == 0) {
                                JSONObject updated = new JSONObject();
                                JSONArray values = new JSONArray();
                                for (JCheckBox box : boxes) {
                                    if (!box.isSelected()) continue;
                                    values.add(box.getClientProperty("field"));
                                }
                                updated.put((Object)"omit", (Object)values);
                                CalmPanel.this.reviewOutbound(snapshots, route, accepted, updated);
                            } else {
                                CalmPanel.this.status.setText("Preview cancelled. No provider request sent.");
                            }
                            return;
                        }
                        if (answer == 0 && accepted != null) {
                            if (!(version == CalmPanel.this.revision && scope.equals(ExtensionCalm.this.sessionScope()) && selectedProvider.equals(ExtensionCalm.this.provider) && selectedModel.equals(ExtensionCalm.this.model))) {
                                CalmPanel.this.status.setText("Selection changed; approve a new preview. No provider request sent.");
                                return;
                            }
                            for (int i = 0; i < snapshots.size(); ++i) {
                                if (!((JSONObject)previews.get(i)).optBoolean("will_send")) continue;
                                ((JSONObject)snapshots.get(i)).put((Object)"preview_receipt", (Object)((JSONObject)previews.get(i)).getString("preview_receipt"));
                            }
                            accepted.run();
                        } else {
                            CalmPanel.this.status.setText("Preview closed. No provider request sent.");
                        }
                    }
                    catch (Exception failure) {
                        CalmPanel.this.status.setText("Could not prepare evidence previews. No provider request sent. Refresh or split a large report.");
                    }
                }
            }.execute();
        }

        String esc(String s) {
            return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;");
        }

        JTextArea prose(String s) {
            JTextArea a = this.area();
            a.setFont(UIManager.getFont("Label.font"));
            a.setText(s);
            a.setRows(3);
            a.setMaximumSize(new Dimension(Integer.MAX_VALUE, 60));
            a.setOpaque(false);
            a.setBorder(BorderFactory.createEmptyBorder(5, 0, 5, 0));
            return a;
        }

        JTextArea area() {
            JTextArea a = new JTextArea();
            a.setEditable(false);
            a.setFont(new Font("Monospaced", 0, 12));
            a.setLineWrap(true);
            a.setWrapStyleWord(true);
            a.setMargin(new Insets(8, 8, 8, 8));
            return a;
        }

        void button(JPanel parent, String text, Runnable run) {
            JButton b = new JButton(text);
            this.actions.add(b);
            b.addActionListener(e -> run.run());
            parent.add(b);
        }

        void responsive() {
            if (this.allSplit == null) {
                return;
            }
            int left = Math.max(200, Math.min(330, this.getWidth() / 5));
            int assessment = Math.max(250, Math.min(370, (int)((double)this.getWidth() * 0.3)));
            this.allSplit.setDividerLocation(left);
            this.allSplit.doLayout();
            this.mainSplit.setDividerLocation(Math.max(180, this.mainSplit.getWidth() - assessment - 10));
        }

        void ensureSession() {
            String key = ExtensionCalm.this.sessionScope();
            if (!key.equals(this.sessionKey)) {
                this.sessionKey = key;
                ++this.revision;
                this.current = null;
                this.findings.clear();
                this.knownFindings.clear();
                this.importedAlerts.clear();
                this.importedEnvelopes.clear();
                this.importedRefs.clear();
                this.clearAllResults();
                this.source = "session";
                this.counts.setText("No findings analyzed in this session");
            }
        }

        void refresh() {
            if (this.busy) {
                return;
            }
            this.ensureSession();
            // Only the live source follows ZAP's alerts; an imported report or a cleared list stays as it is.
            if (this.source.equals("session")) {
                this.loadLiveAlerts();
            }
            this.retainResults();
            this.filterFindings();
            this.restoreSavedResults();
            this.perform("/health", null, this.status);
        }

        void loadLiveAlerts() {
            ExtensionAlert ext = (ExtensionAlert)Control.getSingleton().getExtensionLoader().getExtension(ExtensionAlert.class);
            this.knownFindings.clear();
            for (Alert a : ext.getAllAlerts()) {
                this.knownFindings.put(a.getAlertId(), a);
            }
        }

        /** Switch the list to live ZAP session alerts, dropping an imported report. */
        void useSessionSource() {
            this.ensureSession();
            if (!this.source.equals("session")) {
                this.importedAlerts.clear();
                this.importedEnvelopes.clear();
                this.importedRefs.clear();
                this.importedName = "";
                this.source = "session";
            }
            this.loadLiveAlerts();
            this.retainResults();
        }

        void loadSessionAlerts() {
            if (this.busy) {
                return;
            }
            this.useSessionSource();
            this.refresh();
            this.status.setText("Loaded " + this.knownFindings.size() + " alerts from this ZAP session, with the requests and responses ZAP recorded. Nothing was analyzed or sent.");
        }

        /** Empty the evidence and assessment panes when the finding they showed is no longer listed. */
        void resetDetails() {
            this.current = null;
            this.currentAlertId = 0;
            this.summary.setText("Select a finding on the left to see its details and the HTTP evidence ZAP recorded.");
            for (JTextArea area : new JTextArea[]{this.request, this.response, this.controls, this.warnings, this.nextEvidence, this.result}) {
                area.setText("");
            }
            this.quality.setText("Evidence quality: awaiting evidence");
            this.verdict.setText("Select a finding");
            this.calmScore.setText(" ");
            this.confidence.setValue(0);
            this.confidence.setString("Model certainty: not available");
        }

        void clearFindings() {
            if (this.busy) {
                return;
            }
            if (this.resultCount() > 0 && JOptionPane.showConfirmDialog((Component)((Object)this), "Clear " + this.knownFindings.size() + " findings and " + this.resultCount() + " results from CALM?\n\nZAP's alerts and saved batch reports are not changed. Saved results stay on disk and come back when the same findings are loaded again.", "Clear Findings", 2) != 0) {
                return;
            }
            ++this.revision;
            this.current = null;
            this.currentAlertId = 0;
            this.knownFindings.clear();
            this.importedAlerts.clear();
            this.importedEnvelopes.clear();
            this.importedRefs.clear();
            this.importedName = "";
            this.clearAllResults();
            this.source = "none";
            this.list.clearSelection();
            this.resetDetails();
            this.counts.setText("No findings loaded");
            this.filterFindings();
            this.status.setText("Cleared CALM's findings. ZAP's alerts are unchanged.");
        }

        void addFinding(Alert a) {
            this.knownFindings.put(a.getAlertId(), a);
            this.filterFindings();
        }

        /*
         * WARNING - Removed try catching itself - possible behaviour change.
         */
        void filterFindings() {
            if (this.list == null) {
                return;
            }
            Alert selected = this.list.getSelectedValue();
            this.filtering = true;
            try {
                this.findings.clear();
                for (Alert a : this.knownFindings.values()) {
                    JSONObject row = new JSONObject();
                    row.put((Object)"reference", (Object)String.valueOf(a.getAlertId()));
                    row.put((Object)"name", (Object)a.getName());
                    row.put((Object)"url", (Object)a.getUri());
                    row.put((Object)"risk", (Object)a.getRisk());
                    JSONObject assessment = this.assessments.get(a.getAlertId());
                    row.put((Object)"status", (Object)(assessment == null ? "NOT_PROCESSED" : "COMPLETED"));
                    if (assessment != null) {
                        row.put((Object)"assessment", (Object)assessment);
                    }
                    if (!FindingFilters.matches(row, String.valueOf(this.findingFilter.getSelectedItem()), this.findingSearch.getText())) continue;
                    this.findings.addElement(a);
                }
                if (selected != null) {
                    this.list.setSelectedValue(selected, true);
                }
                if (selected != null && this.list.getSelectedValue() == null) {
                    this.current = null;
                    this.verdict.setText("Select a visible finding");
                    this.calmScore.setText(" ");
                }
            }
            finally {
                this.filtering = false;
            }
            this.updateFindingState();
            if (this.analyze != null && !this.busy) {
                this.enabled();
            }
        }

        String signature() {
            return this.latestHealth == null ? "" : this.latestHealth.optString("analysis_signature");
        }

        String resultKey(JSONObject d, String scope, String route, String chosenProvider, String chosenModel) {
            return CalmPanel.resultKey(d, scope, route, chosenProvider, chosenModel, this.signature());
        }

        static String resultKey(JSONObject d, String scope, String route, String chosenProvider, String chosenModel, String signature) {
            JSONObject evidence = JSONObject.fromObject((Object)d.toString());
            evidence.remove("provider");
            evidence.remove("model");
            evidence.remove("preview_receipt");
            evidence.remove("analysis_route");
            // The outbound preview stamps every analyzed snapshot with its omission policy. With nothing omitted the
            // provider saw the same evidence a plain selection captures, so the policy must not change the key;
            // otherwise every LLM/Hybrid result looks stale the moment its finding is selected.
            if (CalmPanel.omissions(evidence) == null) {
                evidence.remove("outbound_policy");
            }
            return WorkspaceState.key(evidence, scope, route, chosenProvider, chosenModel, signature);
        }

        /** The fields an outbound policy omits, or null when it omits nothing. */
        static JSONArray omissions(JSONObject d) {
            JSONObject policy = d.optJSONObject("outbound_policy");
            JSONArray omit = policy == null ? null : policy.optJSONArray("omit");
            return omit == null || omit.isEmpty() ? null : omit;
        }

        /**
         * Keys a saved result for this evidence may be stored under: the current key, and the key used before
         * 0.2.12, when an empty outbound policy was still part of it, so results saved then are not lost.
         */
        static List<String> lookupKeys(JSONObject d, String scope, String route, String chosenProvider, String chosenModel, String signature) {
            JSONObject legacy = JSONObject.fromObject((Object)d.toString());
            legacy.remove("provider");
            legacy.remove("model");
            legacy.remove("preview_receipt");
            legacy.remove("analysis_route");
            legacy.put((Object)"outbound_policy", (Object)new JSONObject());
            return List.of(CalmPanel.resultKey(d, scope, route, chosenProvider, chosenModel, signature), WorkspaceState.key(legacy, scope, route, chosenProvider, chosenModel, signature));
        }

        /** A result made with evidence fields omitted remembers that policy, so selecting its finding can still match it. */
        static void notePolicy(JSONObject result, JSONObject d) {
            JSONArray omit = d == null ? null : CalmPanel.omissions(d);
            if (result != null && omit != null) {
                JSONObject policy = new JSONObject();
                policy.put((Object)"omit", (Object)omit);
                result.put((Object)"_calm_outbound_policy", (Object)policy);
            }
        }

        /** A copy of a result that remembers which saved-result key it belongs to, so a stale one can be spotted. */
        static JSONObject tagged(JSONObject result, String key) {
            JSONObject copy = JSONObject.fromObject((Object)result.toString());
            if (key != null && !key.isBlank()) {
                copy.put((Object)"_calm_key", (Object)key);
            }
            return copy;
        }

        static String contextKey(String route, String chosenProvider, String chosenModel) {
            return route.equals("/classify") ? route : route + "\n" + chosenProvider + "\n" + chosenModel;
        }

        Map<Integer, JSONObject> resultsFor(String route, String chosenProvider, String chosenModel) {
            return this.resultsByContext.computeIfAbsent(CalmPanel.contextKey(route, chosenProvider, chosenModel), k -> new HashMap<Integer, JSONObject>());
        }

        /** Point `assessments` at the selected mode/provider/model. Returns true if that changed which results are shown. */
        boolean useResultContext() {
            Map<Integer, JSONObject> next = this.resultsFor(this.selectedRoute(), ExtensionCalm.this.provider, ExtensionCalm.this.model);
            boolean changed = next != this.assessments;
            this.assessments = next;
            return changed;
        }

        /** After a mode or provider switch: show that context's saved results without sending anything. */
        void showResultContext() {
            if (!this.useResultContext()) {
                return;
            }
            this.filterFindings();
            this.updateCounts();
            this.showCurrentResult();
            this.restoreSavedResults();
        }

        String contextLabel() {
            String route = this.selectedRoute();
            return route.equals("/classify") ? "Classifier mode" : (route.equals("/hybrid") ? "Hybrid" : "LLM") + " mode with " + ExtensionCalm.this.provider + " / " + ExtensionCalm.this.model;
        }

        String savedWhen(JSONObject saved) {
            String when = saved.optString("_calm_saved_utc");
            return when.isBlank() ? "" : " (saved " + when + ")";
        }

        /** Show the selected finding's result for the selected mode, or say it has none yet. */
        void showCurrentResult() {
            if (this.current == null) {
                return;
            }
            JSONObject saved = this.assessments.get(this.currentAlertId);
            if (saved != null) {
                this.render(saved);
                this.result.append("\n\nSaved result for " + this.contextLabel() + this.savedWhen(saved) + ". No new request was sent. Select Re-analyze Finding for a fresh result.");
                this.result.setCaretPosition(0);
            } else {
                this.verdict.setText("Not analyzed in this mode");
                this.verdict.setForeground(UIManager.getColor("Label.foreground"));
                this.calmScore.setText(" ");
                this.result.setText("No saved result for this finding in " + this.contextLabel() + ". Select Analyze Finding.");
                this.confidence.setValue(0);
                this.confidence.setString("Model certainty: not available");
            }
            this.enabled();
        }

        void updateCounts() {
            if (this.knownFindings.isEmpty() || this.batchRunning) {
                return;
            }
            int tp = 0;
            int fp = 0;
            int u = 0;
            int analyzed = 0;
            for (Integer id : this.knownFindings.keySet()) {
                JSONObject a = this.assessments.get(id);
                if (a == null) continue;
                ++analyzed;
                String v = a.optString("verdict");
                if (v.equals("TRUE_POSITIVE")) {
                    ++tp;
                } else if (v.equals("FALSE_POSITIVE")) {
                    ++fp;
                } else {
                    ++u;
                }
            }
            this.counts.setText("TP-like " + tp + " | FP-like " + fp + " | Uncertain " + u + " | Not analyzed " + (this.knownFindings.size() - analyzed));
        }

        int resultCount() {
            int n = 0;
            boolean registered = false;
            for (Map<Integer, JSONObject> results : this.resultsByContext.values()) {
                n += results.size();
                registered |= results == this.assessments;
            }
            return registered ? n : n + this.assessments.size();
        }

        void clearAllResults() {
            for (Map<Integer, JSONObject> results : this.resultsByContext.values()) {
                results.clear();
            }
            this.assessments.clear();
            ++this.restoreGeneration;
        }

        void dropResult(Integer id) {
            for (Map<Integer, JSONObject> results : this.resultsByContext.values()) {
                results.remove(id);
            }
            this.assessments.remove(id);
        }

        void retainResults() {
            for (Map<Integer, JSONObject> results : this.resultsByContext.values()) {
                results.keySet().retainAll(this.knownFindings.keySet());
            }
            this.assessments.keySet().retainAll(this.knownFindings.keySet());
        }

        static String megabytes(long bytes) {
            return String.format(Locale.ROOT, "%.1f MB", bytes / 1048576.0);
        }

        /** Once per ZAP run, when the engine's signature is known: drop saved results that can't be used any more. */
        void pruneSavedResults() {
            final String signature = this.signature();
            if (this.pruned || signature.isBlank()) {
                return;
            }
            this.pruned = true;
            new SwingWorker<WorkspaceState.Usage, Void>(){

                @Override
                protected WorkspaceState.Usage doInBackground() {
                    return ExtensionCalm.this.workspace.prune(signature, Instant.now(), WorkspaceState.MAX_AGE_DAYS, WorkspaceState.MAX_BYTES);
                }

                @Override
                protected void done() {
                    try {
                        WorkspaceState.Usage removed = this.get();
                        if (removed.files() > 0 && !CalmPanel.this.busy) {
                            CalmPanel.this.status.setText("Cleaned up " + removed.files() + " old saved results (" + CalmPanel.megabytes(removed.bytes()) + "): made by an older engine, over " + WorkspaceState.MAX_AGE_DAYS + " days old, or over the " + CalmPanel.megabytes(WorkspaceState.MAX_BYTES) + " limit.");
                        }
                    }
                    catch (Exception ignored) {
                        // Cleanup is best effort.
                    }
                }
            }.execute();
        }

        void clearSavedResults() {
            if (this.busy) {
                return;
            }
            WorkspaceState.Usage usage = ExtensionCalm.this.workspace.usage();
            if (usage.files() == 0 && this.resultCount() == 0) {
                JOptionPane.showMessageDialog((Component)((Object)this), "There are no saved results to clear.", "Clear Saved Results", 1);
                return;
            }
            if (JOptionPane.showConfirmDialog((Component)((Object)this), PlainText.msg("Delete all saved results and batch reports from this computer?\n\n" + usage.files() + " files, " + CalmPanel.megabytes(usage.bytes()) + ". Every finding will show as not analyzed, in every mode, and the Saved Results list will be empty. Analyzing again sends new provider requests.\n\nZAP's alerts, exported reports and the review log are not changed. This can't be undone."), "Clear Saved Results", 2, 2) != 0) {
                return;
            }
            WorkspaceState.Usage removed = ExtensionCalm.this.workspace.clearAll();
            ++this.revision;
            this.clearAllResults();
            this.batchReport = null;
            this.batchProgress.setString("No batch running");
            this.filterFindings();
            this.updateCounts();
            this.showCurrentResult();
            this.enabled();
            this.status.setText("Cleared " + removed.files() + " saved files (" + CalmPanel.megabytes(removed.bytes()) + "). ZAP alerts and the review log are unchanged.");
        }

        /** The scope a whole-report batch uses for the imported report that is loaded now. */
        String reportScope() {
            JSONArray evidence = new JSONArray();
            for (Integer id : this.importedAlerts.keySet()) {
                evidence.add((Object)JSONObject.fromObject((Object)this.importedEnvelopes.get(id).toString()));
            }
            return "report:" + WorkspaceState.hash(WorkspaceState.canonical(evidence));
        }

        /**
         * Fill the selected context with results saved on disk for the loaded findings (from single analyses or
         * batches, in this or an earlier ZAP run). Reads local files only; nothing is sent to a provider.
         */
        void restoreSavedResults() {
            final String signature = this.signature();
            if (signature.isBlank() || this.knownFindings.isEmpty()) {
                return;
            }
            final Map<Integer, JSONObject> target = this.assessments;
            final String route = this.selectedRoute();
            final String chosenProvider = ExtensionCalm.this.provider;
            final String chosenModel = ExtensionCalm.this.model;
            final String scope = ExtensionCalm.this.sessionScope();
            final String reportScope = this.importedAlerts.isEmpty() ? null : this.reportScope();
            final long generation = ++this.restoreGeneration;
            final LinkedHashMap<Integer, Alert> live = new LinkedHashMap<Integer, Alert>();
            final LinkedHashMap<Integer, JSONObject> imported = new LinkedHashMap<Integer, JSONObject>();
            for (Map.Entry<Integer, Alert> entry : this.knownFindings.entrySet()) {
                if (target.containsKey(entry.getKey())) continue;
                JSONObject envelope = this.importedEnvelopes.get(entry.getKey());
                if (envelope != null) {
                    imported.put(entry.getKey(), JSONObject.fromObject((Object)envelope.toString()));
                } else {
                    live.put(entry.getKey(), entry.getValue());
                }
            }
            if (live.isEmpty() && imported.isEmpty()) {
                return;
            }
            new SwingWorker<Map<Integer, JSONObject>, Void>(){

                @Override
                protected Map<Integer, JSONObject> doInBackground() {
                    HashMap<Integer, JSONObject> found = new HashMap<Integer, JSONObject>();
                    for (Map.Entry<Integer, JSONObject> entry : imported.entrySet()) {
                        if (generation != CalmPanel.this.restoreGeneration) break;
                        this.lookup(found, entry.getKey(), entry.getValue(), reportScope == null ? List.of(scope) : List.of(scope, reportScope));
                    }
                    for (Map.Entry<Integer, Alert> entry : live.entrySet()) {
                        if (generation != CalmPanel.this.restoreGeneration) break;
                        try {
                            this.lookup(found, entry.getKey(), ExtensionCalm.this.envelope(entry.getValue()), List.of(scope));
                        }
                        catch (Exception ignored) {
                            // No evidence for this alert: leave it as not analyzed.
                        }
                    }
                    return found;
                }

                void lookup(Map<Integer, JSONObject> found, Integer id, JSONObject d, List<String> scopes) {
                    for (String s : scopes) {
                        try {
                            for (String key : CalmPanel.lookupKeys(d, s, route, chosenProvider, chosenModel, signature)) {
                                JSONObject cached = ExtensionCalm.this.workspace.cached(key);
                                if (cached != null) {
                                    found.put(id, CalmPanel.tagged(cached, key));
                                    return;
                                }
                            }
                        }
                        catch (Exception ignored) {
                            return;
                        }
                    }
                }

                @Override
                protected void done() {
                    try {
                        Map<Integer, JSONObject> found = this.get();
                        if (generation != CalmPanel.this.restoreGeneration || !scope.equals(ExtensionCalm.this.sessionScope()) || found.isEmpty()) {
                            return;
                        }
                        for (Map.Entry<Integer, JSONObject> entry : found.entrySet()) {
                            if (!CalmPanel.this.knownFindings.containsKey(entry.getKey())) continue;
                            target.putIfAbsent(entry.getKey(), entry.getValue());
                        }
                        if (target != CalmPanel.this.assessments) {
                            return;
                        }
                        CalmPanel.this.list.repaint();
                        if (!CalmPanel.this.busy) {
                            CalmPanel.this.filterFindings();
                        }
                        CalmPanel.this.updateCounts();
                        if (!CalmPanel.this.busy && CalmPanel.this.current != null && found.containsKey(CalmPanel.this.currentAlertId)) {
                            CalmPanel.this.showCurrentResult();
                        }
                    }
                    catch (Exception ignored) {
                        // Restoring is best effort; the findings simply show as not analyzed.
                    }
                }
            }.execute();
        }

        void resumeSavedBatch() {
            if (this.busy || this.batchReport == null) {
                return;
            }
            if (!(this.batchReport.optString("mode").equals(this.selectedRoute().substring(1)) && (this.selectedRoute().equals("/classify") || this.batchReport.optString("provider").equals(ExtensionCalm.this.provider) && this.batchReport.optString("model").equals(ExtensionCalm.this.model)))) {
                JOptionPane.showMessageDialog((Component)((Object)this), "Select the saved batch's mode, provider and model first. Its settings are shown in Batch Report.");
                return;
            }
            this.resumeFrom = JSONObject.fromObject((Object)this.batchReport.toString());
            try {
                if (this.resumeFrom.optString("source").startsWith("Saved")) {
                    this.importReport(true);
                } else if (!this.resumeFrom.optString("source_scope").equals(ExtensionCalm.this.sessionScope())) {
                    JOptionPane.showMessageDialog((Component)((Object)this), "Open the original saved ZAP session before resuming this batch.");
                } else {
                    this.analyzeSessionAlerts();
                }
            }
            finally {
                this.resumeFrom = null;
            }
        }

        void importAlert(Alert a) {
            if (this.busy) {
                return;
            }
            this.useSessionSource();
            this.addFinding(a);
            if (this.list.getSelectedValue() == a) {
                this.load(a);
            } else {
                this.list.setSelectedValue(a, true);
            }
            this.setTabFocus();
        }

        void load(Alert a) {
            try {
                ++this.revision;
                JSONObject imported = this.importedEnvelopes.get(a.getAlertId());
                this.current = imported != null ? JSONObject.fromObject((Object)imported.toString()) : ExtensionCalm.this.envelope(a);
                this.currentAlertId = a.getAlertId();
                this.summary.setText(a.getName() + "\nCWE-" + a.getCweId() + " | " + Alert.MSG_RISK[a.getRisk()] + " | ZAP confidence: " + Alert.MSG_CONFIDENCE[a.getConfidence()] + "\n" + this.current.getJSONObject("alert").optString("method", a.getMethod() == null ? "" : a.getMethod()) + " " + a.getUri() + "\nParameter: " + a.getParam() + "\nPayload: " + a.getAttack() + "\nEvidence: " + a.getEvidence());
                JSONArray ms = this.current.getJSONArray("messages");
                JSONObject m = ms.isEmpty() ? new JSONObject() : ms.getJSONObject(0);
                this.request.setText(m.optString("requestHeader") + m.optString("requestBody"));
                this.response.setText(m.optString("responseHeader") + m.optString("responseBody"));
                if (imported != null && ms.isEmpty()) {
                    String none = "No HTTP exchange: this finding came from " + this.importedName + ", which has no requests or responses, so CALM can only score it UNCERTAIN.\nGenerate the report with the \"Traditional JSON Report with requests and responses\" template, or analyze the live alert from ZAP's Alerts tab.";
                    this.request.setText(none);
                    this.response.setText(none);
                }
                this.summary.setCaretPosition(0);
                this.request.setCaretPosition(0);
                this.response.setCaretPosition(0);
                this.controls.setText("No comparison controls supplied by this adapter.\nSource history references are not comparison controls.");
                this.notes.setText("");
                this.review.setSelectedIndex(2);
                this.showCurrentResult();
                this.perform("/normalize", JSONObject.fromObject((Object)this.current.toString()), this.warnings);
            }
            catch (Exception e) {
                this.status.setText("Cannot import evidence: " + e.getMessage());
            }
        }

        void analyze(String route) {
            if (this.current == null) {
                return;
            }
            JSONObject d = JSONObject.fromObject((Object)this.current.toString());
            d.put((Object)"model", (Object)ExtensionCalm.this.model);
            d.put((Object)"provider", (Object)ExtensionCalm.this.provider);
            if (route.equals("/classify")) {
                this.perform(route, d, this.result);
            } else {
                this.reviewOutbound(List.of(d), route, () -> this.perform(route, d, this.result));
            }
        }

        String selectedRoute() {
            return this.mode.getSelectedIndex() == 0 ? "/analyze" : (this.mode.getSelectedIndex() == 1 ? "/classify" : "/hybrid");
        }

        void analyzeAllFindings() {
            if (this.busy) {
                return;
            }
            this.ensureSession();
            if (this.knownFindings.isEmpty()) {
                JOptionPane.showMessageDialog((Component)((Object)this), "No findings loaded. Choose Load ZAP Alerts or Import Report first.", "Analyze All Findings", 1);
                return;
            }
            if (this.source.equals("report") && !this.importedEnvelopes.isEmpty()) {
                this.analyzeImportedReport();
            } else {
                this.analyzeSessionAlerts();
            }
        }

        /** Analyze alerts picked in ZAP's Alerts tree, with their live requests and responses. */
        void analyzeSelectedAlerts(List<Alert> alerts) {
            if (this.busy) {
                JOptionPane.showMessageDialog((Component)((Object)this), "CALM is busy. Try again when the current analysis finishes.", "Analyze in CALM", 1);
                return;
            }
            this.useSessionSource();
            ArrayList<BatchJob> jobs = new ArrayList<BatchJob>();
            for (Alert a : alerts) {
                this.knownFindings.put(a.getAlertId(), a);
                jobs.add(new BatchJob(jobs.size(), a, null, String.valueOf(a.getAlertId()), a.getName(), a.getUri()));
            }
            this.filterFindings();
            this.setTabFocus();
            this.startBatch(jobs, "Current ZAP session");
        }

        void analyzeImportedReport() {
            ArrayList<BatchJob> jobs = new ArrayList<BatchJob>();
            for (Integer id : this.importedAlerts.keySet()) {
                JSONObject envelope = this.importedEnvelopes.get(id);
                JSONObject a = envelope.getJSONObject("alert");
                jobs.add(new BatchJob(jobs.size(), null, JSONObject.fromObject((Object)envelope.toString()), a.optString("id"), a.optString("alert"), a.optString("url")));
            }
            this.startBatch(jobs, "Saved ZAP JSON report");
        }

        void analyzeSessionAlerts() {
            if (this.busy) {
                return;
            }
            this.useSessionSource();
            ExtensionAlert ext = (ExtensionAlert)Control.getSingleton().getExtensionLoader().getExtension(ExtensionAlert.class);
            ArrayList<BatchJob> jobs = new ArrayList<BatchJob>();
            for (Alert a : ext.getAllAlerts()) {
                this.knownFindings.put(a.getAlertId(), a);
                jobs.add(new BatchJob(jobs.size(), a, null, String.valueOf(a.getAlertId()), a.getName(), a.getUri()));
            }
            this.filterFindings();
            this.startBatch(jobs, "Current ZAP session");
        }

        void openSavedReport() {
            this.importReport(false);
        }

        void importReport(boolean analyze) {
            if (this.busy) {
                return;
            }
            JFileChooser chooser = new JFileChooser();
            chooser.setDialogTitle("Open saved ZAP JSON report");
            chooser.setFileFilter(new FileNameExtensionFilter("ZAP JSON report", "json"));
            if (chooser.showOpenDialog((Component)((Object)this)) != 0) {
                return;
            }
            this.importReportFile(chooser.getSelectedFile().toPath(), analyze);
        }

        /** JSON reports written since ZAP started, newest first, from the report folders CALM knows about. */
        List<Path> liveReports() {
            java.util.LinkedHashSet<Path> folders = new java.util.LinkedHashSet<Path>();
            synchronized (ExtensionCalm.this.generatedReports) {
                for (String[] r : ExtensionCalm.this.generatedReports) {
                    if (r[2].isBlank()) continue;
                    folders.add(Path.of(r[2]));
                }
            }
            try {
                Object param = ExtensionCalm.this.reportsExtension == null ? null : ExtensionCalm.this.reportsExtension.getClass().getMethod("getReportParam").invoke(ExtensionCalm.this.reportsExtension);
                String dir = ExtensionCalm.reflectString(param, "getReportDirectory");
                if (!dir.isBlank()) {
                    folders.add(Path.of(dir));
                }
            }
            catch (Throwable ignored) {
                // Reports add-on missing; fall back to the other folders
            }
            folders.addAll(this.reportFolders);
            folders.add(Path.of(System.getProperty("user.home")));
            HashMap<Path, Long> found = new HashMap<Path, Long>();
            for (Path dir : folders) {
                try (java.util.stream.Stream<Path> files = Files.list(dir);){
                    for (Path candidate : (Iterable<Path>)files::iterator) {
                        if (!Files.isRegularFile(candidate, new LinkOption[0]) || !candidate.getFileName().toString().toLowerCase(Locale.ROOT).endsWith(".json")) continue;
                        long modified = Files.getLastModifiedTime(candidate, new LinkOption[0]).toMillis();
                        if (modified < ExtensionCalm.this.startedMillis || !ExtensionCalm.isZapReport(candidate)) continue;
                        found.put(candidate.toRealPath(new LinkOption[0]), modified);
                    }
                }
                catch (Exception ignored) {
                    // unreadable or missing folder
                }
            }
            ArrayList<Path> out = new ArrayList<Path>(found.keySet());
            out.sort((x, y) -> Long.compare(found.get(y), found.get(x)));
            return out.size() > 50 ? out.subList(0, 50) : out;
        }

        void chooseLiveReport() {
            if (this.busy) {
                return;
            }
            String title = "Import Report";
            List<Path> reports = this.liveReports();
            if (reports.isEmpty()) {
                // Nothing generated this run: go straight to the file chooser.
                this.importReport(false);
                return;
            }
            java.time.format.DateTimeFormatter clock = java.time.format.DateTimeFormatter.ofPattern("HH:mm:ss").withZone(java.time.ZoneId.systemDefault());
            DefaultListModel<String> rows = new DefaultListModel<String>();
            for (Path report : reports) {
                String time;
                try {
                    time = clock.format(Files.getLastModifiedTime(report, new LinkOption[0]).toInstant());
                }
                catch (IOException e) {
                    time = "--:--:--";
                }
                rows.addElement(time + "   " + report.getFileName() + "   " + (ExtensionCalm.hasRequests(report) ? "with requests/responses" : "alerts only") + "   " + report.getParent());
            }
            JList<String> picker = new JList<String>(rows);
            picker.setSelectionMode(0);
            picker.setSelectedIndex(0);
            picker.setVisibleRowCount(Math.min(10, rows.size()));
            JScrollPane scroll = new JScrollPane(picker);
            scroll.setPreferredSize(new Dimension(760, Math.min(260, 40 + rows.size() * 22)));
            JPanel body = new JPanel(new BorderLayout(0, 8));
            body.add((Component)new JLabel("Reports written since ZAP started (newest first). Use Browse... for older reports or evidence bundles. \"Alerts only\" reports score UNCERTAIN unless their alerts are still in this session."), "North");
            body.add((Component)scroll, "Center");
            Object[] options = new Object[]{"Import", "Browse...", "Cancel"};
            int choice = JOptionPane.showOptionDialog((Component)((Object)this), PlainText.msg(body), title, -1, -1, null, options, options[0]);
            if (choice == 1) {
                this.importReport(false);
            } else if (choice == 0 && picker.getSelectedIndex() >= 0) {
                this.importReportFile(reports.get(picker.getSelectedIndex()), false);
            }
        }

        /**
         * Rows from a report generated in this ZAP session keep the alert's ID. When it names a live alert with the
         * same rule name, URL and parameter, attach the request and response ZAP recorded for it.
         */
        int attachLiveEvidence(JSONArray envelopes) {
            ExtensionAlert ext = (ExtensionAlert)Control.getSingleton().getExtensionLoader().getExtension(ExtensionAlert.class);
            HashMap<String, Alert> live = new HashMap<String, Alert>();
            for (Alert a : ext.getAllAlerts()) {
                live.put(String.valueOf(a.getAlertId()), a);
            }
            int matched = 0;
            for (Object item : envelopes) {
                JSONObject envelope = (JSONObject)item;
                JSONObject provenance = envelope.optJSONObject("provenance");
                if (provenance == null || !provenance.has("report_row_reference") || ReportImporter.hasHttp(envelope)) continue;
                JSONObject a = envelope.getJSONObject("alert");
                Alert alert = live.get(provenance.optString("original_alert_id"));
                if (alert == null || !a.optString("alert").equals(alert.getName()) || !a.optString("url").equals(alert.getUri()) || !a.optString("param").equals(alert.getParam() == null ? "" : alert.getParam())) continue;
                try {
                    JSONObject fresh = ExtensionCalm.this.envelope(alert);
                    if (fresh.getJSONArray("messages").isEmpty()) continue;
                    JSONObject freshAlert = fresh.getJSONObject("alert");
                    envelope.put((Object)"messages", (Object)fresh.getJSONArray("messages"));
                    a.put((Object)"messageId", (Object)freshAlert.optString("messageId"));
                    if (freshAlert.has("sourceMessageId")) {
                        a.put((Object)"sourceMessageId", (Object)freshAlert.optString("sourceMessageId"));
                    }
                    provenance.put((Object)"source", (Object)("Imported ZAP JSON report; requests and responses from live ZAP alert " + alert.getAlertId()));
                    provenance.put((Object)"matched_live_alert_id", (Object)String.valueOf(alert.getAlertId()));
                    provenance.put((Object)"raw_http_evidence_available", (Object)true);
                    ++matched;
                }
                catch (Exception ignored) {
                    // leave the row as the report gave it
                }
            }
            return matched;
        }

        void importReportFile(Path file, boolean analyze) {
            try {
                if (Files.size(file) > ReportImporter.MAX_BYTES) {
                    throw new Exception("Report exceeds 64 MB; split it deliberately.");
                }
                JSONObject report = ReportImporter.parse(Files.readString(file));
                JSONArray imported = ReportImporter.envelopes(report);
                int matched = this.attachLiveEvidence(imported);
                int http = 0;
                for (Object item : imported) {
                    if (!ReportImporter.hasHttp((JSONObject)item)) continue;
                    ++http;
                }
                if (file.getParent() != null) {
                    this.reportFolders.add(file.getParent());
                }
                ArrayList<BatchJob> jobs = new ArrayList<BatchJob>();
                for (Object item : imported) {
                    JSONObject envelope = (JSONObject)item;
                    JSONObject a = envelope.getJSONObject("alert");
                    jobs.add(new BatchJob(jobs.size(), null, envelope, a.optString("id"), a.optString("alert"), a.optString("url")));
                }
                this.loadImported(imported, file.getFileName().toString());
                if (analyze) {
                    this.startBatch(jobs, "Saved ZAP JSON report");
                } else {
                    this.status.setText("Loaded " + jobs.size() + " findings from " + this.importedName + "; " + http + " have requests and responses" + (matched > 0 ? " (" + matched + " taken from live ZAP alerts)" : "") + ". Nothing was analyzed or sent. Select a finding and choose Analyze Finding, or use Analyze All Findings.");
                    if (http == 0 && !jobs.isEmpty()) {
                        JOptionPane.showMessageDialog((Component)((Object)this), this.importedName + " has no requests or responses, so CALM can only score its findings UNCERTAIN.\n\nFor scored results, generate the report with the \"Traditional JSON Report with requests and responses\" template,\nor analyze the alerts directly: Load ZAP Alerts, or right-click alerts in ZAP's Alerts tab and choose Analyze in CALM.", "Report has no HTTP evidence", 2);
                    }
                }
            }
            catch (Exception error) {
                JOptionPane.showMessageDialog((Component)((Object)this), "Cannot open this ZAP JSON report. Expected ZAP alerts/site JSON or a CALM evidence bundle, up to 64 MB and 10000 findings; evidence hashes must match. No analysis was started.", "Import Report", 0);
            }
        }

        void startBatch(List<BatchJob> jobs, String source) {
            JSONObject resumeSnapshot;
            if (this.busy) {
                return;
            }
            if (jobs.isEmpty()) {
                JOptionPane.showMessageDialog((Component)((Object)this), "No findings were found.");
                return;
            }
            ArrayList<JSONObject> snapshots = new ArrayList<JSONObject>();
            try {
                for (BatchJob job : jobs) {
                    snapshots.add(job.imported() == null ? ExtensionCalm.this.envelope(job.live()) : JSONObject.fromObject((Object)job.imported().toString()));
                }
            }
            catch (Exception error) {
                JOptionPane.showMessageDialog((Component)((Object)this), "Could not capture all evidence. No analysis was started.");
                return;
            }
            String route = this.selectedRoute();
            JSONObject jSONObject = resumeSnapshot = this.resumeFrom == null ? null : JSONObject.fromObject((Object)this.resumeFrom.toString());
            if (!route.equals("/classify")) {
                this.reviewOutbound(snapshots, route, () -> this.startApprovedBatch(jobs, source, snapshots, route, resumeSnapshot));
                return;
            }
            this.startApprovedBatch(jobs, source, snapshots, route, resumeSnapshot);
        }

        void startApprovedBatch(final List<BatchJob> jobs, String source, final List<JSONObject> snapshots, final String route, JSONObject previous) {
            final String scope;
            final String chosenProvider = ExtensionCalm.this.provider;
            String chosenModel = ExtensionCalm.this.model;
            final int parallelRequests = Math.max(1, Math.min(16, (Integer)this.parallel.getValue()));
            // Hard ceiling kept by the engine (budgets.py): each finding in this batch is sent at most once.
            final int maximumCalls = Math.min(jobs.size(), 10000);
            boolean resuming = previous != null;
            JSONArray importedEvidence = new JSONArray();
            if (source.startsWith("Saved")) {
                for (BatchJob job : jobs) {
                    importedEvidence.add((Object)job.imported());
                }
            }
            scope = source.startsWith("Saved") ? "report:" + WorkspaceState.hash(WorkspaceState.canonical(importedEvidence)) : ExtensionCalm.this.sessionScope();
            if (resuming && !scope.equals(previous.optString("source_scope"))) {
                JOptionPane.showMessageDialog((Component)((Object)this), "This is not the original report/session. Open the matching source before resuming.");
                return;
            }
            if (this.signature().isBlank()) {
                JOptionPane.showMessageDialog((Component)((Object)this), "Refresh the updated engine before saving or resuming results.");
                return;
            }
            HashSet<String> interrupted = new HashSet<String>();
            if (resuming) {
                for (Object item : previous.getJSONArray("findings")) {
                    JSONObject row = (JSONObject)item;
                    if (!row.optString("status").equals("IN_FLIGHT") && !row.optString("status").equals("INTERRUPTED_REVIEW")) continue;
                    interrupted.add(row.optString("cache_key"));
                }
            }
            final boolean local = route.equals("/classify");
            String notice = (resuming ? "Resume " : "Analyze ") + jobs.size() + " findings using " + (String)(local ? "the local classifier" : chosenProvider + " / " + chosenModel) + "?\n" + (String)(local ? "No provider key or external request is needed." : "Selected evidence may be sent externally; redaction is best-effort. Up to " + parallelRequests + " findings are sent at a time, each at most once. A request that hits a rate limit or overload is retried automatically, up to 3 times.") + "\nEach finding keeps its own evidence checks; no alerts are modified." + (source.startsWith("Saved") ? "\nStandard ZAP reports lack HTTP history; CALM evidence bundles retain supplied exchanges. Missing evidence remains UNCERTAIN. No target is fetched." : "") + "\nOn the first error no new findings are sent. Cancel stops after the findings in progress finish." + (resuming ? "\nMatching saved results will be reused. Changed evidence/settings will be analyzed again. Interrupted requests without saved results are held for manual review, because they may already have been charged." : "\nThis starts a fresh analysis, including previously completed findings.");
            // Findings that already have a result for this mode/provider/model are only sent again if the user says so.
            int savedCount = 0;
            Map<Integer, JSONObject> known = this.resultsFor(route, chosenProvider, chosenModel);
            for (BatchJob job : jobs) {
                Integer id = job.live() != null ? Integer.valueOf(job.live().getAlertId()) : this.importedRefs.get(job.id());
                if (id == null || !known.containsKey(id)) continue;
                ++savedCount;
            }
            boolean reuse = false;
            if (!resuming && savedCount > 0) {
                String text = notice.replace("\nThis starts a fresh analysis, including previously completed findings.", "\n" + savedCount + " of these findings already have a saved result for " + this.contextLabel() + ". Reuse those results and analyze only the rest, or analyze every finding again?");
                Object[] options = new Object[]{"Reuse saved results", "Analyze all again", "Cancel"};
                int choice = JOptionPane.showOptionDialog((Component)((Object)this), PlainText.msg(text), "Analyze whole report", JOptionPane.DEFAULT_OPTION, JOptionPane.QUESTION_MESSAGE, null, options, options[0]);
                if (choice != 0 && choice != 1) {
                    return;
                }
                reuse = choice == 0;
            } else if (JOptionPane.showConfirmDialog((Component)((Object)this), PlainText.msg(notice), "Analyze whole report", 2) != 0) {
                return;
            }
            final boolean reuseSaved = reuse;
            this.ensureSession();
            String sourceSession = this.sessionKey;
            this.activeBatchScope = scope;
            this.batchStop = false;
            this.batchRunning = true;
            this.busy = true;
            ++this.revision;
            long batchRevision = this.revision;
            final Map<Integer, JSONObject> batchResults = this.resultsFor(route, chosenProvider, chosenModel);
            this.verdict.setText("Batch running");
            this.calmScore.setText(" ");
            this.result.setText("Inspect the Batch Report when analysis finishes.");
            this.confidence.setValue(0);
            this.confidence.setString("Model certainty: not available");
            this.list.repaint();
            final JSONObject report = new JSONObject();
            report.put((Object)"contract", (Object)"calm-batch/1");
            report.put((Object)"source", (Object)source);
            report.put((Object)"provider", (Object)(local ? "Local classifier" : chosenProvider));
            report.put((Object)"model", local ? JSONNull.getInstance() : chosenModel);
            report.put((Object)"mode", (Object)route.substring(1));
            report.put((Object)"advisory_only", (Object)true);
            report.put((Object)"started_utc", (Object)Instant.now().toString());
            report.put((Object)"session_id", (Object)sourceSession);
            report.put((Object)"source_scope", scope);
            report.put((Object)"engine_signature", (Object)this.signature());
            report.put((Object)"batch_id", (Object)UUID.randomUUID().toString());
            report.put((Object)"status", (Object)"RUNNING");
            report.put((Object)"provider_call_limit", (Object)(local ? 0 : maximumCalls));
            report.put((Object)"provider_attempts", (Object)0);
            report.put((Object)"provider_attempts_known", (Object)local);
            JSONArray assembledEntries = new JSONArray();
            for (BatchJob job : jobs) {
                JSONObject row = new JSONObject();
                row.put((Object)"reference", (Object)job.id());
                row.put((Object)"name", (Object)job.name());
                row.put((Object)"url", (Object)job.url());
                row.put((Object)"status", (Object)"PENDING");
                row.put((Object)"risk", (Object)(job.live() != null ? job.live().getRisk() : this.reportRisk(job.imported().getJSONObject("alert"))));
                JSONObject alert = snapshots.get(job.index()).getJSONObject("alert");
                row.put((Object)"related_group", (Object)FindingGroups.key(alert));
                row.put((Object)"method", (Object)alert.optString("method"));
                row.put((Object)"parameter", (Object)alert.optString("param"));
                assembledEntries.add((Object)row);
            }
            final JSONArray entries = BatchReportState.attach(report, assembledEntries);
            try {
                ExtensionCalm.this.workspace.startBatch(report);
            }
            catch (Exception error) {
                this.busy = false;
                this.batchRunning = false;
                this.enabled();
                this.status.setText("Cannot save a private checkpoint. No analysis was sent; check the CALM data directory.");
                return;
            }
            JSONArray initialEntries = JSONArray.fromObject((Object)entries.toString());
            this.batchReport = report;
            this.batchProgress.setMaximum(jobs.size());
            this.batchProgress.setValue(0);
            this.batchProgress.setString("0 / " + jobs.size());
            this.enabled();
            this.status.setText(local ? "Analyzing report; advisory only." : "Analyzing report, " + parallelRequests + " findings at a time; advisory only.");
            new SwingWorker<BatchRunner.Summary, BatchRunner.Item<BatchJob, JSONObject>>(){
                final List<BatchRunner.Item<BatchJob, JSONObject>> finishedItems = new ArrayList<BatchRunner.Item<BatchJob, JSONObject>>();
                int shown = 0;

                void record(BatchRunner.Item<BatchJob, JSONObject> item) {
                    if (item.failed()) {
                        JSONObject row;
                        JSONObject durable = ExtensionCalm.this.workspace.get("row:" + report.getString("batch_id") + ":" + item.input().index());
                        JSONObject jSONObject = row = durable == null ? entries.getJSONObject(item.input().index()) : durable;
                        row.put((Object)"status", (Object)(durable != null && durable.optString("status").equals("BUDGET_REACHED") ? "BUDGET_REACHED" : (durable != null && durable.optString("status").equals("IN_FLIGHT") ? "INTERRUPTED_REVIEW" : "FAILED")));
                        if (!row.optString("status").equals("BUDGET_REACHED")) {
                            row.put((Object)"error", (Object)"Analysis or checkpoint failed; remaining findings not sent. If a request was interrupted, it may already have been charged.");
                        }
                        entries.set(item.input().index(), (Object)row);
                    } else {
                        JSONObject row = item.result();
                        entries.set(item.input().index(), (Object)row);
                        JSONObject assessment = row.optJSONObject("assessment");
                        if (assessment != null) {
                            assessment = CalmPanel.tagged(assessment, row.optString("cache_key"));
                            CalmPanel.notePolicy(assessment, snapshots.get(item.input().index()));
                        }
                        if (item.input().live() != null && assessment != null) {
                            batchResults.put(item.input().live().getAlertId(), assessment);
                        } else if (assessment != null && CalmPanel.this.importedRefs.containsKey(item.input().id())) {
                            batchResults.put(CalmPanel.this.importedRefs.get(item.input().id()), assessment);
                        }
                    }
                }

                /*
                 * WARNING - Removed try catching itself - possible behaviour change.
                 */
                @Override
                protected BatchRunner.Summary doInBackground() throws Exception {
                    BatchRunner.Summary summary;
                    block8: {
                        String budgetId = null;
                        if (!local) {
                            JSONObject settings = new JSONObject();
                            settings.put((Object)"max_calls", (Object)maximumCalls);
                            settings.put((Object)"provider", (Object)chosenProvider);
                            settings.put((Object)"mode", (Object)route.substring(1));
                            budgetId = ExtensionCalm.this.call("/batch/start", settings).getString("batch_id");
                            report.put((Object)"provider_budget_id", (Object)budgetId);
                            ExtensionCalm.this.workspace.saveBatch(report);
                        }
                        String providerBudget = budgetId;
                        try {
                            summary = new BatchRunner<BatchJob, JSONObject>().run(jobs, job -> {
                                JSONObject assessment;
                                JSONObject cached;
                                JSONObject d = JSONObject.fromObject((Object)((JSONObject)snapshots.get(job.index())).toString());
                                String cacheKey = CalmPanel.this.resultKey(d, scope, route, chosenProvider, chosenModel);
                                JSONObject checkpoint = JSONObject.fromObject((Object)initialEntries.getJSONObject(job.index()).toString());
                                checkpoint.put((Object)"cache_key", (Object)cacheKey);
                                WorkspaceState.ResumeDecision decision = resuming ? ExtensionCalm.this.workspace.resumeDecision(cacheKey, interrupted) : null;
                                JSONObject jSONObject = cached = decision == null ? null : decision.cached();
                                if (cached == null && reuseSaved) {
                                    for (String key : CalmPanel.lookupKeys(d, scope, route, chosenProvider, chosenModel, CalmPanel.this.signature())) {
                                        cached = ExtensionCalm.this.workspace.cached(key);
                                        if (cached != null) break;
                                    }
                                }
                                if (cached != null) {
                                    for (Object prior : previous == null ? new JSONArray() : previous.getJSONArray("findings")) {
                                        JSONObject older = (JSONObject)prior;
                                        if (!cacheKey.equals(older.optString("cache_key"))) continue;
                                        for (String field : List.of("review_decision", "review_note", "reviewer", "reviewed_utc")) {
                                            if (!older.has(field)) continue;
                                            checkpoint.put((Object)field, older.get(field));
                                        }
                                    }
                                    checkpoint.put((Object)"status", (Object)"COMPLETED");
                                    checkpoint.put((Object)"assessment", (Object)cached);
                                    checkpoint.put((Object)"reused", (Object)true);
                                    ExtensionCalm.this.workspace.saveRow(report.getString("batch_id"), job.index(), checkpoint);
                                    return checkpoint;
                                }
                                if (decision != null && decision.hold()) {
                                    checkpoint.put((Object)"status", (Object)"INTERRUPTED_REVIEW");
                                    checkpoint.put((Object)"error", (Object)"Previous request may already have been charged. Not retried automatically; start a fresh analysis only after reviewing it.");
                                    ExtensionCalm.this.workspace.saveRow(report.getString("batch_id"), job.index(), checkpoint);
                                    return checkpoint;
                                }
                                checkpoint.put((Object)"status", (Object)"IN_FLIGHT");
                                ExtensionCalm.this.workspace.saveRow(report.getString("batch_id"), job.index(), checkpoint);
                                if (!sourceSession.equals(ExtensionCalm.this.sessionScope())) {
                                    throw new IllegalStateException("Session changed before analysis");
                                }
                                d.put((Object)"provider", (Object)chosenProvider);
                                d.put((Object)"model", (Object)chosenModel);
                                if (providerBudget != null) {
                                    d.put((Object)"batch_id", (Object)providerBudget);
                                }
                                try {
                                    assessment = ExtensionCalm.this.call(route, d);
                                }
                                catch (BridgeError error) {
                                    if (error.code.equals("BUDGET_LIMIT")) {
                                        checkpoint.put((Object)"status", (Object)"BUDGET_REACHED");
                                        checkpoint.put((Object)"error", (Object)error.getMessage());
                                        ExtensionCalm.this.workspace.saveRow(report.getString("batch_id"), job.index(), checkpoint);
                                    }
                                    throw error;
                                }
                                ExtensionCalm.this.workspace.saveResult(cacheKey, assessment, report.optString("engine_signature"));
                                checkpoint.put((Object)"status", (Object)"COMPLETED");
                                checkpoint.put((Object)"assessment", (Object)assessment);
                                checkpoint.put((Object)"reused", (Object)false);
                                ExtensionCalm.this.workspace.saveRow(report.getString("batch_id"), job.index(), checkpoint);
                                return checkpoint;
                            }, () -> CalmPanel.this.batchStop || !sourceSession.equals(ExtensionCalm.this.sessionScope()), item -> {
                                this.finishedItems.add((BatchRunner.Item<BatchJob, JSONObject>)item);
                                this.publish(item);
                            }, local ? 1 : parallelRequests);
                            if (providerBudget == null) break block8;
                        }
                        catch (Throwable throwable) {
                            if (providerBudget != null) {
                                try {
                                    JSONObject query = new JSONObject();
                                    query.put((Object)"batch_id", providerBudget);
                                    report.put((Object)"provider_attempts", (Object)ExtensionCalm.this.call("/batch/status", query).getInt("reserved"));
                                    report.put((Object)"provider_attempts_known", (Object)true);
                                }
                                catch (Exception ignored) {
                                    report.put((Object)"provider_attempts_known", (Object)false);
                                }
                            }
                            throw throwable;
                        }
                        try {
                            JSONObject query = new JSONObject();
                            query.put((Object)"batch_id", (Object)providerBudget);
                            report.put((Object)"provider_attempts", (Object)ExtensionCalm.this.call("/batch/status", query).getInt("reserved"));
                            report.put((Object)"provider_attempts_known", (Object)true);
                        }
                        catch (Exception ignored) {
                            report.put((Object)"provider_attempts_known", (Object)false);
                        }
                    }
                    return summary;
                }

                @Override
                protected void process(List<BatchRunner.Item<BatchJob, JSONObject>> updates) {
                    if (batchRevision != CalmPanel.this.revision || !sourceSession.equals(ExtensionCalm.this.sessionScope())) {
                        return;
                    }
                    for (BatchRunner.Item<BatchJob, JSONObject> item : updates) {
                        this.record(item);
                        ++this.shown;
                        CalmPanel.this.batchProgress.setValue(this.shown);
                        CalmPanel.this.batchProgress.setString(this.shown + " / " + jobs.size());
                    }
                    CalmPanel.this.filterFindings();
                }

                /*
                 * WARNING - Removed try catching itself - possible behaviour change.
                 */
                @Override
                protected void done() {
                    try {
                        BatchRunner.Summary summary = (BatchRunner.Summary)this.get();
                        boolean sameSession = sourceSession.equals(ExtensionCalm.this.sessionScope());
                        if (sameSession) {
                            for (BatchRunner.Item<BatchJob, JSONObject> item : this.finishedItems) {
                                this.record(item);
                            }
                        }
                        String state = !sameSession ? "SESSION_CHANGED" : (summary.failed() ? "STOPPED_ON_ERROR" : (summary.cancelled() ? "CANCELLED" : "COMPLETED"));
                        if (state.equals("STOPPED_ON_ERROR")) {
                            for (Object entry : entries) {
                                if (!((JSONObject)entry).optString("status").equals("BUDGET_REACHED")) continue;
                                state = "STOPPED_ON_LIMIT";
                            }
                        }
                        if (state.equals("COMPLETED")) {
                            for (Object entry : entries) {
                                if (!((JSONObject)entry).optString("status").equals("INTERRUPTED_REVIEW")) continue;
                                state = "NEEDS_REVIEW";
                            }
                        }
                        report.put((Object)"status", (Object)state);
                        int n = WorkspaceState.completed(entries);
                        report.put((Object)"completed", (Object)n);
                        report.put((Object)"total", (Object)jobs.size());
                        report.put((Object)"finished_utc", (Object)Instant.now().toString());
                        for (Object entry : entries) {
                            JSONObject row = (JSONObject)entry;
                            if (!row.optString("status").equals("PENDING")) continue;
                            row.put((Object)"status", (Object)"NOT_PROCESSED");
                        }
                        report.put((Object)"totals", (Object)BatchReportState.totals(report));
                        try {
                            ExtensionCalm.this.workspace.saveBatch(report);
                        }
                        catch (Exception storageError) {
                            CalmPanel.this.status.setText("Final checkpoint could not be saved; completed row checkpoints remain available.");
                        }
                        if (!sameSession) {
                            CalmPanel.this.clearAllResults();
                            CalmPanel.this.ensureSession();
                            CalmPanel.this.batchReport = null;
                            CalmPanel.this.status.setText("Session changed; batch stopped. Old results were not applied to the new session.");
                        } else {
                            CalmPanel.this.verdict.setText("Batch " + state.toLowerCase(Locale.ROOT).replace('_', ' '));
                            CalmPanel.this.result.setText("Open Batch Report for all results, or select a finding to inspect its assessment.");
                            CalmPanel.this.counts.setText(n + " / " + jobs.size() + " completed | " + report.getJSONObject("totals").getInt("uncertain") + " uncertain | " + report.getJSONObject("totals").getInt("failed") + " failed");
                            CalmPanel.this.result.append("\n\n" + BatchReportState.summary(report));
                            CalmPanel.this.status.setText("Batch " + state.toLowerCase(Locale.ROOT).replace('_', ' ') + ". Open Batch Report for per-finding results. No alerts changed.");
                            CalmPanel.this.batchProgress.setString(n + " / " + jobs.size() + " completed");
                        }
                    }
                    catch (Exception error) {
                        CalmPanel.this.status.setText("Batch stopped unexpectedly; inspect completed entries in Batch Report.");
                        report.put((Object)"status", (Object)"FAILED");
                        for (Object entry : entries) {
                            JSONObject jSONObject = (JSONObject)entry;
                            if (!jSONObject.optString("status").equals("PENDING")) continue;
                            jSONObject.put((Object)"status", (Object)"NOT_PROCESSED");
                        }
                    }
                    finally {
                        CalmPanel.this.busy = false;
                        CalmPanel.this.batchRunning = false;
                        CalmPanel.this.filterFindings();
                        CalmPanel.this.enabled();
                    }
                }
            }.execute();
        }

        JSONObject chooseLocalJson(String title) throws Exception {
            JFileChooser chooser = new JFileChooser();
            chooser.setDialogTitle(title);
            chooser.setFileFilter(new FileNameExtensionFilter("CALM / ZAP JSON", "json"));
            if (chooser.showOpenDialog((Component)((Object)this)) != 0) {
                return null;
            }
            Path file = chooser.getSelectedFile().toPath();
            if (Files.size(file) > 4000000L) {
                throw new IllegalArgumentException("File exceeds 4 MB");
            }
            return ReportImporter.parse(Files.readString(file));
        }

        void saveLocalJson(JSONObject value, String name) throws Exception {
            String serialized = value.toString(2);
            if (serialized.getBytes(StandardCharsets.UTF_8).length > 4000000) {
                throw new IllegalArgumentException("Export exceeds 4 MB");
            }
            JFileChooser chooser = new JFileChooser();
            chooser.setSelectedFile(new File(name));
            if (chooser.showSaveDialog((Component)((Object)this)) != 0) {
                return;
            }
            Path file = chooser.getSelectedFile().toPath();
            if (!ExtensionCalm.this.windows) {
                Files.createFile(file, PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rw-------")));
            } else {
                Files.createFile(file, new FileAttribute[0]);
            }
            Files.writeString(file, (CharSequence)serialized, StandardOpenOption.WRITE);
            this.status.setText("Saved locally. Review notes, URLs and evidence snippets may be sensitive; share only with an authorized teammate.");
        }

        void compareSavedReports() {
            if (this.busy) {
                return;
            }
            try {
                JSONObject old = this.chooseLocalJson("Choose OLDER ZAP report or evidence bundle");
                if (old == null) {
                    return;
                }
                JSONObject now = this.chooseLocalJson("Choose NEWER ZAP report or evidence bundle");
                if (now == null) {
                    return;
                }
                JSONObject comparison = ReportComparison.compare(ReportImporter.envelopes(old), ReportImporter.envelopes(now));
                DefaultTableModel model = new DefaultTableModel(new String[]{"Change", "Finding", "URL", "Method", "Parameter"}, 0){

                    @Override
                    public boolean isCellEditable(int r, int c) {
                        return false;
                    }
                };
                JSONArray rows = comparison.getJSONArray("findings");
                for (Object value : rows) {
                    JSONObject row = (JSONObject)value;
                    model.addRow(new Object[]{row.getString("change"), row.getString("name"), row.getString("url"), row.getString("method"), row.getString("parameter")});
                }
                JTable table = new JTable(model);
                PlainTextTable.configure(table);
                table.setAutoCreateRowSorter(true);
                JPanel panel = new JPanel(new BorderLayout(5, 5));
                panel.add((Component)new JLabel("Absent means not present in the newer report; resolution is unverified. Duplicates are compared as groups."), "North");
                JScrollPane scroll = new JScrollPane(table);
                scroll.setPreferredSize(new Dimension(950, 400));
                panel.add(scroll);
                JButton export = new JButton("Export comparison JSON");
                export.addActionListener(e -> {
                    try {
                        this.saveLocalJson(comparison, "calm-report-comparison.json");
                    }
                    catch (Exception failure) {
                        JOptionPane.showMessageDialog((Component)((Object)this), "Could not export comparison. Choose a new file; maximum 4 MB.");
                    }
                });
                panel.add((Component)export, "South");
                JOptionPane.showMessageDialog((Component)((Object)this), PlainText.msg(panel), "Offline report comparison - no alerts changed", -1);
            }
            catch (Exception failure) {
                JOptionPane.showMessageDialog((Component)((Object)this), "Cannot compare these files. Choose two ZAP JSON reports or CALM evidence bundles up to 4 MB each. No analysis or scan was started.");
            }
        }

        void openReviewHandoff() {
            if (this.busy) {
                return;
            }
            try {
                JSONObject input = this.chooseLocalJson("Open advisory review handoff");
                if (input == null) {
                    return;
                }
                JSONObject report = ReviewHandoff.read(input);
                ExtensionCalm.this.workspace.startBatch(report);
                this.batchReport = report;
                this.enabled();
                this.showBatchReport();
            }
            catch (Exception failure) {
                JOptionPane.showMessageDialog((Component)((Object)this), "Invalid or unreadable review handoff. Nothing was applied to ZAP alerts or the engine result cache.");
            }
        }

        void editBatchReview(JSONObject snapshot, JSONObject row, int index) throws Exception {
            JTextArea note = new JTextArea(row.optString("review_note"), 6, 45);
            note.setLineWrap(true);
            note.setWrapStyleWord(true);
            JTextField reviewer = new JTextField(row.optString("reviewer"));
            JComboBox<String> decision = new JComboBox<String>(new String[]{"retain_for_review", "needs_evidence", "reviewed_advisory"});
            decision.setSelectedItem(row.optString("review_decision", "retain_for_review"));
            JPanel form = new JPanel(new GridLayout(0, 1, 4, 4));
            form.add(new JLabel("Local advisory note only. It does not suppress or change a ZAP alert."));
            form.add(decision);
            form.add(new JLabel("Reviewer name (optional; leave blank if not supplied)"));
            form.add(reviewer);
            form.add(new JScrollPane(note));
            if (JOptionPane.showConfirmDialog((Component)((Object)this), PlainText.msg(form), "Review selected finding", 2) != 0) {
                return;
            }
            JSONObject changed = JSONObject.fromObject((Object)row.toString());
            ReviewHandoff.annotate(changed, String.valueOf(decision.getSelectedItem()), note.getText(), reviewer.getText());
            ExtensionCalm.this.workspace.saveRow(snapshot.getString("batch_id"), index, changed);
            snapshot.getJSONArray("findings").set(index, (Object)changed);
            ExtensionCalm.this.workspace.saveBatch(snapshot);
            if (this.batchReport != null && this.batchReport.optString("batch_id").equals(snapshot.getString("batch_id"))) {
                this.batchReport = JSONObject.fromObject((Object)snapshot.toString());
            }
            row.putAll((Map)changed);
        }

        void testProviderConnection() {
            if (this.busy) {
                return;
            }
            if (!this.connected || !this.llm) {
                JOptionPane.showMessageDialog((Component)((Object)this), "Add your selected provider key under Tools > Options > CALM > API keys, then Refresh. Key presence alone does not verify a connection.");
                return;
            }
            final String selected = ExtensionCalm.this.provider;
            final String chosen = ExtensionCalm.this.model;
            if (JOptionPane.showConfirmDialog((Component)((Object)this), "Send ONE small synthetic request to " + selected + " / " + chosen + "? It may incur a provider charge. No findings, HTTP evidence, review notes or reports are sent. No automatic retry.", "Test provider connection", 2) != 0) {
                return;
            }
            this.busy = true;
            this.enabled();
            this.connectionStatus.setText("Provider connection: checking " + selected);
            new SwingWorker<JSONObject, Void>(){

                @Override
                protected JSONObject doInBackground() throws Exception {
                    JSONObject d = new JSONObject();
                    d.put((Object)"provider", (Object)selected);
                    d.put((Object)"model", (Object)chosen);
                    d.put((Object)"confirm_external_call", (Object)true);
                    return ExtensionCalm.this.call("/provider/test", d);
                }

                @Override
                protected void done() {
                    try {
                        JSONObject check = (JSONObject)this.get();
                        CalmPanel.this.connectionStatus.setText("Provider connection verified: " + selected + " at " + check.getString("verified_utc"));
                        CalmPanel.this.status.setText("Synthetic connection test passed. This does not validate finding accuracy.");
                    }
                    catch (Exception failure) {
                        CalmPanel.this.connectionStatus.setText("Provider connection: NOT verified");
                        CalmPanel.this.status.setText("Connection test failed: " + (failure.getCause() == null ? failure.getMessage() : failure.getCause().getMessage()));
                    }
                    finally {
                        CalmPanel.this.busy = false;
                        CalmPanel.this.enabled();
                    }
                }
            }.execute();
        }

        void exportEvidenceBundle() {
            if (this.busy) {
                return;
            }
            this.ensureSession();
            if (JOptionPane.showConfirmDialog((Component)((Object)this), "Export exact linked HTTP requests/responses for all current ZAP findings? This file may contain passwords, cookies or personal data. It is local only; share it only with an authorized recipient.", "Export sensitive evidence", 2) != 0) {
                return;
            }
            try {
                JSONArray envelopes = new JSONArray();
                ExtensionAlert extension = (ExtensionAlert)Control.getSingleton().getExtensionLoader().getExtension(ExtensionAlert.class);
                for (Alert alert : extension.getAllAlerts()) {
                    envelopes.add((Object)ExtensionCalm.this.envelope(alert));
                }
                JSONObject bundle = EvidenceBundle.create(envelopes);
                JFileChooser chooser = new JFileChooser();
                chooser.setSelectedFile(new File("calm-evidence-bundle.json"));
                if (chooser.showSaveDialog((Component)((Object)this)) != 0) {
                    return;
                }
                Path file = chooser.getSelectedFile().toPath();
                if (!ExtensionCalm.this.windows) {
                    Files.createFile(file, PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rw-------")));
                } else {
                    Files.createFile(file, new FileAttribute[0]);
                }
                Files.writeString(file, (CharSequence)bundle.toString(), StandardOpenOption.WRITE);
                this.status.setText("Evidence bundle saved locally. Import Report can load it; keep raw HTTP evidence private.");
            }
            catch (Exception error) {
                JOptionPane.showMessageDialog((Component)((Object)this), "Could not export. Evidence bundles must fit 4 MB/10000 findings. Choose a new filename in a writable folder; existing files are not overwritten.");
            }
        }

        void showSavedResults() {
            JSONArray batches = ExtensionCalm.this.workspace.dashboard();
            if (batches.isEmpty()) {
                JOptionPane.showMessageDialog((Component)((Object)this), "No saved batches yet. Analyze a session/report first; individual findings restore when inspected.");
                return;
            }
            DefaultTableModel data = new DefaultTableModel(new String[]{"Started (UTC)", "Source", "Provider", "Mode", "Completed", "Total", "Status"}, 0){

                @Override
                public boolean isCellEditable(int row, int column) {
                    return false;
                }
            };
            for (Object value : batches) {
                JSONObject row = (JSONObject)value;
                data.addRow(new Object[]{row.optString("started_utc"), row.optString("source"), row.optString("provider"), row.optString("mode"), row.optInt("completed"), row.optInt("total"), row.optString("status").equals("RUNNING") ? "INTERRUPTED" : row.optString("status")});
            }
            JTable table = new JTable(data);
            PlainTextTable.configure(table);
            table.setAutoCreateRowSorter(true);
            table.setSelectionMode(0);
            table.setRowSelectionInterval(0, 0);
            JScrollPane scroll = new JScrollPane(table);
            scroll.setPreferredSize(new Dimension(950, 350));
            int choice = JOptionPane.showOptionDialog((Component)((Object)this), PlainText.msg(scroll), "Saved advisory batches (latest 50)", -1, -1, null, new String[]{"Open Results", "Resume Selected", "Close"}, "Open Results");
            if (choice < 0 || choice > 1 || table.getSelectedRow() < 0) {
                return;
            }
            JSONObject metadata = batches.getJSONObject(table.convertRowIndexToModel(table.getSelectedRow()));
            JSONObject loaded = ExtensionCalm.this.workspace.loadBatch(metadata.optString("batch_id"));
            if (loaded == null) {
                JOptionPane.showMessageDialog((Component)((Object)this), "Saved batch is unavailable or invalid; it was not trusted.");
                return;
            }
            this.batchReport = loaded;
            this.enabled();
            if (choice == 0) {
                this.showBatchReport();
            } else {
                this.resumeSavedBatch();
            }
        }

        int reportRisk(JSONObject a) {
            String risk = a.optString("risk");
            try {
                return Integer.parseInt(risk);
            }
            catch (Exception ignored) {
                return risk.equalsIgnoreCase("High") ? 3 : (risk.equalsIgnoreCase("Medium") ? 2 : (risk.equalsIgnoreCase("Low") ? 1 : 0));
            }
        }

        void showBatchReport() {
            if (this.batchReport == null) {
                return;
            }
            JSONObject snapshot = JSONObject.fromObject((Object)this.batchReport.toString());
            snapshot.put((Object)"totals", (Object)BatchReportState.totals(snapshot));
            final JSONArray rows = snapshot.getJSONArray("findings");
            DefaultTableModel tableModel = new DefaultTableModel(new String[]{"Reference", "Finding", "URL", "Status", "Verdict", "Risk", "CALM"}, 0){

                @Override
                public boolean isCellEditable(int row, int column) {
                    return false;
                }
            };
            for (Object item : rows) {
                JSONObject row = (JSONObject)item;
                JSONObject assessment = row.optJSONObject("assessment");
                tableModel.addRow(new Object[]{row.optString("reference"), row.optString("name"), row.optString("url"), row.optString("status"), assessment == null ? "" : assessment.optString("verdict"), row.optInt("risk", 0), CalmPanel.calmBandLabel(assessment)});
            }
            JTable table = new JTable(tableModel);
            PlainTextTable.configure(table);
            TableRowSorter<DefaultTableModel> sorter = new TableRowSorter<DefaultTableModel>(tableModel);
            table.setRowSorter(sorter);
            sorter.setComparator(5, (a, b) -> Integer.compare(((Number)a).intValue(), ((Number)b).intValue()));
            JComboBox<String> filter = new JComboBox<String>(FindingFilters.OPTIONS);
            JTextField search = new JTextField(16);
            LinkedHashMap<String, Integer> groupCounts = new LinkedHashMap<String, Integer>();
            for (Object value : rows) {
                String key = ((JSONObject)value).optString("related_group");
                if (key.isBlank()) continue;
                groupCounts.merge(key, 1, Integer::sum);
            }
            ArrayList<String> groupKeys = new ArrayList<String>();
            groupKeys.add("");
            JComboBox<Object> related = new JComboBox<Object>();
            related.addItem("All related groups");
            for (Map.Entry entry : groupCounts.entrySet()) {
                groupKeys.add((String)entry.getKey());
                related.addItem("Group " + (groupKeys.size() - 1) + " (" + String.valueOf(entry.getValue()) + " findings)");
            }
            final Runnable apply = () -> {
                sorter.setRowFilter(new RowFilter<DefaultTableModel, Integer>(){

                    @Override
                    public boolean include(RowFilter.Entry<? extends DefaultTableModel, ? extends Integer> entry) {
                        JSONObject row = rows.getJSONObject(entry.getIdentifier().intValue());
                        String key = (String)groupKeys.get(related.getSelectedIndex());
                        return (key.isEmpty() || key.equals(row.optString("related_group"))) && FindingFilters.matches(row, String.valueOf(filter.getSelectedItem()), search.getText());
                    }
                });
                if ("High risk".equals(filter.getSelectedItem())) {
                    sorter.setSortKeys(List.of(new RowSorter.SortKey(5, SortOrder.DESCENDING)));
                }
            };
            related.addActionListener(e -> apply.run());
            filter.addActionListener(e -> apply.run());
            search.getDocument().addDocumentListener(new DocumentListener(){

                @Override
                public void insertUpdate(DocumentEvent e) {
                    apply.run();
                }

                @Override
                public void removeUpdate(DocumentEvent e) {
                    apply.run();
                }

                @Override
                public void changedUpdate(DocumentEvent e) {
                    apply.run();
                }
            });
            final JTextArea details = this.area();
            details.setText("Select a row to inspect its complete advisory result and evidence flags.");
            table.getSelectionModel().addListSelectionListener(e -> {
                if (!e.getValueIsAdjusting() && table.getSelectedRow() >= 0) {
                    details.setText(rows.getJSONObject(table.convertRowIndexToModel(table.getSelectedRow())).toString(2));
                }
            });
            JSplitPane split = new JSplitPane(0, new JScrollPane(table), new JScrollPane(details));
            split.setResizeWeight(0.55);
            split.setPreferredSize(new Dimension(900, 500));
            JPanel content = new JPanel(new BorderLayout(6, 6));
            JPanel reportHeader = new JPanel(new GridLayout(0, 1));
            reportHeader.add(new JLabel(snapshot.optString("source") + " | " + snapshot.optString("mode") + " | " + snapshot.optString("provider") + " | " + snapshot.optString("status") + " | started " + snapshot.optString("started_utc")));
            reportHeader.add(new JLabel(BatchReportState.summary(snapshot)));
            JPanel filters = new JPanel();
            filters.add(filter);
            filters.add(related);
            filters.add(new JLabel("Search"));
            filters.add(search);
            reportHeader.add(filters);
            content.add((Component)reportHeader, "North");
            content.add(split);
            JButton export = new JButton("Export advisory JSON");
            export.addActionListener(e -> {
                JFileChooser save = new JFileChooser();
                save.setSelectedFile(new File("calm-advisory-report.json"));
                if (save.showSaveDialog((Component)((Object)this)) != 0) {
                    return;
                }
                Path target = save.getSelectedFile().toPath();
                try {
                    if (!ExtensionCalm.this.windows) {
                        Files.createFile(target, PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rw-------")));
                    } else {
                        Files.createFile(target, new FileAttribute[0]);
                    }
                    Files.writeString(target, (CharSequence)snapshot.toString(2), StandardOpenOption.WRITE);
                    JOptionPane.showMessageDialog((Component)((Object)this), "Saved advisory results. Treat URLs and finding evidence as sensitive.");
                }
                catch (Exception error) {
                    JOptionPane.showMessageDialog((Component)((Object)this), "Could not save. Choose a new filename in a writable folder; existing files are not overwritten.");
                }
            });
            JPanel footer = new JPanel(new GridLayout(0, 1, 4, 4));
            footer.add(export);
            JButton annotate = new JButton("Add / Edit Review Note");
            JButton handoff = new JButton("Export Review Handoff");
            footer.add(annotate);
            footer.add(handoff);
            annotate.addActionListener(e -> {
                if (table.getSelectedRow() < 0) {
                    JOptionPane.showMessageDialog((Component)((Object)this), "Select a report row first.");
                    return;
                }
                int selected = table.convertRowIndexToModel(table.getSelectedRow());
                JSONObject row = rows.getJSONObject(selected);
                try {
                    this.editBatchReview(snapshot, row, selected);
                    details.setText(row.toString(2));
                }
                catch (Exception failure) {
                    JOptionPane.showMessageDialog((Component)((Object)this), "Review was not saved. Check note length and private workspace access.");
                }
            });
            handoff.addActionListener(e -> {
                try {
                    this.saveLocalJson(ReviewHandoff.create(snapshot), "calm-review-handoff.json");
                }
                catch (Exception failure) {
                    JOptionPane.showMessageDialog((Component)((Object)this), "Could not export this review handoff; maximum 4 MB/10000 rows.");
                }
            });
            content.add((Component)footer, "South");
            JOptionPane.showMessageDialog((Component)((Object)this), PlainText.msg(content), "CALM Batch Report - advisory only", -1);
        }

        /** "low", "medium" or "high" when the engine scored this result with a CALM tree, else null. */
        static String calmBand(JSONObject score) {
            if (score == null || !"scored".equals(score.optString("status"))) {
                return null;
            }
            String band = score.optString("band");
            return band.equals("low") || band.equals("medium") || band.equals("high") ? band : null;
        }

        static String calmBandLabel(JSONObject assessment) {
            JSONObject score = assessment == null ? null : assessment.optJSONObject("calm_score");
            String band = CalmPanel.calmBand(score);
            return band == null ? "" : band + (score.optBoolean("experimental") ? "*" : "");
        }

        static String calmSummary(JSONObject score) {
            if (score == null) {
                return "CALM score: not available for this mode.";
            }
            String band = CalmPanel.calmBand(score);
            if (band == null) {
                return "CALM score: none. " + score.optString("reason", "Not scored.");
            }
            String who = score.optString("display_name", score.optString("model"));
            return "CALM score: " + band + " (P(real) " + Math.round(score.optDouble("p_true_positive", 0.0) * 100.0) + "%, " + who + " tree" + (score.optBoolean("experimental") ? ", experimental" : "") + "). Low = likely false positive, high = likely real. Advisory only.";
        }

        Color bandColor(String band) {
            return this.verdictColor(band.equals("high") ? "TRUE_POSITIVE" : (band.equals("low") ? "FALSE_POSITIVE" : "UNCERTAIN"));
        }

        Color verdictColor(String v) {
            boolean dark;
            Color bg = UIManager.getColor("Panel.background");
            boolean bl = dark = bg != null && bg.getRed() + bg.getGreen() + bg.getBlue() < 384;
            return v.equals("TRUE_POSITIVE") ? (dark ? new Color(235, 110, 110) : new Color(170, 45, 45)) : (v.equals("FALSE_POSITIVE") ? (dark ? new Color(150, 180, 210) : new Color(60, 95, 125)) : (dark ? new Color(230, 180, 80) : new Color(140, 95, 10)));
        }

        String configuredModel(String selected) {
            JSONObject capability;
            JSONObject providers = this.latestHealth == null ? null : this.latestHealth.optJSONObject("providers");
            JSONObject jSONObject = capability = providers == null ? null : providers.optJSONObject(selected);
            return capability == null ? ExtensionCalm.defaultModel(selected) : capability.optString("model");
        }

        void selectProvider(String selected) {
            if (this.busy || ExtensionCalm.this.provider.equals(selected)) {
                return;
            }
            this.connectionStatus.setText("Provider connection: not tested for this selection");
            ExtensionCalm.this.provider = selected;
            ExtensionCalm.this.model = this.configuredModel(selected);
            ++this.revision;
            if (!selected.equals(this.providerChoice.getSelectedItem())) {
                this.providerChoice.setSelectedItem(selected);
            }
            this.showResultContext();
            if (this.latestHealth != null) {
                this.applyHealth(this.latestHealth);
                this.enabled();
            } else {
                this.refresh();
            }
        }

        void applyHealth(JSONObject r) {
            this.latestHealth = r;
            this.pruneSavedResults();
            this.connected = true;
            JSONObject providers = r.optJSONObject("providers");
            JSONObject capability = providers == null ? null : providers.optJSONObject(ExtensionCalm.this.provider);
            this.llm = capability != null && capability.optString("credential").startsWith("available");
            ExtensionCalm.this.model = this.configuredModel(ExtensionCalm.this.provider);
            this.classifier = r.optString("classifier").contains("EXPLORATORY");
            int selected = this.mode.getSelectedIndex();
            if (selected == 0 && !this.llm || selected == 1 && !this.classifier || selected == 2 && (!this.llm || !this.classifier)) {
                selected = this.llm ? 0 : (this.classifier ? 1 : 0);
            }
            this.mode.setSelectedIndex(selected);
            this.modes[selected].setSelected(true);
            this.showResultContext();
            this.engine.setText("Engine connected");
            JSONObject analyzer = r.optJSONObject("claude_analyzer");
            boolean custom = analyzer != null && analyzer.optBoolean("enabled") && ExtensionCalm.this.provider.equals("Anthropic");
            this.analyzerInfo.setText(custom ? "LLM uses your " + analyzer.optString("analyzer", "analyzer") + " (" + analyzer.optString("model") + ")" + (analyzer.optBoolean("web_fetch") ? ", which may fetch pages from the target site." : ".") : "");
            this.analyzerInfo.setVisible(custom);
            this.status.setText("Provider: " + ExtensionCalm.this.provider + " | Credential " + (this.llm ? "configured" : "not configured") + " | Advisory Mode | Write-back disabled" + (r.optBoolean("key_entry") ? "" : " | Engine is older than this add-on: open Setup > API Keys... or re-run install.py"));
        }

        void engineUnavailable() {
            this.connected = false;
            this.llm = false;
            this.classifier = false;
            this.engine.setText("Engine unavailable");
        }

        void render(JSONObject r) {
            String v;
            JSONArray steps = r.optJSONArray("evidence_guidance");
            if (steps != null) {
                StringBuilder todo = new StringBuilder();
                for (Object step : steps) {
                    todo.append("- ").append(step).append("\n\n");
                }
                this.nextEvidence.setText(todo.toString());
                this.nextEvidence.setCaretPosition(0);
            }
            this.verdict.setText((v = r.optString("verdict", "UNCERTAIN")).equals("TRUE_POSITIVE") ? "Likely true positive" : (v.equals("FALSE_POSITIVE") ? "Likely false positive" : "Uncertain"));
            Color c = this.verdictColor(v);
            this.verdict.setForeground(c);
            JSONObject score = r.optJSONObject("calm_score");
            String band = CalmPanel.calmBand(score);
            this.calmScore.setText(band == null ? (score == null ? " " : "CALM score: none") : "CALM score: " + band + (score.optBoolean("experimental") ? " (experimental)" : ""));
            this.calmScore.setForeground(band == null ? this.subtle() : this.bandColor(band));
            this.confidence.setForeground(c);
            boolean has = r.has("confidence") && !r.get("confidence").equals(JSONNull.getInstance());
            int n = has ? Math.max(0, Math.min(100, (int)Math.round(r.optDouble("confidence", 0.0) * 100.0))) : 0;
            this.confidence.setValue(n);
            this.confidence.setString((String)(has ? "Model certainty: " + n + "%" : "Model certainty: not available"));
            StringBuilder b = new StringBuilder(r.optString("explanation"));
            JSONArray ev = r.optJSONArray("evidence");
            if (ev != null) {
                for (Object e : ev) {
                    b.append("\n- ").append(e);
                }
            }
            b.append("\n\nNext action\n").append(r.optString("recommended_next_action"));
            if (score != null) {
                b.append("\n\n").append(CalmPanel.calmSummary(score));
            }
            this.result.setText(b.toString());
            this.result.setCaretPosition(0);
        }

        void evidence(JSONObject r) {
            String raw;
            JSONObject f;
            JSONArray guidance = r.optJSONArray("evidence_guidance");
            if (guidance != null) {
                StringBuilder todo = new StringBuilder("Suggested evidence collection - no automatic requests\n\n");
                for (Object step : guidance) {
                    todo.append("- ").append(step).append("\n\n");
                }
                this.nextEvidence.setText(todo.toString());
                this.nextEvidence.setCaretPosition(0);
            }
            if ((f = r.optJSONObject("normalized")) == null) {
                f = r;
            }
            String q = f.optString("quality", "unknown");
            JSONArray flags = f.optJSONArray("issues");
            String string = raw = flags == null ? "" : flags.toString();
            String label = q.equals("reference_consistent") ? (raw.contains("comparison_controls_missing") ? "Moderate" : "High") : "Low";
            this.quality.setText("Evidence quality: " + label);
            this.quality.setToolTipText("Existing normalizer quality: " + q + ". Presentation-only summary; no controls inferred.");
            StringBuilder b = new StringBuilder("Existing evidence flags\n");
            if (flags != null) {
                for (Object flag : flags) {
                    b.append("- ").append(flag.toString().replace('_', ' ')).append("\n");
                }
            }
            JSONObject provenance = this.current == null ? null : this.current.optJSONObject("provenance");
            b.append("\nSource: ").append(provenance == null ? "ZAP direct HistoryReference" : provenance.optString("source", "ZAP direct HistoryReference")).append("\nComplete causal exchange chain is not verified.");
            this.quality.setToolTipText(PlainText.tip(b.toString()));
            this.warnings.setText(b.toString());
            this.warnings.setToolTipText(PlainText.tip(raw));
            this.warnings.setCaretPosition(0);
        }

        void enabled() {
            boolean bulkAvailable = this.connected && (this.mode.getSelectedIndex() == 0 ? this.llm : (this.mode.getSelectedIndex() == 1 ? this.classifier : this.llm && this.classifier));
            this.analyzeAll.setEnabled(!this.busy && bulkAvailable);
            this.openReport.setEnabled(!this.busy);
            this.cancelBatch.setEnabled(this.batchRunning && !this.batchStop);
            this.compareReports.setEnabled(!this.busy);
            this.openReview.setEnabled(!this.busy);
            this.savedResults.setEnabled(!this.busy);
            this.exportEvidence.setEnabled(!this.busy && !this.knownFindings.isEmpty());
            this.parallel.setEnabled(!this.busy && this.mode.getSelectedIndex() != 1);
            this.viewBatch.setEnabled(!this.busy && this.batchReport != null);
            this.resumeBatch.setEnabled(!this.busy && bulkAvailable && this.batchReport != null && !this.batchReport.optString("mode").equals("review"));
            this.findingFilter.setEnabled(!this.busy);
            this.findingSearch.setEnabled(!this.busy);
            this.stopPreview.setEnabled(this.preparingPreview && !this.previewStop);
            this.cancelBatch.setVisible(this.batchRunning);
            this.stopPreview.setVisible(this.preparingPreview);
            this.batchProgress.setVisible(this.batchRunning || !"No batch running".equals(this.batchProgress.getString()));
            this.relatedFindings.setEnabled(!this.busy && !this.knownFindings.isEmpty());
            this.readiness.setEnabled(!this.busy);
            this.providerChoice.setEnabled(!this.busy);
            for (JButton b : this.actions) {
                b.setEnabled(!this.busy);
            }
            this.list.setEnabled(!this.busy);
            this.review.setEnabled(!this.busy && this.current != null);
            for (JButton b : this.actions) {
                if (!b.getText().equals("Save Review")) continue;
                b.setEnabled(!this.busy && this.connected && this.current != null);
            }
            this.analyze.setEnabled(!this.busy && this.current != null && this.connected && (this.mode.getSelectedIndex() == 0 ? this.llm : (this.mode.getSelectedIndex() == 1 ? this.classifier : this.llm && this.classifier)));
            for (int i = 0; i < 3; ++i) {
                boolean available = this.connected && (i == 0 ? this.llm : (i == 1 ? this.classifier : this.llm && this.classifier));
                this.modes[i].setEnabled(!this.busy && available);
                this.modes[i].setToolTipText(available ? (i == 0 ? (this.analyzerInfo.isVisible() ? PlainText.tip(this.analyzerInfo.getText()) : "Existing LLM engine") : "Experimental; not independently validated") : "Unavailable. Refresh engine status or check CALM settings.");
            }
            this.analyze.setText(this.current != null && this.assessments.containsKey(this.currentAlertId) ? "Re-analyze Finding" : "Analyze Finding");
            this.analyze.setToolTipText(this.analyze.isEnabled() ? "Analyze this evidence snapshot; advisory only" : "Select a finding and an available engine mode. Use Refresh to reconnect.");
        }

        void perform(final String route, final JSONObject d, JTextArea target) {
            if (this.busy) {
                return;
            }
            this.busy = true;
            final long snapshot = this.revision;
            final String requestScope = ExtensionCalm.this.sessionScope();
            final String requestProvider = ExtensionCalm.this.provider;
            final String requestModel = ExtensionCalm.this.model;
            final String requestMode = this.selectedRoute();
            final String requestSignature = this.signature();
            final int requestAlertId = this.currentAlertId;
            // An imported finding's result is also kept under the report's own identity, so it comes back when
            // the same report is imported again, even after ZAP restarts with an unsaved session.
            final String requestReportScope = this.importedEnvelopes.containsKey(this.currentAlertId) ? this.reportScope() : null;
            // A result belongs to the mode/provider/model it was made with, whatever is selected when it arrives.
            final Map<Integer, JSONObject> requestResults = route.equals("/analyze") || route.equals("/classify") || route.equals("/hybrid") ? this.resultsFor(route, requestProvider, requestModel) : this.assessments;
            this.enabled();
            this.status.setText("CALM is working | advisory only");
            new SwingWorker<JSONObject, Void>(){

                @Override
                protected JSONObject doInBackground() throws Exception {
                    JSONObject r = ExtensionCalm.this.call(route, d);
                    if (d != null && !requestSignature.isBlank()) {
                        if (route.equals("/normalize")) {
                            JSONArray valid = new JSONArray();
                            JSONObject cached = null;
                            for (String scope : requestReportScope == null ? List.of(requestScope) : List.of(requestScope, requestReportScope)) {
                                for (String key : CalmPanel.lookupKeys(d, scope, requestMode, requestProvider, requestModel, requestSignature)) {
                                    valid.add((Object)key);
                                    JSONObject found = cached == null ? ExtensionCalm.this.workspace.cached(key) : null;
                                    if (found != null) {
                                        cached = CalmPanel.tagged(found, key);
                                    }
                                }
                            }
                            r.put((Object)"_calm_valid_keys", (Object)valid);
                            if (cached != null) {
                                r.put((Object)"_saved_assessment", (Object)cached);
                            }
                        } else if (route.equals("/analyze") || route.equals("/classify") || route.equals("/hybrid")) {
                            String key = CalmPanel.resultKey(d, requestScope, route, requestProvider, requestModel, requestSignature);
                            ExtensionCalm.this.workspace.saveResult(key, r, requestSignature);
                            if (requestReportScope != null) {
                                ExtensionCalm.this.workspace.saveResult(CalmPanel.resultKey(d, requestReportScope, route, requestProvider, requestModel, requestSignature), r, requestSignature);
                            }
                            r.put((Object)"_calm_key", (Object)key);
                            CalmPanel.notePolicy(r, d);
                        }
                    }
                    return r;
                }

                /*
                 * WARNING - Removed try catching itself - possible behaviour change.
                 */
                @Override
                protected void done() {
                    try {
                        JSONObject r = (JSONObject)this.get();
                        if (snapshot != CalmPanel.this.revision || !requestScope.equals(ExtensionCalm.this.sessionScope())) {
                            return;
                        }
                        if (route.equals("/health")) {
                            CalmPanel.this.applyHealth(r);
                            // The status checklist is on Setup > Status...; it no longer pops up when ZAP starts.
                        } else if (route.equals("/normalize")) {
                            CalmPanel.this.evidence(r);
                            JSONObject cached = r.optJSONObject("_saved_assessment");
                            JSONObject kept = requestResults.get(requestAlertId);
                            JSONArray valid = r.optJSONArray("_calm_valid_keys");
                            if (kept != null && valid != null && kept.has("_calm_outbound_policy") && !requestSignature.isBlank()) {
                                // Made with fields omitted: it still belongs to this evidence if only the omissions differ.
                                JSONObject withPolicy = JSONObject.fromObject((Object)d.toString());
                                withPolicy.put((Object)"outbound_policy", (Object)kept.getJSONObject("_calm_outbound_policy"));
                                for (String scope : requestReportScope == null ? List.of(requestScope) : List.of(requestScope, requestReportScope)) {
                                    valid.add((Object)CalmPanel.resultKey(withPolicy, scope, requestMode, requestProvider, requestModel, requestSignature));
                                }
                            }
                            if (cached != null) {
                                requestResults.put(requestAlertId, cached);
                            } else if (kept != null && valid != null && kept.has("_calm_key") && !valid.contains(kept.optString("_calm_key"))) {
                                // The evidence or engine changed since this result was made: don't present it as current.
                                requestResults.remove(requestAlertId);
                            }
                            if (requestResults == CalmPanel.this.assessments && requestAlertId == CalmPanel.this.currentAlertId) {
                                CalmPanel.this.showCurrentResult();
                                if (kept != null && cached == null && !requestResults.containsKey(requestAlertId)) {
                                    CalmPanel.this.result.setText("The evidence or engine changed since the saved result was made, so it is no longer shown. Select Analyze Finding for a fresh result.");
                                }
                            }
                            CalmPanel.this.filterFindings();
                            CalmPanel.this.updateCounts();
                            CalmPanel.this.status.setText("Evidence linked | review quality flags before analysis");
                        } else if (route.equals("/review")) {
                            CalmPanel.this.status.setText("Review saved to local append-only log | ZAP alert unchanged");
                        } else {
                            requestResults.put(requestAlertId, r);
                            if (requestResults == CalmPanel.this.assessments) {
                                CalmPanel.this.render(r);
                            }
                            CalmPanel.this.evidence(r);
                            CalmPanel.this.filterFindings();
                            CalmPanel.this.updateCounts();
                            CalmPanel.this.status.setText("Assessment ready | human review required");
                        }
                    }
                    catch (Exception e) {
                        CalmPanel.this.engineUnavailable();
                        CalmPanel.this.status.setText("CALM unavailable. Check Tools > Options > CALM. " + (e.getCause() != null ? e.getCause().getMessage() : e.getMessage()));
                    }
                    finally {
                        CalmPanel.this.busy = false;
                        CalmPanel.this.enabled();
                    }
                }
            }.execute();
        }

        record BatchJob(int index, Alert live, JSONObject imported, String id, String name, String url) {
        }
    }

    class Settings
    extends AbstractParamPanel {
        static final String[] PROVIDERS = new String[]{"Anthropic", "OpenAI", "Gemini"};
        JTextField ep;
        JTextField mo;
        JTextField tf;
        JComboBox<String> pr;
        // API keys. A key is typed into a masked field, sent once to the local engine over the authenticated loopback
        // bridge, and the field is cleared. The engine keeps it in the OS keyring or in memory; CALM never writes it to
        // ZAP's configuration, settings.properties, logs or the workspace, and only the last 4 characters come back.
        final Map<String, JPasswordField> keyField = new LinkedHashMap<String, JPasswordField>();
        final Map<String, JCheckBox> keyRemember = new LinkedHashMap<String, JCheckBox>();
        final Map<String, JLabel> keyState = new LinkedHashMap<String, JLabel>();
        final Map<String, List<JButton>> keyButtons = new LinkedHashMap<String, List<JButton>>();
        JLabel keyBackend = new JLabel(" ");
        volatile boolean keyBusy = false;
        JSONObject keyStatus;

        Settings() {
            this.ep = new JTextField(ExtensionCalm.this.endpoint, 38);
            this.mo = new JTextField(ExtensionCalm.this.model, 30);
            this.tf = new JTextField(ExtensionCalm.this.tokenFile, 50);
            this.pr = new JComboBox<String>(PROVIDERS);
            this.setName("CALM");
            this.setLayout(new BorderLayout(0, 10));
            JPanel general = new JPanel(new GridLayout(0, 1, 6, 6));
            this.ep.setEditable(false);
            this.mo.setEditable(false);
            this.pr.addActionListener(e -> this.mo.setText(ExtensionCalm.this.panel.configuredModel(String.valueOf(this.pr.getSelectedItem()))));
            general.add(new JLabel("Local engine endpoint (managed by CALM Setup)"));
            general.add(this.ep);
            general.add(new JLabel("Provider"));
            general.add(this.pr);
            general.add(new JLabel("Analysis model (configured for the selected provider)"));
            general.add(this.mo);
            general.add(new JLabel("Bridge token FILE reference (never an API key)"));
            general.add(this.tf);
            JCheckBox advisory = new JCheckBox("Advisory only (locked on)", true);
            advisory.setEnabled(false);
            general.add(advisory);
            general.add(new JLabel("Classifier works without a key. LLM and Hybrid need the selected provider's key below."));
            if (ExtensionCalm.this.windows) {
                JButton setup = new JButton("Run CALM Setup");
                setup.addActionListener(e -> ExtensionCalm.this.configure());
                general.add(setup);
            }
            JButton check = new JButton("Check engine / credential status");
            check.addActionListener(e -> ExtensionCalm.this.panel.perform("/health", null, ExtensionCalm.this.panel.status));
            general.add(check);
            this.add((Component)general, "North");
            JPanel keysTop = new JPanel(new BorderLayout());
            keysTop.add((Component)this.keysPanel(), "North");
            this.add((Component)keysTop, "Center");
        }

        JPanel keysPanel() {
            JPanel keys = new JPanel();
            keys.setLayout(new BoxLayout(keys, BoxLayout.Y_AXIS));
            keys.setBorder(BorderFactory.createTitledBorder("API keys"));
            keys.add(ExtensionCalm.leftLine(this.keyBackend));
            for (String provider : PROVIDERS) {
                JPanel head = new JPanel(new FlowLayout(FlowLayout.LEFT, 6, 0));
                JLabel name = new JLabel(provider + (ExtensionCalm.experimentalProvider(provider) ? " *" : ""));
                name.setFont(name.getFont().deriveFont(Font.BOLD));
                name.setPreferredSize(new Dimension(90, name.getPreferredSize().height));
                JLabel state = new JLabel("Checking...");
                head.add(name);
                head.add(state);
                // Field and buttons on their own lines so nothing is cut off in a narrow Options dialog.
                JPanel row = new JPanel(new FlowLayout(FlowLayout.LEFT, 6, 2));
                JPanel controls = new JPanel(new FlowLayout(FlowLayout.LEFT, 6, 2));
                JPasswordField field = new JPasswordField(34);
                field.setToolTipText("Paste the " + provider + " API key. It is masked, never logged, and cleared from this field once saved.");
                field.putClientProperty("JPasswordField.cutCopyAllowed", Boolean.FALSE);
                field.putClientProperty("FlatLaf.style", "showRevealButton: false");  // no on-screen reveal of a pasted key
                JCheckBox remember = new JCheckBox("Remember on this computer", true);
                JButton save = new JButton("Save");
                JButton test = new JButton("Test");
                JButton forget = new JButton("Forget");
                save.addActionListener(e -> this.saveKey(provider));
                field.addActionListener(e -> this.saveKey(provider));
                test.addActionListener(e -> this.testKey(provider));
                forget.addActionListener(e -> this.forgetKey(provider));
                row.add(Box.createHorizontalStrut(90));
                row.add(field);
                controls.add(Box.createHorizontalStrut(90));
                controls.add(remember);
                controls.add(save);
                controls.add(test);
                controls.add(forget);
                this.keyField.put(provider, field);
                this.keyRemember.put(provider, remember);
                this.keyState.put(provider, state);
                this.keyButtons.put(provider, List.of(save, test, forget));
                keys.add(ExtensionCalm.leftLine(head));
                keys.add(ExtensionCalm.leftLine(row));
                keys.add(ExtensionCalm.leftLine(controls));
                keys.add(Box.createVerticalStrut(6));
            }
            keys.add(ExtensionCalm.leftLine(new JLabel("Save stores the key now; OK also stores any key still typed here.")));
            keys.add(ExtensionCalm.leftLine(new JLabel("Keys set in the environment ZAP was started from take precedence.")));
            keys.add(ExtensionCalm.leftLine(new JLabel("A program running as your OS user can still read a key while CALM uses it.")));
            return keys;
        }

        /** Blocking bridge call for the key routes; starts the engine if needed. Never called with a key in a log path. */
        JSONObject keyCall(String route, JSONObject body) throws Exception {
            ExtensionCalm.this.ensureKeyEngine();
            return ExtensionCalm.this.call(route, body);
        }

        void applyKeyStatus(JSONObject r) {
            this.keyStatus = r;
            String backend = r.optString("backend", "");
            boolean store = backend.length() > 0 && !"null".equals(backend);
            this.keyBackend.setText(store ? "Saved keys go to the " + backend + "; CALM writes no key to its own files." : "No OS keyring found: keys are kept for this ZAP session only.");
            JSONObject providers = r.optJSONObject("providers");
            for (String provider : PROVIDERS) {
                JSONObject st = providers == null ? null : providers.optJSONObject(provider);
                this.keyState.get(provider).setText(ExtensionCalm.describeKey(st));
                boolean managed = st == null || st.optBoolean("managed_here", true);
                this.keyField.get(provider).setEnabled(managed);
                JCheckBox remember = this.keyRemember.get(provider);
                remember.setEnabled(managed && store);
                if (!store) {
                    remember.setSelected(true);  // reads "This session only"; disabled, so nothing is persisted
                }
                remember.setText(store ? "Remember in " + backend : "This session only");
                List<JButton> buttons = this.keyButtons.get(provider);
                buttons.get(0).setEnabled(managed && !this.keyBusy);
                buttons.get(1).setEnabled(st != null && st.optBoolean("configured") && !this.keyBusy);
                buttons.get(2).setEnabled(managed && st != null && st.optBoolean("configured") && !this.keyBusy);
            }
        }

        void refreshKeys() {
            new SwingWorker<JSONObject, Void>(){

                @Override
                protected JSONObject doInBackground() throws Exception {
                    return Settings.this.keyCall("/keys/status", new JSONObject());
                }

                @Override
                protected void done() {
                    try {
                        Settings.this.applyKeyStatus((JSONObject)this.get());
                    }
                    catch (Exception failure) {
                        Settings.this.keyBackend.setText("Key status unavailable: " + ExtensionCalm.safeMessage(failure));
                    }
                }
            }.execute();
        }

        /** Takes the key out of the field (and wipes the field) and builds the request. */
        JSONObject takeKey(String provider) {
            JPasswordField field = this.keyField.get(provider);
            char[] typed = field.getPassword();
            field.setText("");
            try {
                String key = new String(typed).trim();
                if (key.isEmpty()) {
                    return null;
                }
                JSONObject d = new JSONObject();
                d.put((Object)"provider", (Object)provider);
                d.put((Object)"key", (Object)key);
                d.put((Object)"persist", (Object)(this.keyRemember.get(provider).isEnabled() && this.keyRemember.get(provider).isSelected()));
                return d;
            }
            finally {
                Arrays.fill(typed, '\u0000');
            }
        }

        /** Synchronous save, used by the Save button's worker and by the GUI smoke test. */
        JSONObject storeKey(String provider) throws Exception {
            JSONObject d = this.takeKey(provider);
            if (d == null) {
                throw new Exception("Paste a key first.");
            }
            try {
                return this.keyCall("/keys/set", d);
            }
            finally {
                d.remove("key");
            }
        }

        void keyOperation(String provider, String verb, java.util.concurrent.Callable<JSONObject> work) {
            if (this.keyBusy) {
                return;
            }
            this.keyBusy = true;
            this.keyState.get(provider).setText(verb + "...");
            for (List<JButton> buttons : this.keyButtons.values()) {
                buttons.forEach(b -> b.setEnabled(false));
            }
            new SwingWorker<JSONObject, Void>(){

                @Override
                protected JSONObject doInBackground() throws Exception {
                    work.call();
                    return Settings.this.keyCall("/keys/status", new JSONObject());
                }

                @Override
                protected void done() {
                    Settings.this.keyBusy = false;
                    try {
                        Settings.this.applyKeyStatus((JSONObject)this.get());
                        ExtensionCalm.this.panel.refresh();
                    }
                    catch (Exception failure) {
                        if (Settings.this.keyStatus != null) {
                            Settings.this.applyKeyStatus(Settings.this.keyStatus);
                        }
                        Settings.this.keyState.get(provider).setText(verb + " failed: " + ExtensionCalm.safeMessage(failure));
                    }
                }
            }.execute();
        }

        void saveKey(String provider) {
            if (this.keyField.get(provider).getPassword().length == 0) {
                this.keyState.get(provider).setText("Paste a key first.");
                return;
            }
            JSONObject d = this.takeKey(provider);
            this.keyOperation(provider, "Saving", () -> {
                try {
                    return this.keyCall("/keys/set", d);
                }
                finally {
                    d.remove("key");
                }
            });
        }

        void submitOnOk(List<JSONObject> typed) {
            ExtensionCalm.this.panel.status.setText("Saving API key...");
            new SwingWorker<String, Void>(){

                @Override
                protected String doInBackground() throws Exception {
                    ArrayList<String> done = new ArrayList<String>();
                    for (JSONObject d : typed) {
                        String provider = d.optString("provider");
                        try {
                            JSONObject r = Settings.this.keyCall("/keys/set", d);
                            done.add(provider + " key saved (" + ExtensionCalm.describeKey(r.optJSONObject("status")) + ")");
                        }
                        catch (Exception failure) {
                            done.add(provider + " key NOT saved: " + ExtensionCalm.safeMessage(failure));
                        }
                        finally {
                            d.remove("key");
                        }
                    }
                    return String.join(" | ", done);
                }

                @Override
                protected void done() {
                    String outcome;
                    try {
                        outcome = (String)this.get();
                    }
                    catch (Exception failure) {
                        outcome = "API key not saved: " + ExtensionCalm.safeMessage(failure);
                    }
                    ExtensionCalm.this.panel.refresh();
                    ExtensionCalm.this.panel.status.setText(outcome);
                    if (outcome.contains("NOT saved") || outcome.startsWith("API key not saved")) {
                        JOptionPane.showMessageDialog((Component)((Object)ExtensionCalm.this.panel), PlainText.msg(outcome), "CALM API keys", 2);
                    }
                }
            }.execute();
        }

        void forgetKey(String provider) {
            if (JOptionPane.showConfirmDialog((Component)((Object)this), "Remove the " + provider + " key from CALM and from the OS keyring?", "Forget API key", 2) != 0) {
                return;
            }
            JSONObject d = new JSONObject();
            d.put((Object)"provider", (Object)provider);
            this.keyOperation(provider, "Forgetting", () -> this.keyCall("/keys/forget", d));
        }

        void testKey(String provider) {
            String chosen = ExtensionCalm.this.panel.configuredModel(provider);
            if (JOptionPane.showConfirmDialog((Component)((Object)this), "Send ONE small synthetic request to " + provider + " / " + chosen + " with this key? It may incur a provider charge. No findings or evidence are sent. No automatic retry.", "Test API key", 2) != 0) {
                return;
            }
            JSONObject d = new JSONObject();
            d.put((Object)"provider", (Object)provider);
            d.put((Object)"model", (Object)chosen);
            d.put((Object)"confirm_external_call", (Object)true);
            if (this.keyBusy) {
                return;
            }
            this.keyBusy = true;
            this.keyState.get(provider).setText("Testing...");
            new SwingWorker<JSONObject, Void>(){

                @Override
                protected JSONObject doInBackground() throws Exception {
                    return Settings.this.keyCall("/provider/test", d);
                }

                @Override
                protected void done() {
                    Settings.this.keyBusy = false;
                    String outcome;
                    try {
                        JSONObject r = (JSONObject)this.get();
                        outcome = "Key works: " + r.optString("actual_model", chosen) + " answered.";
                    }
                    catch (Exception failure) {
                        outcome = "Test failed: " + ExtensionCalm.safeMessage(failure);
                    }
                    if (Settings.this.keyStatus != null) {
                        Settings.this.applyKeyStatus(Settings.this.keyStatus);
                    }
                    Settings.this.keyState.get(provider).setText(Settings.this.keyState.get(provider).getText() + " | " + outcome);
                }
            }.execute();
        }

        public void initParam(Object o) {
            this.ep.setText(ExtensionCalm.this.endpoint);
            this.mo.setText(ExtensionCalm.this.model);
            this.tf.setText(ExtensionCalm.this.tokenFile);
            this.pr.setSelectedItem(ExtensionCalm.this.provider);
            this.keyField.values().forEach(f -> f.setText(""));
            this.refreshKeys();
        }

        public void validateParam(Object o) throws Exception {
            if (ExtensionCalm.this.panel.busy) {
                throw new Exception("Wait for the current CALM operation to finish");
            }
            if (!this.ep.getText().equals(ExtensionCalm.this.endpoint)) {
                throw new Exception("Use CALM Setup to change the local engine configuration");
            }
        }

        public void saveParam(Object o) {
            // Keys are not options and never go into ZAP's saved options. A key still typed when OK is pressed is sent
            // to the engine now (pressing OK without Save used to drop it silently).
            ArrayList<JSONObject> typed = new ArrayList<JSONObject>();
            for (String provider : PROVIDERS) {
                if (this.keyField.get(provider).isEnabled() && this.keyField.get(provider).getPassword().length > 0) {
                    typed.add(this.takeKey(provider));
                }
            }
            this.keyField.values().forEach(f -> f.setText(""));
            if (!typed.isEmpty()) {
                this.submitOnOk(typed);
            }
            ExtensionCalm.this.endpoint = this.ep.getText();
            ExtensionCalm.this.model = this.mo.getText();
            ExtensionCalm.this.tokenFile = this.tf.getText();
            ExtensionCalm.this.panel.selectProvider(String.valueOf(this.pr.getSelectedItem()));
        }
    }

    static JPanel leftLine(Component c) {
        JPanel line = new JPanel(new FlowLayout(FlowLayout.LEFT, 0, 0));
        line.add(c);
        line.setAlignmentX(0.0f);
        line.setMaximumSize(new Dimension(Integer.MAX_VALUE, line.getPreferredSize().height));
        return line;
    }

    static final String STALE_ENGINE = "The CALM engine on this computer is older than this add-on and has no API key support. Close ZAP, run python3 install.py --zap-closed from the CALM folder again, then start ZAP.";

    /**
     * Starts the engine if needed and makes sure it is one that supports key entry. An engine left running from an
     * earlier install (for example after ZAP was killed) keeps the port and answers with old code, so it is stopped
     * and the installed engine started again. If that one is old too, the installed files need updating.
     */
    synchronized void ensureKeyEngine() throws Exception {
        this.ensureEngine();
        if (this.call("/health", null).optBoolean("key_entry")) {
            return;
        }
        this.stopStaleEngine();
        this.ensureEngine();
        if (!this.call("/health", null).optBoolean("key_entry")) {
            throw new Exception(STALE_ENGINE);
        }
    }

    private void stopStaleEngine() throws Exception {
        if (this.startedEngine != null && this.startedEngine.isAlive()) {
            this.startedEngine.destroy();
            this.startedEngine.waitFor(5L, java.util.concurrent.TimeUnit.SECONDS);
        }
        Path pidFile = this.installRoot.resolve("data/runtime.pid");
        try {
            long pid = Long.parseLong(Files.readString(pidFile).trim());
            java.util.Optional<ProcessHandle> handle = ProcessHandle.of(pid);
            // Only a CALM engine (bridge.py) of this user is stopped, never an unrelated process that reused the PID.
            if (handle.isPresent() && handle.get().info().commandLine().orElse("").contains("bridge.py")) {
                handle.get().destroy();
                handle.get().onExit().get(5L, java.util.concurrent.TimeUnit.SECONDS);
            }
        }
        catch (Exception ignored) {
            // no PID file or process already gone
        }
        for (int attempt = 0; attempt < 30; ++attempt) {
            try (Socket socket = new Socket();){
                socket.connect(new InetSocketAddress("127.0.0.1", this.enginePort), 100);
            }
            catch (IOException closed) {
                return;
            }
            Thread.sleep(100L);
        }
        throw new Exception("An old CALM engine is still using port " + this.enginePort + ". Close ZAP, stop it (pkill -f calm/app/engine/bridge.py), run install.py again, then start ZAP.");
    }

    /** One line for a provider's key: where it is kept and its last 4 characters, never the key. */
    static String describeKey(JSONObject st) {
        if (st == null) {
            return "Unknown";
        }
        if (!st.optBoolean("configured")) {
            return "Not set";
        }
        String where = st.optString("source");
        String tail = " (ends …" + st.optString("last4") + ")";
        if ("environment".equals(where)) {
            return "From environment variable " + st.optString("variable") + tail + "; takes precedence";
        }
        if ("session".equals(where)) {
            return "Set for this session only" + tail;
        }
        return "Saved in " + st.optString("stored_in") + tail;
    }

    static String safeMessage(Exception failure) {
        Throwable t = failure.getCause() != null ? failure.getCause() : failure;
        String m = t.getMessage();
        return m == null || m.isBlank() ? t.getClass().getSimpleName() : m;
    }

    static class BridgeError
    extends Exception {
        final String code;

        BridgeError(String code, String text) {
            super(text);
            this.code = code;
        }
    }

    class WidthPanel
    extends JPanel
    implements Scrollable {
        WidthPanel() {
        }

        @Override
        public Dimension getPreferredScrollableViewportSize() {
            return new Dimension(330, 650);
        }

        @Override
        public Dimension getMinimumSize() {
            return new Dimension(220, 100);
        }

        @Override
        public int getScrollableUnitIncrement(Rectangle r, int orientation, int direction) {
            return 20;
        }

        @Override
        public int getScrollableBlockIncrement(Rectangle r, int orientation, int direction) {
            return 160;
        }

        @Override
        public boolean getScrollableTracksViewportWidth() {
            return true;
        }

        @Override
        public boolean getScrollableTracksViewportHeight() {
            return false;
        }
    }
}

