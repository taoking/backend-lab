import com.sun.management.HotSpotDiagnosticMXBean;
import com.sun.management.OperatingSystemMXBean;
import java.lang.management.ManagementFactory;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.StringJoiner;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

public final class GcCollectorsLab {
    private static final int WORKERS = 4;
    private static final int PAYLOAD_BYTES = 4096;
    private static final int LONG_SLOTS = 8192;
    private static final int SHORT_SLOTS = 64;
    private static final int KEEP_EVERY = 64;
    private static final int ALLOCS_PER_BATCH = 4096;
    private static final int WARMUP_BATCHES = 128;
    private static final int MEASURED_BATCHES = 256;

    public static void main(String[] args) throws Exception {
        var operatingSystem = ManagementFactory.getPlatformMXBean(OperatingSystemMXBean.class);
        printConfiguration(operatingSystem);
        if (args.length == 1 && args[0].equals("--probe")) {
            return;
        }
        if (args.length != 1) {
            throw new IllegalArgumentException("expected the path to the input seed");
        }

        int seed = Integer.parseInt(Files.readString(Path.of(args[0])).strip());
        System.out.println(("WORKLOAD seed=%d workers=%d payload_bytes=%d long_slots=%d short_slots=%d "
                + "keep_every=%d allocs_per_batch=%d warmup_batches_per_worker=%d measured_batches_per_worker=%d")
                .formatted(seed, WORKERS, PAYLOAD_BYTES, LONG_SLOTS, SHORT_SLOTS, KEEP_EVERY, ALLOCS_PER_BATCH,
                        WARMUP_BATCHES, MEASURED_BATCHES));
        measure(seed, operatingSystem);
    }

    private static void printConfiguration(OperatingSystemMXBean operatingSystem) {
        var vm = ManagementFactory.getPlatformMXBean(HotSpotDiagnosticMXBean.class);
        var runtime = ManagementFactory.getRuntimeMXBean();
        System.out.println("JVM pid=%d started_ms=%d runtime=%s vendor=%s arch=%s processors=%d cpu_ns=%d"
                .formatted(ProcessHandle.current().pid(), runtime.getStartTime(), Runtime.version(),
                        System.getProperty("java.vendor").replace(' ', '_'), System.getProperty("os.arch"),
                        Runtime.getRuntime().availableProcessors(), operatingSystem.getProcessCpuTime()));
        System.out.println("FLAGS"
                + " initial_heap_bytes=" + vm.getVMOption("InitialHeapSize").getValue()
                + " max_heap_bytes=" + vm.getVMOption("MaxHeapSize").getValue()
                + " active_processors=" + vm.getVMOption("ActiveProcessorCount").getValue()
                + " g1=" + vm.getVMOption("UseG1GC").getValue()
                + " parallel=" + vm.getVMOption("UseParallelGC").getValue()
                + " zgc=" + vm.getVMOption("UseZGC").getValue()
                + " zgenerational=" + vm.getVMOption("ZGenerational").getValue());
        if (operatingSystem.getProcessCpuTime() < 0) {
            throw new IllegalStateException("process CPU time is unavailable");
        }
    }

    private static void measure(int seed, OperatingSystemMXBean operatingSystem) throws Exception {
        var warmupDone = new CountDownLatch(WORKERS);
        var measureStart = new CountDownLatch(1);
        var runtime = ManagementFactory.getRuntimeMXBean();
        var workers = new ArrayList<Worker>(WORKERS);
        var futures = new ArrayList<Future<Long>>(WORKERS);
        try (var pool = Executors.newFixedThreadPool(WORKERS)) {
            try {
                for (int id = 0; id < WORKERS; id++) {
                    var worker = new Worker(id, seed);
                    workers.add(worker);
                    futures.add(pool.submit(() -> {
                        try {
                            worker.warmup();
                        } finally {
                            warmupDone.countDown();
                        }
                        measureStart.await();
                        return worker.allocateMeasuredBatches();
                    }));
                }
                if (!warmupDone.await(30, TimeUnit.SECONDS)) {
                    throw new IllegalStateException("warmup timed out");
                }

                // HotSpot and these markers both write to stdout. Emit no batch samples inside this window.
                System.out.println("WINDOW start uptime_ms=" + runtime.getUptime());
                long started = System.nanoTime();
                long cpuBefore = operatingSystem.getProcessCpuTime();
                measureStart.countDown();
                long allocated = 0;
                for (var future : futures) {
                    long remaining = TimeUnit.SECONDS.toNanos(45) - (System.nanoTime() - started);
                    allocated += future.get(remaining, TimeUnit.NANOSECONDS);
                }
                long cpuAfter = operatingSystem.getProcessCpuTime();
                long elapsed = System.nanoTime() - started;
                System.out.println("WINDOW end uptime_ms=" + runtime.getUptime());

                validateAndReport(workers, allocated, elapsed, cpuAfter - cpuBefore);
            } finally {
                pool.shutdownNow();
            }
        }
    }

    private static void validateAndReport(List<Worker> workers, long allocated, long elapsed, long cpu) {
        int batches = WORKERS * MEASURED_BATCHES;
        if (allocated != (long) batches * ALLOCS_PER_BATCH || elapsed <= 0 || cpu <= 0) {
            throw new IllegalStateException("invalid measurement");
        }
        long checksum = 1;
        for (var worker : workers) {
            checksum = checksum * 31 + worker.verify();
        }

        System.out.println("TOTAL arrays=%d payload_bytes=%d batches=%d checksum=%016x wall_ns=%d cpu_ns=%d"
                .formatted(allocated, allocated * PAYLOAD_BYTES, batches, checksum, elapsed, cpu));
        for (var worker : workers) {
            var durations = new StringJoiner(",");
            for (long time : worker.batchNanos) {
                durations.add(Long.toString(time));
            }
            System.out.println("BATCH_NS worker=" + worker.id + " samples=" + durations);
        }
    }

    private static final class Worker {
        private final int id;
        private final int seed;
        private final byte[][] longLived = new byte[LONG_SLOTS][];
        private final byte[][] shortLived = new byte[SHORT_SLOTS][];
        private final long[] batchNanos = new long[MEASURED_BATCHES];
        private int allocations;
        private int longWrites;
        private int shortWrites;

        private Worker(int id, int seed) {
            this.id = id;
            this.seed = seed;
        }

        private void warmup() {
            for (int slot = 0; slot < LONG_SLOTS; slot++) {
                longLived[slot] = payload(-slot - 1);
            }
            for (int batch = 0; batch < WARMUP_BATCHES; batch++) {
                allocateBatch();
            }
        }

        private long allocateMeasuredBatches() {
            int before = allocations;
            for (int batch = 0; batch < MEASURED_BATCHES; batch++) {
                long start = System.nanoTime();
                allocateBatch();
                batchNanos[batch] = System.nanoTime() - start;
            }
            return allocations - before;
        }

        private void allocateBatch() {
            for (int index = 0; index < ALLOCS_PER_BATCH; index++) {
                byte[] array = payload(++allocations);
                if (allocations % KEEP_EVERY == 0) {
                    longLived[longWrites++ % LONG_SLOTS] = array;
                } else {
                    shortLived[shortWrites++ % SHORT_SLOTS] = array;
                }
            }
        }

        private byte[] payload(int sequence) {
            byte[] array = new byte[PAYLOAD_BYTES];
            int token = token(sequence);
            array[0] = (byte) token;
            array[array.length - 1] = (byte) (token >>> 8);
            return array;
        }

        private int token(int sequence) {
            return seed * 31 + id * 997 + sequence * 17;
        }

        private long verify() {
            int expected = (WARMUP_BATCHES + MEASURED_BATCHES) * ALLOCS_PER_BATCH;
            if (allocations != expected || longWrites != expected / KEEP_EVERY
                    || shortWrites != expected - longWrites) {
                throw new IllegalStateException("invalid allocation counts for worker " + id);
            }
            int firstLongWrite = longWrites - LONG_SLOTS + 1;
            long checksum = 1;
            for (int write = firstLongWrite; write <= longWrites; write++) {
                int sequence = write * KEEP_EVERY;
                checksum = checksum * 31 + verifyPayload(longLived[(write - 1) % LONG_SLOTS], sequence);
            }
            int firstShortWrite = shortWrites - SHORT_SLOTS + 1;
            for (int write = firstShortWrite; write <= shortWrites; write++) {
                // There are KEEP_EVERY - 1 short-lived writes followed by each long-lived write.
                int sequence = write + (write - 1) / (KEEP_EVERY - 1);
                checksum = checksum * 31 + verifyPayload(shortLived[(write - 1) % SHORT_SLOTS], sequence);
            }
            System.out.println(("WORKER id=%d warmup_arrays=%d measured_arrays=%d measured_long_writes=%d "
                    + "retained_arrays=%d checksum=%016x")
                    .formatted(id, WARMUP_BATCHES * ALLOCS_PER_BATCH, MEASURED_BATCHES * ALLOCS_PER_BATCH,
                            MEASURED_BATCHES * ALLOCS_PER_BATCH / KEEP_EVERY, LONG_SLOTS + SHORT_SLOTS, checksum));
            return checksum;
        }

        private int verifyPayload(byte[] array, int sequence) {
            int observed = Byte.toUnsignedInt(array[0]) | (Byte.toUnsignedInt(array[array.length - 1]) << 8);
            if (array.length != PAYLOAD_BYTES || observed != (token(sequence) & 0xffff)) {
                throw new IllegalStateException("payload verification failed for worker " + id);
            }
            return observed;
        }
    }
}
