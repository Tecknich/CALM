package org.zaproxy.addon.calm;

import java.awt.Component;
import java.awt.Container;
import javax.swing.JComboBox;
import javax.swing.JComponent;
import javax.swing.JList;
import javax.swing.JTable;
import javax.swing.table.JTableHeader;

/**
 * Keeps Swing from rendering scanned-site text as HTML.
 *
 * <p>Swing renders any label, button, list cell, table cell, tooltip or option-pane message whose
 * text starts with {@code <html>} as HTML. Alert names, URIs, parameters and verdicts come from
 * scanned sites, so a hostile page could spoof what CALM shows or make ZAP fetch remote images.
 * The {@code html.disable} client property turns that off per component; tooltips and plain-string
 * dialog messages do not honour it, so their text is neutralised instead.
 */
final class PlainText {
    static final String HTML_DISABLE = "html.disable";

    private PlainText() {
    }

    /** Disables HTML rendering on one component. */
    static <T extends JComponent> T off(T c) {
        if (c != null) {
            c.putClientProperty(HTML_DISABLE, Boolean.TRUE);
        }
        return c;
    }

    /** Returns text that Swing will not treat as HTML (tooltips, option-pane strings). */
    static String tip(String s) {
        if (s == null) {
            return null;
        }
        String t = s.stripLeading();
        return t.regionMatches(true, 0, "<html", 0, 5) ? " " + s : s;
    }

    /** Disables HTML rendering on a component, its descendants and their cell renderers. */
    static <T extends Component> T tree(T root) {
        walk(root);
        return root;
    }

    /** For a JOptionPane message: walks a component tree or neutralises a string. */
    static Object msg(Object message) {
        if (message instanceof Component) {
            return tree((Component)message);
        }
        if (message instanceof String) {
            return tip((String)message);
        }
        return message;
    }

    private static void walk(Component c) {
        if (c instanceof JComponent) {
            off((JComponent)c);
        }
        if (c instanceof JList) {
            renderer(((JList<?>)c).getCellRenderer());
        } else if (c instanceof JComboBox) {
            renderer(((JComboBox<?>)c).getRenderer());
        } else if (c instanceof JTable) {
            JTable table = (JTable)c;
            for (Class<?> type : new Class<?>[]{Object.class, String.class, Number.class}) {
                renderer(table.getDefaultRenderer(type));
            }
            for (int i = 0; i < table.getColumnModel().getColumnCount(); ++i) {
                renderer(table.getColumnModel().getColumn(i).getCellRenderer());
                renderer(table.getColumnModel().getColumn(i).getHeaderRenderer());
            }
            JTableHeader header = table.getTableHeader();
            if (header != null) {
                renderer(header.getDefaultRenderer());
            }
        }
        if (c instanceof Container) {
            for (Component child : ((Container)c).getComponents()) {
                walk(child);
            }
        }
    }

    private static void renderer(Object r) {
        if (r instanceof Component) {
            walk((Component)r);
        }
    }
}
