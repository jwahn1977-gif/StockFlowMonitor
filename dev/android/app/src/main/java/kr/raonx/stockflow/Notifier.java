package kr.raonx.stockflow;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;

/** 휴대폰 알림 (파이썬 sfm_alert 가 조건이 맞으면 부른다: jclass("kr.raonx.stockflow.Notifier").show(...)). */
public final class Notifier {
    static final String CH_ALERT = "sfm_alert";      // 조건 알림 (소리 · 머리 위 알림)
    static final String CH_WATCH = "sfm_watch";      // 백그라운드 감시 중 표시 (조용히)
    private static Context ctx;
    private static int seq = 100;

    private Notifier() { }

    static void init(Context c) {
        ctx = c.getApplicationContext();
        NotificationManager nm = ctx.getSystemService(NotificationManager.class);
        NotificationChannel a = new NotificationChannel(CH_ALERT, "조건 알림 · 예약 매매", NotificationManager.IMPORTANCE_HIGH);
        a.setDescription("가격 · 등락률 · 거래량 · 외인평단 · 타점 조건이 맞았을 때 (주문은 하지 않음)");
        NotificationChannel w = new NotificationChannel(CH_WATCH, "백그라운드 감시", NotificationManager.IMPORTANCE_LOW);
        w.setDescription("앱을 내려도 조건을 확인하는 동안 표시");
        nm.createNotificationChannel(a);
        nm.createNotificationChannel(w);
    }

    static PendingIntent openApp(Context c) {
        Intent i = new Intent(c, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        return PendingIntent.getActivity(c, 0, i, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    /** 파이썬에서 부른다. 알림 권한이 없으면 false. */
    public static synchronized boolean show(String title, String body) {
        if (ctx == null) return false;
        try {
            if (!ctx.getSystemService(NotificationManager.class).areNotificationsEnabled()) return false;
            Notification n = new Notification.Builder(ctx, CH_ALERT)
                    .setSmallIcon(R.drawable.ic_stat)
                    .setContentTitle(title)
                    .setContentText(body)
                    .setStyle(new Notification.BigTextStyle().bigText(body))
                    .setContentIntent(openApp(ctx))
                    .setAutoCancel(true)
                    .build();
            ctx.getSystemService(NotificationManager.class).notify(seq++, n);
            return true;
        } catch (Exception e) {
            return false;
        }
    }
}
