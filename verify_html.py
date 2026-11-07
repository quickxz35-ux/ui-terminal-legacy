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
    'Magnet Zone Confluence Card (#magnetConfluenceCard)': 'id="magnetConfluenceCard"' in html,
    'Meme Float x OI Squeeze Radar Card (#memeSqueezeCard)': 'id="memeSqueezeCard"' in html,
    'Custom Quietness Compression Screener Card (#quietnessScreenerCard)': 'id="quietnessScreenerCard"' in html,
    'CSS Classes (.amber-glow, .cyan-glow, .flash-crimson)': all(c in html for c in ['.amber-glow', '.cyan-glow', '.flash-crimson']),
    'Watchlist Input & Add Button': 'id="watchlistInput"' in html and 'handleAddWatchlistCoin' in html and '+ Add' in html,
    'Watchlist Remove Chip Triggers': 'removeWatchlistCoin' in html,
    '3s Polling Loop': 'setInterval(pollQuietnessScreener, 3000)' in html or '3s POLLING' in html,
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
