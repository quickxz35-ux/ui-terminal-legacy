@echo off
title Smart Orderflow & Bookmap Live Web Terminal
color 0A

echo ================================================================
echo   STARTING SMART ORDERFLOW & BOOKMAP LIVE BROWSER TERMINAL
echo ================================================================
echo.
echo  • Monitoring: Binance, Bybit & Hyperliquid L2 Depth + Tape
echo  • Streaming: Orderbook Walls, Order Blocks, Asia Range, VWAP
echo  • Local Port: http://localhost:8765
echo.

start http://localhost:8765/?v=2
set PORT=8765
python "%~dp0\web_server.py"

pause
