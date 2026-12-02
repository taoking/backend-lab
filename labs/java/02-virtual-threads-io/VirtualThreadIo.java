import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.lang.management.ManagementFactory;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.ThreadFactory;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.concurrent.atomic.AtomicInteger;

public final class VirtualThreadIo {
    private static final int WORKERS = 32;
    private static final int BACKLOG = 256;
    private static final int SERVICE_MS = 100;
    private static final int CONNECT_MS = 2_000;
    private static final int READ_MS = 3_000;
    private static final int ARM_SECONDS = 20;
    private static final int SAMPLE_MS = 20;
    private static final int REPLY = 'A';
    private static final long PID = ProcessHandle.current().pid();

    public static void main(String[] args) throws Exception {
        Locale.setDefault(Locale.ROOT);
        printJvm(args[0]);
        var address = new InetSocketAddress("127.0.0.1", Integer.parseInt(args[1]));
        switch (args[0]) {
            case "server" -> serve(address);
            case "probe" -> System.out.printf("READY response=%c elapsed_ns=%d%n", REPLY, request(address));
            case "reset" -> System.out.println("RESET " + stats(address, 'Z'));
            case "client" -> runClient(address, args[2], Integer.parseInt(args[3]), Integer.parseInt(args[4]));
            default -> throw new IllegalArgumentException("unknown mode: " + args[0]);
        }
    }

    static void printJvm(String role) {
        var runtime = ManagementFactory.getRuntimeMXBean();
        System.out.printf("JVM role=%s pid=%d start_ms=%d version=%s vendor=%s os=%s arch=%s flags=%s%n",
                role, PID, runtime.getStartTime(), Runtime.version(), System.getProperty("java.vendor"),
                System.getProperty("os.name"), System.getProperty("os.arch"), runtime.getInputArguments());
    }

    private static void serve(InetSocketAddress address) throws IOException {
        var counters = new Counters();
        var pool = new ThreadPoolExecutor(WORKERS, WORKERS, 0, TimeUnit.SECONDS,
                new ArrayBlockingQueue<>(BACKLOG));
        pool.prestartAllCoreThreads();
        try (var listener = new ServerSocket()) {
            listener.setReuseAddress(true);
            listener.bind(address, BACKLOG);
            System.out.printf("LISTEN address=%s workers=%d backlog=%d service_ms=%d%n",
                    address, WORKERS, BACKLOG, SERVICE_MS);
            while (true) {
                Socket client = listener.accept();
                try {
                    client.setSoTimeout(READ_MS);
                    int command = client.getInputStream().read();
                    if (command == 'R') {
                        counters.accepted.incrementAndGet();
                        pool.execute(() -> handleRequest(client, counters));
                        continue;
                    }
                    if (command == 'S' || command == 'Z') {
                        var reply = new DataOutputStream(client.getOutputStream());
                        reply.writeInt(counters.accepted.get());
                        reply.writeInt(counters.completed.get());
                        reply.writeInt(counters.errors.get());
                        reply.writeInt(counters.peak.get());
                        reply.writeInt(counters.active.get());
                        if (command == 'Z' && counters.idle()) {
                            counters.clear();
                        }
                    }
                    client.close();
                } catch (IOException | RuntimeException failure) {
                    client.close();
                    System.err.println("server connection error: " + failure);
                }
            }
        } finally {
            pool.shutdownNow();
        }
    }

    private static void handleRequest(Socket client, Counters counters) {
        counters.peak.accumulateAndGet(counters.active.incrementAndGet(), Math::max);
        try (client) {
            Thread.sleep(SERVICE_MS);
            client.getOutputStream().write(REPLY);
            counters.completed.incrementAndGet();
        } catch (IOException | InterruptedException failure) {
            counters.errors.incrementAndGet();
            System.err.println("server request error: " + failure);
            if (failure instanceof InterruptedException) {
                Thread.currentThread().interrupt();
            }
        } finally {
            counters.active.decrementAndGet();
        }
    }

    private static final class Counters {
        final AtomicInteger accepted = new AtomicInteger();
        final AtomicInteger completed = new AtomicInteger();
        final AtomicInteger errors = new AtomicInteger();
        final AtomicInteger active = new AtomicInteger();
        final AtomicInteger peak = new AtomicInteger();

        boolean idle() {
            return active.get() == 0 && accepted.get() == completed.get() + errors.get();
        }

        void clear() {
            accepted.set(0);
            completed.set(0);
            errors.set(0);
            peak.set(0);
        }
    }

    private static Socket connect(InetSocketAddress address, int command) throws IOException {
        var socket = new Socket();
        try {
            socket.connect(address, CONNECT_MS);
            socket.setSoTimeout(READ_MS);
            socket.getOutputStream().write(command);
            return socket;
        } catch (IOException failure) {
            socket.close();
            throw failure;
        }
    }

    private static long request(InetSocketAddress address) throws IOException {
        long start = System.nanoTime();
        try (Socket socket = connect(address, 'R')) {
            if (socket.getInputStream().read() != REPLY) {
                throw new IOException("invalid downstream reply");
            }
            return System.nanoTime() - start;
        }
    }

    private record ServerStats(int accepted, int completed, int errors, int peak, int active) {
        boolean idle() {
            return active == 0 && accepted == completed + errors;
        }

        void verify(int requests) {
            if (!idle() || accepted != requests || completed != requests || errors != 0
                    || peak < 1 || peak > WORKERS || peak > requests) {
                throw new IllegalStateException("unexpected downstream counters: " + this);
            }
        }
    }

    private static ServerStats stats(InetSocketAddress address, int command) throws IOException {
        try (Socket socket = connect(address, command)) {
            var response = new DataInputStream(socket.getInputStream());
            return new ServerStats(response.readInt(), response.readInt(), response.readInt(),
                    response.readInt(), response.readInt());
        }
    }

    private static ServerStats awaitIdle(InetSocketAddress address) throws IOException, InterruptedException {
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(2);
        do {
            ServerStats current = stats(address, 'S');
            if (current.idle()) {
                return current;
            }
            Thread.sleep(10);
        } while (System.nanoTime() < deadline);
        throw new IllegalStateException("downstream still busy");
    }

    private static void runClient(InetSocketAddress address, String mode, int concurrency, int waves)
            throws Exception {
        ThreadFactory factory = switch (mode) {
            case "platform" -> Thread.ofPlatform().name("request-", 0).factory();
            case "virtual" -> Thread.ofVirtual().name("request-", 0).factory();
            default -> throw new IllegalArgumentException("unknown thread mode: " + mode);
        };
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(ARM_SECONDS);
        awaitIdle(address);
        stats(address, 'Z');
        var warmup = runWave(address, factory, concurrency, 0, deadline);
        var warmupStats = awaitIdle(address);
        System.out.println("DOWNSTREAM phase=warmup " + warmupStats);
        warmupStats.verify(concurrency);
        warmup.verify(concurrency);
        stats(address, 'Z');

        // 在预热后采空闲基线，使两个客户端都已初始化各自的运行时。
        int baseline = osThreads();
        System.out.printf("OS_BASELINE pid=%d count=%d%n", PID, baseline);
        List<Long> latencies = new ArrayList<>();
        long totalNs = 0;
        int peak = 0;
        for (int wave = 1; wave <= waves; wave++) {
            WaveResult measured = runWave(address, factory, concurrency, wave, deadline);
            measured.verify(concurrency);
            totalNs += measured.elapsedNs();
            latencies.addAll(measured.latencies());
            peak = Math.max(peak, measured.osPeak());
        }
        var measuredStats = awaitIdle(address);
        System.out.println("DOWNSTREAM phase=formal " + measuredStats);
        measuredStats.verify(concurrency * waves);
        latencies.sort(Long::compareTo);
        int p99Index = (99 * latencies.size() + 99) / 100 - 1;
        System.out.printf("ARM mode=%s concurrency=%d waves=%d complete=%d errors=0 interval_ns=%d "
                        + "throughput_req_s=%.3f p99_ns=%d os_baseline=%d os_peak_sample=%d%n",
                mode, concurrency, waves, latencies.size(), totalNs, latencies.size() * 1e9 / totalNs,
                latencies.get(p99Index), baseline, peak);
    }

    private record WaveResult(List<Long> latencies, long elapsedNs, int osPeak) {
        void verify(int concurrency) {
            if (latencies.size() != concurrency) {
                throw new IllegalStateException("request errors invalidate this wave");
            }
        }
    }

    private static WaveResult runWave(InetSocketAddress address, ThreadFactory factory, int count,
            int wave, long deadline) throws Exception {
        var ready = new CountDownLatch(count);
        var release = new CountDownLatch(1);
        var finished = new CountDownLatch(count);
        List<Future<Long>> requests = new ArrayList<>();
        try (var threads = Executors.newThreadPerTaskExecutor(factory)) {
            try {
                for (int index = 0; index < count; index++) {
                    requests.add(threads.submit(() -> {
                        ready.countDown();
                        try {
                            release.await();
                            return request(address);
                        } finally {
                            finished.countDown();
                        }
                    }));
                }
                if (!ready.await(deadline - System.nanoTime(), TimeUnit.NANOSECONDS)) {
                    throw new TimeoutException("client tasks did not become ready");
                }
                var sampler = wave == 0 ? null : new ThreadSampler(wave, finished);
                long start = System.nanoTime();
                release.countDown();
                if (sampler != null) {
                    sampler.start(start);
                }
                if (!finished.await(deadline - System.nanoTime(), TimeUnit.NANOSECONDS)) {
                    throw new TimeoutException("whole client arm deadline exceeded");
                }
                long elapsed = System.nanoTime() - start;
                List<Long> latencies = new ArrayList<>();
                for (Future<Long> future : requests) {
                    try {
                        latencies.add(future.get());
                    } catch (ExecutionException failure) {
                        System.err.println("client request error: " + failure.getCause());
                    }
                }
                int osPeak = sampler == null ? 0 : sampler.report();
                System.out.printf("WAVE wave=%d planned=%d complete=%d errors=%d interval_ns=%d%n",
                        wave, count, latencies.size(), count - latencies.size(), elapsed);
                if (wave > 0) {
                    System.out.println("LATENCY_NS wave=" + wave + " values=" + latencies);
                }
                return new WaveResult(latencies, elapsed, osPeak);
            } finally {
                release.countDown();
            }
        }
    }

    private record ThreadSample(long elapsedUs, int count) {}

    private static final class ThreadSampler {
        private final int wave;
        private final CountDownLatch finished;
        private final List<ThreadSample> samples = new ArrayList<>();
        private final Thread sampler;
        private long start;
        private Exception error;

        ThreadSampler(int wave, CountDownLatch finished) {
            this.wave = wave;
            this.finished = finished;
            sampler = Thread.ofPlatform().daemon().name("os-thread-sampler").unstarted(this::collect);
        }

        void start(long waveStart) {
            start = waveStart;
            sampler.start();
        }

        private void collect() {
            try {
                while (finished.getCount() > 0) {
                    long observed = System.nanoTime();
                    int threads = osThreads();
                    if (finished.getCount() == 0) {
                        break;
                    }
                    samples.add(new ThreadSample(TimeUnit.NANOSECONDS.toMicros(observed - start), threads));
                    finished.await(SAMPLE_MS, TimeUnit.MILLISECONDS);
                }
            } catch (IOException | InterruptedException failure) {
                error = failure;
            }
        }

        int report() throws InterruptedException {
            if (!sampler.join(java.time.Duration.ofSeconds(2))) {
                throw new IllegalStateException("thread sampler did not stop");
            }
            for (ThreadSample sample : samples) {
                System.out.printf("OS_SAMPLE wave=%d pid=%d elapsed_us=%d count=%d%n",
                        wave, PID, sample.elapsedUs(), sample.count());
            }
            if (error != null || samples.isEmpty()) {
                throw new IllegalStateException("no valid in-flight operating-system thread samples", error);
            }
            return samples.stream().mapToInt(ThreadSample::count).max().orElseThrow();
        }
    }

    private static int osThreads() throws IOException, InterruptedException {
        // macOS ps -M 输出每个线程一行。追加 pid 列后，所有目标行以同一 PID 结尾。
        var ps = new ProcessBuilder("/bin/ps", "-M", "-o", "pid=", "-p", Long.toString(PID))
                .redirectErrorStream(true).start();
        String output = new String(ps.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
        String pidSuffix = " " + PID;
        long count = output.lines().filter(line -> line.stripTrailing().endsWith(pidSuffix)).count();
        if (ps.waitFor() != 0 || count == 0) {
            throw new IOException("ps could not sample pid " + PID + ": " + output);
        }
        return Math.toIntExact(count);
    }
}
