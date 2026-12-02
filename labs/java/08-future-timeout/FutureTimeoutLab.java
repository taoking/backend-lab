import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.List;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionException;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Future;
import java.util.concurrent.FutureTask;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeoutException;

import static java.util.concurrent.TimeUnit.MILLISECONDS;
import static java.util.concurrent.TimeUnit.NANOSECONDS;
import static java.util.concurrent.TimeUnit.SECONDS;

public final class FutureTimeoutLab {
    private static final long GET_SECONDS = 2;
    private static final long TIMEOUT_MILLIS = 200;
    private static final long WAIT_SECONDS = 5;
    private static final long RELEASE_SECONDS = 10;
    private static final long PID = ProcessHandle.current().pid();
    private static final long START_NANOS = System.nanoTime();
    private static int sequence;

    public static void main(String[] args) throws Exception {
        String runtime = Runtime.version().toString();
        String vendor = System.getProperty("java.vendor");
        require(runtime.equals("21.0.10+7-LTS") && vendor.equals("Eclipse Adoptium"),
                "需要 Temurin 21.0.10+7-LTS，实际为 " + vendor + " " + runtime);
        if (args.length == 1 && args[0].equals("--check")) {
            log("READY", "runtime=%s vendor=%s", runtime, vendor);
            return;
        }
        if (args.length != 2) {
            throw new IllegalArgumentException("用法：FutureTimeoutLab {baseline|timeout} <seed>");
        }
        boolean timed = switch (args[0]) {
            case "baseline" -> false;
            case "timeout" -> true;
            default -> throw new IllegalArgumentException("未知分组 " + args[0]);
        };
        List<String> inputs = Files.readAllLines(Path.of(args[1]));
        require(inputs.size() == 2 && inputs.stream().noneMatch(String::isBlank),
                "需要两条非空任务输入");
        log("START", "group=%s workers=1 queue_capacity=1 input_a=%s input_b=%s get_seconds=%d release_seconds=%d",
                args[0], inputs.getFirst(), inputs.getLast(), GET_SECONDS, RELEASE_SECONDS);
        run(timed, inputs.getFirst(), inputs.getLast());
        log("PASS", "group=%s", args[0]);
    }

    private static void run(boolean timed, String inputA, String inputB) throws Exception {
        var pool = new ThreadPoolExecutor(1, 1, 0, SECONDS, new ArrayBlockingQueue<>(1),
                Thread.ofPlatform().name("java08-worker").factory());
        var taskA = new TaskA(inputA);
        var bStarted = new CountDownLatch(1);
        var b = new FutureTask<>(() -> {
            Thread worker = Thread.currentThread();
            bStarted.countDown();
            log("B_START", "worker=%d input=%s", worker.threadId(), inputB);
            return worker;
        });
        try {
            log("A_SUBMIT", "task=A");
            CompletableFuture<String> a = CompletableFuture.supplyAsync(taskA::run, pool);
            require(taskA.started.await(WAIT_SECONDS, SECONDS), "A 未在上界内启动");

            log("B_SUBMIT", "task=B");
            pool.execute(b);
            requireQueued("B_QUEUED", pool, taskA, b, bStarted);

            if (timed) {
                log("ARM_TIMEOUT", "millis=%d", TIMEOUT_MILLIS);
                require(a.orTimeout(TIMEOUT_MILLIS, MILLISECONDS) == a, "orTimeout 应返回原 Future");
            }
            observeGet(a, timed);
            requireQueued("BEFORE_RELEASE", pool, taskA, b, bStarted);

            log("RELEASE_A", "task=A");
            taskA.release.countDown();
            Thread workerB = b.get(WAIT_SECONDS, SECONDS);
            boolean sameWorker = taskA.worker == workerB;
            log("B_COMPLETE", "future=%s worker=%d same_worker=%b", b.state(), workerB.threadId(), sameWorker);
            require(sameWorker && b.state() == Future.State.SUCCESS
                            && taskA.state == TaskState.RETURNED && !taskA.interruptedAtExit,
                    "两项任务应在同一工作线程正常结束");

            if (timed) {
                Throwable cause = a.exceptionNow();
                log("A_FUTURE_FINAL", "state=%s cause=%s", a.state(), cause.getClass().getName());
                require(cause.getClass() == TimeoutException.class, "A 的 Future 应保留超时异常");
            } else {
                String value = a.resultNow();
                log("A_FUTURE_FINAL", "state=%s result=%s", a.state(), value);
                require(inputA.equals(value), "A 的 Future 应返回原输入");
            }
        } finally {
            taskA.release.countDown();
            stop(pool, taskA);
        }
    }

    private static void observeGet(CompletableFuture<String> a, boolean timed) throws Exception {
        log("GET_START", "seconds=%d", GET_SECONDS);
        try {
            String value = a.get(GET_SECONDS, SECONDS);
            throw new AssertionError("放行前 get 意外返回结果 " + value);
        } catch (TimeoutException failure) {
            log("GET_END", "thrown=%s future=%s done=%b cancelled=%b",
                    failure.getClass().getName(), a.state(), a.isDone(), a.isCancelled());
            require(!timed && a.state() == Future.State.RUNNING, "只有基线组应发生调用方等待超时");
        } catch (ExecutionException failure) {
            Throwable cause = failure.getCause();
            log("GET_END", "thrown=%s cause=%s future=%s done=%b cancelled=%b",
                    failure.getClass().getName(), cause.getClass().getName(), a.state(), a.isDone(), a.isCancelled());
            require(timed && cause.getClass() == TimeoutException.class && a.state() == Future.State.FAILED,
                    "对照组应读到 Future 中的超时异常");
        }
    }

    private static void requireQueued(String phase, ThreadPoolExecutor pool, TaskA a,
                                      FutureTask<Thread> b, CountDownLatch bStarted) {
        // B 是直接放进线程池的 FutureTask，可以按对象核对队列中这一项。
        boolean queued = pool.getQueue().contains(b);
        int queueSize = pool.getQueue().size();
        boolean started = bStarted.getCount() == 0;
        boolean released = a.release.getCount() == 0;
        boolean interrupted = a.worker.isInterrupted();
        log(phase, "b_queued=%b queue_size=%d b_started=%b a_state=%s a_worker=%d thread_state=%s "
                        + "a_interrupted=%b a_released=%b", queued, queueSize, started, a.state, a.worker.threadId(),
                a.worker.getState(), interrupted, released);
        require(queued && queueSize == 1 && !started && a.state == TaskState.RUNNING && !interrupted && !released,
                "A 应占用唯一的工作线程，且 B 仍在队列中");
    }

    private static void stop(ThreadPoolExecutor pool, TaskA taskA) throws InterruptedException {
        pool.shutdown();
        boolean terminated;
        try {
            terminated = pool.awaitTermination(WAIT_SECONDS, SECONDS);
            if (!terminated) {
                pool.shutdownNow();
                terminated = pool.awaitTermination(WAIT_SECONDS, SECONDS);
                log("FORCED_SHUTDOWN", "terminated=%b", terminated);
            }
        } catch (InterruptedException interrupted) {
            pool.shutdownNow();
            throw interrupted;
        }
        log("EXECUTOR_STOP", "terminated=%b", terminated);
        require(terminated, "执行器未退出");

        Thread worker = taskA.worker;
        if (worker != null) {
            boolean joined = worker.join(Duration.ofSeconds(WAIT_SECONDS));
            log("WORKER_EXIT", "worker=%d joined=%b alive=%b", worker.threadId(), joined, worker.isAlive());
            require(joined && !worker.isAlive(), "工作线程未退出");
        }
    }

    private enum TaskState { NEW, RUNNING, RETURNED, INTERRUPTED, RELEASE_TIMEOUT }

    private static final class TaskA {
        private final String input;
        private final CountDownLatch started = new CountDownLatch(1);
        private final CountDownLatch release = new CountDownLatch(1);
        private volatile TaskState state = TaskState.NEW;
        private boolean interruptedAtExit;
        private Thread worker;

        private TaskA(String input) {
            this.input = input;
        }

        private String run() {
            worker = Thread.currentThread();
            state = TaskState.RUNNING;
            log("A_START", "worker=%d input=%s", worker.threadId(), input);
            started.countDown();
            try {
                if (!release.await(RELEASE_SECONDS, SECONDS)) {
                    state = TaskState.RELEASE_TIMEOUT;
                    throw new IllegalStateException("未能及时放行 A");
                }
                state = TaskState.RETURNED;
                return input;
            } catch (InterruptedException interrupted) {
                state = TaskState.INTERRUPTED;
                worker.interrupt();
                throw new CompletionException(interrupted);
            } finally {
                interruptedAtExit = worker.isInterrupted();
                log("A_EXIT", "state=%s worker=%d interrupted=%b", state, worker.threadId(), interruptedAtExit);
            }
        }
    }

    private static void require(boolean condition, String message) {
        if (!condition) {
            throw new AssertionError(message);
        }
    }

    private static synchronized void log(String phase, String details, Object... values) {
        long elapsed = NANOSECONDS.toMicros(System.nanoTime() - START_NANOS);
        System.out.printf("pid=%d seq=%02d elapsed_us=%d phase=%s %s%n",
                PID, ++sequence, elapsed, phase, details.formatted(values));
    }
}
