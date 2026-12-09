package lab;

import java.lang.reflect.Field;
import sun.misc.Unsafe;

public class FieldOffsets {
    public static void main(String[] args) throws ReflectiveOperationException {
        Field singleton = Unsafe.class.getDeclaredField("theUnsafe");
        singleton.setAccessible(true);
        Unsafe unsafe = (Unsafe) singleton.get(null);
        for (Class<?> type : new Class<?>[] {
                PlainMessage.class, VolatileMessage.class, Spin.Plain.class, Spin.Volatile.class}) {
            for (Field field : type.getDeclaredFields()) {
                System.out.printf("%s @ %d%n", field, unsafe.objectFieldOffset(field));
            }
        }
    }
}
