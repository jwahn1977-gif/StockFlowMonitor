# -*- coding: utf-8 -*-
"""PC 판 알림: Windows 기본 알림 (토스트, 알림 센터에 남음) — 추가 설치 없이 Windows PowerShell 로 띄운다 (콘솔 창 없음)."""
import os
import subprocess
from xml.sax.saxutils import escape

# Windows PowerShell 의 앱 ID 로 띄운다 (따로 등록할 필요 없음). 글은 환경 변수로 넘겨 따옴표 문제를 피한다.
_PS = ("[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
       "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null;"
       "$x = New-Object Windows.Data.Xml.Dom.XmlDocument; $x.LoadXml($env:SFM_TOAST_XML);"
       "$t = [Windows.UI.Notifications.ToastNotification]::new($x);"
       "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
       "'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe').Show($t)")


def notify(title, body):
    if os.name != "nt":
        return False
    xml = ("<toast><visual><binding template='ToastGeneric'><text>%s</text><text>%s</text></binding></visual>"
           "<audio src='ms-winsoundevent:Notification.Reminder'/></toast>") % (escape(str(title)[:120]), escape(str(body)[:400]))
    env = dict(os.environ, SFM_TOAST_XML=xml)
    try:
        subprocess.Popen(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", _PS],
                         env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=0x08000000)          # CREATE_NO_WINDOW
        return True
    except Exception:
        return False
