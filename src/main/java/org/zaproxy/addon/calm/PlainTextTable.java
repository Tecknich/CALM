/*
 * Decompiled with CFR 0.152.
 */
package org.zaproxy.addon.calm;

import javax.swing.JTable;
import javax.swing.table.DefaultTableCellRenderer;

final class PlainTextTable {
    PlainTextTable() {
    }

    static void configure(JTable table) {
        DefaultTableCellRenderer renderer = new DefaultTableCellRenderer();
        renderer.putClientProperty("html.disable", Boolean.TRUE);
        table.setDefaultRenderer(Object.class, renderer);
        table.setDefaultRenderer(String.class, renderer);
    }
}

