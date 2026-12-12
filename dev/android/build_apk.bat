@echo off
rem StockFlowMonitor 안드로이드 APK 빌드 (SFM_TOOLS 폴더, 기본 D:\tools 에 JDK · Android SDK · Gradle 이 있어야 함)
rem 결과: ..\..\release\StockFlowMonitor_v<판>.apk  (서명 키: ..\..\config\android_keystore\)
chcp 65001 >nul
setlocal
cd /d "%~dp0"
rem 도구 위치를 바꾸려면 SFM_TOOLS 를 먼저 정한다 (다른 PC 에서 빌드할 때, 2026-12-12)
if not defined SFM_TOOLS set "SFM_TOOLS=D:\tools"
set "JAVA_HOME=%SFM_TOOLS%\jdk-21.0.12.1+1"
set "ANDROID_HOME=%SFM_TOOLS%\android"
set "GRADLE_USER_HOME=%SFM_TOOLS%\gradle\home"
call "%SFM_TOOLS%\gradle\gradle-8.10.2\bin\gradle.bat" --no-daemon assembleRelease
if errorlevel 1 (echo 빌드 실패 & pause & exit /b 1)
for /f "tokens=2 delims= " %%v in ('findstr /c:"versionName" app\build.gradle') do set "VER=%%~v"
copy /y "app\build\outputs\apk\release\app-release.apk" "..\..\release\StockFlowMonitor_v%VER%.apk" >nul
echo 완료: release\StockFlowMonitor_v%VER%.apk
endlocal
