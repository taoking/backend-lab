import java.lang.management.ManagementFactory;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import java.util.TreeMap;
import java.util.concurrent.CyclicBarrier;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.function.Supplier;

public final class SafePublicationLab {
    private static final int TRIALS_PER_BATCH = 128;
    private static final int PUBLISHED_PAYLOAD = 42;

    private abstract static class Slot {
        int payload;

        abstract void markReady();

        abstract boolean isReady();
    }

    private static final class PlainSlot extends Slot {
        private boolean ready;

        @Override
        void markReady() {
            ready = true;
        }

        @Override
        boolean isReady() {
            return ready;
        }
    }

    private static final class VolatileSlot extends Slot {
        private volatile boolean ready;

        @Override
        void markReady() {
            ready = true;
        }

        @Override
        boolean isReady() {
            return ready;
        }
    }

    private record Batch(CyclicBarrier start, Slot[] slots) {}

    private static final class Counts {
        int notReady;
        int ready42;
        int ready0;
        int other;
        final Map<Integer, Integer> otherPayloadCounts = new TreeMap<>();

        void recordPayload(int payload) {
            switch (payload) {
                case PUBLISHED_PAYLOAD -> ready42++;
                case 0 -> ready0++;
                default -> {
                    other++;
                    otherPayloadCounts.merge(payload, 1, Integer::sum);
                }
            }
        }
    }

    public static void main(String[] args) throws Exception {
        String vendor = System.getProperty("java.vendor");
        String version = Runtime.version().toString();
        System.out.printf("jvm pid=%d vendor=%s version=%s vm_args=%s%n",
                ProcessHandle.current().pid(), vendor, version,
                ManagementFactory.getRuntimeMXBean().getInputArguments());
        if (!vendor.equals("Eclipse Adoptium") || !version.equals("21.0.10+7-LTS")) {
            throw new IllegalStateException("请使用 Eclipse Temurin 21.0.10+7-LTS");
        }
        if (args.length == 1 && args[0].equals("--check")) {
            System.out.println("up probe=SafePublicationLab status=ready");
            return;
        }
        if (args.length != 2) {
            throw new IllegalArgumentException("参数：plain|volatile 批次数文件");
        }

        String group = args[0];
        Supplier<Slot> newSlot = switch (group) {
            case "plain" -> PlainSlot::new;
            case "volatile" -> VolatileSlot::new;
            default -> throw new IllegalArgumentException("未知分组：" + group);
        };
        int batchCount = Integer.parseInt(Files.readString(Path.of(args[1])).strip());
        if (batchCount <= 0) {
            throw new IllegalArgumentException("批次数必须为正数");
        }
        int trials = Math.multiplyExact(batchCount, TRIALS_PER_BATCH);
        System.out.printf("input group=%s batches=%d trials_per_batch=%d trials=%d platform_workers=2%n",
                group, batchCount, TRIALS_PER_BATCH, trials);

        Batch[] batches = new Batch[batchCount];
        for (int i = 0; i < batches.length; i++) {
            Slot[] slots = new Slot[TRIALS_PER_BATCH];
            for (int j = 0; j < slots.length; j++) {
                slots[j] = newSlot.get();
            }
            // 每道屏障只使用一次，避免快线程提前进入下一批时复用当前批次的锁。
            batches[i] = new Batch(new CyclicBarrier(2), slots);
        }

        var writer = new FutureTask<Void>(() -> {
            for (Batch batch : batches) {
                batch.start().await(5, TimeUnit.SECONDS);
                for (Slot slot : batch.slots()) {
                    slot.payload = PUBLISHED_PAYLOAD;
                    slot.markReady();
                }
            }
            return null;
        });
        var reader = new FutureTask<Counts>(() -> {
            Counts counts = new Counts();
            for (Batch batch : batches) {
                batch.start().await(5, TimeUnit.SECONDS);
                Slot[] slots = batch.slots();
                // 反向扫描让两线程有机会覆盖“读者先到”和“写者先到”。
                for (int i = slots.length - 1; i >= 0; i--) {
                    Slot slot = slots[i];
                    if (slot.isReady()) {
                        counts.recordPayload(slot.payload);
                    } else {
                        counts.notReady++;
                    }
                }
            }
            return counts;
        });

        // 只有主线程等待完整结果。超时退出时，两个后台工作线程随 JVM 一起终止。
        Thread.ofPlatform().name("publisher").daemon().start(writer);
        Thread.ofPlatform().name("observer").daemon().start(reader);
        writer.get(30, TimeUnit.SECONDS);
        Counts counts = reader.get(30, TimeUnit.SECONDS);

        int observed = counts.notReady + counts.ready42 + counts.ready0 + counts.other;
        System.out.printf(
                "result group=%s expected=%d observed=%d not_ready=%d ready_42=%d ready_0=%d other=%d%n",
                group, trials, observed, counts.notReady, counts.ready42, counts.ready0, counts.other);
        System.out.printf("other_payload_counts group=%s values=%s%n", group, counts.otherPayloadCounts);
        if (observed != trials || counts.notReady == trials || counts.other != 0
                || (group.equals("volatile") && counts.ready0 != 0)) {
            throw new IllegalStateException("结果违反取样或内存模型判据：" + group);
        }
    }
}
