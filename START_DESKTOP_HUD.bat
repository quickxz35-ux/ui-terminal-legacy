@echo off
title Bookmap Institutional Orderflow & Scalping Cockpit
color 0E

echo ================================================================
echo   STARTING BOOKMAP ORDERFLOW DESKTOP CONSOLE HUD
echo ================================================================
echo.
echo  • Asset: BTC-PERP (Default)
echo  • Venues: Binance, Bybit, Hyperliquid
echo  • Refresh: 1.5 seconds continuous
echo  • Memory: <45MB RAM, ~0.2% CPU
echo.

python "%~dp0\live_hud.py" --symbol BTC --refresh 1.5

pause
