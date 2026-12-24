package kr.raonx.stockflow;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.IBinder;
import android.os.PowerManager;
import android.os.SystemClock;
import android.util.Log;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * 백그라운드 감시: 앱을 내리거나 밀어 닫아도 프로세스가 살아 있게 하는 포그라운드 서비스 (Rust 판 WatchService.kt 와 같은 일).
 * 실제 확인은 같은 프로세스의 파이썬 sfm_alert 스레드가 한다. 시스템이 프로세스를 껐다 켜면 화면 없이 이 서비스만 뜨므로 여기서도 파이썬을 켠다 (0.9.16).
 * 화면이 꺼지면 CPU 가 자서 30 초 확인이 멈춘다 → 장중에는 깨워 두고 (WakeLock), 그 밖은 알람으로 잠깐씩 깨운다. 시간표는 sfm_alert.watch_plan.
 */
public class WatchService extends Service {
    private static final String TAG = "SFM";
    private static final long BOOT_MS = 120_000;                  // 파이썬이 켜지고 시간표가 나올 때까지 깨워 둠
    private final ExecutorService work = Executors.newSingleThreadExecutor();   // 파이썬 켜기는 몇 초 걸려 화면 스레드에서 하지 않음
    private PowerManager.WakeLock lock;
    private boolean dead;

    @Override
    public void onCreate() {
        super.onCreate();
        Notifier.init(this);
        lock = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "StockFlowMonitor:watch");
        lock.setReferenceCounted(false);
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String txt = "장중 (평일 09:00 ~ 15:30) 30 초마다 가격, 평일 08 ~ 22 시 30 분쯤마다 타점을 확인합니다. 끄기: 앱 [알림] 화면.";
        Notification n = new Notification.Builder(this, Notifier.CH_WATCH)
                .setSmallIcon(R.drawable.ic_stat)
                .setContentTitle("StockFlow 알림 감시 중")
                .setContentText(txt)
                .setStyle(new Notification.BigTextStyle().bigText(txt))
                .setContentIntent(Notifier.openApp(this))
                .setOngoing(true)
                .build();
        try {
            if (android.os.Build.VERSION.SDK_INT >= 34) startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
            else startForeground(1, n);
        } catch (Exception e) {
            Log.w(TAG, "startForeground: " + e);                  // 시스템이 막은 경우 - 앱을 다시 열면 MainActivity 가 다시 켬
            stopSelf();
            return START_NOT_STICKY;
        }
        lock.acquire(BOOT_MS);
        work.execute(this::schedule);
        return START_STICKY;
    }

    private void schedule() {
        long hold = 0, next = 1800;                               // 시간표를 못 받으면 30 분 뒤 다시
        try {
            long[] p = Engine.plan(this);
            hold = p[0];
            next = p[1];
        } catch (Throwable t) {
            Log.w(TAG, "plan: " + t);
        }
        synchronized (this) {
            if (dead) return;
            Log.i(TAG, "plan hold=" + hold + " next=" + next);
            if (hold > 0) lock.acquire(hold * 1000);
            else if (lock.isHeld()) lock.release();
            AlarmManager am = getSystemService(AlarmManager.class);
            if (next > 0) am.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, SystemClock.elapsedRealtime() + next * 1000, tick());
            else am.cancel(tick());
        }
    }

    private PendingIntent tick() {
        return PendingIntent.getService(this, 1, new Intent(this, WatchService.class),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    @Override
    public void onDestroy() {
        synchronized (this) {
            dead = true;
            getSystemService(AlarmManager.class).cancel(tick());
            if (lock.isHeld()) lock.release();
        }
        work.shutdown();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    static boolean isOn(Context c) {
        return c.getSharedPreferences("sfm", Context.MODE_PRIVATE).getBoolean("bg", false);
    }

    /** 켜기 · 끄기 설정 (앱 저장소에 남아 다음에 켤 때도 그대로) */
    static void set(Context c, boolean on) {
        c.getSharedPreferences("sfm", Context.MODE_PRIVATE).edit().putBoolean("bg", on).apply();
    }

    /** 켜져 있으면 서비스를 띄움 (이미 떠 있으면 시간표만 다시 계산), 꺼져 있으면 내림 */
    static void apply(Context c) {
        Intent i = new Intent(c, WatchService.class);
        try {
            if (isOn(c)) c.startForegroundService(i); else c.stopService(i);
        } catch (Exception e) {
            Log.w(TAG, "WatchService: " + e);
        }
    }
}
