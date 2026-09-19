@echo off
title Generate SMC & Orderflow Chart Image
color 0B

echo ================================================================
echo   GENERATE SMC & BOOKMAP ORDERFLOW CHART IMAGE + PINE SCRIPT
echo ================================================================
echo.
set /p sym="Enter Symbol (e.g. BTC, SOL, ETH) [Default: BTC]: "
if "%sym%"=="" set sym=BTC

set /p tf="Enter Timeframe (1m, 5m, 15m, 1h, 4h) [Default: 1h]: "
if "%tf%"=="" set tf=1h

echo.
echo Generating %sym% %tf% Chart...
python "%~dp0\chart_visualizer.py" %sym%USDT %tf%

echo.
echo Check the generated .png image and .pine script file!
pause
