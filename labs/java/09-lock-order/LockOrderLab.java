import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.lang.management.LockInfo;
import java.lang.management.ManagementFactory;
import java.lang.management.ThreadInfo;
import java.lang.management.ThreadMXBean;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.Arrays;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.locks.LockSupport;
import java.util.function.Predicate;

import static java.util.concurrent.TimeUnit.SECONDS;

public final class LockOrderLab {
    private static final long WAIT_SECONDS = 8;
    private static final ThreadMXBean THREADS = ManagementFactory.getThreadMXBean();

    // 两个类型便于在 MXBean 的标识哈希与 jcmd 的对象地址之间对应 L 和 R。
    private static final class LeftMonitor {}
    private static final class RightMonitor {}

    private final Object left = new LeftMonitor();
    private final Object right = new RightMonitor();
    private final CountDownLatch aHasLeft = new CountDownLatch(1);
    private final CountDownLatch release = new CountDownLatch(1);
    private final AtomicInteger completed = new AtomicInteger();

    public static void main(String[] args) throws Exception {
        String runtime = Runtime.version().toString();
        String vendor = System.getProperty("java.vendor");
        require(runtime.equals("21.0.10+7-LTS") && vendor.equals("Eclipse Adoptium"),
                "需要 Temurin 21.0.10+7-LTS，实际为 " + vendor + " " + runtime);
        require(THREADS.isObjectMonitorUsageSupported() && THREADS.isSynchronizerUsageSupported(),
                "JVM 不支持采集监视器和同步器");
        System.out.printf("READY pid=%d runtime=%s vendor=%s%n", ProcessHandle.current().pid(), runtime, vendor);

        var input = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        if (args[0].equals("probe")) {
            expect(input, "STOP");
            return;
        }
        List<String> names = Files.readAllLines(Path.of(args[1]));
        require(names.equals(List.of("java09-worker-A", "java09-worker-B")), "工作线程种子不符");
        boolean opposite = switch (args[0]) {
            case "opposite" -> true;
            case "ordered" -> false;
            default -> throw new IllegalArgumentException("未知分组 " + args[0]);
        };
        expect(input, "START");
        new LockOrderLab().run(input, names, opposite);
    }

    private void run(BufferedReader input, List<String> names, boolean opposite) throws Exception {
        // 仅 B 的加锁顺序随分组改变。A/B 都在持有第一把锁时经过同一闩锁。
        Thread a = Thread.ofPlatform().daemon().name(names.get(0))
                .unstarted(() -> lockBoth(left, right, aHasLeft::countDown));
        Thread b = Thread.ofPlatform().daemon().name(names.get(1))
                .unstarted(() -> lockBoth(opposite ? right : left, opposite ? left : right, () -> {}));
        long[] ids = {a.threadId(), b.threadId()};
        System.out.printf("LOCKS L=%s R=%s worker_a=%d worker_b=%d%n",
                lockInfo(left), lockInfo(right), ids[0], ids[1]);

        a.start();
        require(aHasLeft.await(WAIT_SECONDS, SECONDS), "A 未及时拿到 L");
        b.start();

        ThreadInfo[] prepared = awaitScene(ids, info ->
                parkedWith(info[0], left) && (opposite
                        ? parkedWith(info[1], right)
                        : waitsFor(info[1], left, a)));
        report("BEFORE_RELEASE", prepared, null);
        expect(input, "RELEASE");
        release.countDown();

        if (opposite) {
            ThreadInfo[] blocked = awaitScene(ids, info ->
                    holds(info[0], left) && waitsFor(info[0], right, b)
                            && holds(info[1], right) && waitsFor(info[1], left, a));
            report("AFTER_RELEASE", blocked, ids);
            // 保持死锁现场直到父进程回收 JVM。父进程退出时，控制管道会收到 EOF。
            input.readLine();
            return;
        }

        boolean joinedA = a.join(Duration.ofSeconds(WAIT_SECONDS));
        boolean joinedB = b.join(Duration.ofSeconds(WAIT_SECONDS));
        System.out.printf("COMPLETE a=%s b=%s joined_a=%b joined_b=%b completed=%d%n",
                a.getState(), b.getState(), joinedA, joinedB, completed.get());
        require(joinedA && joinedB && completed.get() == 2, "两条工作线程应执行任务并退出");
        System.out.println("PHASE COMPLETE");
    }

    private void lockBoth(Object first, Object second, Runnable firstAcquired) {
        synchronized (first) {
            firstAcquired.run();
            try {
                release.await();
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
                return;
            }
            synchronized (second) {
                completed.incrementAndGet();
            }
        }
    }

    private static ThreadInfo[] awaitScene(long[] ids, Predicate<ThreadInfo[]> matches) {
        long start = System.nanoTime();
        do {
            ThreadInfo[] info = THREADS.getThreadInfo(ids, true, true);
            if (info[0] != null && info[1] != null && matches.test(info)) {
                return info;
            }
            // 只控制轮询频率。是否采集由实际持锁与等待关系决定。
            LockSupport.parkNanos(1_000_000);
        } while (System.nanoTime() - start < SECONDS.toNanos(WAIT_SECONDS));
        throw new IllegalStateException("未及时观察到目标锁现场");
    }

    private static LockInfo lockInfo(Object lock) {
        return new LockInfo(lock.getClass().getName(), System.identityHashCode(lock));
    }

    private static boolean holds(ThreadInfo thread, Object lock) {
        String expected = lockInfo(lock).toString();
        return Arrays.stream(thread.getLockedMonitors()).anyMatch(monitor -> monitor.toString().equals(expected));
    }

    private static boolean parkedWith(ThreadInfo thread, Object lock) {
        return thread.getThreadState() == Thread.State.WAITING && holds(thread, lock);
    }

    private static boolean waitsFor(ThreadInfo thread, Object lock, Thread owner) {
        return thread.getThreadState() == Thread.State.BLOCKED
                && lockInfo(lock).toString().equals(thread.getLockName())
                && thread.getLockOwnerId() == owner.threadId();
    }

    private void report(String phase, ThreadInfo[] snapshot, long[] expectedDeadlocked) {
        long[] deadlocked = THREADS.findDeadlockedThreads();
        System.out.printf("MX_DETECTION phase=%s ids=%s completed=%d%n", phase, Arrays.toString(deadlocked),
                completed.get());
        for (ThreadInfo thread : snapshot) {
            System.out.printf("MX_THREAD id=%d name=%s state=%s waiting=%s owner_id=%d owner=%s%n",
                    thread.getThreadId(), thread.getThreadName(), thread.getThreadState(), thread.getLockInfo(),
                    thread.getLockOwnerId(), thread.getLockOwnerName());
            for (var monitor : thread.getLockedMonitors()) {
                System.out.printf("MX_HELD thread_id=%d monitor=%s depth=%d frame=%s%n", thread.getThreadId(),
                        monitor, monitor.getLockedStackDepth(), monitor.getLockedStackFrame());
            }
            for (StackTraceElement frame : thread.getStackTrace()) {
                System.out.printf("    at %s%n", frame);
            }
        }

        if (deadlocked != null && expectedDeadlocked != null) {
            Arrays.sort(deadlocked);
            Arrays.sort(expectedDeadlocked);
        }
        require(Arrays.equals(deadlocked, expectedDeadlocked), "死锁检测结果与目标现场不符");
        System.out.println("PHASE " + phase);
    }

    private static void expect(BufferedReader input, String command) throws Exception {
        require(command.equals(input.readLine()), "期望控制命令 " + command);
    }

    private static void require(boolean condition, String message) {
        if (!condition) {
            throw new IllegalStateException(message);
        }
    }
}
