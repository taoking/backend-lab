import java.io.*;
import java.net.*;
import java.nio.*;
import java.nio.channels.*;
import java.nio.file.*;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ThreadFactory;
import jdk.jfr.Recording;
import jdk.jfr.consumer.RecordingFile;

public class Capacity {
    static final InetSocketAddress ADDRESS = new InetSocketAddress("127.0.0.1", 13520);
    static final int BACKLOG = 128, CONNECT_MS = 5000, READ_MS = 10000;
    static final long DELAY_NS = 2_000_000_000L;
    static final int MASK = 0x13520;
    static long now() { return System.nanoTime(); }

    static class Connection {
        final SocketChannel channel;
        final ByteBuffer buffer = ByteBuffer.allocate(4);
        final long accept = now();
        int id = -2;
        long read, due, eligible, written;
        Connection(SocketChannel channel) { this.channel = channel; }
    }

    static void finish(SelectionKey key, Connection connection, PrintWriter trace, String status)
            throws IOException {
        key.cancel();
        trace.printf("%d\t%d\t%d\t%d\t%d\t%d\t%d\t%s%n", connection.id,
                connection.accept, connection.read, connection.due, connection.eligible,
                connection.written, now(), status);
        connection.channel.close();
    }

    static void server(Path path) throws IOException {
        try (var selector = Selector.open(); var listener = ServerSocketChannel.open();
             var trace = new PrintWriter(Files.newBufferedWriter(path), true)) {
            var waiting = new PriorityQueue<SelectionKey>(
                    Comparator.comparingLong(key -> ((Connection) key.attachment()).due));
            trace.println("id\taccept_ns\tread_ns\tdue_ns\teligible_ns\twritten_ns\tclose_ns\tstatus");
            listener.configureBlocking(false);
            listener.bind(ADDRESS, BACKLOG);
            listener.register(selector, SelectionKey.OP_ACCEPT);
            for (;;) {
                while (!waiting.isEmpty() && ((Connection) waiting.peek().attachment()).due <= now()) {
                    var key = waiting.remove();
                    var connection = (Connection) key.attachment();
                    connection.eligible = now();
                    key.interestOps(SelectionKey.OP_WRITE);
                }
                long waitMs = waiting.isEmpty() ? 100 :
                        Math.max(1, ( ((Connection) waiting.peek().attachment()).due - now()) / 1_000_000);
                selector.select(waitMs);
                var keys = selector.selectedKeys().iterator();
                while (keys.hasNext()) {
                    var key = keys.next();
                    keys.remove();
                    if (key.isAcceptable()) {
                        SocketChannel channel;
                        // Bound each accept batch so queued reads and writes get a turn.
                        for (int i = 0; i < 64 && (channel = listener.accept()) != null; i++) {
                            channel.configureBlocking(false);
                            channel.register(selector, SelectionKey.OP_READ, new Connection(channel));
                        }
                        continue;
                    }
                    var connection = (Connection) key.attachment();
                    try {
                        if (key.isReadable()) {
                            if (connection.channel.read(connection.buffer) < 0) {
                                finish(key, connection, trace, "EOF");
                            } else if (!connection.buffer.hasRemaining()) {
                                connection.read = now();
                                connection.buffer.flip();
                                connection.id = connection.buffer.getInt();
                                connection.buffer.clear().putInt(connection.id ^ MASK).flip();
                                // The control probe uses the same framing and expected response.
                                if (connection.id == -1 && selector.keys().size() != 2) {
                                    finish(key, connection, trace, "probe_busy");
                                    continue;
                                }
                                connection.due = connection.read + (connection.id == -1 ? 0 : DELAY_NS);
                                key.interestOps(0);
                                waiting.add(key);
                            }
                        } else if (key.isWritable()) {
                            connection.channel.write(connection.buffer);
                            if (!connection.buffer.hasRemaining()) {
                                connection.written = now();
                                finish(key, connection, trace, "ok");
                            }
                        }
                    } catch (IOException error) {
                        finish(key, connection, trace, error.toString());
                    }
                }
            }
        }
    }

    static class Request {
        long submit, started, released, connected, end;
        String stage = "connect", status = "pending";

        void exchange(int id) throws IOException {
            try (var socket = new Socket()) {
                socket.connect(ADDRESS, CONNECT_MS);
                connected = now();
                socket.setSoTimeout(READ_MS);
                stage = "write";
                new DataOutputStream(socket.getOutputStream()).writeInt(id);
                stage = "read";
                int reply = new DataInputStream(socket.getInputStream()).readInt();
                if (reply != (id ^ MASK)) throw new IOException("response mismatch");
                if (id == -1 && socket.getInputStream().read() != -1) {
                    throw new IOException("expected EOF after probe reply");
                }
                status = "ok";
            } finally {
                end = now();
            }
        }
    }

    static void wave(ThreadFactory factory, int count, Path ids, Path output) throws Exception {
        var input = Files.readAllLines(ids);
        var gate = new CountDownLatch(1);
        var threads = new Thread[count];
        var requests = new Request[count];
        for (int i = 0; i < count; i++) {
            int id = Integer.parseInt(input.get(i));
            var request = requests[i] = new Request();
            request.submit = now();
            try {
                var thread = factory.newThread(() -> {
                    request.started = now();
                    try {
                        gate.await();
                        request.released = now();
                        request.exchange(id);
                    } catch (IOException | InterruptedException error) {
                        request.status = request.stage + ": " + error;
                    }
                });
                thread.start();
                threads[i] = thread;
            } catch (OutOfMemoryError error) {
                request.status = "start: " + error;
            }
        }
        long release = now();
        gate.countDown();
        for (var thread : threads) if (thread != null) thread.join();
        try (var log = new PrintWriter(Files.newBufferedWriter(output))) {
            log.println("id\tsubmit_ns\tstarted_ns\tgate_ns\treleased_ns\tconnect_ns\tend_ns\tstatus");
            for (int i = 0; i < count; i++) {
                var r = requests[i];
                log.printf("%s\t%d\t%d\t%d\t%d\t%d\t%d\t%s%n", input.get(i), r.submit,
                        r.started, release, r.released, r.connected, r.end, r.status);
            }
        }
    }

    static void client(String mode, int count, Path ids, Path out) throws Exception {
        ThreadFactory factory = switch (mode) {
            case "platform" -> Thread.ofPlatform().factory();
            case "virtual" -> Thread.ofVirtual().factory();
            default -> throw new IllegalArgumentException(mode);
        };
        wave(factory, 32, ids, out.resolve("warm.tsv"));
        for (int i = 1; i <= 2; i++) {
            try (var recording = new Recording()) {
                for (String event : List.of("jdk.SocketRead", "jdk.VirtualThreadPinned")) {
                    recording.enable(event).withThreshold(Duration.ZERO).withStackTrace();
                }
                Files.writeString(out.resolve("jfr-settings-" + i + ".txt"),
                        new TreeMap<>(recording.getSettings()) + System.lineSeparator());
                recording.start();
                Files.createFile(out.resolve("ready-" + i));
                if (System.in.read() != '\n') throw new EOFException("expected release command");
                wave(factory, count, ids, out.resolve("wave-" + i + ".tsv"));
                recording.stop();
                recording.dump(out.resolve("wave-" + i + ".jfr"));
                Files.createFile(out.resolve("done-" + i));
                if (System.in.read() != '\n') throw new EOFException("expected completion acknowledgement");
            }
        }
    }

    static void inspect(Path path) throws IOException {
        var counts = new TreeMap<String, Integer>();
        try (var recording = new RecordingFile(path)) {
            while (recording.hasMoreEvents()) {
                var event = recording.readEvent();
                var stack = event.getStackTrace();
                boolean request = stack != null && stack.getFrames().stream().anyMatch(frame ->
                        frame.getMethod().getType().getName().equals("Capacity$Request")
                                && frame.getMethod().getName().equals("exchange"));
                var key = event.getEventType().getName() + " request_exchange=" + request;
                if (counts.merge(key, 1, Integer::sum) == 1) System.out.println(event);
            }
        }
        for (String name : List.of("jdk.SocketRead", "jdk.VirtualThreadPinned"))
            for (boolean request : new boolean[]{true, false}) {
                var key = name + " request_exchange=" + request;
                System.out.println(key + " count=" + counts.getOrDefault(key, 0));
            }
    }

    public static void main(String[] args) throws Exception {
        switch (args[0]) {
            case "server" -> server(Path.of(args[1]));
            case "client" -> client(args[1], Integer.parseInt(args[2]), Path.of(args[3]), Path.of(args[4]));
            case "inspect" -> inspect(Path.of(args[1]));
            case "probe" -> new Request().exchange(-1);
            default -> throw new IllegalArgumentException(args[0]);
        }
    }
}
