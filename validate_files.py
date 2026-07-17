import sys, os
sys.path.insert(0, r'd:\BTC\traffic_light_app')
os.chdir(r'd:\BTC\traffic_light_app')

import config
from utils.symbol_builder import build_option_symbol, parse_option_symbol, expiry_ddmmyy_to_date
sym = build_option_symbol('C','BTC',95000,'25-07-2026')
assert sym == 'C-BTC-95000-250726', f'Bad symbol: {sym}'
parsed = parse_option_symbol(sym)
assert parsed['strike'] == 95000.0
print('symbol_builder  PASS')

from utils.formatters import format_currency, format_pct, format_delta, format_duration, color_pnl, signal_emoji, format_timestamp
expected_currency = '$1,234.56'
assert format_currency(1234.56) == expected_currency, f'Got: {format_currency(1234.56)!r}'
assert format_pct(12.34) == '+12.34%'
assert format_delta(0.3456) == '+0.3456'
assert format_duration(9240) == '2h 34m'
assert color_pnl(100) == '#4CAF50'
assert color_pnl(-50) == '#F44336'
emoji = signal_emoji('GREEN')
assert len(emoji) > 0
print('formatters      PASS')

from utils.validators import validate_expiry_date, validate_strike, validate_premium, validate_api_key, validate_date_range
ok, msg = validate_expiry_date('25-07-2026'); assert ok, msg
ok, msg = validate_expiry_date('01-01-2000'); assert not ok
ok, msg = validate_strike(95000, 100000); assert ok, msg
ok, msg = validate_strike(10000, 100000); assert not ok
ok, msg = validate_premium(150); assert ok, msg
ok, msg = validate_premium(-5); assert not ok
ok, msg = validate_api_key('abc123def456xyz'); assert ok, msg
ok, msg = validate_api_key(''); assert not ok
from datetime import date
ok, msg = validate_date_range(date(2025,1,1), date(2026,1,1)); assert ok, msg
ok, msg = validate_date_range(date(2026,1,1), date(2025,1,1)); assert not ok
print('validators      PASS')

from data.store import DataStore
ds = DataStore()
ds.clear_paper_trades()
ds.save_paper_trade({'asset':'BTC','pnl':100})
trades = ds.load_paper_trades()
assert len(trades) == 1
csv_b = ds.export_to_csv(trades)
assert b'asset' in csv_b and b'BTC' in csv_b
ds.save_backtest_result({'metric': 42}, 'run_001')
results = ds.load_backtest_results()
assert len(results) == 1
ds.delete_backtest_result('run_001')
assert len(ds.load_backtest_results()) == 0
settings = ds.load_settings()
assert 'base_url' in settings and 'api_key' in settings
expected_keys = ['base_url','api_key','api_secret','theme','default_asset','default_size','refresh_interval']
for k in expected_keys:
    assert k in settings, f'Missing key: {k}'
ds.save_settings({'theme':'light'})
ds.clear_paper_trades()
print('data.store      PASS')

print()
print('ALL 7 FILES VALIDATED — ALL ASSERTIONS PASSED')
