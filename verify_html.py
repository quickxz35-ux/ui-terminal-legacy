html = open('orderflow_live_terminal.html', encoding='utf-8').read()
print(f'File size: {len(html)} bytes')
checks = {
    'vol_press_all cached': 'cachedVolAll' in html,
    'ls_all cached': 'cachedLsAll' in html,
    'oi_all cached': 'cachedOiAll' in html,
    'War Room removed': 'War Room' not in html and 'warRoom' not in html,
    '1-Click Adverse Selection Tracker': '1-CLICK POST-FILL ADVERSE SELECTION TRACKER' in html,
    'Adverse Selection Markout HUD': 'renderAdverseSelectionHUD' in html and 'handleFillAction' in html,
    'Web Audio Siren Synth': 'playToxicSiren' in html and 'toggleAudioAlarm' in html,
    'LIVE ALERTS at top (row1)': 'LIVE TELEMETRY' in html[:16000],
    'TACTICAL GAMEPLAN at top': 'TACTICAL GAMEPLAN' in html[:16000],
    'OI pct Change card': 'OI % Change' in html,
    'Instant pill switching': 'switchVolTf' in html and 'switchLsTf' in html and 'switchOiTf' in html,
    'MASTER SCALP GATEKEEPER': 'MASTER SCALP GATEKEEPER' in html,
    'Market Mode HUD Card': 'MARKET MODE' in html and 'renderMarketModeHUD' in html and 'marketModeBadge' in html,
    'Top VPIN Toxicity Meter': 'topVpinBadge' in html and 'VPIN' in html,
    'all 6 cards': all(x in html for x in ['Orderbook Pressure','Volume Pressure','Whales vs Retail','Global L/S Ratio','Basis Lead','OI % Change']),
    'poll loop': 'pollTelemetry' in html,
    'closing tags': html.strip().endswith('</html>'),
}
all_ok = True
for k, v in checks.items():
    status = 'OK  ' if v else 'FAIL'
    if not v:
        all_ok = False
    print(f'  [{status}] {k}')
print()
print('ALL CHECKS PASSED' if all_ok else 'SOME CHECKS FAILED')
