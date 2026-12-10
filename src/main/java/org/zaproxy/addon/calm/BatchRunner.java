/*
 * Decompiled with CFR 0.152.
 */
package org.zaproxy.addon.calm;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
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

    /**
     * Runs up to {@code threads} findings at once, taken in list order. After the first failure or a stop request no
     * new finding is started; findings already running finish and are reported. Progress callbacks are serialized.
     */
    Summary run(List<T> input, Analyzer<T, R> analyzer, BooleanSupplier stop, Consumer<Item<T, R>> progress, int threads) {
        if (threads <= 1) {
            return this.run(input, analyzer, stop, progress);
        }
        List<T> snapshot = List.copyOf(input);
        AtomicInteger next = new AtomicInteger();
        AtomicInteger completed = new AtomicInteger();
        AtomicBoolean failed = new AtomicBoolean();
        AtomicBoolean cancelled = new AtomicBoolean();
        Object lock = new Object();
        int workers = Math.min(threads, Math.max(1, snapshot.size()));
        ExecutorService pool = Executors.newFixedThreadPool(workers, task -> {
            Thread thread = new Thread(task, "CALM-batch");
            thread.setDaemon(true);
            return thread;
        });
        try {
            List<Future<?>> running = new ArrayList<Future<?>>();
            for (int w = 0; w < workers; ++w) {
                running.add(pool.submit(() -> {
                    while (!failed.get()) {
                        int index;
                        synchronized (lock) {
                            if (failed.get() || next.get() >= snapshot.size()) {
                                return;
                            }
                            if (stop.getAsBoolean()) {
                                cancelled.set(true);
                                return;
                            }
                            index = next.getAndIncrement();
                        }
                        T item = snapshot.get(index);
                        R result;
                        try {
                            result = analyzer.analyze(item);
                        }
                        catch (Exception error) {
                            failed.set(true);
                            synchronized (lock) {
                                progress.accept(new Item<T, R>(item, null, true));
                            }
                            return;
                        }
                        synchronized (lock) {
                            completed.incrementAndGet();
                            progress.accept(new Item<T, R>(item, result, false));
                        }
                    }
                }));
            }
            for (Future<?> future : running) {
                try {
                    future.get();
                }
                catch (InterruptedException error) {
                    Thread.currentThread().interrupt();
                    cancelled.set(true);
                }
                catch (ExecutionException error) {
                    failed.set(true);
                }
            }
        }
        finally {
            pool.shutdown();
        }
        return new Summary(completed.get(), failed.get(), !failed.get() && cancelled.get());
    }

    record Summary(int completed, boolean failed, boolean cancelled) {
    }

    static interface Analyzer<T, R> {
        public R analyze(T var1) throws Exception;
    }

    record Item<T, R>(T input, R result, boolean failed) {
    }
}

