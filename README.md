# LP Robin Auto V1

AI-powered liquidity provider automation for Robinhood Chain (ChainID: `2025`). Automated token vetting, LP deployment, and risk management for Uniswap V2 pools.

## Features

- **Automated Pair Detection** — Listens for new `PairCreated` events on the factory and auto-evaluates every base-paired token.
- **Multi-layer Token Filtering** — Minimum liquidity, honeypot detection, LP lock/burn checks, owner renouncement verification.
- **LLM Security Audit** — Optional LLM provider (Groq/OpenAI) final veto on source code analysis before any LP commitment.
- **Position Management** — Automatic stop-loss, take-profit, impermanent loss monitoring, and rug-pull liquidity drain detection.
- **Thread-safe Operations** — Concurrent pair evaluation and position monitoring backed by SQLite with RLock-protected state.
- **Telegram Alerts** — Real-time notifications for new LPs, exits, and emergencies.
- **Docker-ready** — Production-grade container with health checks and log rotation.

## Quick Start

```bash
git clone https://github.com/Zerxxz/LP-Robin-Auto-V1.git
cd LP-Robin-Auto-V1
cp .env.example .env
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python main.py
```

## Configuration

Fill `.env` with your settings:

### Required

| Variable | Description |
|----------|-------------|
| `PRIVATE_KEY` | Wallet private key (0x...) |
| `WALLET_ADDRESS` | Wallet address (0x...) |
| `FACTORY_V2` | Uniswap V2 Factory address on Robinhood Chain |
| `ROUTER_V2` | Uniswap V2 Router address |
| `WETH` | WETH token address |
| `USDC` | USDC token address (used for price estimation) |

### Optional

| Variable | Default | Description |
|----------|---------|-------------|
| `DRY_RUN` | `true` | Simulate trades without signing TX |
| `MAX_POSITION_SIZE_ETH` | `2.0` | Max single LP position |
| `MAX_OPEN_POSITIONS` | `5` | Concurrent open positions |
| `MAX_TOTAL_EXPOSURE_ETH` | `8.0` | Total capital at risk |
| `STOP_LOSS_PCT` | `25` | Exit if LP value drops 25% |
| `TAKE_PROFIT_PCT` | `80` | Exit if LP value rises 80% |
| `LLM_PROVIDERS` | _(empty)_ | `name\|url\|key\|model\|priority` comma-separated |
| `LLM_FINAL_VETO` | `true` | Reject tokens LLM marks unsafe |

## Strategy

1. **Scan** — Bot listens for new `PairCreated` events where one token is `BASE_TOKEN` (default: WETH).
2. **Filter** — New tokens pass through 5 checks:
   - Liquidity > $15,000 USD equivalent
   - Not a honeypot (round-trip simulation)
   - Owner renounced or unverifiable (configurable)
   - LP tokens burned/locked > 95%
   - Price impact < 5% for 0.5 ETH trade
3. **Audit** — If all filters pass and `LLM_FINAL_VETO=true`, source code is fetched from the explorer and sent to configured LLM providers.
4. **Deploy** — Calculates position size (20% of pool ETH, respecting global exposure limits), approves router, and adds liquidity.
5. **Monitor** — Every 30 seconds, checks:
   - Time-based exit (48h max hold)
   - Stop-loss / take-profit thresholds
   - Impermanent loss exit (>35%)
   - Liquidity drain detection (>50% base reserve drop)

## Docker

```bash
cp .env.example .env
# edit .env with your values
docker compose up -d --build
docker compose logs -f rh-lp-agent
```

Health check available at `http://<host>:8080/health`.

## Safety

- **Dry-run default** — No funds at risk until `DRY_RUN=false` is set.
- **Spend caps** — Position sizing is algorithmically bounded by pool depth and global exposure limits.
- **USDT-style approval handling** — Automatically resets allowance to 0 before increasing, preventing stuck approvals.
- **Emergency exit** — Failed withdrawals trigger 3 retries with backoff; persistent failures flag the position for manual intervention.

## Project Structure

```
rh-lp-agent/
├── abi/              # Uniswap V2 contract ABIs
├── core/
│   ├── agent.py      # Event loop, pair evaluation, LP execution
│   ├── chain.py      # Web3 manager, TX signing, approvals
│   ├── dex.py        # Pool info, price impact, add/remove liquidity
│   ├── filters.py    # Token vetting pipeline
│   ├── honeypot.py   # Buy/sell simulation honeypot check
│   ├── llm_analyzer.py / llm_router.py  # Multi-provider LLM audit
│   ├── notifier.py   # Telegram alert queue
│   └── risk.py       # Position tracking, stop-loss, emergency exit
├── utils/
│   ├── helpers.py    # Web3 utils, ABI loader
│   └── logger.py     # Rich console + rotating file log
├── main.py
├── Dockerfile
└── docker-compose.yml
```

## Risk Disclaimer

This software interacts with live decentralized exchanges. Use at your own risk. Always test with `DRY_RUN=true` first. Past performance of automated strategies does not guarantee future results.
