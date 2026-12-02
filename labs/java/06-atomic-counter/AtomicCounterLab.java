import java.lang.management.ManagementFactory;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.atomic.AtomicInteger;

public final class AtomicCounterLab {
    private interface Counter {
        void increment();
        int value();
    }

    private static final class VolatileCounter implements Counter {
        private volatile int count;

        @Override
        public void increment() {
            count++;
        }

        @Override
        public int value() {
            return count;
        }
    }

    private static final class AtomicCounter implements Counter {
        private final AtomicInteger count = new AtomicInteger();

        @Override
        public void increment() {
            count.incrementAndGet();
        }

        @Override
        public int value() {
            return count.get();
        }
    }

    public static void main(String[] args) throws Exception {
        if (args.length == 1 && args[0].equals("--check")) {
            for (Counter counter : new Counter[] {new VolatileCounter(), new AtomicCounter()}) {
                counter.increment();
                if (counter.value() != 1) {
                    throw new IllegalStateException("Single-thread increment failed");
                }
            }
            System.out.printf("ready pid=%d single_thread_check=passed%n", ProcessHandle.current().pid());
            return;
        }

        if (args.length != 2) {
            throw new IllegalArgumentException("Expected <volatile|atomic> <seed-file>");
        }
        String mode = args[0];
        Counter counter = switch (mode) {
            case "volatile" -> new VolatileCounter();
            case "atomic" -> new AtomicCounter();
            default -> throw new IllegalArgumentException("Unknown counter mode: " + mode);
        };

        String[] seed = Files.readString(Path.of(args[1])).strip().split("\\s+");
        if (seed.length != 2) {
            throw new IllegalArgumentException("Seed must contain workers and updates per worker");
        }
        int workers = Integer.parseInt(seed[0]);
        int updates = Integer.parseInt(seed[1]);
        if (workers < 1 || updates < 1) {
            throw new IllegalArgumentException("Workers and updates must be positive");
        }
        int expected = Math.multiplyExact(workers, updates);
        var runtime = ManagementFactory.getRuntimeMXBean();
        System.out.printf("mode=%s pid=%d started_ms=%d workers=%d updates_per_worker=%d initial=%d%n",
                mode, runtime.getPid(), runtime.getStartTime(), workers, updates, counter.value());
        System.out.println("jvm_args=" + runtime.getInputArguments());

        var ready = new CountDownLatch(workers);
        var start = new CountDownLatch(1);
        var threads = new Thread[workers];
        var completed = new int[workers];

        try {
            for (int i = 0; i < workers; i++) {
                int worker = i;
                threads[i] = Thread.ofPlatform().name("counter-" + (i + 1)).start(() -> {
                    int done = 0;
                    ready.countDown();
                    try {
                        start.await();
                        for (; done < updates; done++) {
                            counter.increment();
                        }
                    } catch (InterruptedException interrupted) {
                        Thread.currentThread().interrupt();
                    } finally {
                        // 每个线程只在循环结束后写自己的槽位。
                        completed[worker] = done;
                    }
                });
            }
            ready.await();
        } finally {
            start.countDown();
        }

        int total = 0;
        for (int i = 0; i < workers; i++) {
            threads[i].join();
            System.out.printf("worker=%d completed=%d%n", i + 1, completed[i]);
            total += completed[i];
        }

        int last = counter.value();
        System.out.printf("expected=%d completed=%d final=%d lost=%d%n", expected, total, last, total - last);
        if (total != expected || last < 1 || last > total || (mode.equals("atomic") && last != total)) {
            throw new IllegalStateException("Unexpected update or counter total in " + mode);
        }
    }
}
