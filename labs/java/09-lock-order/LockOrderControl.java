import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.EOFException;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

import static java.util.concurrent.TimeUnit.SECONDS;

public final class LockOrderControl {
    private static final Path JDK_BIN = Path.of(System.getProperty("java.home"), "bin");
    private static final List<String> JVM_FLAGS = List.of("-Xms64m", "-Xmx64m", "-XX:+UseG1GC");
    private static final long STAGE_SECONDS = 10;

    public static void main(String[] args) throws Exception {
        System.out.printf("CONTROLLER pid=%d%n", ProcessHandle.current().pid());
        // 仅此线程读控制管道，主线程给每个握手设置上界。
        try (var reader = Executors.newSingleThreadExecutor(Thread.ofPlatform().daemon().factory())) {
            if (args[0].equals("probe")) {
                run(reader, "probe");
            } else {
                run(reader, "opposite", args[0]);
                run(reader, "ordered", args[0]);
            }
        }
    }

    private static void run(ExecutorService reader, String group, String... data) throws Exception {
        var command = new ArrayList<String>();
        command.add(JDK_BIN.resolve("java").toString());
        command.addAll(JVM_FLAGS);
        command.addAll(List.of("-cp", System.getProperty("java.class.path"), "LockOrderLab", group));
        command.addAll(List.of(data));
        System.out.println("GROUP " + group);
        Process worker = launch(command).start();
        BufferedReader output = worker.inputReader(StandardCharsets.UTF_8);
        BufferedWriter input = worker.outputWriter(StandardCharsets.UTF_8);
        try {
            receive(reader, output, "READY pid=" + worker.pid() + " ");
            if (group.equals("probe")) {
                jcmd(worker.pid(), "VM.version");
                send(input, "STOP");
            } else {
                send(input, "START");
                receive(reader, output, "PHASE BEFORE_RELEASE");
                if (group.equals("ordered")) {
                    jcmd(worker.pid(), "Thread.print", "-l");
                }
                send(input, "RELEASE");
                if (group.equals("opposite")) {
                    receive(reader, output, "PHASE AFTER_RELEASE");
                    jcmd(worker.pid(), "Thread.print", "-l");
                    System.out.printf("TERMINATE pid=%d reason=deadlock_scene_captured%n", worker.pid());
                    return;
                }
                receive(reader, output, "PHASE COMPLETE");
            }
            waitFor(worker, "JVM", 5);
        } finally {
            reap(worker, "JVM");
            input.close();
            output.close();
        }
    }

    private static ProcessBuilder launch(List<String> command) {
        System.out.println("$ " + String.join(" ", command));
        return new ProcessBuilder(command).redirectError(ProcessBuilder.Redirect.INHERIT);
    }

    private static void send(BufferedWriter input, String command) throws IOException {
        System.out.println("> " + command);
        input.write(command);
        input.newLine();
        input.flush();
    }

    private static void receive(ExecutorService reader, BufferedReader output, String marker) throws Exception {
        reader.submit(() -> {
            String line;
            while ((line = output.readLine()) != null) {
                System.out.println(line);
                if (line.startsWith(marker)) {
                    return null;
                }
            }
            throw new EOFException("JVM 提前退出，需等待 " + marker);
        }).get(STAGE_SECONDS, SECONDS);
    }

    private static void jcmd(long target, String... arguments) throws Exception {
        var command = new ArrayList<>(List.of(JDK_BIN.resolve("jcmd").toString(), Long.toString(target)));
        command.addAll(List.of(arguments));
        Process diagnostic = launch(command).redirectOutput(ProcessBuilder.Redirect.INHERIT).start();
        try {
            waitFor(diagnostic, "jcmd", STAGE_SECONDS);
        } finally {
            reap(diagnostic, "JCMD");
        }
    }

    private static void waitFor(Process process, String name, long seconds) throws InterruptedException {
        if (!process.waitFor(seconds, SECONDS)) {
            throw new IllegalStateException(name + " 等待超时，PID " + process.pid());
        }
        if (process.exitValue() != 0) {
            throw new IllegalStateException(name + " 退出码 " + process.exitValue() + "，PID " + process.pid());
        }
    }

    private static void reap(Process process, String name) throws InterruptedException {
        String action = "reaped";
        if (process.isAlive()) {
            action = "terminate";
            process.destroy();
            if (!process.waitFor(2, SECONDS)) {
                action = "kill";
                process.destroyForcibly();
                if (!process.waitFor(3, SECONDS)) {
                    throw new IllegalStateException("进程未能回收，PID " + process.pid());
                }
            }
        }
        System.out.printf("%s_EXIT pid=%d code=%d action=%s%n", name, process.pid(), process.exitValue(), action);
    }
}
