import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

import jdk.jfr.Recording;
import jdk.jfr.consumer.RecordingFile;

public final class PinningProbe {
    private static final String EVENT = "jdk.VirtualThreadPinned";
    private static final int TASKS = 8;
    private static final int SLEEP_MS = 150;
    private static final int THRESHOLD_MS = 20;

    public static void main(String[] args) throws Exception {
        Locale.setDefault(Locale.ROOT);
        boolean holdMonitor = switch (args[0]) {
            case "baseline" -> false;
            case "monitor" -> true;
            default -> throw new IllegalArgumentException("unknown pinning mode: " + args[0]);
        };
        Path evidence = Path.of(args[1]);
        VirtualThreadIo.printJvm("pinning-" + args[0]);
        long elapsed;
        try (var recording = new Recording()) {
            recording.enable(EVENT).withThreshold(Duration.ofMillis(THRESHOLD_MS)).withStackTrace();
            recording.start();
            elapsed = runTasks(holdMonitor);
            recording.stop();
            recording.dump(evidence);
        }

        int total = 0;
        int matched = 0;
        try (var recording = new RecordingFile(evidence)) {
            while (recording.hasMoreEvents()) {
                var event = recording.readEvent();
                if (!event.getEventType().getName().equals(EVENT)) {
                    continue;
                }
                total++;
                if (event.getStackTrace() == null) {
                    throw new IllegalStateException("pinning event missing configured stack trace");
                }
                var frames = event.getStackTrace().getFrames();
                boolean fromProbe = frames.stream().anyMatch(frame ->
                        frame.getMethod().getType().getName().equals(PinningProbe.class.getName()));
                if (fromProbe) {
                    matched++;
                }
                System.out.printf("JFR event=%s thread=%s duration_ns=%d experiment_stack=%b%n",
                        EVENT, event.getThread().getJavaName(), event.getDuration().toNanos(), fromProbe);
                for (var frame : frames) {
                    var method = frame.getMethod();
                    System.out.printf("  %s.%s:%d%n", method.getType().getName(),
                            method.getName(), frame.getLineNumber());
                }
            }
        }
        System.out.printf("PINNING mode=%s tasks=%d complete=%d sleep_ms=%d threshold_ms=%d "
                        + "elapsed_ns=%d event_count=%d experiment_events=%d%n",
                args[0], TASKS, TASKS, SLEEP_MS, THRESHOLD_MS, elapsed, total, matched);
    }

    private static long runTasks(boolean holdMonitor) throws Exception {
        var ready = new CountDownLatch(TASKS);
        var release = new CountDownLatch(1);
        var factory = Thread.ofVirtual().name("pinning-worker-", 0).factory();
        List<Future<Void>> tasks = new ArrayList<>();
        try (var threads = Executors.newThreadPerTaskExecutor(factory)) {
            try {
                for (int index = 0; index < TASKS; index++) {
                    Object ownMonitor = new Object();
                    tasks.add(threads.submit(() -> {
                        ready.countDown();
                        release.await();
                        if (holdMonitor) {
                            synchronized (ownMonitor) {
                                Thread.sleep(SLEEP_MS);
                            }
                        } else {
                            Thread.sleep(SLEEP_MS);
                        }
                        return null;
                    }));
                }
                if (!ready.await(5, TimeUnit.SECONDS)) {
                    throw new TimeoutException("pinning tasks did not become ready");
                }
                long start = System.nanoTime();
                long deadline = start + TimeUnit.SECONDS.toNanos(5);
                release.countDown();
                for (Future<Void> task : tasks) {
                    task.get(deadline - System.nanoTime(), TimeUnit.NANOSECONDS);
                }
                return System.nanoTime() - start;
            } finally {
                release.countDown();
            }
        }
    }
}
