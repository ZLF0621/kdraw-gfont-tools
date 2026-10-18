import java.util.Enumeration;
import java.util.jar.JarEntry;
import java.util.jar.JarFile;

public class Dump {
    public static void main(String[] args) throws Exception {
        JarFile jf = new JarFile(args[0]);
        ClassLoader cl = Dump.class.getClassLoader();
        int ok = 0, fail = 0;
        Enumeration<JarEntry> e = jf.entries();
        while (e.hasMoreElements()) {
            JarEntry je = e.nextElement();
            String n = je.getName();
            if (!n.endsWith(".class")) continue;
            String cn = n.substring(0, n.length() - 6).replace('/', '.');
            try {
                Class.forName(cn, false, cl);
                ok++;
            } catch (Throwable t) {
                fail++;
            }
        }
        System.out.println("defined ok=" + ok + " fail=" + fail);
        Thread.sleep(Integer.parseInt(args.length > 1 ? args[1] : "30000"));
    }
}
