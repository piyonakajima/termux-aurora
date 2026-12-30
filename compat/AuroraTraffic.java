import android.net.TrafficStats;
import android.os.Process;
import android.os.SystemClock;

import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.io.PrintStream;

/** Emit only elapsed milliseconds and cumulative byte counts for our own UID. */
public final class AuroraTraffic {
    public static void main(String[] args) throws InterruptedException {
        final int uid = Process.myUid();
        final PrintStream out = new PrintStream(new FileOutputStream(FileDescriptor.out));
        try {
            while (true) {
                final long rx = TrafficStats.getUidRxBytes(uid);
                final long tx = TrafficStats.getUidTxBytes(uid);
                if (rx < 0 || tx < 0) return;
                out.println(SystemClock.elapsedRealtime() + " " + rx + " " + tx);
                if (out.checkError() || (args.length == 1 && "--check".equals(args[0]))) return;
                Thread.sleep(1000);
            }
        } catch (RuntimeException unavailable) {
            // Some Android builds restrict these counters. Never emit fake zeroes.
        }
    }
}
