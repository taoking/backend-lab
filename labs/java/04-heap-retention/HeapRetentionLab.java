import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.lang.management.ManagementFactory;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;

public final class HeapRetentionLab {
    private static final LinkedHashMap<Integer, Payload> CACHE = new LinkedHashMap<>();

    public static void main(String[] args) throws Exception {
        int capacity = Integer.parseInt(args[0]);
        long started = ManagementFactory.getRuntimeMXBean().getStartTime();
        System.out.printf("READY pid=%d start_ms=%d version=%s capacity=%d cache=%d%n",
                ProcessHandle.current().pid(), started, Runtime.version(), capacity, CACHE.size());

        int inserted = 0;
        var commands = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        for (String command; (command = commands.readLine()) != null; ) {
            if (command.equals("stop")) {
                System.out.println("STOP");
                return;
            }
            if (command.equals("clear")) {
                CACHE.clear();
            } else if (command.startsWith("load ")) {
                int count = Integer.parseInt(command.substring("load ".length()));
                inserted = loadBatch(inserted, count, capacity);
            } else {
                throw new IllegalArgumentException("未知命令 " + command);
            }
            // 批次函数已返回，采样期间只有缓存持有负载对象。
            System.out.printf("PAUSED inserted=%d cache=%d%n", inserted, CACHE.size());
        }
    }

    private static int loadBatch(int inserted, int count, int capacity) {
        int end = Math.addExact(inserted, count);
        for (int key = inserted; key < end; key++) {
            CACHE.put(key, new Payload());
            if (capacity > 0 && CACHE.size() > capacity) {
                CACHE.pollFirstEntry();
            }
        }
        return end;
    }

    private static final class Payload {
        private final byte[] body = new byte[4096];
    }
}
