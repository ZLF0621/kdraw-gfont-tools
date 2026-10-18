import java.lang.reflect.Method;
import java.io.ByteArrayOutputStream;
import java.io.FileOutputStream;
import java.nio.file.Files;
import java.nio.file.Paths;

/** 用同一套 TEA 把改过的明文重新加密回写 gfont 头。 */
public class Enc {
    static int[] KEY = {1, 9, 8, 9, 0, 8, 2, 6, 1, 9, 9, 2, 0, 8, 2, 8};
    static Method mDec, mEnc, mL;

    static int be32(byte[] b, int o) {
        return ((b[o] & 0xff) << 24) | ((b[o + 1] & 0xff) << 16) | ((b[o + 2] & 0xff) << 8) | (b[o + 3] & 0xff);
    }

    static byte[] resultBytes(Object r) throws Exception {
        for (Method m : r.getClass().getDeclaredMethods()) {
            if (m.getName().equals("l") && m.getParameterTypes().length == 0) mL = m;
        }
        mL.setAccessible(true);
        return (byte[]) mL.invoke(r);
    }

    public static void main(String[] args) throws Exception {
        String in = args[0], out = args[1];
        int xOff = Integer.parseInt(args[2]);
        int newX = Integer.parseInt(args[3]);

        Class<?> c = Class.forName("com.kvenjoy.drawsoft.lib.a.a.a");
        for (Method m : c.getDeclaredMethods()) {
            if (!m.getName().equals("a")) continue;
            Class<?>[] p = m.getParameterTypes();
            if (p.length == 2) mDec = m;
            if (p.length == 3) mEnc = m;
        }
        mDec.setAccessible(true);
        mEnc.setAccessible(true);

        byte[] f = Files.readAllBytes(Paths.get(in));
        int ver = be32(f, 0);
        int L = be32(f, 4);

        int[] data = new int[L];
        for (int i = 0; i < L; i++) data[i] = f[8 + i] & 0xff;
        byte[] plain = resultBytes(mDec.invoke(null, data, KEY));
        System.out.println("version=" + ver + " L=" + L + " plain=" + plain.length);
        System.out.println("oldX=" + (((plain[xOff] & 0xff) << 8) | (plain[xOff + 1] & 0xff)));

        plain[xOff] = (byte) ((newX >> 8) & 0xff);
        plain[xOff + 1] = (byte) (newX & 0xff);

        int[] p2 = new int[plain.length];
        for (int i = 0; i < plain.length; i++) p2[i] = plain[i] & 0xff;
        byte[] cipher = resultBytes(mEnc.invoke(null, p2, KEY, Boolean.FALSE));
        System.out.println("new cipher len=" + cipher.length + " (orig L=" + L + ")");
        if (cipher.length != L) {
            System.out.println("长度不一致，放弃写回");
            return;
        }

        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        bos.write(f, 0, 8);
        bos.write(cipher);
        bos.write(f, 8 + L, f.length - 8 - L);
        FileOutputStream fos = new FileOutputStream(out);
        fos.write(bos.toByteArray());
        fos.close();
        System.out.println("written " + out);
    }
}
