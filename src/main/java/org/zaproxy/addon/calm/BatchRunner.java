/*
 * Decompiled with CFR 0.152.
 */
package org.zaproxy.addon.calm;

import java.util.List;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;

final class BatchRunner<T, R> {
    BatchRunner() {
    }

    Summary run(List<T> input, Analyzer<T, R> analyzer, BooleanSupplier stop, Consumer<Item<T, R>> progress) {
        List<T> snapshot = List.copyOf(input);
        int completed = 0;
        for (T item : snapshot) {
            R result;
            if (stop.getAsBoolean()) {
                return new Summary(completed, false, true);
            }
            try {
                result = analyzer.analyze(item);
            }
            catch (Exception error) {
                progress.accept(new Item<T, R>(item, null, true));
                return new Summary(completed, true, false);
            }
            ++completed;
            progress.accept(new Item<T, R>(item, result, false));
        }
        return new Summary(completed, false, false);
    }

    record Summary(int completed, boolean failed, boolean cancelled) {
    }

    static interface Analyzer<T, R> {
        public R analyze(T var1) throws Exception;
    }

    record Item<T, R>(T input, R result, boolean failed) {
    }
}

