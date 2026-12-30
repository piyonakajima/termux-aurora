import android.net.TrafficStats;
import android.os.IBinder;
import android.os.Process;
import android.os.SystemClock;

import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.io.PrintStream;
import java.lang.reflect.Field;
import java.lang.reflect.Method;

/** Emit only elapsed milliseconds and cumulative byte counts for our own UID. */
public final class AuroraTraffic {
    private final int uid = Process.myUid();
    private Object service;
    private Method getStats;
    private Field received, sent;
    private long rx, tx;

    private void sample() throws ReflectiveOperationException {
        if (service == null) {
            try {
                rx = TrafficStats.getUidRxBytes(uid);
                tx = TrafficStats.getUidTxBytes(uid);
                return;
            } catch (IllegalStateException uninitialized) {
                // A standalone app_process can lack the Application context
                // that initializes TrafficStats. Ask its netstats service for
                // the same UID, only on builds that expose these methods.
                Object binder = Class.forName("android.os.ServiceManager")
                        .getMethod("getService", String.class).invoke(null, "netstats");
                Class<?> api = Class.forName("android.net.INetworkStatsService");
                service = Class.forName("android.net.INetworkStatsService$Stub")
                        .getMethod("asInterface", IBinder.class).invoke(null, binder);
                try {
                    getStats = api.getMethod("getUidStats", int.class);
                    received = getStats.getReturnType().getField("rxBytes");
                    sent = getStats.getReturnType().getField("txBytes");
                } catch (NoSuchMethodException older) {
                    getStats = api.getMethod("getUidStats", int.class, int.class);
                }
            }
        }
        if (received != null) {
            Object counters = getStats.invoke(service, uid);
            rx = received.getLong(counters);
            tx = sent.getLong(counters);
        } else {
            // TrafficStats.TYPE_RX_BYTES and TYPE_TX_BYTES on the older API.
            rx = (long) getStats.invoke(service, uid, 0);
            tx = (long) getStats.invoke(service, uid, 2);
        }
    }

    public static void main(String[] args) throws InterruptedException {
        final AuroraTraffic meter = new AuroraTraffic();
        final PrintStream out = new PrintStream(new FileOutputStream(FileDescriptor.out));
        try {
            while (true) {
                meter.sample();
                if (meter.rx < 0 || meter.tx < 0) return;
                out.println(SystemClock.elapsedRealtime() + " " + meter.rx + " " + meter.tx);
                if (out.checkError() || (args.length == 1 && "--check".equals(args[0]))) return;
                Thread.sleep(1000);
            }
        } catch (RuntimeException | ReflectiveOperationException unavailable) {
            // Never attempt to change access restrictions or emit fake zeroes.
        }
    }
}
