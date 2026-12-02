import java.lang.management.ManagementFactory;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashSet;
import java.util.List;
import java.util.TreeSet;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ConcurrentSkipListSet;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.Semaphore;
import java.util.concurrent.ThreadPoolExecutor;

import static java.util.concurrent.TimeUnit.SECONDS;

public class ThreadPoolSaturationLab {
    public static void main(String[] args) throws Exception {
        if (args.length != 1) {
            throw new IllegalArgumentException("请提供任务文件，或使用 --check 检查入口");
        }

        var runtime = ManagementFactory.getRuntimeMXBean();
        System.out.printf("jvm pid=%d start_ms=%d version=%s vendor=%s os=%s arch=%s options=%s gc=%s%n",
                ProcessHandle.current().pid(), runtime.getStartTime(), Runtime.version(),
                System.getProperty("java.vendor"), System.getProperty("os.name"),
                System.getProperty("os.arch"), runtime.getInputArguments(),
                ManagementFactory.getGarbageCollectorMXBeans().stream().map(pool -> pool.getName()).toList());
        if (args[0].equals("--check")) {
            System.out.println("entrypoint=ready");
            return;
        }

        List<Integer> tasks = Files.readAllLines(Path.of(args[0])).stream().map(Integer::parseInt).toList();
        if (tasks.isEmpty() || new HashSet<>(tasks).size() != tasks.size()) {
            throw new IllegalArgumentException("任务文件需要一组非空且互异的任务编号");
        }
        System.out.println("input tasks=" + tasks);

        runArm(6, tasks);
        runArm(2, tasks);
    }

    private static void runArm(int capacity, List<Integer> tasks) throws InterruptedException {
        var queue = new ArrayBlockingQueue<Runnable>(capacity);
        var pool = new ThreadPoolExecutor(2, 4, 30, SECONDS, queue, new ThreadPoolExecutor.AbortPolicy());
        var release = new CountDownLatch(1);
        var entranceSignals = new Semaphore(0);
        var started = new ConcurrentSkipListSet<Integer>();
        var completed = new ConcurrentSkipListSet<Integer>();
        var accepted = new TreeSet<Integer>();
        var rejected = new TreeSet<Integer>();

        System.out.printf("arm capacity=%d core=%d max=%d keep_alive_seconds=%d core_timeout=%b queue=%s policy=%s%n",
                queue.remainingCapacity(), pool.getCorePoolSize(), pool.getMaximumPoolSize(),
                pool.getKeepAliveTime(SECONDS), pool.allowsCoreThreadTimeOut(),
                queue.getClass().getSimpleName(), pool.getRejectedExecutionHandler().getClass().getSimpleName());

        try {
            for (int taskId : tasks) {
                String outcome;
                try {
                    pool.execute(() -> {
                        started.add(taskId);
                        entranceSignals.release();
                        try {
                            // 闩锁在采样完成后放行，让已启动任务持续占住工作线程。
                            release.await();
                            completed.add(taskId);
                        } catch (InterruptedException interrupted) {
                            Thread.currentThread().interrupt();
                        }
                    });
                    accepted.add(taskId);
                    outcome = "accepted";
                } catch (RejectedExecutionException saturation) {
                    rejected.add(taskId);
                    outcome = "rejected";
                }
                System.out.printf("submit capacity=%d task=%d result=%s workers=%d queued=%d%n",
                        capacity, taskId, outcome, pool.getPoolSize(), queue.size());
            }

            // 使用观测到的工作线程数等待实际入口信号，避免把预期计数写入结果。
            int workers = pool.getPoolSize();
            if (!entranceSignals.tryAcquire(workers, 5, SECONDS)) {
                throw new IllegalStateException("等待任务进入超时，已观察到任务 " + started);
            }
            int queued = queue.size();
            System.out.printf("before_release capacity=%d workers=%d started=%d started_ids=%s queued=%d "
                            + "rejected=%d rejected_ids=%s completed=%d%n",
                    capacity, workers, started.size(), started, queued, rejected.size(), rejected, completed.size());
            if (started.size() != workers || started.size() + queued + rejected.size() != tasks.size()
                    || !completed.isEmpty()) {
                throw new IllegalStateException("放行前任务计数不一致");
            }
        } finally {
            release.countDown();
            pool.shutdown();
            try {
                if (!pool.awaitTermination(5, SECONDS)) {
                    throw new IllegalStateException("线程池停止超时");
                }
            } finally {
                if (!pool.isTerminated()) {
                    pool.shutdownNow();
                }
            }
        }

        System.out.printf("after_release capacity=%d completed=%d completed_ids=%s accepted_ids=%s "
                        + "started_ids=%s terminated=%b%n",
                capacity, completed.size(), completed, accepted, started, pool.isTerminated());
        if (!completed.equals(accepted) || !started.equals(accepted)) {
            throw new IllegalStateException("放行后的启动和完成任务必须与接纳任务一致");
        }
    }
}
