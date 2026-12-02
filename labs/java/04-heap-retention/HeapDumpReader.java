import java.io.File;
import java.util.HashSet;
import org.netbeans.lib.profiler.heap.ArrayItemValue;
import org.netbeans.lib.profiler.heap.HeapFactory;
import org.netbeans.lib.profiler.heap.Instance;
import org.netbeans.lib.profiler.heap.ObjectFieldValue;
import org.netbeans.lib.profiler.heap.PrimitiveArrayInstance;

public final class HeapDumpReader {
    private static final String OWNER = "HeapRetentionLab";
    private static final String PAYLOAD = OWNER + "$Payload";

    public static void main(String[] args) throws Exception {
        var heap = HeapFactory.createHeap(new File(args[0]));
        var payloadClass = heap.getJavaClassByName(PAYLOAD);
        var ownerClass = heap.getJavaClassByName(OWNER);
        var map = (Instance) ownerClass.getValueOfStaticField("CACHE");
        var entry = (Instance) map.getValueOfField("head");
        var target = (Instance) entry.getValueOfField("value");
        var body = (PrimitiveArrayInstance) target.getValueOfField("body");
        if (!PAYLOAD.equals(target.getJavaClass().getName())) {
            throw new IllegalStateException("缓存头部的值类型与负载类不符");
        }
        System.out.printf("HPROF payload_count=%d representative=%s body_length=%d%n",
                payloadClass.getInstancesCount(), describe(target), body.getLength());
        printEdge(entry, "value", target);
        printEdge(map, "head", entry);

        // 静态字段的定义对象来自转储中的反向引用，不能用源码类名推作 GC Root。
        Instance classObject = null;
        for (Object reference : map.getReferences()) {
            if (reference instanceof ObjectFieldValue field
                    && field.getField().isStatic()
                    && field.getField().getDeclaringClass().getName().equals(OWNER)
                    && field.getField().getName().equals("CACHE")) {
                classObject = field.getDefiningInstance();
                break;
            }
        }
        if (classObject == null) {
            throw new IllegalStateException("转储中找不到静态 CACHE 引用");
        }
        printEdge(classObject, OWNER + ".CACHE", map);

        Instance node = classObject;
        var seen = new HashSet<Long>();
        while (!node.isGCRoot()) {
            if (!seen.add(node.getInstanceId())) {
                throw new IllegalStateException("GC Root 路径重复");
            }
            var predecessor = node.getNearestGCRootPointer();
            if (predecessor == null) {
                throw new IllegalStateException("从缓存定义对象找不到 GC Root");
            }
            printEdge(predecessor, edgeName(predecessor, node), node);
            node = predecessor;
        }
        System.out.printf("ROOT object=%s kind=%s%n", describe(node), heap.getGCRoot(node).getKind());
    }

    private static String edgeName(Instance source, Instance target) {
        for (Object reference : target.getReferences()) {
            if (reference instanceof ObjectFieldValue field
                    && field.getDefiningInstance().getInstanceId() == source.getInstanceId()) {
                return field.getField().getName();
            }
            if (reference instanceof ArrayItemValue item
                    && item.getDefiningInstance().getInstanceId() == source.getInstanceId()) {
                return "[" + item.getIndex() + "]";
            }
        }
        throw new IllegalStateException("找不到最近路径上实际的引用边");
    }

    private static void printEdge(Instance source, String field, Instance target) {
        System.out.printf("EDGE source=%s field=%s target=%s%n", describe(source), field, describe(target));
    }

    private static String describe(Instance instance) {
        return "%s@0x%x".formatted(instance.getJavaClass().getName(), instance.getInstanceId());
    }
}
