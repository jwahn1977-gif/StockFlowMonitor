@echo off
rem StockFlowMonitor 안드로이드 APK 빌드 (SFM_TOOLS 폴더, 기본 D:\tools 에 JDK · Android SDK · Gradle 이 있어야 함)
rem 결과: ..\..\release\StockFlowMonitor_v<판>.apk  (서명 키: ..\..\config\android_keystore\)
chcp 65001 >nul
setlocal
cd /d "%~dp0"
rem 도구 위치를 바꾸려면 SFM_TOOLS 를 먼저 정한다 (다른 PC 에서 빌드할 때, 2026-12-12)
if not defined SFM_TOOLS set "SFM_TOOLS=D:\tools"
rem JDK 21 = SFM_JDK, 없으면 SFM_TOOLS 안 jdk-21* 폴더 (PC 마다 판 번호가 달라도 됨, 2026-12-12 LG 노트북 jdk-21.0.13+9)
if not defined SFM_JDK for /d %%J in ("%SFM_TOOLS%\jdk-21*") do set "SFM_JDK=%%~fJ"
set "JAVA_HOME=%SFM_JDK%"
set "ANDROID_HOME=%SFM_TOOLS%\android"
set "GRADLE_USER_HOME=%SFM_TOOLS%\gradle\home"
call "%SFM_TOOLS%\gradle\gradle-8.10.2\bin\gradle.bat" --no-daemon assembleRelease
if errorlevel 1 (echo 빌드 실패 & pause & exit /b 1)
for /f "tokens=2 delims= " %%v in ('findstr /c:"versionName" app\build.gradle') do set "VER=%%~v"
if not exist "..\..\release" mkdir "..\..\release"
copy /y "app\build\outputs\apk\release\app-release.apk" "..\..\release\StockFlowMonitor_v%VER%.apk" >nul
rem (2026-12-13) 다른 장비에서 늘 같은 주소로 최신판을 받게 판 번호 없는 이름으로도 둔다 (GitHub release/StockFlowMonitor_latest.apk, 커밋 · push 는 따로)
copy /y "..\..\release\StockFlowMonitor_v%VER%.apk" "..\..\release\StockFlowMonitor_latest.apk" >nul
echo 완료: release\StockFlowMonitor_v%VER%.apk (+ StockFlowMonitor_latest.apk)
endlocal
