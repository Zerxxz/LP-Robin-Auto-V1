import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

@dataclass
class Config:
    rpc_url: str = os.getenv("RH_RPC_URL", "")
    ws_url: str = os.getenv("RH_WS_URL", "")
    chain_id: int = int(os.getenv("RH_CHAIN_ID", "2025"))
    explorer: str = os.getenv("RH_EXPLORER", "").rstrip("/")

    private_key: str = os.getenv("PRIVATE_KEY", "")
    wallet_address: str = os.getenv("WALLET_ADDRESS", "")

    factory_v2: str = os.getenv("FACTORY_V2", "")
    router_v2: str = os.getenv("ROUTER_V2", "")
    weth: str = os.getenv("WETH", "")
    usdc: str = os.getenv("USDC", "")
    usdt: str = os.getenv("USDT", "")
    base_token: str = os.getenv("BASE_TOKEN", "WETH")

    max_position_size_eth: float = float(os.getenv("MAX_POSITION_SIZE_ETH", "2"))
    min_position_size_eth: float = float(os.getenv("MIN_POSITION_SIZE_ETH", "0.1"))
    max_open_positions: int = int(os.getenv("MAX_OPEN_POSITIONS", "5"))
    max_total_exposure_eth: float = float(os.getenv("MAX_TOTAL_EXPOSURE_ETH", "8"))

    min_liquidity_usd: float = float(os.getenv("MIN_LIQUIDITY_USD", "15000"))
    min_lp_locked_pct: float = float(os.getenv("MIN_LP_LOCKED_PCT", "95"))
    max_buy_tax_pct: float = float(os.getenv("MAX_BUY_TAX_PCT", "8"))
    max_sell_tax_pct: float = float(os.getenv("MAX_SELL_TAX_PCT", "12"))
    min_holders: int = int(os.getenv("MIN_HOLDERS", "30"))
    max_top10_holders_pct: float = float(os.getenv("MAX_TOP10_HOLDERS_PCT", "35"))
    min_pool_age_minutes: int = int(os.getenv("MIN_POOL_AGE_MINUTES", "2"))
    max_price_impact_pct: float = float(os.getenv("MAX_PRICE_IMPACT_PCT", "5"))
    min_volume_1h_usd: float = float(os.getenv("MIN_VOLUME_1H_USD", "5000"))
    max_slippage_pct: float = float(os.getenv("MAX_SLIPPAGE_PCT", "15"))
    require_owner_renounced: bool = os.getenv("REQUIRE_OWNER_RENOUNCED", "true").lower() == "true"
    require_lp_burned: bool = os.getenv("REQUIRE_LP_BURNED", "true").lower() == "true"
    require_contract_verified: bool = os.getenv("REQUIRE_CONTRACT_VERIFIED", "true").lower() == "true"

    stop_loss_pct: float = float(os.getenv("STOP_LOSS_PCT", "25"))
    take_profit_pct: float = float(os.getenv("TAKE_PROFIT_PCT", "80"))
    impermanent_loss_exit_pct: float = float(os.getenv("IMPERMANENT_LOSS_EXIT_PCT", "35"))
    max_position_time_hours: int = int(os.getenv("MAX_POSITION_TIME_HOURS", "48"))
    volume_drop_exit_pct: float = float(os.getenv("VOLUME_DROP_EXIT_PCT", "80"))
    emergency_exit_on_rug: bool = os.getenv("EMERGENCY_EXIT_ON_RUG_SIGNAL", "true").lower() == "true"

    tg_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    tg_chat_id: str = os.getenv("TELEGRAM_CHAT_ID", "")
    tg_enabled: bool = os.getenv("TG_ENABLED", "true").lower() == "true"

    llm_providers: str = os.getenv("LLM_PROVIDERS", "")
    llm_temperature: float = float(os.getenv("LLM_TEMPERATURE", "0.1"))
    llm_max_tokens: int = int(os.getenv("LLM_MAX_TOKENS", "800"))
    llm_timeout: int = int(os.getenv("LLM_TIMEOUT", "12"))
    llm_final_veto: bool = os.getenv("LLM_FINAL_VETO", "true").lower() == "true"

    dry_run: bool = os.getenv("DRY_RUN", "true").lower() == "true"
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    health_port: int = int(os.getenv("HEALTH_CHECK_PORT", "8080"))
    db_path: str = os.getenv("DB_PATH", "./data/agent.db")

    gas_limit: int = 500000
    default_gas_price_gwei: float = 3.0
    max_gas_price_gwei: float = 50.0
    priority_gas_gwei: float = 1.5

config = Config()
