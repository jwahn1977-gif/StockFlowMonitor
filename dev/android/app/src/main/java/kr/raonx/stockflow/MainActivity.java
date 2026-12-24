package kr.raonx.stockflow;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.TextView;

import java.io.OutputStream;

/** 앱 시작: 파이썬 로컬 서버를 띄운 뒤 (Engine) WebView 로 연다. */
public class MainActivity extends Activity {
    private WebView web;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        Notifier.init(this);
        if (android.os.Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED)
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 7);
        if (WatchService.isOn(this)) WatchService.apply(this);
        TextView wait = new TextView(this);
        wait.setText("StockFlow 시작 중…");
        wait.setTextColor(0xFFE2E8F0);
        wait.setGravity(Gravity.CENTER);
        setContentView(wait);
        new Thread(() -> {
            String err = null;
            int port = 0;
            String tok = "";
            try {
                port = Engine.start(this);
                tok = Engine.token();
            } catch (Throwable t) {
                err = t.toString();
            }
            final String e = err;
            final int p = port;
            final String t = tok;
            new Handler(Looper.getMainLooper()).post(() -> {
                if (isDestroyed()) return;
                if (e != null) { wait.setText("시작 실패\n" + e); return; }
                openWeb(p, t);
            });
        }).start();
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void openWeb(int port, String tok) {
        web = new WebView(this);
        web.resumeTimers();                                   // 타이머 멈춤은 프로세스 전체에 걸려 있어 새 화면에서도 풀어 줌
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setBuiltInZoomControls(false);
        s.setTextZoom(100);
        web.setWebViewClient(new WebViewClient() {
            // 앱 화면 (127.0.0.1) 밖의 주소 (뉴스 원문 등) 는 휴대폰 브라우저로 연다
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, android.webkit.WebResourceRequest req) {
                android.net.Uri u = req.getUrl();
                if ("127.0.0.1".equals(u.getHost())) return false;
                try { startActivity(new android.content.Intent(android.content.Intent.ACTION_VIEW, u)); } catch (Exception ignored) { }
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient());
        web.addJavascriptInterface(new Bridge(), "SFMA");     // 화면 [알림] 의 [휴대폰 백그라운드 감시] 단추
        web.setBackgroundColor(0xFF0F172A);
        // 안드로이드 15 이상 (targetSdk 35) 은 화면을 상태 표시줄 · 아래 탐색 막대 밑까지 그린다 →
        // 맨 윗줄 메뉴가 상태 표시줄에 가려 눌리지 않음. 바깥 틀에 그 높이만큼 여백을 준다.
        android.widget.FrameLayout box = new android.widget.FrameLayout(this);
        box.setBackgroundColor(0xFF0F172A);
        box.addView(web, new android.widget.FrameLayout.LayoutParams(-1, -1));
        box.setOnApplyWindowInsetsListener((v, ins) -> {
            if (android.os.Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets i = ins.getInsets(android.view.WindowInsets.Type.systemBars()
                        | android.view.WindowInsets.Type.displayCutout() | android.view.WindowInsets.Type.ime());
                v.setPadding(i.left, i.top, i.right, i.bottom);
            } else {
                v.setPadding(ins.getSystemWindowInsetLeft(), ins.getSystemWindowInsetTop(),
                        ins.getSystemWindowInsetRight(), ins.getSystemWindowInsetBottom());
            }
            // 여백으로 쓴 인셋은 소비 - 안쪽 WebView 가 한 번 더 여백을 두지 않게 (Rust 판과 같음, 2026-12-13 검토 R12)
            return android.os.Build.VERSION.SDK_INT >= 30 ? android.view.WindowInsets.CONSUMED : ins;
        });
        setContentView(box);
        box.requestApplyInsets();                             // 여백을 바로 다시 계산 (시작 화면에서 바꿔 끼운 뒤)
        web.loadUrl("http://127.0.0.1:" + port + "/index.html#t=" + tok);   // 토큰은 # 뒤라 서버 기록 · 다른 앱에 안 감
    }

    // 앱을 내릴 때 시간표를 다시 계산 (화면에서 조건을 더하거나 지웠을 수 있음)
    @Override
    protected void onPause() {
        super.onPause();
        if (WatchService.isOn(this)) WatchService.apply(this);
    }

    // 감시 서비스가 CPU 를 깨워 두는 동안 안 보이는 화면까지 7 ~ 30 초마다 새로 받지 않게 화면 타이머를 멈춤 (0.9.16, 알림 감시는 파이썬이라 계속)
    @Override
    protected void onStop() {
        super.onStop();
        if (web != null) web.pauseTimers();
    }

    @Override
    protected void onStart() {
        super.onStart();
        if (web != null) web.resumeTimers();
    }

    // 밀어 닫아도 프로세스는 남으므로 화면을 직접 지움 (다시 열면 새로 만듦)
    @Override
    protected void onDestroy() {
        if (web != null) { web.destroy(); web = null; }
        super.onDestroy();
    }

    private class Bridge {
        @android.webkit.JavascriptInterface
        public boolean bgState() {
            return WatchService.isOn(MainActivity.this);
        }

        @android.webkit.JavascriptInterface
        public boolean bgToggle() {
            boolean on = !bgState();
            WatchService.set(MainActivity.this, on);
            runOnUiThread(() -> WatchService.apply(MainActivity.this));
            return on;
        }

        /** 차트 [⛶ 전체 화면] : on = 가로 모드 (센서 따라 좌우), off = 원래대로 (기기 설정 따름) */
        @android.webkit.JavascriptInterface
        public void setLandscape(boolean on) {
            runOnUiThread(() -> setRequestedOrientation(on
                ? android.content.pm.ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
                : android.content.pm.ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED));
        }

        /** 표 CSV 를 다운로드 폴더 (Download/StockFlowMonitor) 에 저장, 저장한 위치 글 (못 하면 "") - 안드로이드 10 이상 (권한 필요 없음) */
        @android.webkit.JavascriptInterface
        public String saveCsv(String name, String text) {
            if (android.os.Build.VERSION.SDK_INT < 29) return "";
            String fn = name.replaceAll("[\\\\/:*?\"<>|\\s]+", "_") + ".csv", dir = "Download/StockFlowMonitor";
            android.content.ContentValues v = new android.content.ContentValues();
            v.put(android.provider.MediaStore.MediaColumns.DISPLAY_NAME, fn);
            v.put(android.provider.MediaStore.MediaColumns.MIME_TYPE, "text/csv");
            v.put(android.provider.MediaStore.MediaColumns.RELATIVE_PATH, dir);
            android.net.Uri u = null;
            try {
                u = getContentResolver().insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
                if (u == null) return "";
                try (OutputStream o = getContentResolver().openOutputStream(u)) {
                    o.write(("\uFEFF" + text).getBytes(java.nio.charset.StandardCharsets.UTF_8));     // BOM = 엑셀 한글
                }
                return dir + "/" + fn;
            } catch (Exception e) {
                if (u != null) try { getContentResolver().delete(u, null, null); } catch (Exception x) { }
                return "";
            }
        }

        /** 주문 계산 칸 [증권사 앱 열기]: 종목 코드 · 수량 · 가격 글을 클립보드에 넣음 */
        @android.webkit.JavascriptInterface
        public void copyText(String text) {
            runOnUiThread(() -> {
                android.content.ClipboardManager cm = (android.content.ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
                if (cm != null) cm.setPrimaryClip(android.content.ClipData.newPlainText("StockFlowMonitor", text));
            });
        }

        /** 쉼표로 이은 패키지 가운데 설치된 첫 앱을 엶. 연 패키지 이름, 없으면 "" (매니페스트 queries 에 적은 패키지만 보임) */
        @android.webkit.JavascriptInterface
        public String openApp(String pkgs) {
            for (String pk : pkgs.split(",")) {
                android.content.Intent it = getPackageManager().getLaunchIntentForPackage(pk.trim());
                if (it != null) {
                    it.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
                    final android.content.Intent go = it;
                    runOnUiThread(() -> startActivity(go));
                    return pk.trim();
                }
            }
            return "";
        }
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }
}
