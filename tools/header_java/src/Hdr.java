import java.lang.reflect.Method;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.Base64;

public class Hdr {
    static int[] KEY = {1, 9, 8, 9, 0, 8, 2, 6, 1, 9, 9, 2, 0, 8, 2, 8};
    static Method mDec;

    static int be32(byte[] b, int o) {
        return ((b[o] & 0xff) << 24) | ((b[o + 1] & 0xff) << 16) | ((b[o + 2] & 0xff) << 8) | (b[o + 3] & 0xff);
    }

    public static void main(String[] args) throws Exception {
        Class<?> c = Class.forName("com.kvenjoy.drawsoft.lib.a.a.a");
        for (Method m : c.getDeclaredMethods()) {
            if (m.getName().equals("a") && m.getParameterTypes().length == 2) mDec = m;
        }
        mDec.setAccessible(true);
        for (String path : args) {
            try {
                byte[] f = Files.readAllBytes(Paths.get(path));
                int L = be32(f, 4);
                int[] data = new int[L];
                for (int i = 0; i < L; i++) data[i] = f[8 + i] & 0xff;
                Object r = mDec.invoke(null, data, KEY);
                Method lm = null;
                for (Method m : r.getClass().getDeclaredMethods()) {
                    if (m.getName().equals("l") && m.getParameterTypes().length == 0) lm = m;
                }
                lm.setAccessible(true);
                byte[] plain = (byte[]) lm.invoke(r);
                System.out.println("FILE\t" + path);
                System.out.println("B64\t" + Base64.getEncoder().encodeToString(plain));
            } catch (Throwable t) {
                System.out.println("FILE\t" + path);
                System.out.println("ERR\t" + t);
            }
        }
    }
}
