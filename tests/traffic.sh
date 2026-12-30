#!/usr/bin/env bash
# Run AuroraTraffic on a desktop JVM with entirely synthetic Android classes.
set -euo pipefail
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../compat" && pwd)/AuroraTraffic.java
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
mkdir -p android/net android/os
unset CLASSPATH JAVA_TOOL_OPTIONS _JAVA_OPTIONS JDK_JAVA_OPTIONS
cat > android/os/Process.java <<'EOF'
package android.os;
public final class Process {
    public static int myUid() {return 110421;}
    public static void assertOwn(int uid) {
        if (uid != myUid()) throw new AssertionError("unexpected uid: " + uid);
    }
}
EOF
cat > android/os/SystemClock.java <<'EOF'
package android.os;
public final class SystemClock {
    public static long elapsedRealtime() {return 604800001L;}
}
EOF
cat > android/os/IBinder.java <<'EOF'
package android.os;
public interface IBinder {}
EOF
cat > android/os/ServiceManager.java <<'EOF'
package android.os;
import java.io.*;
public final class ServiceManager {
    public static final IBinder BINDER = new IBinder(){};
    public static void trace(String op) {
        try (PrintWriter out = new PrintWriter(new FileWriter("trace", true))) {
            out.println(op);
        } catch (IOException ex) {
            throw new AssertionError(ex);
        }
    }
    public static IBinder getService(String service) {
        trace("request " + service);
        if (!"netstats".equals(service)) throw new AssertionError("unexpected service");
        return BINDER;
    }
}
EOF
cat > android/net/TrafficStats.java <<'EOF'
package android.net;
import android.os.Process;
public final class TrafficStats {
    public static final int UNSUPPORTED = -1;
    public static long getUidRxBytes(int uid) {return read(uid, true);}
    public static long getUidTxBytes(int uid) {return read(uid, false);}
    private static long read(int uid, boolean rx) {
        Process.assertOwn(uid);
        String mode = System.getProperty("testCase");
        if ("cold".equals(mode)) throw new IllegalStateException("not initialized");
        if ("denied".equals(mode) || ("denyTx".equals(mode) && !rx))
            throw new SecurityException("restricted");
        if ("unsupported".equals(mode)) return -1;
        if ("zero".equals(mode)) return 0;
        return rx ? 4294967297L : 8589934593L;
    }
}
EOF
cat > android/net/StatsResult.java <<'EOF'
package android.net;
public final class StatsResult {
    public long rxBytes = 5000000007L;
    public long txBytes = 6000000009L;
}
EOF
compile() {
    local api=$1
    cat > android/net/INetworkStatsService.java <<'EOF'
package android.net;
import android.os.IBinder;
import android.os.Process;
import android.os.ServiceManager;
public interface INetworkStatsService {
    public abstract static class Stub {
        public static INetworkStatsService asInterface(IBinder binder) {
            if (binder != ServiceManager.BINDER) throw new AssertionError("unexpected binder");
            ServiceManager.trace("asInterface");
            return new Proxy();
        }
    }
EOF
    # Compile only the method signature provided by this Android API.
    if [[ $api == modern ]]; then
        cat >> android/net/INetworkStatsService.java <<'EOF'
    StatsResult getUidStats(int uid);
    final class Proxy implements INetworkStatsService {
        public StatsResult getUidStats(int uid) {
            Process.assertOwn(uid);
            ServiceManager.trace("modern");
            return new StatsResult();
        }
    }
}
EOF
    else
        cat >> android/net/INetworkStatsService.java <<'EOF'
    long getUidStats(int uid, int type);
    final class Proxy implements INetworkStatsService {
        public long getUidStats(int uid, int type) {
            Process.assertOwn(uid);
            ServiceManager.trace("legacy " + type);
            if (type == 0) return 7000000011L;
            if (type == 2) return 8000000013L;
            throw new AssertionError("unexpected counter " + type);
        }
    }
}
EOF
    fi
    mkdir "$api"
    java -m jdk.compiler/com.sun.tools.javac.Main -source 8 -target 8 -Xlint:-options -g:none -d "$api" "$src" android/net/*.java android/os/*.java
}
check() {
    local api=$1 mode=$2 expected=$3 calls=$4
    : > trace
    : > wanted
    : > expected-calls
    if [[ -n $expected ]]; then printf '%s\n' "$expected" > wanted; fi
    if [[ -n $calls ]]; then printf '%s\n' "$calls" > expected-calls; fi
    if ! timeout 5s java -cp "$api" -DtestCase="$mode" AuroraTraffic --check >out 2>err; then
        printf 'FAIL %s %s exited or timed out\n' "$api" "$mode"; cat err; return 1
    fi
    if [[ -s err ]] || ! cmp -s wanted out || ! cmp -s expected-calls trace; then
        printf 'FAIL %s %s\n' "$api" "$mode"
        cat err
        diff -u wanted out || :
        diff -u expected-calls trace || :
        return 1
    fi
    printf 'PASS %s %s\n' "$api" "$mode"
}
result=0
for flavor in modern legacy; do
    compile "$flavor"
    check "$flavor" direct '604800001 4294967297 8589934593' '' || result=1
    check "$flavor" zero '604800001 0 0' '' || result=1
    check "$flavor" denied '' '' || result=1
    check "$flavor" denyTx '' '' || result=1
    check "$flavor" unsupported '' '' || result=1
    if [[ $flavor == modern ]]; then
        check modern cold '604800001 5000000007 6000000009' $'request netstats\nasInterface\nmodern' || result=1
    else
        check legacy cold '604800001 7000000011 8000000013' $'request netstats\nasInterface\nlegacy 0\nlegacy 2' || result=1
    fi
done
exit "$result"
