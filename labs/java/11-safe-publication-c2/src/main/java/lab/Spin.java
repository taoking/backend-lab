package lab;

import java.util.concurrent.CountDownLatch;

public class Spin {
    static class Plain {
        boolean ready;

        void await() {
            while (!ready) {
            }
        }
    }

    static class Volatile {
        volatile boolean ready;

        void await() {
            while (!ready) {
            }
        }
    }

    public static void main(String[] args) throws InterruptedException {
        Plain plain = new Plain();
        Volatile ordered = new Volatile();
        boolean useVolatile = args[0].equals("volatile");
        CountDownLatch start = new CountDownLatch(1);
        Thread writer = Thread.ofPlatform().start(() -> {
            try {
                start.await();
                Thread.sleep(600);
                if (useVolatile) {
                    ordered.ready = true;
                } else {
                    plain.ready = true;
                }
                long done = System.nanoTime();
                System.out.println("WRITER_DONE nanoTime=" + done);
            } catch (InterruptedException e) {
                throw new AssertionError(e);
            }
        });
        System.out.println("SPIN_START pid=" + ProcessHandle.current().pid()
                + " nanoTime=" + System.nanoTime());
        start.countDown();
        if (useVolatile) {
            ordered.await();
        } else {
            plain.await();
        }
        long done = System.nanoTime();
        writer.join();
        System.out.println("READER_DONE nanoTime=" + done);
    }
}
