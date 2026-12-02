import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.Objects;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

public final class ThreadLocalCleanupLab {
    private static final ThreadLocal<String> REQUEST_CONTEXT = new ThreadLocal<>();
    private static final String A_FAILURE = "request-a-failed";
    private static final long TIMEOUT_SECONDS = 5;
    private static final long PID = ProcessHandle.current().pid();

    public static void main(String[] args) throws Exception {
        String runtime = Runtime.version().toString();
        String vendor = System.getProperty("java.vendor");
        if (!runtime.equals("21.0.10+7-LTS") || !vendor.equals("Eclipse Adoptium")) {
            throw new IllegalStateException("需要 Temurin 21.0.10+7-LTS，实际为 " + vendor + " " + runtime);
        }
        if (args.length == 1 && args[0].equals("--check")) {
            log("READY", "runtime=%s vendor=%s", runtime, vendor);
            return;
        }
        if (args.length != 2) {
            throw new IllegalArgumentException("用法：ThreadLocalCleanupLab {baseline|cleanup} <seed>");
        }
        boolean removeInA = switch (args[0]) {
            case "baseline" -> false;
            case "cleanup" -> true;
            default -> throw new IllegalArgumentException("未知分组 " + args[0]);
        };
        String requestId = Files.readString(Path.of(args[1])).strip();
        if (requestId.isEmpty()) {
            throw new IllegalArgumentException("请求标识不能为空");
        }

        log("START", "group=%s workers=1 request_a=%s timeout_seconds=%d", args[0], requestId, TIMEOUT_SECONDS);
        ExecutorService executor = Executors.newSingleThreadExecutor(Thread.ofPlatform().name("java07-worker").factory());
        AtomicReference<Thread> workerA = new AtomicReference<>();
        AtomicReference<Thread> workerB = new AtomicReference<>();
        try {
            log("A_SUBMIT", "task=A");
            Future<?> a = executor.submit(() -> {
                Thread worker = Thread.currentThread();
                workerA.set(worker);
                REQUEST_CONTEXT.set(requestId);
                try {
                    log("A_SET", "thread_id=%d value=%s", worker.threadId(), requestId);
                    throw new IllegalStateException(A_FAILURE);
                } finally {
                    if (removeInA) {
                        REQUEST_CONTEXT.remove();
                    }
                    log("A_FINALLY", "thread_id=%d removed=%b", worker.threadId(), removeInA);
                }
            });
            requireFailure(a);

            log("B_SUBMIT", "task=B");
            Future<String> b = executor.submit(() -> {
                Thread worker = Thread.currentThread();
                workerB.set(worker);
                try {
                    String value = REQUEST_CONTEXT.get();
                    log("B_FIRST_GET", "thread_id=%d value=%s", worker.threadId(), value);
                    return value;
                } finally {
                    // 两组都在读完后清理，避免这一步影响 B 的首次读取。
                    REQUEST_CONTEXT.remove();
                    log("B_FINALLY", "thread_id=%d removed=true", worker.threadId());
                }
            });
            String observed = b.get(TIMEOUT_SECONDS, TimeUnit.SECONDS);
            boolean sameWorker = workerA.get() == workerB.get();
            log("B_FUTURE", "state=%s same_worker=%b", b.state(), sameWorker);
            String expected = removeInA ? null : requestId;
            if (!sameWorker || b.state() != Future.State.SUCCESS || !Objects.equals(observed, expected)) {
                throw new AssertionError("B 复用或读值与设计不符，预期读值 " + expected);
            }
        } finally {
            stop(executor, workerA, workerB);
        }
        log("PASS", "group=%s", args[0]);
    }

    private static void requireFailure(Future<?> a) throws Exception {
        try {
            a.get(TIMEOUT_SECONDS, TimeUnit.SECONDS);
        } catch (ExecutionException failure) {
            Throwable cause = failure.getCause();
            log("A_FUTURE", "state=%s cause=%s message=%s", a.state(), cause.getClass().getName(), cause.getMessage());
            if (a.state() != Future.State.FAILED || cause.getClass() != IllegalStateException.class
                    || !A_FAILURE.equals(cause.getMessage())) {
                throw failure;
            }
            return;
        }
        throw new AssertionError("A 应当异常完成");
    }

    private static void stop(ExecutorService executor, AtomicReference<Thread> workerA,
                             AtomicReference<Thread> workerB) throws InterruptedException {
        executor.shutdown();
        boolean terminated;
        try {
            terminated = executor.awaitTermination(TIMEOUT_SECONDS, TimeUnit.SECONDS);
            if (!terminated) {
                executor.shutdownNow();
                terminated = executor.awaitTermination(TIMEOUT_SECONDS, TimeUnit.SECONDS);
                log("FORCED_SHUTDOWN", "terminated=%b", terminated);
            }
        } catch (InterruptedException interrupted) {
            executor.shutdownNow();
            throw interrupted;
        }
        log("EXECUTOR_STOP", "terminated=%b", terminated);
        if (!terminated) {
            throw new IllegalStateException("执行器未退出");
        }

        // 执行器进入终止状态后，再确认参与实验的平台线程已退出。
        Thread a = workerA.get();
        Thread b = workerB.get();
        joinWorker(a);
        if (b != a) {
            joinWorker(b);
        }
    }

    private static void joinWorker(Thread worker) throws InterruptedException {
        if (worker != null) {
            boolean exited = worker.join(Duration.ofSeconds(TIMEOUT_SECONDS));
            log("WORKER_EXIT", "thread_id=%d joined=%b alive=%b", worker.threadId(), exited, worker.isAlive());
            if (!exited) {
                throw new IllegalStateException("工作线程未退出");
            }
        }
    }

    private static void log(String phase, String details, Object... values) {
        System.out.printf("pid=%d phase=%s %s%n", PID, phase, details.formatted(values));
    }
}
