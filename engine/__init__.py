"""
Crypto Trading Orderbook & Orderflow Analysis Engine Package
Institutional Human Decision Support Suite
"""

from .data_fetcher import (
    clean_symbol,
    fetch_bybit_depth,
    fetch_hyperliquid_depth,
    fetch_binance_depth,
    fetch_binance_trades,
    fetch_bybit_trades,
    fetch_raw_trades_with_failover,
    fetch_1m_klines,
    fetch_klines_by_interval,
    fetch_bybit_open_interest,
    fetch_funding_rate,
    fetch_long_short_ratios,
    fetch_long_short_ratios_by_timeframe,
    compute_volume_pressure_by_timeframe,
    fetch_multi_timeframe_open_interest,
    fetch_all_volume_pressures,
    fetch_all_long_short_ratios,
    fetch_multibook_depth
)

from .metrics_engine import (
    calculate_order_book_skew,
    calculate_microprice,
    analyze_resting_walls,
    analyze_tape_and_delta,
    detect_iceberg_and_spoofing,
    calculate_1m_microstructure_matrix,
    detect_microprice_divergence_trap,
    detect_sweep_velocity_and_toxicity,
    calculate_complete_microstructure_metrics
)

from .derivatives_engine import (
    compute_delta_oi_matrix,
    analyze_funding_and_liquidations,
    analyze_auction_profile,
    compute_exchange_lead_lag_matrix,
    analyze_trader_sentiment_ratios,
    compute_cvd_line_oscillator
)

from .htf_smc_engine import (
    fetch_htf_klines,
    detect_order_blocks,
    detect_fair_value_gaps,
    detect_session_liquidity_benchmarks,
    calculate_anchored_vwap,
    analyze_htf_smart_money_structure
)

from .risk_protocol import (
    evaluate_scalp_setup
)

from .liquidation_engine import (
    compute_liquidation_cascade_levels
)
