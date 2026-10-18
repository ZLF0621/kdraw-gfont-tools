import frida, sys, time, os

EXE = r"C:\Program Files (x86)\kdraw(x64)\jre\bin\java.exe"
CWD = r"C:\Program Files (x86)\kdraw(x64)"
AGENT = "C:/Program Files (x86)/kdraw(x64)/jre/bin/kdrawLoader.dll"
CP = r"D:\Projects\kdraw-gfont-tools\re\dumpcls;C:\Program Files (x86)\kdraw(x64)\kdraw.jar"
JAR = "C:/Program Files (x86)/kdraw(x64)/kdraw.jar"
ARGS = ["-agentpath:" + AGENT, "-cp", CP, "Dump", JAR, "20000"]
OUT = r"D:\Projects\kdraw-gfont-tools\re\classes5"
DUR = float(sys.argv[1]) if len(sys.argv) > 1 else 70

os.makedirs(OUT, exist_ok=True)
for f in os.listdir(OUT):
    os.remove(os.path.join(OUT, f))

JS = r"""
var hooked = false, count = 0;
function tryHook() {
  if (hooked) return;
  var m = Process.findModuleByName('kdrawLoader.dll');
  if (!m) return;
  hooked = true;
  Interceptor.attach(m.base.add(0x1080), {
    onEnter: function(a) {
      this.d = a[7];
      this.outp = a[9];
      this.n = a[6].toInt32();
    },
    onLeave: function(ret) {
      try {
        var first = this.d.readU8();
        var p, len = this.n;
        if (first === 0x0b) { p = this.outp.readPointer(); } else { p = this.d; }
        if (p.isNull() || len <= 8 || len > 4*1024*1024) return;
        if (p.readU8() !== 0xca) return;
        count++;
        send({ev:'cls', idx: count, size: len}, p.readByteArray(len));
      } catch(e) {}
    }
  });
  send({ev:'hooked'});
}
setInterval(tryHook, 10);
send({ev:'ready', pid: Process.id});
"""

dev = frida.get_local_device()
pid = dev.spawn([EXE] + ARGS, cwd=CWD)
print("spawned", pid, flush=True)
sess = dev.attach(pid)
sc = sess.create_script(JS)

saved = []
def on_msg(msg, data):
    if msg['type'] != 'send':
        return
    p = msg['payload']; ev = p.get('ev')
    if ev == 'cls':
        path = os.path.join(OUT, 'c%04d_%d.class' % (p['idx'], p['size']))
        open(path, 'wb').write(data or b'')
        saved.append(p['size'])
    else:
        print(p, flush=True)

sc.on('message', on_msg)
sc.load()
dev.resume(pid)
print("resumed", flush=True)
t0 = time.time()
while time.time() - t0 < DUR:
    time.sleep(1)
print("saved:", len(saved), flush=True)
