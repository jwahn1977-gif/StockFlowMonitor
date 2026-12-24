package kr.raonx.stockflow;

import android.app.Notification;
import android.app.Service;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.IBinder;

/**
 * 백그라운드 감시: 앱을 내려도 프로세스가 살아 있게 하는 포그라운드 서비스.
 * 실제 확인은 같은 프로세스의 파이썬 sfm_alert 스레드가 한다 (장중 30 초마다). 이 서비스는 '감시 중' 알림만 띄워 둔다.
 */
public class WatchService extends Service {
    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        Notification n = new Notification.Builder(this, Notifier.CH_WATCH)
                .setSmallIcon(R.drawable.ic_stat)
                .setContentTitle("StockFlow 알림 감시 중")
                .setContentText("장중 (평일 09:00 ~ 15:30) 30 초마다 가격, 평일 08 ~ 22 시 30 분마다 타점을 확인합니다. 끄기: 앱 [알림] 화면.")
                .setContentIntent(Notifier.openApp(this))
                .setOngoing(true)
                .build();
        if (android.os.Build.VERSION.SDK_INT >= 34) startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        else startForeground(1, n);
        return START_STICKY;
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
