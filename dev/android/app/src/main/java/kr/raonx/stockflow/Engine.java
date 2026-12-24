package kr.raonx.stockflow;

import android.content.Context;
import android.content.res.AssetManager;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;

/**
 * 파이썬 켜기 (화면 · 감시 서비스 공통, 0.9.16): assets 를 앱 저장소로 풀고 로컬 서버와 알림 감시를 띄운다.
 * 시스템이 프로세스를 껐다 켜면 화면 없이 서비스만 뜨므로 MainActivity 에서 떼어 냄. 프로세스마다 한 번만, 오래 걸리니 화면 스레드에서 부르지 말 것.
 */
final class Engine {
    private static PyObject app;
    private static int port;

    private Engine() { }

    /** 켜고 로컬 서버 포트를 돌려줌 (이미 켜져 있으면 그 포트) */
    static synchronized int start(Context c) throws Exception {
        if (app != null) return port;
        Context a = c.getApplicationContext();
        File root = a.getFilesDir();
        copyAssets(a.getAssets(), "ui", new File(root, "ui"));
        copyAssets(a.getAssets(), "library", new File(root, "library"));
        if (!Python.isStarted()) Python.start(new AndroidPlatform(a));
        PyObject m = Python.getInstance().getModule("sfm_android");
        port = m.callAttr("start", root.getAbsolutePath(), new File(root, "ui").getAbsolutePath()).toInt();
        app = m;
        return port;
    }

    /** 화면만 아는 API 토큰 (2026-12-12 검토 P1). start() 뒤에 */
    static synchronized String token() {
        return app.callAttr("token").toString();
    }

    /** {지금부터 CPU 를 깨워 둘 초, 다음에 깨울 때까지 초 (0 = 깨울 일 없음)} - 시간표는 sfm_alert.watch_plan */
    static long[] plan(Context c) throws Exception {
        start(c);
        java.util.List<PyObject> p = app.callAttr("watch_plan").asList();
        return new long[]{p.get(0).toLong(), p.get(1).toLong()};
    }

    /** assets 폴더를 통째로 복사 (프로세스가 새로 뜰 때마다 = 업데이트 반영). */
    private static void copyAssets(AssetManager am, String path, File dst) throws Exception {
        String[] list = am.list(path);
        if (list == null || list.length == 0) {
            dst.getParentFile().mkdirs();
            try (InputStream in = am.open(path); OutputStream out = new FileOutputStream(dst)) {
                byte[] buf = new byte[65536];
                int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            }
            return;
        }
        dst.mkdirs();
        for (String c : list) copyAssets(am, path + "/" + c, new File(dst, c));
    }
}
